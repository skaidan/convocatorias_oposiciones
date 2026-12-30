# Roadmap

Objetivo: no perder ninguna plaza pública de informática de municipios, diputaciones y comunidades autónomas.

## Dónde se publica

| Capa | Fuentes | Qué aporta | Estado |
|---|---|---|---|
| 1. BOE, sección II.B | 1 | Estado, universidades y el anuncio de las convocatorias locales, que suele abrir el plazo | Hecha |
| 2. Boletines autonómicos | 17 + Ceuta y Melilla | Plazas de cada comunidad. En las 7 uniprovinciales, también las locales | 2 de 19 |
| 3. Boletines provinciales | 43 | Bases completas (requisitos y temario) de ayuntamientos y diputaciones | 1 de 43 |
| 4. Tablones y sedes electrónicas | Miles | Bolsas, interinidades y contratos temporales que a veces no llegan a un boletín | Pendiente |
| 5. Empresas públicas, consorcios y universidades | Por inventariar | Personal laboral que se anuncia solo en su web | Pendiente |

Las direcciones de las capas 1 a 3 salen del directorio del BOE:
https://www.boe.es/legislacion/otros_diarios_oficiales.php

## Fases

### Fase 1. Base (hecha)
Lectura del BOE, filtro, extracción, histórico, informe de novedades y ejecución diaria.
Tres boletines más para probar los lectores genéricos de HTML y RSS.

### Fase 2. Boletines autonómicos
- [ ] Ejecutar `sondear` desde GitHub Actions para ver cuáles responden, cuáles bloquean y cuáles tienen RSS.
- [x] BOCYL, BOC (Canarias)
- [ ] Uniprovinciales, porque cubren también sus municipios: BOCM, BORM, BOPA, BOC (Cantabria), BOR, BON, BOIB
- [ ] Resto: BOJA, DOGC, DOGV, DOG, BOPV, BOA, DOCM, DOE, BOCCE, BOME

### Fase 3. Boletines provinciales
- [x] Córdoba
- [ ] Agrupar los 42 restantes por la plataforma que usan, para que un lector sirva a varios
- [ ] Empezar por los de más población: Barcelona, Valencia, Sevilla, Alicante, Málaga, Cádiz, Bizkaia, A Coruña
- [ ] OCR para los PDF escaneados

### Fase 4. Unir anuncios del mismo proceso
- [ ] Seguir «Bases completas en…» desde el BOE hasta el boletín provincial y traer requisitos y temario
- [ ] Agrupar bases, extracto del BOE, listas y exámenes en una sola ficha
- [ ] Avisar cuando un proceso conocido abre plazo

### Fase 5. Tablones municipales
- [ ] Inventario de sedes electrónicas y de la plataforma de cada una
- [ ] Un lector por plataforma, empezando por las más usadas y los municipios más grandes
- [ ] Webs de empleo de diputaciones, universidades y empresas públicas

### Fase 6. Calidad
- [ ] Medir aciertos: revisar a mano una semana completa y contar plazas perdidas y falsos avisos
- [ ] Probar un modelo de lenguaje para los casos dudosos y los temarios difíciles
- [ ] Aviso por correo o Telegram

## Criterio de «hecho» para cada boletín

1. Lee bien un día con publicación, un día sin ella y un día anterior.
2. Tiene una prueba con una muestra real.
3. Lleva una semana en el informe diario sin errores.
