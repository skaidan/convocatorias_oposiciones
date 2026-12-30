#!/usr/bin/env python3
"""Lanza el buscador en cualquier máquina con Python 3.10+ (Linux, macOS o Windows).

    python lanzar.py                   informe de ayer y hoy
    python lanzar.py --sincronizar     igual, pero trae antes el histórico de GitHub y sube el resultado
    python lanzar.py --fuente boe      cualquier opción de `python -m convocatorias`

La primera vez crea un entorno propio en .venv e instala ahí las dependencias.
"""
import hashlib
import os
import subprocess
import sys
import venv
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
ENTORNO = RAIZ / ".venv"
PYTHON = ENTORNO / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def preparar() -> None:
    requisitos = RAIZ / "requirements.txt"
    huella = hashlib.sha256(requisitos.read_bytes()).hexdigest()
    marca = ENTORNO / "instalado.txt"
    if PYTHON.exists() and marca.exists() and marca.read_text() == huella:
        return
    print("Preparando el entorno (solo la primera vez o si cambian las dependencias)...", flush=True)
    venv.create(ENTORNO, with_pip=True)
    subprocess.run([str(PYTHON), "-m", "pip", "install", "-q", "-r", str(requisitos)], check=True)
    marca.write_text(huella)


def git(*args: str) -> None:
    subprocess.run(["git", *args], cwd=RAIZ, check=True)


def subir() -> None:
    carpetas = [c for c in ("datos", "informes") if (RAIZ / c).exists()]
    if not carpetas:
        return
    git("add", "--", *carpetas)
    if subprocess.run(["git", "diff", "--cached", "--quiet", "--", *carpetas], cwd=RAIZ).returncode:
        git("commit", "-m", "Informe lanzado a mano", "--", *carpetas)
        git("push")


def main() -> int:
    if sys.version_info < (3, 10):
        print("Hace falta Python 3.10 o posterior.")
        return 2
    args = sys.argv[1:]
    sincronizar = "--sincronizar" in args
    args = [a for a in args if a != "--sincronizar"]
    try:
        if sincronizar:
            git("pull", "--rebase", "--autostash")
        preparar()
        codigo = subprocess.run([str(PYTHON), "-m", "convocatorias", *args], cwd=RAIZ).returncode
        if sincronizar:
            subir()
        return codigo
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        print(f"No se pudo completar: {e}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
