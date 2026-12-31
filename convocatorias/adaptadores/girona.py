"""BOP de Girona. La portada trae el último boletín; los demás van por fecha y número: mostra-bop/2026-12-30/2026/250"""
from __future__ import annotations

import re
from datetime import date, datetime

from ..modelos import Anuncio
from ..red import NoExiste, sopa_de

BASE = "https://www.ddgi.cat/bop"
CABECERA = re.compile(r"n\S{1,3}mero:\s*(\d+)/\d+\s*-\s*(\d{2}/\d{2}/\d{4})", re.I)


def cabecera(contenido: bytes) -> tuple[int, date] | None:
    m = CABECERA.search(" ".join(sopa_de(contenido).get_text(" ").split()))
    return (int(m[1]), datetime.strptime(m[2], "%d/%m/%Y").date()) if m else None


def leer(cliente, fuente: dict, dia: date) -> list[Anuncio]:
    contenido, _ = cliente.bytes(BASE + "/")
    ultimo = cabecera(contenido)
    if not ultimo:
        raise ValueError("no aparece el número del último BOP de Girona; " + cliente.recibido)
    numero, fecha = ultimo
    if fecha == dia:
        return analizar(contenido, fuente["id"], dia)
    if fecha < dia:
        return []
    desde = numero - 1 if fecha.year == dia.year else 256       # la numeración se reinicia cada año
    for n in range(desde, max(0, desde - 25), -1):
        try:
            contenido, _ = cliente.bytes(f"{BASE}/mostra-bop/{dia}/{dia.year}/{n}")
        except NoExiste:
            continue
        suya = cabecera(contenido)
        if suya and suya[1] == dia:
            return analizar(contenido, fuente["id"], dia)
        if suya and suya[1] < dia:
            break
    return []


def analizar(contenido: bytes, fuente: str, dia: date) -> list[Anuncio]:
    salida = []
    for a in sopa_de(contenido).find_all("a", href=re.compile(r"/bopV1/pdf/\d{4}/\d+/\d+\.pdf$")):
        m = re.match(r"(\d+)\s*-\s*(.+?)\s+-\s+(.+)", " ".join(a.get_text(" ").split()))
        if m:
            salida.append(Anuncio(fuente=fuente, id=f"{dia.year}-{m[1]}", titulo=m[3], fecha=dia, url=a["href"],
                                  url_texto=a["href"], organismo=m[2]))
    return salida
