"""Contrato del corte analítico y de la evidencia de inferencia."""

import hashlib
import json
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[3]
INSUMOS = RAIZ / "data/modeling"
DESTINO = RAIZ / "data/fase3"
CONFIG = json.loads((INSUMOS / "configuracion.json").read_text(encoding="utf-8"))
SEMILLA = CONFIG["semilla"]


def evidencia(nombre):
    ruta = INSUMOS / nombre
    if hashlib.sha256(ruta.read_bytes()).hexdigest() != CONFIG["huella_evidencia"][nombre]:
        raise ValueError(f"La evidencia no coincide con la huella registrada: {nombre}")
    return ruta


def huella_textos(corpus):
    contenido = "\n".join(f"{cid}\t{texto}" for cid, texto in corpus["texto_modelo"].items())
    return hashlib.sha256(contenido.encode("utf-8")).hexdigest()


def leer_corpus(ruta):
    corpus = pd.read_csv(ruta, keep_default_na=False, dtype={"apto_inferencia": "string"})
    corpus = corpus.set_index("cantico_id")
    if not corpus.index.is_unique:
        raise ValueError("Hay identificadores de cántico repetidos.")
    if corpus.empty or corpus["texto_modelo"].str.strip().eq("").any():
        raise ValueError("El corpus debe contener letras completas e identificadas.")
    if not corpus["apto_inferencia"].str.casefold().eq("true").all():
        raise ValueError("Hay registros que no superaron el preprocesamiento.")
    return corpus


def guardar_json(ruta, valores):
    ruta.write_text(json.dumps(valores, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
