"""Aplica la bitácora de revisión y prepara las vistas del corpus de la fase 2."""

import argparse
import csv
import html
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

import nltk
import pandas as pd
from nltk.corpus.reader import WordListCorpusReader
from nltk.downloader import Downloader, Package
from nltk.tokenize import RegexpTokenizer

from scripts.data_acquisition.main import (
    MANIFIESTO, RAIZ_REPOSITORIO, cargar_archivo, clave_unica, escritura_atomica,
    leer_tabla, sha256,
)


DESTINO = RAIZ_REPOSITORIO / "data/fase2"
REVISION_NLTK_DATA = "550b6625bcef1f2abff2ff770a5a0d272c9c6b2a"
HUELLA_CORPUS_NLTK = "48c0e52d8b52546e827f53761fb30300c0ab94f70660d28bd65ba0a86270946b"
INSUMOS = ("canticos.csv", "clubes.csv", "decisiones_revision_fase2.csv")
NUCLEO = ("cantico_id", "club_id", "titulo_referencia", "letra_original", "fuente", "url",
          "fecha_consulta", "metodo_adquisicion", "numero_palabras")
CONTEXTO = ("titulos_liga_hasta_2026_I", "promedio_asistencia_2025", "seguidores_instagram")
NEGACIONES = frozenset({"no", "ni", "nunca", "jamás", "jamas", "sin", "tampoco"})
TOKENIZADOR = RegexpTokenizer(r"\w+(?:['’*]+\w+)*", flags=re.UNICODE)
ASTERISCO = re.compile(r"(?<!\w)[^\W_]+(?:\*+[^\W_]*)+(?!\w)")
ALARGAMIENTO = re.compile(r"([a-záéíóúüñ])\1{2,}")
EDITORIAL = re.compile(
    r"(?P<bis>\(\s*bis(?:\s*\d+)?\s*[.…]*\s*\)|(?<!\w)bis(?!\w))"
    r"|(?P<multiplicador>\(\s*[x×*]\s*\d+\s*\)|(?<!\w)[x×]\s*\d+(?!\w))"
    r"|(?P<coro>(?<!\w)coro(?!\w)\s*:?)"
    r"|(?P<repeticion>\(\s*(?:(?:se\s+)?repite|repetido|repeated)\s*[.…]*\s*\)"
    r"|(?<!\w)(?:(?:se\s+)?repite|repetido|repeated)(?!\w))",
    re.IGNORECASE,
)
INVISIBLES = dict.fromkeys(map(ord, "\u200b\u200c\u200d\ufeff"), None)
EQUIVALENCIAS = {
    "p*ta": "puta", "p*to": "puto", "h*evos": "huevos", "c*gen": "cogen", "j*der": "joder",
    "m*tar": "matar", "p***": "puta", "p*tas": "putas", "put*de": "puta de", "put*s": "putos",
}
ACCIONES = {
    "similitud": {"conservar_uno", "conservar_ambos"},
    "segmentacion": {"segmentacion_correcta"},
    "asociacion": {"confirmar_club", "reasignar_club"},
}


def leer_insumos(origen: Path | None):
    """Reutiliza el contrato de adquisición para las tres tablas de trabajo."""
    manifiesto = json.loads(MANIFIESTO.read_text(encoding="utf-8"))
    carpeta = origen if origen is not None else RAIZ_REPOSITORIO / manifiesto["origen"]
    tablas = {}
    for nombre in INSUMOS:
        ficha = manifiesto["archivos"][nombre]
        tablas[nombre] = leer_tabla(cargar_archivo(carpeta / nombre, ficha), nombre, ficha)
    return manifiesto, tablas


