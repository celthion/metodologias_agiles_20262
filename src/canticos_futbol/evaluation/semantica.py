"""Controles internos de afecto y referentes sin usar marcadores como verdad humana."""

import numpy as np
import pandas as pd
from scipy.stats import kendalltau, spearmanr
from sklearn.metrics import cohen_kappa_score, roc_auc_score

from canticos_futbol.models.configuracion import CONFIG
from canticos_futbol.models.inferencia import ETIQUETAS_ES
from canticos_futbol.models.referentes import cobertura, normalizar_alineado

# Correspondencia entre las etiquetas de cada modelo y los conceptos
# emocionales del proyecto. Solo se enlazan equivalencias directas.
CONCEPTOS_EMOCION = {
    "alegría": {"emo_robertuito": "alegría", "emo_xlmt_es": "alegría", "emo_goemotions": "alegría", "emo_tabularis": "alegría"},
    "euforia": {"emo_goemotions": "entusiasmo"},
    "amor": {"emo_goemotions": "amor", "emo_tabularis": "amor"},
    "orgullo": {"emo_goemotions": "orgullo"},
    "esperanza": {"emo_goemotions": "optimismo"},
    "tristeza": {"emo_robertuito": "tristeza", "emo_xlmt_es": "tristeza", "emo_goemotions": "tristeza", "emo_tabularis": "tristeza"},
    "frustración": {"emo_goemotions": "decepción", "emo_tabularis": "frustración"},
    "ira": {"emo_robertuito": "ira", "emo_xlmt_es": "ira", "emo_goemotions": "ira", "emo_tabularis": "ira"},
    "miedo": {"emo_robertuito": "miedo", "emo_xlmt_es": "miedo", "emo_goemotions": "miedo", "emo_tabularis": "miedo"},
    "desprecio": {"emo_tabularis": "desprecio"},
    "disgusto": {"emo_robertuito": "asco", "emo_xlmt_es": "asco", "emo_goemotions": "asco", "emo_tabularis": "asco"},
}
ETIQUETA_RESIDUAL = {"emo_robertuito": "otras", "emo_xlmt_es": "otras", "emo_goemotions": "neutral", "emo_tabularis": "neutral"}
# Interjecciones y fórmulas de aliento frecuentes (sección 10.7) que no son
# nombres propios; junto con stopwords y formas de uno o dos caracteres
# permiten estimar ruido evidente sin anotar manualmente las predicciones.
FORMULAS_NO_ENTIDAD = {
    "dale", "vamos", "vamo", "ve", "vos", "ole", "olé", "oh", "eh", "ah", "uh", "ay",
    "la", "lo", "le", "da", "ro", "ti", "yo", "hi", "ver", "campeón", "campeon",
    "banda", "hinchada", "ooh", "ohh", "lalala", "lala",
}
REFERENTES_PERSONALES_FASE1 = {
    "CAN0138": "juan pablo angel", "CAN0161": "galeano", "CAN0163": "macnelly torres",
    "CAN0205": "uruguayo", "CAN0420": "omar",
}

UMBRAL = CONFIG["zero_shot"]["umbral"]
CRITERIOS_NLI = {"auc_lexica_media": True, "acuerdo_intermodelo_rho": True, "etiquetas_informativas": True}
DESEMPATE_NLI = ("hipotesis_repetidas", "segundos")
CRITERIOS_EMOCION = {c: True for c in ["conceptos_cubiertos", "auc_lexica_media", "no_residual_pct",
                                       "acuerdo_con_zero_shot_rho"]}
CRITERIOS_NER = {
    "cobertura_clubes_pct": True, "cobertura_clubes_mayusculas_pct": True,
    "cobertura_territorios_pct": True, "territorios_como_loc_pct": True, "personas": True,
    "ruido_evidente_pct": False, "corta_palabra_pct": False, "cruza_linea_pct": False,
}


def marcadores(textos):
    normalizados = textos.map(normalizar_alineado)
    return pd.DataFrame({etiqueta: normalizados.str.contains(patron, regex=True)
                         for etiqueta, patron in CONFIG["marcadores_lexicos"].items()})


