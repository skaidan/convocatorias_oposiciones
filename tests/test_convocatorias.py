"""Las muestras reproducen la estructura vista en los boletines del 30/12/2026.
Los anuncios marcados como INVENTADO son ficticios: ese día no hubo ninguno así."""
import functools
import http.server
import json
import threading
from datetime import date, datetime

import pytest

from convocatorias import extraccion as ex
from convocatorias.adaptadores import bocyl, boe, boja, bopv, castellon, cido, girona, html, huelva, laspalmas, opencms, rss, valencia
from convocatorias.cli import cargar_fuentes
from convocatorias.filtro import clasificar, normalizar, parece_empleo, tipo_anuncio
from convocatorias.historico import Historico
from convocatorias.informe import componer
from convocatorias.lugar import distancia, provincias
from convocatorias.modelos import Anuncio
from convocatorias.rastreo import analizar, rastrear
from convocatorias.red import Cliente, NoExiste, a_texto

DIA = date(2026, 12, 30)
FUENTES = {f["id"]: f for f in cargar_fuentes()}

SUMARIO = """<response><status><code>200</code><text>ok</text></status><data><sumario><diario numero="323">
<seccion codigo="2A" nombre="A"><departamento nombre="X"><epigrafe nombre="Nombramientos"><item>
<identificador>BOE-A-2026-1</identificador><titulo>No debe salir</titulo></item></epigrafe></departamento></seccion>
<seccion codigo="2B" nombre="II. B"><departamento codigo="9525" nombre="ADMINISTRACIÓN LOCAL"><epigrafe nombre="Personal funcionario y laboral">
<item><identificador>BOE-A-2026-27577</identificador><titulo>Resolución de 23 de diciembre de 2026, del Ayuntamiento de Cartagena (Murcia), referente a la convocatoria para proveer varias plazas.</titulo>
<url_html>https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-27577</url_html><url_xml>https://www.boe.es/diario_boe/xml.php?id=BOE-A-2026-27577</url_xml></item>
</epigrafe></departamento></seccion></diario></sumario></data></response>""".encode()


def documento(plazas):
    return f"""<?xml version="1.0"?><documento><analisis><notas><nota>Bases</nota></notas></analisis><texto>
<p>En el «Boletín Oficial de la Región de Murcia» número 295, de 23 de diciembre de 2026, se han publicado las bases que han de regir la convocatoria para proveer:</p>
{plazas}
<p>El plazo de presentación de solicitudes será de veinte días hábiles a contar desde el siguiente al de la publicación de esta resolución en el «Boletín Oficial del Estado».</p>
</texto></documento>""".encode()


SOCIAL = "<p>Ocho plazas de Educador/a Social, pertenecientes a la escala de Administración Especial, subescala Técnica, por el sistema de concurso-oposición, en turno libre.</p>"
# INVENTADO
INFORMATICO = "<p>Dos plazas de Técnico/a Auxiliar de Informática, pertenecientes a la escala de Administración Especial, por el sistema de concurso-oposición, en turno libre.</p>"


class ClienteFalso:
    def __init__(self, paginas):
        self.paginas = paginas

    def bytes(self, url, acepta=""):
        v = self.paginas.get(url)
        if v is None:
            raise NoExiste(url)
        if isinstance(v, Exception):
            raise v
        return v, ""

    def texto_documento(self, url):
        return a_texto(self.bytes(url)[0])


def test_boe_solo_lee_oposiciones():
    [a] = boe.analizar(SUMARIO, "boe", DIA)
    assert a.id == "BOE-A-2026-27577" and a.organismo == "ADMINISTRACIÓN LOCAL"


def test_bocyl():
    def fila(n, apartado):
        base = f"http://bocyl.jcyl.es/boletines/2026/12/30/xml/BOCYL-D-30122026-250-{n}.xml"
        return {"fecha_publicacion": "2026-12-30", "seccion": "I. COMUNIDAD DE CASTILLA Y LEÓN", "subseccion": "B. AUTORIDADES Y PERSONAL", "apartado": apartado,
                "organismo": "CONSEJERÍA DE EDUCACIÓN", "suborganismo": None, "titulo": f"ORDEN {n} por la que se convoca",
                "enlace_fichero_xml": base, "enlace_fichero_html": f"http://bocyl.jcyl.es/html/2026/12/30/html/BOCYL-D-30122026-250-{n}.do"}
    from urllib.parse import quote
    filtro = quote("fecha_publicacion=date'2026-12-30'")
    pagina = lambda *f: json.dumps({"total_count": 2, "results": f}).encode()
    c = ClienteFalso({bocyl.API.format(0, filtro): pagina(fila(12, "B.2. Oposiciones y Concursos")), bocyl.API.format(1, filtro): pagina(fila(30, None))})
    [a] = bocyl.leer(c, FUENTES["bocyl"], DIA)
    assert (a.id, a.organismo) == ("BOCYL-D-30122026-250-12", "CONSEJERÍA DE EDUCACIÓN")
    assert a.url == "https://bocyl.jcyl.es/html/2026/12/30/html/BOCYL-D-30122026-250-12.do"
    assert a.url_texto == "https://bocyl.jcyl.es/boletines/2026/12/30/xml/BOCYL-D-30122026-250-12.xml"
    x = '<?xml version="1.0" encoding="UTF-8"?><disposicion><contenido><titulo>T</titulo><texto><p class="parrafo">Una plaza de Informático.</p><p>Diez días.</p></texto></contenido></disposicion>'
    assert "Una plaza de Informático.\nDiez días." in a_texto(x.encode(), "text/xml")


def test_bop_cordoba():
    h = """<h1>VIII - OTRAS ENTIDADES</h1><ul><li><h2>IMDEEC</h2><ul><li>
    <p>Convocatoria para la provisión en propiedad de 1 plaza de Técnico/a de Gestión A2</p>
    <p><a href="/visor-pdf/30-12-2026/BOP-A-2026-4576.pdf">PDF</a></p></li></ul></li></ul>""".encode()
    [a] = html.analizar(h, FUENTES["bop-cordoba"], DIA, "https://bop.dipucordoba.es/dia/30-12-2026")
    assert (a.id, a.organismo) == ("BOP-A-2026-4576", "IMDEEC")
    assert a.titulo.startswith("Convocatoria para la provisión")


def test_rss_filtra_por_dia_y_avisa_si_no_hay_fecha():
    r = b"""<rss><channel><item><title>A</title><link>http://x/1</link><pubDate>Wed, 30 Dec 2026 00:00:00 +0000</pubDate></item>
    <item><title>B</title><link>http://x/2</link><pubDate>Tue, 29 Dec 2026 00:00:00 +0000</pubDate></item></channel></rss>"""
    assert [a.titulo for a in rss.analizar(r, {"id": "x"}, DIA)] == ["A"]
    with pytest.raises(ValueError):
        rss.analizar(b"<rss><channel><item><title>A</title></item></channel></rss>", {"id": "x"}, DIA)


@pytest.mark.parametrize("titulo", [
    "Convocatoria de una plaza de Informático/a", "Bases para 1 plaza de Programador",
    "Cuerpo de Gestión de Sistemas e Informática de la Administración del Estado",
    "Cuerpo Superior de Sistemas y Tecnologías de la Información",
    "Convocatòria d'una plaça de tècnic/a informàtic/a", "Bolsa de Técnico Auxiliar de Informática",
    "Una plaza de Ingeniero/a TIC", "Praza de técnico/a de informática", "Plaza de Analista de Sistemas",
])
def test_detecta_informatica(titulo):
    assert clasificar(titulo)[0] == "alta"


@pytest.mark.parametrize("titulo,texto", [
    ("Plaza de Trabajador Social", "La solicitud se presentará por medios informáticos."),
    ("Plaza de Auxiliar Administrativo", "Requisitos.\nANEXO I\nTEMARIO\nTema 1. La Constitución.\nTema 2. Técnico en informática."),
    ("Una plaza de Conserje", "El técnico presentará la instancia mediante la aplicación informática municipal."),
    ("1 plaza de Arquitecto Superior", ""),
])
def test_descarta_menciones(titulo, texto):
    assert clasificar(titulo, texto) is None


def test_titulacion_en_un_puesto_generico_va_a_revisar():
    r = clasificar("Plaza de Técnico Medio", "Requisitos: estar en posesión del título de Ingeniero Técnico en Informática.")
    assert r[0] == "revisar"


def test_normalizar_conserva_longitud():
    t = "Ñandú İstanbul ßeta Tècnic/a «ﬁn» 1º"
    assert len(normalizar(t)) == len(t)


def test_plazos():
    # 20 hábiles desde el 31/12: se saltan fines de semana, 1 y 6 de enero
    assert ex.fin_de_plazo(DIA, 20, "habiles") == date(2027, 1, 29)
    assert ex.fin_de_plazo(date(2026, 12, 28), 5, "naturales") == date(2027, 1, 4)   # 2 de enero es sábado
    assert ex.pascua(2026) == date(2026, 4, 5) and ex.pascua(2027) == date(2027, 3, 28)
    frase = "El plazo de presentación de instancias será de veinte días hábiles desde la publicación del extracto en el Boletín Oficial del Estado."
    assert ex.plazo(frase, DIA, "bop-cordoba")[1] == ""     # aún no ha empezado
    assert ex.plazo(frase, DIA, "boe")[1] == "2027-01-29"


def test_temario_y_requisitos():
    t = "Requisitos\nc) Estar en posesión del título de Técnico Superior en\nAdministración de Sistemas Informáticos.\nANEXO II\nTEMARIO\n" + \
        "\n".join(f"Tema {i}. Contenido del tema número {i}\nque sigue en otra línea." for i in range(1, 7))
    assert len(ex.temario(t)) == 6 and ex.temario(t)[0] == "1. Contenido del tema número 1 que sigue en otra línea."
    assert "Técnico Superior" in ex.requisitos(t)[0]


def paginas(plazas):
    return {boe.URL.format(DIA): SUMARIO, "https://www.boe.es/diario_boe/xml.php?id=BOE-A-2026-27577": documento(plazas)}


