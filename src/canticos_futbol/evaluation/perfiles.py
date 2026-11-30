"""Resultados descriptivos después de elegir los modelos de afecto y referentes."""

import numpy as np
import pandas as pd
from scipy.stats import false_discovery_control, norm, spearmanr

from canticos_futbol.evaluation.semantica import UMBRAL
from canticos_futbol.models.configuracion import RAIZ, SEMILLA
from canticos_futbol.models.referentes import cobertura, normalizar_alineado

ETIQUETAS_CLUB = [
    "emocional:orgullo", "emocional:amor", "emocional:euforia", "identidad:lealtad",
    "identidad:superioridad", "identidad:memoria colectiva", "rival:rivalidad",
    "rival:hostilidad", "funcion:alentar", "funcion:celebrar", "funcion:insultar",
]
ETIQUETAS_REFERENTE = [
    "emocional:orgullo", "emocional:amor", "emocional:ira", "emocional:desprecio",
    "identidad:pertenencia", "identidad:lealtad", "identidad:territorialidad", "identidad:superioridad",
    "rival:rivalidad", "rival:burla", "rival:provocación", "rival:hostilidad", "rival:amenaza",
    "funcion:alentar", "funcion:insultar", "funcion:intimidar",
]
VARIABLES_CLUB = ["titulos_liga_hasta_2026_I", "tasa_clasificacion", "promedio_asistencia_2025", "seguidores_instagram"]
RELACIONES = ["club_propio", "otro_club", "territorio_propio", "otro_territorio", "pais"]
GRUPOS_REFERENTE = ["club_propio", "otro_club", "territorio_propio", "autoridad", "tipo_persona", "tipo_animal_simbolo"]
MINIMO_CLUB = 15
REMUESTRAS = 2000


def wilson(k, n):
    z = norm.ppf(0.975)
    p = k / n
    den = 1 + z**2 / n
    centro = p + z**2 / (2 * n)
    error = z * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2))
    return (centro - error) / den, (centro + error) / den


def perfiles_geograficos(corpus, activas):
    """Resume prevalencias por letra, por club y bajo controles de composición."""
    filas = []
    for region, grupo in corpus.groupby("region"):
        actividad = activas.loc[grupo.index]
        n = len(actividad)
        k = actividad.sum()
        bajo, alto = wilson(k, n)
        filas.append(pd.DataFrame({
            "region": region, "n_canticos": n, "n_clubes": grupo["club_id"].nunique(), "activas": k,
            "micro_pct": k / n * 100, "wilson_inf_pct": bajo * 100, "wilson_sup_pct": alto * 100,
            "macro_club_pct": actividad.groupby(grupo["club_id"]).mean().mean() * 100,
        }).rename_axis("etiqueta").reset_index())
    regional = pd.concat(filas, ignore_index=True)
    micro = regional.pivot(index="etiqueta", columns="region", values="micro_pct")
    diferencias = micro.max(axis=1) - micro.min(axis=1)
    etiquetas = diferencias.nlargest(8).index
    terciles = pd.qcut(corpus["n_tokens_modelo"], 3, labels=["corta", "media", "larga"])
    pesos = terciles.value_counts(normalize=True)
    controles = []
    for region, grupo in corpus.groupby("region"):
        datos = activas.loc[grupo.index, etiquetas]
        fuente = grupo["fuente"].eq("Barrabrava.net")
        estratos = datos.groupby(terciles.loc[grupo.index], observed=False).mean().reindex(pesos.index)
        ponderada = estratos.mul(pesos, axis=0).sum(min_count=len(pesos))
        controles.append(pd.DataFrame({
            "region": region, "n_total": len(grupo), "n_barrabrava": int(fuente.sum()),
            "bruta_pct": datos.mean() * 100, "barrabrava_pct": datos.loc[fuente].mean() * 100,
            "estandarizada_pct": ponderada * 100,
            **{f"n_{t}": int(terciles.loc[grupo.index].eq(t).sum()) for t in pesos.index},
        }).rename_axis("etiqueta").reset_index())
    clubes = activas.groupby(corpus["club_id"]).mean().mul(100)
    clubes.insert(0, "n_canticos", corpus["club_id"].value_counts())
    clubes = corpus[["club_id", "nombre_corto", "region"]].drop_duplicates().set_index("club_id").join(clubes)
    fuentes = activas.groupby([corpus["region"], corpus["fuente"]]).mean().mul(100)
    fuentes.insert(0, "n_canticos", corpus.groupby(["region", "fuente"]).size())
    por_fuente = activas.groupby(corpus["fuente"]).mean().mul(100)
    por_fuente.insert(0, "n_canticos", corpus["fuente"].value_counts())
    return {"afecto_region": regional, "control_composicion": pd.concat(controles, ignore_index=True),
            "afecto_club": clubes.reset_index(), "afecto_region_fuente": fuentes.reset_index(),
            "afecto_fuente": por_fuente.reset_index()}