def auc(puntos, presencia):
    if min(presencia.sum(), (~presencia).sum()) < 10:
        return np.nan
    return roc_auc_score(presencia, puntos)


def ordenar(tabla, criterios, desempates=()):
    rangos = pd.DataFrame({campo: tabla[campo].rank(ascending=not mayor, method="average")
                           for campo, mayor in criterios.items()})
    return tabla.assign(rango_medio=rangos.mean(axis=1)).sort_values(["rango_medio", *desempates]).reset_index(drop=True)


def polaridad(matrices, presencia, registro):
    etiquetas, filas = {}, []
    for clave in CONFIG["agregacion_clasificadores"]:
        if not clave.startswith("sent_"):
            continue
        tabla = matrices[clave]
        pred = tabla.idxmax(axis=1)
        etiquetas[clave] = pred
        aucs = {
            "auc_insultos": auc(tabla["negativo"], presencia["funcion:insultar"]),
            "auc_amor": auc(tabla["positivo"], presencia["emocional:amor"]),
            "auc_alegria": auc(tabla["positivo"], presencia["emocional:alegría"]),
        }
        filas.append({"clave": clave, **{e: int(pred.eq(e).sum()) for e in ["negativo", "neutral", "positivo"]},
                      "confianza_mediana": tabla.max(axis=1).median(), **aucs,
                      "auc_media": np.nanmean(list(aucs.values())),
                      "textos_fragmentados": int(registro.query("clave == @clave")["textos_fragmentados"].iloc[0])})
    a, b = etiquetas["sent_robertuito"], etiquetas["sent_xlmt"]
    acuerdo = {"exacto": float(a.eq(b).mean()), "kappa": float(cohen_kappa_score(a, b))}
    return pd.DataFrame(filas).sort_values("auc_media", ascending=False), acuerdo, pd.crosstab(a, b)


def _tiempo(registro, clave, nombre):
    return float(registro.loc[(registro["clave"] == clave) & (registro["configuracion"] == nombre), "segundos"].iloc[0])


def comparar_zero_shot(matrices, presencia, registro):
    nli = {k: v for k, v in matrices.items() if isinstance(k, tuple)}
    claves = sorted({k[0] for k in nli})
    filas = []
    for (clave, nombre, regla), tabla in nli.items():
        hipotesis = CONFIG["zero_shot"]["formulaciones"][nombre]
        prevalencia = tabla.ge(UMBRAL).mean()
        alternativas = [nli.get((c, nombre, regla), nli[c, nombre, "implicacion_vs_resto"]) for c in claves if c != clave]
        acuerdo = np.mean([tabla.corrwith(otra, method="spearman").mean() for otra in alternativas])
        aucs = {e: auc(tabla[e], presencia[e]) for e in presencia.columns}
        filas.append({
            "clave": clave, "formulacion": nombre, "regla": regla,
            "auc_lexica_media": np.nanmean(list(aucs.values())),
            "marcadores_evaluables": sum(np.isfinite(x) for x in aucs.values()),
            "auc_mayor_0_6": sum(x > 0.6 for x in aucs.values()),
            "prevalencia_media_pct": prevalencia.mean() * 100,
            "zona_0_4_a_0_6_pct": ((tabla >= 0.4) & (tabla <= 0.6)).to_numpy().mean() * 100,
            "rho_desprecio_emocional_y_rival": tabla["emocional:desprecio"].corr(tabla["rival:desprecio"], method="spearman"),
            "etiquetas_informativas": int(prevalencia.between(0.02, 0.95).sum()),
            "casi_vacias": int(prevalencia.lt(0.02).sum()), "saturadas": int(prevalencia.gt(0.95).sum()),
            "mediana_etiquetas": float(tabla.ge(UMBRAL).sum(axis=1).median()),
            "acuerdo_intermodelo_rho": acuerdo, "hipotesis_repetidas": len(hipotesis) - len(set(hipotesis.values())),
            "segundos": _tiempo(registro, clave, f"zs_{nombre}"),
            **{f"auc {e}": v for e, v in aucs.items()},
        })
    return ordenar(pd.DataFrame(filas), CRITERIOS_NLI, DESEMPATE_NLI)