def test_flujo_completo_y_solo_novedades(tmp_path):
    ruta = tmp_path / "h.json"
    h = Historico(ruta)
    r = rastrear(ClienteFalso(paginas(SOCIAL + INFORMATICO)), FUENTES["boe"], h, DIA)
    [c] = r.nuevas
    assert [(p.numero, p.descripcion) for p in c.plazas] == [(2, "Técnico/a Auxiliar de Informática")]
    assert c.turnos == ["libre"] and c.sistema == "concurso-oposición" and c.fin_plazo_estimado == "2027-01-29"
    assert c.bases_en == "Boletín Oficial de la Región de Murcia n.º 295, de 23 de diciembre de 2026"
    h.guardar()
    md = componer([r], [{"nombre": "BOP X"}], datetime(2026, 12, 30, 9))
    assert "1 anuncios nuevos" in md and "2 × Técnico/a Auxiliar" in md and "BOP X" in md
    # Segunda ejecución, al día siguiente: ya no es novedad
    r2 = rastrear(ClienteFalso(paginas(SOCIAL + INFORMATICO)), FUENTES["boe"], Historico(ruta), date(2026, 12, 31))
    assert r2.nuevas == []


def test_anuncio_sin_informatica_no_sale(tmp_path):
    assert rastrear(ClienteFalso(paginas(SOCIAL)), FUENTES["boe"], Historico(tmp_path / "h"), DIA).nuevas == []


def test_recupera_dias_tras_un_fallo(tmp_path):
    h = Historico(tmp_path / "h.json")
    caido = ClienteFalso({boe.URL.format(d): OSError("caído") for d in (date(2026, 12, 29), DIA)})
    assert rastrear(caido, FUENTES["boe"], h, DIA).errores
    # Cuatro días después sigue empezando por el día que faltaba
    assert h.dias_a_leer("boe", date(2027, 1, 3))[0] == date(2026, 12, 29)


def test_repasar_un_dia_pasado_no_retrocede(tmp_path):
    h = Historico(tmp_path / "h.json")
    h.leido_hasta["boe"] = "2027-01-05"
    rastrear(ClienteFalso(paginas(SOCIAL)), FUENTES["boe"], h, DIA)
    assert h.leido_hasta["boe"] == "2027-01-05"


def test_documento_ilegible_se_reintenta(tmp_path):
    h, p = Historico(tmp_path / "h.json"), paginas(INFORMATICO)
    p["https://www.boe.es/diario_boe/xml.php?id=BOE-A-2026-27577"] = OSError("corte")
    assert rastrear(ClienteFalso(p), FUENTES["boe"], h, DIA).errores
    assert h.leido_hasta["boe"] == "2026-12-29"
    assert len(rastrear(ClienteFalso(paginas(INFORMATICO)), FUENTES["boe"], h, date(2026, 12, 31)).nuevas) == 1


def test_catalogo():
    f = list(FUENTES.values())
    assert len(f) == 70          # 63 boletines, dos recopiladores, tres webs municipales, una fundación y el SAS
    assert [sum(x["ambito"] == a for x in f) for a in ("estatal", "autonomico", "provincial")] == [1, 19, 43]


# --- Anuncios reales del BOE (fragmentos) -----------------------------------------------
REALES = [
    ("BOE-A-2026-689", "Resolución de 11 de diciembre de 2025, del Ayuntamiento de San Javier (Murcia), referente a la convocatoria para proveer varias plazas.",
     "Turno libre: Técnico Auxiliar de Informática 2 plazas. Técnico de Gestión 2 plazas. Oficial 2 plazas. Promoción interna: Técnico de Gestión 2 plazas.\n"
     "Dos plazas de Técnico Auxiliar de Informática, pertenecientes a la escala de Administración Especial, subescala Técnica y clase Auxiliar, por el sistema de oposición, en turno libre.\n"
     "Dos plazas de Oficial de la plantilla de personal laboral fijo, por el sistema de oposición, en turno libre.", 2, "oposición"),
    ("BOE-A-2025-22895", "Resolución de 4 de noviembre de 2025, del Ayuntamiento de Jaca (Huesca), referente a la convocatoria para proveer una plaza.",
     "Una plaza de Técnico Auxiliar de Informática, perteneciente a la escala de Administración Especial, subescala Técnica y clase Auxiliar, por el sistema de concurso-oposición, en turno libre.", 1, "concurso-oposición"),
    ("BOE-A-2025-20821", "Resolución de 7 de octubre de 2025, del Ayuntamiento de Puertollano (Ciudad Real), referente a la convocatoria para proveer varias plazas.",
     "Turno libre: Ingeniero Técnico de Obras Públicas 1 plaza. Técnico Auxiliar de Informática 1 plaza.\n"
     "Una plaza de Técnico Auxiliar de Informática, perteneciente a la escala de Administración Especial, subescala Técnica, por el sistema de oposición, en turno libre.", 1, "oposición"),
]


@pytest.mark.parametrize("id_,titulo,texto,num,sistema", REALES)
def test_anuncios_reales(id_, titulo, texto, num, sistema):
    c = analizar(Anuncio("boe", id_, titulo, DIA, "u"), texto)
    assert c.confianza == "alta" and c.tipo == "convocatoria"
    assert [(p.numero, p.descripcion) for p in c.plazas] == [(num, "Técnico Auxiliar de Informática")]
    assert c.turnos == ["libre"] and c.sistema == sistema


@pytest.mark.parametrize("titulo", [
    "RESOLUCIÓN de la Consejería de Movilidad, Transformación Digital e Inteligencia Artificial, por la que se convoca una plaza de Conductor",
    "Resolución del Ministerio para la Transformación Digital y de la Función Pública, por la que se convoca proceso selectivo en el Cuerpo de Astrónomos",
    "Bases de la convocatoria de la Empresa Provincial de Informática para una plaza de Conserje",
])
def test_el_nombre_del_organismo_no_cuenta(titulo):
    assert clasificar(titulo) is None


@pytest.mark.parametrize("titulo,tipo", [
    ("Aprobación de la Oferta de Empleo Público del año 2026", "oferta"),
    ("Aprobación del resto de la Oferta de Empleo Pública correspondiente al ejercicio 2026", "oferta"),
    ("RESOLUCIÓN de 29 de diciembre, de la Presidencia, por la que se publica la oferta pública de empleo de la entidad para el año 2026.", "oferta"),
    ("Resolución de la Universidad de Granada, por la que se publica la Oferta de Empleo Público del Personal Técnico", "oferta"),
    ("MODIFICACIÓN DE LA OFERTA DE EMPLEO PÚBLICO 2026.", "oferta"),
    ("Bases de una plaza de Informático, correspondiente a la Oferta de Empleo Público 2025", "convocatoria"),
    ("Resolución por la que se aprueba el programa de temas exigibles para el acceso al Cuerpo Superior", "temario"),
    ("Orden por la que se declara desierta la convocatoria para la provisión, por libre designación, del puesto", "tramite"),
    ("Bases del proceso selectivo de una bolsa de trabajo temporal de Delineante", "bolsa"),
    ("Orden por la que se convoca proceso selectivo para ingreso, por el sistema general de acceso libre", "convocatoria"),
])
def test_tipos_con_titulos_reales(titulo, tipo):
    assert tipo_anuncio(titulo) == tipo


# --- Fallos vistos en la primera ejecución real (31/12/2026) ------------------------------
def test_presupuesto_no_es_puesto():
    assert not parece_empleo("Aprobación definitiva del Presupuesto General para el ejercicio 2027")
    assert parece_empleo("Provisión de un puesto de trabajo") and parece_empleo("Convocatoria de 1 plaza de Conserje")


def test_adjetivo_suelto_en_el_texto():
    base = "Se convoca proceso selectivo para el ingreso. Acceso a ficheros y registros informáticos, y otros."
    assert clasificar("Cuerpo Superior de Vigilancia Aduanera", base) is None
    assert clasificar("Provisión de varias plazas", "Se convoca una plaza de informático.")[0] == "alta"


def test_programador_del_tribunal_de_cuentas():
    texto = ("Convocar pruebas selectivas, por el sistema de concurso-oposición y por el turno de promoción interna, para cubrir una plaza de personal "
             "laboral fijo de la categoría profesional de Titulado/a Medio/a de Gestión y Servicios Comunes, correspondiente al puesto de trabajo de "
             "Programador/a, encuadrado en el subgrupo profesional 2.2.")
    c = analizar(Anuncio("boe", "BOE-A-2026-27573", "Resolución por la que se convocan pruebas selectivas", DIA, "u"), texto)
    assert c.confianza == "alta" and c.plazas[0].numero == 1 and c.turnos == ["promoción interna"]


def test_canarias_recompone_el_enlace():
    r = b"""<rss><channel><item><title>A</title><link>https://www.gobiernodecanarias.org/boc/2026/261/011.html</link>
    <pubDate>Wed, 30 Dec 2026 00:00:00 +0100</pubDate><guid isPermaLink="false">BOC-A-2026-261-4638</guid></item></channel></rss>"""
    [a] = rss.analizar(r, FUENTES["boc-canarias"], DIA)
    assert a.url_texto == "https://www.gobiernodecanarias.org/boc/2026/261/4638.html"


# --- Extremadura, Baleares, Ávila y Soria (estructura vista el 31/12/2026) -----------------
def test_doe():
    h = """<table><tr><td>Miércoles, 30 de diciembre de 2026</td></tr></table><p>III. OTRAS RESOLUCIONES</p><p>SERVICIO EXTREMEÑO DE SALUD</p>
    <p><b>Pruebas selectivas.-</b> Resolución por la que se convoca una plaza.
    <a href="/pdfs/doe/2026/2490o/26063355.pdf"><img alt="PDF"></a><a href="../otrosFormatos/html.php?xml=2026063355&amp;anio=2026&amp;doe=2490o"><img></a></p>""".encode()
    url = FUENTES["doe"]["url"].format(d=DIA)
    [a] = html.analizar(h, FUENTES["doe"], DIA, url)
    assert (a.id, a.organismo) == ("2026063355", "SERVICIO EXTREMEÑO DE SALUD")
    assert a.titulo == "Pruebas selectivas.- Resolución por la que se convoca una plaza."
    assert a.url == "https://doe.juntaex.es/otrosFormatos/html.php?xml=2026063355&anio=2026&doe=2490o"
    assert html.analizar(h, FUENTES["doe"], date(2026, 12, 29), url) == []


