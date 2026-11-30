"""Genera las figuras de la fase 3 a partir de las tablas del modelamiento."""

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from canticos_futbol.models.configuracion import DESTINO, RAIZ

TINTA = "#18314b"
FONDO = "#f4f7fa"
REGIONES = {"Andina": "#25629a", "Caribe": "#b87519", "Pacífica": "#25826e"}
DIMENSIONES = {"emocional": "#17668b", "identidad": "#25826e", "rival": "#ae5f2b", "funcion": "#7252a3"}
MODELOS = {
    "mayoritaria": "Clase mayoritaria",
    "logistica_palabras": "Logística · palabras",
    "logistica_seleccion": "Logística · selección χ²",
    "svm_caracteres": "SVM · caracteres",
    "logistica_minilm": "Logística · MiniLM",
    "svm_combinado": "SVM · palabras + caracteres",
    "logistica_estructura": "Logística · estructura",
}


def tema(titulo, subtitulo, columnas=1, ancho=12, alto=5.5):
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 10, "text.color": TINTA,
        "xtick.color": TINTA, "ytick.color": TINTA, "axes.labelcolor": TINTA,
        "axes.titlecolor": TINTA, "axes.spines.top": False, "axes.spines.right": False,
    })
    fig, axes = plt.subplots(1, columnas, figsize=(ancho, alto), facecolor=FONDO)
    fig.text(0.06, 0.94, titulo, size=22, weight="bold")
    fig.text(0.06, 0.885, subtitulo, size=11, color="#496580")
    for ax in np.atleast_1d(axes):
        ax.set_facecolor(FONDO)
    return fig, axes


def caracteristicas(origen, destino):
    indice = pd.read_csv(origen / "indice.csv", index_col="cantico_id")
    fig, axes = tema("Tres vistas del mismo corpus",
                     "Proyecciones de dos componentes · cada punto es un cántico", 3, ancho=15)
    vistas = [("svd_palabras", "TF-IDF de palabras · SVD"), ("svd_caracteres", "TF-IDF de caracteres · SVD"),
              ("pca_minilm", "MiniLM · PCA")]
    for ax, (archivo, titulo) in zip(axes, vistas, strict=True):
        datos = pd.read_csv(origen / f"{archivo}.csv", index_col="cantico_id").join(indice["region"])
        for region, grupo in datos.groupby("region", sort=False):
            ax.scatter(grupo["componente_1"], grupo["componente_2"], s=21, label=region,
                       alpha=0.64, color=REGIONES[region], edgecolors="none")
        ax.set(title=titulo, xlabel="Componente 1", ylabel="Componente 2")
        ax.grid(alpha=0.15)
    axes[-1].legend(frameon=False, loc="upper right")
    fig.subplots_adjust(top=0.78, bottom=0.13, wspace=0.28)
    guardar(fig, destino / "01_caracteristicas.png")


def bases(origen, destino):
    region = pd.read_csv(origen / "region_modelos.csv").sort_values("f1_macro")
    polaridad = pd.read_csv(origen / "polaridad_acuerdo.csv", index_col=0)
    fig, axes = tema("Qué pueden distinguir las líneas base",
                     "Región con clubes reservados y acuerdo de polaridad sobre los mismos 550 cánticos", 2)
    ax = axes[0]
    colores = ["#a2b5c7" if m == "mayoritaria" else "#247b8a" for m in region["modelo"]]
    ax.barh(region["modelo"].map(MODELOS), region["f1_macro"], color=colores, height=0.64)
    for i, valor in enumerate(region["f1_macro"]):
        ax.text(valor + 0.008, i, f"{valor:.3f}", va="center")
    ax.axvline(region.loc[region["modelo"].eq("mayoritaria"), "f1_macro"].iloc[0],
               color="#68839b", linestyle="--", lw=1, zorder=0)
    ax.set(title="Diagnóstico de procedencia", xlabel="F1 macro fuera de muestra", xlim=(0, 0.40))
    ax.grid(axis="x", alpha=0.16)
    ax = axes[1]
    ax.imshow(polaridad.to_numpy(), cmap="Blues", vmin=0, vmax=250)
    for (i, j), n in np.ndenumerate(polaridad.to_numpy()):
        ax.text(j, i, str(n), ha="center", va="center", color="white" if n >= 130 else TINTA)
    ax.set_xticks(range(3), labels=polaridad.columns)
    ax.set_yticks(range(3), labels=polaridad.index)
    ax.set(title="Cruce de polaridad", xlabel="XLM-T", ylabel="RoBERTuito")
    fig.subplots_adjust(left=0.25, right=0.95, top=0.78, bottom=0.14, wspace=0.42)
    fig.savefig(destino / "02_lineas_base.png", dpi=160, facecolor=FONDO)
    plt.close(fig)


