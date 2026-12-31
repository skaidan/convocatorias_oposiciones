"""¿Es una plaza de informática? ¿Qué clase de anuncio es?

No basta con buscar "informática": casi todas las bases la mencionan ("medios
informáticos", "informática básica" en el temario). Se busca un PUESTO de
informática cerca de una palabra de convocatoria.
"""
from __future__ import annotations

import re
import unicodedata


def normalizar(texto: str) -> str:
    """Minúsculas y sin tildes. Conserva la longitud para poder cortar el original."""
    salida = []
    for c in texto:
        base = unicodedata.normalize("NFD", c)[0].lower()
        salida.append(base if len(base) == 1 else c)
    return "".join(salida)


# Castellano, catalán/valenciano, gallego y euskera (ya sin tildes)
AREA = (
    r"(?:informati[ckq]\w*|ciberseguri\w+|cibersegureta\w+|segurtasun informatiko\w*"
    r"|tecnolog\w+ (?:de|da) (?:la )?informaci\w*|tecnoloxi\w+ da informacion"
    r"|informazio(?:aren)?[ -](?:sistem|teknologi)\w+"
    r"|sistem\w+ (?:de|d')\s?(?:la )?informaci\w*|sistem\w+ e tecnolox\w+"
    r"|desarrollo (?:de )?(?:software|aplicaciones|web)|(?:ciencia|ingenieria|analisis) de datos"
    r"|inteligencia artificial|transformacio\w* digital\w*|\btics?\b)"
)
CARGO = (
    r"(?:tecnic\w*|teknikari\w*|ingenier\w*|enginyer\w*|enxeneir\w*|ingeniari\w*|auxiliar\w*|ayudante\w*"
    r"|operador\w*|gestor\w*|administrador\w*|especialista\w*|titulad\w*|jef[ea]\w*|cap\b|responsable\w*"
    r"|director\w*|coordinador\w*|encargad\w*|oficial\w*|monitor\w*|analista\w*|cuerpo\w*|cos\b|corpo\b"
    r"|escala\w*|especialidad\w*|especialitat\w*|categoria\w*|facultativ\w*|arquitect\w* de)"
)
PUESTO = re.compile(
    rf"(?:{CARGO}[^.;:\n]{{0,60}}?{AREA}"
    r"|\binformati(?:c[oa]?s?(?:/[oa]s?)?|ques)\b(?= *(?:[,.;)]|$|municipal|\())"
    r"|\bprogramador\w*(?!(?:/\w+)? (?:cultural|de fiestas))|\banalista\w*[ -](?:programador|de sistemas|de aplicaciones|funcional)\w*"
    r"|\bdesarrollador\w*|\badministrador\w* de (?:sistemas|redes|bases de datos)"
    r"|\btecnic\w*(?:/\w+)? (?:de|en) (?:sistemas|redes)\b"
    r"|\b(?:software|web|full[ -]?stack|front[ -]?end|back[ -]?end|devops|data|cloud|cybersecurity|systems) (?:developer|engineer|scientist|analyst|architect|administrator)s?\b)"
)
CONTEXTO = re.compile(
    r"\b(?:plaza|placa|puesto|lloc|posto|lanpostu|convoca|proceso selectiv|proces selectiu|bolsa|borsa|poltsa"
    r"|ingreso|ingres|acceso|acces|vacante|turno|proveer|proveir|seleccion|bases)"
)
# Menciones de informática que no describen un puesto
RUIDO = re.compile(
    r"(?:medios|mitjans|equipos|recursos|programas|herramientas) informati[cq]\w+"
    r"|(?:mediante|traves de|en|por|la|una) (?:la |una |el )?(?:aplicacion|soporte|sistema|programa) informati[cq]\w+"
    # Nombres de organismos: "Consejería de Movilidad, Transformación Digital e Inteligencia Artificial"
    r"|\b(?:consejeria|conselleria|consellaria|ministerio|departament\w*|direccion general|direccio general|agencia)\b"
    r"[^.;\n]{0,70}?(?:transformacio\w* digital\w*|tecnologias de la informacion|informatica)"
    r"(?: [ey] (?:de )?(?:la )?(?:inteligencia artificial|funcion publica|telecomunicaciones|comunicaciones))?"
    r"|empresa (?:provincial|municipal|publica) de informatica"
    r"|conocimientos (?:basicos )?de informatica|informatica basica|tratamiento informati[cq]\w+"
)
CORTE_TEMARIO = re.compile(r"\n\s*(?:anexo[^\n]{0,40}\n?[^\n]{0,20})?(?:temario|temari|programa)\b[^\n]{0,60}\n")
DOCENTE = re.compile(r"profesor|professor|catedratic|docente|titulares? de universidad|profesorado")