def leer_stopwords(cache: Path) -> frozenset[str]:
    """Descarga el corpus oficial una vez y lee su lista española con NLTK."""
    archivo = cache / "corpora/stopwords.zip"
    if not archivo.is_file() or sha256(archivo.read_bytes()) != HUELLA_CORPUS_NLTK:
        # Metadatos del paquete en el índice de la revisión fijada de nltk_data.
        url = (f"https://raw.githubusercontent.com/nltk/nltk_data/{REVISION_NLTK_DATA}"
               "/packages/corpora/stopwords.zip")
        paquete = Package("stopwords", url, subdir="corpora", size=37733, unzipped_size=89446,
                          checksum="16da2726eaacf9c9982f68b054445604", unzip=False)
        with TemporaryDirectory(prefix="stopwords-nltk-") as temporal:
            Downloader(download_dir=temporal).download(paquete, quiet=True, raise_on_error=True)
            contenido = (Path(temporal) / paquete.filename).read_bytes()
            if sha256(contenido) != HUELLA_CORPUS_NLTK:
                raise ValueError("El corpus oficial de stopwords no coincide con la huella de la revisión fijada.")
            escritura_atomica(archivo, contenido)
    raiz = nltk.data.find("corpora/stopwords.zip/stopwords/", paths=[str(cache)])
    lector = WordListCorpusReader(raiz, ["spanish"], encoding="utf-8")
    palabras = frozenset(palabra.casefold() for palabra in lector.words("spanish"))
    if len(palabras) != 313:
        raise ValueError("El inventario lingüístico debe contener 313 palabras.")
    return palabras


def aplicar_curaduria(canticos, clubes, decisiones):
    """Aplica reglas declaradas, reconcilia grupos y preserva los campos de procedencia."""
    ids = clave_unica(canticos, "cantico_id", "canticos")
    clave_unica(canticos, "url", "canticos")
    clave_unica(clubes, "club_id", "clubes")
    clave_unica(decisiones, "revision_id", "decisiones_revision_fase2")
    catalogo = {fila["club_id"]: fila["nombre_corto"] for fila in clubes}
    if any(not all(fila[k].strip() for k in NUCLEO) or fila["club_id"] not in catalogo for fila in canticos):
        raise ValueError("Hay un campo núcleo vacío o una clave de club sin catálogo.")

    bitacora, excluidos, cambios = [], {}, {}
    preservar = set()
    revisiones = defaultdict(list)
    for fila in decisiones:
        revision = fila["revision_id"]
        tipo, accion = fila["tipo_revision"], fila["decision_revision"]
        grupo = [valor.strip() for valor in fila["canticos_involucrados"].split("|")]
        conservar, club = fila["id_conservar_o_relacionar"], fila["club_id_corregido"]
        if len(set(grupo)) != len(grupo) or not set(grupo) <= ids:
            raise ValueError(f"{revision}: identificadores repetidos, vacíos o ajenos al corte.")
        if accion not in ACCIONES.get(tipo, ()) or fila["estado_aplicacion"] != "aplicada" or not fila["justificacion"].strip():
            raise ValueError(f"{revision}: acción sin implementar o sin decisión cerrada y justificada.")
        if (tipo == "similitud" and len(grupo) < 2) or (tipo != "similitud" and len(grupo) != 1):
            raise ValueError(f"{revision}: tamaño inesperado del grupo revisado.")
        for identificador in grupo:
            revisiones[identificador].append(revision)

        descartar = []
        if accion == "conservar_uno":
            if conservar not in grupo:
                raise ValueError(f"{revision}: el registro canónico no está en el grupo revisado.")
            preservar.add(conservar)
            descartar = [identificador for identificador in grupo if identificador != conservar]
            for identificador in descartar:
                if identificador in excluidos:
                    raise ValueError(f"{revision}: exclusión duplicada de {identificador}.")
                excluidos[identificador] = (revision, conservar)
        elif accion == "conservar_ambos":
            preservar.update(grupo)
        elif accion == "reasignar_club":
            if club not in catalogo or grupo[0] in cambios:
                raise ValueError(f"{revision}: club de destino desconocido o reasignación duplicada.")
            cambios[grupo[0]] = club

        bitacora.append({
            "revision_id": revision, "tipo_revision": tipo, "decision_revision": accion,
            "canticos_involucrados": " | ".join(grupo), "n_ids_involucrados": len(grupo),
            "id_conservar_o_relacionar": conservar, "club_id_corregido": club,
            "ids_excluidos": " | ".join(descartar), "n_excluidos": len(descartar), "resultado": "aplicada",
        })

    if (preservar | set(cambios)) & excluidos.keys():
        raise ValueError("La bitácora indica simultáneamente preservar y excluir el mismo registro.")

    curados, auditoria = [], []
    for fila in canticos:
        identificador, club = fila["cantico_id"], fila["club_id"]
        if identificador in excluidos:
            revision, conservar = excluidos[identificador]
            auditoria.append({
                "cantico_id": identificador, "club_id_original": club, "fuente": fila["fuente"],
                "url": fila["url"], "revision_id": revision, "cantico_id_conservado": conservar,
            })
        else:
            asignacion = cambios.get(identificador, club)
            historial = revisiones.get(identificador, [])
            curados.append({
                **fila, "club_id_original": club, "club_id": asignacion,
                "revision_ids_aplicadas": " | ".join(historial),
                "estado_curacion_fase2": "incluido_revisado" if historial else "incluido_sin_revision",
                "club_reasignado_fase2": asignacion != club,
            })
    return curados, auditoria, bitacora


