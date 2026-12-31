"""BOPV: cada sumario se llama por su número, no por su fecha (2026/12/s26_0249.shtml).

Se parte del último boletín y se retrocede hasta dar con el del día pedido.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

from ..extraccion import MESES
from ..modelos import Anuncio
from ..red import NoExiste
from . import html

BASE = "https://www.euskadi.eus/web01-bopv/es/bopv2/datos/"
CABECERA = re.compile(r"Sumario\s+n\.\s*º\s*(\d+),\s*\w+\s+(\d+)\s+de\s+(\w+)\s+de\s+(\d{4})", re.I)


def cabecera(contenido: bytes) -> tuple[int, date] | None:
    from bs4 import BeautifulSoup

    m = CABECERA.search(" ".join(BeautifulSoup(contenido, "lxml").get_text(" ").split()))
    return (int(m[1]), date(int(m[4]), MESES.index(m[3].lower()) + 1, int(m[2]))) if m else None


def leer(cliente, fuente: dict, dia: date) -> list[Anuncio]:
    ultimo = cabecera(cliente.bytes(BASE + "Ultimo.shtml")[0])
    if not ultimo:
        raise ValueError("El BOPV ha cambiado de formato: no aparece el número del último sumario")
    numero, fecha = ultimo
    if fecha < dia:
        return []
    # No puede haber más boletines que días laborables lleva el año; en enero sirve para llegar a diciembre
    laborables = sum((date(dia.year, 1, 1) + timedelta(n)).weekday() < 5 for n in range(dia.timetuple().tm_yday))
    tope = min(numero, laborables) if fecha.year == dia.year else laborables
    visto = False
    for n in range(tope, max(0, tope - 40), -1):
        url = f"{BASE}{dia:%Y/%m}/s{dia:%y}_{n:04d}.shtml"
        try:
            contenido, _ = cliente.bytes(url)
        except NoExiste:                         # número de otro mes, o que aún no existe
            if visto:
                return []
            continue
        suya = cabecera(contenido)
        if not suya:
            continue
        visto = True
        if suya[1] == dia:
            return html.analizar(contenido, fuente, dia, url)
        if suya[1] < dia:
            return []                            # ese día no hubo boletín
    if not visto:
        raise ValueError(f"No se encuentra ningún sumario del BOPV de {dia:%m/%Y}")
    return []
