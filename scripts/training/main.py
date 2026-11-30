"""Entrena el diagnóstico regional y evalúa los candidatos de afecto y entidades."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.metrics import cohen_kappa_score

from canticos_futbol.evaluation.perfiles import analizar_perfiles
from canticos_futbol.evaluation.semantica import (
    UMBRAL, activaciones, coherencia_tipificacion, comparar_emociones, comparar_ner,
    comparar_zero_shot, contraste_nli, correlacion_afecto, marcadores, perfiles_emocion, polaridad,
    sensibilidad_ner, sensibilidad_nli, sensibilidad_rangos,
)
from canticos_futbol.models.configuracion import CONFIG, DESTINO, evidencia, guardar_json, huella_textos, leer_corpus
from canticos_futbol.models.inferencia import cargar_modelo, ejecutar_candidatos, nli_pares
from canticos_futbol.models.referentes import enlazar, menciones_diccionario
from canticos_futbol.training.region import evaluar_region
from scripts.preprocessing.main import DESTINO as FASE2
from scripts.preprocessing.main import leer_stopwords

MODELOS = CONFIG["modelos"]
DIMENSIONES = CONFIG["ner"]["categorias_tipificacion"]
CLAVES = {ficha["id"]: clave for clave, ficha in MODELOS.items()}


def cargar_evidencia(textos):
    if len(textos) != CONFIG["entrada"]["n_canticos"]:
        raise ValueError("La evidencia de inferencia corresponde al corte de 550 cánticos.")
    with np.load(evidencia("puntuaciones.npz"), allow_pickle=False) as datos:
        if datos["cantico_id"].tolist() != textos.index.tolist():
            raise ValueError("El índice del corpus difiere de la evidencia de inferencia.")
        matrices = {}
        for nombre in datos.files:
            if nombre == "cantico_id" or nombre.endswith("__etiquetas"):
                continue
            clave = tuple(nombre.split("__")) if "__" in nombre else nombre
            matrices[clave] = pd.DataFrame(datos[nombre], index=textos.index, columns=datos[nombre + "__etiquetas"])
    ner = pd.read_csv(evidencia("ner.csv.gz"), keep_default_na=False)
    entidades = {tuple(g.split("|")): t.drop(columns="configuracion_ner").reset_index(drop=True)
                 for g, t in ner.groupby("configuracion_ner", sort=False)}
    registro = pd.read_csv(evidencia("registro_inferencia.csv"))
    return matrices, entidades, registro


def validar(matrices, entidades, registro, corpus):
    modelos = {k[0] if isinstance(k, tuple) else k for k in matrices} | {k[0] for k in entidades}
    if modelos != set(MODELOS) or len(matrices) != 16 or len(entidades) != 6 or len(registro) != 18:
        raise ValueError("Faltan candidatos o configuraciones de inferencia.")
    if not registro["n_textos"].eq(len(corpus)).all() or registro.duplicated(["clave", "configuracion"]).any():
        raise ValueError("El registro de inferencia tiene configuraciones incompletas o repetidas.")
    for clave, grupo in registro.groupby("clave"):
        ficha = MODELOS[clave]
        if not grupo["revision"].eq(ficha["revision"]).all() or not grupo["modelo"].eq(ficha["id"]).all():
            raise ValueError(f"Revisión de modelo incompatible: {clave}.")
    for clave, tabla in matrices.items():
        valores = tabla.to_numpy()
        if (not tabla.index.equals(corpus.index) or not tabla.columns.is_unique
                or not np.isfinite(valores).all() or (valores < 0).any() or (valores > 1).any()):
            raise ValueError(f"Puntuaciones no alineadas o inválidas: {clave}.")
        if isinstance(clave, tuple):
            if set(tabla.columns) != set(CONFIG["zero_shot"]["formulaciones"][clave[1]]):
                raise ValueError(f"Taxonomía NLI incompatible: {clave}.")
        elif CONFIG["agregacion_clasificadores"][clave] == "media_ponderada":
            if not np.allclose(valores.sum(axis=1), 1, atol=1e-6):
                raise ValueError(f"La distribución no suma uno: {clave}.")
    for clave, tabla in entidades.items():
        if not tabla["cantico_id"].isin(corpus.index).all() or not tabla["puntuacion"].between(0, 1).all():
            raise ValueError(f"Entidades fuera de rango: {clave}.")


def tipificar(entidades, textos, dispositivo, lote):
    claves = ["cantico_id", "inicio", "fin", "tipo"]
    columnas = [f"p_{d}" for d in DIMENSIONES]
    if dispositivo is None:
        archivo = pd.read_csv(evidencia("tipificacion.csv.gz"), keep_default_na=False).set_index(claves)
        indice = pd.MultiIndex.from_frame(entidades[claves])
        if not archivo.index.is_unique or len(indice) != len(archivo) or set(indice) != set(archivo.index):
            raise ValueError("La tipificación congelada corresponde a otras menciones.")
        valores = archivo.loc[indice, columnas].to_numpy()
    elif entidades.empty:
        valores = np.empty((0, len(columnas)))
    else:
        seleccion = CONFIG["zero_shot"]["seleccion"]
        tokenizador, modelo, longitud = cargar_modelo(CLAVES[seleccion["modelo"]], dispositivo)
        premisas, hipotesis = [], []
        for cid, inicio, mencion in entidades[["cantico_id", "inicio", "mencion"]].itertuples(index=False):
            texto = textos[cid]
            lineas = texto.split("\n")
            i = texto[:inicio].count("\n")
            contexto = "\n".join(lineas[max(0, i - 1):i + 2]).strip()
            premisas.extend([contexto] * len(DIMENSIONES))
            hipotesis.extend(f"En este cántico, «{mencion}» es {d}." for d in DIMENSIONES.values())
        # La representación conserva el contexto de tres versos. Se valida la longitud de cada par.
        pares = nli_pares(modelo, tokenizador, longitud, premisas, hipotesis, lote)
        valores = pares[seleccion["regla"]].reshape(len(entidades), len(columnas))
    puntuaciones = pd.DataFrame(valores, columns=columnas, index=entidades.index)
    if not (np.isfinite(valores).all() and (valores >= 0).all() and (valores <= 1).all()):
        raise ValueError("Puntuaciones de tipificación inválidas.")
    tipos = puntuaciones.idxmax(axis=1).str.removeprefix("p_") if len(puntuaciones) else pd.Series(dtype="str")
    puntos = puntuaciones.max(axis=1)
    tipos = tipos.where(puntos.ge(CONFIG["ner"]["umbral_tipificacion"]), "sin_tipo_claro")
    return entidades.join(puntuaciones).assign(tipo_dominio=tipos, puntuacion_tipo_dominio=puntos)


def exportar_resultados(destino, corpus, seleccionadas, entidades, referencia, configuracion):
    sent, emociones, afecto, activa = seleccionadas
    grupos = {cid: tabla.to_dict("records") for cid, tabla in entidades.groupby("cantico_id")}
    grupos_ref = {cid: tabla.to_dict("records") for cid, tabla in referencia.groupby("cantico_id")}
    columnas_ent = ["inicio", "fin", "mencion", "tipo", "puntuacion", "tipo_dominio",
                    "puntuacion_tipo_dominio", "referente_diccionario", "relacion_diccionario"]
    columnas_ref = ["inicio", "fin", "mencion", "categoria", "referente", "relacion"]
    registros = []
    for fila in corpus.itertuples():
        cid = fila.Index
        entradas = afecto.loc[cid].to_dict()
        registros.append({
            "cantico_id": cid, "club_id": fila.club_id, "region": fila.region, "fuente": fila.fuente,
            "texto_modelo": fila.texto_modelo,
            "polaridad": {"etiqueta": sent.loc[cid].idxmax(), "puntuaciones": sent.loc[cid].to_dict()},
            "emociones_especializadas": {e: v for e, v in emociones.loc[cid].items() if activa.at[cid, e]},
            "dimensiones": {d: {k.split(":", 1)[1]: v for k, v in entradas.items()
                                if k.startswith(d + ":") and v >= UMBRAL}
                            for d in ("emocional", "identidad", "rival", "funcion")},
            "entidades": [{c: fila[c] if pd.notna(fila[c]) else None for c in columnas_ent}
                          for fila in grupos.get(cid, [])],
            "referentes": [{c: fila[c] for c in columnas_ref} for fila in grupos_ref.get(cid, [])],
            "modelos": configuracion,
        })
    lineas = [json.dumps(fila, ensure_ascii=False, allow_nan=False) for fila in registros]
    (destino / "representacion_por_cantico.jsonl").write_text("\n".join(lineas) + "\n", encoding="utf-8")
    tabla = pd.concat([corpus[["club_id", "region", "fuente"]],
                       sent.add_prefix("polaridad|"), emociones.add_prefix("emociones|"),
                       afecto.add_prefix("nli|")], axis=1)
    tabla.to_csv(destino / "puntuaciones_por_cantico.csv")


def modelar(destino=DESTINO, dispositivo=None, lote=16, cache_nltk=FASE2 / "recursos_nltk"):
    corpus = leer_corpus(destino / "corpus_modelamiento.csv")
    if huella_textos(corpus) != CONFIG["entrada"]["huella_sha256"]:
        raise ValueError("La entrada difiere del corpus documentado.")
    textos = corpus["texto_modelo"]
    if dispositivo:
        matrices, ner, registro = ejecutar_candidatos(textos, dispositivo, lote)
    else:
        matrices, ner, registro = cargar_evidencia(textos)
    validar(matrices, ner, registro, corpus)
    region = evaluar_region(corpus, destino)
    presencia = marcadores(textos)
    referencia = menciones_diccionario(corpus)
    sent, acuerdo, cruce = polaridad(matrices, presencia, registro)
    nli = comparar_zero_shot(matrices, presencia, registro)
    seleccion = CONFIG["zero_shot"]["seleccion"]
    clave_nli = (CLAVES[seleccion["modelo"]], seleccion["formulacion"], seleccion["regla"])
    afecto = matrices[clave_nli]
    emociones = comparar_emociones(matrices, presencia, afecto)
    entidades, diagnosticos = comparar_ner(ner, corpus, referencia, leer_stopwords(cache_nltk), registro)
    clave_ner = (CLAVES[CONFIG["ner"]["modelo"]], CONFIG["ner"]["estrategia"])
    variantes_ner = sensibilidad_ner(diagnosticos[clave_ner], referencia)
    tabla_ner = diagnosticos[clave_ner]
    final_ner = tabla_ner.loc[tabla_ner["puntuacion"].ge(CONFIG["ner"]["umbral"])].reset_index(drop=True)
    final_ner = tipificar(enlazar(final_ner, referencia), textos, dispositivo, lote)
    coherencia = coherencia_tipificacion(final_ner)
    clave_sent = CLAVES[CONFIG["baseline_seleccionado"]]
    clave_emo = CLAVES[CONFIG["emocion_especializada_seleccionada"]]
    semantica = {
        "polaridad": MODELOS[clave_sent],
        "emociones": {**MODELOS[clave_emo], "umbral": UMBRAL},
        "dimensiones": {**MODELOS[clave_nli[0]], **seleccion, "umbral": UMBRAL, "agregacion": "maximo"},
        "entidades": {**MODELOS[clave_ner[0]], "estrategia": clave_ner[1], "umbral": CONFIG["ner"]["umbral"],
                      "umbral_tipificacion": CONFIG["ner"]["umbral_tipificacion"]},
    }
    exportar_resultados(destino, corpus, (matrices[clave_sent], matrices[clave_emo], afecto,
                                         activaciones(clave_emo, matrices[clave_emo])),
                        final_ner, referencia, semantica)
    activa_nli = afecto.ge(UMBRAL)
    prevalencias = activa_nli.sum().sort_values(ascending=False).rename("canticos").to_frame()
    prevalencias["porcentaje"] = prevalencias["canticos"] / len(corpus) * 100
    prevalencias.index.name = "etiqueta"
    por_region = activa_nli.join(corpus["region"]).groupby("region").mean()
    por_region.insert(0, "n", corpus["region"].value_counts())
    identidad = activa_nli[["emocional:amor", "emocional:orgullo", "identidad:pertenencia", "identidad:lealtad",
                           "funcion:alentar"]].any(axis=1)
    antagonismo = activa_nli[["rival:hostilidad", "rival:burla", "rival:provocación", "funcion:insultar"]].any(axis=1)
    coocurre = pd.DataFrame({"polaridad": matrices[clave_sent].idxmax(axis=1), "afecto_propio": identidad,
                             "antagonismo": antagonismo, "ambos": identidad & antagonismo})
    coocurre = coocurre.groupby("polaridad").agg(n=("ambos", "size"), afecto_propio=("afecto_propio", "sum"),
                                                antagonismo=("antagonismo", "sum"), ambos=("ambos", "sum"))
    conceptos, riqueza, acuerdo_emocion, umbrales_go = perfiles_emocion(matrices, afecto)
    correlacion, grupos_afecto = correlacion_afecto(afecto)
    perfiles = analizar_perfiles(corpus, afecto, final_ner, referencia)
    valencia = activa_nli.groupby(matrices[clave_sent].idxmax(axis=1).rename("polaridad")).mean().mul(100)
    rho_negativo = afecto.corrwith(matrices[clave_sent]["negativo"], method="spearman").rename("rho_negativo")
    comparaciones = {
        **perfiles,
        "sensibilidad_seleccion": sensibilidad_rangos(nli, emociones, entidades),
        "nli_contraste": contraste_nli(matrices, clave_nli, nli).reset_index(),
        "conceptos_emocion": conceptos.reset_index(), "riqueza_emocion": riqueza,
        "acuerdo_emocion": acuerdo_emocion, "umbrales_goemotions": umbrales_go.reset_index(),
        "correlacion_etiquetas": correlacion.rename_axis("etiqueta").reset_index(),
        "correlacion_grupos": grupos_afecto.rename_axis("grupo").reset_index(),
        "valencia_afecto": valencia.reset_index(), "rho_negatividad": rho_negativo.rename_axis("etiqueta").reset_index(),
        "polaridad": sent, "polaridad_acuerdo": cruce, "emociones": emociones, "zero_shot": nli, "ner": entidades,
        "sensibilidad_nli": sensibilidad_nli(afecto), "sensibilidad_ner": variantes_ner,
        "prevalencias": prevalencias, "prevalencias_region": por_region, "coocurrencias": coocurre,
        "coherencia_tipificacion": coherencia, "entidades_finales": final_ner,
        "tipo_segun_diccionario": pd.crosstab(final_ner["categoria_diccionario"], final_ner["tipo_dominio"]).reset_index(),
        "referentes": referencia, "registro": registro,
        "marcadores": pd.DataFrame({"canticos": presencia.sum(), "sin_marcador": len(presencia) - presencia.sum()})
        .rename_axis("etiqueta"),
    }
    for nombre, tabla in comparaciones.items():
        tabla.to_csv(destino / f"{nombre}.csv", index=nombre in {"polaridad_acuerdo", "prevalencias", "prevalencias_region", "marcadores", "coocurrencias"})
    primer_nli = tuple(nli.iloc[0][["clave", "formulacion", "regla"]])
    primer_ner = tuple(entidades.iloc[0][["clave", "estrategia"]])
    resumen = {
        "modo": dispositivo or "evidencia", "n_canticos": len(corpus), "modelos_evaluados": len(MODELOS),
        "configuraciones_evaluadas": len(registro), "huella_textos": huella_textos(corpus),
        "mejor_diagnostico_regional": region.iloc[0].to_dict(), "acuerdo_polaridad": acuerdo,
        "acuerdo_ekman_kappa": float(cohen_kappa_score(
            matrices["emo_robertuito"].idxmax(axis=1), matrices["emo_xlmt_es"].idxmax(axis=1))),
        "controles": {
            "corte_alineado": True, "configuraciones_completas": True,
            "puntuaciones_y_posiciones_validas": True,
            "ranking_polaridad_reproduce_seleccion": sent.iloc[0]["clave"] == clave_sent,
            "ranking_nli_reproduce_seleccion": primer_nli == clave_nli,
            "ranking_ner_reproduce_seleccion": primer_ner == clave_ner,
            "ranking_emociones_reproduce_seleccion": emociones.iloc[0]["clave"] == clave_emo,
        },
        "perfiles_nli_distintos": len(activa_nli.drop_duplicates()),
        "mediana_etiquetas_nli": float(activa_nli.sum(axis=1).median()),
        "rho_longitud_etiquetas_nli": float(spearmanr(corpus["n_tokens_modelo"], activa_nli.sum(axis=1)).statistic),
        "sin_etiquetas_nli": int((~activa_nli.any(axis=1)).sum()),
        "n_entidades": len(final_ner), "canticos_con_entidades": int(final_ner["cantico_id"].nunique()),
        "entidades_enlazadas": int(final_ner["referente_diccionario"].notna().sum()),
        "referentes": {c: int(n) for c, n in referencia["categoria"].value_counts().items()},
        "seleccion": semantica,
    }
    guardar_json(destino / "modelamiento.json", resumen)
    return resumen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destino", type=Path, default=DESTINO, help="Carpeta de las matrices extraídas y las salidas.")
    parser.add_argument("--reinferir", choices=["cpu", "cuda", "mps"], metavar="DISPOSITIVO")
    parser.add_argument("--lote", type=int, default=16)
    args = parser.parse_args()
    if args.lote < 1:
        parser.error("--lote debe ser positivo")
    resumen = modelar(args.destino, args.reinferir, args.lote)
    print(f"{resumen['n_canticos']} cánticos, {resumen['configuraciones_evaluadas']} corridas de candidatos, "
          f"{resumen['n_entidades']} entidades seleccionadas. Modo: {resumen['modo']}.")


if __name__ == "__main__":
    main()
