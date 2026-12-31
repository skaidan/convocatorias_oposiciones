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
                  "parrafo" (ese mismo párrafo, enlace incluido), "enlace" (el texto del propio enlace),
                  "lista" (listas anidadas: el texto del <li>; el organismo, el del <li> que lo contiene),
                  "li_siguiente" (el <li> que sigue al del enlace), "enlace_anterior" o "encabezado" (el último; el organismo es el de encima)
quitar_de_titulo  expresión regular de lo que sobra en el título; quitar_de_organismo, en el organismo
organismo_en      "encabezado" (por defecto) o "parrafo" (el que precede al título)
navegador         la web necesita JavaScript. Con `acciones` para llegar al día (admiten formatos de fecha)
                  y `senal`, un texto que demuestra que la página cargó
id_con_anio       antepone el año, si la numeración se reinicia cada enero; id_con_fecha, si se reinicia cada día
"""
from __future__ import annotations

import re
from datetime import date
from urllib.parse import urljoin


from ..extraccion import MESES
from ..modelos import Anuncio
from ..red import NoExiste, sopa_de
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
                    contenido = cliente.html_con_navegador(url, _listo(fuente, dia), acciones, fuente.get("senal", ""))
                else:
                    contenido, _ = cliente.bytes(url)
            except NoExiste:
                if paso is None and pasos:       # el índice lo anunciaba: esto sí es un fallo
                    raise
                continue
            if paso is None:
                salida |= {a.id: a for a in analizar(contenido, fuente, dia, url)}
            else:
                siguientes += [urljoin(url, a["href"]) for a in sopa_de(contenido).find_all("a", href=True)
                               if re.search(paso, a["href"])]
        urls = list(dict.fromkeys(siguientes))
    return list(salida.values())


def patron_documento(fuente: dict, dia: date) -> re.Pattern:
    return re.compile(fuente["documento"].replace("{fecha}", format(dia, fuente.get("fecha_documento", ""))))


def _listo(fuente: dict, dia: date) -> re.Pattern:
    """Cuándo dar por cargada una página con JavaScript: enlaces y, si se va a comprobar, también la fecha."""
    listo = patron_documento(fuente, dia).pattern
    if fuente.get("fecha_en_pagina"):
        listo = rf"(?s)\A(?=.*?{fecha_larga(dia)}).*?{listo}"
    return re.compile(listo)


def fecha_larga(dia: date) -> str:
    return f"{dia.day} de {MESES[dia.month - 1]} de {dia.year}"


def _texto(nodo) -> str:
    return re.sub(r"^- | (?=[,.;:])", "", " ".join(nodo.get_text(" ", strip=True).split()))


def _sin_titulares(nodo) -> str:
    return " ".join(" ".join(t for t in nodo.find_all(string=True) if not t.find_parent(re.compile(r"^h[1-6]$"))).split())


def _de_lista(nodo) -> str:
    """Texto propio de un <li>, sin enlaces ni sublistas."""
    return " ".join(" ".join(t for t in nodo.find_all(string=True)
                             if not t.find_parent("a", href=True) and t.find_parent("li") is nodo).split())


def analizar(contenido: bytes, fuente: dict, dia: date, url: str) -> list[Anuncio]:
    sopa = sopa_de(contenido)
    if fuente.get("fecha_en_pagina") and fecha_larga(dia) not in " ".join(sopa.get_text(" ").split()).lower():
        return []                                # ese día no hubo boletín
    # La fecha dentro del patrón evita tomar por bueno el "último boletín" que
    # algunas webs devuelven cuando se pide un día sin publicación.
    patron = patron_documento(fuente, dia)
    seccion_ok = re.compile(fuente.get("seccion", ""), re.I)
    ignorar = re.compile(fuente.get("ignorar_parrafo", r"(?!)"))
    titulo_en = fuente.get("titulo_en", "anterior")
    enlace_previo = ""
    organismo_en = fuente.get("organismo_en", "encabezado")
    sobra = re.compile(fuente.get("quitar_de_titulo", r"(?!)"))
    sobra_org = re.compile(fuente.get("quitar_de_organismo", r"(?!)"))
    encabezados: dict[int, str] = {}
    parrafos: list[str] = []                     # desde el último documento
    titulo = organismo = ""
    salida: dict[str, Anuncio] = {}
    for nodo in sopa.find_all(re.compile(r"^(h[1-6]|p|a)$")):
        if nodo.name[0] == "h":
            if not _texto(nodo):                 # algunas webs dejan encabezados vacíos
                continue
            nivel = int(nodo.name[1])
            encabezados = {n: t for n, t in encabezados.items() if n < nivel}
            encabezados[nivel] = _texto(nodo)
        elif nodo.name == "p":
            texto = _texto(nodo)
            if texto and not nodo.find("a") and not ignorar.search(texto):
                titulo = texto
                parrafos.append(texto)
        else:
            href = "".join(nodo.get("href", "").split())
            m = patron.search(href)
            if not m:
                suelto = _sin_titulares(nodo)
                if len(suelto) > 20:
                    enlace_previo = suelto
                continue
            if titulo_en == "enlace":
                suyo = _texto(nodo)
            elif titulo_en == "enlace_anterior":
                suyo = enlace_previo
            elif titulo_en == "lista":
                contenedor = nodo.find_parent("li")
                superior = contenedor and contenedor.find_parent("li")
                if not superior:
                    continue
                suyo, organismo = _de_lista(contenedor), _de_lista(superior)
            elif titulo_en == "li_siguiente":
                contenedor = nodo.find_parent("li")
                siguiente = contenedor and contenedor.find_next_sibling("li")
                suyo = _texto(siguiente) if siguiente else ""
            elif titulo_en == "encabezado":
                suyo = encabezados[max(encabezados)] if encabezados else ""
            elif titulo_en in ("mismo", "parrafo"):
                contenedor = nodo.find_parent("p")
                if contenedor is None:
                    continue
                suyo = _texto(contenedor) if titulo_en == "parrafo" else " ".join(" ".join(t for t in contenedor.find_all(string=True) if not t.find_parent("a")).split())
                if parrafos:
                    organismo = parrafos[-1]
            else:
                suyo = titulo
                if len(parrafos) > 1 and organismo_en == "parrafo":
                    organismo = parrafos[-2]
            parrafos = []
            niveles = sorted(encabezados)
            if titulo_en == "encabezado":
                niveles = niveles[:-1]
            ruta = " / ".join(encabezados[n] for n in niveles)
            suyo = sobra.sub("", suyo).strip()
            prefijo = f"{dia:%Y%m%d}-" if fuente.get("id_con_fecha") else f"{dia.year}-" if fuente.get("id_con_anio") else ""
            ident = prefijo + m["id"]
            if not suyo or not seccion_ok.search(ruta) or ident in salida:
                continue
            enlace = urljoin(url, href)
            if organismo_en == "encabezado" and titulo_en != "lista":
                organismo = encabezados[niveles[-1]] if niveles else ""
            organismo = sobra_org.sub("", organismo)
            salida[ident] = Anuncio(
                fuente=fuente["id"], id=ident, titulo=suyo, fecha=dia, url=enlace, url_texto=enlace,
                organismo=organismo,
                seccion=ruta,
            )
    return list(salida.values())
