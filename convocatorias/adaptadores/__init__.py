"""Cada adaptador es una función (cliente, fuente, dia) -> list[Anuncio]."""
from . import boe, boja, bopv, cido, html, opencms, rss, valencia

ADAPTADORES = {"boe": boe.leer, "boja": boja.leer, "bopv": bopv.leer, "cido": cido.leer, "html": html.leer,
               "opencms": opencms.leer, "rss": rss.leer, "valencia": valencia.leer}
