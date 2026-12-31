"""BOCYL desde los datos abiertos de la Junta de Castilla y León (CC BY 4.0), que enlazan el XML de cada anuncio.

https://analisis.datosabiertos.jcyl.es/explore/assets/bocyl/
"""
from __future__ import annotations

import json
import re
from datetime import date
from urllib.parse import quote

from ..modelos import Anuncio

API = "https://analisis.datosabiertos.jcyl.es/api/explore/v2.1/catalog/datasets/bocyl/records?limit=100&offset={}&where={}"


def leer(cliente, fuente: dict, dia: date) -> list[Anuncio]:
    filtro, filas = quote(f"fecha_publicacion=date'{dia}'"), []
    while True:
        contenido, _ = cliente.bytes(API.format(len(filas), filtro), acepta="application/json")
        pagina = json.loads(contenido)
        filas += pagina["results"]
        if len(filas) >= pagina["total_count"]:
            return analizar(filas, fuente["id"], dia)
        if not pagina["results"]:
            raise ValueError(f"la API da {len(filas)} de {pagina['total_count']} anuncios")


def analizar(filas: list[dict], fuente: str, dia: date) -> list[Anuncio]:
    salida = []
    for f in filas:
        if f["fecha_publicacion"] != dia.isoformat():
            raise ValueError("la API no devuelve el día pedido")
        seccion = " / ".join(f[c] for c in ("seccion", "subseccion", "apartado") if f.get(c))
        if "oposiciones y concursos" not in seccion.lower():
            continue
        xml = f["enlace_fichero_xml"].replace("http://", "https://", 1)
        salida.append(Anuncio(
            fuente=fuente, id=re.search(r"BOCYL-D-\d+-\d+-\d+", xml)[0], titulo=" ".join(f["titulo"].split()), fecha=dia,
            url=f["enlace_fichero_html"].replace("http://", "https://", 1), url_texto=xml,
            organismo=f.get("suborganismo") or f.get("organismo") or "", seccion=seccion))
    return salida
