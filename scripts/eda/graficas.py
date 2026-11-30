"""Figuras del informe de fase 2 para renderizado sin interfaz gráfica."""

from io import BytesIO

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import FuncFormatter, PercentFormatter

from scripts.data_acquisition.main import escritura_atomica


TINTA = "#162b3c"
AZUL = "#205e83"
VERDE = "#187d74"
NARANJA = "#bd5728"
GRIS = "#ccdbe4"
FUENTES = {
    "Barrabrava.net": "Barrabrava.net", "FanChants": "FanChants",
    "Blog Attake Massivo Pasto & La Banda Tricolor": "Blog de Pasto", "Fortaleza Leoparda (4mg)": "Fortaleza Leoparda",
}
REGIONES = {"Andina": AZUL, "Pacífica": VERDE, "Caribe": NARANJA}
EJES_CONTEXTO = {
    "titulos_liga_hasta_2026_I": ("Títulos de liga", "Títulos acumulados a 2026-I"),
    "promedio_asistencia_2025": ("Asistencia", "Espectadores por partido en 2025"),
    "seguidores_instagram": ("Seguidores", "Seguidores de Instagram al corte"),
}


def guardar(fig, destino, archivo, titulo):
    fig.suptitle(titulo, fontsize=19, fontweight="bold", x=0.02, ha="left", color=TINTA)
    with BytesIO() as memoria:
        fig.savefig(memoria, format="png", dpi=145, facecolor="white", metadata={"Title": titulo})
        escritura_atomica(destino / archivo, memoria.getvalue())
    plt.close(fig)


def decimal(valor, precision=1):
    return f"{valor:.{precision}f}".replace(".", ",")


def composicion(destino, clubes, fuentes, cruce):
    fig = plt.figure(figsize=(12.0, 8.0), layout="constrained")
    rejilla = fig.add_gridspec(2, 2, width_ratios=[1.0, 1.30], height_ratios=[1, 0.85])
    izquierda = fig.add_subplot(rejilla[:, 0])
    arriba = fig.add_subplot(rejilla[0, 1])
    abajo = fig.add_subplot(rejilla[1, 1])

    grupos = clubes.iloc[::-1]
    niveles = np.arange(len(grupos))
    barras = izquierda.barh(niveles, grupos["n_textos"], color=[REGIONES.get(r, GRIS) for r in grupos["region"]])
    izquierda.set_yticks(niveles, grupos["nombre_corto"])
    izquierda.bar_label(barras, padding=4, fontsize=8)
    izquierda.margins(x=0.13)
    izquierda.set(title="Cobertura por club · universo completo", xlabel="Cánticos preparados")

    fuentes = fuentes.iloc[::-1]
    etiquetas = [FUENTES.get(f, f) for f in fuentes["fuente"]]
    barras = arriba.barh(etiquetas, fuentes["n_textos_adquiridos"], color=GRIS, height=0.73, label="Adquiridos")
    arriba.barh(etiquetas, fuentes["n_textos"], color=AZUL, height=0.45, label="Preparados")
    arriba.bar_label(barras, labels=[f"{p}/{a}" for p, a in zip(fuentes["n_textos"], fuentes["n_textos_adquiridos"])], padding=4, fontsize=8)
    arriba.margins(x=0.19)
    arriba.set(title="Conservación por fuente", xlabel="Cánticos preparados / adquiridos")
    arriba.legend(loc="lower right", frameon=False, fontsize=8)

    imagen = abajo.imshow(cruce.to_numpy(), vmin=0, vmax=100, cmap="Blues", aspect="auto")
    abajo.set_xticks(range(len(cruce.columns)), [FUENTES.get(f, f) for f in cruce.columns], rotation=25, ha="right", fontsize=8)
    abajo.set_yticks(range(len(cruce.index)), cruce.index)
    abajo.grid(False)
    for i, fila in enumerate(cruce.to_numpy()):
        for j, valor in enumerate(fila):
            abajo.text(j, i, f"{valor:.0f} %", ha="center", va="center", color="white" if valor > 55 else TINTA, fontsize=9)
    abajo.set_title("Fuentes dentro de las regiones con textos")
    fig.colorbar(imagen, ax=abajo, fraction=0.035, pad=0.02, label="Participación (%)")
    guardar(fig, destino, "01_composicion.png", "Cobertura y procedencia del corpus")


