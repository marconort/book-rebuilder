# DECISIONES.md

- **Iteración pruebas 18+** (peso, cursivas de p7, PDF de capas de Internet Archive): primera sección.
- **Iteración pruebas 16/17** (índice D14, cabeceras, cursiva, capa): segunda sección.
- **Sesión v0.2.0** (fuente por métrica, GUI, subset): más abajo.

---

# Iteración pruebas 18+ — salidas vidal/naomi/klein del usuario

Tres commits, cada uno con su test. Suite: 137 → **141 pasan**, 1 omitido.

## 1. Peso de la salida (`ddde24b`)

Cada `insert_text` añadía un flujo de contenido nuevo a la página. Antes de
`subset_fonts`, las páginas construidas se unen en un único flujo con
`clean_contents()`, y se guarda con `use_objstms=1`. El render no cambia
(medido píxel a píxel). La reducción de klein-ocr pasa del 41 % al **80 %**.
Las páginas copiadas tal cual no se tocan.

## 2. Cursivas de naomi p7 (`f72533d`)

Las 30 cursivas de p7 son títulos de libros reales. El tope de 20 estilos
(el mismo que usa `verificar_salida`) se mantiene, pero mejora la precisión
de dos formas:
- **Palabras rectas en una línea cursiva:** cada palabra guarda su
  inclinación medida (`RawWord.slant`). Si la línea tiene palabras claramente
  inclinadas, las que miden ≤ 0,02 vuelven a redonda (por ejemplo
  «de Anthony Shadid» tras un título).
- **Recorte por evidencia:** la puerta ya no recorta por orden de aparición.
  Conserva los tramos con más inclinación medida y quita los más débiles.

Medido: naomi `verificar_salida` sin fallos; p7 18 estilos.

## 3. PDF de capas (MRC) de Internet Archive (`726ca5d`)

En `vidal-extracto.pdf` cada página pinta un fondo JPX borroso del que se
ha borrado el texto y, encima, una imagen con máscara con las letras.
`_largest_covering_image` cogía solo la mayor, es decir, el fondo:
- con `never` daba OCR con confianza 25 y páginas de respaldo emborronadas (reconstruido5);
- con la capa reutilizada daba recortes de región deformados (bis/reconstruido3).

Ahora la imagen embebida solo se usa si es **la única dibujada y no tiene
máscara**. En cualquier otro caso la página se renderiza entera. Es el
criterio conservador: renderizar siempre es correcto, solo cuesta algo más.

**Hipótesis por confirmar:** el tamaño de letra excesivo de vidal-bis
(12,96 pt, ajuste de fuente 0,625) seguramente tiene la misma causa. La
re-medición métrica de R4b medía la «tinta» sobre el fondo sin texto. Hay que
verificarlo con `vidal-extracto.pdf`, que no estaba disponible en esta sesión.

---

# Iteración pruebas 16/17 — auditoría de las pruebas 14 y 15

Base: zip de `vibe/bookrebuilder-fase2-fe9118` con 127a461 (portadas D15) y
c42d2d0 (drag&drop GUI); sin `.git`, así que se creó un repositorio local con
esa base y se hizo **un commit por fix con su test** (12 commits, ver
`git log`). Suite: 121 → **136 pasan**, 1 omitido (ocrmypdf); `ruff check` y
`ruff format --check` limpios en cada commit.

## Resultado medido (`tests/verificar_salida.py`)

| | basura en guías p2/p3/p4 | recortes p3 | cabecera p3 | p4 | p7 | fuente (capa) |
|---|---|---|---|---|---|---|
| prueba 14 (OCR propio) | 7 / 1 / 0 | 10 | `sboct` | Sumario 13 | `Agradecimientos 1` | — |
| prueba 15 (capa) | 4 / 4 / 1 | 1 | `sbocé` | **rechazada** | 17 | 2 palabras, sin elegir |
| **prueba 16** (OCR propio) | **0 / 0 / 0** | 0 de líneas* | **shock** | Sumario 13 | **17** | — |
| **prueba 17** (capa) | **0 / 0 / 0** | 0 de líneas* | **shock** | **Sumario 13** | 17 | **1.370 palabras**, puntuación en el informe |
| **extracto -l spa** | — | — | — | — | — | **2.213 palabras**; `verificar_salida` **sin fallos** |

