"""Dónde está la plaza y a cuánto queda, en línea recta y por provincias. Orientativo."""
from __future__ import annotations

import re
from math import asin, cos, radians, sin, sqrt

from .filtro import normalizar
from .modelos import Convocatoria

# capital de provincia: latitud, longitud
_P = """A Coruña 43.37 -8.40|Albacete 38.99 -1.86|Alicante 38.35 -0.48|Almería 36.84 -2.46|Álava 42.85 -2.67|Asturias 43.36 -5.85|Ávila 40.66 -4.70
Badajoz 38.88 -6.97|Barcelona 41.39 2.17|Bizkaia 43.26 -2.93|Burgos 42.34 -3.70|Cáceres 39.48 -6.37|Cádiz 36.53 -6.29|Cantabria 43.46 -3.81
Castellón 39.99 -0.04|Ceuta 35.89 -5.32|Ciudad Real 38.99 -3.93|Córdoba 37.89 -4.78|Cuenca 40.07 -2.14|Gipuzkoa 43.32 -1.98|Girona 41.98 2.82
Granada 37.18 -3.60|Guadalajara 40.63 -3.17|Huelva 37.26 -6.95|Huesca 42.14 -0.41|Illes Balears 39.57 2.65|Jaén 37.77 -3.79|La Rioja 42.47 -2.45
Las Palmas 28.12 -15.43|León 42.60 -5.57|Lleida 41.62 0.62|Lugo 43.01 -7.56|Madrid 40.42 -3.70|Málaga 36.72 -4.42|Melilla 35.29 -2.94|Murcia 37.99 -1.13
Navarra 42.82 -1.64|Ourense 42.34 -7.86|Palencia 42.01 -4.53|Pontevedra 42.43 -8.64|Salamanca 40.97 -5.66|Santa Cruz de Tenerife 28.47 -16.25
Segovia 40.95 -4.12|Sevilla 37.39 -5.98|Soria 41.76 -2.46|Tarragona 41.12 1.25|Teruel 40.34 -1.11|Toledo 39.86 -4.03|Valencia 39.47 -0.38
Valladolid 41.65 -4.72|Zamora 41.50 -5.74|Zaragoza 41.65 -0.89"""
PROVINCIAS = {m[1]: (float(m[2]), float(m[3])) for m in re.finditer(r"([^|\n]+?) (-?[\d.]+) (-?[\d.]+)(?:\||\n|$)", _P)}
ALIAS = {"oviedo": "Asturias", "gijon": "Asturias", "santander": "Cantabria", "pamplona": "Navarra", "logrono": "La Rioja", "vitoria": "Álava", "araba": "Álava",
         "bilbao": "Bizkaia", "vizcaya": "Bizkaia", "san sebastian": "Gipuzkoa", "guipuzcoa": "Gipuzkoa", "palma": "Illes Balears", "mallorca": "Illes Balears",
         "coruna": "A Coruña", "santiago de compostela": "A Coruña", "orense": "Ourense", "gerona": "Girona", "lerida": "Lleida", "alacant": "Alicante",
         "castello de la plana": "Castellón", "jaume i": "Castellón", "cartagena": "Murcia", "tenerife": "Santa Cruz de Tenerife", "la laguna": "Santa Cruz de Tenerife",
         "gran canaria": "Las Palmas", "pablo de olavide": "Sevilla", "carlos iii": "Madrid", "rey juan carlos": "Madrid", "alcala de henares": "Madrid",
         "miguel hernandez": "Alicante", "rovira i virgili": "Tarragona", "pompeu fabra": "Barcelona"}
