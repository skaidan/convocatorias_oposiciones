"""BOP de Valencia: buscador con JavaScript. Se busca el día en castellano y se recorren las páginas de resultados."""
from __future__ import annotations

import re
from datetime import date

from ..modelos import Anuncio
from ..red import sopa_de
from .html import fecha_larga

WEB = "https://bop.dival.es/bop/xhtml/portal.xhtml"
DOCUMENTO = "https://bop.dival.es/bop/downloads?anuncioNumReg={}&lang=es"
CONTADOR = re.compile(r"Mostrando del (\d+) al (\d+) de (\d+)")
REGISTRO = re.compile(r"N\S{0,2} registro:\s*(\d{4}/\d+)")


def leer(cliente, fuente: dict, dia: date) -> list[Anuncio]:
    paginas = cliente.con_navegador(fuente.get("url", WEB), lambda p: _recorrer(p, dia))
    salida, total = {}, 0
    for contenido in paginas:
        salida |= {a.id: a for a in analizar(contenido, fuente["id"], dia)}
        m = CONTADOR.search(contenido)
        total = int(m[3]) if m else total
    if total != len(salida):
        raise ValueError(f"la web anuncia {total} anuncios y se han leído {len(salida)}")
    return list(salida.values())


def _recorrer(pagina, dia: date) -> list[str]:
    from playwright.sync_api import TimeoutError as Agotado

    def contador(desde: int | None = None, hasta: int | None = None) -> re.Match | None:
        for _ in range(30):
            m = CONTADOR.search(pagina.content())
            if m and (desde is None or int(m[1]) == desde) and (hasta is None or int(m[2]) == min(int(m[3]), hasta)):
                return m
            pagina.wait_for_timeout(500)
        return None

    desde = pagina.get_by_role("textbox", name="Desde")
    en_valenciano = pagina.get_by_role("textbox", name="Des de")
    desde.or_(en_valenciano).first.wait_for()    # el idioma inicial depende del navegador
    if en_valenciano.count():
        pagina.get_by_role("link", name=re.compile(r"Castell|CAS")).first.click()
        desde.wait_for()
    desde.fill(f"{dia:%d/%m/%Y}")
    hasta = pagina.get_by_role("textbox", name="Hasta")
    hasta.fill(f"{dia:%d/%m/%Y}")
    hasta.press("Tab")
    pagina.keyboard.press("Escape")              # el calendario desplegado tapa el botón
    pagina.get_by_role("button", name=re.compile(r"Buscar\s*$")).dispatch_event("click")
    # Cabecera de los resultados, sola en su etiqueta: un título también puede citar esa fecha
    larga = re.compile(rf"^\s*[^\d\s]+ {fecha_larga(dia)}\s*$", re.I)
    try:
        pagina.locator("body").get_by_text(larga).first.wait_for(timeout=15000)
    except Agotado:                              # sin boletín ese día
        return []
    if not contador(1):
        raise TimeoutError("no aparecen los resultados")
    for _ in range(3):                           # la búsqueda puede acabar después y volver a 25 por página
        pagina.wait_for_timeout(1500)
        pagina.get_by_role("combobox", name="Rows Per Page").first.select_option("100")
        if contador(1, 100):
            break
    paginas, primero = [], 1
    while m := contador(primero, primero + 99):
        paginas.append(pagina.content())
        if int(m[2]) >= int(m[3]):
            return paginas
        primero = int(m[2]) + 1
        pagina.get_by_role("link", name="Next Page").first.click()
    raise TimeoutError(f"no carga la página de resultados que empieza en el {primero}")


def analizar(contenido: str, fuente: str, dia: date) -> list[Anuncio]:
    salida = []
    for nodo in sopa_de(contenido.encode()).find_all(string=re.compile(r"N\S{0,2} registro:")):
        if nodo.find_parent(["script", "style"]):
            continue
        caja = nodo.parent                       # se sube hasta abarcar número y título
        while caja and not (REGISTRO.search(texto := " ".join(caja.get_text(" ").split())) and (
                titulos := [t for a in caja.find_all("a") if len(t := " ".join(a.get_text(" ").split())) > 25])):
            caja = caja.parent
        if not caja or len(set(REGISTRO.findall(texto))) > 1:
            raise ValueError("el BOP de Valencia ha cambiado de formato: anuncio sin título")
        titulo, registro = max(titulos, key=len), REGISTRO.search(texto)[1]
        if not re.search(rf"Fecha publicaci\S+:\s*{dia:%d/%m/%Y}", texto):
            continue
        organismo = re.match(r"Anuncio (?:del|de la|de los|de las|de|d')\s*(.+?) sobre ", titulo)
        enlace = DOCUMENTO.format(registro)
        salida.append(Anuncio(fuente=fuente, id=registro, titulo=titulo, fecha=dia, url=enlace, url_texto=enlace,
                              organismo=organismo[1] if organismo else ""))
    return salida