def tokens_lexicos(tokens, excluir: frozenset[str]) -> list[str]:
    return [t for t in tokens if len(t) > 1 and any(c.isalpha() for c in t) and t not in excluir]


def mattr_25(tokens: list[str]) -> float:
    """Diversidad local media. En textos cortos se usa una ventana de longitud igual al texto."""
    ventana = min(25, len(tokens))
    ventanas = len(tokens) - ventana + 1
    return sum(len(set(tokens[i:i + ventana])) for i in range(ventanas)) / (ventana * ventanas)


def restaurar(coincidencia: re.Match) -> str:
    forma = coincidencia.group()
    reemplazo = EQUIVALENCIAS.get(forma.casefold(), forma)
    if forma.isupper():
        return reemplazo.upper()
    if forma[0].isupper():
        return reemplazo[0].upper() + reemplazo[1:]
    return reemplazo


def preparar_texto(letra: str, inventario: frozenset[str]) -> tuple[dict, Counter, Counter]:
    """Separa los descriptores de la letra original de las vistas derivadas de PLN."""
    original = TOKENIZADOR.tokenize(letra)
    tokens = [t.casefold() for t in original]
    if not tokens:
        raise ValueError("Hay una letra sin tokens.")
    n = len(tokens)
    exclusiones = inventario - NEGACIONES
    lexico = tokens_lexicos(tokens, exclusiones)
    gramaticales = sum(t in inventario for t in tokens)
    efectivos = sum(t in exclusiones for t in tokens)
    negaciones = sum(t in NEGACIONES for t in tokens)
    filas = [" ".join(l.casefold().split()) for l in letra.splitlines() if l.strip()]
    alfabeticos = [t for t in original if any(c.isalpha() for c in t)]
    normalizado = unicodedata.normalize("NFC", html.unescape(letra)).translate(INVISIBLES)
    normalizado = normalizado.replace("\r\n", "\n").replace("\r", "\n")
    marcas = Counter(m.lastgroup for m in EDITORIAL.finditer(letra))
    sin_marcas = EDITORIAL.sub(" ", normalizado)
    equivalencias = Counter(m.group().casefold() for m in ASTERISCO.finditer(sin_marcas))
    con_equivalencias = ASTERISCO.sub(restaurar, sin_marcas)
    modelo = re.sub(r"\n{3,}", "\n\n", "\n".join(
        re.sub(r"[ \t]+", " ", linea).strip() for linea in con_equivalencias.split("\n")
    )).strip()
    tokens_modelo = [t.casefold() for t in TOKENIZADOR.tokenize(modelo)]
    lexico_filtrado = tokens_lexicos(tokens_modelo, exclusiones)
    pendientes = sorted({m.group().casefold() for m in ASTERISCO.finditer(modelo)})
    sin_edicion = len(TOKENIZADOR.tokenize(EDITORIAL.sub(" ", letra)))
    lineas = letra.count("\n") + 1
    campos = {
        "n_tokens": n, "n_tipos": len(set(tokens)), "n_tokens_lexicos": len(lexico),
        "proporcion_tokens_lexicos": len(lexico) / n, "ttr": len(set(tokens)) / n,
        "mattr_25": mattr_25(tokens), "n_caracteres": len(letra), "n_lineas": lineas,
        "tokens_por_linea": n / lineas,
        "proporcion_lineas_repetidas": 1 - len(set(filas)) / len(filas) if filas else 0.0,
        "exclamaciones_por_100_tokens": (letra.count("!") + letra.count("¡")) / n * 100,
        "proporcion_tokens_mayusculas": sum(t.isupper() for t in alfabeticos) / len(alfabeticos) if alfabeticos else 0.0,
        "alargamientos_por_1000_tokens": sum(bool(ALARGAMIENTO.search(t)) for t in tokens) / n * 1000,
        "n_stopwords_nltk": gramaticales, "n_stopwords_efectivas": efectivos,
        "n_negaciones_preservadas": negaciones, "n_tokens_otros_excluidos": n - efectivos - len(lexico),
        "proporcion_stopwords_nltk": gramaticales / n, "proporcion_stopwords_efectivas": efectivos / n,
        "proporcion_negaciones": negaciones / n, "n_marcadores_editoriales": marcas.total(),
        "n_tokens_sin_marcadores": sin_edicion, "n_tokens_marcadores_eliminados": n - sin_edicion,
        "n_reemplazos_asterisco_aplicados": sum(equivalencias[t] for t in EQUIVALENCIAS),
        "texto_modelo": modelo, "texto_lexico_filtrado": " ".join(lexico_filtrado),
        "n_tokens_modelo": len(tokens_modelo), "delta_tokens_equivalencias": len(tokens_modelo) - sin_edicion,
        "n_tokens_lexicos_filtrados": len(lexico_filtrado),
        "formas_asterisco_pendientes": " | ".join(pendientes), "apto_inferencia": not pendientes,
    }
    return campos, marcas, equivalencias