def estructura(destino, corpus, regiones):
    fig, paneles = plt.subplots(2, 2, figsize=(12.0, 8.0), layout="constrained")
    a, b, c, d = paneles.flat
    tokens = corpus["n_tokens"]
    bins = np.geomspace(float(tokens.min()), float(tokens.max()) + 1, 22)
    a.hist(tokens, bins=bins, color=AZUL, edgecolor="white")
    a.set_xscale("log")
    a.axvline(tokens.median(), color=NARANJA, linestyle="--", label=f"Mediana {tokens.median():.0f}")
    a.set(title="Longitud completa, incluida la cola", xlabel="Tokens por cántico · escala log", ylabel="Cánticos")
    a.legend(frameon=False)

    grupos = regiones.loc[regiones["n_textos"].gt(0)]
    etiquetas = [f"{r} (n={n})" for r, n in zip(grupos["region"], grupos["n_textos"])]
    b.boxplot([corpus.loc[corpus["region"].eq(r), "n_tokens"] for r in grupos["region"]],
              tick_labels=etiquetas, patch_artist=True, boxprops={"facecolor": GRIS}, medianprops={"color": NARANJA})
    b.set_yscale("log")
    b.set(title="Longitud por región", ylabel="Tokens · escala log")

    c.scatter(tokens, corpus["mattr_25"], s=13, alpha=0.35, color=VERDE, linewidths=0)
    c.axvline(25, color=NARANJA, linestyle="--", linewidth=1)
    c.set_xscale("log")
    c.set(title="Diversidad local y longitud", xlabel="Tokens · escala log", ylabel="MATTR-25", ylim=(0, 1.03))

    puntos = d.scatter(corpus["n_lineas"], tokens, c=corpus["proporcion_lineas_repetidas"],
                      vmin=0, vmax=1, cmap="YlOrBr", s=23, edgecolors="#52616a", linewidths=0.25)
    d.set_yscale("log")
    d.set(title="Estructura de la letra original", xlabel="Líneas por cántico", ylabel="Tokens · escala log")
    fig.colorbar(puntos, ax=d, fraction=0.045, pad=0.02, label="Fracción de líneas repetidas")
    guardar(fig, destino, "02_estructura.png", "Longitud, diversidad y repetición")


def gramaticales(destino, corpus, tramos):
    fig, (a, b) = plt.subplots(1, 2, figsize=(11.5, 4.5), layout="constrained")
    y = corpus["proporcion_stopwords_nltk"]
    a.hist(y, bins=np.linspace(0, 1, 26), color=AZUL, edgecolor="white")
    a.axvline(y.median(), color=NARANJA, linestyle="--", label=f"Mediana {decimal(100 * y.median())} %")
    a.xaxis.set_major_formatter(PercentFormatter(xmax=1, decimals=0))
    a.set(title="Variación entre letras", xlabel="Stopwords oficiales / tokens", ylabel="Cánticos")
    a.legend(frameon=False, fontsize=9)

    b.scatter(corpus["n_tokens"], y, s=14, alpha=0.28, color=VERDE, linewidths=0)
    b.plot(tramos["mediana_tokens"], tramos["mediana_stopwords"], "o-", color=NARANJA, label="Mediana por estrato")
    b.set_xscale("log")
    b.yaxis.set_major_formatter(PercentFormatter(xmax=1, decimals=0))
    b.set(title="Proporción según longitud", xlabel="Tokens · escala log", ylabel="Stopwords oficiales / tokens", ylim=(0, 1))
    b.legend(frameon=False, fontsize=9)
    guardar(fig, destino, "03_stopwords.png", "Palabras gramaticales en la letra original")


