"""Puestos temporales del Servicio Andaluz de Salud. No salen en los boletines y dan 5 o 10 días hábiles.

La web los lista del más nuevo al más viejo, cada uno con su fecha, «Cod. 12345», el enlace a la convocatoria (PDF) y,
más tarde, los de las listas. Se lee solo la primera página, que abarca varias semanas.
Solo se abre el PDF de los que son de informática por su título.
"""
from __future__ import annotations

import re
from datetime import date
from urllib.parse import urljoin

from ..filtro import clasificar, normalizar
from ..modelos import Anuncio
from ..red import sopa_de

DOCUMENTO = re.compile(r"/ooe_file/\d+/")
PIEZA = re.compile(r"\x01(?P<enlace>\d+)\x01|\b(?P<dia>\d{1,2})/(?P<mes>\d{1,2})/(?P<anio>\d{4})\b|\bC[oó]d\.?\s*(?P<cod>\d{3,6})\b", re.I)
# Con listas publicadas, el plazo ya ha terminado
CERRADO = re.compile(r"listado|admitid|resolucion (?:provisional|definitiva)|desiert")
# Centros cuyo nombre no dice la provincia
CENTROS = {"Almería": "torrecardenas|poniente|la inmaculada", "Cádiz": "puerta del mar|puerto real|jerez|campo de gibraltar|la janda",
           "Córdoba": "reina sofia|pedroches|guadalquivir", "Granada": "virgen de las nieves|san cecilio|baza|motril",
           "Huelva": "juan ramon jimenez|infanta elena|riotinto", "Jaén": "ubeda|linares|andujar",
           "Málaga": "virgen de la victoria|carlos haya|antequera|axarquia|ronda",
           "Sevilla": "macarena|virgen del rocio|valme|aljarafe|ajarafe|osuna"}


def leer(cliente, fuente: dict, dia: date) -> list[Anuncio]:
    salida = analizar(cliente.bytes(fuente["url"])[0], fuente)
    if not salida:
        raise ValueError("no se ha encontrado ningún puesto en la página: puede haber cambiado la web")
    return salida


def analizar(contenido: bytes, fuente: dict) -> list[Anuncio]:
    sopa = sopa_de(contenido)
    enlaces = []
    for a in sopa.find_all("a", href=DOCUMENTO):
        enlaces.append((" ".join(a.get_text(" ").split()), urljoin(fuente["url"], a["href"])))
        a.replace_with(f" \x01{len(enlaces) - 1}\x01 ")
    puestos, fecha = [], None
    for m in PIEZA.finditer(sopa.get_text(" ")):
        if m["cod"]:
            puestos.append((m["cod"], fecha, []))
            fecha = None                          # cada puesto lleva la suya: no se hereda la del anterior
        elif m["dia"]:
            try:
                fecha = date(int(m["anio"]), int(m["mes"]), int(m["dia"]))
            except ValueError:
                fecha = None
        elif puestos:
            puestos[-1][2].append(enlaces[int(m["enlace"])])
    salida = []
    for cod, publicado, documentos in puestos:
        if not documentos or not publicado:
            continue
        titulo = re.sub(r"\s*\([\d.,]+ ?[KM]B\)$", "", documentos[0][0])
        cerrado = any(CERRADO.search(normalizar(t)) for t, _ in documentos[1:])
        provincia = next((p for p, r in CENTROS.items() if re.search(rf"\b(?:{r})\b", normalizar(titulo))), "")
        salida.append(Anuncio(
            fuente=fuente["id"], id=cod, titulo=f"{titulo} (Cod. {cod})", fecha=publicado, url=documentos[0][1], url_texto=documentos[0][1],
            organismo=fuente["organismo"] + (f" ({provincia})" if provincia else ""),
            texto="" if clasificar(titulo) else titulo,
            # Sus bases citan la promoción interna temporal de pasada: no es el turno
            datos={"turnos": None, "tipo": "tramite" if cerrado else "convocatoria", "plazo": "Cerrado: ya hay listas publicadas" if cerrado else ""}))
    return salida
