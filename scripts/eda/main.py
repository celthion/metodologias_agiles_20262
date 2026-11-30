"""Genera estadísticas y figuras del corpus preparado, con denominadores explícitos."""

import argparse
import json
import math
import sys
from collections import Counter
from io import BytesIO
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import rankdata

from scripts.data_acquisition.main import escritura_atomica, sha256
from scripts.eda.graficas import dibujar
from scripts.preprocessing.main import CONTEXTO, DESTINO, NUCLEO


VARIABLES = (
    "n_tokens", "n_caracteres", "n_lineas", "tokens_por_linea", "n_tipos", "n_tokens_lexicos",
    "proporcion_tokens_lexicos", "ttr", "mattr_25", "proporcion_lineas_repetidas",
    "exclamaciones_por_100_tokens", "proporcion_tokens_mayusculas", "alargamientos_por_1000_tokens",
    "proporcion_stopwords_nltk", "proporcion_stopwords_efectivas", "proporcion_negaciones",
    "n_tokens_modelo", "n_tokens_lexicos_filtrados",
)
ESTRATOS = ("1–9", "10–24", "25–49", "50–99", "100+")
REPLICAS, SEMILLA = 2000, 20260910
FRECUENCIA_MINIMA, ESCALA_PRIOR = 5, 0.01


def leer_preparacion(origen: Path):
    """Lee las salidas únicamente cuando coinciden con el recibo de preprocesamiento."""
    recibo = json.loads((origen / "preprocesamiento.json").read_text(encoding="utf-8"))
    if not recibo["controles"] or not all(recibo["controles"].values()):
        raise ValueError("El recibo no acredita los controles de preprocesamiento.")
    tablas = {}
    for nombre, ficha in recibo["archivos"].items():
        datos = (origen / nombre).read_bytes()
        if sha256(datos) != ficha["sha256"]:
            raise ValueError(f"La huella de {nombre} no coincide. Reejecuta el preprocesamiento.")
        tabla = pd.read_csv(BytesIO(datos), encoding="utf-8-sig", keep_default_na=False, na_values=[""])
        if tabla.shape != (ficha["filas"], ficha["columnas"]):
            raise ValueError(f"Las dimensiones de {nombre} no coinciden con el recibo.")
        tablas[nombre] = tabla
    corpus, clubes = tablas["corpus_preparado_fase2.csv"], tablas["clubes_contexto_fase2.csv"]
    if len(corpus) != recibo["preparados"] or not corpus["cantico_id"].is_unique:
        raise ValueError("El corpus preparado no concilia con el recibo.")
    if corpus[list(NUCLEO)].isna().any().any() or clubes["n_textos"].sum() != len(corpus):
        raise ValueError("Hay campos núcleo vacíos o un total de cobertura inconsistente.")
    return recibo, corpus, clubes


def registros(tabla: pd.DataFrame) -> list[dict]:
    return json.loads(tabla.to_json(orient="records", double_precision=10, force_ascii=False))


def perfil_columnas(tabla, esenciales):
    return registros(pd.DataFrame({
        "campo": tabla.columns, "rol": ["núcleo" if c in esenciales else "complementario" for c in tabla],
        "tipo_leido": tabla.dtypes.astype(str).tolist(), "no_nulos": tabla.notna().sum().tolist(),
        "faltantes": tabla.isna().sum().tolist(), "faltantes_pct": (100 * tabla.isna().mean()).tolist(),
        "distintos_no_nulos": tabla.nunique(dropna=True).tolist(),
    }))


def q25(valores):
    return valores.quantile(0.25)


def q75(valores):
    return valores.quantile(0.75)


def perfil_grupos(corpus, llave):
    return corpus.groupby(llave, as_index=False).agg(
        n_textos=("cantico_id", "size"), clubes_con_textos=("club_id", "nunique"),
        tokens=("n_tokens", "sum"), n_fuentes=("fuente", "nunique"),
        tokens_mediana=("n_tokens", "median"), tokens_q25=("n_tokens", q25), tokens_q75=("n_tokens", q75),
        mattr_mediana=("mattr_25", "median"), mattr_q25=("mattr_25", q25), mattr_q75=("mattr_25", q75),
        repeticion_mediana=("proporcion_lineas_repetidas", "median"),
        stopwords_mediana=("proporcion_stopwords_nltk", "median"),
        mayusculas_mediana=("proporcion_tokens_mayusculas", "median"),
        revisados=("estado_curacion_fase2", lambda s: s.eq("incluido_revisado").sum()),
    )