def guardar(fig, ruta):
    fig.savefig(ruta, dpi=150, facecolor=FONDO)
    plt.close(fig)


def nombre_etiqueta(valor):
    if valor.endswith(":desprecio"):
        return "desprecio · rival" if valor.startswith("rival:") else "desprecio · emoción"
    return valor.split(":", 1)[-1].replace("_", " ")


def matriz_plot(ax, datos, escala, etiqueta_color, anotar=False, marca=None, paleta="RdBu_r"):
    imagen = ax.imshow(datos.to_numpy(), cmap=paleta, vmin=escala[0], vmax=escala[1], aspect="auto")
    ax.set_xticks(range(datos.shape[1]), labels=[nombre_etiqueta(x) for x in datos.columns], rotation=42, ha="right")
    ax.set_yticks(range(datos.shape[0]), labels=datos.index)
    ax.tick_params(axis="both", labelsize=8, length=0)
    if anotar:
        for (i, j), valor in np.ndenumerate(datos.to_numpy()):
            if np.isfinite(valor):
                sufijo = "*" if marca is not None and marca.iloc[i, j] else ""
                formato = ".0f" if escala[1] == 100 else ".2f"
                color = "white" if abs(valor) > max(abs(x) for x in escala) * 0.63 else TINTA
                ax.text(j, i, f"{valor:{formato}}{sufijo}", ha="center", va="center", color=color, fontsize=7)
    ax.figure.colorbar(imagen, ax=ax, pad=0.025, fraction=0.025, label=etiqueta_color)


def contraste_nli(origen, destino):
    datos = pd.read_csv(origen / "nli_contraste.csv")
    partes = datos["etiqueta"].str.split(":", n=1, expand=True)
    datos = datos.assign(dimension=partes[0], nombre=partes[1])
    fig, axes = plt.subplots(2, 2, figsize=(12, 10.4), facecolor=FONDO)
    titulos = {"emocional": "Emociones", "identidad": "Identidad", "rival": "Rivalidad", "funcion": "Función"}
    for ax, (dimension, titulo) in zip(axes.ravel(), titulos.items(), strict=True):
        grupo = datos.query("dimension == @dimension").sort_values("prevalencia_pct")
        ax.set_facecolor(FONDO)
        ax.barh(grupo["nombre"], grupo["prevalencia_pct"], color=DIMENSIONES[dimension], height=0.66)
        ax.scatter(grupo["prevalencia_contraste_pct"], grupo["nombre"], color="#172942",
                   edgecolor="white", linewidth=0.45, s=34, zorder=3)
        ax.set(title=titulo, xlim=(0, 100), xlabel="% de cánticos")
        ax.grid(axis="x", alpha=0.14)
    axes[0, 0].barh([], [], color="#25698c", label="BGE-M3 · hipótesis explícitas")
    alternativa = datos.iloc[0]
    modelos = {"nli_mdeberta": "mDeBERTa-v3", "nli_beto": "BETO-XNLI"}
    formulaciones = {"A_etiqueta": "plantilla", "B_hipotesis": "hipótesis explícitas"}
    axes[0, 0].scatter([], [], color="#172942",
                       label=f"{modelos[alternativa.modelo_contraste]} · {formulaciones[alternativa.formulacion_contraste]}")
    fig.legend(*axes[0, 0].get_legend_handles_labels(), loc="lower center", frameon=False, ncol=2)
    fig.suptitle("Las 33 etiquetas bajo dos configuraciones NLI", fontsize=21, fontweight="bold", color=TINTA)
    fig.text(0.5, 0.925, "Umbral 0,50 · regla implicación frente al resto · n = 550", ha="center")
    fig.subplots_adjust(left=0.17, right=0.97, top=0.87, bottom=0.10, wspace=0.48, hspace=0.42)
    guardar(fig, destino / "03_dimensiones.png")


