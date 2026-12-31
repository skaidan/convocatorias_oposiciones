"""BOP de Cádiz: listado de boletines -> sumario -> un solo PDF, en el que cada anuncio acaba con su número ("Nº 448.782")."""
from __future__ import annotations

import re
from datetime import date
from urllib.parse import urljoin

from ..extraccion import MESES
from ..filtro import parece_empleo
from ..modelos import Anuncio
from ..red import sopa_de

WEB = "https://www.bopcadiz.es/boletin/"
FECHA = re.compile(r"(\d{1,2}) (?:de )?(" + "|".join(MESES) + r") (?:de )?(\d{4})", re.I)
TITULO = re.compile(r"^(\d{1,3}(?:\.\d{3})*)\.-\s*(.+)$")


def leer(cliente, fuente: dict, dia: date) -> list[Anuncio]:
    url = boletin(cliente.bytes(WEB)[0], dia)
    if not url:
        return []
    anuncios = analizar(cliente.bytes(url)[0], fuente["id"], dia, url)
    if any(parece_empleo(a.titulo) for a in anuncios):
        textos = repartir(cliente.texto_documento(anuncios[0].url.split("#")[0]), [a.id.split("-")[1] for a in anuncios])
        for a in anuncios:
            a.texto = textos.get(a.id.split("-")[1], "")
    return anuncios


def boletin(contenido: bytes, dia: date) -> str:
    """Dirección del boletín de ese día, o nada si no lo hubo."""
    dias = {}
    for a in sopa_de(contenido).find_all("a", href=re.compile(r"/boletin/Boletin-")):
        if m := FECHA.search(" ".join(a.get_text(" ").split())):
            dias.setdefault(date(int(m[3]), MESES.index(m[2].lower()) + 1, int(m[1])), urljoin(WEB, a["href"]).rstrip("/") + "/")
    if not dias:
        raise ValueError("el listado de boletines de Cádiz no trae ninguno")
    if dia < min(dias):
        raise ValueError(f"el listado de boletines de Cádiz solo llega hasta el {min(dias):%d/%m/%Y}")
    return dias.get(dia, "")


def analizar(contenido: bytes, fuente: str, dia: date, url: str) -> list[Anuncio]:
    patron = re.compile(rf"BOP\d+[^/]*_{dia:%d-%m-%y}[^/]*\.pdf#page=")
    salida, seccion = {}, ""
    for nodo in sopa_de(contenido).find_all(["h3", "a"]):
        texto = " ".join(nodo.get_text(" ").split())
        if nodo.name == "h3":
            seccion = texto
        elif patron.search(nodo.get("href", "")) and (m := TITULO.match(texto)):
            organismo = "Diputación Provincial de Cádiz" if seccion.startswith("DIPUTACI") else m[2].split(". ")[0]
            # la web cuenta las páginas desde 0 y los lectores de PDF, desde 1
            enlace = re.sub(r"\d+$", lambda p: str(int(p[0]) + 1), nodo["href"])
            # sin url_texto: el PDF es de todos los anuncios y no se puede dar por texto de uno
            salida[m[1]] = Anuncio(fuente=fuente, id=f"{dia.year}-{m[1]}", titulo=m[2], fecha=dia, url=urljoin(url, enlace),
                                   organismo=organismo, seccion=seccion)
    if not salida:
        raise ValueError("el sumario de Cádiz no trae anuncios")
    return list(salida.values())


def repartir(texto: str, numeros: list[str]) -> dict[str, str]:
    """Parte el boletín por los números. Si falta uno, tampoco se da el siguiente: llevaría los dos mezclados."""
    fines = {m[1]: m.span() for m in re.finditer(r"\bN\s?[.º°ª]{1,2}\s*(\d{1,3}(?:\.\d{3})*)(?!\.?\d)", texto) if m[1] in numeros}
    salida, desde = {}, 0
    for n in numeros:
        if n in fines and desde is not None and fines[n][0] > desde:
            salida[n] = texto[desde:fines[n][0]].strip()
        desde = fines[n][1] if n in fines else None
    return salida
