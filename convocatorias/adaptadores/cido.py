"""CIDO: procesos selectivos de acceso libre de todo el sector público catalán
(Generalitat, ayuntamientos, diputaciones, universidades), recopilados por la
Diputació de Barcelona a partir de los diarios oficiales.

API: https://dadesobertes.diba.cat/dades-obertes/documentacio-tecnica/api-cido
"""
from __future__ import annotations

import json
from datetime import date

from ..modelos import Anuncio

URL = ("https://api.diba.cat/dadesobertes/cido/v1/oposicions"
       "?sort=-maxDataPublicacioDocument&page%5Blimit%5D=500")


def leer(cliente, fuente: dict, dia: date) -> list[Anuncio]:
    contenido, _ = cliente.bytes(URL, acepta="application/vnd.api+json, application/json")
    return analizar(contenido, fuente["id"], dia)


def analizar(contenido: bytes, fuente: str, dia: date) -> list[Anuncio]:
    filas = json.loads(contenido).get("data")
    if not filas:
        raise ValueError("El CIDO no devuelve procesos")
    salida = []
    for fila in filas:
        c = {**fila, **fila.get("attributes", {})}
        if "maxDataPublicacioDocument" not in c or "titol" not in c:
            raise ValueError(f"El CIDO ha cambiado de formato: {sorted(c)[:12]}")
        if str(c["maxDataPublicacioDocument"])[:10] != dia.isoformat():
            continue
        def v(nombre):
            return " ".join(str(c.get(nombre) or "").split())
        lineas = [
            f"Convocatòria: {v('titol')}.",
            v("borsaTreball").lower() in ("true", "1", "sí", "si") and "Borsa de treball.",
            v("grupTitulacio") and f"Grup {v('grupTitulacio')}.",
            v("sistemaSeleccio") and f"Sistema de {v('sistemaSeleccio').lower()}.",
            v("tipusPersonal"), v("altresRequisitis") or v("altresRequisits"), v("observacions"),
        ]
        salida.append(Anuncio(
            fuente=fuente, id=str(c["id"]), titulo=v("titol"), fecha=dia,
            url=v("urlCido") or v("urlWeb"), organismo=v("institucioDesenvolupat"),
            texto="\n".join(x for x in lineas if x),
            datos={"fin_plazo_estimado": v("dataFinalitzacio")[:10], "turnos": ["libre"],
                   "requisitos": [v("titulacioRequerida")] if v("titulacioRequerida") else []},
        ))
    return salida
