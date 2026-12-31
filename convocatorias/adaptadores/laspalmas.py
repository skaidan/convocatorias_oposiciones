"""BOP de Las Palmas (lunes, miércoles y viernes), con su anexo. El sumario da los títulos, pero no enlaza cada anuncio:
solo existe el PDF del boletín entero. Por eso se clasifica por el título."""
from __future__ import annotations

import hashlib
import re
from datetime import date
from urllib.parse import urljoin

from bs4 import NavigableString

from ..modelos import Anuncio
from ..red import sopa_de

WEB = "https://www.boplaspalmas.net/nbop2/"
SUMARIOS = ("sumario.php?codigopub=1&fecha_mas_reciente={}", "sumario1.php?codigopub=2&fecha_mas_reciente={}")


def leer(cliente, fuente: dict, dia: date) -> list[Anuncio]:
    salida = []
    for sumario in SUMARIOS:
        contenido, _ = cliente.bytes(WEB + sumario.format(dia))
        salida += analizar(contenido, fuente["id"], dia)
    return salida


def analizar(contenido: bytes, fuente: str, dia: date) -> list[Anuncio]:
    sopa = sopa_de(contenido)
    if f"{dia:%d-%m-%y}" not in sopa.get_text(" "):
        raise ValueError("el sumario no es del día pedido")
    pdf = sopa.find("a", href=re.compile(r"/boletines/.+\.pdf$"))
    url = urljoin(WEB, pdf["href"]) if pdf else WEB
    salida, organismo = [], ""
    for x in sopa.body.descendants:
        if type(x) is not NavigableString or x.find_parent(["a", "script", "style"]):
            continue
        texto = " ".join(x.split())
        if texto.startswith("-") and len(texto) > 3:
            salida.append(Anuncio(fuente=fuente, id="", titulo=texto.lstrip("- "), fecha=dia, url=url, organismo=organismo))
        elif len(texto) > 6 and texto == texto.upper():
            organismo = texto
        elif texto and salida:
            salida[-1].titulo += " " + texto
    for a in salida:
        a.id = f"{dia:%Y%m%d}-" + hashlib.md5(f"{a.organismo}|{a.titulo}".encode()).hexdigest()[:10]
        a.texto = a.titulo
    return salida
