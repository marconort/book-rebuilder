# DECISIONES.md — sesión v0.2.0

Registro de lo que se cambió en esta sesión, por qué, cómo se midió y qué se
dejó deliberadamente sin tocar. Complementa a `AGENTS.md` (normas) e
`instrucciones.md` (contexto de las evaluaciones).

**Objetivo que manda sobre todo lo demás** (AGENTS.md §1-3): PDF escaneado →
PDF con texto vectorial real en la geometría original, con la máxima
**fidelidad visual y de contenido**, texto buscable, fuentes embebidas en
subconjunto, original intacto, todo local. Ante la duda, criterio conservador.

---

## 0. Punto de partida

- Suite: **104 pasan, 1 falla, 1 omitido**. Falla
  `test_skewed_scan_keeps_original_alignment` (`dy = 3,0 pt`, umbral `< 3,0`).
- Pendiente según AGENTS.md §10: (1) GUI PySide6, (2) selección de fuente por
  métrica, (3) diccionario, (4) distribución, (5) re-evaluación externa.

El test fallido no era un umbral demasiado estricto: escondía dos defectos
reales que afectan a la fidelidad, y el segundo está ligado justo a la tarea
pendiente nº 2. Por eso se abordó primero.

---

## 1. Bug: la cadena de fuentes aceptaba sustitutas (y una sans-serif)

**Hallazgo.** `fc-match "Noto Serif:style=Regular"` **siempre** devuelve un
archivo: si la familia no está instalada devuelve la sustituta más cercana. En
el entorno de pruebas devolvía `Inter-Regular.otf` (sans-serif) y el programa la
usaba etiquetada como "Noto Serif". Al endurecer eso apareció un segundo fallo:
`_scan_dirs` aceptaba cualquier archivo cuyo nombre *contuviera* la familia, así
que "Noto Serif" cogía `NotoSerifCJK-Medium.ttc` (otra familia y otro peso).

**Decisión.**
- `_fc_match` pide `%{family}` además de `%{file}` y exige que alguna de las
  familias declaradas por el archivo sea la pedida; si no, `None` y se pasa a la
  siguiente de la cadena.
- `_stem_is_family`: el nombre del archivo debe ser `<familia><estilo>` y nada
  más (Regular, Bold, Italic, ejes de fuente variable…). Rechaza
  `NotoSerifCJK-Medium` y `DejaVuSerifCondensed-Bold`.

**Efecto.** Sin Noto Serif la cadena cae, como dice AGENTS.md §3, en Liberation
Serif (antes: Inter). Tests: `test_stem_is_family_rejects_other_families`,
`test_missing_family_is_not_replaced_by_fontconfig_substitute`.

---

## 2. Selección de fuente y tamaño por métrica (AGENTS.md §3) — `core/fontmatch.py`

### 2.1 Diagnóstico que lo motivó

Con la fuente ya correcta (Liberation Serif = métricas de Times), el test seguía
fallando: el cuerpo salía a **9,62 pt para un original de 11 pt**. Las líneas
base estaban perfectas (±0,1 pt); lo que fallaba era el **tamaño**. El estimador
de `layout` (`0,5·(alto_mediano/0,75 + alto_línea·0,72)`) no sabe nada de la
fuente y la calibración de anchura posterior se quedaba en su tope (×1,12).

Medido sobre escaneos sintéticos a 300 dpi (10 pt salvo Times a 11 pt):

| Tipo de origen | Heurística | Métrica (nueva) | Fuente elegida |
|---|---|---|---|
| Times 11 pt | 8,92 pt (−19 %) | 10,83 pt (−1,5 %) | Liberation Serif |
| DejaVu Serif | 9,16 pt (−8 %) | 10,00 pt (0 %) | DejaVu Serif |
| Crimson Text | 7,93 pt (−21 %) | 9,88 pt (−1,2 %) | Crimson Text |
| Bitstream Charter | 8,59 pt (−14 %) | 10,05 pt (+0,5 %) | Bitstream Charter* |
| Caladea | 8,18 pt (−18 %) | 9,95 pt (−0,5 %) | Caladea |

\* En ese entorno Charter solo existe como Type 1 (`.pfb`); ahora se excluye de
las candidatas (ver 2.4), así que en uso real se elegiría la siguiente.

