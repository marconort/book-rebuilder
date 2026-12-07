# AGENTS.md — BookRebuilder

Instrucciones del proyecto para cualquier sesión de trabajo (code/work) sobre este repo.
Versión original del brief en la conversación; esto es la versión operativa vigente.

## 1. Qué es BookRebuilder y qué NO es

Aplicación de código abierto para Linux que transforma **libros escaneados en PDF (páginas = imagen)**
en **PDF reconstruidos digitalmente**: cada página se reconstruye tipográficamente con texto
vectorial real colocado en las coordenadas originales detectadas por OCR.

Reglas innegociables:

- **NO** es un envoltorio de OCRmyPDF ni añade una capa de texto invisible sobre la imagen.
- **NO** convierte a EPUB ni redistribuye párrafos libremente: se conserva la geometría original
  (líneas, bloques, columnas, márgenes, encabezados, pies, números de página, notas a pie).
- **NO** elimina ilustraciones por accidente: si hay duda texto/imagen, se conserva la región original.
- **NO** se modifica nunca el archivo original (procesamiento en temporales, salida aparte).
- **NO** se envía nada a servicios externos: todo local (Tesseract local por defecto; otros motores
  opcionales y locales, p. ej. RapidOCR).
- La prioridad es la **fidelidad visual y de contenido**, no el tamaño. Nunca sacrificar fidelidad
  por reducir bytes. Una página de baja confianza OCR se conserva como imagen antes que imprimir
  texto dudoso.

## 2. Objetivo del PDF de salida

Mismo número de páginas y dimensiones exactas que el original; texto seleccionable/buscable/copiable;
fuentes embebidas (subset); ilustraciones como recortes optimizados en su posición; metadatos copiados;
sin almacenar la foto completa de páginas de texto. Modos: `conservative` / `balanced` / `aggressive`.

## 3. Tipografía: flexibilidad para parecerse al original

Objetivo: que la página reconstruida sea lo más parecida posible a la original, también en la
**forma de las letras**, no solo en la posición.

- **Selección automática de la fuente más parecida**: además de `--font` (fuente global) y
  `--font-headings` (títulos), el sistema debe poder **elegir por página/bloque la fuente
  instalada cuya métrica se parezca más al escaneo**: comparar el ancho medio de glifo y la altura
  de x de las cajas OCR contra las métricas reales de las fuentes candidatas (via fontconfig/PyMuPDF)
  y quedarse con la mejor. Cadena por defecto: Noto Serif → Liberation Serif → EB Garamond → DejaVu Serif.
- **Fuentes distintas por sección**: título/cabeceras pueden usar otra familia que el cuerpo si
  la métrica lo indica; configurable por CLI y GUI.
