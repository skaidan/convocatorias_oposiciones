"""Empresas, fundaciones y centros de investigación públicos, desde los datos abiertos de Empleo Público Abierto.

Es un recopilador no oficial con licencia CC BY 4.0: hay que citarlo y enlazarlo. Formato: https://alertapublica.es/datos/
Una descarga al día basta. No trae los requisitos: cada ficha enlaza la oferta en la web oficial del organismo.

url, listas    ficheros de ofertas y de nombres de organismos
excluir        organismos que ya se leen en su propia web
"""
from __future__ import annotations

import html
import json
import re
from datetime import date

from ..filtro import clasificar, normalizar
from ..lugar import PROVINCIAS
from ..modelos import Anuncio, Plaza

# Su área «tic» incluye telecomunicaciones y alguna oferta de trenes o drones: si el título no lo confirma, va a «A revisar a mano»
DE_INFORMATICA = re.compile(
    r"informati|computacion|software|\bdatos?\b|\bdata\b|\b(?:ia|ai)\b|inteligencia artificial|machine learning|mlops|devops|ciber|\bsap\b|\.net\b|\bjava\b"
    r"|\banalista|programador|desarrollador|\btics?\b|\bcau\b|cloud|\bnube\b|servidor|almacenamiento|wintel|linux|bases de datos|\bweb\b|digitaliza|vulnerabilidad")

# Código INE de cada provincia
INE = dict(zip((f"{n:02d}" for n in range(1, 53)), (
    "Álava|Albacete|Alicante|Almería|Ávila|Badajoz|Illes Balears|Barcelona|Burgos|Cáceres|Cádiz|Castellón|Ciudad Real|Córdoba|A Coruña|Cuenca|Girona"
    "|Granada|Guadalajara|Gipuzkoa|Huelva|Huesca|Jaén|León|Lleida|La Rioja|Lugo|Madrid|Málaga|Murcia|Navarra|Ourense|Asturias|Palencia|Las Palmas"
    "|Pontevedra|Salamanca|Santa Cruz de Tenerife|Cantabria|Segovia|Sevilla|Soria|Tarragona|Teruel|Toledo|Valencia|Valladolid|Bizkaia|Zamora|Zaragoza"
    "|Ceuta|Melilla").split("|")))


def leer(cliente, fuente: dict, dia: date) -> list[Anuncio]:
    nombres = {o["id"]: o["nombre"] for o in _json(cliente, fuente["listas"])["organismos"]}
    salida = analizar(_json(cliente, fuente["url"]), fuente, dia, nombres)
    if not salida:
        raise ValueError("no hay ninguna oferta abierta: puede haber cambiado el formato")
    return salida


def _json(cliente, url: str) -> dict:
    datos = json.loads(cliente.bytes(url)[0])
    if datos.get("version") != 1:
        raise ValueError(f"versión de los datos no prevista: {datos.get('version')}")
    return datos


def analizar(datos: dict, fuente: dict, dia: date, nombres: dict[str, str]) -> list[Anuncio]:
    salida = []
    for o in datos["ofertas"]:
        fin, url = o.get("plazo_fin") or "", html.unescape(o.get("url") or o.get("url_portal") or "")
        if (o["estado"] != "abierta" or o.get("pais") not in (None, "ES") or o["organismo"] in fuente.get("excluir", [])
                or (fin and fin < dia.isoformat()) or not url.startswith(("https://", "http://"))):
            continue
        titulo = " ".join(html.unescape(o["titulo"]).split())
        provincia = INE.get(o.get("provincia") or "", "")
        sitio = o.get("localidad") or provincia or o.get("ubicacion") or ""
        texto, confianza = [titulo], ""
        if "tic" in (o.get("areas") or []):       # «Analista ENS y GRC»: el título solo no basta
            texto.append("Puesto de informática, según Empleo Público Abierto.")
            seguro = (clasificar(titulo) or [""])[0] == "alta" or DE_INFORMATICA.search(normalizar(titulo))
            confianza = "alta" if seguro else "revisar"
        teletrabajo = o.get("teletrabajo_estado") == "menciona"
        if teletrabajo:
            texto.append("Ofrece teletrabajo.")
        detalles = [f"Contrato: {o['tipo_contrato']}" if o.get("tipo_contrato") else "",
                    f"Teletrabajo: {o.get('teletrabajo_detalle') or 'lo menciona'}" if teletrabajo else "",
                    "Titulación y experiencia sin leer: míralas en la oferta oficial"]
        hora = f" a las {o['plazo_hora']}" if o.get("plazo_hora") else ""
        salida.append(Anuncio(
            fuente=fuente["id"], id=o["id"], titulo=titulo + (f" ({sitio})" if sitio and sitio.lower() not in titulo.lower() else ""),
            fecha=date.fromisoformat((o.get("publicada") or o.get("detectada") or dia.isoformat())[:10]),
            url=url.replace(" ", "%20").replace("(", "%28").replace(")", "%29"),
            organismo=o.get("empresa") or nombres.get(o["organismo"], o["organismo"]), texto="\n".join(texto),
            datos={"tipo": "convocatoria", "confianza": confianza, "requisitos": [d for d in detalles if d], "fin_plazo_estimado": fin,
                   "plazo": f"hasta el {date.fromisoformat(fin):%d/%m/%Y}{hora}" if fin else "la oferta no da fecha de cierre",
                   "plazas": [Plaza("puesto", o["plazas"])] if o.get("plazas") else [],
                   "coordenadas": list(PROVINCIAS.get(provincia, ()))}))
    return salida
