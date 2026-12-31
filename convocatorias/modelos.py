from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date


@dataclass
class Anuncio:
    """Un anuncio tal y como aparece en el sumario de un boletín."""

    fuente: str
    id: str
    titulo: str
    fecha: date
    url: str                      # enlace para la persona
    url_texto: str = ""           # enlace del que se lee el texto completo
    organismo: str = ""
    seccion: str = ""
    texto: str = ""               # si la fuente ya da el contenido, no se abre nada
    datos: dict = field(default_factory=dict)   # campos que la fuente da ya resueltos

    @property
    def clave(self) -> str:
        return f"{self.fuente}:{self.id}"


@dataclass
class Plaza:
    descripcion: str
    numero: int | None = None


@dataclass
class Convocatoria:
    """Un anuncio que ha pasado el filtro de informática, ya analizado."""

    clave: str
    fuente: str
    titulo: str
    organismo: str
    fecha_publicacion: str
    url: str
    tipo: str                     # convocatoria, bolsa, tramite, provision...
    confianza: str                # alta | revisar
    motivo: str
    docente: bool = False
    texto_leido: bool = True
    plazas: list[Plaza] = field(default_factory=list)
    grupo: str = ""
    turnos: list[str] = field(default_factory=list)
    sistema: str = ""
    requisitos: list[str] = field(default_factory=list)
    lenguas: list[str] = field(default_factory=list)     # cooficiales que se piden
    teletrabajo: bool = False
    coordenadas: list[float] = field(default_factory=list)
    plazo: str = ""
    fin_plazo_estimado: str = ""
    bases_en: str = ""
    temario: list[str] = field(default_factory=list)

    def a_dict(self) -> dict:
        return asdict(self)
