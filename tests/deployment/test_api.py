import os
import secrets
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import patch

from fastapi.testclient import TestClient

from canticos_futbol.deployment.api import MAX_BYTES, crear_app
from canticos_futbol.deployment.modelo import HIPOTESIS
from canticos_futbol.models.inferencia import LimiteFragmentos


class MotorPrueba:
    def __init__(self, _hilos, _lote):
        self.entra, self.libera = Event(), Event()

    def clasificar(self, textos):
        if textos == ["bloquear"]:
            self.entra.set()
            if not self.libera.wait(timeout=10):
                raise RuntimeError("Tiempo de prueba agotado.")
        if textos == ["límite"]:
            raise LimiteFragmentos()
        dimensiones = {}
        for etiqueta in HIPOTESIS:
            dimension, nombre = etiqueta.split(":", 1)
            dimensiones.setdefault(dimension, []).append({"etiqueta": nombre, "puntuacion": 0.5, "activa": True})
        return [{"indice": i, "fragmentos": 1, "dimensiones": dimensiones} for i, _ in enumerate(textos)]


class ServicioTest(unittest.TestCase):
    def setUp(self):
        clave = secrets.token_urlsafe(32)
        self.credencial = {"Authorization": f"Bearer {clave}"}
        self.enterContext(patch.dict(os.environ, {"TDSP_API_KEY": clave,
                                                  "TDSP_TORCH_THREADS": "4", "TDSP_LOTE_PARES": "16"}))
        self.app = crear_app(MotorPrueba)
        self.cliente = self.enterContext(TestClient(self.app))

    def test_solo_salud_y_documentacion_sin_clave(self):
        self.assertEqual(self.cliente.get("/healthz").status_code, 200)
        self.assertEqual(self.cliente.get("/readyz").status_code, 200)
        for respuesta in (self.cliente.post("/v1/clasificar", content="sin clave"),
                          self.cliente.get("/v1/modelo", headers={"Authorization": "Bearer " + "x" * 32})):
            self.assertEqual(respuesta.status_code, 401)
            self.assertEqual(respuesta.headers["WWW-Authenticate"], "Bearer")
        self.assertEqual(self.cliente.get("/v1/modelo", headers=self.credencial).json()["etiquetas"], 33)
        operacion = self.cliente.get("/openapi.json").json()["paths"]["/v1/clasificar"]["post"]
        self.assertTrue(operacion["security"])
        self.assertTrue(operacion["requestBody"]["required"])

    def test_contrato_multietiqueta_y_orden(self):
        datos = {"textos": ["Te alentamos.\nSeguimos juntos.", "Jugamos para ganar."]}
        respuesta = self.cliente.post("/v1/clasificar", json=datos, headers=self.credencial)
        self.assertEqual(respuesta.status_code, 200)
        salida = respuesta.json()
        self.assertEqual(salida["modelo"]["formulacion"], "B_hipotesis")
        self.assertEqual([r["indice"] for r in salida["resultados"]], [0, 1])
        self.assertEqual([len(e) for e in salida["resultados"][0]["dimensiones"].values()], [12, 6, 7, 8])
        self.assertNotIn(datos["textos"][0], respuesta.text)

    def test_limites_de_cuerpo_y_validacion(self):
        ruta = "/v1/clasificar"
        for payload in ({"textos": []}, {"textos": [" "]}, {"textos": [1]}, {"textos": ["a" * 4001]},
                        {"textos": ["a"] * 9}, {"textos": ["a"], "modelo": "otro"}):
            with self.subTest(tipo=type(payload["textos"]).__name__):
                self.assertEqual(self.cliente.post(ruta, json=payload, headers=self.credencial).status_code, 422)
        headers = {**self.credencial, "Content-Type": "application/json"}
        self.assertEqual(self.cliente.post(ruta, content="{" * (MAX_BYTES + 1), headers=headers).status_code, 413)
        self.assertEqual(self.cliente.post(ruta, content="{", headers=headers).status_code, 422)
        self.assertEqual(self.cliente.post(ruta, content="hola", headers=self.credencial).status_code, 415)
        self.assertEqual(self.cliente.post(ruta, json={"textos": ["límite"]}, headers=self.credencial).status_code, 413)

    def test_saturacion_no_bloquea_salud_y_libera_cupo(self):
        motor = self.app.state.motor
        ruta = "/v1/clasificar"
        with ThreadPoolExecutor(max_workers=1) as ejecutor:
            pendiente = ejecutor.submit(self.cliente.post, ruta, json={"textos": ["bloquear"]}, headers=self.credencial)
            try:
                self.assertTrue(motor.entra.wait(5))
                saturada = self.cliente.post(ruta, json={"textos": ["otra letra"]}, headers=self.credencial)
                self.assertEqual(saturada.status_code, 429)
                self.assertEqual(saturada.headers["Retry-After"], "2")
                self.assertEqual(self.cliente.get("/readyz").status_code, 200)
            finally:
                motor.libera.set()
            self.assertEqual(pendiente.result(timeout=5).status_code, 200)
        self.assertEqual(self.cliente.post(ruta, json={"textos": ["otra letra"]}, headers=self.credencial).status_code, 200)


class InicioTest(unittest.TestCase):
    def test_clave_invalida_impide_inicio(self):
        with patch.dict(os.environ, {"TDSP_API_KEY": ""}):
            with self.assertRaisesRegex(RuntimeError, "TDSP_API_KEY"):
                with TestClient(crear_app(MotorPrueba)):
                    self.fail("El servicio inició sin clave.")


if __name__ == "__main__":
    unittest.main()