NOMBRES = {normalizar(p): p for p in PROVINCIAS} | ALIAS
_NOMBRE = re.compile(r"\b(?:" + "|".join(sorted(map(re.escape, NOMBRES), key=len, reverse=True)) + r")\b")
FUENTES = {"web-granada": ["Granada"], "fibao": ["Granada"], "web-malaga": ["Málaga"], "web-almeria": ["Almería"],
           "sas": ["Almería", "Cádiz", "Córdoba", "Granada", "Huelva", "Jaén", "Málaga", "Sevilla"],
           "bopa": ["Asturias"], "boib": ["Illes Balears"], "boc-cantabria": ["Cantabria"], "bocm": ["Madrid"], "borm": ["Murcia"], "bon": ["Navarra"], "bor": ["La Rioja"],
           "bocce": ["Ceuta"], "bome": ["Melilla"], "bop-coruna": ["A Coruña"], "bop-alava": ["Álava"], "bop-tenerife": ["Santa Cruz de Tenerife"],
           "bop-laspalmas": ["Las Palmas"], "bop-ciudadreal": ["Ciudad Real"],
           "boja": ["Almería", "Cádiz", "Córdoba", "Granada", "Huelva", "Jaén", "Málaga", "Sevilla"], "boa": ["Huesca", "Teruel", "Zaragoza"],
           "boc-canarias": ["Las Palmas", "Santa Cruz de Tenerife"], "docm": ["Albacete", "Ciudad Real", "Cuenca", "Guadalajara", "Toledo"],
           "bocyl": ["Ávila", "Burgos", "León", "Palencia", "Salamanca", "Segovia", "Soria", "Valladolid", "Zamora"], "doe": ["Badajoz", "Cáceres"],
           "dog": ["A Coruña", "Lugo", "Ourense", "Pontevedra"], "bopv": ["Álava", "Bizkaia", "Gipuzkoa"], "dogv": ["Alicante", "Castellón", "Valencia"],
           "dogc": ["Barcelona", "Girona", "Lleida", "Tarragona"]}
SIN_SABER = 400                                 # km supuestos si no se sabe el destino: ni primero ni último


def provincias(c: Convocatoria) -> list[str]:
    """Una si se sabe; varias si solo se sabe la comunidad; ninguna si no se sabe."""
    if c.fuente.startswith("bop-") and c.fuente not in FUENTES:
        nombre = NOMBRES.get(normalizar(c.fuente[4:]))
        return [nombre] if nombre else []
    titulo = normalizar(c.titulo)
    # "Ayuntamiento de Cabra (Córdoba)" manda sobre cualquier otro nombre
    for texto in re.findall(r"\(([^)]+)\)", titulo) + [titulo, normalizar(c.organismo)]:
        if m := _NOMBRE.search(re.sub(r"castilla y leon|castilla-leon", "", texto)):
            return [NOMBRES[m[0]]]
    return FUENTES.get(c.fuente, [])


def km(a: tuple[float, float], b: tuple[float, float]) -> int:
    la1, lo1, la2, lo2 = map(radians, (*a, *b))
    return round(12742 * asin(sqrt(sin((la2 - la1) / 2) ** 2 + cos(la1) * cos(la2) * sin((lo2 - lo1) / 2) ** 2)))


def distancia(c: Convocatoria, cerca_de: str) -> tuple[int, str]:
    """(km para ordenar, texto para el informe)."""
    casa = PROVINCIAS.get(NOMBRES.get(normalizar(cerca_de or ""), ""))
    if not casa:
        return 0, ""
    tele = ". Menciona teletrabajo" if c.teletrabajo else ""
    if c.coordenadas:
        n = km(casa, tuple(c.coordenadas))
        return n, f"a unos {n} km de {cerca_de} en línea recta{tele}"
    donde = provincias(c)
    if not donde:
        return SIN_SABER, f"destino sin concretar{tele}"
    n = [km(casa, PROVINCIAS[p]) for p in donde]
    if len(n) > 1:
        return sum(n) // len(n), f"entre {min(n)} y {max(n)} km de {cerca_de}, según el destino{tele}"
    if n[0] == 0:
        return 0, f"provincia de {donde[0]}{tele}"
    return n[0], f"provincia de {donde[0]}, a unos {n[0]} km de {cerca_de} en línea recta{tele}"