def test_boib_sigue_del_rss_a_la_seccion_ii():
    base, martes = "https://www.caib.es/eboibfront/es/2026/12380", date(2026, 12, 29)
    indice = f"<rss><channel><item><title>BOIB</title><link>{base}</link><pubDate>Tue, 29 Dec 2026 07:30:00 GMT</pubDate></item></channel></rss>"
    portada = """<a href="/eboibfront/es/2026/12380/seccion-ii-autoridades-y-personal/473">II</a>
    <a href="/eboibfront/es/2026/12380/seccion-iii-otras-disposiciones/472">III</a>"""
    seccion = f"""<h2>Sección II. Autoridades y personal</h2><h3>AYUNTAMIENTO DE INCA</h3><p>Convocatoria de una plaza</p>
    <p>Número de registro 13322 - Páginas 1-2</p><a href="/eboibfront/pdf/es/2026/166/1236523">PDF</a>
    <a href="{base}/724002/convocatoria-y-las-bases">HTML</a><a href="{base}/724002/convocatoria-y-las-bases/xml">XML</a>
    <h3>AYUNTAMIENTO DE CAMPOS</h3><p>Bolsa de trabajo</p><p>Número de edicto 1 - Página 3</p>
    <a href="https://www.caib.es/eboibfront/eli/es-ib-01070131/pre/2026/12/29/(1)/dof/spa/pdf">PDF</a>
    <a href="https://www.caib.es/eboibfront/eli/es-ib-01070131/pre/2026/12/29/(1)/dof/spa/html">HTML</a>"""
    cliente = ClienteFalso({FUENTES["boib"]["indice_rss"]: indice.encode(), base: portada.encode(),
                            base + "/seccion-ii-autoridades-y-personal/473": seccion.encode()})
    a, b = html.leer(cliente, FUENTES["boib"], martes)
    assert (a.titulo, a.organismo, a.url) == ("Convocatoria de una plaza", "AYUNTAMIENTO DE INCA", base + "/724002/convocatoria-y-las-bases")
    assert b.titulo == "Bolsa de trabajo" and b.url.endswith("/html")
    assert html.leer(cliente, FUENTES["boib"], DIA) == []


def test_avila():
    r = """<rss><channel><item><title>AYUNTAMIENTO DE NAVA DE AREVALO - 2762/26</title><description>CONVOCATORIA PARA LA PLAZA DE OPERARIO</description>
    <link>https://www.diputacionavila.es/bops/2026/30-12-2026/30-12-2026_276226.pdf</link></item></channel></rss>""".encode()
    [a] = rss.analizar(r, FUENTES["bop-avila"], DIA)
    assert (a.titulo, a.organismo) == ("CONVOCATORIA PARA LA PLAZA DE OPERARIO", "AYUNTAMIENTO DE NAVA DE AREVALO")
    assert rss.analizar(r, FUENTES["bop-avila"], date(2026, 12, 31)) == []


def test_soria():
    dia = "http://bop.dipsoria.es/index.php/mod.boloficial/mem.listadodia/fecha.30-12-2026"
    detalle = "http://bop.dipsoria.es/index.php/mod.boloficial/mem.detalle/id.56399/relcategoria.210"
    doc = "http://bop.dipsoria.es/index.php/mod.documentos/mem.descargar/fichero.documentos_%s%%232E%%23pdf"
    listado = '<a href="/index.php/mod.formularios/mem.detalle/id.4">Contacto</a><a href="/index.php/mod.menus/mem.detalle/idmenu.147">Último</a><h3><a href="/index.php/mod.boloficial/mem.detalle/id.56399/relcategoria.210">BOP 148</a></h3>'
    sumario = f"""<h2>BOP 148</h2><p>Miércoles, 30 de diciembre de 2026</p><a href="{doc % 'BOPSoria_148_ea8f2ae2'}">Completo</a>
    <p>II. ADMINISTRACIÓN LOCAL</p><p>- AYUNTAMIENTOS</p><p>- BOROBIA</p><p>- Ordenanza agua</p><a href="{doc % '2614_fb445f48'}">x</a>
    <p>- Bolsa de empleo</p><a href="{doc % '2627b_899e8ee0'}">x</a>"""
    a, b = html.leer(ClienteFalso({dia: listado.encode(), detalle: sumario.encode()}), FUENTES["bop-soria"], DIA)
    assert (a.id, a.titulo, a.organismo) == ("2026-2614", "Ordenanza agua", "BOROBIA")
    assert (b.id, b.titulo, b.organismo) == ("2026-2627b", "Bolsa de empleo", "BOROBIA")


@pytest.mark.parametrize("titulo,empleo", [
    ("APROBACIÓN DEFINITIVA DEL PRESUPUESTO GENERAL DEL EJERCICIO 2027, ASÍ COMO LA PLANTILLA DE PERSONAL", False),
    ("Fomento del empleo. Subvenciones.- Resolución por la que se aprueba la convocatoria", False),
    ("CONSTITUCIÓN DE BOLSA DE EMPLEO DE LA CATEGORÍA DE TÉCNICO MEDIO DE RIESGOS LABORALES", True),
    ("Aprobación de la Oferta de Empleo Público 2026", True),
    ("CONVOCATORIA TÉCNICO/A DE TRANSFORMACIÓN DIGITAL", True),
])
def test_que_anuncios_se_abren(titulo, empleo):
    assert parece_empleo(titulo) is empleo


def test_transformacion_digital_alcoy():
    assert clasificar("CONVOCATORIA TÉCNICO/A DE TRANSFORMACIÓN DIGITAL")[0] == "alta"


# --- Defectos vistos con las bases reales de Oviedo y Valladolid ----------------------------
def test_temario_no_arrastra_tribunal_ni_otra_categoria():
    otra = "\n".join(f"{i}. Mantenimiento de instalaciones de fontanería número {i}." for i in range(1, 9))
    tic = "\n".join(f"{i}. Administración de redes y bases de datos, parte {i}." for i in range(1, 7))
    tribunal = "\n".join(f"{i}.º Don Nombre Apellido Apellido." for i in range(1, 5))
    temas = ex.temario(f"ANEXO II\nTemario\n{otra} CATEGORÍA: TITULADO SUPERIOR TIC\n{tic} ANEXO V Comisión Calificadora\n{tribunal}")
    assert len(temas) == 6 and all("redes" in t for t in temas)
    assert "ANEXO" not in temas[-1] and not any("Don" in t for t in temas)


def test_plazo_en_medio_de_un_texto_largo():
    t = ("El cumplimiento se referirá al último día del plazo de presentación de solicitudes y mantenerse hasta la firma. 4. Solicitudes. "
         "Quienes deseen participar lo solicitarán mediante instancia. El plazo de presentación será de veinte días naturales, a partir del "
         "siguiente al de la publicación en el «Boletín Oficial del Estado». Los excluidos dispondrán de un plazo de diez días hábiles para subsanar.")
    frase, fin = ex.plazo(t, date(2026, 12, 29), "boe")
    assert frase.startswith("plazo de presentación será de veinte días naturales") and fin == "2027-01-18"
    assert ex.plazo("Dispondrán de un plazo de diez días hábiles para presentar solicitud de subsanación.", DIA, "boe") == ("", "")


def test_plazo_bocyl():
    t = "Dirigirán sus solicitudes dentro del plazo de veinte días hábiles, contados a partir del siguiente al de la publicación en el BOCYL de la presente."
    assert ex.plazo(t, DIA, "bocyl")[1] == "2027-01-29"


def test_plazo_oviedo_real():
    t = ("4.1 Quienes deseen tomar parte en estas pruebas selectivas, deberán solicitarlo mediante instancia, según modelo que figura como ANEXO I de esta convocatoria, "
         "que se presentará a través del tramitador electrónico de la Universidad de Oviedo, directamente, o con el apoyo de las Oficinas de asistencia en materia de registro, "
         "cuyas sedes se encuentran ubicadas en la Plaza de Riego, n.º 4, Oviedo, en el Servicio Administrativo del Campus de Mieres, en el Servicio Administrativo del Campus de Gijón, "
         "o en la forma establecida en el artículo 16 de la Ley 39/2015, de 1 de octubre, del Procedimiento Administrativo Común de las Administraciones Públicas, en el plazo de veinte "
         "días naturales contados a partir del siguiente al de la fecha de la publicación de esta convocatoria en el «Boletín Oficial del Estado», y se dirigirán al Sr. Rector.\n"
         "5.1 Los aspirantes excluidos dispondrán de un plazo de diez días hábiles contados a partir del siguiente al de la publicación de la resolución para subsanar el defecto.")
    assert ex.plazo(t, date(2026, 12, 29), "boe")[1] == "2027-01-18"


# --- BOJA, CIDO y webs con JavaScript --------------------------------------------------------
def test_boja_lee_tambien_los_extraordinarios():
    b = "https://www.juntadeandalucia.es/eboja/"
    calendario = """<table><caption>noviembre</caption><tr><td><a href="/eboja/2026/200/index.html">30</a></td></tr></table>
    <table><caption>diciembre</caption><tr><td><a href="/eboja/20261230.html">30</a></td><td><a href="/eboja/2026/251/index.html">31</a></td></tr></table>"""
    lista = '<a href="2026/250/">Boletín número 250</a><a href="2026/525/">Extraordinario 25</a><a href="/eboja/2026.html">2026</a>'
    def seccion(n, d):
        return f"""<h1>Boletín número {n}</h1><h2>2.2. Oposiciones, concursos y otras convocatorias</h2><p>Universidades</p>
        <div><p>Resolución {d} por la que se convoca una plaza.</p><a href="BOJA26-{n}-1.pdf">PDF</a><a href="/boja/2026/{n}/{d}">Otros formatos</a></div>""".encode()
    portada = b"""<h2>1. Disposiciones generales</h2><p>Consejeria</p><p>Orden de ayudas</p><a href="/boja/2026/250/1">Otros</a><a href="s52">2.1</a><a href="s53">2.2</a>"""
    c = ClienteFalso({b + "2026.html": calendario.encode(), b + "20261230.html": lista.encode(), b + "2026/250/": portada, b + "2026/250/s53": seccion(250, 7),
                      b + "2026/525/": seccion(525, 1), b + "2026/251/index.html": portada, b + "2026/251/s53": seccion(251, 30)})
    x, y = boja.leer(c, FUENTES["boja"], DIA)
    assert [x.id, y.id] == ["2026/250/7", "2026/525/1"] and x.organismo == "Universidades"
    assert x.titulo == "Resolución 7 por la que se convoca una plaza." and x.url == "https://www.juntadeandalucia.es/boja/2026/250/7"
    assert [a.id for a in boja.leer(c, FUENTES["boja"], date(2026, 12, 31))] == ["2026/251/30"]
    assert boja.leer(c, FUENTES["boja"], date(2026, 12, 27)) == []