def composicion(corpus, clubes, recibo):
    perfil_club = perfil_grupos(corpus, "club_id").drop(columns=["n_textos", "clubes_con_textos"])
    por_club = clubes.merge(perfil_club, on="club_id", how="left", validate="one_to_one")
    por_club[["n_fuentes", "tokens", "revisados"]] = por_club[["n_fuentes", "tokens", "revisados"]].fillna(0).astype(int)
    por_club = por_club.sort_values(["n_textos", "nombre_corto"], ascending=[False, True])
    por_fuente = perfil_grupos(corpus, "fuente").sort_values(["n_textos", "fuente"], ascending=[False, True])
    por_fuente["n_textos_adquiridos"] = por_fuente["fuente"].map(recibo["fuentes_adquiridas"])
    regiones = clubes.groupby("region").agg(clubes_universo=("club_id", "size"), adquiridos=("n_textos_adquiridos", "sum"))
    por_region = regiones.reset_index().merge(perfil_grupos(corpus, "region"), on="region", how="left")
    enteras = ["n_textos", "clubes_con_textos", "tokens", "n_fuentes", "revisados"]
    por_region[enteras] = por_region[enteras].fillna(0).astype(int)
    por_region = por_region.sort_values(["n_textos", "region"], ascending=[False, True])
    for tabla in (por_club, por_fuente, por_region):
        tabla["participacion_pct"] = 100 * tabla["n_textos"] / len(corpus)
    cruce = pd.crosstab(corpus["region"], corpus["fuente"])
    return por_club, por_fuente, por_region, cruce


def rho_spearman(x, y) -> float | None:
    """Correlaciona rangos promedio y deja indefinidos los casos sin variación."""
    if len(x) < 3 or len(set(x)) < 2 or len(set(y)) < 2:
        return None
    return float(np.corrcoef(rankdata(x), rankdata(y))[0, 1])


def sensibilidad(corpus):
    longitud = corpus["n_tokens"].to_numpy()
    proporcion = corpus["proporcion_stopwords_nltk"].to_numpy()
    rng = np.random.default_rng(SEMILLA)
    estimaciones = []
    for _ in range(REPLICAS):
        filas = rng.integers(len(corpus), size=len(corpus))
        rho = rho_spearman(longitud[filas], proporcion[filas])
        if rho is not None:
            estimaciones.append(rho)
    por_umbral = []
    for umbral in (1, 10, 25, 50):
        corte = corpus.loc[corpus["n_tokens"].ge(umbral)]
        por_umbral.append({
            "min_tokens": umbral, "n_textos": len(corte),
            "rho_stopwords": rho_spearman(corte["n_tokens"], corte["proporcion_stopwords_nltk"]),
            "rho_ttr": rho_spearman(corte["n_tokens"], corte["ttr"]),
            "rho_mattr_25": rho_spearman(corte["n_tokens"], corte["mattr_25"]),
        })
    tramos = corpus.assign(estrato=pd.cut(corpus["n_tokens"], [0, 9, 24, 49, 99, np.inf], labels=ESTRATOS))
    por_estrato = tramos.groupby("estrato", observed=True, as_index=False).agg(
        n_textos=("n_tokens", "size"), mediana_tokens=("n_tokens", "median"),
        mediana_stopwords=("proporcion_stopwords_nltk", "median"),
        q25_stopwords=("proporcion_stopwords_nltk", q25), q75_stopwords=("proporcion_stopwords_nltk", q75),
    )
    return por_umbral, np.quantile(estimaciones, [0.025, 0.975]).tolist(), por_estrato


def asociaciones(clubes):
    resultados = []
    for variable in CONTEXTO:
        pares = clubes[["n_textos", variable]].dropna()
        positivos = pares.loc[pares["n_textos"].gt(0)]
        resultados.append({
            "variable": variable, "n_pares": len(pares), "n_universo": len(clubes),
            "rho": rho_spearman(pares[variable], pares["n_textos"]),
            "n_con_textos": len(positivos), "rho_con_textos": rho_spearman(positivos[variable], positivos["n_textos"]),
        })
    return resultados


def frecuencia(contador, documentos, limite, etiqueta):
    total = contador.total()
    orden = sorted(contador.items(), key=lambda par: (-par[1], par[0]))[:limite]
    return [{etiqueta: termino, "apariciones": n, "n_textos": documentos[termino], "por_mil": 1000 * n / total}
            for termino, n in orden]


def distintivos(region_tokens, total):
    vocabulario = sorted(t for t, n in total.items() if n >= FRECUENCIA_MINIMA)
    prior = {t: total[t] * ESCALA_PRIOR for t in vocabulario}
    alfa_total = sum(prior.values())
    global_elegible = sum(total[t] for t in vocabulario)
    resultados = []
    for region, regional in sorted(region_tokens.items()):
        n = sum(regional[t] for t in vocabulario)
        resto = global_elegible - n
        ranking = []
        for t in vocabulario:
            a, b = regional[t], total[t] - regional[t]
            x, y = a + prior[t], b + prior[t]
            diferencia = math.log(x / (n + alfa_total - x)) - math.log(y / (resto + alfa_total - y))
            ranking.append({"region": region, "token": t, "n_region": a, "n_resto": b,
                            "tokens_elegibles_region": n, "tokens_elegibles_resto": resto,
                            "z_log_odds": diferencia / math.sqrt(1 / x + 1 / y)})
        resultados.extend(sorted(ranking, key=lambda fila: (-fila["z_log_odds"], fila["token"]))[:10])
    return resultados


