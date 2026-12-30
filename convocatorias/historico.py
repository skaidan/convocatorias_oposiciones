"""Memoria entre ejecuciones: qué se ha visto ya y hasta qué día está leída cada fuente."""
from __future__ import annotations

import json
import os
from datetime import date, timedelta
from pathlib import Path

MAX_DIAS_ATRAS = 15


class Historico:
    def __init__(self, ruta: Path):
        self.ruta = ruta
        datos = json.loads(ruta.read_text("utf-8")) if ruta.exists() else {}
        self.vistas: dict[str, dict] = datos.get("vistas", {})
        self.leido_hasta: dict[str, str] = datos.get("leido_hasta", {})

    def dias_a_leer(self, fuente: str, hoy: date) -> list[date]:
        """Siempre ayer y hoy; y más atrás si la fuente falló en días anteriores."""
        inicio = hoy - timedelta(1)
        if previo := self.leido_hasta.get(fuente):
            inicio = max(min(inicio, date.fromisoformat(previo)), hoy - timedelta(MAX_DIAS_ATRAS))
        return [inicio + timedelta(i) for i in range((hoy - inicio).days + 1)]

    def es_nueva(self, clave: str) -> bool:
        return clave not in self.vistas

    def apuntar(self, conv: dict, hoy: date) -> None:
        self.vistas[conv["clave"]] = {"visto": hoy.isoformat(), "titulo": conv["titulo"], "url": conv["url"]}

    def guardar(self) -> None:
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        temporal = self.ruta.with_suffix(".tmp")
        temporal.write_text(json.dumps(
            {"leido_hasta": self.leido_hasta, "vistas": self.vistas},
            ensure_ascii=False, indent=1, sort_keys=True), "utf-8")
        os.replace(temporal, self.ruta)