def test_cido(tmp_path):
    """Con los campos de una respuesta real (31/12/2026)."""
    fila = {"type": "oposicions", "id": "123", "attributes": {
        "titol": "2 places de Tècnic/a auxiliar d'informàtica", "institucioDesenvolupat": "Ajuntament de Reus", "maxDataPublicacioDocument": "2026-12-30",
        "borsaTreball": False, "dataFinalitzacio": "2027-01-20", "titulacioRequerida": "CFGS informàtica", "altresRequisits": None, "numPlaces": 2,
        "grupTitulacio": "C1 - Batxillerat", "idEstat": 2, "estat": "Pendent de termini", "observacionsTermini": "20 dies hàbils", "sistemaSeleccio": "Concurs oposició", "urlCido": "https://cido.diba.cat/oposicions/123"}}
    posterior = {"id": "1", "attributes": {"titol": "Informàtic/a", "maxDataPublicacioDocument": "2026-12-31"}}
    c = ClienteFalso({cido.URL.format("2026-12-30"): json.dumps({"data": [fila, posterior]}).encode(), cido.URL.format("2026-12-29"): b'{"data": []}'})
    h = Historico(tmp_path / "h")
    [r] = rastrear(c, FUENTES["cido"], h, DIA).nuevas
    assert r.plazo == "Pendent de termini. 20 dies hàbils" and r.tipo == "convocatoria"
    for estado, tipo in ((3, "convocatoria"), (4, "tramite")):       # abre el plazo y luego se cierra: avisa las dos veces
        fila["attributes"].update(idEstat=estado, maxDataPublicacioDocument="2026-12-31")
        c.paginas[cido.URL.format("2026-12-31")] = json.dumps({"data": [fila]}).encode()
        [n] = rastrear(c, FUENTES["cido"], h, date(2026, 12, 31)).nuevas
        assert n.tipo == tipo and bool(n.fin_plazo_estimado) == (estado == 3)
    assert (r.confianza, r.organismo, r.grupo, r.fin_plazo_estimado) == ("alta", "Ajuntament de Reus", "C1", "2027-01-20")
    assert r.sistema == "concurso-oposición" and r.requisitos == ["CFGS informàtica"]
    assert [(p.numero, p.descripcion) for p in r.plazas] == [(2, "Tècnic/a auxiliar d'informàtica")]
    for mala in ('{"otro": 1}', '{"titol": "x", "maxDataPublicacioDocument": null}'):     # formato nuevo; filtro ignorado
        with pytest.raises(ValueError):
            cido.analizar(('{"data": [{"id": "1", "attributes": %s}]}' % mala).encode(), "cido", DIA)


DOGV = """<h3>II. AUTORIDADES Y PERSONAL</h3>
<div><a href="https://dogv.gva.es/es/resultat-dogv?signatura=2026/38863"><h4>A) OFERTAS DE EMPLEO PÚBLICO, OPOSICIONES Y CONCURSOS</h4><h5>Ayuntamiento de Castellón</h5><span>ANUNCIO de las bases de una plaza de informática.</span></a>
<a href="https://dogv.gva.es/es/resultat-dogv?signatura=2026/38863">2026/38863</a><a href="https://dogv.gva.es/datos/2026/12/%s/pdf/2026_38863_es.pdf"><i></i></a></div>
<div><a href="https://dogv.gva.es/es/resultat-dogv?signatura=2026/1"><h4>B) NOMBRAMIENTOS Y CESES</h4><h5>Presidencia</h5><span>RESOLUCIÓN de nombramiento de personal eventual.</span></a>
<a href="https://dogv.gva.es/datos/2026/12/%s/pdf/2026_1_es.pdf"></a></div>"""


def test_dogv_sumario():
    [a] = html.analizar((DOGV % (30, 30)).encode(), FUENTES["dogv"], DIA, "https://dogv.gva.es/es/inici")
    assert (a.id, a.organismo, a.titulo) == ("2026_38863", "Ayuntamiento de Castellón", "ANUNCIO de las bases de una plaza de informática.")


def test_alicante_sumario():
    h = """<h4>III. ADMINISTRACIÓN LOCAL</h4><h5>AYUNTAMIENTO ALCOY</h5><table><tr><td>9177</td><td>
    <a href="https://www.dip-alicante.es/bop2/pdftotal/2026/12/31_249/2026_009177.pdf">CONVOCATORIA TÉCNICO/A DE TRANSFORMACIÓN DIGITAL</a></td></tr></table>
    <a href="https://www.dip-alicante.es/bop2/pdftotal/2026/12/31_249/bop.pdf">Nº 249</a>""".encode()
    [a] = html.analizar(h, FUENTES["bop-alicante"], date(2026, 12, 31), "https://sede.diputacionalicante.es/consultas-bop/")
    assert (a.id, a.organismo, a.titulo) == ("2026_009177", "AYUNTAMIENTO ALCOY", "CONVOCATORIA TÉCNICO/A DE TRANSFORMACIÓN DIGITAL")


@pytest.fixture
def web_js(tmp_path):
    """Webs de pega: una con el sumario en un marco y calendario; otra con campo de fecha."""
    (tmp_path / "dogv.html").write_text('<iframe src="marco.html"></iframe>', "utf-8")
    marco = "<div id=c></div><div aria-label='29-12-2026' onclick='pon(29)'>29</div><div aria-label='30-12-2026' onclick='pon(30)'>30</div><script>const t=" \
        + json.dumps(DOGV.replace("%s", "@@")) + ";function pon(d){setTimeout(()=>{document.getElementById('c').innerHTML=t.replaceAll('@@',d)},300)};pon(30)</script>"
    (tmp_path / "marco.html").write_text("<meta charset=utf-8>" + marco, "utf-8")
    (tmp_path / "alicante.html").write_text("""<meta charset=utf-8><input type=date onchange="document.getElementById('c').innerHTML=
      '<h5>AYTO</h5><a href=/pdftotal/'+this.value.replaceAll('-','/')+'_1/2026_000001.pdf>Bolsa de empleo</a>'"><div id=c></div>""", "utf-8")
    (tmp_path / "huelva.html").write_text('<iframe src="huelva2.html"></iframe>', "utf-8")
    (tmp_path / "huelva2.html").write_text(HUELVA, "utf-8")
    (tmp_path / "valencia.html").write_text(VALENCIA, "utf-8")
    manejador = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp_path))
    servidor = http.server.ThreadingHTTPServer(("127.0.0.1", 0), manejador)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    cliente = Cliente(pausa=0)
    try:
        cliente.navegador._abrir()
    except Exception as e:
        pytest.skip(f"sin navegador: {e}")
    yield cliente, f"http://127.0.0.1:{servidor.server_port}/"
    cliente.cerrar()
    servidor.shutdown()


def test_navegador(web_js):
    cliente, base = web_js
    dogv = {**FUENTES["dogv"], "url": base + "dogv.html"}
    assert len(html.leer(cliente, dogv, DIA)) == 1                    # el último, sin tocar nada
    [ayer] = html.leer(cliente, dogv, date(2026, 12, 29))             # pulsando el día en el calendario
    assert "/12/29/" in ayer.url
    alicante = {**FUENTES["bop-alicante"], "url": base + "alicante.html"}
    assert html.leer(cliente, alicante, date(2026, 12, 29))[0].titulo == "Bolsa de empleo"


def test_boa():
    h = """<h1>Boletín Oficial de Aragón</h1><a href="https://docreader.readspeaker.com/?url=x%26MLKOB%3D1481481180202%26type%3Dpdf">Escuchar</a>
    <h2>II. Autoridades y Personal</h2><h3>b) Oposiciones y concursos</h3><h3></h3><h4>DEPARTAMENTO DE SANIDAD</h4>
    <h5>RESOLUCIÓN de un puesto de Jefatura de Grupo de Informática.</h5><a href="/cgi-bin/EBOA/BRSCGI?CMD=VERDOC&BASE=BOLE&DOCS=1-29&DOCR=9&SEC=BUSQUEDA_FECHA&PUBL-C=&PUBL=20261230&@PUBL-E=">Ver</a>
    <a href="https://docreader.readspeaker.com/?url=x%26MLKOB%3D1481499360505%26type%3Dpdf">Escuchar</a>
    <a href="BRSCGI?CMD=VEROBJ&MLKOB=1481500370505">Firma</a>
    <h2>III. Otras Disposiciones</h2><h4>COMARCA</h4><h5>ORDEN</h5><a href="/cgi-bin/EBOA/BRSCGI?CMD=VERDOC&BASE=BOLE&DOCS=1-29&DOCR=17&SEC=BUSQUEDA_FECHA&PUBL-C=&PUBL=20261230&@PUBL-E=">Ver</a><a href="BRSCGI?CMD=VEROBJ&MLKOB=2&type=pdf">PDF</a>""".encode()
    [a] = html.analizar(h, FUENTES["boa"], DIA, "https://www.boa.aragon.es/cgi-bin/EBOA/BRSCGI?CMD=VERLST")
    assert (a.id, a.organismo, a.titulo) == ("20261230-9", "DEPARTAMENTO DE SANIDAD", "RESOLUCIÓN de un puesto de Jefatura de Grupo de Informática.")
    assert "CMD=VERDOC" in a.url and "DOCR=9&" in a.url


def test_docm():
    h = """<h3>II.- AUTORIDADES Y PERSONAL</h3>OPOSICIONES<h4>Servicio de Salud</h4><p><a href="./descargarArchivo.do?ruta=2026/12/30/pdf/2026_9241.pdf&tipo=rutaDocm">
    Concurso de Traslados. Resolución de 22/12/2026</a>, de la Secretaría General. [NID 2026/9241]</p><p>44802</p>
    <a href="./descargarArchivo.do?ruta=2026/12/30/pdf/2026_9241.pdf&tipo=rutaDocm">pdf</a>""".encode()
    url = "https://docm.jccm.es/docm/cambiarBoletin.do?fecha=20261230"
    [a] = html.analizar(h, FUENTES["docm"], DIA, url)
    assert (a.id, a.organismo) == ("2026_9241", "Servicio de Salud")
    assert a.titulo == "Concurso de Traslados. Resolución de 22/12/2026, de la Secretaría General."
    assert html.analizar(h, FUENTES["docm"], date(2026, 12, 29), url) == []


def test_html_con_navegador_espera_a_la_fecha():
    f = {"documento": r"/(?P<id>\d+)\.pdf", "fecha_en_pagina": True}
    enlace = '<a href="/1.pdf">'
    assert html._listo(f, DIA).search("Miércoles 30 de diciembre de 2026" + enlace) and not html._listo(f, DIA).search(enlace)


