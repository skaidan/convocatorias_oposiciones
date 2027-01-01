# Roadmap

Objetivo: no perder ninguna plaza pública de informática de municipios, diputaciones y comunidades autónomas.

## Dónde se publica

| Capa | Fuentes | Qué aporta | Estado |
|---|---|---|---|
| 1. BOE, sección II.B | 1 | Estado, universidades y el anuncio de las convocatorias locales, que suele abrir el plazo | Hecha |
| 2. Boletines autonómicos | 17 + Ceuta y Melilla | Plazas de cada comunidad. En las 7 uniprovinciales, también las locales | 8 de 19 |
| 3. Boletines provinciales | 43 | Bases completas (requisitos y temario) de ayuntamientos y diputaciones | 10 de 43 |
| 4. Tablones y sedes electrónicas | Miles | Bolsas, interinidades y contratos temporales que a veces no llegan a un boletín | Pendiente |
| 5. Empresas públicas, consorcios y universidades | Por inventariar | Personal laboral que se anuncia solo en su web | Pendiente |

Las direcciones de las capas 1 a 3 salen del directorio del BOE:
https://www.boe.es/legislacion/otros_diarios_oficiales.php

## Fases

### Fase 1. Base (hecha)
Lectura del BOE, filtro, extracción, histórico, informe de novedades y ejecución diaria.
Tres boletines más para probar los lectores genéricos de HTML y RSS.

### Fase 2. Boletines autonómicos
- [x] Ejecutar `sondear` desde GitHub Actions (resultado más abajo)
- [ ] Ejecutar `python lanzar.py sondear` desde una conexión en España y comparar
- [x] BOCYL (datos abiertos, texto completo), DOGV (solo títulos), BOC (Canarias), DOE, BOJA, BOA, BORM, BOPV
- [ ] **BOIB y DOCM: necesitan permiso o una vía oficial.** Los lectores funcionan, pero su robots.txt pide que los programas no los lean. Castilla-La Mancha: preguntar en datosabiertos@jccm.es. Baleares tiene un trámite de reutilización: https://www.caib.es/sites/opendatacaib/es/solicitud_de_datos/
- [ ] Cataluña: lector del CIDO comprobado con 75 procesos reales de su API (31/12/2026), falta lanzar el programa completo desde España. Ni el CIDO ni el DOGC responden desde GitHub Actions
- [ ] **BOCM (Madrid) y DOG (Galicia): necesitan actuación manual.** Sus webs no cargan desde el entorno de desarrollo, así que no se ha podido ver su formato. Hace falta que alguien abra el sumario de un día de cada una, lo guarde como página web y lo aporte para programar el lector
- [ ] Uniprovinciales, porque cubren también sus municipios: BOPA, BOC (Cantabria), BOR, BON
- [ ] BOR (La Rioja): su web responde a GitHub Actions con un control antibots y no ofrece RSS ni datos abiertos conocidos. No se intenta esquivar; buscar otra vía oficial
- [ ] BORM: leer también los suplementos
- [ ] Resto: BOCCE, BOME

