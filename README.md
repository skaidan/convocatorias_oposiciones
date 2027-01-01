# convocatorias_oposiciones

Busca cada día plazas públicas de informática en los boletines oficiales de España y
genera un informe solo con lo que no había salido antes.

**Tu perfil** está en `convocatorias/perfil.yaml`: grupos a los que puedes optar, lenguas cooficiales que puedes acreditar y,
si quieres ordenar por distancia, de dónde quieres estar cerca (`cerca_de`). El informe pone arriba lo
que encaja y avisa de lo que no, sin ocultar nada. Es orientativo: manda lo que digan las bases.

**Cobertura actual: 20 de 63 boletines**: BOE, Andalucía, Aragón, Canarias, Castilla y León, Comunitat Valenciana, Extremadura, Murcia,
País Vasco, Alicante, Ávila, Cádiz, Castellón, Córdoba, Gipuzkoa, Granada, Huelva, Sevilla, Soria y Valencia. Además, el CIDO, que
recopila procesos selectivos de toda Cataluña: no responde a GitHub Actions, así que solo se consulta al lanzarlo desde tu ordenador. Falta
probarlo entero:

```bash
python lanzar.py --sincronizar --fuente cido
```

También mira las webs de empleo de tres ayuntamientos: Málaga, Almería y Granada (esta, solo desde tu ordenador: rechaza a GitHub). Ahí salen bolsas que pueden no llegar a los boletines que se leen.

Fuera de los boletines lee también:

- Los **puestos temporales del Servicio Andaluz de Salud**, que solo salen en su web y dan 5 o 10 días hábiles.
- Los contratos de FIBAO (investigación sanitaria).
- **Empresas, fundaciones y centros de investigación públicos** (Tragsa, Ineco, Navantia, FISEVI...), con los datos abiertos de
  [Empleo Público Abierto](https://alertapublica.es/) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.es)). Es un recopilador no oficial y no trae
  los requisitos: la ficha enlaza la oferta oficial, que es donde hay que inscribirse.

**El programa respeta el `robots.txt` de cada web**, el fichero donde se pide qué no deben leer los programas:

- Sí usa las API de datos abiertos que el BOE y la Junta de Castilla y León ofrecen para reutilizar sus boletines.
- No lee Illes Balears, Castilla-La Mancha, Girona, Las Palmas ni Toledo. El informe enlaza sus webs para mirarlas a mano.
- En Comunitat Valenciana, Alicante y Huelva lee los títulos, pero no abre los documentos. Puede perder plazas cuyo título no diga que son de informática.

El resto está catalogado y pendiente; cada informe lista lo que no ha consultado.
El plan está en [ROADMAP.md](ROADMAP.md).

## Uso

Necesitas Python 3.10 o posterior y el código. En cualquier máquina:

```bash
git clone https://github.com/skaidan/convocatorias_oposiciones
cd convocatorias_oposiciones
python lanzar.py                       # informe de ayer y hoy
```

La primera vez crea un entorno en `.venv` e instala las dependencias. En algunos sistemas el comando es `python3`.

```bash
python lanzar.py --sincronizar         # comparte el histórico entre máquinas
python lanzar.py --fecha 2026-12-30    # otro día de referencia
python lanzar.py --desde 2026-12-01 --fuente boe   # relee un periodo
python lanzar.py --fuente boe          # una sola fuente
python lanzar.py fuentes               # lista de boletines y su estado
python lanzar.py sondear               # qué boletines pendientes responden
```

**Si usas varias máquinas**, pon siempre `--sincronizar`: trae el histórico de GitHub antes de buscar y sube
el informe al terminar. Sin esa opción, cada máquina lleva su propia cuenta de lo ya visto. Necesita permiso de escritura en el repositorio.

Para las pruebas: `pip install -r requirements.txt pytest` y `python -m pytest`.

Con `--fecha`, añade `--no-guardar` si solo quieres probar: así no cambia el histórico.

- `informes/`: un informe por ejecución, en Markdown y JSON.
- `datos/historico.json`: lo ya mostrado y hasta qué día se ha leído cada fuente. Si se borra, todo vuelve a ser nuevo.

El flujo `.github/workflows/diario.yml` lo ejecuta a diario y guarda el resultado en el repositorio. Es opcional: `lanzar.py` hace lo mismo sin gastar cuota de Actions.

## Cómo decide

1. Lee los sumarios de ayer y hoy. Si una fuente falló, retrocede hasta el día que falta (máximo 15).
2. Abre cada anuncio de empleo. En el BOE los títulos locales solo dicen «proveer varias plazas».
3. Busca un *puesto* de informática, no la palabra suelta. Los casos dudosos van a «A revisar a mano».
4. Extrae plazas, grupo, turno, sistema, titulación, plazo y temario. Lo que no encuentra lo deja vacío.
5. Descarta lo que ya está en el histórico.

## Límites

- El fin de plazo es una **estimación** con festivos nacionales. Compruébalo siempre en las bases.
- El BOE no suele traer temario ni requisitos de las plazas locales: están en el boletín provincial o autonómico que se indica en «Bases completas en».
- El RSS de Ávila solo trae el último boletín: si un día no se ejecuta, ese boletín se pierde.
- Murcia se lee por RSS, que solo trae el último boletín: si un día no se ejecuta, el informe avisa de que ese día no se leyó.
- La Comunitat Valenciana, Alicante y Valencia necesitan un navegador invisible. Se usa Chrome o Edge si están instalados; si no, se descarga Chromium la primera vez.
- Los PDF escaneados no se leen; aparecen como error en la tabla de cobertura.

## Añadir un boletín

Si su sumario es HTML con encabezado, título y enlace, basta con configurarlo en
`convocatorias/fuentes.yaml` (las opciones están explicadas en `adaptadores/html.py`; mira `bocyl`, `doe` o `boib`). Si tiene RSS, mira `boc-canarias` o `bop-avila`.
Si no, crea un adaptador en `convocatorias/adaptadores/`.
