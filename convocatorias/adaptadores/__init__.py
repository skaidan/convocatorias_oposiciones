"""Cada adaptador es una función (cliente, fuente, dia) -> list[Anuncio]."""
from . import boe, boja, cido, html, rss

ADAPTADORES = {"boe": boe.leer, "boja": boja.leer, "cido": cido.leer, "html": html.leer, "rss": rss.leer}
