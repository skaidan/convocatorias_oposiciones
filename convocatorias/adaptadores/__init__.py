"""Cada adaptador es una función (cliente, fuente, dia) -> list[Anuncio]."""
from . import bocyl, boe, boja, bopv, cadiz, castellon, cido, empleo_abierto, girona, html, huelva, laspalmas, opencms, rss, sas, tablon, valencia

ADAPTADORES = {m.__name__.rsplit(".", 1)[1]: m.leer
               for m in (bocyl, boe, boja, bopv, cadiz, castellon, cido, empleo_abierto, girona, html, huelva, laspalmas, opencms, rss, sas, tablon, valencia)}