TIPOS = (
    ("anulacion", r"deja\w* sin efecto|anula|desist|suspende"),
    ("oferta", r"^\W*oferta (?:publica )?de empleo|^\W*oferta de emprego|(?:aprueba\w*|aprobacion|aprobar|publica\w*|modificacion|anuncio|anunci)(?: del? resto)?(?: de)? ?(?:la |l')?(?:ofert\w+|oep\b)(?: (?:publica )?(?:de |d')?(?:empleo|ocupacio))?"),
    ("correccion", r"correccio\w* d|correccion de err|corrig|modific|rectific"),
    ("tramite", r"admitid|admes|excluid|aprobad[oa]s|aspirantes que|han superado|calificacion|tribunal calificador"
                r"|organo de seleccion|se nombra|nombramiento|se resuelve|adjudica|lista (?:provisional|definitiva)"
                r"|fecha.{0,30}ejercicio|desiert[ao]|nomenament|llista (?:provisional|definitiva)|adscripcion definitiva"
                r"|(?:finalizad[ao]|resuelt[ao]) (?:la|el) (?:convocatoria|proceso|concurso)"),
    ("temario", r"programa de temas|aprueba\w* (?:el|los) (?:programa|temario)"),
    ("provision", r"libre designacion|lliure designacio|concurso (?:de )?(?:traslado|especifico|general)|provision de puestos?"),
    ("bolsa", r"\bbolsas?\b|\bborsa\b|lista de espera|interin|temporal"),
)
TIPOS = tuple((n, re.compile(p)) for n, p in TIPOS)

PARECE_EMPLEO = re.compile(
    r"\bplaza|\bplac[ae]|\bpraza|\bpuestos?\b|\blloc|\bpostos?\b|lanpostu|convoca|selecti|selecci|bolsa|borsa|empleo|ocupacio|emprego"
    r"|oposici|enplegu|proveer|\bbases\b|interin|laboral|funcionari|personal"
)


# Presupuestos, plantillas y subvenciones citan puestos y convocatorias, pero no son plazas
NO_EMPLEO = re.compile(r"presupuest|\bplantilla|ordenanza|subvenci|\bayudas?\b|\bbecas?\b|\bconvenio|credito"
                       r"|relacion\w* de puestos|juez de paz|\bpadron")
EMPLEO_SEGURO = re.compile(r"\bplaza|\bplac[ae]|\bpraza|selectiv|selectiu|oposici|\bbolsas?\b|\bborsa|proveer|vacante|empleo publico")


def parece_empleo(texto: str) -> bool:
    t = normalizar(texto)
    return bool(PARECE_EMPLEO.search(t)) and (not NO_EMPLEO.search(t) or bool(EMPLEO_SEGURO.search(t)))


def tipo_anuncio(titulo: str) -> str:
    t = normalizar(titulo)
    return next((nombre for nombre, patron in TIPOS if patron.search(t)), "convocatoria")


def es_docente(texto: str) -> bool:
    return bool(DOCENTE.search(normalizar(texto)))


def limpiar(texto: str) -> str:
    """Normaliza y borra el ruido sin alterar las posiciones."""
    return RUIDO.sub(lambda m: " " * len(m[0]), normalizar(texto))


def clasificar(titulo: str, texto: str = "") -> tuple[str, str] | None:
    """Devuelve (confianza, motivo) o None si no es de informática."""
    t = limpiar(titulo)
    if m := PUESTO.search(t):
        return "alta", titulo[m.start():m.end()]
    if m := re.search(AREA, t):
        return "revisar", titulo[m.start():m.end()]
    n = limpiar(texto)
    if corte := CORTE_TEMARIO.search(n):
        n = n[:corte.start()]
    dudoso = None
    for m in PUESTO.finditer(n):
        # "informáticos" a secas suele ser adjetivo; solo vale tras "plaza de" o similar
        if m[0].startswith("informatic") and not re.search(
                r"(?:plazas?|puestos?|placa|places|praza|prazas|llocs?|categoria|bolsa|borsa) (?:de |d')?$", n[max(0, m.start() - 20):m.start()]):
            continue
        frase = " ".join(texto[m.start():m.end()].split())
        # Contexto: la misma línea o los 160 caracteres anteriores
        previo = n[max(0, m.start() - 160):m.start()]
        linea = n[m.end():].split("\n", 1)[0][:80]
        requisito = re.search(r"titul|grado en|posesion|equivalente|licenciatura|diplomatura|vocal|secretari|president|suplent|tribunal", previo[-110:])
        if CONTEXTO.search(previo + " " + linea) and not requisito:
            return "alta", frase
        dudoso = dudoso or frase
    return ("revisar", dudoso) if dudoso else None
