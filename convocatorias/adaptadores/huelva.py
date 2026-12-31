"""BOP de Huelva: el sumario del último boletín se carga con JavaScript, y también la descarga de cada PDF."""
from __future__ import annotations

import re
from datetime import date

from ..modelos import Anuncio
from ..red import sopa_de

WEB = "https://sede.diphuelva.es/servicios/bop"
PDF = re.compile(r"DescargarPDF\('(Anuncio_(\d+)_BOP-\d+_\d{4}\.pdf)'\)")
FECHA = re.compile(r"BOP n\S{1,2}mero\.?\s*\d+:\s*(\d{2}/\d{2}/\d{4})", re.I)


def leer(cliente, fuente: dict, dia: date) -> list[Anuncio]:
    if not hasattr(cliente, "_huelva"):          # es el mismo boletín para todos los días que se lean
        cliente._huelva = cliente.con_navegador(fuente.get("url", WEB), _recorrer)
    contenido, plantilla = cliente._huelva
    return analizar(contenido, fuente["id"], dia, plantilla)


def _recorrer(pagina) -> tuple[str, str]:
    for _ in range(80):
        for marco in pagina.frames:
            try:
                contenido = marco.content()
            except Exception:                    # el marco se está recargando
                continue
            enlace = sopa_de(contenido.encode()).find("a", href=PDF)     # ya pintado, no en el código de la página
            if enlace:
                return contenido, _direccion_pdf(pagina, marco, PDF.search(enlace["href"])[1])
        pagina.wait_for_timeout(500)
    raise TimeoutError("no aparecen los anuncios")


def _direccion_pdf(pagina, marco, nombre: str) -> str:
    """Pide un PDF como lo haría la web y anota su dirección."""
    vistas = []
    pagina.context.on("request", lambda r: vistas.append(r.url))
    try:
        marco.evaluate("n => { DescargarPDF(n) }", nombre)
    except Exception:                            # la propia descarga puede cortar la navegación
        pass
    for _ in range(20):
        for url in vistas:
            if nombre in url:
                return url.replace(nombre, "{}")
        pagina.wait_for_timeout(250)
    codigo = " ".join(marco.evaluate("() => DescargarPDF.toString()").split())
    raise ValueError(f"no se sabe de dónde descarga los PDF: {codigo[:140]}")


def analizar(contenido: str, fuente: str, dia: date, plantilla: str) -> list[Anuncio]:
    sopa = sopa_de(contenido.encode())
    m = FECHA.search(" ".join(sopa.get_text(" ").split()))
    if not m:
        raise ValueError("el BOP de Huelva no dice su fecha")
    if m[1] != f"{dia:%d/%m/%Y}":
        return []
    salida = {}
    for a in sopa.find_all("a", href=PDF):
        nombre, numero = PDF.search(a["href"]).groups()
        fecha = re.compile(rf"\(\s*{m[1]}\s*\)")
        caja = next((x for x in a.parents if fecha.search(x.get_text(" "))), sopa)
        texto = " ".join(caja.get_text(" ").split())
        if len({PDF.search(x["href"])[2] for x in caja.find_all("a", href=PDF)}) != 1:
            raise ValueError(f"no se distingue el anuncio {numero}: {texto[:120]}")
        textos = fecha.split(texto, maxsplit=1)
        titulo = re.split(r"\s+(?:Descarg|Verific)\w*", textos[1])[0].strip()
        url = plantilla.format(nombre)
        salida[numero] = Anuncio(fuente=fuente, id=f"{dia.year}-{numero}", titulo=titulo, fecha=dia, url=url, url_texto=url,
                                 organismo=textos[0].strip())
    return list(salida.values())
