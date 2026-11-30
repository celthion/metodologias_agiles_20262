"""Entrena y evalúa modelos de región con predicciones fuera de muestra por club."""

import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.dummy import DummyClassifier
from sklearn.feature_selection import SelectKBest, chi2
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_recall_fscore_support
from sklearn.model_selection import GridSearchCV
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import LinearSVC

from canticos_futbol.models.configuracion import SEMILLA
from scripts.features.main import descriptores, vectorizador_caracteres, vectorizador_palabras


def pliegues_por_club(corpus, n_pliegues=3):
    """Distribuye clubes completos por región, empezando por los de mayor tamaño."""
    clubes = corpus.groupby(["region", "club_id"]).size().rename("cantidad").reset_index()
    mapa = {}
    for _, bloque in clubes.groupby("region"):
        if len(bloque) < n_pliegues:
            raise ValueError("Cada región necesita al menos un club por pliegue.")
        carga = np.zeros(n_pliegues, dtype=int)
        for fila in bloque.sort_values(["cantidad", "club_id"], ascending=[False, True]).itertuples(index=False):
            pliegue = int(carga.argmin())
            mapa[fila.club_id] = pliegue
            carga[pliegue] += fila.cantidad
    return corpus["club_id"].map(mapa).rename("pliegue")


def ajustar_seleccion_lexica(entrenamiento):
    """Elige k y C en dos pliegues internos por club y reajusta en el exterior."""
    modelo = Pipeline([
        ("tfidf", vectorizador_palabras()),
        ("chi2", SelectKBest(chi2)),
        ("regresion", LogisticRegression(class_weight="balanced", max_iter=1000, random_state=SEMILLA)),
    ])
    pliegues = pliegues_por_club(entrenamiento, 2).to_numpy()
    interno = [(np.flatnonzero(pliegues != k), np.flatnonzero(pliegues == k)) for k in range(2)]
    busqueda = GridSearchCV(modelo, {"chi2__k": [250, 750, "all"], "regresion__C": [0.1, 1, 10]},
                            cv=interno, scoring="f1_macro", error_score="raise")
    return busqueda.fit(entrenamiento["texto_lexico_filtrado"], entrenamiento["region"])


