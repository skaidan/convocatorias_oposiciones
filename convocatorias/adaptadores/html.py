"""Lector genérico de sumarios HTML, configurado desde fuentes.yaml.

Sirve para boletines cuyo sumario sigue el patrón
encabezado (organismo) -> párrafo (título) -> enlace al documento.
En `url` y `documento` se puede usar {d:%d/%m/%Y} y demás formatos de fecha.
"""
from __future__ import annotations

import re
from datetime import date
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..modelos import Anuncio
from ..red import NoExiste


def leer(cliente, fuente: dict, dia: date) -> list[Anuncio]:
    url = fuente["url"].format(d=dia)
    try:
        contenido, _ = cliente.bytes(url)
    except NoExiste:
        return []
    return analizar(contenido, fuente, dia, url)


def analizar(contenido: bytes, fuente: dict, dia: date, url: str) -> list[Anuncio]:
    # La fecha dentro del patrón evita tomar por bueno el "último boletín" que
    # algunas webs devuelven cuando se pide un día sin publicación.
    patron = re.compile(fuente["documento"].replace("{fecha}", format(dia, fuente["fecha_documento"])))
    seccion_ok = re.compile(fuente.get("seccion", ""), re.I)
    encabezados: dict[int, str] = {}
    titulo, salida = "", {}
    for nodo in BeautifulSoup(contenido, "lxml").find_all(re.compile(r"^(h[1-6]|p|a)$")):
        texto = " ".join(nodo.get_text(" ", strip=True).split())
        if nodo.name[0] == "h":
            nivel = int(nodo.name[1])
            encabezados = {n: t for n, t in encabezados.items() if n < nivel}
            encabezados[nivel] = texto
        elif nodo.name == "p":
            if texto and not nodo.find("a"):
                titulo = texto
        else:
            m = patron.search(nodo.get("href", ""))
            ruta = " / ".join(encabezados[n] for n in sorted(encabezados))
            if not m or not titulo or not seccion_ok.search(ruta) or m["id"] in salida:
                continue
            enlace = urljoin(url, nodo["href"])
            salida[m["id"]] = Anuncio(
                fuente=fuente["id"], id=m["id"], titulo=titulo, fecha=dia,
                url=enlace, url_texto=enlace,
                organismo=encabezados[max(encabezados)] if encabezados else "",
                seccion=ruta,
            )
    return list(salida.values())
