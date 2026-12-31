"""Lector genérico de sumarios HTML, configurado desde fuentes.yaml.

Patrón base: encabezado (organismo) -> párrafo (título) -> enlace al documento.

url               página del día; admite {d:%d/%m/%Y} y demás formatos de fecha
indice_rss        en vez de url: RSS con un elemento por boletín, del que se toma el del día
pasos             expresiones regulares: enlaces que hay que seguir hasta llegar al sumario
documento         expresión regular del enlace al documento, con un grupo <id>
fecha_documento   formato de {fecha} dentro de `documento`
fecha_en_pagina   exige que la página mencione el día pedido ("30 de diciembre de 2026")
seccion           solo anuncios cuya ruta de encabezados case con esto
ignorar_parrafo   párrafos que no son títulos
titulo_en         "anterior" (párrafo previo, por defecto), "mismo" (el párrafo que contiene el enlace),
                  "enlace" (el texto del propio enlace) o "enlace_anterior"
organismo_en      "encabezado" (por defecto) o "parrafo" (el que precede al título)
navegador         la web necesita JavaScript. Con `acciones` para llegar al día (admiten formatos de fecha)
                  y `senal`, un texto que demuestra que la página cargó
id_con_anio       antepone el año, si la numeración se reinicia cada enero
"""
from __future__ import annotations

import re
from datetime import date
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..extraccion import MESES
from ..modelos import Anuncio
from ..red import NoExiste
from . import rss


def leer(cliente, fuente: dict, dia: date) -> list[Anuncio]:
    if "indice_rss" in fuente:
        contenido, _ = cliente.bytes(fuente["indice_rss"])
        urls = [a.url for a in rss.analizar(contenido, {"id": fuente["id"]}, dia)]
    else:
        urls = [fuente["url"].format(d=dia)]
    pasos = fuente.get("pasos", [])
    salida: dict[str, Anuncio] = {}
    for paso in [*pasos, None]:
        siguientes = []
        for url in urls:
            try:
                if fuente.get("navegador"):
                    acciones = [{k: v.format(d=dia) for k, v in x.items()} for x in fuente.get("acciones", [])]
                    contenido = cliente.html_con_navegador(url, patron_documento(fuente, dia), acciones, fuente.get("senal", ""))
                else:
                    contenido, _ = cliente.bytes(url)
            except NoExiste:
                if paso is None and pasos:       # el índice lo anunciaba: esto sí es un fallo
                    raise
                continue
            if paso is None:
                salida |= {a.id: a for a in analizar(contenido, fuente, dia, url)}
            else:
                siguientes += [urljoin(url, a["href"]) for a in BeautifulSoup(contenido, "lxml").find_all("a", href=True)
                               if re.search(paso, a["href"])]
        urls = list(dict.fromkeys(siguientes))
    return list(salida.values())


def patron_documento(fuente: dict, dia: date) -> re.Pattern:
    return re.compile(fuente["documento"].replace("{fecha}", format(dia, fuente.get("fecha_documento", ""))))


def fecha_larga(dia: date) -> str:
    return f"{dia.day} de {MESES[dia.month - 1]} de {dia.year}"


def _texto(nodo) -> str:
    return re.sub(r"^- ", "", " ".join(nodo.get_text(" ", strip=True).split()))


def _sin_titulares(nodo) -> str:
    return " ".join(" ".join(t for t in nodo.find_all(string=True) if not t.find_parent(re.compile(r"^h[1-6]$"))).split())


def analizar(contenido: bytes, fuente: dict, dia: date, url: str) -> list[Anuncio]:
    sopa = BeautifulSoup(contenido, "lxml")
    if fuente.get("fecha_en_pagina") and fecha_larga(dia) not in " ".join(sopa.get_text(" ").split()).lower():
        return []                                # ese día no hubo boletín
    # La fecha dentro del patrón evita tomar por bueno el "último boletín" que
    # algunas webs devuelven cuando se pide un día sin publicación.
    patron = patron_documento(fuente, dia)
    seccion_ok = re.compile(fuente.get("seccion", ""), re.I)
    ignorar = re.compile(fuente.get("ignorar_parrafo", r"(?!)"))
    titulo_en = fuente.get("titulo_en", "anterior")
    enlace_previo = ""
    en_parrafo = fuente.get("organismo_en") == "parrafo"
    encabezados: dict[int, str] = {}
    parrafos: list[str] = []                     # desde el último documento
    titulo = organismo = ""
    salida: dict[str, Anuncio] = {}
    for nodo in sopa.find_all(re.compile(r"^(h[1-6]|p|a)$")):
        if nodo.name[0] == "h":
            nivel = int(nodo.name[1])
            encabezados = {n: t for n, t in encabezados.items() if n < nivel}
            encabezados[nivel] = _texto(nodo)
        elif nodo.name == "p":
            texto = _texto(nodo)
            if texto and not nodo.find("a") and not ignorar.search(texto):
                titulo = texto
                parrafos.append(texto)
        else:
            m = patron.search(nodo.get("href", ""))
            if not m:
                suelto = _sin_titulares(nodo)
                if len(suelto) > 20:
                    enlace_previo = suelto
                continue
            if titulo_en == "enlace":
                suyo = _texto(nodo)
            elif titulo_en == "enlace_anterior":
                suyo = enlace_previo
            elif titulo_en == "mismo":
                contenedor = nodo.find_parent("p")
                if contenedor is None:
                    continue
                suyo = " ".join(" ".join(t for t in contenedor.find_all(string=True) if not t.find_parent("a")).split())
                if parrafos:
                    organismo = parrafos[-1]
            else:
                suyo = titulo
                if len(parrafos) > 1:
                    organismo = parrafos[-2]
            parrafos = []
            ruta = " / ".join(encabezados[n] for n in sorted(encabezados))
            ident = f"{dia.year}-{m['id']}" if fuente.get("id_con_anio") else m["id"]
            if not suyo or not seccion_ok.search(ruta) or ident in salida:
                continue
            enlace = urljoin(url, nodo["href"])
            salida[ident] = Anuncio(
                fuente=fuente["id"], id=ident, titulo=suyo, fecha=dia, url=enlace, url_texto=enlace,
                organismo=organismo if en_parrafo else encabezados[max(encabezados)] if encabezados else "",
                seccion=ruta,
            )
    return list(salida.values())