def analizar_lexico(corpus):
    total, pares, textos_token, textos_pares, region_tokens = Counter(), Counter(), Counter(), Counter(), {}
    for region, texto in zip(corpus["region"], corpus["texto_lexico_filtrado"].fillna("")):
        tokens = texto.split()
        bigramas = [f"{a} {b}" for a, b in zip(tokens, tokens[1:])]
        total.update(tokens)
        pares.update(bigramas)
        textos_token.update(set(tokens))
        textos_pares.update(set(bigramas))
        region_tokens.setdefault(region, Counter()).update(tokens)
    if total.total() != corpus["n_tokens_lexicos_filtrados"].sum():
        raise ValueError("Los tokens de la vista léxica no concilian con sus conteos.")
    return {
        "n_tokens": total.total(), "n_bigramas": pares.total(), "n_tipos": len(total),
        "unigramas": frecuencia(total, textos_token, 25, "token"),
        "bigramas": frecuencia(pares, textos_pares, 20, "bigrama"),
        "frecuencia_minima_distintivos": FRECUENCIA_MINIMA, "escala_prior": ESCALA_PRIOR,
        "distintivos": distintivos(region_tokens, total),
    }


def explorar(origen: Path, destino: Path) -> dict:
    recibo, corpus, clubes = leer_preparacion(origen)
    por_club, por_fuente, por_region, cruce = composicion(corpus, clubes, recibo)
    umbrales, intervalo, tramos = sensibilidad(corpus)
    correlaciones = asociaciones(clubes)
    lexico = analizar_lexico(corpus)

    valores = corpus[list(VARIABLES)]
    resumen = valores.describe(percentiles=[.10, .25, .50, .75, .90, .95, .99]).T
    resumen["ceros"] = valores.eq(0).sum()
    limite = float(resumen.loc["n_tokens", "75%"] + 1.5 * (resumen.loc["n_tokens", "75%"] - resumen.loc["n_tokens", "25%"]))
    orden = corpus.sort_values(["n_tokens", "cantico_id"])[["cantico_id", "n_tokens", "nombre_corto", "fuente"]]
    porcentaje_stopwords = corpus["proporcion_stopwords_nltk"] * 100
    composicion_fuente = cruce.div(cruce.sum(axis=1), axis=0).mul(100)
    metadatos = {
        "preprocesamiento": recibo,
        "totales": {k: int(corpus[k].sum()) for k in (
            "n_tokens", "n_tokens_lexicos", "n_tokens_modelo", "n_tokens_lexicos_filtrados", "n_stopwords_nltk",
            "n_stopwords_efectivas", "n_negaciones_preservadas", "n_tokens_otros_excluidos",
            "n_tokens_marcadores_eliminados", "delta_tokens_equivalencias", "n_reemplazos_asterisco_aplicados",
        )},
        "faltantes_corpus": perfil_columnas(corpus, NUCLEO),
        "faltantes_catalogo": perfil_columnas(clubes, ("club_id", "nombre_corto", "region", "n_textos")),
        "descriptivos": registros(resumen.reset_index(names="variable")),
        "longitud_extremos": {"regla_superior": limite, "n_sobre_regla": int(corpus["n_tokens"].gt(limite).sum()),
                              "cinco_mas_cortos": registros(orden.head()), "cinco_mas_largos": registros(orden.tail().iloc[::-1])},
        "por_club": registros(por_club), "por_fuente": registros(por_fuente), "por_region": registros(por_region),
        "fuente_por_region_n": registros(cruce.reset_index()),
        "fuente_por_region_pct": registros(composicion_fuente.reset_index()),
        "stopwords": {
            "media_por_letra_pct": float(porcentaje_stopwords.mean()), "mediana_por_letra_pct": float(porcentaje_stopwords.median()),
            "q25_por_letra_pct": float(porcentaje_stopwords.quantile(.25)), "q75_por_letra_pct": float(porcentaje_stopwords.quantile(.75)),
            "bootstrap": {"replicas": REPLICAS, "semilla": SEMILLA, "intervalo_empirico_95": intervalo},
            "sensibilidad": umbrales, "por_estrato": registros(tramos),
        },
        "asociaciones_cobertura": correlaciones,
        "lexico": lexico,
    }
    destino.mkdir(parents=True, exist_ok=True)
    dibujar(destino, corpus, por_club, por_fuente, por_region, composicion_fuente, tramos, correlaciones, lexico)
    datos = (json.dumps(metadatos, ensure_ascii=False, allow_nan=False, indent=2) + "\n").encode()
    escritura_atomica(destino / "metricas.json", datos)
    return metadatos


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origen", type=Path, default=DESTINO, help="Carpeta con las salidas de preprocesamiento.")
    parser.add_argument("--destino", type=Path, help="Carpeta de figuras y métricas. Por defecto, <origen>/eda/.")
    args = parser.parse_args()
    destino = args.destino or args.origen / "eda"
    try:
        resultado = explorar(args.origen, destino)
    except (OSError, ValueError, KeyError) as error:
        print(f"Error de análisis exploratorio: {error}", file=sys.stderr)
        return 1
    print(f"EDA de {resultado['preprocesamiento']['preparados']} textos. Figuras y métricas: {destino}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