### Fase 3. Boletines provinciales
- [x] Córdoba, Ávila, Soria, Alicante, Valencia, Sevilla, Granada, Gipuzkoa
- [x] Castellón y Huelva (solo ofrece el último boletín, y solo títulos)
- [ ] **Girona, Toledo y Las Palmas: necesitan permiso.** Los lectores funcionan, pero su robots.txt pide que los programas no los lean. Contacto de Girona: bop@ddgi.cat. Con el permiso, basta quitar `vetada: true` en fuentes.yaml y añadir la dirección a `CON_PERMISO` en red.py
- [ ] Alicante, Huelva y DOGV: pedir permiso para abrir también los documentos. El catálogo de la Generalitat Valenciana no ofrece el DOGV
- [ ] Barcelona: sus RSS de datos abiertos ya no existen. Sus procesos selectivos deberían salir en el CIDO
- [ ] Castilla y León: valorar también sus datos abiertos de empleo público, con plazas y fechas ya separadas (conjunto `convocatorias-de-empleo-publico`)
- [ ] Las Palmas: separar los anuncios dentro del PDF del boletín entero, para no perder los que no nombran el puesto en el título
- [ ] **Bizkaia y A Coruña: necesitan actuación manual**, como Madrid y Galicia. Bizkaia pide resolver un código de imagen y no se va a esquivar; A Coruña no carga desde el entorno de desarrollo. Hace falta el sumario de un día guardado como página web, o encontrar otra vía oficial
- [ ] Buscar más provincias con la plataforma de Sevilla y Granada: su lector (`opencms`) solo necesita la dirección
- [ ] León: necesita el lector con navegador, como Alicante; su web tarda mucho en cargar los anuncios
- [ ] Agrupar los restantes por la plataforma que usan, para que un lector sirva a varios
- [x] Cádiz (www.bopcadiz.es; la dirección antigua, .org, no responde)
- [ ] **Málaga, Jaén y Almería: necesitan actuación manual** (comprobado el 31/12/2026). Málaga pide demostrar que no se es un programa; Jaén y Almería rechazan la conexión, quizá por venir de fuera de España. No se intenta esquivar. Probar desde una conexión en España o pedir una vía oficial. Mientras, sus convocatorias llegan por los anuncios del BOE y el BOJA, pero no sus ofertas de empleo ni sus bolsas
- [ ] Ciudad Real: su robots.txt pide no leer los boletines (`/bops/`); necesita permiso. Albacete no responde
- [ ] OCR para los PDF escaneados

### Fase 4. Unir anuncios del mismo proceso
- [ ] Seguir «Bases completas en…» desde el BOE hasta el boletín provincial y traer requisitos y temario
- [ ] Agrupar bases, extracto del BOE, listas y exámenes en una sola ficha
- [ ] Avisar cuando un proceso conocido abre plazo

### Fase 5. Tablones municipales
- [ ] Inventario de sedes electrónicas y de la plataforma de cada una
- [x] Webs de empleo de los ayuntamientos de Málaga y Almería, y Granada solo desde un ordenador porque rechaza a GitHub Actions con un 403 (lector `tablon`)
- [ ] Ayuntamiento de Jaén: sede electrónica con JavaScript (`sede.aytojaen.es`, página `PTS2_EMPLEO`). Granada y Almería usan la misma plataforma, así que un lector serviría para más ciudades
- [ ] Diputación de Granada: portal `dipgra.convoca.online`; el 31/12/2026 se quedaba cargando sin mostrar la lista
- [ ] Diputaciones de Málaga (verificación antibots), Jaén y Almería (no responden desde fuera): sin vía por ahora
- [ ] Un lector por plataforma, empezando por las más usadas y los municipios más grandes
- [x] Puestos temporales del Servicio Andaluz de Salud (lector `sas`). Falta verlo funcionar en GitHub Actions
- [x] Empresas y fundaciones públicas, con los datos abiertos de Empleo Público Abierto (lector `empleo_abierto`). Falta verlo funcionar en GitHub Actions
- [ ] Webs de empleo de diputaciones y universidades

### Fase 6. Calidad
- [ ] Medir aciertos: revisar a mano una semana completa y contar plazas perdidas y falsos avisos
- [ ] Probar un modelo de lenguaje para los casos dudosos y los temarios difíciles
- [ ] Aviso por correo o Telegram

## Sondeo desde GitHub Actions (31/12/2026)

De los 59 boletines pendientes, responden 38 y fallan 21. Responder no significa que ya se puedan leer: falta configurar cada uno.

- **Sin respuesta (14):** BOPA, BOC (Cantabria), BON, BOCCE, Albacete, Badajoz, Barcelona, Burgos, Cádiz, Palencia, Pontevedra, Salamanca, Valladolid, Zaragoza
- **Acceso denegado, 403 (4):** Cuenca, Jaén, Málaga, Teruel
- **Certificado HTTPS que no valida (2):** Ciudad Real, Tarragona
- **Error del servidor (1):** Lleida
- **Con enlaces a RSS, los más fáciles para seguir:** BOIB, DOE, DOG, BOCM, Alicante, Ávila, León, Soria

Es posible que parte de los fallos sean bloqueos a servidores de fuera de España, y que desde una conexión doméstica respondan.

## Criterio de «hecho» para cada boletín

1. Lee bien un día con publicación, un día sin ella y un día anterior.
2. Tiene una prueba con una muestra real.
3. Lleva una semana en el informe diario sin errores.
