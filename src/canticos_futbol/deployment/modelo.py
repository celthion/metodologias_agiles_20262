"""Adapta el motor de inferencia de la fase 3 al servicio HTTP."""

import hashlib
import json
from collections import Counter

import pandas as pd

from canticos_futbol.models.configuracion import CONFIG
from canticos_futbol.models.inferencia import cargar_modelo, zero_shot

SELECCION = CONFIG["zero_shot"]["seleccion"]
CLAVE = next(clave for clave, ficha in CONFIG["modelos"].items() if ficha["id"] == SELECCION["modelo"])
FICHA = CONFIG["modelos"][CLAVE]
HIPOTESIS = CONFIG["zero_shot"]["formulaciones"][SELECCION["formulacion"]]
UMBRAL = CONFIG["zero_shot"]["umbral"]
MAX_FRAGMENTOS = 8
METADATOS = {
    **SELECCION,
    "revision": FICHA["revision"],
    "ventana": FICHA["max_longitud"],
    "agregacion": "maximo",
    "umbral": UMBRAL,
    "etiquetas": len(HIPOTESIS),
    "sha256_hipotesis": hashlib.sha256(
        json.dumps(HIPOTESIS, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest(),
}


class Motor:
    """Conserva una única copia del modelo por proceso y carga desde caché local."""

    def __init__(self, hilos, lote):
        import torch

        torch.set_num_threads(hilos)
        self.tokenizador, self.modelo, self.longitud = cargar_modelo(CLAVE, "cpu", solo_local=True)
        self.lote = lote
        self.clasificar(["Alentamos al equipo en cada partido."])

    def clasificar(self, textos):
        puntuaciones, fragmentos = zero_shot(
            self.modelo, self.tokenizador, self.longitud, pd.Series(textos), HIPOTESIS, self.lote,
            max_fragmentos=MAX_FRAGMENTOS,
        )
        conteo = Counter(fragmento[0] for fragmento in fragmentos)
        resultados = []
        for indice, fila in enumerate(puntuaciones[SELECCION["regla"]].itertuples(index=False, name=None)):
            dimensiones = {}
            for etiqueta, puntuacion in zip(HIPOTESIS, fila, strict=True):
                dimension, nombre = etiqueta.split(":", 1)
                dimensiones.setdefault(dimension, []).append({
                    "etiqueta": nombre,
                    "puntuacion": puntuacion,
                    "activa": puntuacion >= UMBRAL,
                })
            resultados.append({"indice": indice, "fragmentos": conteo[indice], "dimensiones": dimensiones})
        return resultados