def evaluar_region(corpus, destino):
    """Ajusta toda transformación aprendida únicamente con los clubes de entrenamiento."""
    pliegues = pliegues_por_club(corpus)
    objetivo = corpus["region"]
    clases = sorted(objetivo.unique())
    estructura = descriptores(corpus)
    embeddings = np.load(destino / "minilm.npy", allow_pickle=False)
    indice_embeddings = pd.read_csv(destino / "indice.csv", index_col="cantico_id")
    if not indice_embeddings.index.equals(corpus.index) or len(embeddings) != len(corpus):
        raise ValueError("Índice de embeddings desalineado para el diagnóstico regional.")
    predicciones = pd.DataFrame({"region_real": objetivo, "club_id": corpus["club_id"], "pliegue": pliegues})
    parciales, ajustes, variables = [], [], []
    for pliegue in sorted(pliegues.unique()):
        prueba = pliegues == pliegue
        if set(corpus.loc[prueba, "club_id"]) & set(corpus.loc[~prueba, "club_id"]):
            raise ValueError("Un club aparece en entrenamiento y prueba.")
        if set(objetivo[prueba]) != set(clases) or set(objetivo[~prueba]) != set(clases):
            raise ValueError("Falta una región en un pliegue.")
        y = objetivo[~prueba]
        palabra, caracter, escalador = vectorizador_palabras(), vectorizador_caracteres(), StandardScaler()
        lex_train = palabra.fit_transform(corpus.loc[~prueba, "texto_lexico_filtrado"])
        lex_test = palabra.transform(corpus.loc[prueba, "texto_lexico_filtrado"])
        char_train = caracter.fit_transform(corpus.loc[~prueba, "texto_modelo"])
        char_test = caracter.transform(corpus.loc[prueba, "texto_modelo"])
        est_train = escalador.fit_transform(estructura[~prueba])
        est_test = escalador.transform(estructura[prueba])
        for nombre, modelo, x_train, x_test in [
            ("mayoritaria", DummyClassifier(strategy="most_frequent"), est_train, est_test),
            ("logistica_palabras", LogisticRegression(class_weight="balanced", max_iter=1000, random_state=SEMILLA),
             lex_train, lex_test),
            ("svm_caracteres", LinearSVC(class_weight="balanced", random_state=SEMILLA), char_train, char_test),
            ("logistica_estructura", LogisticRegression(class_weight="balanced", max_iter=1000, random_state=SEMILLA),
             est_train, est_test),
            ("logistica_minilm", LogisticRegression(class_weight="balanced", max_iter=1000, random_state=SEMILLA),
             embeddings[~prueba], embeddings[prueba]),
            ("svm_combinado", LinearSVC(class_weight="balanced", random_state=SEMILLA),
             sparse.hstack([lex_train, char_train], format="csr"),
             sparse.hstack([lex_test, char_test], format="csr")),
        ]:
            pred = modelo.fit(x_train, y).predict(x_test)
            predicciones.loc[prueba, nombre] = pred
            parciales.append({"modelo": nombre, "pliegue": int(pliegue), "prueba": int(prueba.sum()),
                              "clubes_prueba": int(corpus.loc[prueba, "club_id"].nunique()),
                              "f1_macro": f1_score(objetivo[prueba], pred, labels=clases, average="macro")})
        busqueda = ajustar_seleccion_lexica(corpus.loc[~prueba])
        nombre = "logistica_seleccion"
        pred = busqueda.predict(corpus.loc[prueba, "texto_lexico_filtrado"])
        predicciones.loc[prueba, nombre] = pred
        parciales.append({"modelo": nombre, "pliegue": int(pliegue), "prueba": int(prueba.sum()),
                          "clubes_prueba": int(corpus.loc[prueba, "club_id"].nunique()),
                          "f1_macro": f1_score(objetivo[prueba], pred, labels=clases, average="macro")})
        tfidf, selector = (busqueda.best_estimator_.named_steps[n] for n in ("tfidf", "chi2"))
        retenidas = pd.DataFrame({"termino": tfidf.get_feature_names_out(), "chi2": selector.scores_,
                                  "retenida": selector.get_support()}).query("retenida")
        principales = retenidas.sort_values(["chi2", "termino"], ascending=[False, True]).head(20)
        variables.extend(principales.assign(pliegue_externo=pliegue, n_retenidas=len(retenidas))
                         .drop(columns="retenida").to_dict("records"))
        for k, parametros in enumerate(busqueda.cv_results_["params"]):
            ajustes.append({"pliegue_externo": pliegue, "k": parametros["chi2__k"],
                            "C": parametros["regresion__C"], "f1_interno": busqueda.cv_results_["mean_test_score"][k],
                            "elegida": k == busqueda.best_index_})
    resultados, por_region, matrices = [], [], []
    pesos_club = 1 / corpus.groupby("club_id")["region"].transform("size")
    pliegues_resultados = pd.DataFrame(parciales)
    for modelo in predicciones.columns[3:]:
        pred = predicciones[modelo]
        if pred.isna().any():
            raise ValueError(f"Faltan predicciones fuera de muestra de {modelo}.")
        puntos = pliegues_resultados.query("modelo == @modelo")["f1_macro"]
        resultados.append({
            "modelo": modelo, "exactitud": accuracy_score(objetivo, pred),
            "f1_macro": f1_score(objetivo, pred, labels=clases, average="macro"),
            "f1_macro_ponderado_por_club": f1_score(objetivo, pred, labels=clases, average="macro", sample_weight=pesos_club),
            "f1_macro_media_pliegues": puntos.mean(),
            "f1_macro_min_pliegues": puntos.min(), "f1_macro_max_pliegues": puntos.max(),
        })
        p, r, f1, n = precision_recall_fscore_support(objetivo, pred, labels=clases, zero_division=0)
        por_region.extend(
            {"modelo": modelo, "region": c, "precision": a, "recobrado": b, "f1": f, "soporte": int(s)}
            for c, a, b, f, s in zip(clases, p, r, f1, n)
        )
        matriz = pd.DataFrame(confusion_matrix(objetivo, pred, labels=clases), index=clases, columns=clases)
        matrices.extend(
            {"modelo": modelo, "real": a, "predicha": b, "cantidad": matriz.at[a, b]} for a in clases for b in clases
        )
    tabla = pd.DataFrame(resultados).sort_values("f1_macro", ascending=False)
    tabla.to_csv(destino / "region_modelos.csv", index=False)
    pd.DataFrame(por_region).to_csv(destino / "region_por_clase.csv", index=False)
    pd.DataFrame(matrices).to_csv(destino / "region_confusiones.csv", index=False)
    pliegues_resultados.to_csv(destino / "region_pliegues.csv", index=False)
    predicciones.to_csv(destino / "region_predicciones.csv")
    pd.DataFrame(ajustes).to_csv(destino / "region_ajuste_anidado.csv", index=False)
    pd.DataFrame(variables).to_csv(destino / "region_variables_chi2.csv", index=False)
    return tabla
