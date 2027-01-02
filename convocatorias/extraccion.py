"""Saca plazas, requisitos, plazos y temario del texto de un anuncio.

Son reglas sobre texto libre: lo que no se encuentra se deja vacío, nunca se inventa.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

from .filtro import CORTE_TEMARIO, PUESTO, limpiar, normalizar
from .modelos import Plaza

NUMEROS = {p: n for n, ps in enumerate((
    "", "un una uno", "dos dues duas", "tres", "cuatro quatre catro", "cinco cinc", "seis sis",
    "siete set sete", "ocho vuit oito", "nueve nou nove", "diez deu dez", "once onze", "doce dotze",
    "trece tretze", "catorce", "quince quinze", "dieciseis", "diecisiete", "dieciocho", "diecinueve",
    "veinte vint")) for p in ps.split()}
NUMEROS |= {"treinta": 30, "quinze": 15, "trenta": 30}
_NUM = r"(\d{1,4}|" + "|".join(sorted(NUMEROS, key=len, reverse=True)) + r")"
MESES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()


def numero(palabra: str) -> int | None:
    return int(palabra) if palabra.isdigit() else NUMEROS.get(palabra)


def plazas(titulo: str, texto: str) -> list[Plaza]:
    salida, vistas = [], set()
    cuerpo = f"{titulo}\n{texto}"
    n = limpiar(cuerpo)
    if corte := CORTE_TEMARIO.search(n):
        n, cuerpo = n[:corte.start()], cuerpo[:corte.start()]
    # Se parte en frases; en las notas del BOE cada puesto es una frase
    for m in re.finditer(r"[^\n.]+", n):
        frase = m[0]
        puesto = PUESTO.search(frase)
        if not puesto:
            continue
        antes = list(re.finditer(rf"\b{_NUM} (?:plaza|placa|puesto|lloc|posto|praza)", frase[:puesto.start() + 1]))
        despues = re.match(rf"[^,;]{{0,40}}?[ ,:(]{_NUM} (?:plaza|placa|puesto|praza)", frase[puesto.end():])
        num = numero(antes[-1][1]) if antes else numero(despues[1]) if despues else None
        if num is None:
            continue
        nombre = " ".join(cuerpo[m.start() + puesto.start():m.start() + puesto.end()].split())
        if normalizar(nombre) not in vistas:
            vistas.add(normalizar(nombre))
            salida.append(Plaza(nombre, num))
    return salida


def parrafos_del_puesto(texto: str) -> str:
    """En anuncios con varias plazas, solo lo que habla de la de informática."""
    lineas = [x for x in texto.split("\n") if PUESTO.search(limpiar(x))]
    con_sistema = [x for x in lineas if re.search(r"oposici|concurso", normalizar(x))]
    return "\n".join(con_sistema)


def grupo(texto: str) -> str:
    m = re.search(r"\b(?:sub)?grup[o]?\w*[^\n.]{0,40}?\b(A1|A2|B|C1|C2)\b", texto, re.I)
    return m[1].upper() if m else ""


def turnos(texto: str) -> list[str]:
    n = normalizar(texto)
    pares = (("libre", r"turno libre|acceso libre|torn lliure|quenda libre|libre concurrencia"),
             ("promoción interna", r"promocio\w* interna"),
             ("discapacidad", r"(?:turno|cupo|reserva\w*)[^\n.]{0,60}discapaci"))
    return [nombre for nombre, p in pares if re.search(p, n)]


def sistema(texto: str) -> str:
    n = normalizar(texto)
    for nombre, p in (("concurso-oposición", r"concur\w+[ -]+oposici"), ("oposición", r"(?:sistema|procedimiento) (?:selectivo )?(?:de )?oposici|por oposici"),
                      ("concurso", r"(?:sistema|procedimiento) (?:de )?concurso|concurso de meritos")):
        if re.search(p, n):
            return nombre
    return ""


def requisitos(texto: str) -> list[str]:
    """Frases sobre la titulación exigida (lo que de verdad discrimina)."""
    plano = re.sub(r"[ \t]*\n(?=[a-záéíóúñ(])", " ", texto)   # une líneas partidas de PDF
    salida = []
    for frase in re.split(r"\n|(?<=[a-z)])\. (?=[A-ZÁÉÍÓÚ])|(?<=[.;:]) (?=[a-zñ]\) )", plano):
        f = normalizar(frase)
        if re.search(r"(?:posesion|poseer|estar en|titulacion exigida|titulacio|disponer).{0,80}(?:titul|grado|tecnico|bachill)", f):
            limpia = " ".join(frase.split())[:400]
            if limpia not in salida:
                salida.append(limpia)
    return salida[:3]


def pide_informatica(texto: str) -> str:
    """La frase de la titulación, si admite informática («bioinformática» sola no cuenta)."""
    plano = " ".join(texto.split())
    m = re.search(r"titulacion(?: academica)? (?:requerida|exigida|minima)[^.;]{0,300}?\b(?:informatica|telecomunicacion\w*)\b", normalizar(plano))
    return plano[m.start():m.end()] if m else ""


LENGUAS = {"catalán": r"\bcatalan?\b|llengua catalana|lengua catalana", "valenciano": r"(?<!comunidad )(?<!comunitat )(?<!generalitat )\bvalencian[oa]\b"
            # «valencià» sin tilde es igual que la ciudad: solo cuenta junto a una palabra de idioma
            r"|\b(?:coneixements?|nivell?|llengua|domini)(?: \w+){0,4} valencia\b", "gallego": r"gallego|lingua galega|galego",
           "euskera": r"euskera|euskara|hizkuntza eskakizun\w*|perfil linguistico"}


def lenguas(texto: str) -> list[str]:
    """Lenguas cooficiales que se piden. No cuenta si en esa frase solo se valoran como mérito."""
    n, salida = re.sub(r"[ \t]*\n(?=[a-zñ(])", lambda m: " " * len(m[0]), normalizar(texto)), []
    if corte := CORTE_TEMARIO.search(normalizar(texto)):
        n = n[:corte.start()]
    for nombre, patron in LENGUAS.items():
        for m in re.finditer(patron, n):
            antes, despues = re.split(r"[.;\n]", n[max(0, m.start() - 160):m.start()])[-1], re.split(r"[.;\n]", n[m.end():m.end() + 80])[0]
            frase = antes + m[0] + despues
            if re.search(r"merit|valora|barem|puntua|puntos", frase):
                continue
            if re.search(r"\bnivel|conocimiento|coneixement|acredit|certificad|certificat|dominio|domini\b|competencia ling|perfil ling|eskakizun|preceptiv", frase):
                salida.append(nombre)
                break
    return salida


def pascua(anio: int) -> date:
    a, b, c = anio % 19, anio // 100, anio % 100
    d, e = divmod(b, 4)
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mes, dia = divmod(h + l - 7 * m + 114, 31)
    return date(anio, mes, dia + 1)


def habil(dia: date) -> bool:
    """Solo festivos nacionales. Los autonómicos y locales alargarían el plazo,
    así que la estimación peca de pronto y nunca de tarde."""
    fijos = {(1, 1), (1, 6), (5, 1), (8, 15), (10, 12), (11, 1), (12, 6), (12, 8), (12, 25)}
    return dia.weekday() < 5 and (dia.month, dia.day) not in fijos and dia != pascua(dia.year) - timedelta(2)


def fin_de_plazo(publicado: date, dias: int, unidad: str) -> date:
    dia = publicado
    if unidad == "naturales":
        dia += timedelta(dias)
        while not habil(dia):
            dia += timedelta(1)
        return dia
    while dias:
        dia += timedelta(1)
        dias -= habil(dia)
    return dia


def plazo(texto: str, publicado: date, fuente: str) -> tuple[str, str]:
    """(frase del plazo, fecha límite estimada o ''). Solo estima si está claro."""
    plano = " ".join(texto.split())
    n = normalizar(plano)
    if m := re.search(r"fecha (?:de )?fin de presentacion de solicitudes: ?(\d{1,2})/(\d{1,2})/(\d{4})", n):
        return plano[m.start():m.end()], date(int(m[3]), int(m[2]), int(m[1])).isoformat()
    for d in re.finditer(rf"\b{_NUM}\)?,? (?:\(\w+\) )?dias (habiles|naturales)?", n):
        i = n.rfind("plazo", max(0, d.start() - 200), d.start())
        fin = re.search(r"[.;](?: |$)", n[d.end():])
        fin = min(d.end() + (fin.start() if fin else 300), d.end() + 300)
        pide = r"solicitud|instancia|presentacion|participar"
        # En párrafos muy largos la palabra queda lejos: se admite si el plazo cuenta desde una publicación
        cerca = re.search(pide, n[max(0, i - 200):fin])
        lejos = "publicacion" in n[d.end():fin] and re.search(pide, n[max(0, i - 1500):i])
        if i < 0 or not (cerca or lejos):
            continue
        if re.search(r"subsana|alegacion|reclamacion|recurso|exclui", n[max(0, i - 60):fin]):
            continue
        # Sin apellido, los días son hábiles (art. 30.2 de la Ley 39/2015)
        unidad = d[2] or "habiles"
        resto = n[d.end():fin]
        en_boe = "boletin oficial del estado" in resto or re.search(r"\bboe\b", resto)
        empieza_aqui = en_boe if fuente == "boe" else not en_boe and "publicacion" in resto and re.search(r"boletin|bocyl|\bdoe\b|boib|\bboc\b|\bbop\b", resto)
        if fuente == "sas":                       # cuenta desde que sale en su web, sin boletín
            # El pie de la firma electrónica puede partir la frase antes de llegar a «publicación»
            empieza_aqui = bool(re.search(r"publicacion|contados desde|a contar|a partir", resto))
            if firma := re.search(r"puede verificar la integridad|firmado por", resto):
                fin = d.end() + firma.start()
        limite = fin_de_plazo(publicado, numero(d[1]), unidad).isoformat() if empieza_aqui else ""
        return plano[i:fin], limite
    return "", ""


def bases_en(texto: str) -> str:
    m = re.search(r"[«\"]((?:Bolet|Diari|Butllet)[^»\"]{5,90})[»\"],? (?:n[úu]m(?:ero|\.)?|n\.?[ºo]) ?(\d+),? de (\d{1,2} de \w+(?: de \d{4})?)", texto)
    return f"{m[1]} n.º {m[2]}, de {m[3]}" if m else ""


def temario(texto: str) -> list[str]:
    plano = re.sub(r"\n(?!\s*(?:tema\s*)?\d{1,3}\s*[.:)\-–])", " ", texto, flags=re.I)
    n = normalizar(plano)
    m = re.search(r"\b(?:temario|temari|programa)\b(?=[^\n]{0,200}\n\s*(?:tema )?1\s*[.:)\-–])", n)
    if not m:
        return []
    temas = re.findall(r"^\s*(?:tema\s*)?(\d{1,3})\s*[.:)\-–]+\s*(.{8,1500})$", plano[m.start():], re.I | re.M)
    return elegir_temario([(int(num), " ".join(t.split())) for num, t in temas])


def elegir_temario(temas: list[tuple[int, str]]) -> list[str]:
    """Si la numeración vuelve a empezar, es el temario de otra plaza (o el tribunal):
    se queda con el bloque que más habla de informática."""
    bloques: list[list[tuple[int, str]]] = []
    for num, t in temas:
        t = re.split(r"\s(?=ANEXO\b|CATEGOR[ÍI]A:)", t)[0]
        if not bloques or num <= bloques[-1][-1][0]:
            bloques.append([])
        bloques[-1].append((num, t))
    bloques = [b for b in bloques if len(b) >= 5]
    if not bloques:
        return []
    tecnico = re.compile(r"informati|software|\bredes\b|bases? de datos|sistemas operativos|programacion|servidor|ciberseg|virtualiza")
    mejor = max(bloques, key=lambda b: sum(bool(tecnico.search(normalizar(t))) for _, t in b))
    return [f"{num}. {t}" for num, t in mejor]