def sensibilidad_nli(tabla):
    base = tabla.ge(UMBRAL).mean()
    filas = []
    for umbral in (0.3, 0.4, 0.5, 0.6, 0.7):
        activa = tabla.ge(umbral)
        filas.append({"umbral": umbral, "etiquetas_media": activa.sum(axis=1).mean(),
                      "sin_etiquetas": int((~activa.any(axis=1)).sum()),
                      "kendall_frente_a_0_5": kendalltau(base, activa.mean()).statistic})
    return pd.DataFrame(filas)


def activaciones(clave, tabla):
    if CONFIG["agregacion_clasificadores"][clave] == "media_ponderada":
        return pd.get_dummies(tabla.idxmax(axis=1)).reindex(columns=tabla.columns, fill_value=False)
    if clave == "emo_goemotions":
        umbrales = {ETIQUETAS_ES[k]: v for k, v in CONFIG["umbrales_goemotions_ficha"].items()}
        return tabla.ge(pd.Series(umbrales).loc[tabla.columns])
    return tabla.ge(UMBRAL)


def comparar_emociones(matrices, presencia, seleccion_nli):
    filas = []
    for clave, residual in ETIQUETA_RESIDUAL.items():
        tabla = matrices[clave]
        activa = activaciones(clave, tabla)
        equivalencias = {c: m[clave] for c, m in CONCEPTOS_EMOCION.items() if clave in m}
        aucs = {c: auc(tabla[e], presencia[f"emocional:{c}"]) for c, e in equivalencias.items()
                if f"emocional:{c}" in presencia}
        acuerdo = np.mean([spearmanr(tabla[e], seleccion_nli[f"emocional:{c}"]).statistic
                           for c, e in equivalencias.items()])
        filas.append({"clave": clave, "etiquetas": tabla.shape[1], "etiquetas_usadas": int(activa.any().sum()),
                      "conceptos_cubiertos": len(equivalencias), "auc_lexica_media": np.nanmean(list(aucs.values())),
                      "no_residual_pct": float((~tabla.idxmax(axis=1).eq(residual)).mean() * 100),
                      "sin_emocion_no_residual_pct": float((~activa.drop(columns=residual).any(axis=1)).mean() * 100),
                      "acuerdo_con_zero_shot_rho": acuerdo, **{f"auc {e}": v for e, v in aucs.items()}})
    return ordenar(pd.DataFrame(filas), CRITERIOS_EMOCION)


def diagnosticar_menciones(tabla, textos, stopwords):
    tabla = tabla.copy()
    cortadas = []
    for cid, a, b, mencion in tabla[["cantico_id", "inicio", "fin", "mencion"]].itertuples(index=False):
        texto = textos[cid]
        if not 0 <= a < b <= len(texto) or texto[a:b] != mencion:
            raise ValueError(f"Posición NER inválida en {cid}.")
        cortadas.append((a > 0 and texto[a - 1].isalnum()) or (b < len(texto) and texto[b].isalnum()))
    normalizada = tabla["mencion"].map(normalizar_alineado)
    tabla["corta_palabra"] = cortadas
    tabla["cruza_linea"] = tabla["mencion"].str.contains("\n", regex=False)
    formulas = {normalizar_alineado(f) for f in FORMULAS_NO_ENTIDAD}
    tabla["ruido_evidente"] = normalizada.isin(formulas | stopwords) | normalizada.str.len().le(2)
    return tabla


