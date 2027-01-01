"""Listado de procesos selectivos en la web de un ayuntamiento. No es un boletín: se mira entero cada vez y
es nuevo lo que no estaba. Cada proceso ocupa un <tr> o un <li> con un enlace a su ficha.

url, paginas   dirección y, si está partido, sufijos de las demás páginas
enlace         expresión regular del enlace a la ficha, con un grupo <id>
turnos         si el listado es de un solo turno
solo_abiertas  el listado solo trae ofertas con plazo abierto: se lee la ficha de cada una
vacio          texto que prueba que la página es la buena aunque no haya ninguna
"""
from __future__ import annotations

import re
from datetime import date
from urllib.parse import urljoin

from ..filtro import normalizar
from ..modelos import Anuncio
from ..red import sopa_de

ABIERTO = re.compile(r"\babiert[ao]\b")
CERRADO = re.compile(r"\bcerrad[ao]\b|listas? (?:provisional|definitiva)|tribunal|puntuacion|calificacion|ejercicio|nombramiento|integrantes de la bolsa")


def leer(cliente, fuente: dict, dia: date) -> list[Anuncio]:
    salida: dict[str, Anuncio] = {}
    for sufijo in ["", *fuente.get("paginas", [])]:
        url = fuente["url"] + sufijo
        contenido = cliente.bytes(url)[0]
        salida |= {a.id: a for a in analizar(contenido, fuente, dia, url)}
    if not salida and not ("vacio" in fuente and fuente["vacio"] in _t(sopa_de(contenido))):
        raise ValueError("el listado de procesos ha salido vacío: puede haber cambiado la web")
    return list(salida.values())


def _t(nodo) -> str:
    return " ".join(nodo.get_text(" ").split()) if nodo else ""


def analizar(contenido: bytes, fuente: dict, dia: date, url: str) -> list[Anuncio]:
    salida = {}
    for enlace in sopa_de(contenido).find_all("a", href=re.compile(fuente["enlace"])):
        ident = re.search(fuente["enlace"], enlace["href"])["id"]
        caja = enlace.find_parent(["tr", "li", "article"])
        if not caja or ident in salida:
            continue
        campos = {normalizar(_t(dt)).strip(": "): _t(dt.find_next("dd")) for dt in caja.find_all("dt")}
        cabecera = _t(caja.find(re.compile(r"^h[2-6]$")))
        titulo = ", ".join(x for x in (cabecera, campos.get("especialidad")) if x) or _t(enlace)
        celdas = [_t(td) for td in caja.find_all("td")]
        grupo = campos.get("subgrupo") or next((x for x in celdas if re.fullmatch(r"A1|A2|B|C1|C2|E", x)), "")
        estado = campos.get("tramite") or next((x for x in celdas if re.fullmatch(r"(?i)abiert[ao]|cerrad[ao]", x)), "")
        cerrado = bool(CERRADO.search(normalizar(estado))) and not ABIERTO.search(normalizar(estado))
        destino = urljoin(url, enlace["href"])
        salida[ident] = Anuncio(
            fuente=fuente["id"], id=ident + ("-cerrado" if cerrado else "-abierto" if ABIERTO.search(normalizar(estado)) else ""),
            titulo=titulo, fecha=dia, url=destino, organismo=fuente["organismo"], texto="" if fuente.get("solo_abiertas") else _t(caja), url_texto=destino,
            datos={"grupo": grupo if re.fullmatch(r"A1|A2|B|C1|C2|E", grupo) else "", "turnos": fuente.get("turnos", []),
                   "plazo": f"Según la web: {estado}" if estado else "", "tipo": "tramite" if cerrado else ""})
    return list(salida.values())
