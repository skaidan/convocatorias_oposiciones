"""Las muestras reproducen la estructura vista en los boletines del 30/12/2026.
Los anuncios marcados como INVENTADO son ficticios: ese día no hubo ninguno así."""
from datetime import date, datetime

import pytest

from convocatorias import extraccion as ex
from convocatorias.adaptadores import boe, html, rss
from convocatorias.cli import cargar_fuentes
from convocatorias.filtro import clasificar, normalizar, parece_empleo, tipo_anuncio
from convocatorias.historico import Historico
from convocatorias.informe import componer
from convocatorias.modelos import Anuncio
from convocatorias.rastreo import analizar, rastrear
from convocatorias.red import NoExiste, a_texto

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
    h = """<h3>I. COMUNIDAD</h3><h4>A. DISPOSICIONES GENERALES</h4><h5>PRESIDENCIA</h5><p>ORDEN de estructura.</p>
    <ul><li><a href="html/2026/12/30/html/BOCYL-D-30122026-250-1.do">x</a></li></ul>
    <h4>B. AUTORIDADES Y PERSONAL: B.2. Oposiciones y Concursos</h4><h5>CONSEJERÍA DE MOVILIDAD</h5>
    <p>RESOLUCIÓN por la que se aprueba la relación definitiva de admitidos y excluidos del proceso selectivo, por promoción interna, en la categoría profesional de Técnico/a de Soporte Informático.</p>
    <ul><li><a href="https://bocyl.jcyl.es/boletines/2026/12/30/pdf/BOCYL-D-30122026-250-11.pdf">pdf</a></li>
    <li><a href="html/2026/12/30/html/BOCYL-D-30122026-250-11.do">html</a></li></ul>""".encode()
    url = FUENTES["bocyl"]["url"].format(d=DIA)
    assert url.endswith("fechaBoletin=30/12/2026")
    [a] = html.analizar(h, FUENTES["bocyl"], DIA, url)
    assert a.id == "BOCYL-D-30122026-250-11" and a.organismo == "CONSEJERÍA DE MOVILIDAD"
    assert a.url == "https://bocyl.jcyl.es/html/2026/12/30/html/BOCYL-D-30122026-250-11.do"
    assert clasificar(a.titulo)[0] == "alta" and tipo_anuncio(a.titulo) == "tramite"
    # Si la web devuelve el boletín de otro día, no se acepta
    assert html.analizar(h, FUENTES["bocyl"], date(2026, 12, 31), url) == []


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


def test_documento_ilegible_se_reintenta(tmp_path):
    h, p = Historico(tmp_path / "h.json"), paginas(INFORMATICO)
    p["https://www.boe.es/diario_boe/xml.php?id=BOE-A-2026-27577"] = OSError("corte")
    assert rastrear(ClienteFalso(p), FUENTES["boe"], h, DIA).errores
    assert h.leido_hasta["boe"] == "2026-12-29"
    assert len(rastrear(ClienteFalso(paginas(INFORMATICO)), FUENTES["boe"], h, date(2026, 12, 31)).nuevas) == 1


def test_catalogo():
    f = list(FUENTES.values())
    assert len(f) == 63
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
