"""BOP de Castellón (martes, jueves y sábados). La portada trae el último; para otro hay que pulsarlo en la lista."""
from __future__ import annotations

import hashlib
import re
from datetime import date, datetime
from urllib.parse import urljoin

from bs4 import NavigableString

from ..modelos import Anuncio
from ..red import sopa_de

WEB = "https://bop.dipcas.es/PortalBOP/"
SUMARIO = re.compile(r"Sumario BOP N\S{1,2} (\d+)\s+(\d{2}/\d{2}/\d{4})", re.I)


def fecha_del_sumario(contenido: bytes) -> date | None:
    m = SUMARIO.search(" ".join(sopa_de(contenido).get_text(" ").split()))
    return datetime.strptime(m[2], "%d/%m/%Y").date() if m else None


def leer(cliente, fuente: dict, dia: date) -> list[Anuncio]:
    from ..extraccion import MESES

    contenido, _ = cliente.bytes(WEB)
    ultimo = fecha_del_sumario(contenido)
    if not ultimo:
        raise ValueError("no aparece el sumario del BOP de Castellón; " + cliente.recibido)
    if ultimo != dia:
        texto = " ".join(sopa_de(contenido).get_text(" ").split())
        m = re.search(rf"N\S{{1,2}} (\d+) \S+ {dia.day} {MESES[dia.month - 1]} {dia.year}", texto, re.I)
        if not m:
            return []                            # ese día no hubo boletín
        contenido = cliente.con_navegador(WEB, lambda p: _abrir(p, m[1])).encode()
        if fecha_del_sumario(contenido) != dia:
            raise ValueError(f"no se pudo abrir el BOP n.º {m[1]}")
    return analizar(contenido, fuente["id"], dia)


def _abrir(pagina, numero: str) -> str:
    pagina.locator("a", has_text=re.compile(rf"N\S{{1,2}}\s*{numero}\b")).first.dispatch_event("click")
    for _ in range(40):
        pagina.wait_for_timeout(500)
        m = SUMARIO.search(" ".join(sopa_de(pagina.content().encode()).get_text(" ").split()))
        if m and m[1] == numero:
            break
    return pagina.content()


def analizar(contenido: bytes, fuente: str, dia: date) -> list[Anuncio]:
    """La página es una sucesión de: organismo, [enlace, título], [enlace, título], organismo..."""
    salida, enlace, organismo = [], "", ""
    for x in sopa_de(contenido).body.descendants:
        if getattr(x, "name", None) == "a" and "/descargarAnuncio/" in x.get("href", ""):
            enlace = urljoin(WEB, x["href"])
        elif type(x) is NavigableString and not x.find_parent(["a", "script", "style"]):
            texto = " ".join(x.split())
            if len(texto) < 4:
                continue
            if enlace:                           # el código del enlace podría no ser fijo: se identifica por el contenido
                huella = hashlib.md5(f"{organismo}|{texto}".encode()).hexdigest()[:10]
                salida.append(Anuncio(fuente=fuente, id=f"{dia:%Y%m%d}-{huella}", titulo=texto, fecha=dia, url=enlace,
                                      url_texto=enlace, organismo=organismo))
                enlace = ""
            else:
                organismo = texto
    return salida
