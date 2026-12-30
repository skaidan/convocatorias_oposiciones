"""Cada adaptador es una función (cliente, fuente, dia) -> list[Anuncio]."""
from . import boe, html, rss

ADAPTADORES = {"boe": boe.leer, "html": html.leer, "rss": rss.leer}
