"""Extrae cuatro representaciones y aplica la revisión humana de similitudes."""

import argparse
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.decomposition import PCA, TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import StandardScaler, normalize

from canticos_futbol.models.configuracion import (
    CONFIG, DESTINO, SEMILLA, evidencia, guardar_json, huella_textos, leer_corpus,
)
from scripts.preprocessing.main import ALARGAMIENTO, NEGACIONES, TOKENIZADOR, mattr_25
from scripts.preprocessing.main import DESTINO as FASE2

CORPUS_FASE2 = FASE2 / "corpus_preparado_fase2.csv"


def vectorizador_palabras():
    return TfidfVectorizer(
        tokenizer=str.split, token_pattern=None, lowercase=False, ngram_range=(1, 2),
        min_df=1, max_df=0.95, sublinear_tf=True, dtype=np.float32,
    )


def vectorizador_caracteres():
    return TfidfVectorizer(
        analyzer="char_wb", ngram_range=(3, 5), min_df=2, max_df=0.98, max_features=8000,
        sublinear_tf=True, dtype=np.float32,
    )


def descriptores(corpus):
    """Mide la forma de texto_modelo y conserva el índice para su cruce posterior."""
    filas = []
    for fila in corpus.itertuples():
        texto = fila.texto_modelo
        tokens = TOKENIZADOR.tokenize(texto)
        minusculas = [token.casefold() for token in tokens]
        lineas = [" ".join(linea.casefold().split()) for linea in texto.split("\n") if linea.strip()]
        alfabeticos = [token for token in tokens if any(c.isalpha() for c in token)]
        n = len(tokens)
        if n == 0:
            raise ValueError(f"{fila.Index}: faltan tokens en texto_modelo.")
        n_lineas = texto.count("\n") + 1
        filas.append({
            "tokens": n,
            "lineas": n_lineas,
            "tokens_por_linea": n / n_lineas,
            "mattr_25": mattr_25(minusculas),
            "fraccion_lineas_repetidas": 1 - len(set(lineas)) / len(lineas),
            "fraccion_tokens_lexicos": fila.n_tokens_lexicos_filtrados / n,
            "fraccion_negaciones": sum(token in NEGACIONES for token in minusculas) / n,
            "exclamaciones_por_100_tokens": (texto.count("!") + texto.count("¡")) / n * 100,
            "fraccion_tokens_mayusculas": sum(t.isupper() for t in alfabeticos) / max(len(alfabeticos), 1),
            "alargamientos_por_1000_tokens": sum(bool(ALARGAMIENTO.search(t)) for t in minusculas) / n * 1000,
        })
    return pd.DataFrame(filas, index=corpus.index)


def aplicar_revision(corpus):
    """Consolida componentes de equivalencia y comprueba las decisiones de preservación."""
    decisiones = pd.read_csv(evidencia("decisiones_similitud.csv"), keep_default_na=False)
    ids = set(corpus.index)
    vistos, padre, votos, preservar = set(), {}, Counter(), set()
    clubes = corpus["club_id"].to_dict()

    def raiz(cid):
        while padre[cid] != cid:
            cid = padre[cid]
        return cid

    if not decisiones["revision_id"].is_unique:
        raise ValueError("Hay identificadores de revisión repetidos.")
    for fila in decisiones.itertuples(index=False):
        a, b = fila.cantico_id_1, fila.cantico_id_2
        par = tuple(sorted((a, b)))
        if (a == b or par in vistos or not {a, b} <= ids or not fila.revisor or not fila.fecha_revision
                or clubes[a] != clubes[b] or (clubes[a], clubes[b]) != (fila.club_id_1, fila.club_id_2)):
            raise ValueError(f"Par o procedencia inválidos: {fila.revision_id}.")
        vistos.add(par)
        if fila.decision_revision == "conservar_ambos":
            preservar.update(par)
        elif fila.decision_revision == "conservar_uno" and fila.id_conservar_o_relacionar in par:
            padre.setdefault(a, a)
            padre.setdefault(b, b)
            padre[raiz(b)] = raiz(a)
            votos[fila.id_conservar_o_relacionar] += 1
        else:
            raise ValueError(f"Decisión inválida: {fila.revision_id}.")
    componentes = {}
    for cid in padre:
        componentes.setdefault(raiz(cid), []).append(cid)
    tokens = corpus["n_tokens_modelo"].to_dict()
    excluidos = {}
    for miembros in componentes.values():
        representante = min(miembros, key=lambda cid: (-votos[cid], -tokens[cid], cid))
        excluidos.update({cid: representante for cid in miembros if cid != representante})
    if preservar & excluidos.keys():
        raise ValueError("La bitácora conserva y excluye el mismo cántico.")
    auditoria = pd.Series(excluidos, name="representante").sort_index().rename_axis("cantico_id")
    return corpus.drop(index=auditoria.index), auditoria, decisiones, len(componentes)


