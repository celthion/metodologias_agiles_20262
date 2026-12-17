"""Evalúa BGE-M3 sobre el corte fijado y verifica opcionalmente la API."""

import argparse
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

from canticos_futbol.deployment.modelo import CLAVE, HIPOTESIS, METADATOS, SELECCION, UMBRAL
from canticos_futbol.evaluation.semantica import (
    CRITERIOS_NLI, DESEMPATE_NLI, auc, comparar_zero_shot, diagnosticar_menciones,
    marcadores, ordenar, sensibilidad_nli,
)
from canticos_futbol.models.configuracion import CONFIG, DESTINO, RAIZ, huella_textos, leer_corpus
from canticos_futbol.models.referentes import cobertura, enlazar, menciones_diccionario
from scripts.data_acquisition.main import escritura_atomica
from scripts.deployment.verificar import base_valida, verificar
from scripts.preprocessing.main import DESTINO as FASE2
from scripts.preprocessing.main import leer_stopwords
from scripts.training.main import CLAVES, cargar_evidencia, validar

CONTRASTES = {
    "funcion:insultar": "negativo",
    "emocional:amor": "positivo",
    "emocional:alegría": "positivo",
}
AFECTO_PROPIO = ["emocional:amor", "emocional:orgullo", "identidad:pertenencia",
                 "identidad:lealtad", "funcion:alentar"]
ANTAGONISMO = ["rival:burla", "rival:provocación", "rival:hostilidad", "funcion:insultar"]


def comparar_con_linea_base(afecto, polaridad, presencia, clubes, remuestras):
    """Compara los mismos marcadores con ambas salidas y remuestrea clubes completos."""
    etiquetas = list(CONTRASTES)
    marcas = presencia[etiquetas].to_numpy()
    bge = afecto[etiquetas].to_numpy()
    base = polaridad[list(CONTRASTES.values())].to_numpy()

    def medir(indices):
        return np.array([[auc(puntos[indices, i], marcas[indices, i]) for i in range(len(etiquetas))]
                         for puntos in (bge, base)])

    principal = medir(np.arange(len(clubes)))
    if not np.isfinite(principal).all():
        raise ValueError("Algún marcador compartido carece de soporte para la AUC.")
    grupos = list(clubes.groupby(clubes, sort=True).indices.values())
    rng = np.random.default_rng(CONFIG["semilla"])
    deltas = []
    for _ in range(remuestras):
        seleccion = rng.integers(len(grupos), size=len(grupos))
        estimaciones = medir(np.concatenate([grupos[i] for i in seleccion]))
        if np.isfinite(estimaciones).all():
            deltas.append(estimaciones[0] - estimaciones[1])
    if not deltas:
        raise ValueError("Ninguna remuestra por club conservó el soporte mínimo en los tres marcadores.")
    deltas = np.asarray(deltas)
    intervalos = np.quantile(deltas, [0.025, 0.975], axis=0).T
    detalle = [
        {"marcador": etiqueta, "con": int(marcas[:, i].sum()), "sin": int((~marcas[:, i]).sum()),
         "auc_bge_m3": float(principal[0, i]), "auc_robertuito": float(principal[1, i]),
         "delta_bge_menos_robertuito": float(principal[0, i] - principal[1, i]),
         "ic_95_delta_por_club": intervalos[i].tolist()}
        for i, etiqueta in enumerate(etiquetas)
    ]
    return {"remuestras_solicitadas": remuestras, "remuestras_validas": len(deltas), "detalle": detalle,
            "auc_media_bge_m3": float(principal[0].mean()), "auc_media_robertuito": float(principal[1].mean()),
            "delta_auc_media": float((principal[0] - principal[1]).mean()),
            "ic_95_delta_medio_por_club": np.quantile(deltas.mean(axis=1), [0.025, 0.975]).tolist()}