def espacios(origen, destino):
    tabla = pd.read_csv(origen / "correlacion_espacios_final.csv", index_col=0)
    varianza = pd.read_csv(origen / "varianza_acumulada.csv")
    histograma = pd.read_csv(origen / "histograma_cosenos.csv")
    fig, ax = tema("Complementariedad de los espacios",
                    "Distribución y concordancia de cosenos · varianza acumulada", 3, ancho=15)
    matriz_plot(ax[0], tabla, (0, 1), "ρ de Spearman", anotar=True, paleta="GnBu")
    for nombre, color in zip(tabla.columns, DIMENSIONES.values()):
        datos = histograma.query("espacio == @nombre").sort_values("inferior")
        bordes = np.r_[datos["inferior"].to_numpy(), datos["superior"].iloc[-1]]
        ax[1].stairs(datos["porcentaje"], bordes, color=color, lw=1.6)
        ax[2].plot(varianza["componentes"], varianza[nombre] * 100, label=nombre, color=color, lw=2)
    ax[1].set(xlabel="Coseno", ylabel="% de pares por intervalo", xlim=(-0.2, 1))
    ax[2].legend(frameon=False)
    ax[2].set(xlabel="Componentes", ylabel="% de varianza acumulada")
    for eje in ax[1:]:
        eje.grid(alpha=0.15)
    fig.subplots_adjust(left=0.12, top=0.78, bottom=0.19, wspace=0.45)
    guardar(fig, destino / "04_espacios.png")


def coocurrencia(origen, destino):
    tabla = pd.read_csv(origen / "correlacion_etiquetas.csv", index_col=0)
    tabla.index = tabla.index.map(nombre_etiqueta)
    fig, ax = tema("Coocurrencia de las puntuaciones NLI",
                   "ρ de Spearman entre las 33 hipótesis sobre el mismo corpus", ancho=12, alto=10)
    matriz_plot(ax, tabla, (-1, 1), "ρ de Spearman")
    for limite in (11.5, 17.5, 24.5):
        ax.axhline(limite, color=TINTA, linewidth=0.65)
        ax.axvline(limite, color=TINTA, linewidth=0.65)
    ax.tick_params(axis="x", labelrotation=75)
    fig.subplots_adjust(left=0.22, right=0.96, top=0.82, bottom=0.22)
    guardar(fig, destino / "05_coocurrencia.png")


def emociones_comparadas(origen, destino):
    datos = pd.read_csv(origen / "conceptos_emocion.csv", index_col=0)
    modelos = ["RoBERTuito", "XLM-T emoción ES", "GoEmotions", "Tabularis", "BGE-M3"]
    fig, ax = tema("Un mismo concepto según cada modelo",
                   "Porcentaje de letras con el concepto asignado · n = 550", ancho=12, alto=7)
    for i, (columna, modelo, color) in enumerate(zip(datos, modelos, [*DIMENSIONES.values(), "#475066"], strict=True)):
        presente = datos[columna].notna().to_numpy()
        y = np.arange(len(datos)) + (i - 2) * 0.15
        ax.barh(y[presente], datos.loc[presente, columna], color=color, height=0.14, label=modelo)
    ax.set_yticks(range(len(datos)), datos.index)
    ax.invert_yaxis()
    ax.set(xlabel="% de cánticos", xlim=(0, 83))
    ax.grid(axis="x", alpha=0.16)
    ax.legend(fontsize=8, frameon=False, loc="lower right")
    fig.subplots_adjust(left=0.17, top=0.81, bottom=0.13)
    guardar(fig, destino / "06_emociones.png")