\* Solo hay recortes de **palabra** (números de entrada o palabras que el OCR
no puede leer, conservados como imagen en su sitio); ninguna línea parcheada.

Lo que `verificar_salida` sigue marcando en 16/17, y por qué:
- **p1**: la portada se conserva como imagen por diseño (D15); contra una
  capa de texto siempre "falta" texto. Igual en 14/15.
- **p2-p3, tokens 78-87 %**: OCR real de un escaneo de **86 dpi** ("Partazo",
  "Estaco", "Ewcn") y palabras conservadas como imagen, que no cuentan como
  texto. No es basura de guías (columna `basura` = 0).

## 1. D14 — guías de puntos (`core/leaders.py`)

**Causa medida.** La corrida de puntos no solo se lee como basura: desorienta
a Tesseract en **toda la línea** (pierde "útiles", "dictadura" y números) y la
capa ocrmypdf trae lo mismo. Limpiar el texto después no basta.

**Decisión: detectar en la imagen, antes del OCR**, por una firma que no
depende de lo que el OCR crea leer:
- cadenas de ≥ 6 componentes pequeños, compactos, **aislados** (el pie de un
  "1" no cuenta), en fila, **equiespaciados** (CV del paso ≤ 15 %) y con el
  **hueco entre puntos vacío de glifos** (en un título siempre hay letras);
- fusión de fragmentos (a 86 dpi se pierden puntos) y extensión con el mismo
  paso; número a la derecha (sin límite de distancia: puntos finales tenues).
- Se borran **solo componentes del tamaño de un punto** (un borrado en
  rectángulo se llevó "tsunami»" en una iteración intermedia; corregido y
  cubierto por test) en la imagen de OCR y en la máscara de figuras
  (ilustraciones espurias 16 → 0-8 según página/modo).
- Página con guías y capa ocrmypdf: **se ignora la capa** y se re-OCRea sin
  guías (la capa trae la misma basura). Nota en el informe con el motivo.
- La guía se asocia a su renglón reuniendo título y número aunque el OCR los
  partiera; en página de índice "15. Un Estado…" no es una nota al pie.
- Número validado: limpio y con nº de dígitos acorde a su ancho ("5717" en la
  caja de "577" no pasa) → si no, re-OCR 4x → si no, imagen + REVISAR.
- Dibujo: título en su x, **puntos `.` reales** en las posiciones medidas
  prolongados con el mismo paso, número **anclado a su borde derecho**; nunca
  se re-justifica. La extracción da `título . . . N`.
- Métrica nueva en `verificar_salida.py`: `basura`, umbral 0.

## 2. Palabras que se perdían en silencio (`core/unclaimed.py`)

Hallazgo al revisar p2: `build_layout` descartaba sin rastro las palabras con
confianza < 5 ("Estados", "Productions.", "directora": conf. 0) pese a que su
docstring dice "nunca se pierden silenciosamente", y el OCR ni ve los números
de entrada "1."-"5." a 86 dpi. Ahora se conservan como **imagen en su sitio**:
(A) palabras devueltas por el OCR bajo el suelo; (B) tinta sin palabra **solo
en los extremos de la línea** (dentro, la tinta suelta es un trozo de letra:
"H" de Halton, "K" de Kate — falsos positivos medidos y excluidos). Una línea
con una palabra recortada ya no desaparece entera (`_in_fallback` por
palabras) y el texto vecino **respeta el hueco** (sin re-justificar).

En páginas de índice además: números de entrada sucios ("7." → ".", "15." →
"1NA .") se re-OCRean en la columna de números o van a imagen, y las palabras
de confianza baja ("15100231" por "tsunami»", conf. 12) van a imagen: "corrida
no limpia → imagen". Fuera del índice las palabras de confianza baja siguen
como texto (cambiarlo en todo el libro dispararía recortes en el cuerpo).

## 3. Anti-parcheo

≥ 25 % del área de texto en regiones de fallback, o ≥ 10 regiones que además
pesen ≥ 15 %, → página como imagen completa con REVISAR. Un recorte de línea
pesa 3-5 % del texto y uno de palabra 1-2 %: diez líneas son mosaico, una
docena de números de entrada no (con solo el recuento, p2 del sumario caía
entera a imagen por 11 recortes diminutos).

