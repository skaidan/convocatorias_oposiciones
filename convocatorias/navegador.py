"""Navegador invisible para las webs que montan el sumario con JavaScript.

Usa Chrome o Edge si están instalados; si no, descarga Chromium la primera vez.
"""
from __future__ import annotations

import re
import subprocess
import sys
import time


class Navegador:
    def __init__(self):
        self._pw = self._nav = None

    def _abrir(self):
        if self._nav:
            return self._nav
        try:
            from playwright.sync_api import Error, sync_playwright
        except ImportError:
            raise RuntimeError("falta Playwright: pip install playwright") from None
        self._pw = sync_playwright().start()
        for intento in ({"channel": "chrome"}, {"channel": "msedge"}, {}, "instalar"):
            if intento == "instalar":
                print("  Descargando Chromium (solo la primera vez)...", flush=True)
                subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"], check=True)
                intento = {}
            try:
                self._nav = self._pw.chromium.launch(**intento)
                return self._nav
            except Error:
                continue
        raise RuntimeError("no se pudo abrir ningún navegador")

    def html(self, url: str, listo: re.Pattern, acciones: list[dict], senal: str = "", espera: float = 30) -> bytes:
        """HTML de la página y sus marcos cuando aparece `listo`, o al agotarse la espera.

        acciones: [{clic: selector}] o [{rellenar: selector, con: valor}]; se hacen si `listo` no está ya.
        senal: texto que demuestra que la web ha cargado; si nunca aparece, es un fallo y no un día sin boletín.
        """
        pagina = self._abrir().new_page(locale="es-ES", timezone_id="Europe/Madrid")
        try:
            pagina.goto(url, wait_until="domcontentloaded", timeout=espera * 1000)
            pendientes, visto, todo = list(acciones), not senal, ""
            limite = time.monotonic() + espera
            while time.monotonic() < limite:
                todo = self._contenido(pagina)
                visto = visto or bool(re.search(senal, todo))
                if listo.search(todo):
                    break
                if pendientes and visto and self._hacer(pagina, pendientes[0]):
                    pendientes.pop(0)
                    if not pendientes:
                        limite = min(limite, time.monotonic() + 15)
                pagina.wait_for_timeout(500)
            if not visto:
                raise TimeoutError("la web no terminó de cargar")
            return todo.encode()
        finally:
            pagina.close()

    def ejecutar(self, url: str, guion, espera: float = 30):
        pagina = self._abrir().new_page(locale="es-ES", timezone_id="Europe/Madrid")
        try:
            pagina.set_default_timeout(espera * 1000)
            pagina.goto(url, wait_until="domcontentloaded")
            return guion(pagina)
        finally:
            pagina.close()

    @staticmethod
    def _contenido(pagina) -> str:
        partes = []
        for marco in pagina.frames:
            try:
                partes.append(marco.content())
            except Exception:                    # un marco que se está recargando
                pass
        return "\n".join(partes)

    @staticmethod
    def _hacer(pagina, accion: dict) -> bool:
        selector = accion.get("clic") or accion["rellenar"]
        for marco in pagina.frames:
            try:
                nodo = marco.locator(selector).first
                if not nodo.count():
                    continue
                if "clic" in accion:
                    nodo.click(timeout=3000)
                else:
                    nodo.fill(accion["con"], timeout=3000)
                    nodo.press("Tab")
                return True
            except Exception:                    # deshabilitado o tapado: se reintenta
                continue
        return False

    def cerrar(self):
        if self._nav:
            self._nav.close()
        if self._pw:
            self._pw.stop()
        self._nav = self._pw = None