En los 5 casos la familia de origen queda **primera** de entre ~15 serifs
instaladas, y los clones métricos quedan justo detrás (Times → Liberation,
FreeSerif, TeX Gyre Termes), que es exactamente lo esperable.

### 2.2 Método

- Las cajas de Tesseract son cajas de **tinta**. Para cada candidata se miden
  las métricas de tinta de cada glifo (alto sobre/bajo la base, márgenes
  izquierdo/derecho) **rasterizando** la fuente con PyMuPDF a 120 px/em. No se
  usa `Font.glyph_bbox` porque en PyMuPDF 2.2 devuelve la caja de la fuente
  entera, igual para todos los glifos (comprobado). Caché por archivo; solo se
  miden los caracteres que aparecen.
- Por palabra: `fs_alto = alto_px/alto_em`, `fs_ancho = ancho_px/ancho_em`.
  Con la fuente correcta coinciden en **todas** las palabras.
  `r = log(fs_ancho/fs_alto)`; puntuación `|mediana(r)| + 1,4826·MAD(r)` (menor
  es mejor): la mediana capta una fuente más ancha/estrecha y la MAD unas
  proporciones de glifo distintas. Es robusta a errores puntuales del OCR.
- Palabras válidas: ≥ 3 caracteres, ≥ 2/3 letras, confianza ≥ 80, altura ≥ 8 px,
  en redonda (las negritas/cursivas usan otros archivos), de líneas `body`.
- Penalización pequeña (0,02) si a la familia le falta cursiva o negrita.

### 2.3 Decisiones de alcance (conservadoras)

- **Una familia para todo el libro** por defecto (`--font-auto document`). Un
  libro usa un tipo para el cuerpo; elegir por página con muestras pequeñas
  produciría cambios de tipo que el original no tiene. La elección se hace en la
  pre-pasada de muestreo que ya existía (hasta 8 páginas, OCR reutilizado, sin
  coste extra) y **antes** de reconstruir la primera página. Para documentos de
  menos de 4 páginas la pre-pasada ahora también recoge palabras (antes no
  muestreaba), sin construir el modelo de cabeceras (comportamiento previo intacto).
- Solo se abandona la primera fuente de la cadena si la mejor candidata **la
  mejora al menos un 15 %** con ≥ 40 palabras medibles. Si no, se queda la cadena
  y el informe dice por qué (puntuaciones de las 3 mejores).
