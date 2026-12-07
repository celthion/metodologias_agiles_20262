"""Verifica la API en ejecución contra puntuaciones de referencia de la fase 3."""

import argparse
import json
import os
from pathlib import Path
from statistics import median
from time import perf_counter
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

import numpy as np

from canticos_futbol.deployment.modelo import CLAVE, HIPOTESIS, METADATOS, SELECCION, UMBRAL
from canticos_futbol.models.configuracion import RAIZ, evidencia, leer_corpus

TOLERANCIA = 1e-4


class SinRedirecciones(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def base_valida(url):
    partes = urlsplit(url)
    if (not partes.hostname or partes.username or partes.password or partes.query or partes.fragment
            or partes.path not in {"", "/"}):
        raise ValueError("Indique la URL base del servicio sin credenciales ni rutas.")
    if partes.scheme != "https" and not (
        partes.scheme == "http" and partes.hostname in {"localhost", "127.0.0.1", "::1"}
    ):
        raise ValueError("Use HTTPS para el servicio remoto y HTTP únicamente en loopback.")
    return url.rstrip("/")


def verificar(url, ruta, repeticiones, clave, token_iam=None):
    cliente = build_opener(SinRedirecciones())
    cabeceras = {"Authorization": f"Bearer {clave}"}
    cabeceras_iam = {"X-Serverless-Authorization": f"Bearer {token_iam}"} if token_iam else {}

    def pedir(ruta, *, protegida=False, datos=None):
        headers = {**cabeceras_iam, **(cabeceras if protegida else {})}
        cuerpo = None
        if datos is not None:
            cuerpo = json.dumps(datos, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        with cliente.open(Request(url + ruta, data=cuerpo, headers=headers), timeout=175) as respuesta:
            return json.load(respuesta)

    if pedir("/readyz") != {"estado": "listo", "revision": METADATOS["revision"]}:
        raise ValueError("La revisión esperada no está lista.")
    if pedir("/v1/modelo", protegida=True) != METADATOS:
        raise ValueError("La ficha del servicio difiere de la configuración seleccionada.")

    corpus = leer_corpus(ruta)
    muestra = corpus["n_tokens_modelo"].sort_values(kind="stable")
    ids = [muestra.index[0], muestra.index[len(muestra) // 2], muestra.index[-1]]
    textos = corpus.loc[ids, "texto_modelo"].tolist()
    clave_npz = "__".join([CLAVE, SELECCION["formulacion"], SELECCION["regla"]])
    with np.load(evidencia("puntuaciones.npz"), allow_pickle=False) as referencia:
        posiciones = {cid: i for i, cid in enumerate(referencia["cantico_id"].tolist())}
        etiquetas = referencia[f"{clave_npz}__etiquetas"].tolist()
        puntuaciones = referencia[clave_npz][[posiciones[cid] for cid in ids]]
    tiempos, errores = [], []
    fragmentos = None
    for _ in range(repeticiones):
        inicio = perf_counter()
        salida = pedir("/v1/clasificar", protegida=True, datos={"textos": textos})
        tiempos.append(perf_counter() - inicio)
        if salida["modelo"] != METADATOS or len(salida["resultados"]) != len(ids):
            raise ValueError("La respuesta cambió la ficha o la cantidad de textos.")
        fragmentos = []
        for i, resultado in enumerate(salida["resultados"]):
            if resultado["indice"] != i:
                raise ValueError("La respuesta no conserva el orden.")
            fragmentos.append(resultado["fragmentos"])
            recibido = {f"{d}:{e['etiqueta']}": (e["puntuacion"], e["activa"])
                        for d, grupo in resultado["dimensiones"].items() for e in grupo}
            if recibido.keys() != HIPOTESIS.keys():
                raise ValueError("La respuesta no mantiene la taxonomía.")
            valores = np.array([recibido[e][0] for e in etiquetas])
            activas = np.array([recibido[e][1] for e in etiquetas])
            diferencia = float(np.max(np.abs(valores - puntuaciones[i])))
            if (not np.isfinite(diferencia) or diferencia > TOLERANCIA
                    or not np.array_equal(activas, puntuaciones[i] >= UMBRAL)):
                raise ValueError(f"Falló la paridad del cántico {ids[i]}.")
            errores.append(diferencia)
    if max(fragmentos) < 2:
        raise ValueError("La muestra de prueba no ejercitó la fragmentación.")
    return {"modelo": METADATOS["modelo"], "revision": METADATOS["revision"], "ids": ids,
            "fragmentos": fragmentos, "comparaciones_por_lote": len(ids) * len(HIPOTESIS),
            "delta_maximo": max(errores), "tolerancia": TOLERANCIA,
            "duraciones_s": [round(t, 3) for t in tiempos], "mediana_s": round(median(tiempos), 3)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8080")
    parser.add_argument("--corpus", type=Path,
                        default=RAIZ / "data/fase3/corpus_modelamiento.csv",
                        help="CSV del corte de 550 letras generado por extracción de características.")
    parser.add_argument("--repeticiones", type=int, choices=range(1, 11), default=1, metavar="N")
    args = parser.parse_args()
    clave = os.getenv("TDSP_API_KEY")
    if not clave:
        parser.error("Defina TDSP_API_KEY en el entorno.")
    try:
        resultado = verificar(base_valida(args.url), args.corpus, args.repeticiones, clave, os.getenv("TDSP_ID_TOKEN"))
    except (OSError, ValueError, KeyError) as error:
        raise SystemExit(f"Falló la verificación: {error}") from None
    print(json.dumps(resultado, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