def test_borm():
    f, h = FUENTES["borm"], """<rss version="2.0"><channel><title>Boletín</title><pubDate>Thu, 31 Dec 2026 00:00:00 +0100</pubDate><item>
    <title><![CDATA[6673 Bases de una plaza (libre). (38 página/s - 744.78KB)]]></title><link><![CDATA[https://www.borm.es/services/anuncio/847357/pdf]]></link>
    <description><![CDATA[La Unión]]></description><pubDate><![CDATA[Thu, 31 Dec 2026 00:00:00 +0100]]></pubDate>
    <guid isPermaLink="true"><![CDATA[https://www.borm.es/services/anuncio/847357/pdf]]></guid><category><![CDATA[IV. Administración Local]]></category></item></channel></rss>""".encode()
    [a] = rss.analizar(h, f, date(2026, 12, 31))
    assert (a.titulo, a.organismo, a.seccion) == ("Bases de una plaza (libre).", "La Unión", "IV. Administración Local")


def test_avisa_de_lo_que_no_pudo_leer(tmp_path):
    f, historico = FUENTES["borm"], Historico(tmp_path / "h.json")
    c = ClienteFalso({f["url"]: b"<rss><channel></channel></rss>"})
    assert "solo ofrece el" in rastrear(c, f, historico, date(2026, 12, 31)).avisos[0]
    assert not rastrear(c, f, historico, date(2026, 12, 31)).avisos      # ese día ya se dio por leído


def test_bopv_con_acentos_mal_declarados():
    pagina = b'<meta charset="iso-8859-1">' + _bopv(249, "mi\u00e9rcoles 30 de diciembre de 2026")
    assert bopv.cabecera(pagina) == (249, DIA)
    assert bopv.cabecera(_bopv(249, "mi\u00e9rcoles 30 de diciembre de 2026").decode().encode("latin-1")) == (249, DIA)


def _bopv(n, fecha, enlace="2605487a.shtml"):
    return f"""<h2>Sumario n.º {n}, {fecha}</h2><h4>AUTORIDADES Y PERSONAL</h4><h5>Oposiciones y concursos</h5><h5>UPV</h5><h4></h4><h5></h5>
    <p><a href="{enlace}">ACUERDO {n}</a></p><h4>ANUNCIOS</h4><h5></h5><h5>X</h5><p><a href="2605489a.shtml">Otro</a></p>""".encode()


def test_bopv_busca_por_numero():
    b, f = bopv.BASE, FUENTES["bopv"]
    c = ClienteFalso({b + "Ultimo.shtml": _bopv(249, "miércoles 30 de diciembre de 2026"),
                      b + "2026/12/s26_0249.shtml": _bopv(249, "miércoles 30 de diciembre de 2026"),
                      b + "2026/12/s26_0248.shtml": _bopv(248, "martes 29 de diciembre de 2026"),
                      b + "2026/12/s26_0246.shtml": _bopv(246, "jueves 24 de diciembre de 2026")})
    for dia, n in ((DIA, 249), (date(2026, 12, 29), 248)):
        [a] = bopv.leer(c, f, dia)
        assert (a.titulo, a.organismo, a.url) == (f"ACUERDO {n}", "UPV", b + "2026/12/2605487a.shtml")
    assert bopv.leer(c, f, date(2026, 12, 31)) == []
    assert bopv.leer(c, f, date(2026, 12, 25)) == []
    c.paginas[b + "Ultimo.shtml"] = _bopv(1, "lunes 4 de enero de 2027")     # el año nuevo reinicia la numeración
    assert len(bopv.leer(c, f, DIA)) == 1
    with pytest.raises(ValueError):
        bopv.leer(c, f, date(2026, 11, 30))


def test_codificacion_sin_declarar():
    from convocatorias.red import sopa_de
    assert "Alcañiz" in sopa_de("<p>Hospital de Alcañiz, resolución</p>".encode("cp1252")).text
    assert "Alcañiz" in sopa_de("<p>Hospital de Alcañiz, resolución</p>".encode() + b"\xf1").text


SEVILLA = """<h2><strong>BOP núm. 250</strong> del 30/12/2026</h2><p>Resultados del 1 al 2 de %d</p><ul><li><div>
<a href="/publica/buscador-anuncios/anuncio/Oferta-00070/">Ir al detalle</a><span>30/12/2026</span><h3>Oferta de empleo público 2026</h3>
<span>Ayuntamiento de Pruna</span><span>BOP-SE-2026-250022</span></div></li>
<li><a href="/publica/buscador-anuncios/anuncio/Bases/">Ir al detalle</a><span>Tomares</span><h3>Bases de una plaza de Técnico Informático</h3><span>BOP-SE-2026-250023</span></li></ul>"""
# INVENTADO: el segundo anuncio


def test_sevilla_y_granada(tmp_path):
    f, base = FUENTES["bop-sevilla"], "https://bopsevilla.dipusevilla.es/publica/"
    url = base + "consulta-de-bops/buscador/BOP-30-12-2026/"
    a, b = opencms.analizar((SEVILLA % 2).encode(), f, DIA, url)
    assert (a.id, a.titulo, a.organismo) == ("BOP-SE-2026-250022", "Oferta de empleo público 2026", "Ayuntamiento de Pruna")
    assert b.organismo == "Tomares" and b.url == base + "buscador-anuncios/anuncio/Bases/"
    with pytest.raises(ValueError):
        opencms.analizar((SEVILLA % 42).encode(), f, DIA, url)
    assert opencms.analizar("<h2>Página no encontrada</h2>".encode(), f, DIA, url) == []
    pdf = '<a href="/export/sites/bop/.galleries/Documentos-Anuncios-en-PDF/x.pdf">PDF</a>'
    c = ClienteFalso({url: (SEVILLA % 2).encode(), b.url: pdf.encode(), a.url: b"<p>sin pdf</p>",
                      "https://bopsevilla.dipusevilla.es/export/sites/bop/.galleries/Documentos-Anuncios-en-PDF/x.pdf":
                      b"<p>Una plaza de Tecnico Informatico por oposicion libre.</p>"})
    r = rastrear(c, f, Historico(tmp_path / "h.json"), DIA)
    assert [x.clave for x in r.nuevas] == ["bop-sevilla:BOP-SE-2026-250023"] and "no enlaza el PDF" in r.errores[0]


def test_gipuzkoa():
    h = """<h2>Boletín 30-12-2026, Número 248</h2><ul><li><p>3. ADMINISTRACIÓN LOCAL</p><ul><li><a name="85">AYUNTAMIENTO DE LASARTE-ORIA</a><ul><li>
    Aprobación de la oferta de empleo público de 2026. <span><a href="../../../../../castell/bog/2026/12/30/c2608494.htm">HTML</a></span>
    <span><a href="../../../../../castell/bog/2026/12/30/c2608494.pdf">PDF</a>( 87 KB - 6 Pág. )</span></li></ul></li></ul></li></ul>""".encode()
    f = FUENTES["bop-gipuzkoa"]
    url = f["url"].format(d=DIA)
    assert url == "https://egoitza.gipuzkoa.eus/gao-bog/castell/bog/2026/12/30/bc261230.htm"
    [a] = html.analizar(h, f, DIA, url)
    assert (a.id, a.organismo, a.titulo) == ("2608494", "AYUNTAMIENTO DE LASARTE-ORIA", "Aprobación de la oferta de empleo público de 2026.")
    assert a.url == "https://egoitza.gipuzkoa.eus/gao-bog/castell/bog/2026/12/30/c2608494.htm"


def test_valencia(web_js):
    """Web de pega con 128 anuncios, como el día 30: hay que cambiar de idioma, buscar y pasar de página."""
    cliente, base = web_js
    f = {**FUENTES["bop-valencia"], "url": base + "valencia.html"}
    r = valencia.leer(cliente, f, DIA)
    assert len(r) == 128
    assert (r[0].id, r[0].organismo) == ("2026/1", "Ayuntamiento de Ayora")
    assert r[0].url == "https://bop.dival.es/bop/downloads?anuncioNumReg=2026/1&lang=es"
    assert valencia.leer(cliente, f, date(2026, 12, 25)) == []


VALENCIA = """<meta charset=utf-8><a href="#" onclick="document.getElementById('f').innerHTML=F;return false" title="Castellà">CAS</a><div id=f><label>Des de<input></label></div><div id=r></div>
<script>const F='<label>Desde<input id=d></label><label>Hasta<input id=h></label><button onclick="buscar()">x Buscar</button><button>Limpiar</button>';
let p=0,n=25,d='';function buscar(){d=document.getElementById('h').value;p=0;if(d.startsWith('30'))setTimeout(pinta,1500)}
function pinta(){let s='<div>miércoles 30 de diciembre de 2026</div><nav><a href="#" aria-label="Next Page" onclick="p++;setTimeout(pinta,200);return false">N</a><select aria-label="Rows Per Page" onchange="n=+this.value;p=0;setTimeout(pinta,200)"><option>25</option><option '+(n==100?'selected':'')+'>100</option></select><span>Mostrando del '+(p*n+1)+' al '+Math.min(128,p*n+n)+' de 128</span></nav>';
for(let i=p*n+1;i<=Math.min(128,p*n+n);i++)s+='<div><div><div><a href="#">Anuncio del Ayuntamiento de Ayora sobre la aprobación número '+i+'.</a></div><span><b>Nº registro:</b> <i>2026/'+i+'</i> Fecha publicación: <a href="#">30/12/2026</a></span></div><div><a href="#">Ver HTML</a></div></div>';
document.getElementById('r').innerHTML=s}</script>"""


HUELVA = """<meta charset=utf-8><script>function DescargarPDF(n){window.open('/bop/pdf/'+n)}setTimeout(()=>{document.getElementById('c').innerHTML=
`<p>BOP número. 250: 31/12/2026</p><h3>Administración Local</h3><div><div>Ayuntamiento de Beas (31/12/2026)<br>Bases de una plaza de Auxiliar</div>
<div><figure><button>Descargar PDF</button><a href="javascript:DescargarPDF('Anuncio_389949_BOP-250_2026.pdf')">Descarga</a></figure><figure><a href="x">Verifica</a></figure></div></div>`},500)</script><div id=c></div>"""