def clave_canonica(texto: str) -> str:
    letras = unicodedata.normalize("NFKD", texto.casefold())
    sin_tildes = "".join(c for c in letras if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", sin_tildes).strip()


def preparar(origen: Path | None, destino: Path) -> dict:
    manifiesto, tablas = leer_insumos(origen)
    canticos, clubes, decisiones = (tablas[nombre] for nombre in INSUMOS)
    if any(fila["fecha_consulta"] != manifiesto["fecha_corte"] for fila in canticos):
        raise ValueError("Hay letras fuera de la fecha de consulta del corte.")
    inventario = leer_stopwords(destino / "recursos_nltk")
    curados, excluidos, bitacora = aplicar_curaduria(canticos, clubes, decisiones)
    base = pd.DataFrame(curados)
    catalogo = pd.DataFrame(clubes)[["club_id", "nombre_corto", "ciudad_sede", "region", *CONTEXTO]].copy()
    for variable in CONTEXTO:
        catalogo[variable] = pd.to_numeric(catalogo[variable].replace("", pd.NA)).astype("Int64")
    base = base.merge(catalogo, on="club_id", how="left", validate="many_to_one")

    perfiles, marcas, equivalencias = [], Counter(), Counter()
    for letra in base["letra_original"]:
        perfil, marcas_texto, formas = preparar_texto(letra, inventario)
        perfiles.append(perfil)
        marcas.update(marcas_texto)
        equivalencias.update(formas)
    corpus = pd.concat([base, pd.DataFrame(perfiles)], axis=1)
    corpus["numero_palabras"] = pd.to_numeric(corpus["numero_palabras"])
    canonicas = corpus["texto_modelo"].map(clave_canonica)
    conteo_canonico = int(corpus.assign(clave=canonicas).duplicated(["club_id", "clave"], keep=False).sum())
    letras = {fila["cantico_id"]: fila["letra_original"] for fila in canticos}
    verificaciones = {
        "conciliacion": len(canticos) == len(corpus) + len(excluidos),
        "revisiones_aplicadas": len(bitacora) == len(decisiones),
        "exclusiones_en_bitacora": sum(fila["n_excluidos"] for fila in bitacora) == len(excluidos),
        "identificadores_unicos": corpus["cantico_id"].is_unique,
        "letra_original_inalterada": all(letras[i] == texto for i, texto in zip(corpus["cantico_id"], corpus["letra_original"])),
        "conteo_original_verificado": corpus["n_tokens"].eq(corpus["numero_palabras"]).all(),
        "cierre_tokens_originales": (corpus["n_tokens"] == corpus["n_tokens_lexicos"] + corpus["n_stopwords_efectivas"] + corpus["n_tokens_otros_excluidos"]).all(),
        "texto_modelo_no_vacio_y_nfc": all(t and unicodedata.is_normalized("NFC", t) for t in corpus["texto_modelo"]),
        "marcas_residuales": not any(EDITORIAL.search(t) for t in corpus["texto_modelo"]),
        "duplicados_canonicos_intra_club": conteo_canonico == 0,
    }
    fallidas = [nombre for nombre, cumple in verificaciones.items() if not cumple]
    if fallidas:
        raise ValueError("Validaciones fallidas: " + ", ".join(fallidas))

    adquiridos_por_club = Counter(fila["club_id"] for fila in canticos)
    preparados_por_club = corpus["club_id"].value_counts()
    catalogo["n_textos_adquiridos"] = catalogo["club_id"].map(adquiridos_por_club).fillna(0).astype(int)
    catalogo["n_textos"] = catalogo["club_id"].map(preparados_por_club).fillna(0).astype(int)
    tablas_salida = {
        "corpus_preparado_fase2.csv": corpus,
        "registros_excluidos_fase2.csv": pd.DataFrame(excluidos, columns=[
            "cantico_id", "club_id_original", "fuente", "url", "revision_id", "cantico_id_conservado"
        ]),
        "bitacora_aplicacion_decisiones_fase2.csv": pd.DataFrame(bitacora),
        "clubes_contexto_fase2.csv": catalogo,
    }
    recibo = {
        "corte": manifiesto["version"], "fecha_corte": manifiesto["fecha_corte"],
        "insumos_sha256": {nombre: manifiesto["archivos"][nombre]["sha256"] for nombre in INSUMOS},
        "nltk_version": nltk.__version__, "nltk_data_revision": REVISION_NLTK_DATA,
        "nltk_stopwords_zip_sha256": HUELLA_CORPUS_NLTK, "stopwords_es": len(inventario),
        "negaciones_protegidas": sorted(NEGACIONES), "adquiridos": len(canticos),
        "excluidos": len(excluidos), "preparados": len(corpus), "columnas_corpus": len(corpus.columns),
        "clubes_universo": len(clubes), "clubes_con_textos": int(corpus["club_id"].nunique()),
        "decisiones": len(bitacora), "decisiones_por_accion": dict(Counter(f["decision_revision"] for f in bitacora)),
        "decisiones_por_tipo": dict(Counter(f["tipo_revision"] for f in bitacora)),
        "incluidos_revisados": int(corpus["estado_curacion_fase2"].eq("incluido_revisado").sum()),
        "fuentes_adquiridas": dict(Counter(fila["fuente"] for fila in canticos)),
        "reasignaciones": corpus.loc[corpus["club_reasignado_fase2"], ["cantico_id", "club_id_original", "club_id", "revision_ids_aplicadas"]].to_dict("records"),
        "marcas_editoriales": dict(marcas), "formas_censuradas": dict(sorted(equivalencias.items())),
        "textos_con_marcas": int(corpus["n_marcadores_editoriales"].gt(0).sum()),
        "textos_normalizados": int(corpus["letra_original"].ne(corpus["texto_modelo"]).sum()),
        "aptos_inferencia": int(corpus["apto_inferencia"].sum()),
        "controles": {k: bool(v) for k, v in verificaciones.items()}, "archivos": {},
    }
    for nombre, tabla in tablas_salida.items():
        contenido = tabla.to_csv(index=False, lineterminator="\n").encode("utf-8-sig")
        escritura_atomica(destino / nombre, contenido)
        recibo["archivos"][nombre] = {"filas": len(tabla), "columnas": len(tabla.columns), "sha256": sha256(contenido)}
    escritura_atomica(destino / "preprocesamiento.json", (json.dumps(recibo, ensure_ascii=False, indent=2) + "\n").encode())
    return recibo


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origen-local", type=Path, help="Copia del corte original con las mismas huellas.")
    parser.add_argument("--destino", type=Path, default=DESTINO, help="Carpeta de trabajo, data/fase2/ por defecto.")
    args = parser.parse_args()
    try:
        recibo = preparar(args.origen_local, args.destino)
    except (OSError, ValueError, LookupError, csv.Error) as error:
        print(f"Error de preprocesamiento: {error}", file=sys.stderr)
        return 1
    print(f"{recibo['adquiridos']} adquiridos − {recibo['excluidos']} excluidos = {recibo['preparados']} preparados.")
    print(f"{recibo['decisiones']} decisiones aplicadas. Recibo: {args.destino / 'preprocesamiento.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
