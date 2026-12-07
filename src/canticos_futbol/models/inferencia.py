"""Inferencia reproducible de los candidatos preentrenados y sus variantes."""

from collections import Counter
from time import perf_counter

import numpy as np
import pandas as pd

from canticos_futbol.models.configuracion import CONFIG

REGLAS = ("implicacion_vs_contradiccion", "implicacion_vs_resto")
SIGNOS = " \t\n\r.,;:!¡?¿\"'«»“”‘’()[]{}-–—…/*"

ETIQUETAS_ES = {
    "NEG": "negativo", "NEU": "neutral", "POS": "positivo",
    "negative": "negativo", "neutral": "neutral", "positive": "positivo",
    "others": "otras", "joy": "alegría", "sadness": "tristeza", "anger": "ira",
    "surprise": "sorpresa", "disgust": "asco", "fear": "miedo",
    "admiration": "admiración", "amusement": "diversión", "annoyance": "molestia",
    "approval": "aprobación", "caring": "cuidado", "confusion": "confusión",
    "curiosity": "curiosidad", "desire": "deseo", "disappointment": "decepción",
    "disapproval": "desaprobación", "embarrassment": "vergüenza",
    "excitement": "entusiasmo", "gratitude": "gratitud", "grief": "duelo",
    "love": "amor", "nervousness": "nerviosismo", "optimism": "optimismo",
    "pride": "orgullo", "realization": "comprensión", "relief": "alivio",
    "remorse": "remordimiento", "contempt": "desprecio", "frustration": "frustración",
}


class TextoNoTokenizable(ValueError):
    """El tokenizador no encontró subpalabras en el texto."""


class LimiteFragmentos(ValueError):
    """La solicitud supera el trabajo permitido por inferencia."""


def cargar_modelo(clave, dispositivo, *, solo_local=False):
    from transformers import AutoModelForSequenceClassification, AutoModelForTokenClassification, AutoTokenizer

    ficha = CONFIG["modelos"][clave]
    parametros = {
        "revision": ficha["revision"],
        "trust_remote_code": False,
        "local_files_only": solo_local,
    }
    tokenizador = AutoTokenizer.from_pretrained(ficha["id"], use_fast=True, **parametros)
    if not tokenizador.is_fast:
        raise ValueError(f"{clave}: se necesita un tokenizador con desplazamientos.")
    clase = AutoModelForTokenClassification if clave.startswith("ner_") else AutoModelForSequenceClassification
    modelo = clase.from_pretrained(ficha["id"], use_safetensors=ficha["formato_pesos"] == "model.safetensors",
                                   **parametros).to(dispositivo).eval()
    longitud = int(getattr(modelo.config, "max_position_embeddings", 512))
    if modelo.config.model_type in {"roberta", "xlm-roberta", "camembert"}:
        longitud -= 2
    return tokenizador, modelo, min(longitud, ficha["max_longitud"])


def fragmentar_por_versos(texto, tokenizador, limite):
    """Divide el texto en tramos contiguos de hasta `limite` subpalabras.

    Prefiere cortar en un salto de línea para no partir versos; solo corta dentro
    de una línea cuando un verso excede por sí mismo el límite. Devuelve
    (inicio, fin, n_subpalabras) sobre el texto original.
    """
    if limite < 1:
        raise ValueError("La ventana disponible debe ser positiva.")
    desplazamientos = tokenizador(
        texto, add_special_tokens=False, return_offsets_mapping=True,
        truncation=False, verbose=False,
    )["offset_mapping"]
    n = len(desplazamientos)
    if n == 0:
        raise TextoNoTokenizable("Texto sin subpalabras.")
    if n <= limite:
        return [(0, len(texto), n)]
    frontera = [False] + [
        "\n" in texto[desplazamientos[i - 1][1]:desplazamientos[i][0]] for i in range(1, n)
    ]
    tramos, inicio = [], 0
    while inicio < n:
        fin = min(inicio + limite, n)
        if fin < n:
            cortes = [j for j in range(inicio + 1, fin + 1) if frontera[j]]
            if cortes and cortes[-1] - inicio >= limite // 2:
                fin = cortes[-1]
        while True:
            a, b = desplazamientos[inicio][0], desplazamientos[fin - 1][1]
            n_tramo = len(tokenizador(texto[a:b], add_special_tokens=False, verbose=False)["input_ids"])
            if n_tramo <= limite:
                break
            if fin - inicio == 1:
                raise ValueError("La recodificación excede la ventana del modelo.")
            fin -= 1
        tramos.append((a, b, n_tramo))
        inicio = fin
    return tramos