def comparar_ner(entidades, corpus, referencia, stopwords, registro):
    clubes = referencia.query("categoria == 'club'")
    territorios = referencia.query("categoria == 'territorio'")
    mayus = clubes["cantico_id"].map(corpus["proporcion_tokens_mayusculas"].ge(0.5))
    filas, diagnosticos = [], {}
    for (clave, estrategia), datos in entidades.items():
        tabla = diagnosticar_menciones(datos, corpus["texto_modelo"], stopwords)
        diagnosticos[clave, estrategia] = tabla
        c, t = cobertura(tabla, clubes), cobertura(tabla, territorios)
        personas = sum(tabla.loc[(tabla["cantico_id"] == cid) & (tabla["tipo"] == "PER"), "mencion"]
                       .map(normalizar_alineado).str.contains(nombre.split()[0], regex=False).any()
                       for cid, nombre in REFERENTES_PERSONALES_FASE1.items())
        filas.append({"clave": clave, "estrategia": estrategia, "entidades": len(tabla),
                      "canticos": int(tabla["cantico_id"].nunique()),
                      "corta_palabra_pct": tabla["corta_palabra"].mean() * 100,
                      "cruza_linea_pct": tabla["cruza_linea"].mean() * 100,
                      "ruido_evidente_pct": tabla["ruido_evidente"].mean() * 100,
                      "cobertura_clubes_pct": c.notna().mean() * 100,
                      "cobertura_clubes_mayusculas_pct": c[mayus].notna().mean() * 100,
                      "cobertura_territorios_pct": t.notna().mean() * 100,
                      "territorios_como_loc_pct": t.dropna().eq("LOC").mean() * 100,
                      "personas": personas, "segundos": _tiempo(registro, clave, f"ner_{estrategia}")})
    return ordenar(pd.DataFrame(filas), CRITERIOS_NER, ["segundos"]), diagnosticos


def sensibilidad_ner(tabla, referencia):
    grupos = {cat: referencia.query("categoria == @cat") for cat in ("club", "territorio")}
    filas = []
    for umbral in (0.0, 0.5, 0.6, 0.7, 0.8, 0.9):
        filtro = tabla.loc[tabla["puntuacion"] >= umbral]
        filas.append({"umbral": umbral, "entidades": len(filtro), "ruido_pct": filtro["ruido_evidente"].mean() * 100,
                      **{c: cobertura(filtro, grupo).notna().mean() * 100 for c, grupo in grupos.items()}})
    metricas = pd.DataFrame(filas)
    total = metricas["club"] + metricas["territorio"]
    return metricas.assign(perdida_cobertura_pts=total.iloc[0] - total)


def coherencia_tipificacion(entidades):
    enlazadas = entidades.dropna(subset=["categoria_diccionario"])
    filas = []
    for categoria, grupo in enlazadas.groupby("categoria_diccionario"):
        estricta = grupo["tipo_dominio"].eq(categoria)
        ampliada = grupo["tipo_dominio"].isin(["club", "organizacion", "hinchada", "animal_simbolo"]) if categoria == "club" else estricta
        filas.append({"categoria": categoria, "enlaces": len(grupo), "estricta": estricta.mean(), "ampliada": ampliada.mean()})
    return pd.DataFrame(filas)


def sensibilidad_rangos(nli, emociones, ner):
    """Repite la selección omitiendo un criterio a la vez."""
    filas = []
    familias = [
        ("NLI", nli, CRITERIOS_NLI, DESEMPATE_NLI, ["clave", "formulacion", "regla"]),
        ("Emocion", emociones, CRITERIOS_EMOCION, (), ["clave"]),
        ("NER", ner, CRITERIOS_NER, ("segundos",), ["clave", "estrategia"]),
    ]
    for familia, tabla, criterios, desempate, campos in familias:
        variantes = {"completo": criterios, **{f"sin {c}": {k: v for k, v in criterios.items() if k != c}
                                                for c in criterios}}
        if familia == "NLI":
            variantes["completo + menos etiquetas activas"] = {**criterios, "mediana_etiquetas": False}
        for variante, reglas in variantes.items():
            ganadora = ordenar(tabla, reglas, desempate).iloc[0]
            filas.append({"familia": familia, "criterios": variante,
                          "ganadora": " | ".join(ganadora[campos]), "rango_medio": ganadora["rango_medio"]})
    return pd.DataFrame(filas)