def test_huelva(web_js):
    cliente, base = web_js
    f = {**FUENTES["bop-huelva"], "url": base + "huelva.html"}
    [a] = huelva.leer(cliente, f, date(2026, 12, 31))
    assert (a.id, a.organismo, a.titulo) == ("2026-389949", "Ayuntamiento de Beas", "Bases de una plaza de Auxiliar")
    assert a.url == base + "bop/pdf/Anuncio_389949_BOP-250_2026.pdf"
    assert huelva.leer(cliente, f, DIA) == []


def test_girona():
    def pagina(n, fecha):
        return f"""<h1>Bop número: {n}/0 - {fecha}</h1><h2>Consells comarcals</h2><ul><li><a href="https://ssl4.ddgi.cat/bopV1/pdf/2026/{n}/2026{n}011469.pdf">
        11469 - CONSELL COMARCAL DEL PLA DE L'ESTANY - Aprovació de les bases i la convocatòria del procés selectiu d'un/a tècnic/a mitjà/na d'Informàtica</a></li></ul>""".encode()
    c = ClienteFalso({girona.BASE + "/": pagina(251, "31/12/2026"), girona.BASE + "/mostra-bop/2026-12-30/2026/250": pagina(250, "30/12/2026")})
    f = FUENTES["bop-girona"]
    [a] = girona.leer(c, f, date(2026, 12, 31))
    assert (a.id, a.organismo) == ("2026-11469", "CONSELL COMARCAL DEL PLA DE L'ESTANY")
    assert clasificar(a.titulo)[0] == "alta" and tipo_anuncio(a.titulo) == "convocatoria"
    assert "/250/" in girona.leer(c, f, DIA)[0].url
    assert girona.leer(c, f, date(2026, 12, 25)) == []
    c.paginas[girona.BASE + "/"] = pagina(1, "04/01/2027")
    assert len(girona.leer(c, f, DIA)) == 1


def test_castellon():
    h = """<div>Boletines anteriores</div><a href="#"><table><tr><td>Nº 158</td></tr><tr><td>jueves 31</td></tr><tr><td>Diciembre</td></tr><tr><td>2026</td></tr></table></a>
    <table><tr><td>Sumario BOP Nº 158</td><td>31/12/2026</td></tr></table><h3>ADMINISTRACIÓN LOCAL</h3><b>AJUNTAMENT D'ALMASSORA</b>
    <div><a href="/PortalBOP/api/descargarAnuncio/es/B2oie3hPEE"><span>ui-button</span></a> <span>Bases de cuatro plazas de conserje</span></div>
    <div><a href="/PortalBOP/api/descargarAnuncio/es/Q0JdZ4Vbof"></a> <span>Reglamento de carrera</span></div>""".encode()
    c, f = ClienteFalso({castellon.WEB: h}), FUENTES["bop-castellon"]
    a, b = castellon.leer(c, f, date(2026, 12, 31))
    assert (a.titulo, a.organismo, b.organismo) == ("Bases de cuatro plazas de conserje", "AJUNTAMENT D'ALMASSORA", "AJUNTAMENT D'ALMASSORA")
    assert a.url == "https://bop.dipcas.es/PortalBOP/api/descargarAnuncio/es/B2oie3hPEE" and a.id.startswith("20261231-")
    assert castellon.leer(c, f, DIA) == []


def test_toledo():
    h = """<h1>Boletín número 248 publicado el día 30/12/2026</h1><a href="DocGet?bop=248&insert_year=2026">Completo</a><h2>Tipo Anunciante : Diputación</h2>
    <h3>Anunciante : DIPUTACIÓN PROVINCIAL DE TOLEDO</h3><ul><li><div><strong>Número de inserción :</strong>6084 <a href="DocGet?id=26126124;0&insert_number=6084&insert_year=2026">Ver anuncio</a></div></li>
    <li><strong>Resumen/Asunto :</strong> Convocatoria de una plaza.</li></ul>""".encode()
    f = FUENTES["bop-toledo"]
    [a] = html.analizar(h, f, DIA, f["url"].format(d=DIA))
    assert (a.id, a.organismo, a.titulo) == ("26126124", "DIPUTACIÓN PROVINCIAL DE TOLEDO", "Convocatoria de una plaza.")
    assert a.url == "https://bop.diputoledo.es/webEbop/DocGet?id=26126124;0&insert_number=6084&insert_year=2026"


def test_falsos_avisos_de_valencia():
    def ver(titulo, texto):
        return analizar(Anuncio(fuente="bop-valencia", id="1", titulo=titulo, fecha=DIA, url="u"), texto)
    assert ver("Anuncio sobre la relación definitiva de personas admitidas y excluidas de la convocatoria de una plaza de ingeniero/a técnico/a de obras públicas.",
               "Tribunal. Presidenta: la Jefa del Servicio TIC del Ayuntamiento.") is None
    c = ver("Anuncio sobre el acuerdo de adscripción definitiva de un puesto de trabajo, una vez finalizada la convocatoria para su provisión.",
            "Puesto de Jefatura Sección (TD), categoría Informático.")
    assert c.tipo == "tramite"
    assert ver("Lista definitiva de admitidos.", "Una plaza de Técnico Informático, turno libre.").confianza == "alta"


def test_las_palmas():
    h = """<strong>SUMARIO DEL ANEXO Nº</strong> <strong>156 , DE FECHA</strong> <strong>30-12-26</strong><a href="../boletines/2026/30-12-26/a30-12-26.pdf">Descargar Anexo</a>
    <b>III. ADMINISTRACIÓN LOCAL</b><p><i>EXCMO. CABILDO INSULAR DE FUERTEVENTURA</i><br>- Bases de 1 plaza de Técnico/a Medio<br>- Bases de 2 plazas de Técnico/a
    en Informática<br><i>EXCMO. AYUNTAMIENTO DE ARRECIFE</i><br>- Oferta de Empleo Público (2026)</p>""".encode("cp1252")
    a, b, c = laspalmas.analizar(h, "bop-laspalmas", DIA)
    assert (b.titulo, b.organismo) == ("Bases de 2 plazas de Técnico/a en Informática", "EXCMO. CABILDO INSULAR DE FUERTEVENTURA")
    assert c.organismo == "EXCMO. AYUNTAMIENTO DE ARRECIFE" and b.url == "https://www.boplaspalmas.net/boletines/2026/30-12-26/a30-12-26.pdf"
    assert analizar(b, b.texto).plazas[0].numero == 2
    vacio = "<strong>SUMARIO DEL BOLETÍN Nº</strong> , DE FECHA <strong>30-12-26</strong>".encode("cp1252")
    assert laspalmas.analizar(vacio, "bop-laspalmas", DIA) == []


def test_robots():
    from convocatorias.robots import permite
    r = "User-Agent: *\nCrawl-delay: 10\nDisallow: /bopV1\nDisallow: /bop\nAllow: /bop/avisos\nDisallow: /*.pdf$\n#x\nUser-agent: Yandex\nDisallow: /"
    a = "convocatorias-oposiciones/0.1"
    assert not permite(r, a, "https://x/bopV1/pdf/1.pdf") and not permite(r, a, "https://x/bop?d=1")
    assert permite(r, a, "https://x/bop/avisos") and permite(r, a, "https://x/web") and not permite(r, a, "https://x/web/a.pdf")
    assert permite("", a, "https://x/") and permite("User-agent: *\nDisallow:", a, "https://x/")
    assert not permite(r, "yandex", "https://x/web")


def test_robots_se_respeta(tmp_path):
    from convocatorias.red import Cliente, Vetado
    c = Cliente(pausa=0)
    c._robots = {"https://web.es": "User-agent: *\nDisallow: /pdf", "https://www.boe.es": "User-agent: *\nDisallow: /diario_boe/xml.php?"}
    for pedir in (c.bytes, c.texto_documento, lambda u: c.con_navegador(u, None)):
        with pytest.raises(Vetado):
            pedir("https://web.es/pdf/1.pdf")
    c._mirar_robots("https://bocyl.jcyl.es/boletines/2026/12/30/xml/BOCYL-D-30122026-250-12.xml")
    c._mirar_robots("https://www.boe.es/diario_boe/xml.php?id=BOE-A-2026-1")     # lo da su API oficial
    c._memoria["https://web.es/rss"] = b"""<rss><channel><item><title>Bases de una plaza de Informatico</title><link>https://web.es/pdf/1.pdf</link>
        <guid>1</guid><pubDate>Wed, 30 Dec 2026 08:00:00 +0100</pubDate></item></channel></rss>""", "text/xml"
    h = Historico(tmp_path / "h.json")
    r = rastrear(c, {"id": "x", "nombre": "X", "adaptador": "rss", "url": "https://web.es/rss"}, h, date(2026, 12, 31))
    assert [n.texto_leido for n in r.nuevas] == [False] and not r.errores and "solo títulos" in r.avisos[-1]
    assert not h.es_nueva(r.nuevas[0].clave)


def test_guarda_muestra(tmp_path, monkeypatch):
    from convocatorias import cli, red
    def baja(self, url, acepta=""):
        self.primera = self.primera or b'{"data": []}'
        return self.primera, ""
    monkeypatch.setattr(red.Cliente, "bytes", baja)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)          # allí se salta las fuentes solo_local
    cli.main(["--fuente", "cido", "--datos", str(tmp_path / "d"), "--informes", str(tmp_path / "i")])
    assert (tmp_path / "d/muestras/cido.txt").read_bytes().startswith(b'{"data"')


def test_catalan_informatiques():
    assert clasificar("1 plaça de Tècnic especialista en aplicacions informàtiques")[0] == "alta"
    assert clasificar("1 plaça d'Informàtic")[0] == "alta"
    assert clasificar("Auxiliar administratiu", "Bases de la convocatòria. Coneixement de les eines i mitjans informàtics.") is None


def test_titulos_en_ingles():
    assert clasificar("1 plaça de Software Developer (Python/Django) - Genomic Laboratory Information Management System")[0] == "alta"
    assert clasificar("1 plaça de Technologist at the Signal and Information Processing for Sensing Systems Research Group") is None


def test_lenguas():
    from convocatorias.extraccion import lenguas
    assert lenguas("Nivell C1 de català / Permís de conduir B") == ["catalán"]
    assert lenguas("Acreditar el conocimiento del\nvalenciano, nivel C1.") == ["valenciano"]
    assert lenguas("Conocimiento de valenciano: se valorará como mérito hasta 2 puntos.") == []
    assert lenguas("El anuncio se publica en catalán y castellano. Requisito: nivel B2 de inglés.") == []
    assert lenguas("Perfil lingüístico 3, con fecha de preceptividad vencida.") == ["euskera"]