def vocabulario(destino, lexico):
    fig, paneles = plt.subplots(1, 2, figsize=(11.5, 5.6), layout="constrained")
    for ax, grupo, etiqueta, color, titulo in zip(
        paneles, ("unigramas", "bigramas"), ("token", "bigrama"), (VERDE, AZUL),
        ("Unigramas · por 1.000 tokens", "Bigramas · por 1.000 pares"),
    ):
        filas = lexico[grupo][:12][::-1]
        barras = ax.barh([fila[etiqueta] for fila in filas], [fila["por_mil"] for fila in filas], color=color)
        ax.bar_label(barras, labels=[decimal(fila["por_mil"]) for fila in filas], fontsize=8, padding=3)
        ax.margins(x=0.16)
        ax.set(title=titulo, xlabel="Frecuencia relativa en la vista léxica")
    guardar(fig, destino, "04_lexico.png", "Vocabulario y pares frecuentes")


def contraste_regional(destino, lexico, regiones):
    observadas = regiones.loc[regiones["n_textos"].gt(0)]
    fig, axes = plt.subplots(1, len(observadas), sharex=True, figsize=(12.0, 4.8), layout="constrained", squeeze=False)
    for ax, region, n in zip(axes[0], observadas["region"], observadas["n_textos"]):
        filas = [dato for dato in lexico["distintivos"] if dato["region"] == region][:8][::-1]
        ax.barh([dato["token"] for dato in filas], [dato["z_log_odds"] for dato in filas], color=REGIONES.get(region, AZUL))
        ax.set(title=f"{region} · {n} textos", xlabel="z de log-odds")
        ax.axvline(0, color=TINTA, linewidth=0.7)
    guardar(fig, destino, "05_contraste_regional.png", "Términos distintivos de cada región frente al resto")


def contexto(destino, clubes, correlaciones):
    fig, axes = plt.subplots(1, len(correlaciones), sharey=True, figsize=(12.0, 4.7), layout="constrained")
    for ax, resultado in zip(axes, correlaciones):
        variable = resultado["variable"]
        datos = clubes.dropna(subset=[variable])
        titulo, etiqueta = EJES_CONTEXTO[variable]
        ax.scatter(datos[variable], datos["n_textos"], color=AZUL, alpha=0.77, s=34)
        ax.set(title=f"{titulo} · ρ={decimal(resultado['rho'], 2)}\nn={resultado['n_pares']} clubes", xlabel=etiqueta)
        if variable != "titulos_liga_hasta_2026_I":
            ax.xaxis.set_major_formatter(FuncFormatter(lambda valor, _: f"{valor / 1000:,.0f} mil"))
    axes[0].set_ylabel("Cánticos preparados por club")
    guardar(fig, destino, "06_contexto.png", "Cobertura del corpus y características de los clubes")


def dibujar(destino, corpus, clubes, fuentes, regiones, cruce, tramos, correlaciones, lexico):
    con = {"font.family": "DejaVu Sans", "font.size": 10, "text.color": TINTA,
           "axes.labelcolor": TINTA, "axes.titleweight": "bold", "axes.titlepad": 12,
           "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
           "axes.grid": True, "axes.axisbelow": True, "grid.color": "#e0eaf0", "grid.linewidth": 0.7,
           "xtick.color": TINTA, "ytick.color": TINTA}
    with plt.rc_context(con):
        composicion(destino, clubes, fuentes, cruce)
        estructura(destino, corpus, regiones)
        gramaticales(destino, corpus, tramos)
        vocabulario(destino, lexico)
        contraste_regional(destino, lexico, regiones)
        contexto(destino, clubes, correlaciones)
