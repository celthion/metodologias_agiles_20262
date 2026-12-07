"""Descarga y verifica los archivos públicos de la revisión BGE-M3 seleccionada."""

import argparse
import hashlib
from pathlib import Path

from huggingface_hub import snapshot_download

from canticos_futbol.deployment.modelo import FICHA

ARCHIVOS = {
    "config.json": "5449085fe904cdb0715398c7abf7fd049c3fc057e06353aa6a4701a6180ae4a1",
    "model.safetensors": "142bc710004b7552bef46b36a2f749eeb0ca198db2608445841926f78202d12c",
    "tokenizer.json": "6710678b12670bc442b99edc952c4d996ae309a7020c1fa0096dd245c2faf790",
    "tokenizer_config.json": "f90024142df07163e5e6c5b9a6ad7c8c68b22a9112af11e3db4559a9ff90f737",
    "special_tokens_map.json": "8c785abebea9ae3257b61681b4e6fd8365ceafde980c21970d001e834cf10835",
    "sentencepiece.bpe.model": "cfc8146abe2a0488e9e2a0c56de7952f7c11ab059eca145a0a727afce0db2865",
}


def preparar_modelo(solo_local=False):
    ruta = Path(snapshot_download(
        repo_id=FICHA["id"], revision=FICHA["revision"], token=False,
        allow_patterns=[*ARCHIVOS, "README.md"], local_files_only=solo_local,
    ))
    for nombre, esperada in ARCHIVOS.items():
        with (ruta / nombre).open("rb") as archivo:
            verificada = hashlib.file_digest(archivo, "sha256").hexdigest()
        if verificada != esperada:
            raise ValueError(f"La huella de {nombre} difiere de la revisión evaluada.")
    return ruta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--solo-local", action="store_true", help="Comprueba los archivos presentes en la caché.")
    args = parser.parse_args()
    preparar_modelo(args.solo_local)
    print(f"Verificados {len(ARCHIVOS)} archivos de {FICHA['id']}@{FICHA['revision']}.")


if __name__ == "__main__":
    main()