def perfiles_regionales(origen, destino):
    datos = pd.read_csv(origen / "afecto_region.csv")
    micro = datos.pivot(index="etiqueta", columns="region", values="micro_pct")
    macro = datos.pivot(index="etiqueta", columns="region", values="macro_club_pct")
    seleccion = (micro.max(axis=1) - micro.min(axis=1)).nlargest(12).index
    fig, ax = tema("La composición cambia el perfil regional",
                   "Doce etiquetas con mayor diferencia bruta · porcentajes de activación", 2, alto=7)
    for eje, valores, titulo in zip(ax, (micro, macro), ("Cada letra pesa igual", "Cada club pesa igual"), strict=True):
        tabla = valores.loc[seleccion].rename(index=nombre_etiqueta)
        matriz_plot(eje, tabla, (0, 100), "%", anotar=True, paleta="GnBu")
        eje.set_title(titulo, pad=14)
    fig.subplots_adjust(left=0.21, top=0.79, bottom=0.16, wspace=0.8)
    guardar(fig, destino / "07_regiones.png")


def perfiles_clubes(origen, destino):
    datos = pd.read_csv(origen / "afecto_club.csv")
    seleccion = datos.query("n_canticos >= 15").sort_values("n_canticos", ascending=False)
    etiquetas = [x for x in seleccion if ":" in x]
    nombres = seleccion["nombre_corto"] + " (n=" + seleccion["n_canticos"].astype(str) + ")"
    from canticos_futbol.evaluation.perfiles import ETIQUETAS_CLUB
    tabla = seleccion.set_axis(nombres)[[x for x in ETIQUETAS_CLUB if x in etiquetas]]
    fig, ax = tema("Perfiles de los clubes con más cobertura",
                   "Clubes con al menos 15 cánticos · porcentajes de activación", ancho=13, alto=7)
    matriz_plot(ax, tabla, (0, 100), "%", anotar=True, paleta="GnBu")
    fig.subplots_adjust(left=0.26, top=0.81, bottom=0.22)
    guardar(fig, destino / "08_clubes.png")


def controles_composicion(origen, destino):
    datos = pd.read_csv(origen / "control_composicion.csv")
    nli = ["emocional:euforia", "identidad:memoria colectiva", "emocional:orgullo", "emocional:amor"]
    fig, axes = plt.subplots(2, 2, figsize=(11, 6), facecolor=FONDO, sharey=True)
    columnas = ["bruta_pct", "barrabrava_pct", "estandarizada_pct"]
    for ax, etiqueta in zip(axes.ravel(), nli, strict=True):
        ax.set_facecolor(FONDO)
        for fila in datos.loc[datos["etiqueta"].eq(etiqueta)].itertuples(index=False):
            ax.plot(range(3), [getattr(fila, c) for c in columnas], color=REGIONES[fila.region],
                    marker="o", label=fila.region, lw=2)
        ax.set_xticks(range(3), ["Bruta", "Barrabrava.net", "Ajustada por longitud"])
        ax.set_ylim(0, 100)
        ax.set_title(nombre_etiqueta(etiqueta))
        ax.grid(axis="y", alpha=0.18)
    for ax in axes[:, 0]:
        ax.set_ylabel("% de cánticos")
    fig.suptitle("Sensibilidad a fuente y longitud", fontsize=21, fontweight="bold", color=TINTA)
    fig.legend(*axes[0, 0].get_legend_handles_labels(), loc="lower center", ncol=3, frameon=False)
    fig.subplots_adjust(top=0.83, bottom=0.14, hspace=0.48)
    guardar(fig, destino / "09_composicion.png")