def contextual(corpus, dispositivo):
    """Codifica todos los fragmentos de MiniLM y combina sus vectores por longitud."""
    import torch
    from transformers import AutoModel, AutoTokenizer

    spec = CONFIG["minilm"]
    parametros = {"revision": spec["revision"], "trust_remote_code": False}
    tokenizador = AutoTokenizer.from_pretrained(spec["id"], **parametros)
    modelo = AutoModel.from_pretrained(spec["id"], use_safetensors=True, **parametros).to(dispositivo).eval()
    limite = spec["max_seq_length"] - tokenizador.num_special_tokens_to_add(pair=False)
    fragmentos, posiciones, pesos, diagnostico = [], [], [], []
    for pos, texto in enumerate(corpus["texto_modelo"]):
        ids = tokenizador(texto, add_special_tokens=False, verbose=False)["input_ids"]
        if not ids:
            raise ValueError(f"Sin subpalabras: {corpus.index[pos]}")
        trozos = [ids[i:i + limite] for i in range(0, len(ids), limite)]
        fragmentos.extend(tokenizador.build_inputs_with_special_tokens(trozo) for trozo in trozos)
        posiciones.extend([pos] * len(trozos))
        pesos.extend(map(len, trozos))
        diagnostico.append((len(ids), len(trozos), len(trozos[0]), ids.count(tokenizador.unk_token_id)))
    salida = np.zeros((len(corpus), spec["dimension"]), dtype=np.float32)
    orden = sorted(range(len(fragmentos)), key=lambda i: -len(fragmentos[i]))
    posiciones, pesos = np.asarray(posiciones), np.asarray(pesos, dtype=np.float32)
    with torch.inference_mode():
        for i in range(0, len(orden), 32):
            lote = orden[i:i + 32]
            entradas = tokenizador.pad({"input_ids": [fragmentos[j] for j in lote]}, return_tensors="pt")
            if entradas["input_ids"].shape[1] > spec["max_seq_length"]:
                raise ValueError("Un fragmento de MiniLM supera su ventana.")
            entradas = entradas.to(dispositivo)
            oculto = modelo(**entradas).last_hidden_state
            mascara = entradas["attention_mask"].unsqueeze(-1)
            medias = (oculto * mascara).sum(1) / mascara.sum(1)
            vectores = torch.nn.functional.normalize(medias).cpu().numpy()
            np.add.at(salida, posiciones[lote], vectores * pesos[lote, None])
    columnas = ["n_subpalabras", "n_fragmentos", "max_subpalabras_fragmento", "n_tokens_desconocidos"]
    return normalize(salida), pd.DataFrame(diagnostico, columns=columnas, index=corpus.index)


def candidatos(corpus, vectores):
    """Contrasta los tres cosenos dentro del club con umbrales 0,85 y 0,70."""
    palabras = vectorizador_palabras().fit_transform(corpus["texto_lexico_filtrado"])
    caracteres = vectorizador_caracteres().fit_transform(corpus["texto_modelo"])
    i, j = np.triu_indices(len(corpus), k=1)
    clubes = corpus["club_id"].to_numpy()
    nombres = ["palabras", "caracteres", "contextual"]
    valores = np.column_stack([
        (palabras @ palabras.T).toarray()[i, j], (caracteres @ caracteres.T).toarray()[i, j],
        (vectores @ vectores.T)[i, j],
    ])
    ordenados = np.sort(valores, axis=1)
    elegidos = (clubes[i] == clubes[j]) & (ordenados[:, -1] > 0.85) & (ordenados[:, -2] > 0.70)
    pares = pd.DataFrame(valores[elegidos], columns=nombres)
    pares.insert(0, "cantico_id_2", corpus.index[j[elegidos]])
    pares.insert(0, "cantico_id_1", corpus.index[i[elegidos]])
    pares["prioridad"] = np.where((valores[elegidos] > 0.85).sum(axis=1) >= 2, 1, 2)
    correlaciones = pd.DataFrame(valores, columns=nombres).corr(method="spearman")
    return pares.sort_values(["prioridad", "cantico_id_1", "cantico_id_2"]), correlaciones


