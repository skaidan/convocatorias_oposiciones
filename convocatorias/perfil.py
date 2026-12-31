"""Qué anuncios encajan con el perfil de perfil.yaml. Ordena el informe; nunca descarta."""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import yaml

from .modelos import Convocatoria

PERFIL = Path(__file__).with_name("perfil.yaml")


def cargar() -> dict:
    return yaml.safe_load(PERFIL.read_text("utf-8")) if PERFIL.exists() else {}


def pegas(c: Convocatoria, perfil: dict, hoy: date) -> list[str]:
    """Motivos por los que no encaja o hay que comprobar algo. Vacío: encaja."""
    if not perfil:
        return []
    salida = []
    grupos = set(re.findall(r"\b(?:A1|A2|B|C1|C2|E)\b", c.grupo))
    if grupos and not grupos & set(perfil.get("grupos") or []):
        salida.append("es del grupo " + "/".join(sorted(grupos)))
    if faltan := [x for x in c.lenguas if x not in (perfil.get("lenguas") or [])]:
        salida.append("menciona " + " y ".join(faltan) + " como requisito o conocimiento")
    if c.turnos and "libre" not in c.turnos and any("interna" in t for t in c.turnos):
        salida.append("solo se ha visto promoción interna")
    if c.fin_plazo_estimado and c.fin_plazo_estimado < hoy.isoformat():
        salida.append("el plazo parece cerrado")
    return salida
