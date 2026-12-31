from __future__ import annotations

import argparse
import os
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from . import informe
from .historico import Historico
from .rastreo import rastrear
from .red import Cliente

FUENTES = Path(__file__).with_name("fuentes.yaml")


def cargar_fuentes() -> list[dict]:
    return yaml.safe_load(FUENTES.read_text("utf-8"))["fuentes"]


def sondear(cliente: Cliente, fuentes: list[dict]) -> None:
    """Comprueba desde esta red qué boletines pendientes responden y con qué."""
    from bs4 import BeautifulSoup

    for f in fuentes:
        try:
            contenido, tipo = cliente.bytes(f["web"])
            sopa = BeautifulSoup(contenido, "lxml")
            rss = [x.get("href") for x in sopa.find_all(["a", "link"], href=True)
                   if "rss" in (x["href"] + str(x.get("type", ""))).lower()]
            pdf = sum(".pdf" in x["href"].lower() for x in sopa.find_all("a", href=True))
            print(f"OK     {f['id']:<18} {len(contenido):>8} bytes  pdf={pdf:<4} rss={rss[:3]}", flush=True)
        except Exception as e:
            print(f"FALLO  {f['id']:<18} {type(e).__name__}: {str(e)[:110]}", flush=True)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="convocatorias", description="Plazas públicas de informática en España")
    p.add_argument("orden", nargs="?", default="informe", choices=("informe", "fuentes", "sondear"))
    p.add_argument("--fecha", type=date.fromisoformat, help="día de referencia, AAAA-MM-DD (por defecto, hoy)")
    p.add_argument("--desde", type=date.fromisoformat, help="relee desde este día hasta el de referencia, AAAA-MM-DD")
    p.add_argument("--fuente", action="append", help="limita a esta fuente; se puede repetir")
    p.add_argument("--datos", type=Path, default=Path("datos"))
    p.add_argument("--informes", type=Path, default=Path("informes"))
    p.add_argument("--no-guardar", action="store_true", help="no actualiza el histórico")
    a = p.parse_args(argv)

    fuentes = cargar_fuentes()
    if a.fuente:
        if faltan := set(a.fuente) - {f["id"] for f in fuentes}:
            p.error(f"fuentes desconocidas: {', '.join(sorted(faltan))}")
        fuentes = [f for f in fuentes if f["id"] in a.fuente]
    activas = [f for f in fuentes if f.get("adaptador") and not f.get("vetada")]
    pendientes = [f for f in fuentes if f not in activas]
    if os.environ.get("GITHUB_ACTIONS") and a.orden == "informe":
        pendientes += [{**f, "nombre": f"{f['nombre']}, solo desde tu ordenador"} for f in activas if f.get("solo_local")]
        activas = [f for f in activas if not f.get("solo_local")]

    if a.orden == "fuentes":
        for f in fuentes:
            print(f"{'vetada   ' if f.get('vetada') else 'activa   ' if f.get('adaptador') else 'pendiente'}  {f['ambito']:<11} {f['id']:<18} {f['nombre']}")
        print(f"\n{len(activas)} activas, {len(pendientes)} pendientes")
        return 0
    cliente = Cliente()
    if a.orden == "sondear":
        sondear(Cliente(espera=15, reintentos=0), pendientes)
        return 0

    ahora = datetime.now(ZoneInfo("Europe/Madrid"))
    hoy = a.fecha or ahora.date()
    if a.desde and a.desde > hoy:
        p.error("--desde es posterior al día de referencia")
    historico = Historico(a.datos / "historico.json")
    resultados = []
    try:
        for f in activas:
            print(f"Leyendo {f['nombre']}...", flush=True)
            cliente.primera = b""
            resultados.append(rastrear(cliente, f, historico, hoy, a.desde))
            if f.get("guardar_muestra") and cliente.primera and not a.no_guardar:
                ruta = a.datos / "muestras" / f"{f['id']}.txt"
                ruta.parent.mkdir(parents=True, exist_ok=True)
                ruta.write_bytes(cliente.primera[:20_000])
    finally:
        cliente.cerrar()
    # Primero el informe: si fallara, el histórico no daría por mostrado lo que nadie vio
    ruta = informe.escribir(a.informes, resultados, pendientes, ahora)
    if not a.no_guardar:
        historico.guardar()
    print(f"{sum(len(r.nuevas) for r in resultados)} nuevas. Informe: {ruta}")
    for r in resultados:
        for e in r.errores:
            print(f"  ERROR {r.fuente['id']} {e}")
    # Solo es un fallo de la ejecución si ninguna fuente ha funcionado
    return 1 if resultados and all(r.errores and not r.anuncios for r in resultados) else 0
