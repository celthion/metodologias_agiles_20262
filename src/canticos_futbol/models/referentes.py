"""Búsqueda auditable de nombres y apodos, con posiciones sobre texto_modelo."""

import re
import unicodedata
from collections import defaultdict

import pandas as pd

from canticos_futbol.models.configuracion import RAIZ, evidencia

PREFIJOS_EXCLUIDOS = {
    "america": ("de ", "copa "),
    "nacional": ("seleccion ", "himno ", "campeonato ", "torneo ", "liga "),
}


def normalizar_alineado(texto):
    salida = []
    for caracter in texto:
        base = "".join(c for c in unicodedata.normalize("NFKD", caracter.casefold()) if not unicodedata.combining(c))
        salida.append(base if len(base) == 1 else caracter.casefold()[:1] or " ")
    return "".join(salida)


def menciones_diccionario(corpus):
    catalogo = pd.read_csv(RAIZ / "data/source/clubes.csv", keep_default_na=False)
    territorios = defaultdict(set)
    for fila in catalogo.itertuples(index=False):
        for nombre in (fila.ciudad_sede, fila.departamento):
            territorios[normalizar_alineado(nombre).replace(" d. c.", "").strip()].add(fila.club_id)

    diccionario = pd.read_csv(evidencia("diccionario_referentes.csv"))
    patrones = []
    for fila in diccionario.itertuples(index=False):
        cuerpo = r"[\s-]+".join(re.escape(palabra) for palabra in fila.forma.split())
        articulo = r"(?:el|al|del)\s+" if fila.tipo_alias == "homonimo_con_articulo" else ""
        patron = re.compile(rf"(?<![a-z0-9ñ]){articulo}({cuerpo})(?![a-z0-9ñ])")
        patrones.append((fila, patron))
    filas = []
    for cid, texto, club in corpus[["texto_modelo", "club_id"]].itertuples():
        normalizado = normalizar_alineado(texto)
        candidatos = [(m.start(1), m.end(1), fila) for fila, patron in patrones for m in patron.finditer(normalizado)
                      if not normalizado[:m.start(1)].endswith(PREFIJOS_EXCLUIDOS.get(fila.forma, ()))]
        candidatos.sort(key=lambda c: (-(c[1] - c[0]), c[2].categoria != "club", c[0]))
        ocupados = set()
        for inicio, fin, fila in candidatos:
            posiciones = set(range(inicio, fin))
            if ocupados & posiciones:
                continue
            ocupados.update(posiciones)
            if fila.categoria == "club":
                relacion = "club_propio" if fila.referente == club else "otro_club"
            elif fila.tipo_alias == "pais":
                relacion = "pais"
            else:
                relacion = "territorio_propio" if club in territorios[fila.referente] else "otro_territorio"
            filas.append((cid, inicio, fin, texto[inicio:fin], fila.forma, fila.categoria, fila.referente,
                          fila.tipo_alias, relacion))
    columnas = ["cantico_id", "inicio", "fin", "mencion", "forma", "categoria", "referente", "tipo_alias", "relacion"]
    return pd.DataFrame(filas, columns=columnas)


def cobertura(entidades, referencia):
    por_cantico = {c: tabla for c, tabla in entidades.groupby("cantico_id")}
    tipos = []
    for cid, a, b in referencia[["cantico_id", "inicio", "fin"]].itertuples(index=False):
        grupo = por_cantico.get(cid)
        coincidencias = [] if grupo is None else grupo.loc[(grupo["inicio"] < b) & (grupo["fin"] > a), "tipo"]
        tipos.append(next(iter(coincidencias), None))
    return pd.Series(tipos, index=referencia.index, dtype="object")


def enlazar(entidades, referencia):
    por_cantico = {c: tabla for c, tabla in referencia.groupby("cantico_id")}
    filas = []
    for cid, a, b in entidades[["cantico_id", "inicio", "fin"]].itertuples(index=False):
        grupo = por_cantico.get(cid)
        enlace = None if grupo is None else next(
            grupo.loc[(grupo["inicio"] < b) & (grupo["fin"] > a), ["categoria", "referente", "relacion"]]
            .itertuples(index=False, name=None), None
        )
        filas.append(enlace or (None, None, None))
    columnas = ["categoria_diccionario", "referente_diccionario", "relacion_diccionario"]
    return entidades.join(pd.DataFrame(filas, columns=columnas, index=entidades.index))
