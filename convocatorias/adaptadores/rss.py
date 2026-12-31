"""Lector genérico de RSS 2.0 y Atom."""
from __future__ import annotations

import re
from datetime import date, datetime
from email.utils import parsedate_to_datetime

from bs4 import BeautifulSoup
from lxml import etree

from ..modelos import Anuncio


def leer(cliente, fuente: dict, dia: date) -> list[Anuncio]:
    contenido, _ = cliente.bytes(fuente["url"])
    return analizar(contenido, fuente, dia)


def _fecha(texto: str) -> date | None:
    for lector in (parsedate_to_datetime, lambda t: datetime.fromisoformat(t.replace("Z", "+00:00"))):
        try:
            return lector(texto.strip()).date()
        except (ValueError, TypeError):
            pass
    return None


def analizar(contenido: bytes, fuente: dict, dia: date) -> list[Anuncio]:
    raiz = etree.fromstring(contenido, etree.XMLParser(resolve_entities=False, no_network=True, recover=True))
    if raiz is None:
        raise ValueError("El RSS no es XML válido")
    salida, sin_fecha = [], 0
    del_canal = None
    if fuente.get("fecha_del_canal"):            # RSS con solo el boletín del día: vale la fecha general
        for n in ("pubDate", "lastBuildDate", "date", "updated"):
            del_canal = del_canal or _fecha("".join(raiz.xpath(f"(/*/*[local-name()='channel']/*[local-name()='{n}'] | /*/*[local-name()='{n}'])[1]//text()")))
    for item in raiz.xpath("//*[local-name()='item' or local-name()='entry']"):
        def campo(*nombres):
            for n in nombres:
                for nodo in item.xpath(f"./*[local-name()='{n}']"):
                    valor = "".join(nodo.itertext()).strip() or nodo.get("href", "")
                    if valor:
                        return valor
            return ""

        enlace, ident = campo("link"), campo("guid", "id")
        fecha = _fecha(campo("pubDate", "published", "updated", "date"))
        fecha = fecha or del_canal
        organismo = ""
        if "fecha_en_enlace" in fuente:          # RSS sin fechas: va dentro del enlace
            m = re.search(fuente["fecha_en_enlace"], enlace)
            fecha = datetime.strptime(m[1], fuente["formato_fecha"]).date() if m else None
        if fecha is None:
            sin_fecha += 1
            continue
        if fecha != dia:
            continue
        # Algunos RSS enlazan mal; la dirección buena se compone con el identificador
        if "id_partes" in fuente and (m := re.fullmatch(fuente["id_partes"], ident)):
            enlace = fuente["enlace"].format(**m.groupdict())
        titulo = campo("title")
        if fuente.get("organismo_en_titulo"):    # "AYUNTAMIENTO DE X - 2625/26"; el asunto va en la descripción
            organismo, titulo = re.sub(r"\s+-\s+\d+/\d+$", "", titulo), ""
        if "quitar_de_titulo" in fuente:
            titulo = re.sub(fuente["quitar_de_titulo"], "", titulo)
        detalle = BeautifulSoup(campo("description", "summary"), "lxml").get_text(" ", strip=True)
        if fuente.get("organismo_en_descripcion"):
            organismo, detalle = detalle, ""
        enlace = "".join(enlace.split())
        salida.append(Anuncio(
            fuente=fuente["id"], id=ident or enlace,
            titulo=" ".join(f"{titulo}. {detalle}".split()) .lstrip(". ") if detalle and detalle != titulo else titulo,
            fecha=dia, url=enlace, url_texto=enlace, organismo=organismo, seccion=campo("category"),
        ))
    if sin_fecha:
        raise ValueError(f"{sin_fecha} entradas del RSS sin fecha legible")
    return salida
