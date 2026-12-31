from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from . import lugar, perfil as pf
from .modelos import Convocatoria
from .rastreo import Resultado

SECCIONES = (
    ("Convocatorias y bolsas", lambda c: c.confianza == "alta" and not c.docente and c.tipo in ("convocatoria", "bolsa")),
    ("Plazas anunciadas, aún sin convocar", lambda c: c.tipo == "oferta" and not c.docente),
    ("Puestos para quien ya es funcionario", lambda c: c.confianza == "alta" and not c.docente and c.tipo == "provision"),
    ("Novedades de procesos en marcha", lambda c: c.confianza == "alta" and not c.docente),
    ("Docencia", lambda c: c.confianza == "alta"),
    ("A revisar a mano", lambda c: True),
)


def _limpio(t: str) -> str:
    return " ".join(t.split()).replace("|", "\\|").replace("<", "&lt;").replace("[", "\\[").replace("]", "\\]")


def _ficha(c: Convocatoria, nombres: dict[str, str], pegas: list[str], donde: str = "") -> str:
    lineas = [f"### [{_limpio(c.titulo)}]({c.url})", ""]

    def dato(nombre, valor):
        if valor:
            lineas.append(f"- **{nombre}:** {valor}")

    dato("Visto en" if c.fuente.startswith("web-") else "Publicado", f"{nombres[c.fuente]}, {c.fecha_publicacion}")
    dato("Organismo", _limpio(c.organismo))
    dato("Lugar", donde)
    dato("Tipo", c.tipo)
    dato("Para tu perfil", _limpio("; ".join(pegas)))
    if "abierta y permanente" in c.titulo.lower():
        dato("Ojo", "es una convocatoria abierta y permanente; mira en sus bases si puedes apuntarte ya")
    dato("Plazas", "; ".join(f"{p.numero} × {_limpio(p.descripcion)}" for p in c.plazas) or f"no detectadas (coincide con «{_limpio(c.motivo)}»)")
    dato("Grupo", c.grupo)
    dato("Turno", ", ".join(c.turnos))
    dato("Sistema", c.sistema)
    dato("Requisitos", " / ".join(_limpio(r) for r in c.requisitos))
    dato("Plazo", _limpio(c.plazo))
    dato("Fin de plazo estimado", c.fin_plazo_estimado and f"{c.fin_plazo_estimado} (compruébalo en las bases)")
    dato("Bases completas en", c.bases_en)
    if not c.texto_leido:
        dato("Aviso", "no se ha leído el documento, solo el título (el motivo está en la tabla de cobertura). Ábrelo para ver requisitos y plazo")
    if c.temario:
        lineas += ["", f"<details><summary>Temario ({len(c.temario)} temas)</summary>", ""]
        lineas += [f"- {_limpio(t)}" for t in c.temario] + ["", "</details>"]
    return "\n".join(lineas) + "\n"


def componer(resultados: list[Resultado], pendientes: list[dict], ahora: datetime, perfil: dict | None = None) -> str:
    perfil = pf.cargar() if perfil is None else perfil
    nuevas = [c for r in resultados for c in r.nuevas]
    nombres = {r.fuente["id"]: r.fuente["nombre"] for r in resultados}
    con_error = sum(bool(r.errores) for r in resultados)
    total = len(resultados) + len(pendientes)
    s = [f"# Plazas de informática: novedades del {ahora:%d/%m/%Y %H:%M}", "",
         f"**{len(nuevas)} anuncios nuevos.** Fuentes consultadas: {len(resultados)} de {total}"
         + (f" ({con_error} con errores)." if con_error else "."), ""]
    pegas = {c.clave: pf.pegas(c, perfil, ahora.date()) for c in nuevas}
    lugares = {c.clave: lugar.distancia(c, perfil.get("cerca_de", "")) for c in nuevas}
    encajan = sorted((c for c in nuevas if SECCIONES[0][1](c) and not pegas[c.clave]), key=lambda c: lugares[c.clave][0])
    if perfil and encajan:
        s += [f"**Podrían encajar contigo ({len(encajan)}); comprueba titulación, idioma y plazo en las bases:**", ""]
        s += [f"- [{_limpio(c.titulo)}]({c.url}), {c.grupo or 'grupo no detectado'}"
              + (f", hasta el {c.fin_plazo_estimado}" if c.fin_plazo_estimado else "") + (f"; {lugares[c.clave][1]}" if lugares[c.clave][1] else "") + ("" if c.texto_leido else ", solo se ha leído el título") for c in encajan] + [""]
    resto = nuevas
    for titulo, cond in SECCIONES:
        grupo = sorted((c for c in resto if cond(c)), key=lambda c: (len(pegas[c.clave]), lugares[c.clave][0], not c.grupo))
        resto = [c for c in resto if not cond(c)]
        if grupo:
            s += [f"## {titulo} ({len(grupo)})", ""] + [_ficha(c, nombres, pegas[c.clave], lugares[c.clave][1]) for c in grupo]
    s += ["## Cobertura de esta ejecución", "", "| Fuente | Días | Anuncios | Estado |", "|---|---|---|---|"]
    for r in resultados:
        estado = "; ".join(_limpio(x) for x in r.errores + r.avisos) or "correcto"
        s.append(f"| {r.fuente['nombre']} | {r.dias[0]:%d/%m} a {r.dias[-1]:%d/%m} | {r.anuncios} | {estado} |")
    vetadas = [p for p in pendientes if p.get("vetada")]
    pendientes = [p for p in pendientes if not p.get("vetada")]
    if vetadas:
        s += ["", f"**No se leen porque su web pide que no lo hagan los programas ({len(vetadas)}); míralos a mano:** "
              + ", ".join(f"[{p['nombre']}]({p['web']})" for p in vetadas) + "."]
    if pendientes:
        s += ["", f"**Sin consultar todavía ({len(pendientes)}):** " + ", ".join(p["nombre"] for p in pendientes) + "."]
    return "\n".join(s) + "\n"


def escribir(carpeta: Path, resultados: list[Resultado], pendientes: list[dict], ahora: datetime) -> Path:
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / f"{ahora:%Y-%m-%d_%H%M%S}.md"
    ruta.write_text(componer(resultados, pendientes, ahora), "utf-8")
    ruta.with_suffix(".json").write_text(json.dumps(
        [c.a_dict() for r in resultados for c in r.nuevas], ensure_ascii=False, indent=1), "utf-8")
    return ruta