- **Cuidado con el formato de la fuente** (reglas duras):
  - Nunca deformar glifos: no aplicar escalado horizontal/vertical no uniforme.
  - El ajuste de tamaño por anchura de línea (width-fit) solo en títulos y con clamp estricto
    (±30 %); el cuerpo usa la mediana de página cuantizada (sin ruido línea a línea).
  - Estilos: negrita por palabra con umbrales estrictos (doble contraste de trazo); cursiva SOLO
    por línea (sesgo del borde izquierdo de toda la línea vs mediana de página). El slant por
    palabra está invertido empíricamente (PR #2): nunca usarlo. Limitación conocida: cursivas
    incrustadas en párrafo recto quedan como redonda. Spans con espacio real entre ellos.
  - Fuentes siempre **embebidas y subseteadas** (Type0/Identity-H vale) para portátilidad.
- Si ninguna fuente instalada se parece, se usa la de la cadena por defecto y se anota en el informe.

## 4. Arquitectura (motor único compartido por CLI y GUI)

```
bookrebuilder/
├── cli.py            # CLI argparse (entry point `bookrebuilder`)
└── core/             # ÚNICO motor — la GUI importa esto mismo, nada de duplicar lógica
    ├── config.py     # JobConfig, presets de modo/calidad, rangos de páginas, TOML
    ├── model.py      # dataclasses: RawWord/Line/Block/PageLayout/FigureRegion/PageResult/Report
    ├── pdf_analyzer.py  # páginas, dimensiones, rotación, dpi, color, texto existente, vacías
    ├── renderer.py   # imagen embebida nativa o render a DPI; conversión px↔pt; ensure_min_dpi
    ├── image_clean.py   # deskew, blanqueado de fondo, denoise, máscara binaria
    ├── ocr/          # OcrEngine protocol + tesseract (TSV, por defecto) + rapidocr (opcional)
    ├── layout.py     # palabras→líneas→bloques, orden de lectura por nº real de columnas,
    │                 #   estilos (negrita por trazo/palabra, cursiva solo por línea), filetes,
    │                 #   clasificación título/cabecera/pie/nota/nº página
    ├── figures.py    # figuras = tinta no reclamada por OCR; se descartan las de aspecto de
    │                 #   texto, sólidas (manchas) y de borde
    ├── fonts.py      # fontconfig + escaneo de dirs; cadena Noto Serif→Liberation→EB Garamond→DejaVu
    │                 #   (fc-match exige que la familia devuelta sea la pedida: nunca sustitutas)
    ├── fontmatch.py  # familia y tamaño por métricas de TINTA de los glifos vs cajas OCR
    ├── progress.py   # ETA suavizada (ventana móvil) compartida por CLI y GUI
    ├── rebuild.py    # colocación geométrica línea a línea (x, baseline) con spans por estilo,
    │                 #   tamaño de cuerpo cuantizado a la mediana, filetes como vectores,
    │                 #   figuras embebidas, fallback de región/página a imagen
    ├── quality.py    # umbrales de confianza; páginas/regiones a revisar
    └── pipeline.py   # orquestación, prefetch paralelo del OCR, re-OCR de cabeceras/notas,
                      # progreso por fase, cancelación, subset de fuentes, escritura atómica,
                      # informe final (incluye tipografía elegida)
gui/                  # PySide6 (Fase 4): main_window, settings (-> JobConfig), preview
                      #   (comparación sincronizada), worker (run_job en QThread)
```

Principio clave de la reconstrucción geométrica: cada línea OCR se dibuja como texto real en su
posición original (x = inicio de línea, y = baseline estimada); el tamaño de cuerpo se cuantiza a la
mediana de página (el ajuste por anchura solo en títulos); los spans de estilo llevan espacio real
entre ellos para que el texto siga siendo buscable.

## 5. Interfaces

- **CLI** (estilo OCRmyPDF): `bookrebuilder libro.pdf -o out.pdf [--language spa] [--engine auto]
  [--font "EB Garamond"] [--mode balanced] [--quality medium] [--pages 1-50] [--ocr-dpi 300]
  [--placement line|word|block] [--preview] [--batch dir -o dir] [--config job.toml] [-j N]`.
  Barra de progreso con ETA suavizado, códigos de salida 0/1/2.
- **GUI** (Fase 4, ✅ `bookrebuilder-gui`): PySide6, mismo `core.pipeline` con los mismos `JobConfig` y callbacks.
  Debe incluir: drag&drop, selección de salida, info del original, ajustes (idioma, motor, fuente,
  modo, calidad, conservación de ilustraciones, umbrales), **vista previa comparativa
  original|reconstruido con zoom y navegación**, progreso por fase con ETA, e informe final.

## 6. Calidad y seguridad

- Umbrales de confianza configurables (`--min-confidence`, `--page-min-confidence`); registro de
  errores OCR; páginas/regiones de baja confianza → imagen + marcar "REVISAR" en el informe.
- Re-OCR de cabeceras/pies/nº de página/notas a 3× (psm 7) y de palabras con glifos raros a 4× (psm 8);
  si no mejoran, la región queda como imagen (fallback por región).
- El informe final debe indicar: tamaño original/final, % de reducción, páginas procesadas,
  con problemas OCR, ilustraciones conservadas y páginas que requieren revisión.
- Nunca se borra información del original; la salida se escribe en temporal y se mueve al destino.

## 7. Licencias y atribución

- Proyecto bajo **MIT** (ver `LICENSE`).
- `NOTICE`: código/ideas adaptados de **scan2pdf** (MIT, github.com/chen3feng/scan2pdf) — mantener
  atribución. **pdfclean** (github.com/killerwolf/pdfclean) NO tiene licencia: solo inspiración,
  código reimplementado de forma independiente, nunca copiar.
- Si cambias la licencia del proyecto, decide explícitamente con el propietario; por defecto MIT.

## 8. Pruebas

- `pytest` (los tests generan PDF escaneados sintéticos: texto→imagen con ruido/amarilleo).
- Suite obligatoria: config/rangos, parseo TSV, layout (líneas/columnas/filetes/cursiva/negrita),
  figuras (rechazo de texto/sólidos/borde), geometría px↔pt, e2e (páginas y dimensiones idénticas,
  texto seleccionable, original sin modificar, fallback a imagen).
- Tests de regresión fijos (no romperlos): página plana con <1 % de palabras estiladas;
  tokens extraídos ≥ 80 % de palabras OCR (texto buscable); nº de páginas preservado 1:1.
- Fixtures de validación externas: extractos de libros reales (p. ej. el de Naomi Klein usado en
  las evaluaciones) con métricas: geometría (mediana/p90 distancia), CER manual, % estilos falsos,
  filetes presentes, cabeceras == plantilla.

## 9. Estilo de código y entrega

- Python ≥ 3.11, type hints, docstrings en español, sin comentarios inline sueltos.
- `ruff check` y `ruff format --check` limpios antes de cada commit; `pytest` en verde.
- Trabajo por fases (1 investigación ✅, 2 prototipo CLI ✅, 3 validación ✅, 4 GUI ✅ (v0.2.0),
  5 optimización en curso, 6 distribución pendiente).
- Entrega: rama `vibe/<slug>-fe9118`, PR en borrador contra `main` (PR #1 existente); no hacer
  push a `main` ni force-push; no crear repositorios nuevos.
- Rendimiento: perfilar antes de optimizar (>94 % del tiempo está en motores nativos: OCR ~60 %);
  apalancas: `-j` (workers = núcleos), `--ocr-dpi`, limpieza/figuras a resolución nativa.
  No reescribir en Rust salvo un módulo puntual vía PyO3 si el perfil lo demuestra.

## 10. Estado actual (última actualización: pasos 0-5 + Tarea 5 + justificación + 3 hotfixes post-prueba7, PR #1)

Pasos 0-3 aplicados sobre la segunda auditoría (PR #2, `EVALUACION_EXTERNA.md` §5-8 + Apéndice B),
un commit por paso con suite verde: Paso 0 fixture `tests/verificar_salida.py` (Apéndice B v2
verbatim) + test de integración; Paso 1 gating de SALIDA en `evaluate_page` ("text" exige 0 barras
fuera de la zona de notas (y > 80 %), estilos de cuerpo dentro de umbral min(20, 15 %) y tokens vs
propio OCR >= 80 %; si no -> `image_fallback` + REVISAR); Paso 2 `detect_rules` a prueba de serifs
(relleno > 50 % del bbox, exclusión por SOLAPE real con bboxes de línea, ancho mínimo relajado a
2 % para componentes casi sólidos >= 90 %); Paso 3 cursiva SOLO por línea (`_line_slant` de toda la
línea vs mediana de página), eliminado todo residuo de slant por palabra (invertido empíricamente).
Limitación conocida: cursivas incrustadas en párrafo recto quedan como redonda; Paso 4 plantillas
de cabecera por paridad (`core/headers.py`): pre-pasada OCR de la franja superior (y<12 %) de hasta
8 páginas, voto mayoritario por paridad (dígitos->n), offset = mediana(nº cabecera - índice);
cabecera que no casa -> región a imagen; forma ok pero número mal -> corregido a índice+offset;
nº de página == índice+offset comprobado; Paso 5 nota al pie como región: re-OCR del recorte
completo (3x, psm 6) con fallback a imagen si falla, bloque único de nota ordenado solo por y y
siempre al final del orden de lectura; Tarea 5: `core/docmodel.py` — pre-pasada que OCRa hasta 8
páginas muestreadas (resultados reutilizados en el bucle principal, sin re-OCR) y produce el modelo
del documento: plantillas de cabecera/folios, tamaño de cuerpo GLOBAL (mediana de la muestra) para
la clasificación y caja de texto común (márgenes, en fracciones de página); los filetes solo se
aceptan por POSICIÓN (zona de notas y > 80 %, dentro de la caja, encima de un bloque de letra
menor) además de por densidad/aislamiento. El modelo registra su propia confianza y las páginas
que lo contradigan son excepciones justificadas (región a imagen), nunca se fuerza la plantilla.
Justificación: las líneas de cuerpo que llegan al borde derecho común (percentil 90 de x1)
se colocan palabra a palabra en sus x OCR originales (placement=word sin width-fit), así el
borde derecho queda recto como en el original; las líneas finales de párrafo usan colocación
de línea con espacios reales entre spans. **Guardia anti-soldadura (R2)**: la colocación palabra
a palabra SOLO se usa si cada palabra renderizada cabe en el hueco hasta la x0 de la siguiente
con margen >= medio espacio (`_word_gaps_ok`); si no, la línea se coloca completa con espacios
reales, porque si la fuente es más ancha que los huecos del OCR el extractor suelda tokens
('fueronnuestrohogar') y el PDF deja de ser buscable. low_ratio alto pasa a nota REVISAR
(no fallback). La CLI escribe un sidecar <salida>.informe.txt con las notas por página.

Hotfixes post-prueba7 (eval. externa: p2/p6/p8 en fallback a imagen pese a OCR sano, y
p3/p4/p5/p7 con 66-76 % de tokens por soldadura):
- **Puertas de SALIDA reparan in situ, nunca tiran la página a imagen completa**
  (`quality.repair_output_gates`): barras fuera de la zona de notas se RETIRAN del layout (nunca
  se dibujan barras no confirmadas), estilos de cuerpo sobre el umbral se quitan conservando los
  primeros N runs, similitud de tokens baja -> solo nota REVISAR. La referencia de tokens excluye
  palabras con conf < `LOW_CONF_FLOOR` (imposibles de colocar). El fallback a imagen completa
  queda solo para entrada irrecuperable (0 palabras o confianza media < umbral) o >90 % de líneas
  en fallback de región. La página siempre se reconstruye como texto y queda marcada REVISAR.
- **`_place_block_reflow` devuelve bool**: `insert_textbox` con retorno < 0 no dibuja NADA y la
  simulación de `_wrap_height` no coincide con el ajuste real; ahora se reintenta reduciendo fs
  y, si aun así no cabe, `rebuild_page` coloca las líneas del bloque una a una (antes un bloque
  con una línea de geometría rota podía quedar en 0 palabras).
- **Justificación sin soldadura** (post-prueba8): en modo palabra cada palabra se inserta con un
  ESPACIO FINAL REAL (`w.text + " "`) — medido con pymupdf: sin glifo de espacio la extracción
  suelda tokens incluso con hueco de +0,5 pt; con espacio final se separan siempre, aun con
  solape. `_word_gaps_ok` solo exige que el solape no supere ~5 % del tamaño de fuente
  (invisible; el caso medido en prueba7 era -0,9 pt a 18 pt). Si el solape es grande, la línea
  va con colocación completa y espacios reales.
- **Reutilización de la capa OCR existente** (post-prueba9, p. ej. entradas de ocrmypdf): si la
  página tiene texto invisible (render mode 3) con >= 30 palabras (`--reuse-ocr-layer auto`,
  defecto), el motor usa esa capa como OcrPage (conf 100, coordenadas pt→px del espacio ocr_dpi)
  y NO lanza OCR sobre la imagen: el texto es el de la capa ("Mandela", no "Mandcla") y se
  ahorra el OCR por página. `always` reutiliza con >= 10 palabras; `never` siempre re-OCR.
  `ocr_from_pdf_layer` redondea las coordenadas a int. Se aplica también en la pre-pasada del
  modelo del documento. Con capa reutilizada, `_refine_line` nunca la maquilla (conf 100).
- **Calibración global de ancho del cuerpo** (post-prueba9, margen derecho): un ÚNICO escalar por
  página (`_calibrate_body_width`, mediana de ancho original/renderizado en líneas de **body** con
  >= 4 palabras, clamp [0,90, 1,12]) para que las líneas completas terminen en el borde derecho
  original aunque la fuente digital difiera en ancho de la del escaneo, SIN ruido de tamaño
  línea a línea.
- **Motor OCR `ocrmypdf`** (`--engine ocrmypdf`, post-prueba10): la imagen se envuelve en un PDF de
  una página a 300 dpi, se ejecuta `ocrmypdf` (su preprocesado: deskew/limpieza/umbralado) y se
  extrae la capa invisible resultante con coordenadas vía `ocr_from_pdf_layer` (pt→px a 300 dpi).
  `psm` se pasa con `--tesseract-args` si la versión lo admite (reintento sin él). Sin binario,
  error claro. Motores disponibles: `auto` (tesseract si está, si no rapidocr), `tesseract`,
  `rapidocr`, `ocrmypdf`.
- **Cabeceras limpias con plantilla cruda** (post-prueba10: '20 ~=La doctrina del shock'): `_shape`
  usa `[^\W_]+` (la basura tipo '~—_—' ya no rompe la comparación) y el modelo guarda la plantilla
  cruda más votada por paridad; una cabecera con veredicto ok/fix_number se reconstruye desde esa
  plantilla limpia con el número esperado (índice + offset).
- **Notas a pie con tamaño propio** (post-prueba10): `_classify` las detecta también por marcador
  (`* † ‡ 1. 2)` aunque la altura de caja sea igual a la del cuerpo — las capas de ocrmypdf tienen
  alturas uniformes; `_place_line` les asigna su propio tamaño (clamp [50 %, 100 %] del cuerpo) en
  vez del cuantizado del cuerpo.
- **Cursiva por proyección vertical** (post-vidal-prueba3): `_line_slant` mide el sesgo
  esquivando la línea por cada ángulo y maximizando la concentración de la proyección en columnas.
  El método anterior (borde izquierdo por fila) daba **falsas cursivas con acentos y versales**
  (en vidal-prueba3: 4 líneas rectas marcadas, pendientes hasta −1,1). Medido: recto con acentos →
  θ≈0; cursiva real → θ≈0,2-0,3. Umbral `θ >= max(0,15, mediana_página + 0,10)` y se excluyen
  líneas en versales (>90 % mayúsculas). Verificado: vidal 0 cursivas (antes 4 falsas), naomi p7
  sigue detectando las reales (Commanding Heights...).
- **Cursiva incrustada por palabra + calidad de capa OCR** (post-vidal-prueba4): `mark_italic`
  marca también palabras sueltas en líneas rectas con la misma proyección vertical (umbral
  `max(0,10, θ_línea+0,05)`, h≥8, len≥3) — arregla el D10 ("geographisch-statistische" ya sale en
  cursiva; 0 falsas en páginas rectas). Y `layer_quality()` puntúa la capa OCR existente (fracción de
  tokens alfanuméricos); si puntúa < `ocr_layer_min_quality` (defecto 0.80, flag
  `--ocr-layer-min-quality`) se **descarta y la página se re-OCRea** con el motor elegido. Motor
  `ocrmypdf` (`--engine ocrmypdf -l fra`) para escaneos difíciles: usa el preprocesado de ocrmypdf.
- **Fix vidal-2** (post-vidal-prueba2): (a) las líneas "llenas" se colocan palabra a palabra
  **re-justificadas** (`_word_layout`): el slack (ancho original − suma de anchos renderizados) se
  reparte en gaps uniformes → borde derecho EXACTO con cualquier fuente (con x OCR fijas el borde
  dependía del ancho del último glifo y quedaba corto/pasado según la fuente). Cada palabra lleva
  espacio final real (tokens nunca soldados); si la fuente es más ancha que la línea (slack
  negativo) → línea completa con espacios. (b) `apply_header_model` se ejecuta SIEMPRE: sin quórum
  de plantilla sanitiza cabeceras/pies/números (`_sanitize_header_lines`, `_clean_text` quita
  `~=`, `_` suelto: `_ 21` → `21`). Verificado en vidal: 4/4 rebuilt, 0 REVISAR, full-right
  82-97 % (== entrada), cabecera p3 limpia. Notas al pie: clamp [0,6, 1,0]× cuerpo.
- **Fix vidal** (post-vidal-prueba1): la puerta de tokens de SALIDA usa multiconjunto
  (`_token_multiset_ratio`), insensible al orden — el orden del layout puede diferir del orden
  crudo del OCR (cabecera al final) y no es pérdida de texto (en vidal daba falsos REVISAR al
  1-8 % con todas las palabras presentes). Y `_detect_column_boundaries` solo acepta una columna
  si hay ≥ 3 líneas y ≥ 15 % a AMBOS lados del hueco: en páginas de una columna con sangrías
  detectaba columnas fantasma que reordenaban la lectura. Verificado sobre
  `vidal-extracto-ocr.pdf`: boundaries=[], ratio=1.00, 4/4 sin REVISAR.

Rama `vibe/bookrebuilder-fase2-fe9118`, PR #1 (borrador) en github.com/marconort/book-rebuilder.
Base: `7da8947` (soporte entrada ocrmypdf). Tras la auditoría externa (rama
`vibe/informe-evaluacion-externa-a89b75`, doc `EVALUACION_EXTERNA.md`) se aplicaron los fixes
H1-H6 uno a uno con batería (37 tests + ruff): H4 (no filetes falsos, invariante nº gráficos
resultado <= original), H3 (estilos de línea propagados a sus palabras; la cursiva por palabra de
H2 queda DESACTIVADA por el paso 3), H6/H1 (re-OCR aceptado sólo si mejora confianza y supera umbral;
`ok` usado para fallback), H5 (columnas sólo con líneas de cuerpo/título). Batería de evaluación
en `examples/evaluate.py` (métricas §1: geometría, tokens, estilos, encabezados, filete/nota).

Implementado y verificado (32 tests en verde, `ruff` limpio):

- Motor `core/` completo + CLI con barra de progreso y ETA suavizado.
- Reconstrucción geométrica línea a línea: dimensiones y nº de páginas 1:1, dy mediana ~0,6 pt en
  libros reales; cuerpo cuantizado a la mediana de página; títulos con ajuste de anchura (clamp ±30 %).
- Limpieza a resolución nativa + OCR a `--ocr-dpi` (defecto 300); measured 5,02 → 3,32 s/página (−34 %).
- Figuras seguras: rechazo de regiones con aspecto de texto/sólidas/de borde; embebido sin manchas
  negras (PNG grises aclarada, guarda anti->50 % negro; conservador = recorte original JPEG).
- Estilos por palabra estrictos (regresión R1 corregida: <1 % en página plana) y spans con espacios
  reales (R2 corregida: texto buscable, test ≥80 % tokens).
- Re-OCR de cabeceras/pies/notas (3×, psm 7) y de palabras con glifos raros (4×, psm 8); fallback por
  región a imagen cuando no mejoran; filetes por morfología dibujados como vectores.
- `examples/benchmark.py`, `examples/make_sample_scan.py`, tests sintéticos + de regresión.
- `AGENTS.md` (este archivo) como instrucciones del proyecto; README enlaza a él.

### Sesión v0.2.0 (ver `DECISIONES.md` para el razonamiento y las medidas)

- **Bug de fuentes**: `fc-match` siempre devuelve una sustituta; sin Noto Serif la cadena "elegía"
  Inter (sans-serif) etiquetada como "Noto Serif", y el escaneo de dirs aceptaba
  `NotoSerifCJK-Medium.ttc` por subcadena. Ahora la familia devuelta debe coincidir y el nombre de
  archivo debe ser `<familia><estilo>`.
- **Selección de fuente por métrica (§3)**: `core/fontmatch.py`. Métricas de tinta por glifo
  rasterizando la fuente (PyMuPDF `glyph_bbox` devuelve la caja de la fuente entera); por palabra
  `r = log(fs_ancho/fs_alto)`; puntuación `|mediana(r)| + 1,4826·MAD(r)`. Una familia para el
  libro (`--font-auto document`, defecto) elegida en la pre-pasada de muestreo antes de la primera
  página; cambio solo si mejora ≥ 15 % y ≥ 40 palabras; títulos aparte (≥ 12 palabras, mejora ≥ 20 %);
  `page` permite cambiar en una página con ≥ 60 palabras y mejora ≥ 25 %. Candidatas: cadena +
  serifs de libro comunes instaladas, solo TTF/OTF/TTC y con todos los glifos del texto.
  `--font` fija la familia; si no está instalada, sustituta por métrica + nota REVISAR.
- **Tamaño de cuerpo medido**: el estimador heurístico salía 8-21 % pequeño (el test de alineación
  fallaba: 9,6 pt para un original de 11 pt). Ahora `size = mediana(alto_tinta_px / alto_tinta_em)`
  con la fuente elegida, un tamaño por libro (la página usa el suyo solo si difiere > 3 %), y el
  mismo factor corrige notas/títulos (clamp [0,75, 1,40]). Medido: ±1,2 % en 5 tipos de letra.
- **Subset de fuentes** (§2) antes de guardar (`Document.subset_fonts()`, nativo de MuPDF).
- **Cancelación** (`run_job(..., cancel_event)` → `JobCancelled`, sin escribir salida).
- **GUI (Fase 4)** completa y probada offscreen (`tests/test_gui.py`).
- CLI: `--font-auto`, `--font-candidates`, `--font-dir`; la ruta `--config` ya respeta
  `--reuse-ocr-layer`, `--ocr-layer-min-quality` y `--preview-pages`.

### Iteración pruebas 16/17 (ver `DECISIONES.md`, primera sección)

- D14: guías de índice detectadas en la IMAGEN (`core/leaders.py`), borradas
  antes del OCR, dibujadas como puntos reales; número anclado; capa ignorada en
  páginas de índice; métrica `basura` en `verificar_salida.py` (umbral 0).
- Palabras ilegibles / no vistas por el OCR → imagen en su sitio
  (`core/unclaimed.py`); el texto vecino respeta el hueco.
- Anti-parcheo por área (≥ 25 %, o ≥ 10 regiones y ≥ 15 %).
- Cabeceras por sección confirmadas que reparan; número por vecinos contiguos;
  nunca menos dígitos.
- Cursiva medida sobre la tinta (el `binary` de `clean_image` es un HALO:
  imagen invertida + adaptiveThreshold INV). Negrita/filetes aún sobre el halo.
- Métrica de fuente también con capa reutilizada (re-medida sobre la imagen).

### Iteración pruebas 18+ (ver `DECISIONES.md`, primera sección)

- Un solo flujo de contenido por página construida + `use_objstms`: klein-ocr se reduce un 80 % (antes 41 %).
- Cursiva: palabras rectas dentro de una línea cursiva vuelven a redonda; la
  puerta de 20 estilos conserva los de mayor inclinación medida.
- PDF de capas (MRC, Internet Archive): la imagen embebida solo se usa si es la
  única de la página y sin máscara; si no, se renderiza (antes se OCReaba el
  fondo sin texto). Pendiente: confirmar con `vidal-extracto.pdf` que también
  arregla el tamaño de letra excesivo con capa reutilizada.

Pendiente (orden recomendado):

1. **Negrita de líneas enteras** (títulos/cabeceras salen en redonda): la regla de doble contraste
   compara la palabra con la mediana de SU línea (imposible si toda la línea es negrita) y el binario
   es un HALO alrededor de las letras (imagen invertida + umbral INV; ver DECISIONES §6) (un título de 22 pt en negrita mide 0,51× el
   trazo del cuerpo). Requiere medir sobre un binario Otsu/Sauvola y validar con `verificar_salida.py`
   sobre el extracto real (riesgo R1). Ver `DECISIONES.md` §5.
2. Validar v0.2.0 sobre el extracto Naomi Klein (`naomi-prueba5.pdf`) con `verificar_salida.py` = 0
   fallos y comparar tamaño de cuerpo/fuente elegidos.
3. Diccionario (hunspell/lista propia) para palabras fusionadas y nombres propios; validación de
   cabeceras contra plantilla (título + nº de página esperado).
4. Fase 6 — distribución: PyInstaller + AppImage con tesseract/tessdata/fuentes empaquetados; docs.
5. Re-evaluación externa con fixture fijo (extracto Naomi Klein) y con capítulo con figuras,
   notas densas y 2 columnas; métricas: geometría p90, CER, % estilos falsos, filetes, cabeceras.
