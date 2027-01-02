from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from urllib.parse import urljoin

from . import extraccion as ex
from .adaptadores import ADAPTADORES
from .extraccion import habil
from .filtro import clasificar, es_docente, parece_empleo, tipo_anuncio
from .historico import Historico
from .modelos import Anuncio, Convocatoria
from .red import Vetado, sopa_de


LISTADOS = ("tablon", "sas", "empleo_abierto")


@dataclass
class Resultado:
    fuente: dict
    dias: list[date]
    anuncios: int = 0
    errores: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    nuevas: list[Convocatoria] = field(default_factory=list)


def analizar(anuncio: Anuncio, texto: str, leido: bool = True, por_titulacion: bool = False) -> Convocatoria | None:
    contexto = f"{anuncio.titulo}\n{anuncio.seccion}" if anuncio.fuente == "boe" else anuncio.titulo
    veredicto = clasificar(contexto, texto)
    if por_titulacion and (pedida := ex.pide_informatica(texto)):   # el título no dice la profesión, la titulación sí
        veredicto = ("alta", pedida)
    if not veredicto:
        return None
    if veredicto[0] == "revisar" and not clasificar(contexto) and not ex.plazas(anuncio.titulo, texto) and (
            es_docente(contexto) or tipo_anuncio(anuncio.titulo) in ("tramite", "anulacion")):
        return None                  # listas o tribunales de otra profesión que citan de pasada a alguien de informática
    completo = f"{anuncio.titulo}\n{texto}"
    plazas = ex.plazas(anuncio.titulo, texto)
    if plazas:                       # "una plaza de... Programador/a" despeja la duda
        veredicto = ("alta", veredicto[1])
    propio = ex.parrafos_del_puesto(texto) or completo
    frase, fin = ex.plazo(texto, anuncio.fecha, anuncio.fuente)
    tipo = anuncio.datos.get("tipo") or tipo_anuncio(anuncio.titulo)
    conv = Convocatoria(
        clave=anuncio.clave, fuente=anuncio.fuente, titulo=anuncio.titulo, organismo=anuncio.organismo,
        fecha_publicacion=anuncio.fecha.isoformat(), url=anuncio.url, tipo=tipo,
        confianza=veredicto[0], motivo=veredicto[1],
        docente=es_docente(contexto), texto_leido=leido,
        plazas=plazas, grupo=ex.grupo(completo), turnos=ex.turnos(propio),
        sistema=ex.sistema(propio), requisitos=ex.requisitos(texto),
        plazo=frase, fin_plazo_estimado=fin if tipo in ("convocatoria", "bolsa", "provision") else "",
        bases_en=ex.bases_en(texto), temario=ex.temario(texto),
    )
    for campo, valor in anuncio.datos.items():       # lo que da la fuente manda sobre lo deducido
        if valor or valor is None:                   # None: lo deducido de esa lista no es fiable, se vacía
            setattr(conv, campo, valor or [])
    conv.teletrabajo = bool(re.search(r"teletrabajo(?!\s*:\s*no\b)|teletreball", completo, re.I))
    conv.lenguas = ex.lenguas("\n".join([completo, *conv.requisitos]))
    return conv


def _texto(cliente, fuente: dict, a: Anuncio) -> str:
    url = a.url_texto
    if not url:
        raise ValueError("no se localiza su texto dentro del boletín")
    if "pdf_en_ficha" in fuente:                 # la ficha solo tiene los datos; el texto está en su PDF
        for enlace in sopa_de(cliente.bytes(url)[0]).find_all("a", href=re.compile(fuente["pdf_en_ficha"])):
            return cliente.texto_documento(urljoin(url, enlace["href"]))
        raise ValueError("la ficha no enlaza el PDF")
    return cliente.texto_documento(url)


def rastrear(cliente, fuente: dict, historico: Historico, hoy: date, desde: date | None = None) -> Resultado:
    dias = [desde + timedelta(i) for i in range((hoy - desde).days + 1)] if desde else historico.dias_a_leer(fuente["id"], hoy)
    r = Resultado(fuente, dias)
    leer = ADAPTADORES[fuente["adaptador"]]
    if fuente["adaptador"] in LISTADOS:          # no va por días: es la lista de lo que hay ahora
        r.dias = [hoy]
    primera_vez = fuente["id"] not in historico.leido_hasta
    completo_hasta, seguido = None, True
    solo_titulos = 0
    for dia in r.dias:
        fallo = False
        try:
            anuncios = leer(cliente, fuente, dia)
        except Exception as e:                       # una fuente rota no para el resto
            r.errores.append(f"{dia:%d/%m}: {type(e).__name__}: {str(e)[:160]}")
            seguido = False
            continue
        r.anuncios += len(anuncios)
        if fuente["adaptador"] == "tablon" and primera_vez and not fuente.get("solo_abiertas"):
            for a in anuncios:                   # puede llevar meses ahí: no se presenta como plaza recién convocada
                if not a.datos["plazo"]:
                    a.datos |= {"tipo": "tramite", "plazo": "sin confirmar: ya estaba en la web la primera vez que se leyó. Mira la ficha"}
        if not anuncios and dia < hoy and habil(dia) and fuente.get("diario", True):
            if fuente.get("solo_ultimo"):
                if historico.leido_hasta.get(fuente["id"], "") < dia.isoformat():
                    r.avisos.append(f"{dia:%d/%m}: no leído, la fuente solo ofrece el último boletín")
            else:
                r.avisos.append(f"{dia:%d/%m}: 0 anuncios en día laborable ({getattr(cliente, 'recibido', '')})")
        for a in anuncios:
            if not historico.es_nueva(a.clave) or not (fuente.get("solo_empleo") or parece_empleo(a.titulo)):
                continue
            texto, leido, vetado = a.texto, True, False
            try:
                texto = texto or _texto(cliente, fuente, a)
            except Vetado:
                leido, vetado = False, True
                solo_titulos += 1
            except Exception as e:
                leido, fallo = False, True
                r.errores.append(f"{a.id}: no se pudo leer ({type(e).__name__}: {str(e)[:100]})")
            conv = analizar(a, texto, leido, fuente.get("por_titulacion", False))
            if conv:
                r.nuevas.append(conv)
                if leido or vetado:                            # si no, se reintenta en la próxima
                    historico.apuntar(conv.a_dict(), hoy)
        seguido = seguido and not fallo
        if seguido:
            completo_hasta = dia
    if solo_titulos:
        r.avisos.append(f"solo títulos: su web pide que los programas no abran los documentos ({solo_titulos} de empleo sin abrir)")
    if completo_hasta:
        previo = historico.leido_hasta.get(fuente["id"], "")
        historico.leido_hasta[fuente["id"]] = max(previo, completo_hasta.isoformat())
    elif fuente["id"] not in historico.leido_hasta:
        historico.leido_hasta[fuente["id"]] = r.dias[0].isoformat()
    return r