def diagnosticar_espacios(corpus, matrices, destino):
    """Describe los espacios finales mediante cosenos, vecinos y compresión."""
    i, j = np.triu_indices(len(corpus), k=1)
    clubes = corpus["club_id"].to_numpy()
    regiones = corpus["region"].to_numpy()
    distribuciones, vecinos, cosenos, histograma = [], [], {}, []
    bordes = np.linspace(-1, 1, 61)
    for nombre, matriz in matrices.items():
        producto = matriz @ matriz.T
        sim = producto.toarray() if sparse.issparse(producto) else producto
        valores = cosenos[nombre] = sim[i, j]
        cuenta, _ = np.histogram(np.clip(valores, -1, 1), bins=bordes)
        histograma.extend({"espacio": nombre, "inferior": a, "superior": b, "pares": int(n),
                           "porcentaje": n / len(valores) * 100}
                          for a, b, n in zip(bordes[:-1], bordes[1:], cuenta, strict=True))
        for grupo, mascara in (("todos", np.ones(i.size, dtype=bool)), ("mismo_club", clubes[i] == clubes[j]),
                               ("distinto_club", clubes[i] != clubes[j])):
            x = valores[mascara]
            distribuciones.append({"espacio": nombre, "grupo": grupo, "pares": len(x), "mediana": np.median(x),
                                   "p95": np.quantile(x, 0.95), "fraccion_cero": np.isclose(x, 0).mean()})
        np.fill_diagonal(sim, -np.inf)
        vecino = sim.argmax(axis=1)
        vecinos.append({"espacio": nombre, "n": len(vecino), "mismo_club": (clubes == clubes[vecino]).mean(),
                        "misma_region": (regiones == regiones[vecino]).mean(),
                        "empates": int((np.isclose(sim, sim.max(axis=1, keepdims=True)).sum(axis=1) > 1).sum())})
    pd.DataFrame(distribuciones).to_csv(destino / "distribucion_cosenos.csv", index=False)
    pd.DataFrame(vecinos).to_csv(destino / "vecinos_caracteristicas.csv", index=False)
    pd.DataFrame(histograma).to_csv(destino / "histograma_cosenos.csv", index=False)
    pd.DataFrame(cosenos).corr(method="spearman").to_csv(destino / "correlacion_espacios_final.csv")