def contraste_nli(matrices, clave, ranking):
    """Mantiene constante la formulación o el modelo en los contrastes por etiqueta."""
    modelo, formulacion, regla = clave
    elegida = matrices[clave]
    contraste = ranking.loc[ranking["clave"].ne(modelo), ["clave", "formulacion", "regla"]].iloc[0]
    otra = next(f for f in CONFIG["zero_shot"]["formulaciones"] if f != formulacion)
    alternativas = {"contraste": matrices[tuple(contraste)], "otra_formulacion": matrices[modelo, otra, regla]}
    for rival in sorted(set(ranking["clave"]) - {modelo}):
        clave_comparable = (rival, formulacion, regla)
        alternativas[rival] = matrices.get(clave_comparable, matrices[rival, formulacion, "implicacion_vs_resto"])
    salida = pd.DataFrame({
        "modelo_contraste": contraste["clave"], "formulacion_contraste": contraste["formulacion"],
        "regla_contraste": contraste["regla"],
        "prevalencia_pct": elegida.ge(UMBRAL).mean() * 100,
        "prevalencia_contraste_pct": alternativas["contraste"].ge(UMBRAL).mean() * 100,
        "q25": elegida.quantile(0.25), "mediana": elegida.median(), "q75": elegida.quantile(0.75),
        **{f"rho_{k}": elegida.corrwith(v, method="spearman") for k, v in alternativas.items()},
    })
    salida.index.name = "etiqueta"
    return salida


def perfiles_emocion(matrices, afecto):
    grupos = {clave: activaciones(clave, matrices[clave]) for clave in ETIQUETA_RESIDUAL}
    conceptos = pd.DataFrame({
        clave: {c: activa[e[clave]].mean() * 100 for c, e in CONCEPTOS_EMOCION.items() if clave in e}
        for clave, activa in grupos.items()
    }).reindex(CONCEPTOS_EMOCION)
    activa_nli = afecto.ge(UMBRAL)
    conceptos["zero_shot"] = [activa_nli[f"emocional:{c}"].mean() * 100 for c in conceptos.index]
    perfiles = pd.DataFrame([
        {"modelo": clave, "perfiles": len(tabla.drop_duplicates()), "etiquetas_posibles": tabla.shape[1],
         "media_activas": tabla.sum(axis=1).mean()}
        for clave, tabla in {**grupos, "zero_shot": activa_nli}.items()
    ])
    comparaciones = []
    for concepto, mapeo in CONCEPTOS_EMOCION.items():
        claves = list(mapeo)
        for i, a in enumerate(claves):
            for b in claves[i + 1:]:
                comparaciones.append({"concepto": concepto, "modelo_a": a, "modelo_b": b,
                                      "rho": matrices[a][mapeo[a]].corr(matrices[b][mapeo[b]], method="spearman")})
    acuerdan = pd.DataFrame(comparaciones)
    goemotions = matrices["emo_goemotions"]
    umbrales = pd.DataFrame({"segun_ficha_pct": grupos["emo_goemotions"].mean() * 100,
                            "segun_0_5_pct": goemotions.ge(0.5).mean() * 100}).rename_axis("emocion")
    return conceptos.rename_axis("concepto"), perfiles, acuerdan, umbrales


def correlacion_afecto(afecto):
    matriz = afecto.corr(method="spearman")
    grupos = {
        "emociones positivas": [f"emocional:{e}" for e in ("alegría", "euforia", "amor", "orgullo", "esperanza")],
        "emociones negativas": [f"emocional:{e}" for e in ("tristeza", "frustración", "ira", "miedo", "desprecio", "disgusto")],
        "identidad": [e for e in afecto if e.startswith("identidad:")],
        "rivalidad": [e for e in afecto if e.startswith("rival:")],
        "funciones de aliento": [f"funcion:{e}" for e in ("alentar", "celebrar", "reafirmar identidad", "recordar")],
        "funciones de antagonismo": [f"funcion:{e}" for e in ("provocar", "intimidar", "insultar")],
    }
    perfil = {g: {h: np.mean([matriz.at[a, b] for a in x for b in y if a != b]) for h, y in grupos.items()}
              for g, x in grupos.items()}
    return matriz, pd.DataFrame(perfil)
