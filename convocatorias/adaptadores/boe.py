"""API de datos abiertos del BOE: sección II.B, Oposiciones y concursos."""
from __future__ import annotations

from datetime import date

from lxml import etree

from ..modelos import Anuncio
from ..red import NoExiste

URL = "https://www.boe.es/datosabiertos/api/boe/sumario/{:%Y%m%d}"


def leer(cliente, fuente: dict, dia: date) -> list[Anuncio]:
    try:
        contenido, _ = cliente.bytes(URL.format(dia), acepta="application/xml")
    except NoExiste:
        return []
    return analizar(contenido, fuente["id"], dia)


def analizar(contenido: bytes, fuente: str, dia: date) -> list[Anuncio]:
    raiz = etree.fromstring(contenido, etree.XMLParser(resolve_entities=False, no_network=True))
    if raiz.findtext("status/code") != "200":
        raise ValueError(f"Respuesta inesperada del BOE: {raiz.findtext('status/text')}")
    salida = []
    for item in raiz.iterfind(".//seccion[@codigo='2B']//item"):
        dep = next(item.iterancestors("departamento"), None)
        epi = next(item.iterancestors("epigrafe"), None)
        salida.append(Anuncio(
            fuente=fuente,
            id=item.findtext("identificador"),
            titulo=" ".join((item.findtext("titulo") or "").split()),
            fecha=dia,
            url=item.findtext("url_html"),
            url_texto=item.findtext("url_xml"),
            organismo=dep.get("nombre", "") if dep is not None else "",
            seccion=epi.get("nombre", "") if epi is not None else "",
        ))
    return salida