def fragmentar(textos, tokenizador, limite):
    return [(pos, a, b, n) for pos, texto in enumerate(textos)
            for a, b, n in fragmentar_por_versos(texto, tokenizador, limite)]


def _predecir(modelo, tokenizador, codificados, longitud, lote, convertir):
    """Agrupa por longitud y conserva la posición de cada entrada sin truncamiento."""
    import torch

    longitudes = [len(ids) for ids in codificados["input_ids"]]
    if max(longitudes) > longitud:
        raise ValueError("Hay una secuencia que supera el límite del modelo.")
    orden = np.argsort(longitudes, kind="stable")
    resultado = {}
    with torch.inference_mode():
        for inicio in range(0, len(orden), lote):
            indices = orden[inicio:inicio + lote]
            secuencias = {k: [v[j] for j in indices] for k, v in codificados.items()}
            entradas = tokenizador.pad(secuencias, return_tensors="pt").to(modelo.device)
            for clave, valores in convertir(modelo(**entradas).logits.float()).items():
                matriz = valores.cpu().numpy()
                if clave not in resultado:
                    resultado[clave] = np.empty((len(orden), *matriz.shape[1:]), dtype=np.float64)
                resultado[clave][indices] = matriz
    return resultado


def agregar(valores, fragmentos, n, promedio):
    posiciones = [pos for pos, _, _, _ in fragmentos]
    pesos = np.array([peso for _, _, _, peso in fragmentos], dtype=np.float64)
    if promedio:
        salida = np.zeros((n, valores.shape[1]))
        np.add.at(salida, posiciones, valores * pesos[:, None])
        return salida / np.bincount(posiciones, weights=pesos, minlength=n)[:, None]
    salida = np.full((n, valores.shape[1]), -np.inf)
    np.maximum.at(salida, posiciones, valores)
    return salida


def clasificador(clave, modelo, tokenizador, longitud, textos, lote):
    import torch

    fragmentos = fragmentar(textos, tokenizador, longitud - tokenizador.num_special_tokens_to_add(pair=False))
    codificados = tokenizador([textos.iloc[p][a:b] for p, a, b, _ in fragmentos],
                              padding=False, truncation=False)
    multi = modelo.config.problem_type == "multi_label_classification"

    def convertir(logits):
        return {"valores": torch.sigmoid(logits) if multi else torch.softmax(logits, dim=-1)}

    valores = _predecir(modelo, tokenizador, codificados, longitud, lote, convertir)["valores"]
    promedio = CONFIG["agregacion_clasificadores"][clave] == "media_ponderada"
    etiquetas = [modelo.config.id2label[i] for i in range(modelo.config.num_labels)]
    etiquetas = [ETIQUETAS_ES.get(etiqueta, etiqueta) for etiqueta in etiquetas]
    tabla = pd.DataFrame(agregar(valores, fragmentos, len(textos), promedio), index=textos.index, columns=etiquetas)
    return tabla, fragmentos


def nli_pares(modelo, tokenizador, longitud, premisas, hipotesis, lote):
    import torch

    mapa = {v.lower(): k for k, v in modelo.config.id2label.items()}

    def convertir(logits):
        implicacion = mapa["entailment"]
        completa = torch.softmax(logits, dim=-1)[:, implicacion]
        if "contradiction" not in mapa:
            return {REGLAS[1]: completa}
        par = torch.softmax(logits[:, [mapa["contradiction"], implicacion]], dim=-1)[:, 1]
        return {REGLAS[0]: par, REGLAS[1]: completa}

    codificados = tokenizador(premisas, hipotesis, padding=False, truncation=False)
    return _predecir(modelo, tokenizador, codificados, longitud, lote, convertir)


