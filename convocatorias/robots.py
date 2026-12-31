"""Lectura de robots.txt (RFC 9309): qué páginas pide cada web que no lean los programas."""
from __future__ import annotations

import re
from urllib.parse import unquote, urlsplit


def _grupo(texto: str, agente: str) -> list[tuple[bool, str]]:
    grupos: dict[str, list[tuple[bool, str]]] = {}
    actuales, en_reglas = [], False
    for linea in texto.splitlines():
        campo, _, valor = linea.split("#")[0].partition(":")
        campo, valor = campo.strip().lower(), valor.strip()
        if campo == "user-agent":
            if en_reglas:
                actuales, en_reglas = [], False
            actuales.append(grupos.setdefault(valor.lower(), []))
        elif campo in ("allow", "disallow"):
            en_reglas = True
            if valor:
                for g in actuales:
                    g.append((campo == "allow", unquote(valor)))
    propio = next((n for n in grupos if n != "*" and n and n in agente.lower()), "*")
    return grupos.get(propio, [])


def permite(texto: str, agente: str, url: str) -> bool:
    """Gana la regla más larga; si empatan, la que permite."""
    p = urlsplit(url)
    ruta = unquote((p.path or "/") + (f"?{p.query}" if p.query else ""))
    mejor = (-1, True)
    for permitido, regla in _grupo(texto, agente):
        patron = ".*".join(map(re.escape, regla.rstrip("$").split("*"))) + ("$" if regla.endswith("$") else "")
        if re.match(patron, ruta):
            mejor = max(mejor, (len(regla), permitido))
    return mejor[1]