## 4. Cabeceras (`core/headers.py`, reescrito)

- Plantillas **por sección** (agrupación por letras sin tildes/espacios/cifras
  + posición del número), **confirmadas** con ≥ 2 apariciones; lectura
  canónica por voto palabra a palabra y, sin mayoría, la de mayor confianza
  ('shocé' 79 / 'shoct' 12 / 'shock' 90 → 'shock'). Orden de lectura, no
  tokens ordenados.
- Número esperado solo por **vecinos contiguos** (16, 18 → 17); nunca por
  paridad de índice (el extracto no es contiguo: p4=13, p5=15).
- Casa con plantilla → **reparada**; limpia sin plantilla → **aceptada**
  ("Sumario 13"); sucia → limpieza que **no pierde dígitos** (un número con
  basura pegada como "1/" no se adivina) o imagen + REVISAR.
- Capa sin espacio "22 Ladoctrina del shock" → reparada.

## 5. Tramos de estilo (dobles espacios y solapes)

Un tramo de estilo sigue al anterior a un espacio si en su x original
solaparía (versalitas "LOST IN TRANSITION") o dejaría > 1,6 espacios (la
cursiva "shock" de la cabecera se iba a otra línea en la extracción). Sin
espacio literal al inicio del tramo. El "del  shock" del informe externo lo
fabricaba también `verificar_salida.headers()` al unir tramos con " ":
corregido en el verificador (ver §8).

## 6. Cursiva: por qué "Nation" pasaba y "logo" no

**Causa raíz:** `clean_image` entrega la imagen **invertida** (tinta clara) y
el `binary` sale de `adaptiveThreshold(THRESH_BINARY_INV)` sobre ella: no es
la tinta sino un **halo** alrededor de cada letra. La proyección del halo
depende de la forma de la palabra: "logo" medía **0,00** sobre el halo y
**0,25** sobre la tinta; "Nation" 0,25 en ambas (pasaba por casualidad). "No"
medía 0,15 pero se excluía por tener 2 letras.
**Fix:** la cursiva se mide sobre una máscara de tinta real (Otsu). Palabras
de 2 letras solo si su propia inclinación pasa **y** son contiguas a una
cursiva ("al *Guardian*" no). Umbrales sin cambios; R1 en verde; cuerpo real
0-0,5 % de estilos. "No logo", "The Nation", "Guardian" en cursiva.
**No cambiado (pendiente):** negrita y filetes siguen usando el halo. Es la
causa de que los títulos en negrita salgan en redonda (DECISIONES v0.2.0 §5.1,
cuya explicación de "trazos vaciados" queda corregida aquí: es el halo).
Moverlos a la máscara de tinta exige re-validar R1/R10 con el extracto.

## 7. Fuente en modo capa (R4b)

Las cajas de la capa tienen la altura de la fuente invisible, no la de la
tinta: se **re-miden sobre la imagen**. Extracto: 2.213 palabras, fuente con
puntuación y tamaño en el informe.

## 8. Cambios en `verificar_salida.py` (medida, no umbrales)

- Columna `basura` (D14), umbral 0.
- Cabeceras: tramos unidos sin añadir espacios; consistencia **por sección**
  (falla una cabecera *casi* igual a una plantilla mayoritaria: lectura rota),
  no por paridad de índice. Las pruebas 14 y 15 siguen fallando por
  "sboct"/"sbocé".
- Franja de cabecera `min(120 pt, 8 % del alto)`.
- Los tokens basura de guías de la **referencia** no cuentan como palabras
  que la salida deba reproducir.

## 9. Notas para la evaluación

- Este entorno no tiene Noto Serif: la cadena cae en Liberation Serif y la
  métrica eligió **Cardo** en la prueba 16. En una máquina con Noto Serif la
  familia puede variar; la puntuación queda en el informe.
- Pesos: prueba 16 −85,2 % (14: −88,7 %); prueba 17 −41,1 % (15: −54,3 %).
  La diferencia son las palabras y números de entrada conservados como imagen
  (antes se perdían o eran basura) y el re-OCR de las páginas de índice.
  Extracto −93,3 %.

---

# Sesión v0.2.0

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
