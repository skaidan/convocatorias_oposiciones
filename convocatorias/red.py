"""Descargas: educadas (pausa entre peticiones), con reintentos y verificación TLS."""
from __future__ import annotations

import io
import re
import time
from urllib.parse import urlsplit

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .navegador import Navegador
from .robots import permite

AGENTE = "convocatorias-oposiciones/0.1 (+https://github.com/skaidan/convocatorias_oposiciones)"


class NoExiste(Exception):
    """404: ese día no hay boletín, o todavía no se ha publicado."""


class Vetado(Exception):
    """El robots.txt de la web pide que los programas no lean esa página. Se respeta."""


# Datos abiertos publicados para reutilizarlos: sus API dan estas direcciones, aunque el robots.txt las excluya para los
# buscadores. BOE: https://www.boe.es/datosabiertos/ - BOCYL: https://analisis.datosabiertos.jcyl.es/explore/assets/bocyl/
# Barcelona y CIDO: https://dadesobertes.diba.cat/
CON_PERMISO = re.compile(r"https?://(?:(?:www\.)?boe\.es/(?:datosabiertos/|diario_boe/xml\.php)"
                         r"|(?:www|api)\.diba\.cat/(?:cido/rss|dadesobertes)/|analisis\.datosabiertos\.jcyl\.es/api/explore/|bocyl\.jcyl\.es/boletines/\d{4}/\d\d/\d\d/xml/)")


class Cliente:
    def __init__(self, pausa: float = 0.5, espera: float = 30, reintentos: int = 3):
        self.pausa, self.espera, self._ultima = pausa, espera, 0.0
        self.navegador = Navegador()
        self._memoria: dict[str, tuple[bytes, str]] = {}
        self._caidas: dict[str, Exception] = {}  # no se repite la espera por la misma dirección
        self._ultimo = b""
        self.primera = b""                       # lo primero que se recibe de cada fuente, para guardar una muestra
        self._robots: dict[str, str] = {}
        self.sesion = requests.Session()
        self.sesion.headers["User-Agent"] = AGENTE
        politica = Retry(total=reintentos, connect=min(1, reintentos), backoff_factor=2, status_forcelist=(429, 500, 502, 503, 504))
        for esquema in ("https://", "http://"):
            self.sesion.mount(esquema, HTTPAdapter(max_retries=politica))

    def bytes(self, url: str, acepta: str = "*/*") -> tuple[bytes, str]:
        # Índices que se piden una vez por día leído: RSS, calendarios, listados
        if url in self._memoria:
            self._ultimo = self._memoria[url][0]
            return self._memoria[url]
        if url in self._caidas:
            raise self._caidas[url]
        self._mirar_robots(url)
        falta = self.pausa - (time.monotonic() - self._ultima)
        if falta > 0:
            time.sleep(falta)
        try:
            r = self.sesion.get(url, timeout=(min(10, self.espera), self.espera), headers={"Accept": acepta})
        except requests.exceptions.ConnectionError as e:
            self._caidas[url] = e
            raise
        finally:
            self._ultima = time.monotonic()
        if r.status_code == 404:
            raise NoExiste(url)
        r.raise_for_status()
        self._ultimo = r.content
        self.primera = self.primera or r.content
        respuesta = r.content, r.headers.get("Content-Type", "")
        if len(self._memoria) < 200 and len(r.content) < 2_000_000:
            self._memoria[url] = respuesta
        return respuesta

    def html_con_navegador(self, url: str, listo: re.Pattern, acciones: list[dict], senal: str = "") -> bytes:
        self._mirar_robots(url)
        self._ultimo = b""
        self._ultimo = self.navegador.html(url, listo, acciones, senal)
        return self._ultimo

    def con_navegador(self, url: str, guion):
        """Para webs que hay que manejar paso a paso: guion(pagina) devuelve lo leído."""
        self._mirar_robots(url)
        return self.navegador.ejecutar(url, guion)

    def _mirar_robots(self, url: str) -> None:
        if CON_PERMISO.match(url) or not url.startswith("http"):
            return
        p = urlsplit(url)
        web = f"{p.scheme}://{p.netloc}"
        if web not in self._robots:
            self._robots[web] = ""
            try:
                r = self.sesion.get(web + "/robots.txt", timeout=10)
                if r.ok and "html" not in r.headers.get("Content-Type", ""):
                    self._robots[web] = r.content.decode("utf-8", "replace")
            except requests.exceptions.RequestException:
                pass
        if not permite(self._robots[web], AGENTE, url):
            raise Vetado(f"el robots.txt de {p.netloc} pide no leer {p.path}")

    @property
    def recibido(self) -> str:
        """Descripción de la última página, para entender una lectura vacía."""
        sopa = sopa_de(self._ultimo)
        titulo = " ".join(sopa.title.get_text().split())[:60] if sopa.title else "sin título"
        return (f"página recibida: «{titulo}», {len(self._ultimo)} bytes, {len(sopa.find_all('a', href=True))} enlaces, "
                f"{len(sopa.find_all(re.compile('^h[1-6]$')))} encabezados")

    def cerrar(self) -> None:
        self.navegador.cerrar()
        self.sesion.close()

    def texto_documento(self, url: str) -> str:
        """Texto plano de un documento PDF, XML del BOE o HTML."""
        contenido, tipo = self.bytes(url)
        return a_texto(contenido, tipo)


def sopa_de(contenido: bytes) -> BeautifulSoup:
    """Algunas webs no declaran bien su codificación. En España es UTF-8 o, si no, la de Windows."""
    texto = contenido.decode("utf-8", "replace")
    malos = texto.count("\ufffd")
    if malos and malos >= sum(x > "\x7f" for x in texto) - malos:
        texto = contenido.decode("cp1252", "replace")
    return BeautifulSoup(texto, "lxml")


def a_texto(contenido: bytes, tipo: str = "") -> str:
    if contenido[:5] == b"%PDF-" or "pdf" in tipo:
        from pypdf import PdfReader

        texto = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(contenido)).pages)
        if len(texto.strip()) < 50:
            raise ValueError("PDF sin texto (probablemente escaneado; necesita OCR)")
        return texto
    if contenido.lstrip()[:200].find(b"<documento") >= 0:
        return texto_boe(contenido)
    sopa = sopa_de(contenido)
    for t in sopa(["script", "style", "nav", "header", "footer"]):
        t.decompose()
    return sopa.get_text("\n", strip=True)


def texto_boe(contenido: bytes) -> str:
    from lxml import etree

    raiz = etree.fromstring(contenido, etree.XMLParser(resolve_entities=False, no_network=True))
    lineas = [" ".join("".join(n.itertext()).split()) for n in raiz.iterfind("analisis/notas/nota")]
    cuerpo = raiz.find("texto")
    if cuerpo is None:
        raise ValueError("XML del BOE sin <texto>")
    lineas += [" ".join("".join(n.itertext()).split()) for n in cuerpo.iter("p")]
    return "\n".join(x for x in lineas if x)