def test_perfil(tmp_path):
    from convocatorias.perfil import pegas
    from convocatorias.rastreo import Resultado
    def conv(n, texto, **k):
        c = analizar(Anuncio(fuente="cido", id=str(n), titulo=f"Plaza {n} de Técnico Informático", fecha=DIA, url=f"u{n}", datos=k), texto)
        return c
    perfil, hoy = {"grupos": ["A1", "A2", "C1"], "lenguas": []}, date(2026, 12, 31)
    a = conv(1, "", grupo="C2")
    b = conv(2, "", grupo="A2", requisitos=["Nivell C1 de català"])
    c = conv(3, "", grupo="A1", fin_plazo_estimado="2027-01-20")
    assert pegas(a, perfil, hoy) == ["es del grupo C2"] and "catalán" in pegas(b, perfil, hoy)[0] and pegas(c, perfil, hoy) == []
    assert pegas(b, {**perfil, "lenguas": ["catalán"]}, hoy) == [] and pegas(a, {}, hoy) == []
    r = Resultado(FUENTES["cido"], [DIA]); r.nuevas = [a, b, c]
    md = componer([r], [], datetime(2026, 12, 31, 9), perfil)
    assert "Podrían encajar contigo (1)" in md and md.index("### [Plaza 3") < md.index("### [Plaza 1")
    assert "Podrían" not in componer([r], [], datetime(2026, 12, 31, 9), {})


def test_plazo_en_dias_naturales():
    t = "deberán solicitarlo mediante instancia, en el plazo de veinte días naturales contados a partir del siguiente al de la fecha de la publicación de esta convocatoria en el «Boletín Oficial del Estado», y se dirigirán al Sr. Rector."
    from convocatorias.extraccion import plazo
    assert plazo(t, date(2026, 12, 28), "boe")[1] == "2027-01-18"      # el 17 es domingo


def test_distancia():
    from convocatorias.lugar import PROVINCIAS, distancia
    from convocatorias.modelos import Convocatoria
    def d(fuente, titulo="", organismo="", **k):
        return distancia(Convocatoria("k", fuente, titulo, organismo, "2026-12-30", "u", "convocatoria", "alta", "m", **k), "Zaragoza")
    assert len(PROVINCIAS) == 52
    assert d("bop-zaragoza") == (0, "provincia de Zaragoza")
    assert "provincia de Córdoba, a unos " in d("boe", "Resolución del Ayuntamiento de Cabra (Córdoba), referente a una plaza")[1]
    assert "Asturias" in d("boe", "Resolución de la Universidad de Oviedo", teletrabajo=True)[1] and "teletrabajo" in d("bopa", teletrabajo=True)[1]
    assert d("boa", "Resolución de la Universidad de Zaragoza")[0] == 0
    assert d("boa", "Decreto del Gobierno", "Departamento")[1].startswith("entre 0 y ")
    assert d("boe", "Resolución de la Subsecretaría", "MINISTERIO DEL INTERIOR") == (400, "destino sin concretar")
    assert d("bocyl", "Acuerdo de la Junta de Castilla y León")[1].startswith("entre ")
    assert d("bop-huesca")[0] < d("bop-soria")[0] < d("bop-huelva")[0]
    assert "km de Zaragoza" in d("cido", coordenadas=[41.45, 2.24])[1]
    assert distancia(Convocatoria("k", "boe", "", "", "", "", "", "", ""), "") == (0, "")
    from convocatorias.cli import cargar_fuentes
    from convocatorias.lugar import provincias
    for f in cargar_fuentes():
        assert f["id"] in ("boe", "cido", "empleo-abierto") or provincias(Convocatoria("k", f["id"], "", "", "", "", "", "", "")), f["id"]


def test_cadiz():
    from convocatorias.adaptadores import cadiz
    fila = '<a href="/boletin/Boletin-numero-{0}-del-ano-2026"><h3>Boletín número {0} del año 2026</h3> {1} diciembre 2026</a>'
    pdf = "/export/sites/default/.boletines_pdf/2026/12_diciembre/BOP249_30-12-26.pdf#page="
    p = "https://www.bopcadiz.es/boletin/Boletin-numero-249-del-ano-2026/"
    c = ClienteFalso({cadiz.WEB: (fila.format(250, "jueves 31") + fila.format(249, "miércoles 30")).encode(), p: f"""
        <a href="https://www.bopcadiz.es/x/BOP249_30-12-26.pdf">Boletín PDF</a><h3>ADMINISTRACION LOCAL</h3>
        <p><a href="{pdf}1">448.782.- Ayuntamiento de Ubrique. Bases de una plaza de Informática.</a></p>
        <p><a href="{pdf}2">448.802.- Ayuntamiento de Villamartín. Reglamento.</a></p>
        <h3>DIPUTACION PROVINCIAL DE CADIZ</h3><p><a href="{pdf}7">463.592.- Área de Presidencia. Oferta de Empleo Público de 2026.</a></p>""".encode()})
    pedidos = []
    c.texto_documento = lambda u: pedidos.append(u) or "Bases uno. Firmado.\nNº 448.782\nReglamento, según el nº 12.\nNº 448.802\nOferta: un informático.\nNº 463.592\nPie"
    a, b, d = cadiz.leer(c, {"id": "bop-cadiz"}, DIA)
    assert (a.id, a.organismo, a.texto, a.url_texto) == ("2026-448.782", "Ayuntamiento de Ubrique", "Bases uno. Firmado.", "")
    assert a.url.endswith("#page=2") and pedidos == [a.url.split("#")[0]]
    assert (d.organismo, d.texto) == ("Diputación Provincial de Cádiz", "Oferta: un informático.")
    assert cadiz.leer(c, {"id": "bop-cadiz"}, date(2027, 1, 1)) == []
    with pytest.raises(ValueError):
        cadiz.leer(c, {"id": "bop-cadiz"}, date(2026, 12, 1))
    # si no aparece un número, ni ese anuncio ni el siguiente reciben un texto que puede no ser suyo
    assert cadiz.repartir("a Nº 1.001 b c Nº 1.003 d Nº 1.004", ["1.001", "1.002", "1.003", "1.004"]) == {"1.001": "a", "1.004": "d"}


def test_tablon_municipal(tmp_path):
    from convocatorias.historico import Historico
    from convocatorias.rastreo import rastrear
    f, hoy = FUENTES["web-granada"], date(2026, 12, 31)
    def fila(n, t):
        return f'<tr><td></td><td><a href="/inet/personal.nsf/{"a" * 32}/{n * 32}!OpenDocument">{t}</a></td><td>Oferta de Empleo 2025</td></tr>'
    c = ClienteFalso({f["url"]: ("<table>" + fila("1", "Analista de Aplicaciones: 1 plaza") + fila("2", "Economista: 2 plazas") + "</table>").encode()})
    h = Historico(tmp_path / "h.json")
    r = rastrear(c, f, h, hoy)
    [a] = r.nuevas                               # no se sabe desde cuándo está: no se anuncia como plaza abierta
    assert (a.tipo, a.turnos, r.anuncios, r.errores) == ("tramite", ["libre"], 2, []) and "sin confirmar" in a.plazo
    c.paginas[f["url"]] += fila("3", "Auxiliar Técnico/a de Informática: 1 plaza").encode()
    [b] = rastrear(c, f, h, hoy).nuevas
    assert b.tipo == "convocatoria" and b.titulo.startswith("Auxiliar Técnico/a")

    m = FUENTES["web-malaga"]
    def li(n, esp, tramite):
        return f"""<ul><li><h3>TÉCNICO MEDIO</h3><dl><dt>Especialidad:</dt><dd>{esp}</dd><dt>Subgrupo:</dt><dd>A2</dd><dt>Trámite:</dt><dd>{tramite}</dd></dl>
            <a href="/el-ayuntamiento/x/detalle-de-la-convocatoria/index.html?id={n}">Detalle</a></li></ul>"""
    c = ClienteFalso({m["url"]: (li(1, "INFORMÁTICA", "Publicadas Bases Específicas") + li(2, "INFORMÁTICA", "Publicadas listas definitivas")).encode()})
    x, y = rastrear(c, m, h, hoy).nuevas
    assert (x.titulo, x.grupo, x.tipo, y.tipo) == ("TÉCNICO MEDIO, INFORMÁTICA", "A2", "convocatoria", "tramite") and "Bases" in x.plazo

    al = FUENTES["web-almeria"]
    tr = '<table><tr><td>2</td><td><a href="/economia/empleos/dos">DOS PLAZAS DE INGENIERÍA TÉCNICA INFORMÁTICA</a></td><td>{}</td><td>A2</td><td><a href="/economia/empleos/dos">ver más</a></td></tr></table>'
    def web(estado):
        return ClienteFalso({al["url"] + p: tr.format(estado).encode() for p in ("", "?page=1", "?page=2")})
    [z] = rastrear(web("Cerrado"), al, h, hoy).nuevas
    assert (z.tipo, z.grupo) == ("tramite", "A2") and rastrear(web("Cerrado"), al, h, hoy).nuevas == []
    [z] = rastrear(web("Abierta"), al, h, hoy).nuevas
    assert z.tipo == "convocatoria"
    vacia = ClienteFalso({m["url"]: b"<p>Mantenimiento</p>"})
    assert rastrear(vacia, m, h, hoy).errores


def test_programador_cultural_no_es_informatica():
    assert clasificar("Una plaza de Programador Cultural") is None and clasificar("Una plaza de Programador/a cultural") is None
    assert clasificar("Una plaza de Programador")[0] == "alta" and clasificar("Una plaza de Programador/a de aplicaciones")[0] == "alta"


def test_releer_un_periodo(tmp_path):
    from convocatorias.historico import Historico
    from convocatorias.rastreo import rastrear
    h = Historico(tmp_path / "h.json")
    h.leido_hasta["boe"] = "2026-12-31"
    r = rastrear(ClienteFalso(paginas(INFORMATICO)), FUENTES["boe"], h, DIA, date(2026, 12, 21))
    assert (r.dias[0], r.dias[-1], len(r.dias)) == (date(2026, 12, 21), DIA, 10) and len(r.nuevas) == 1
    assert h.leido_hasta["boe"] == "2026-12-31"       # releer atrás no retrocede la marca


