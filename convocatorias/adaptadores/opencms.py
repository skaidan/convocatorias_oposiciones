"""Portales provinciales con la plataforma de Sevilla y Granada: una página por fecha, .../buscador/BOP-30-12-2026/

Cada anuncio es un <li> con enlace a su ficha, título y código (BOP-SE-2026-250001). El PDF está en la ficha.
"""
from __future__ import annotations

import re
from datetime import date
from urllib.parse import urljoin

from ..modelos import Anuncio
from ..red import NoExiste, sopa_de

CODIGO = re.compile(r"\bBOP-[A-Z]+-\d{4}-\d{4,}\b")


def leer(cliente, fuente: dict, dia: date) -> list[Anuncio]:
    url = f"{fuente['base']}/publica/consulta-de-bops/buscador/BOP-{dia:%d-%m-%Y}/"
    try:
        contenido, _ = cliente.bytes(url)
    except NoExiste:                             # ese día no hubo boletín
        return []
    return analizar(contenido, fuente, dia, url)


def analizar(contenido: bytes, fuente: dict, dia: date, url: str) -> list[Anuncio]:
    sopa = sopa_de(contenido)
    texto = " ".join(sopa.get_text(" ").split())
    if f"del {dia:%d/%m/%Y}" not in texto:       # "Página no encontrada"
        return []
    salida = {}
    for li in sopa.find_all("li"):
        enlace = li.find("a", href=re.compile(r"/buscador-anuncios/anuncio/"))
        titulo = li.find(re.compile(r"^h[2-6]$"))
        codigo = CODIGO.search(li.get_text(" "))
        if not (enlace and titulo and codigo) or li.find("li"):
            continue
        propio = " ".join(titulo.get_text(" ").split())
        resto = [" ".join(t.split()) for t in li.find_all(string=True) if titulo not in t.parents and enlace not in t.parents]
        organismo = next((t for t in resto if len(t) > 3 and not CODIGO.search(t) and not re.fullmatch(r"[\d/]+", t)), "")
        destino = urljoin(url, enlace["href"])
        salida[codigo[0]] = Anuncio(fuente=fuente["id"], id=codigo[0], titulo=propio, fecha=dia, url=destino,
                                    url_texto=destino, organismo=organismo)
    m = re.search(r"Resultados del \d+ al \d+ de (\d+)", texto)
    if m and int(m[1]) != len(salida):           # paginado, o ha cambiado el diseño: mejor avisar que perder anuncios
        raise ValueError(f"la web anuncia {m[1]} anuncios y se han leído {len(salida)}")
    return list(salida.values())