def evaluar(ruta, remuestras=2000):
    corpus = leer_corpus(ruta)
    huella = huella_textos(corpus)
    if huella != CONFIG["entrada"]["huella_sha256"]:
        raise ValueError("El corte de textos difiere del registrado en modelamiento.")
    catalogo = pd.read_csv(RAIZ / "data/source/clubes.csv").set_index("club_id")
    if not catalogo.index.is_unique or not corpus["club_id"].map(catalogo["region"]).eq(corpus["region"]).all():
        raise ValueError("El club o su región no concuerdan con el catálogo.")

    matrices, entidades, registro = cargar_evidencia(corpus["texto_modelo"])
    validar(matrices, entidades, registro, corpus)
    clave_nli = (CLAVE, SELECCION["formulacion"], SELECCION["regla"])
    afecto = matrices[clave_nli]
    if list(afecto.columns) != list(HIPOTESIS):
        raise ValueError("La taxonomía de la evidencia difiere de la configuración de la API.")
    base = matrices[CLAVES[CONFIG["baseline_seleccionado"]]]
    presencia = marcadores(corpus["texto_modelo"])
    ranking = comparar_zero_shot(matrices, presencia, registro)
    campos = ["clave", "formulacion", "regla"]
    if tuple(ranking.iloc[0][campos]) != clave_nli:
        raise ValueError("El ranking de la fase 3 no reproduce la selección desplegada.")
    criterios = {}
    for omitido in CRITERIOS_NLI:
        resto = {campo: mayor for campo, mayor in CRITERIOS_NLI.items() if campo != omitido}
        criterios[omitido] = ordenar(ranking, resto, DESEMPATE_NLI).iloc[0][campos].tolist()

    activa = afecto.ge(UMBRAL)
    propias = activa[AFECTO_PROPIO].any(axis=1)
    antagonicas = activa[ANTAGONISMO].any(axis=1)
    valencia = base.idxmax(axis=1)
    cruce = pd.DataFrame({"polaridad": valencia, "afecto_propio": propias, "antagonismo": antagonicas,
                         "ambos": propias & antagonicas})
    coexistencia = cruce.groupby("polaridad").agg(letras=("ambos", "size"), afecto_propio=("afecto_propio", "sum"),
                                                   antagonismo=("antagonismo", "sum"), ambos=("ambos", "sum"))
    euforia = activa["emocional:euforia"].rename("euforia").to_frame().join(corpus[["region", "club_id"]])
    por_region = euforia.groupby("region").agg(letras=("euforia", "size"), activas=("euforia", "sum"),
                                               clubes=("club_id", "nunique"), micro=("euforia", "mean"))
    por_region["macro_por_club"] = euforia.groupby(["region", "club_id"])["euforia"].mean().groupby("region").mean()

    ner = CONFIG["ner"]
    clave_ner = (CLAVES[ner["modelo"]], ner["estrategia"])
    menciones = entidades[clave_ner].loc[lambda t: t["puntuacion"].ge(ner["umbral"])].reset_index(drop=True)
    menciones = diagnosticar_menciones(menciones, corpus["texto_modelo"], leer_stopwords(FASE2 / "recursos_nltk"))
    referencias = menciones_diccionario(corpus)
    solapamiento = referencias.assign(recuperadas=cobertura(menciones, referencias).notna()).groupby("categoria")
    return {
        "alcance": "Evaluación descriptiva sobre inferencias fijadas. Los marcadores y el diccionario son referencias indirectas.",
        "modelo": METADATOS,
        "integridad": {"letras": len(corpus), "clubes": int(corpus["club_id"].nunique()),
                       "huella_textos_sha256": huella, "letras_con_salida_nli": len(afecto),
                       "letras_procesadas_ner": int(registro.loc[registro["clave"].eq(clave_ner[0]) &
                                                                 registro["configuracion"].eq("ner_" + clave_ner[1]), "n_textos"].item()),
                       "letras_enlazadas_catalogo": len(corpus), "puntuaciones": int(afecto.size),
                       "configuraciones_registradas": len(registro)},
        "seleccion_nli": {"ranking": ranking[[*campos, "auc_lexica_media", "marcadores_evaluables", "etiquetas_informativas",
                                              "saturadas", "casi_vacias", "rango_medio"]].to_dict("records"),
                          "ganadoras_al_omitir_un_criterio": criterios},
        "perfil_afectivo": {"mediana_activas": float(activa.sum(axis=1).median()),
                            "perfiles_distintos": len(activa.drop_duplicates()),
                            "sin_activaciones": int((~activa.any(axis=1)).sum()),
                            "prevalencia": activa.mean().sort_values(ascending=False).to_dict(),
                            "sensibilidad_umbral": sensibilidad_nli(afecto).to_dict("records")},
        "comparacion_linea_base": comparar_con_linea_base(afecto, base, presencia, corpus["club_id"], remuestras),
        "coexistencia_por_polaridad": coexistencia.to_dict("index"),
        "euforia_por_region": por_region.to_dict("index"),
        "entidades": {"menciones": len(menciones), "letras_con_menciones": int(menciones["cantico_id"].nunique()),
                      "menciones_enlazadas": int(enlazar(menciones, referencias)["referente_diccionario"].notna().sum()),
                      "cortan_palabra": int(menciones["corta_palabra"].sum()),
                      "solapamiento_diccionario": solapamiento["recuperadas"].agg(menciones="size", recuperadas="sum").to_dict("index")},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=DESTINO / "corpus_modelamiento.csv")
    parser.add_argument("--salida", type=Path, default=DESTINO / "evaluacion_final.json")
    parser.add_argument("--remuestras", type=int, default=2000)
    parser.add_argument("--url", help="URL base de una API en ejecución para verificar paridad HTTP.")
    parser.add_argument("--repeticiones", type=int, choices=range(1, 11), default=1, metavar="N")
    args = parser.parse_args()
    if args.remuestras < 100:
        parser.error("Use al menos 100 remuestras para estimar percentiles.")
    clave = os.getenv("TDSP_API_KEY")
    if args.url and not clave:
        parser.error("Defina TDSP_API_KEY para verificar la API.")
    try:
        resultado = evaluar(args.corpus, args.remuestras)
        if args.url:
            resultado["paridad_http"] = verificar(base_valida(args.url), args.corpus, args.repeticiones, clave,
                                                  os.getenv("TDSP_ID_TOKEN"))
        contenido = json.dumps(resultado, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        escritura_atomica(args.salida, contenido.encode("utf-8"))
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Falló la evaluación: {error}\n")
    print(f"Evaluadas {resultado['integridad']['letras']} letras. Evidencia en {args.salida}.")


if __name__ == "__main__":
    main()