def test_equivalencia_no_es_valenciano():
    from convocatorias.extraccion import lenguas
    assert lenguas("Deberán acreditar la credencial de homologación o el certificado de equivalencia.") == []
    assert lenguas("Certificado expedido por la Universitat de València que acredite el nivel.") == []
    assert lenguas("Deberá acreditarse el título ante la Comunidad Valenciana.") == []
    assert lenguas("Certificado de nivel C1 de valenciano.") == ["valenciano"]
    assert lenguas("Acreditar el nivell C1 de valencià.") == ["valenciano"]


def test_contrato_cuya_profesion_solo_esta_en_la_titulacion():
    a = Anuncio("fibao", "1522", "107/2026.- Técnico/a Investigación PIN-0004-2026", date(2026, 12, 17), "http://x")
    t = ("Contrato de apoyo a la investigación. Titulación requerida: Licenciatura o Grado Universitario en Informática con conocimientos "
         "de Bioinformática, o Grado en Bioquímica Fecha fin de presentación de solicitudes: 27/12/2026")
    c = analizar(a, t, por_titulacion=True)
    assert c.confianza == "alta" and c.fin_plazo_estimado == "2026-12-27"
    assert analizar(a, "Titulación requerida: Grado en Enfermería con bioinformática.", por_titulacion=True) is None


def test_ofertas_abiertas_de_fibao():
    from convocatorias.adaptadores import tablon
    f = FUENTES["fibao"]
    h = b"""<ul><li><a href="./?estado=Cerrada">Cerrada (1462)</a></li></ul><article><a href="/ofertas/ficha/1521/"><ul><li>Fecha: 17 de Diciembre de 2026</li></ul>
    <h3>106/2026.- Investigador/a en formaci&oacute;n</h3></a></article>"""
    [a] = tablon.analizar(h, f, DIA, f["url"])
    assert (a.id, a.titulo, a.texto) == ("1521", "106/2026.- Investigador/a en formación", "")
    assert a.url_texto == "https://www.fibao.es/ofertas/ficha/1521/" and a.organismo == "FIBAO / ibs.GRANADA"


def test_puestos_temporales_del_sas(tmp_path):
    """Estructura vista en la web el 1/1/2027; los títulos están abreviados."""
    f, hoy = FUENTES["sas"], date(2027, 1, 1)
    base = "https://www.sspa.juntadeandalucia.es/servicioandaluzdesalud/ooe_file/"
    def puesto(fecha, cod, titulo, n, *listas):
        enlaces = "".join(f'<div><a href="/servicioandaluzdesalud/ooe_file/{n}/{i}/9">{t} (339.41KB)</a></div>' for i, t in enumerate((titulo, *listas)))
        return f"<div><span>{fecha}</span><p><b>Cod.</b> {cod}</p>{enlaces}</div>"
    web = ("<p>El campo es obligatorio</p>"
           + puesto("28/12/2026", 11892, "Convocatoria de un puesto de Técnico Medio Función Administrativa opción Informática para el AGS Norte de Almería", 1)
           + puesto("28/12/2026", 11893, "Técnico Función Administrativa opción Administración General", 2)
           + puesto("10/12/2026", 11878, "4 puestos de Técnico Medio Función Administrativa opción Informática, Hospital Universitario Reina Sofía", 3, "Listado Provisional de Admitidos y Excluidos")
           + puesto("09/12/2026", 11870, "Nombramiento de Técnico Función Administrativa, Sistemas y Tecnología de la Información", 4, "Corrección de errores"))
    bases = ("<p>6.7 El plazo de presentación de solicitudes será de diez días hábiles contados desde el día siguiente a la publicación de la presente Resolución.</p>").encode()
    c = ClienteFalso({f["url"]: web.encode(), base + "1/0/9": bases, base + "3/0/9": bases, base + "4/0/9": bases})
    h = Historico(tmp_path / "h.json")
    r = rastrear(c, f, h, hoy)
    a, b, d = r.nuevas                           # el de Administración General no es de informática y no se abre
    assert (r.anuncios, r.errores, r.dias) == (4, [], [hoy])
    assert (a.clave, a.tipo, a.fecha_publicacion, a.fin_plazo_estimado) == ("sas:11892", "convocatoria", "2026-12-28", "2027-01-13")
    assert a.url == base + "1/0/9" and "KB" not in a.titulo and provincias(a) == ["Almería"]
    assert b.tipo == "tramite" and "Cerrado" in b.plazo and not b.fin_plazo_estimado and provincias(b) == ["Córdoba"]
    assert d.tipo == "convocatoria" and len(provincias(d)) == 8
    assert rastrear(c, f, h, hoy).nuevas == []
    assert rastrear(ClienteFalso({f["url"]: b"<p>Mantenimiento</p>"}), f, h, hoy).errores


def test_empleo_publico_abierto(tmp_path):
    f, hoy = FUENTES["empleo-abierto"], date(2027, 1, 1)
    def oferta(id_, titulo, **mas):              # campos del registro real tragsa:56167
        return {"id": id_, "organismo": id_.split(":")[0], "titulo": titulo, "empresa": None, "estado": "abierta", "ubicacion": None, "localidad": None, "provincia": None,
                "pais": "ES", "plazas": None, "tipo_contrato": None, "plazo_fin": None, "plazo_hora": None, "publicada": None, "detectada": "2026-12-30T08:00:00+00:00",
                "areas": [], "teletrabajo": False, "teletrabajo_estado": "no_consta", "teletrabajo_detalle": None, "url": "https://ejemplo.es/" + id_, "url_portal": None} | mas
    ofertas = [
        oferta("tragsa:1", "Analista ENS y GRC (Sevilla)", empresa="Tragsatec", localidad="Sevilla", provincia="41", plazas=2, tipo_contrato="temporal", plazo_fin="2027-01-07",
               plazo_hora="23:59", publicada="2026-12-18", areas=["tic"], teletrabajo="Hasta el 50%", teletrabajo_estado="menciona", teletrabajo_detalle="hasta el 50 %"),
        oferta("fisevi:2", "Grado en Ingeniería Informática y máster en ciencia de datos", areas=["investigacion"], provincia="41"),
        oferta("tragsa:3", "Técnico/a de obras", areas=["obras"]),
        oferta("tragsa:4", "Programador/a", areas=["tic"], estado="cerrada"),
        oferta("tragsa:5", "Programador/a", areas=["tic"], plazo_fin="2026-12-31"),
        oferta("fibao:6", "Programador/a", areas=["tic"]),
        oferta("aecid:7", "Programador/a", areas=["tic"], pais="FR"),
        oferta("tragsa:8", "Programador/a", areas=["tic"], url="javascript:alert(1)")]
    def web(version=1, lista=ofertas):
        return ClienteFalso({f["url"]: json.dumps({"version": version, "ofertas": lista}).encode(),
                             f["listas"]: json.dumps({"version": 1, "organismos": [{"id": "fisevi", "nombre": "FISEVI"}]}).encode()})
    h = Historico(tmp_path / "h.json")
    r = rastrear(web(), f, h, hoy)
    a, b = r.nuevas
    assert (r.anuncios, r.errores) == (3, [])
    assert (a.organismo, a.confianza, a.tipo, a.fin_plazo_estimado, a.teletrabajo) == ("Tragsatec", "alta", "convocatoria", "2027-01-07", True)
    assert a.titulo == "Analista ENS y GRC (Sevilla)" and a.plazas[0].numero == 2 and "23:59" in a.plazo and "Contrato: temporal" in a.requisitos
    assert (b.organismo, b.fecha_publicacion, b.fin_plazo_estimado, b.teletrabajo) == ("FISEVI", "2026-12-30", "", False)
    assert b.titulo.endswith("(Sevilla)") and distancia(a, "Sevilla")[0] == 0 and distancia(b, "Madrid")[0] > 300
    assert "alertapublica.es" in componer([r], [], datetime(2027, 1, 1), {})
    assert rastrear(web(), f, h, hoy).nuevas == []
    assert rastrear(web(version=2), f, h, hoy).errores and rastrear(web(lista=[]), f, h, hoy).errores


def test_codigos_de_provincia():
    from convocatorias.adaptadores.empleo_abierto import INE
    from convocatorias.lugar import PROVINCIAS
    assert set(INE.values()) == set(PROVINCIAS) and len(INE) == 52
    assert (INE["18"], INE["28"], INE["41"], INE["50"], INE["52"]) == ("Granada", "Madrid", "Sevilla", "Zaragoza", "Melilla")


def test_sas_con_el_pie_de_firma_en_medio():
    """Texto real de la convocatoria 11892: el plazo queda partido entre dos páginas."""
    t = ("6.7.- El plazo de presentación de solicitudes será de diez días hábiles contados desde el día Puede verificar la integridad de este documento "
         "mediante la lectura del código QR adjunto FIRMADO POR FULANA DE TAL 28/12/2026 siguiente a la publicación de la presente Resolución.")
    frase, fin = ex.plazo(t, date(2026, 12, 28), "sas")
    assert fin == "2027-01-13" and "FULANA" not in frase
    t = "El plazo de solicitudes es de 5 días hábiles, a contar a partir del siguiente a la publicación de la presente Resolución."
    assert ex.plazo(t, date(2026, 12, 28), "sas")[1] == "2027-01-05"


def test_area_tic_sin_informatica_va_a_revisar():
    """Títulos reales del 2/1/2027."""
    from convocatorias.adaptadores import empleo_abierto
    def confianza(titulo, url="https://x.es/1"):
        o = {"id": "ineco:1", "organismo": "ineco", "titulo": titulo, "estado": "abierta", "pais": "ES", "areas": ["tic"], "url": url}
        [a] = empleo_abierto.analizar({"ofertas": [o]}, FUENTES["empleo-abierto"], DIA, {})
        return analizar(a, a.texto).confianza, a.url
    for t in ("Inspector/a de Material Rodante", "Técnico/a Gestion Operaciones Drones", "Ingeniero/a Línea Aérea de Contacto", "Titulado-a Superior o Titulado-a Medio o Grado. UAS"):
        assert confianza(t)[0] == "revisar", t
    for t in ("Analista SAP BTP", "Analista .NET con C#", "Consultor/a en desarrollo y DevOps", "Beca Datos e IA", "Convocatoria 1 plaza Titulado/a Superior SAP módulo PA",
              "Técnico/a de Gestión de Equipo CAU Nivel 2", "Administrador/a de Cabinas de Almacenamiento"):
        assert confianza(t)[0] == "alta", t
    assert confianza("Analista", "https://x.es/Cap-d&apos;Area")[1] == "https://x.es/Cap-d'Area"