def indicadores_referentes(corpus, entidades, referencia):
    ids = corpus.index
    indicadores = pd.DataFrame(index=ids)
    for relacion in RELACIONES:
        indicadores[relacion] = ids.isin(referencia.loc[referencia["relacion"].eq(relacion), "cantico_id"])
    for campo, prefijo in (("tipo", "ner"), ("tipo_dominio", "tipo")):
        clases = ("PER", "LOC", "ORG", "MISC") if prefijo == "ner" else (
            "persona", "club", "hinchada", "territorio", "lugar", "animal_simbolo", "autoridad", "organizacion")
        for clase in clases:
            indicadores[f"{prefijo}_{clase}"] = ids.isin(entidades.loc[entidades[campo].eq(clase), "cantico_id"])
    autoridad = corpus["texto_modelo"].map(normalizar_alineado).str.contains(r"\b(?:policia\w*|tombo\w*|esmad)\b")
    indicadores["autoridad"] = autoridad | indicadores["tipo_autoridad"]
    indicadores["club_o_territorio_propio"] = indicadores["club_propio"] | indicadores["territorio_propio"]
    indicadores["n_entidades"] = entidades["cantico_id"].value_counts().reindex(ids, fill_value=0)
    return indicadores


def referentes_regionales(corpus, indicadores):
    filas, densidad = [], []
    for region, grupo in corpus.groupby("region"):
        datos = indicadores.loc[grupo.index].drop(columns="n_entidades")
        k, n = datos.sum(), len(datos)
        bajo, alto = wilson(k, n)
        filas.append(pd.DataFrame({"region": region, "n_canticos": n, "n_clubes": grupo["club_id"].nunique(),
                                   "activas": k, "porcentaje": k / n * 100,
                                   "wilson_inf_pct": bajo * 100, "wilson_sup_pct": alto * 100})
                    .rename_axis("referente").reset_index())
        total = int(indicadores.loc[grupo.index, "n_entidades"].sum())
        tokens = int(grupo["n_tokens_modelo"].sum())
        densidad.append({"region": region, "n_canticos": n, "entidades": total, "tokens": tokens,
                         "ner_por_1000_tokens": total / tokens * 1000})
    return pd.concat(filas, ignore_index=True), pd.DataFrame(densidad)


def diferencia_referentes(corpus, afecto, indicadores):
    """Contrasta medias con bootstrap por letra y por club, sobre los mismos datos."""
    rng = np.random.default_rng(SEMILLA)
    scores = afecto[ETIQUETAS_REFERENTE].to_numpy()
    clubes = pd.get_dummies(corpus["club_id"], dtype=float).to_numpy()
    n_clubes = clubes.shape[1]
    pesos_club = rng.multinomial(n_clubes, np.full(n_clubes, 1 / n_clubes), size=REMUESTRAS)
    filas = []
    for nombre in GRUPOS_REFERENTE:
        con = indicadores[nombre].to_numpy()
        a, b = scores[con], scores[~con]
        if min(len(a), len(b)) < 5:
            continue
        pesos_a = rng.multinomial(len(a), np.full(len(a), 1 / len(a)), size=REMUESTRAS)
        pesos_b = rng.multinomial(len(b), np.full(len(b), 1 / len(b)), size=REMUESTRAS)
        letras = (pesos_a @ a) / len(a) - (pesos_b @ b) / len(b)
        cuenta_a = pesos_club @ clubes[con].sum(axis=0)
        cuenta_b = pesos_club @ clubes[~con].sum(axis=0)
        validas = (cuenta_a > 0) & (cuenta_b > 0)
        media_a = pesos_club[validas] @ (clubes[con].T @ a) / cuenta_a[validas, None]
        media_b = pesos_club[validas] @ (clubes[~con].T @ b) / cuenta_b[validas, None]
        lo, hi = np.quantile(letras, [0.025, 0.975], axis=0)
        lo_c, hi_c = np.quantile(media_a - media_b, [0.025, 0.975], axis=0)
        filas.append(pd.DataFrame({
            "referente": nombre, "etiqueta": ETIQUETAS_REFERENTE, "n_con": len(a), "n_sin": len(b),
            "clubes_con": corpus.loc[con, "club_id"].nunique(), "media_con": a.mean(axis=0), "media_sin": b.mean(axis=0),
            "diferencia": a.mean(axis=0) - b.mean(axis=0), "letra_inf": lo, "letra_sup": hi,
            "club_inf": lo_c, "club_sup": hi_c, "club_remuestras_validas": int(validas.sum()),
            "letra_excluye_cero": (lo > 0) | (hi < 0), "club_excluye_cero": (lo_c > 0) | (hi_c < 0),
        }))
    return pd.concat(filas, ignore_index=True)