- **Títulos**: familia propia solo si hay ≥ 12 palabras de título y la mejora
  es ≥ 20 % frente a la familia del cuerpo (AGENTS.md §3, "fuentes distintas por
  sección").
- **`--font-auto page`** (opcional): una página puede cambiar de familia solo
  con ≥ 60 palabras y mejora ≥ 25 % (portadillas, apéndices en otro tipo).
- **`--font` manda**: fija la familia de cuerpo. Si no está instalada, se elige
  la sustituta **por métrica** (no la primera de la cadena) y se anota
  `REVISAR`. El tamaño se mide igualmente con la métrica de la fuente fijada.
- `--font-auto off`: familia de la cadena; el tamaño se sigue midiendo (corrige
  un sesgo, no es una preferencia estética).
- Capas OCR reutilizadas (`pdf-layer`, p. ej. ocrmypdf): sus cajas no son de
  tinta, así que **no** se usan para medir; esas páginas conservan el
  comportamiento anterior.

### 2.4 Candidatas

Cadena por defecto (Noto Serif → Liberation Serif → EB Garamond → DejaVu Serif)
+ una lista de serifs de libro habituales (TeX Gyre, Libertinus, Crimson,
Source Serif, PT Serif, Gentium, Charis, Caladea…) **solo si están instaladas**
(una sola llamada a `fc-list`) + las que pase el usuario con
`--font-candidates`/`--font-dir`. Se descartan:
- formatos no TrueType/OpenType (`.pfb`, etc.): AGENTS.md exige embebido
  Type0/Identity-H en subconjunto;
- familias a las que les falte **algún** glifo del texto (cobertura < 99,9 %):
  un `.notdef` es pérdida de contenido.

No se escanean *todas* las fuentes del sistema: sans, monoespaciadas y CJK no
son candidatas razonables para un libro y solo añadirían falsos positivos.

### 2.5 Tamaño de cuerpo

- `tamaño = mediana geométrica de fs_alto` con la familia elegida.
- Un tamaño **por libro** (mediana de las páginas de la muestra). Una página usa
  su propia medida solo si difiere más de un 3 % (otra escala de escaneo,
  preliminares); así se respeta la regla "cuerpo cuantizado, sin ruido línea a
  línea" de AGENTS.md §3 también entre páginas.
- El mismo cociente (medido/heurístico, clamp [0,75, 1,40]) corrige notas al pie
  y títulos, que siguen usando su tamaño relativo. Un único escalar por página:
  nunca escalado no uniforme de glifos.
- La calibración global de anchura existente (clamp [0,90, 1,12]) se mantiene
  encima, sin cambios.

**Resultado e2e** (test de alineación): cuerpo a 10,92 pt (original 11), igual
en todas las páginas; el test vuelve a pasar por la razón correcta.

---

## 3. Fuentes embebidas en subconjunto (AGENTS.md §2)

**Hallazgo.** La documentación decía "fuentes embebidas y subconjuntos", pero
el código embebía las fuentes **completas**: un PDF con 12 caracteres pesaba
224 KB. **Decisión:** `out.subset_fonts()` antes de guardar (subsetting nativo
de MuPDF; verificado que funciona sin fontTools). Si fallara, se guarda con
fuentes completas y se anota en el informe (nunca se pierde la salida). Medido:
224 KB → 18 KB en el caso mínimo; los nombres de fuente salen como
`ABCDEF+Liberation Serif Regular`, el texto sigue siendo extraíble. Test:
`test_pipeline_size_fonts_subset_and_report`.

---

## 4. Fase 4 — GUI PySide6 (`bookrebuilder/gui/`, `bookrebuilder-gui`)

Requisitos de AGENTS.md §5 y cómo se cubren:

| Requisito | Implementación |
|---|---|
| Mismo motor, sin duplicar lógica | La GUI solo construye un `JobConfig` (`settings.py`) y llama a `run_job` en un `QThread` (`worker.py`). |
| Drag & drop | Soltar un `.pdf` en cualquier parte de la ventana. |
| Selección de salida | Campo + «Guardar como…»; por defecto `<nombre>-reconstruido.pdf`; nunca igual al original; confirmación si existe. |
| Info del original | Páginas, MB, tamaño (pt y mm), dpi, color, páginas con texto digital/capa OCR/en blanco y a reconstruir; análisis en segundo plano. |
| Ajustes | Idioma, motor (solo los disponibles), capa OCR, dpi de OCR, hilos, fuente de cuerpo/títulos (lista de fontconfig, editable), elección por métrica, modo, calidad, colocación, páginas, ilustraciones (+dudosas, triestado = según modo), umbrales («según modo» = `None`). |
| Vista previa comparativa | Original \| reconstruido al 50 %, **mismo zoom y mismo desplazamiento** en ambos lados, Ctrl+rueda, «Ajustar ancho», navegación por páginas. |
| Progreso por fase con ETA | Fases resaltadas (muestreo y fuente → análisis → OCR → reconstrucción → guardado), barra, tiempo y tiempo restante con la misma `EtaEstimator` que la CLI (`core/progress.py`). |
| Informe final | Texto completo (incluida la tipografía elegida) + tabla por página con las filas `REVISAR` resaltadas; doble clic lleva a esa página en la comparación; se escribe el mismo `.informe.txt` que la CLI. |

Decisiones adicionales:
- **«Probar página actual»**: reconstruye solo la página visible en un
  temporal y la muestra a la derecha. Permite ajustar parámetros en segundos
  antes de lanzar un libro de 400 páginas. Se aclara en el título del panel que
  es una prueba.
- **Cancelación** real en el motor (`run_job(..., cancel_event)` →
  `JobCancelled`): se comprueba entre páginas, se descartan los OCR en cola y
  **no se escribe nada** (la salida solo existe tras el `os.replace` final). La
  CLI también la trata (código 2).
- Lote (carpetas) se deja a la CLI (`--batch`), que ya lo resuelve; meterlo en
  la GUI no aportaba fidelidad y sí complejidad.

Pruebas: `tests/test_gui.py` en modo offscreen ejecuta un trabajo real en hilo
(prueba de página, reconstrucción completa, tabla, sidecar) y una cancelación.
Se revisaron capturas reales de la ventana.

---

## 5. Lo que se decidió NO cambiar (y por qué)

### 5.1 Negrita de líneas completas (títulos, cabeceras) — limitación documentada

Observado en la GUI: «Capítulo primero» (negrita, 22 pt) sale en redonda.
Causa raíz, medida:
1. `mark_bold` exige que la palabra tenga trazo > 1,40× la mediana **de su
   propia línea**. Si toda la línea es negrita, esa mediana es ella misma: una
   línea entera en negrita **no puede detectarse nunca**.
2. El binario usado para estilos sale de `adaptiveThreshold` con bloque de 31 px,
   que **vacía el interior de los trazos gruesos** (un fuste de 22 pt en negrita
   mide ~13 px a 300 dpi). Medido: el título en negrita da 0,51× el trazo del
   cuerpo; la cabecera de 11 pt en negrita, 1,17×. Una regla "por línea" sobre
   esta medida no separaría negrita de redonda.

No se tocó porque el arreglo correcto cambia la binarización de la que también
dependen cursivas y filetes —precisamente las métricas que se rompieron en los
intentos 2 y 3 (R1/R10)— y aquí no está el extracto real para validar con
`verificar_salida.py`. La pérdida actual es conservadora (falta un estilo, no se
inventa). Plan propuesto en AGENTS.md §10, pendiente nº 1: medir el trazo sobre
un binario Otsu/Sauvola local a la línea, añadir una regla de línea
(`trazo_línea / trazo_página` y relleno), y aceptarlo solo con
`verificar_salida.py` = 0 fallos y el test R1 (< 1 % de estilos en página plana).

### 5.2 Otros

- **Umbrales del test de alineación**: no se relajaron; el fallo era un defecto real.
- **Detector de cursiva, filetes, cabeceras, notas, puertas de salida**: intactos
  (las auditorías los dan por buenos o tienen causa raíz documentada).
- **Escalado de glifos**: ninguno; solo familia y tamaño uniformes.
- **Diccionario y distribución (Fases 5-6)**: fuera de esta sesión; no son
  necesarios para el objetivo de fidelidad y requieren decisiones del propietario
  (diccionarios por idioma, empaquetado de tessdata).

---

## 6. Cambios menores

- CLI: `--font-auto`, `--font-candidates`, `--font-dir`. La ruta `--config`
  ignoraba `--reuse-ocr-layer`, `--ocr-layer-min-quality` y `--preview-pages`;
  ahora se aplican como el resto de overrides. `font_candidates` y
  `font_auto` también se aceptan en el TOML.
- `Report.font_notes` y `Report.detail_text()`; el informe muestra la sección
  «Tipografía» (familia, puntuación, alternativas, tamaño medido, avisos).
- ETA movida a `core/progress.py` (antes, estado global en `cli.py`).
- Docstring de `rebuild.py` actualizado (describía el ajuste por anchura
  línea a línea que ya no existe para el cuerpo).
- Versión 0.2.0; `[project.gui-scripts] bookrebuilder-gui`.

---

## 7. Verificación

- `pytest`: **118 pasan, 1 omitido** (el test de entrada ocrmypdf requiere
  `ocrmypdf` + Ghostscript, no instalables en el entorno de trabajo).
  Incluye los de regresión R1/R2, `verificar_salida`, ocrmypdf-capa y los 13
  nuevos (`test_fontmatch.py`, `test_gui.py`).
- `ruff check` y `ruff format --check`: limpios.
- Instalación editable comprobada: `bookrebuilder` y `bookrebuilder-gui`.
- CLI e2e: fuente pedida inexistente → sustituta por métrica + `REVISAR`;
  TOML con `font_auto = "page"`; fuentes en subconjunto en la salida.

**No verificado aquí (pendiente nº 2):** el extracto real de *La doctrina del
shock* no forma parte del repositorio. Antes de dar por cerrada la versión hay
que pasarlo y exigir `verificar_salida.py` = 0 fallos, comprobando además qué
familia y tamaño elige el informe para ese libro.