def zero_shot(modelo, tokenizador, longitud, textos, hipotesis, lote, *, max_fragmentos=None):
    max_hipotesis = max(len(ids) for ids in tokenizador(list(hipotesis.values()), add_special_tokens=False)["input_ids"])
    limite = longitud - tokenizador.num_special_tokens_to_add(pair=True) - max_hipotesis
    fragmentos = fragmentar(textos, tokenizador, limite)
    if max_fragmentos is not None and len(fragmentos) > max_fragmentos:
        raise LimiteFragmentos("Se superó el máximo de fragmentos por solicitud.")
    premisas = [textos.iloc[pos][a:b] for pos, a, b, _ in fragmentos]
    etiquetas = list(hipotesis)
    puntuaciones = nli_pares(modelo, tokenizador, longitud,
                             [premisa for premisa in premisas for _ in etiquetas],
                             list(hipotesis.values()) * len(premisas), lote)
    tablas = {
        regla: pd.DataFrame(agregar(matriz.reshape(len(fragmentos), len(etiquetas)), fragmentos, len(textos), False),
                            columns=etiquetas, index=textos.index)
        for regla, matriz in puntuaciones.items()
    }
    return tablas, fragmentos


def reconocimiento(modelo, tokenizador, longitud, textos, estrategia, lote):
    from transformers import pipeline

    fragmentos = fragmentar(textos, tokenizador, longitud - tokenizador.num_special_tokens_to_add(pair=False))
    extractor = pipeline("token-classification", model=modelo, tokenizer=tokenizador,
                         aggregation_strategy=estrategia, device=modelo.device)
    salidas = extractor([textos.iloc[p][a:b] for p, a, b, _ in fragmentos], batch_size=lote)
    filas = []
    for (pos, a, _, _), entidades in zip(fragmentos, salidas, strict=True):
        texto = textos.iloc[pos]
        for entidad in entidades:
            inicio, fin = a + entidad["start"], a + entidad["end"]
            while inicio < fin and texto[inicio] in SIGNOS:
                inicio += 1
            while fin > inicio and texto[fin - 1] in SIGNOS:
                fin -= 1
            if inicio < fin:
                filas.append((textos.index[pos], inicio, fin, texto[inicio:fin],
                              entidad["entity_group"], float(entidad["score"])))
    columnas = ["cantico_id", "inicio", "fin", "mencion", "tipo", "puntuacion"]
    return pd.DataFrame(filas, columns=columnas), fragmentos


def ejecutar_candidatos(textos, dispositivo, lote, claves=None):
    """Devuelve puntuaciones, entidades y cobertura de cada configuración ejecutada."""
    puntuaciones, entidades, ejecuciones = {}, {}, []
    for clave in claves or CONFIG["modelos"]:
        print(f"Ejecutando {clave} en {dispositivo}", flush=True)
        tokenizador, modelo, longitud = cargar_modelo(clave, dispositivo)
        inicio = perf_counter()
        variantes = []
        if clave.startswith("nli_"):
            for nombre, hipotesis in CONFIG["zero_shot"]["formulaciones"].items():
                t = perf_counter()
                tablas, fragmentos = zero_shot(modelo, tokenizador, longitud, textos, hipotesis, lote)
                puntuaciones.update({(clave, nombre, regla): tabla for regla, tabla in tablas.items()})
                variantes.append((f"zs_{nombre}", fragmentos, perf_counter() - t))
        elif clave.startswith("ner_"):
            for estrategia in ("simple", "first"):
                t = perf_counter()
                entidades[clave, estrategia], fragmentos = reconocimiento(modelo, tokenizador, longitud, textos, estrategia, lote)
                variantes.append((f"ner_{estrategia}", fragmentos, perf_counter() - t))
        else:
            puntuaciones[clave], fragmentos = clasificador(clave, modelo, tokenizador, longitud, textos, lote)
            agregacion = CONFIG["agregacion_clasificadores"][clave]
            variantes.append((f"clasificacion_{agregacion}", fragmentos, perf_counter() - inicio))
        ficha = CONFIG["modelos"][clave]
        for nombre, fragmentos, segundos in variantes:
            conteos = Counter(pos for pos, *_ in fragmentos)
            ejecuciones.append({"clave": clave, "modelo": ficha["id"], "revision": ficha["revision"],
                                "configuracion": nombre, "n_textos": len(conteos), "n_fragmentos": len(fragmentos),
                                "textos_fragmentados": sum(n > 1 for n in conteos.values()),
                                "longitud_admitida": longitud, "segundos": segundos, "dispositivo_calculo": dispositivo})
        del modelo
    return puntuaciones, entidades, pd.DataFrame(ejecuciones)
