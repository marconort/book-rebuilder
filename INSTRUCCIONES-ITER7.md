# INSTRUCCIONES — iteración 7 (tras la auditoría externa de las pruebas D16)

**Para:** sesión Constructor · **Base:** rama `vibe/bookrebuilder-pruebas16-17-fe9118` (HEAD actual) ·
**Referencias:** `AGENTS.md`, `instrucciones.md`, `EVALUACION_EXTERNA.md` (PR #2, §1-§10)
**Reglas de siempre:** un fix por commit con su test; suite + `ruff check` + `ruff format --check` en verde antes de cada push; no romper lo verde (portadas D15, drag&drop GUI, ocrmypdf, D14, regresión de estilos/tokens, `test_docmodel_e2e`); criterio conservador ante la duda.

## Verificado en verde (no lo rompas)

1. **D14 índice**: guías de puntos detectadas en imagen, borradas antes del OCR, dibujadas como puntos reales; números anclados. El Klein sin capa reduce ahora **92 %** (antes 85 %) con el índice funcional.
2. **D16 rehusar capa + re-OCR con idioma correcto funciona**: sobre el Vidal (francés, años 20, capa previa de origen), el rechazo de capa y re-OCR con `-l fra` produce **1.567 palabras, fuente por métrica con puntuación 0,155** (antes 0,625), 4/4 páginas, −86 % y ninguna revisión pendiente. La decisión por página está anotada en el informe.
3. **Reparación de cabeceras cuando la plantilla es correcta**: `'12 La doctrina del sboct' -> '12 La doctrina del shock'` sigue funcionando.
4. Limpieza de cabecera con dígitos intactos en la mejor ejecución (`'Agradecimientos 17'`).

## Defectos medidos en esta ronda — corregir en este orden

### R1 (crítico) — La reparación de cabeceras CORROMPE cabeceras correctas

Medido sobre el Klein sin capa:

- reconstruido2 p8: `'18 La doctrina del shock'` (**correcta**) → reparada a `'18 La doctrina del shocé'`.
- reconstruido2 p6: `'16 La doctrina del shore'` → `'16 La doctrina del shocé'` (el "shocé" no existe en el libro).
- reconstruido3 p8: `'18 La doctrina del shock'` (correcta) → `'18 Lu doctnna del shock'`.
- reconstruido3 p3: `'12 La doctrina del shbocé'` → `'12 Lu doctnna del shock'` ("Lu doctnna" no existe en NINGUNA cabecera real).

La plantilla se está aprendiendo de cabeceras garbled y luego "repara" cabeceras buenas hacia la plantilla mala, e incluso fabrica tokens intermedios inexistentes.

**Fix obligatorio:**
1. **Jamás reparar una cabecera que ya casa con la plantilla confirmada** (tras normalizar el número). Si la distancia de edición con la plantilla es 0-1, no hay nada que reparar.
2. La reparación **solo puede producir tokens que existan en las cabeceras confirmadas** de la sección ("Lu", "doctnna" → prohibidos de entrada).
3. Plantilla de sección = solo cabeceras **confirmadas** (≥2 páginas coincidentes tras normalizar el número). Si no hay quórum, no hay plantilla, y una cabecera dudosa va a imagen (como ya hace el Vidal).
4. Sanidad post-reparación: si el resultado no casa con la plantilla confirmada, no se acepta; se conserva la imagen de la región.
5. Test de regresión: cabecera correcta que coincide con plantilla → se deja tal cual; cabecera garbled → se repara SOLO con tokens de la plantilla; tokens ajenos → rechazo.

### R2 (crítico) — Reducción negativa: el archivo de salida crece un 130 %

`vidal-extracto-reconstruido2`: origen 0,43 MB → salida 0,99 MB (**−130 %**). Causa medida: **24 recortes de región que suman ~920 KB** (5-8 por página, ~230 KB/página de recortes sobre un escaneo que cuesta ~100 KB/página entera). Hipótesis más probable: los recortes se toman de un render reescalado (p. ej. al eliminar la capa o al re-renderizar la página al dpi de trabajo) y se JPEG-codifican sin devolverlos a la resolución de la fuente.

**Fix obligatorio:**
1. Un recorte de región **nunca puede salir a más dpi que la imagen fuente de la página**; downsampling obligatorio al dpi nativo del escaneo.
2. Presupuesto: la suma de recortes de una página no puede superar una fracción (p. ej. 50 %) del peso que esa página tiene en el original; si lo supera, la página entera va a imagen completa.
3. Alarma global: si `dst_bytes > src_bytes`, el informe debe explicarlo (qué páginas y por qué) — nunca un −130 % silencioso.
4. Test: escaneo de baja resolución con capa → salida estrictamente menor que la entrada; recortes ≤ dpi fuente.

### R3 (alto) — La limpieza de cabecera pierde dígitos y conserva basura

reconstruido/2 del Klein, p7: la limpieza dejó `'Agradecimientos .-.'` — el **17 desapareció** y quedaron tokens de pura puntuación. La misma página en reconstruido3 salió `'Agradecimientos 17'` (correcto): la limpieza es inestable entre ejecuciones.

**Fix:** la limpieza conserva SIEMPRE los dígitos (regla que ya existe en el saneado); los tokens compuestos solo de puntuación se eliminan; si tras limpiar quedan menos dígitos que en el original, la limpieza se rechaza. Test con la cabecera `Agradecimientos .-.17` → `Agradecimientos 17`.

### R4 (alto) — El informe no anota el idioma detectado (D16.2 incompleto)

Ninguno de los 6 informes menciona el idioma detectado ni el modelo usado en el re-OCR, pese a que el re-OCR del Vidal funcionó (francés). El informe debe decir, por documento: **"idioma detectado: fra (puntuación X sobre Y; capa usada para la detección / mini-OCR)"** y qué modelo se pasó a tesseract/ocrmypdf. Sin esa línea, la detección es inverificable y el usuario no puede distinguir un re-OCR bueno de una casualidad.

### R5 (medio) — Confianza 100,0 falsa con motor ocrmypdf

reconstruido/2 del Klein muestran **confianza media 100,0 con cabeceras garbled** ('doctnna', 'shocé'): ocrmypdf no reporta confianza real y el 100,0 uniforme hace creer a puertas y usuario que todo está perfecto. El informe debe decir "confianza no disponible (motor ocrmypdf)" y **ninguna puerta de calidad puede basarse en esa confianza**; las puertas del ocrmypdf son las geométricas/de plantilla/tokens, no la confiana numérica.

### R6 (medio) — Verificación pendiente

Confirma el estado de `test_docmodel_e2e` (la regresión `Cabecera5` del informe anterior: espacio entre spans contiguos). Si sigue roja, va ANTES que todo lo demás: bloquea el merge de la rama.

## Criterios de aceptación de la iteración (los medirá la evaluación externa)

1. Klein sin capa: cabeceras pares `16/18 La doctrina del shock` **idénticas a las confirmadas**; ninguna cabecera correcta alterada; `'Agradecimientos 17'` estable entre ejecuciones.
2. Vidal con capa: salida estrictamente menor que 0,43 MB; recortes ≤ dpi fuente; informe con idioma detectado y decisión por página.
3. Los 6 casos de la batería de capa: Klein con/sin capa, Naomi con capa buena, Vidal capa buena/rota/sin capa — informe siempre dice qué fuente de texto se usó por página y por qué.
4. Suite completa en verde, incluido `test_docmodel_e2e` y los tests de reparación de cabeceras nuevos.

## Entregables

Las 6 salidas regeneradas con los fixes (nómbralas `*-iter7.pdf`) + un commit por defect con su test + `DECISIONES.md` actualizado con qué se tocó y por qué en cada punto R1-R6.

---

## Informe de la evaluación externa — aplanado de fondo (R8), APLICADO YA (auditor externo)

**Contexto:** la técnica de "fondo blanco mejor que fondo amarillo" (flat-field) del hilo de DataHoarder se audito contra el código: el programa YA aplanaba el fondo para el OCR (`image_clean.whiten_background`), pero por **sustracción + normalización**, que aplasta trazos finos en papel muy tintado.

**Cambio aplicado** (commit aparte, suite en verde): `whiten_background` ahora usa **división por fondo estimado con mediana grande** (kernel ≥ página/40), que conserva la intensidad relativa de los trazos. Matices respetados: solo afecta a la imagen que va al OCR y a sus métricas de texto; la imagen nativa de portadas/recortes (D15) no se toca; el motor ocrmypdf recibe la página natural (ocrmypdf tiene su propio preprocesado `--remove-background`).

**Evidencia A/B medida (mismo motor en ambos casos):**

| Métrica | Antes (sustracción) | Después (división) |
|---|---|---|
| Klein ToC p3 (rapidocr, líneas) | 40 palabras, conf 96,4 | 40, conf 97,8 |
| Klein ToC p4 | 24 palabras | **26** (recupera 2 líneas) |
| Naomi (papel limpio) | conf 96,1 | conf 97,2 (sin regresiones) |
| Klein completo (salida) | 370 KB (92,6 %) | **198 KB (96,1 %)**; p3 del índice: 182 → 466 tokens (menos parcheo) |

**Nota para Claude:** no re-tocar `whiten_background` salvo evidencia; la suite (fixtures de sépia, filetes, estilos, leaders, portada) es la red de seguridad y pasa completa. El R2 (recortes reescalados) seguirá siendo necesario, pero este cambio reduce la CAUSA de los recortes: menos palabras ilegibles.

---

## Informe de la evaluación externa — motor PaddleOCR opcional (R9, "aplicación media"), APLICADO YA (auditor externo)

Estudio de PaddleOCR (github.com/PaddlePaddle/PaddleOCR, 95k estrellas) → nuevo motor plugable `--engine paddle` (extra `pip install ".[paddle]"`). **Sin cambiar el `auto`**: Tesseract sigue siendo la recomendación principal y el defecto.

**Hallazgos de integración medidos (todos resueltos en el código):**
1. PP-OCRv6 (el modelo unificado de 50 lenguas latinas, español/francés incluidos) casca con mkldnn activado en ruedas actuales de paddlepaddle (bug PIR) → motor con `enable_mkldnn=False`.
2. El detector pide ~9 GB de RAM sin límite de lado → `text_det_limit_side_len=960` fijo.
3. El pipeline pasa GRIS (2 canales) y PaddleOCR necesita 3 → conversión GRAY2BGR en `run`.
4. Algunas ruedas crean el modelo v6 pero predicen vacío → `_build` con SMOKE TEST real (v6 → v5 → error), que además documentó qué versión corre.
5. `paddleocr` arrastra `opencv-python` (no headless) → en docs de instalación del extra, instalar `opencv-python-headless`.

**A/B medido end-to-end sobre `klein-con_portada.pdf` (86 dpi, el caso más difícil de la serie), mismo pipeline:**

| Métrica | RapidOCR (post-R8) | **Paddle PP-OCRv6** |
|---|---|---|
| Confianza media | 97,3 | **99,4** |
| Páginas a revisar | [3, 4] | **ninguna** (primera vez en este libro con motor propio) |
| Header p3 | "del sboct" (requiere reparación por plantilla) | **"12 La doctrina del shock" limpio de origen** |
| Acentos | variables | **correctos** ("IRAK, SE CIERRA EL CÍRCULO: SHOCK DEFINITIV") |
| Peso de salida | 198 KB | 196 KB (igual; D14+R8 hacen su parte igual de bien) |
| Guías de puntos del índice | dibujadas por D14 | dibujadas por D14 (los tokens de puntos en la extracción son los REALES, no basura) |

**Recomendación registrada:** `paddle` queda como motor experimental para libros difíciles sin capa OCR (`--engine paddle`); más lento en CPU (~29 s/página en el sandbox) pero con la mejor lectura propia medida en el proyecto. `auto` sigue siendo tesseract→rapidocr. Cuando paddlepaddle estabilice v6 con mkldnn, re-medir velocidad.

**Nota para Claude:** no cambiar el defecto `auto` ni re-tocar `paddle_engine` sin evidencia; el smoke test de `_build` es la protección contra ruedas rotas.

---

## Informe R10 — índice "desastre": diagnóstico corregido con medición, fixes aplicados (auditor externo)

**Corrección honesta de mi diagnóstico inicial:** el tamaño 22,7 pt de las entradas del índice NO era el problema: medido el cuerpo entero del Klein sale a 22-25 pt y es GEOMETRÍA FIEL (el escaneo montó páginas de 26,5 cm con tipografía proporcional). El índice (22,7) es consistente con el cuerpo (22,4). Mi hipótesis "el medidor se engaña con el interlineado del índice" era errónea; el clamp queda como guarda defensiva.

**Los fixes aplicados y verificados:**
- **R10b** (`rebuild._draw_dots`): el paso de la guía nunca baja del ancho del punto (los puntos no se solapan ni hacen mancha). 
- **R10c** (`rebuild._leader_number_col_pt` + snap en `_place_leader_line`): columna derecha común (modal, clúster de 2 pt con >= 3 números; solo arrastra números a < 6 pt de la columna). **Medido: dispersión de bordes derechos 4,8 pt → 0,0 pt.**
- **R10a** (`pipeline._page_body_size_pt`): guarda — una página no puede medir fuera de [0,6, 1,6]× el cuerpo del documento (defensivo; en el Klein no dispara porque el tamaño era fiel).
- Verificación visual de la página del índice con motor paddle: puntos regulares sobre la línea base, columna única, sin parches. Suite 130 passed.

**El desastre que ve el usuario es OTRO y sigue abierto (R10d, prioridad para Claude):** con Tesseract, las páginas de índice acumulan 10-11 recortes de imagen por página (palabras de baja confianza conservadas como imagen) — a 86 dpi esos recortes se ven borrosos y pixelados junto al texto vectorial: ESO es el "desastre" que el usuario percibe (las páginas de cuerpo no tienen recortes y por eso están "muy bien"). Con el motor paddle no hay parcheo en ese libro. Fix R10d: en líneas de índice, re-OCR de la ENTRADA completa a resolución alta (el mecanismo de re-OCR de región ya existe: `_refine_footnote_region` es el patrón) antes de recurrir al recorte por palabra; listón: <= 2 recortes por página de índice.

---

## Evidencia del usuario (26 dic) — cierra el diagnóstico del índice y del `auto` con capa

**Klein sin capa (tesseract, con R10 ya aplicado):** la columna de números del índice sale PERFECTA (dispersión 0,0 pt — R10c verificado en la máquina del usuario). El "desastre" que ve el usuario queda aislado con número: **19 recortes de imagen** (8+7+4 en las páginas de índice, 6 más en el cuerpo) sobre un escaneo de 86 dpi → borrosos frente al texto vectorial → 1,18 MB de salida (−76,5 % solo). Referencia: el mismo libro con `--engine paddle` sale con **0 recortes en el índice y 196 KB** (−96,1 %). R10d (re-OCR de entrada completa a alta resolución en líneas de índice) queda con listón medible: **<= 2 recortes por página de índice con tesseract**.

**Vidal auto vs never (el hallazgo clave para D16):** el `auto` reusó la capa del Vidal y salió PEOR que `never` en todo, con el MISMO texto:

| | auto (reusa capa) | never (elimina capa + re-OCR) |
|---|---|---|
| Recortes de imagen | 7 (1-2 por página) | **0** |
| Peso | 290 KB (−32,5 %) | **58,9 KB (−86,3 %)** |
| Ajuste de fuente por métrica | 0,380 (malo) | **0,154 (bueno)** |
| Palabras | 1.569 | 1.567 (idéntico) |

**Causa raíz identificada:** la capa del Vidal tiene TEXTO correcto pero CAJAS desalineadas con la tinta real (por eso el pipeline acaba conservando 7 palabras como imagen y la métrica de fuente la puntúa mal: las cajas de capa no son cajas de tinta). La puerta actual solo mira el texto de la capa (tokens) y la da por buena.

**Fix D16.3 con criterio explícito para `auto`:** cuando hay capa, medir con la métrica de tinta (fontmatch) las palabras de la capa en 1-2 páginas de muestra Y las de un re-OCR de muestra de las mismas páginas: gana la fuente con MEJOR puntuación de tinta (empate o peor → se elimina la capa y se re-OCRa). **Test de regresión directo: `auto` sobre el Vidal debe producir exactamente lo que produce `never` (0 recortes, ≤60 KB, ajuste ≤0,2).** La métrica de tinta ya existe y ya discrimina (0,380 vs 0,154 medidos): es el árbitro natural entre capa y re-OCR.

---

## Informe R10d — re-OCR de entradas de índice, APLICADO YA (auditor externo)

`pipeline._refine_leader_entries`: antes de conservar palabras de baja confianza de una entrada como recortes de imagen (el "desastre" del índice: 8-7-4 parches borrosos de 86 dpi por página con tesseract), se re-OCRa la ENTRADA completa (recorte reescalado 3x con los puntos de guía ya borrados, psm 7 — el patrón de `_refine_footnote_region`). Solo se acepta si el re-OCR da >= 2 palabras (caja por palabra) y conf >= max(min_word_conf, 70); los motores de caja por línea (paddle/rapidocr) quedan excluidos por diseño (leían ese índice sin recortes). Si el re-OCR falla, la palabra cae al recorte como antes (criterio conservador intacto). Nota en el informe: "entrada(s) re-OCRada(s) a 3x".

- tests/test_refine_leader.py (3, con motor simulado): refinado con mapeo exacto al marco de página; fallo del re-OCR -> al recorte; motor de línea -> saltado.
- Suite 133 passed (4 fallos conocidos). Ruff/format limpios. E2e Klein sin regresión.
- **Verificación pendiente en la máquina del usuario (tesseract):** regenerar el Klein sin capa; listón R10d: <= 2 recortes por página de índice (antes 8-7-4) y el informe debe mostrar las entradas re-OCRadas.

**Queda para Claude (sin cambios):** R1-R6, D16.3 (árbitro de capa por métrica de tinta, con el test de regresión del Vidal ya definido en la sección anterior).

---

## Informe R11 — árbitro léxico + recompresión de fallback, APLICADOS (auditor externo)

A partir de los comentarios del usuario sobre `klein-r10d.pdf` (verificados contra el archivo):

**R11b — portada de 1 MB (bug real del usuario):** la portada del Klein caía por la vía de confianza baja, no por el detector de arte, y `insert_fallback_image` incrustaba el PNG nativo tal cual (1.023.608 bytes medidos). Ahora TODO fallback re-codifica PNG/bytes >200 KB a JPEG de trabajo (solo si queda más pequeño; los JPEG nativos pequeños van tal cual, fidelidad). Medido: portada → 145 KB JPEG.

**R11 — árbitro léxico** (`lexicon.py`, extra `pip install ".[lexicon]"`, pyspellchecker, Python puro ~1-2 MB, todo local): las palabras de baja confianza que EXISTEN en el diccionario (o dígitos/siglas) se aceptan como texto con conf >= 45. Medido en los ejemplos del usuario: "humana", "Estados", numerales 1-5 y números de página del índice caían al recorte siendo legibles; ahora entran como texto. `_recover_entry_number` acepta números recuperados con conf >= 45.

**Decisión de diseño vinculante (conservador):** NUNCA se corrige inventando. "aparevest" no está en el diccionario y NO se sustituye por "apartheid": los nombres propios también están fuera del diccionario y son válidos; una palabra inexistente sigue su camino de siempre (texto marcado o recorte). Solo se acepta lo que existe. La corrección activa (e→c con modelo de lenguaje) queda registrada como posible R12 con evidencia adicional.

- tests/test_lexicon.py (5): acepta reales/dígitos; nunca inventa ("aparevest" queda como está; "Flaherty" protegido); conf desastrosa no; PNG grande re-codificado; JPEG nativo intacto.
- Suite 138 passed (4 conocidos). Klein e2e: portada 145 KB JPEG, índice sin parcheo, 198 KB (−96,1 %).
- **Verificación en máquina del usuario (tesseract):** `pip install pyspellchecker` + regenerar Klein; listón: "humana"/"Estados"/numerales/números de índice como TEXTO, nota "árb. léxico: N palabra(s)..." en el informe, ≤2 recortes por página de índice, portada <200 KB.

---

## Informe R11c — rescate de tinta no reclamada, APLICADO (auditor externo)

Corrección de diagnóstico tras la verificación del usuario: `pyspellchecker` SÍ estaba instalado (venv 0.9.1) — el árbitro de palabras corría pero no encontraba nada que salvar. Causa real medida: **"humana", los numerales "1."-"5." y los números de página del índice no eran palabras de baja confianza — eran TINTA SIN PALABRA** (huecos "no reclamados": Tesseract ni siquiera devolvía una palabra ahí). El árbitro R11 solo puede aceptar palabras que existen.

**R11c (`pipeline._rescue_lost_regions`):** cada hueco no reclamado (las "palabra(s) que el OCR no pudo leer") se re-OCRa a 4x (psm 7, conf >= 45); si TODAS las palabras resultantes pasan el diccionario (o conf >= 85) se añaden a su línea como texto y el hueco desaparece; si no, el recorte de siempre (no se inventa). Nota: "árb. léxico: N palabra(s) no reclamada(s) recuperada(s) con re-OCR a 4x + diccionario".

- test en tests/test_lexicon.py (motor simulado): "humana" rescatada a su línea; "zzzqq" conserva el recorte.
- Suite 139 passed (4 conocidos). Klein e2e sin regresión (198 KB).
- **Verificación en máquina del usuario:** regenerar Klein; listón: "humana" y los numerales como TEXTO, nota de rescate en el informe, recortes de índice sustancialmente por debajo de los 7 actuales (solo deben quedar los huecos con basura real que el diccionario rechaza — p. ej. lecturas tipo "aparevest").