def asociaciones(origen, destino):
    datos = pd.read_csv(origen / "referente_afecto.csv")
    magnitud = datos.pivot(index="referente", columns="etiqueta", values="diferencia")
    fila = datos.drop_duplicates("referente").set_index("referente")["n_con"]
    etiquetas = datos["etiqueta"].drop_duplicates()
    magnitud = magnitud[etiquetas]
    marcas = datos.pivot(index="referente", columns="etiqueta", values="club_excluye_cero").reindex_like(magnitud)
    facetas = [f"{e.replace('_', ' ')} (n={fila[e]})" for e in magnitud.index]
    fig, ax = tema("Referentes y puntuación afectiva",
                   "Diferencia con − sin referente · * intervalo bootstrap por club excluye cero", ancho=16, alto=6)
    matriz_plot(ax, magnitud.set_axis(facetas), (-0.36, 0.36), "Diferencia", anotar=True, marca=marcas)
    fig.subplots_adjust(left=0.20, top=0.78, bottom=0.23)
    guardar(fig, destino / "10_referentes_afecto.png")

    enlaces = datos.loc[datos["club_excluye_cero"]]
    if enlaces.empty:
        return
    r = dict(zip(enlaces["referente"].drop_duplicates(), np.linspace(0.95, 0.04, enlaces["referente"].nunique())))
    e = dict(zip(enlaces["etiqueta"].drop_duplicates(), np.linspace(0.95, 0.04, enlaces["etiqueta"].nunique())))
    fig, ax = tema("Red de asociaciones entre referentes y etiquetas",
                   "Intervalos bootstrap por club que excluyen cero · grosor proporcional a la diferencia", ancho=12, alto=8)
    for relacion in enlaces.itertuples():
        ax.plot([0, 1], [r[relacion.referente], e[relacion.etiqueta]],
                color="#ad3c38" if relacion.diferencia > 0 else "#2972a7", alpha=0.58,
                lw=0.7 + 10 * abs(relacion.diferencia))
    for nodo, y in r.items():
        ax.scatter(0, y, color=TINTA, s=35)
        ax.text(-0.03, y, nodo.replace("_", " "), ha="right", va="center", size=9)
    for nodo, y in e.items():
        ax.scatter(1, y, color=TINTA, s=35)
        ax.text(1.03, y, nombre_etiqueta(nodo), va="center", size=9)
    ax.plot([], [], color="#ad3c38", label="Mayor puntuación")
    ax.plot([], [], color="#2972a7", label="Menor puntuación")
    ax.legend(frameon=False, loc="lower center", bbox_to_anchor=(0.5, -0.04), ncol=2)
    ax.set(xlim=(-0.62, 1.55), ylim=(-0.08, 1.01))
    ax.axis("off")
    fig.subplots_adjust(top=0.80, bottom=0.10)
    guardar(fig, destino / "11_red_referente_afecto.png")


def entidades_y_clubes(origen, destino):
    datos = pd.read_csv(origen / "entidades_frecuentes.csv")
    columnas = [x for x in datos if ":" in x]
    filas = datos["entidad"] + " (n=" + datos["n_canticos"].astype(str) + ")"
    fig, ax = tema("Perfil de las entidades más frecuentes",
                   "Puntuación media menos el promedio del corpus · entidades en al menos cinco letras", ancho=15, alto=7)
    matriz_plot(ax, datos.set_axis(filas)[columnas], (-0.32, 0.32), "Diferencia respecto al corpus")
    fig.subplots_adjust(left=0.19, top=0.79, bottom=0.21)
    guardar(fig, destino / "12_entidades_frecuentes.png")

    red = pd.read_csv(origen / "red_clubes.csv")
    nodos = sorted(set(red["origen"]) | set(red["destino"]))
    angulos = np.linspace(0, 2 * np.pi, len(nodos), endpoint=False)
    posiciones = dict(zip(nodos, zip(np.cos(angulos), np.sin(angulos)), strict=True))
    recibidas = red.groupby("destino")["canticos"].sum()
    fig, ax = tema("Clubes que aparecen en cánticos de otros clubes",
                   "Cada flecha va del club del cántico al club mencionado", ancho=10, alto=8)
    for fila in red.itertuples(index=False):
        ax.annotate("", xy=posiciones[fila.destino], xytext=posiciones[fila.origen],
                    arrowprops={"arrowstyle": "-|>", "color": "#5281a6", "lw": 0.6 + 0.7 * fila.canticos,
                                "shrinkA": 10, "shrinkB": 12, "connectionstyle": "arc3,rad=0.13"})
    for nombre, (x, y) in posiciones.items():
        ax.scatter(x, y, s=35 + recibidas.get(nombre, 0) * 12, color="#1a5476", zorder=3)
        alineacion = "left" if x > 0.8 else "right" if x < -0.8 else "center"
        ax.text(x * 1.19, y * 1.19, nombre, ha=alineacion, va="center", size=8)
    ax.set(xlim=(-1.63, 1.63), ylim=(-1.28, 1.28), aspect="equal")
    ax.axis("off")
    fig.subplots_adjust(top=0.78, bottom=0.07, left=0.05, right=0.95)
    guardar(fig, destino / "13_red_clubes.png")


