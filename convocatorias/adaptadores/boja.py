"""BOJA. El calendario del año enlaza cada día con su boletín o, si hubo
extraordinarios, con una página que los lista. Se leen todos."""
from __future__ import annotations

import re
from datetime import date
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..extraccion import MESES
from ..modelos import Anuncio
from ..red import NoExiste
from . import html

BASE = "https://www.juntadeandalucia.es/eboja/"
SECCION = re.compile(r"(?:^|/)s53(?:\.html)?$")          # 2.2 Oposiciones, concursos y otras convocatorias
CONFIG = {
    "documento": r"/boja/(?P<id>\d{4}/\d+/\d+)(?:\.html)?$",
    "organismo_en": "parrafo",
    "seccion": "Oposiciones, concursos",
}


def enlace_del_dia(contenido: bytes, dia: date) -> str | None:
    for tabla in BeautifulSoup(contenido, "lxml").find_all("table"):
        titulo = tabla.find("caption")
        if titulo and titulo.get_text(strip=True).lower() == MESES[dia.month - 1]:
            for a in tabla.find_all("a", href=True):
                if a.get_text(strip=True) == str(dia.day):
                    return a["href"]
    return None


def leer(cliente, fuente: dict, dia: date) -> list[Anuncio]:
    try:
        calendario, _ = cliente.bytes(f"{BASE}{dia.year}.html")
    except NoExiste:                                      # los primeros días de enero puede no existir aún
        return []
    href = enlace_del_dia(calendario, dia)
    if not href:
        return []
    url = urljoin(BASE, href)
    if re.search(r"/\d{8}\.html$", url):
        lista, _ = cliente.bytes(url)
        enlaces = [a["href"] for a in BeautifulSoup(lista, "lxml").find_all("a", href=True)]
        boletines = [urljoin(url, h) for h in enlaces if re.match(rf"(?:/eboja/)?{dia.year}/\d+/(?:index\.html)?$", h)]
        if not boletines:
            raise ValueError(f"La página del {dia:%d/%m} no lista boletines")
    else:
        boletines = [url]
    salida: dict[str, Anuncio] = {}
    for boletin in dict.fromkeys(boletines):
        contenido, _ = cliente.bytes(boletin)
        paginas = [(contenido, boletin)]                  # la portada trae la primera sección
        for a in BeautifulSoup(contenido, "lxml").find_all("a", href=True):
            if SECCION.search(a["href"]):
                url_seccion = urljoin(boletin, a["href"])
                paginas.append((cliente.bytes(url_seccion)[0], url_seccion))
                break
        for pagina, url_pagina in paginas:
            salida |= {x.id: x for x in html.analizar(pagina, {**CONFIG, "id": fuente["id"]}, dia, url_pagina)}
    return list(salida.values())