def perfil_entidades_y_red(corpus, afecto, entidades, referencia, catalogo):
    nombres = catalogo.set_index("club_id")["nombre_corto"]
    norma = entidades["mencion"].map(normalizar_alineado).str.replace(r"\s+", " ", regex=True).str.strip()
    entidad = entidades["referente_diccionario"].fillna(norma)
    filas = []
    por_entidad = entidades.assign(entidad=entidad.map(nombres).fillna(entidad)).drop_duplicates(["cantico_id", "entidad"])
    for nombre, grupo in por_entidad.groupby("entidad"):
        if len(grupo) >= 5:
            promedio = afecto.loc[grupo["cantico_id"], ETIQUETAS_REFERENTE].mean()
            filas.append({"entidad": nombre, "n_canticos": len(grupo), "tipo_mas_frecuente": grupo["tipo_dominio"].mode().iloc[0],
                          **(promedio - afecto[ETIQUETAS_REFERENTE].mean()).to_dict()})
    red = (referencia.query("relacion == 'otro_club'").drop_duplicates(["cantico_id", "referente"])
           .join(corpus["club_id"], on="cantico_id", validate="many_to_one")
           .groupby(["club_id", "referente"]).size().rename("canticos").reset_index())
    red["origen"] = red["club_id"].map(nombres)
    red["destino"] = red["referente"].map(nombres)
    return pd.DataFrame(filas).sort_values(["n_canticos", "entidad"], ascending=[False, True]), red


def correlaciones_contexto(corpus, activas, indicadores, catalogo):
    grupos = corpus["club_id"]
    perfil = activas[ETIQUETAS_CLUB].groupby(grupos).mean()
    claves = ["otro_club", "tipo_persona", "autoridad"]
    perfil = perfil.join(indicadores[claves].groupby(grupos).mean())
    perfil["ner_por_1000_tokens"] = (indicadores["n_entidades"].groupby(grupos).sum()
                                   / corpus["n_tokens_modelo"].groupby(grupos).sum() * 1000)
    perfil["n_canticos"] = grupos.value_counts()
    perfil = perfil.loc[perfil["n_canticos"].ge(MINIMO_CLUB)].join(catalogo.set_index("club_id")[VARIABLES_CLUB])
    filas = []
    principal = grupos.value_counts().index[0]
    caribe = corpus.loc[corpus["region"].eq("Caribe"), "club_id"].value_counts().index[0]
    for indicador in [*ETIQUETAS_CLUB, *claves, "ner_por_1000_tokens"]:
        for variable in VARIABLES_CLUB:
            datos = perfil[[indicador, variable]].dropna()
            prueba = spearmanr(datos[indicador], datos[variable])
            sin_caribe = datos.drop(index=caribe, errors="ignore")
            sin_principal = datos.drop(index=principal, errors="ignore")
            filas.append({
                "indicador": indicador, "variable": variable, "n_clubes": len(datos),
                "rho": prueba.statistic, "p_valor": prueba.pvalue,
                "rho_sin_club_dominante_caribe": sin_caribe[indicador].corr(sin_caribe[variable], method="spearman"),
                "rho_sin_club_mayor_corpus": sin_principal[indicador].corr(sin_principal[variable], method="spearman"),
            })
    resultado = pd.DataFrame(filas)
    finitas = resultado["p_valor"].notna()
    resultado.loc[finitas, "q_bh"] = false_discovery_control(resultado.loc[finitas, "p_valor"].to_numpy(), method="bh")
    return resultado.sort_values("q_bh"), perfil.reset_index()


def analizar_perfiles(corpus, afecto, entidades, referencia):
    """Genera los diagnósticos descriptivos desde las puntuaciones y menciones finales."""
    catalogo = pd.read_csv(RAIZ / "data/source/clubes.csv")
    activas = afecto.ge(UMBRAL)
    indicadores = indicadores_referentes(corpus, entidades, referencia)
    referentes, densidad = referentes_regionales(corpus, indicadores)
    asociaciones = diferencia_referentes(corpus, afecto, indicadores)
    perfil_entidades, red = perfil_entidades_y_red(corpus, afecto, entidades, referencia, catalogo)
    contexto, perfil_club = correlaciones_contexto(corpus, activas, indicadores, catalogo)
    frecuencias = referencia.assign(cubierta=cobertura(entidades, referencia).notna())
    recuperacion = frecuencias.groupby("relacion").agg(menciones=("cubierta", "size"), recuperadas=("cubierta", "sum"),
                                                        canticos=("cantico_id", "nunique")).reset_index()
    variables = indicadores[["tipo_persona", "tipo_club", "tipo_hinchada", "tipo_territorio", "tipo_lugar",
                              "tipo_animal_simbolo", "otro_club", "autoridad"]].astype(int)
    longitud = afecto.corrwith(corpus["n_tokens_modelo"], method="spearman").rename("rho_longitud")
    return {
        **perfiles_geograficos(corpus, activas), "referentes_region": referentes, "densidad_ner_region": densidad,
        "referente_afecto": asociaciones, "entidades_frecuentes": perfil_entidades, "red_clubes": red,
        "contexto_club": contexto, "perfil_contexto_club": perfil_club, "cobertura_diccionario": recuperacion,
        "coocurrencia_referentes": (variables.T @ variables).rename_axis("referente").reset_index(),
        "longitud_afecto": longitud.rename_axis("etiqueta").reset_index(),
    }