def extraer(ruta=CORPUS_FASE2, destino=DESTINO, dispositivo=None):
    preparado = leer_corpus(ruta)
    corpus, bajas, decisiones, componentes = aplicar_revision(preparado)
    if huella_textos(corpus) != CONFIG["entrada"]["huella_sha256"]:
        raise ValueError("El corpus curado difiere del corte de modelamiento verificado.")
    destino.mkdir(parents=True, exist_ok=True)
    revision_pares = None
    if dispositivo is not None:
        vectores_previos, diagnostico_previo = contextual(preparado, dispositivo)
        evidencia_pares, correlaciones = candidatos(preparado, vectores_previos)
        columnas_par = ["cantico_id_1", "cantico_id_2"]
        revisados = {tuple(sorted(par)) for par in decisiones[columnas_par].itertuples(index=False, name=None)}
        priorizados = {tuple(sorted(par)) for par in evidencia_pares[columnas_par].itertuples(index=False, name=None)}
        revision_pares = {
            "priorizados": len(priorizados), "coinciden_con_revision": len(revisados & priorizados),
            "solo_recalculo": sorted(priorizados - revisados), "solo_revision": sorted(revisados - priorizados),
        }
        evidencia_pares.to_csv(destino / "pares_priorizados.csv", index=False)
        correlaciones.to_csv(destino / "correlacion_espacios.csv")
        vectores = vectores_previos[preparado.index.get_indexer(corpus.index)]
        diagnostico = diagnostico_previo.loc[corpus.index]
    else:
        vectores = np.load(evidencia("minilm.npy"), allow_pickle=False)
        diagnostico = pd.read_csv(evidencia("tokenizacion_minilm.csv"), index_col="cantico_id")
    if (vectores.shape != (len(corpus), CONFIG["minilm"]["dimension"])
            or not diagnostico.index.equals(corpus.index)
            or not np.isfinite(vectores).all()
            or not np.allclose(np.linalg.norm(vectores, axis=1), 1, atol=1e-5)):
        raise ValueError("Las filas o las normas de MiniLM no coinciden con el índice del corpus.")

    perfiles = descriptores(corpus)
    estr = StandardScaler().fit_transform(perfiles).astype(np.float32)
    inventario, matrices, varianza = {}, {}, {}
    for nombre, vectorizador, columna in [
        ("palabras", vectorizador_palabras(), "texto_lexico_filtrado"),
        ("caracteres", vectorizador_caracteres(), "texto_modelo"),
    ]:
        matriz = matrices[nombre] = vectorizador.fit_transform(corpus[columna])
        vacias = int((matriz.getnnz(axis=1) == 0).sum())
        if vacias or not np.isfinite(matriz.data).all():
            raise ValueError(f"Filas vacías o valores inválidos en TF-IDF de {nombre}.")
        svd = TruncatedSVD(n_components=2, random_state=SEMILLA)
        proyeccion = svd.fit_transform(matriz)
        varianza[nombre] = TruncatedSVD(n_components=50, random_state=SEMILLA).fit(matriz).explained_variance_ratio_.cumsum()
        pd.DataFrame(proyeccion, columns=["componente_1", "componente_2"], index=corpus.index).to_csv(
            destino / f"svd_{nombre}.csv"
        )
        pd.DataFrame({"caracteristica": vectorizador.get_feature_names_out(), "idf": vectorizador.idf_,
                      "frecuencia_documental": matriz.getnnz(axis=0), "peso_medio": np.asarray(matriz.mean(axis=0)).ravel()}).to_csv(
            destino / f"vocabulario_{nombre}.csv", index=False
        )
        sparse.save_npz(destino / f"tfidf_{nombre}.npz", matriz)
        inventario[nombre] = {"columnas": matriz.shape[1], "no_ceros": matriz.nnz, "filas_vacias": vacias,
                              "varianza_svd_2d": float(svd.explained_variance_ratio_.sum())}
    pca = PCA(n_components=50, random_state=SEMILLA)
    proyeccion = pca.fit_transform(vectores)
    pd.DataFrame(proyeccion[:, :2], columns=["componente_1", "componente_2"], index=corpus.index).to_csv(
        destino / "pca_minilm.csv")
    varianza["contextual"] = pca.explained_variance_ratio_.cumsum()
    pd.DataFrame(varianza, index=pd.RangeIndex(1, 51, name="componentes")).to_csv(destino / "varianza_acumulada.csv")
    diagnosticar_espacios(corpus, {**matrices, "contextual": vectores}, destino)
    perfiles.to_csv(destino / "descriptores.csv")
    np.save(destino / "descriptores_z.npy", estr, allow_pickle=False)
    np.save(destino / "minilm.npy", vectores, allow_pickle=False)
    diagnostico.to_csv(destino / "tokenizacion_minilm.csv")
    corpus.to_csv(destino / "corpus_modelamiento.csv")
    bajas.to_csv(destino / "exclusiones.csv")
    indice = corpus[["club_id", "nombre_corto", "region", "fuente"]].copy()
    indice.insert(0, "fila_matriz", np.arange(len(indice)))
    indice.to_csv(destino / "indice.csv")

    resumen = {
        "entrada": len(preparado), "revisiones": len(decisiones), "componentes": componentes,
        "exclusiones": len(bajas), "final": len(corpus), "clubes": int(corpus["club_id"].nunique()),
        "regiones": corpus["region"].value_counts().to_dict(), "sha256_textos": huella_textos(corpus),
        "tfidf": inventario, "descriptores": len(perfiles.columns), "minilm_dimensiones": vectores.shape[1],
        "fragmentos_minilm": int(diagnostico["n_fragmentos"].sum()),
        "fragmentados_minilm": int(diagnostico["n_fragmentos"].gt(1).sum()),
        "subpalabras_minilm": int(diagnostico["n_subpalabras"].sum()), "modo_minilm": dispositivo or "evidencia",
        "pares_priorizados": revision_pares,
    }
    guardar_json(destino / "caracteristicas.json", resumen)
    return resumen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=CORPUS_FASE2)
    parser.add_argument("--destino", type=Path, default=DESTINO)
    parser.add_argument("--recalcular-minilm", choices=["cpu", "cuda", "mps"], metavar="DISPOSITIVO")
    args = parser.parse_args()
    resultado = extraer(args.corpus, args.destino, args.recalcular_minilm)
    print(f"{resultado['entrada']} preparados → {resultado['final']} para modelamiento. Salidas: {args.destino}")


if __name__ == "__main__":
    main()