def contexto(origen, destino):
    datos = pd.read_csv(origen / "contexto_club.csv")
    tabla = datos.pivot(index="indicador", columns="variable", values="rho")
    mascara = datos.pivot(index="indicador", columns="variable", values="q_bh").lt(0.05)
    nombres = {"seguidores_instagram": "Seguidores", "tasa_clasificacion": "Clasificación",
               "titulos_liga_hasta_2026_I": "Títulos", "promedio_asistencia_2025": "Asistencia"}
    tabla = tabla.rename(columns=nombres, index=nombre_etiqueta)
    fig, ax = tema("Perfiles textuales y variables de los clubes",
                   "Spearman · 12 clubes · 60 contrastes · * q de Benjamini–Hochberg < 0,05", ancho=10, alto=7.8)
    matriz_plot(ax, tabla, (-1, 1), "ρ de Spearman", anotar=True, marca=mascara)
    fig.subplots_adjust(left=0.30, top=0.81, bottom=0.18)
    guardar(fig, destino / "14_contexto_club.png")


def perfiles_regionales_completos(origen, destino):
    datos = pd.read_csv(origen / "afecto_region.csv")
    completo = pd.read_csv(origen / "nli_contraste.csv").set_index("etiqueta")["prevalencia_pct"]
    micro = datos.pivot(index="etiqueta", columns="region", values="micro_pct").loc[completo.index]
    soportes = datos.drop_duplicates("region").set_index("region")
    etiquetas = {r: f"{r} (n={soportes.at[r, 'n_canticos']})" for r in micro.columns}
    diferencia = micro.sub(completo, axis=0)
    fig, axes = tema("Las 33 etiquetas por región",
                      "Prevalencia por cántico y diferencia frente al corpus", 2, ancho=13, alto=12)
    for ax, tabla, titulo, escala, unidad, paleta in [
        (axes[0], micro, "Prevalencia regional", (0, 100), "% de cánticos", "GnBu"),
        (axes[1], diferencia, "Diferencia frente al corpus", (-32, 32), "Puntos porcentuales", "RdBu_r"),
    ]:
        matriz_plot(ax, tabla.rename(columns=etiquetas, index=nombre_etiqueta), escala, unidad, anotar=True, paleta=paleta)
        for limite in (11.5, 17.5, 24.5):
            ax.axhline(limite, color=TINTA, lw=0.6)
        ax.set_title(titulo, pad=12)
    fig.subplots_adjust(left=0.21, right=0.94, top=0.83, bottom=0.10, wspace=0.82)
    guardar(fig, destino / "15_perfil_region_completo.png")


def graficar(origen, destino):
    destino.mkdir(parents=True, exist_ok=True)
    for grafica in (caracteristicas, bases, contraste_nli, espacios, coocurrencia, emociones_comparadas,
                    perfiles_regionales, perfiles_clubes, controles_composicion, asociaciones,
                    entidades_y_clubes, contexto, perfiles_regionales_completos):
        grafica(origen, destino)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origen", type=Path, default=DESTINO)
    parser.add_argument("--destino", type=Path, default=RAIZ / "docs/modeling/evidencia")
    args = parser.parse_args()
    graficar(args.origen, args.destino)


if __name__ == "__main__":
    main()
