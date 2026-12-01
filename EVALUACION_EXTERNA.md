# BookRebuilder — Informe de evaluación externa y entrega de código para auditoría independiente

**Repositorio:** `marconort/book-rebuilder`, PR #1 (`vibe/bookrebuilder-fase2-fe9118`)
**Código incluido:** commit `9d4ce81` (estado evaluado en el intento 3; el HEAD vigente del PR #1 es `7da8947`, que añade el soporte ocrmypdf descrito en §7 — los hallazgos H1–H6 de la auditoría se han verificado sobre `7da8947`)
**Evaluaciones:** tres rondas sobre el mismo extracto de *La doctrina del shock*, Naomi Klein, ed. Paidós ("Agradecimientos", 8 páginas): intento 1 (commit base del PR), intento 2 (commit `9383900`) e intento 3 (commit `9d4ce81`, código incluido aquí)

> **Propósito de este documento.** El programa se evaluó dos veces sobre el mismo extracto. Tras aplicar los fixes de la primera evaluación, **el resultado empeoró de forma neta**. Este documento entrega al auditor (humano u otra IA): (1) la metodología reproducible, (2) las métricas medidas en ambos intentos, (3) la atribución de cada defecto al código exacto que lo produce, y (4) el código completo del programa. El objetivo es un diagnóstico independiente de **por qué cada ronda de fixes empeora el resultado**, antes de seguir iterando a ciegas.

---

## 0. Resumen ejecutivo

| | Intento 1 | Intento 2 (tras fixes D1–D13) | Intento 3 (commit 9d4ce81) |
|---|---|---|
| Colocación geométrica (dy mediana línea) | 0,64 pt | 0,75 pt | 0,71 pt — **el motor de colocación funciona y no es el problema** |
| Tamaño de fuente del cuerpo | ruido 17,4–19,8 pt | cuantizado ~18,6 pt (**fix D9 OK**) | cuantizado ~18,6–19,1 pt |
| Texto buscable | 3.159 palabras correctas | **721 tokens soldados sin espacios → NO buscable** | 3.174 palabras correctas (**R2 corregido**) |
| Falsos estilos en texto plano | ~0 | **1.205 de 3.179 (37,9 %)** | **568 de 3.174 (18,8 %), sobre todo palabras cortas ('de' ×58, 'el' ×23)** |
| Encabezados correctos | 4/8 | 5/8 (p3 `1/`, p6 `20 — Ladoctrina del shock`, p5/p7 fusionados) | 6/8 (p3 `1/` persiste; p8 pierde 'La doctrina'; p6 resuelto como imagen) |
| Nota al pie p8 | CER ~13 %, sin filete, orden roto | texto algo mejor, **sin filete, orden roto** | igual (sin filete, orden de extracción roto, `Il: takes a village`) |
| Tamaño de archivo | 1,01 MB | 1,58 MB (+56 %) | 1,45 MB (+43 %) |

**Diagnóstico central:** las dos regresiones del intento 2 (R1 falsos estilos masivos y R2 palabras soldadas) fueron **causadas por los propios fixes** de D8/D10: bajar la detección de negrita/cursiva a nivel de palabra disparó falsos positivos, y la nueva fragmentación de la línea en spans de estilo dejó de emitir espacios reales entre tramos, rompiendo la capa de texto. El commit posterior `9d4ce81` ("Fix regresiones R1/R2") fue evaluado como **intento 3** (sección 5): recupera la capa de texto pero introduce un artefacto nuevo (barras negras fabricadas como falsos filetes) y mantiene los defectos estructurales D2/D5/D6/D7.

---

## 1. Metodología reproducible

Material: `naomi-extracto.pdf` (original escaneado, 8 págs, solo imagen, 6.577.625 B) y `naomi-prueba.pdf` / `naomi-prueba2.pdf` (salidas de BookRebuilder). Herramientas: Python 3.12, `pymupdf` 2.2, `rapidocr-onnxruntime` (OCR de contraste a 300 dpi), inspección visual de renderizados a 120–300 dpi.

```python
# 1) Páginas, dimensiones, texto, imágenes, dibujos, fuentes
import pymupdf
doc = pymupdf.open("resultado.pdf")
for p in doc:
    print(p.number, p.rect, len(p.get_images(full=True)), len(p.get_drawings()),
          len(p.get_text().split()))
    print(p.get_fonts(full=True))

# 2) Geometría: OCR del ORIGINAL a 300 dpi (rapidocr) como referencia;
#    para cada línea del resultado, distancia euclídea del centro a la línea
#    OCR más cercana (y solo |dy|). Esperable: mediana < 2 pt.

# 3) Integridad de la capa de texto (TEST CRÍTICO):
#    nº de tokens extraídos del resultado vs nº de palabras OCR del original.
#    Si el resultado suelda palabras ("romperesacostumbre"), el PDF NO es buscable.

# 4) Estilos: recuento de palabras con fuente Bold/Italic sobre el total.
#    En una página de texto plano debe ser ~0 %.

# 5) Encabezados: extraer spans con y0 < 120 pt y validar contra la plantilla
#    "texto del capítulo + nº de página == índice de página + offset".

# 6) Nota al pie: p.get_drawings() debe contener el filete (rect fino);
#    get_text(clip=(pie)) debe salir en orden de lectura.
```

---

## 2. Primera evaluación (intentó 1, `naomi-prueba.pdf`)

Métricas globales: 8/8 páginas, dimensiones exactas; 3.159 palabras extraíbles; 1.013.243 B (**−84,6 %**); 0 fallbacks; 0 dibujos; fuentes Noto Serif Regular/Bold/Italic incrustadas y subconjuntos (Type0/Identity-H). Geometría (338→318 líneas): **mediana euclídea 1,33 pt, p90 59,5 pt, máx 271,6 pt; |dy| mediana 0,64 pt, p90 1,8 pt**. CER del cuerpo medido por transcripción manual de un párrafo (p5, ~646 caracteres): **≈0,3 %**. Nota al pie p8: CER ≈13 %.

Defectos D1–D13 (página, coordenadas en pt, síntoma → causa en código):

- **D1** p2, header y=65 x=82: `16 La doctrina del` (falta "shock") → `build_layout()` descarta palabras con conf<40 (layout.py, filtro `w.conf >= min_conf`).
- **D2** p3, header y=66 x=523: `Agradecimientos ..` ("17"→"..") → OCR del dígito sin validación de plantilla de encabezado.
- **D3** p6, header y=69/77: `20` + `del shock` a 13,7 pt (falta "La doctrina") → mismo filtro + `_line_font_size` sobre línea truncada.
- **D4** p8, header y=73: `22 Ladoctrina del shocé` → OCR devuelve palabras fusionadas; sin corrección léxica post-OCR.
- **D5** p8, nota al pie y=1151: CER ~13 % (`Referenc:z`, `Ciinion`, `aun nino`, `(N de la q.`) → el texto pequeño se OCRa mal y `evaluate_page()` solo mira la media de página.
- **D6** filete de nota al pie ausente (0 drawings en 8 págs) → `mark_rules()` solo detecta filetes que el OCR devuelve como "texto"; un filete fino no genera palabra.
- **D7** p8, nota al pie con orden de lectura desordenado al extraer → `blocks.sort(columna, y)` asume multicolumna.
- **D8** p6, y=1129 x=67: línea completa en negrita espuria → `mark_bold()` marca la LÍNEA entera con umbral stroke_ratio 1,25×mediana.
- **D9** cuerpo con tamaños 17,4–19,8 pt en el mismo párrafo → `_line_font_size()` re-escala por línea para casar anchura (clamp 0,75–1,30).
- **D10** p5: cursivas incrustadas (*The Nation*, *Guardian*) perdidas → `mark_italic()` marca solo líneas completas.
- **D11** sustitución sistemática `r`→`:` (`d:v`, `Wi:t`, `Claud:a`, `Referenc:z`, `trabaja:` en p2 y=1108) → sin corrección de glifos imposibles.
- **D12** nombres propios erróneos (`Tordar`/Jordan, `Tacquie`/Jacquie en p4; `$.`/S. y `lan-Erik`/Jan-Erik en p6; `tueron`/fueron en p7) → sin diccionario de excepciones.
- **D13** 0 páginas en fallback pese a D1–D5 → `evaluate_page()` solo aplica umbrales a la media de página.

## 3. Re-evaluación (intentó 2, `naomi-prueba2.pdf`, tras aplicar D1–D13)

Métricas: 2.823 palabras (−11 %); 1.582.160 B (+56 %); 0 fallbacks; 0 dibujos; 4 fuentes. Geometría: mediana euclídea 3,06 pt, |dy| mediana 0,75 pt (los valores altos de p90/máx provienen de líneas fragmentadas, no de mal posicionamiento). Mejoras verificadas: cuerpo a ~18,6 pt (D9 OK); encabezados p2 y p4 correctos en negrita; nota al pie p8 con `niño` y `(N. de la T.)` correctos; `fueron`, `S. Fischer`, `Witharana` corregidos.

**Regresiones nuevas (medidas):**

- **R1 — falsos estilos masivos**: 1.205 de 3.179 palabras (37,9 %) del cuerpo plano llevan Bold/Italic. Ejemplo medido (p1, y=314,6): `…Necesito romper`(redonda) `esa`(Bold) `costumbre`(Italic) ` `(redonda) `para`(redonda) `este`(Bold) `li-`… Texto 100 % plano en el original.
  Causa: el fix de D8/D10 bajó `mark_bold`/`mark_italic` a nivel de palabra (commit `9383900`) manteniendo umbral 1,25×mediana y añadiendo `ws < ls - 0.10 and ws < -0.10`; en una serif escaneada eso dispara constantemente.
- **R2 — capa de texto no buscable**: 721 tokens correctos del intento 1 quedaron soldados en ~385 megapalabras (`romperesacostumbre`, `paraesteli-`, `fueronnuestrohogar,`, `nosotroshemoscontraído`). Causa: `_line_spans()` parte la línea en spans de estilo y coloca cada span en la x de su primera palabra **sin espacio real entre spans**; con R1 casi todas las líneas tienen varios spans. Medido además un solapamiento de −0,9 pt entre spans consecutivos (x1=457,6 vs x0=456,6) por el fit de anchura por palabra.
- **R3** p3 header: `Agradecimientos 1/` ("17"→"1/"; antes ".."): el re-OCR de línea empeoró el dígito y el fallback de región no disparó (0 imágenes en el PDF).
- **R4** p5/p7 headers fusionados: `Agradecimientos19`, `Agradecimientos21`.
- **R5** p6 header: `20 — Ladoctrina del shock` (guion largo espurio insertado por el re-OCR + palabra fusionada persistente).
- **R6** p8 nota al pie: sigue sin filete y con orden de lectura entrelazado (`'Hillary' / 'en donde' / 'que hace falta…'`); `II: takes a village` (r→: persistente).
- **R7** pérdida neta de 336 palabras extraíbles.
- **R8** geometría mediana 3,06 pt (vs 1,33) por fragmentación de líneas en spans.
- **R9** mecanismo `fallback_regions` implementado pero jamás activado con este libro.


## 5. Tercera evaluación (intentó 3, `naomi-prueba3.pdf`, commit `9d4ce81`)

Métricas: 8/8 páginas exactas; **3.174 palabras** (mejor valor de los tres intentos; 73/88 tokens de diferencia con el intento 1, casi todo ruido OCR intercambiable); 1.450.297 B (+43 % vs intento 1); 4 fuentes incrustadas; geometría: |dy| mediana **0,71 pt**; 1 imagen (fallback del header de p6, correcto visualmente y bien colocado en rect (75,76)-(264,93)).

**Corregido:**
- **R2 (palabras soldadas): RESUELTO.** No quedan megapalabras; la capa de texto vuelve a ser buscable.
- **R1 (falsos estilos): mejorado pero NO resuelto.** 568 de 3.174 palabras (18,8 %) siguen con cursiva falsa, casi todas palabras cortas ('de' ×58, 'el' ×23, 'y' ×12, 'en' ×12…): 254 de las 568 tienen ≤4 letras. El detector de slant por palabra sigue disparando en palabras cortas, donde la pendiente del borde izquierdo es puro ruido. Las cursivas reales siguen perdiéndose donde toca (*The Guardian* en p4 y *Guardian* en p5 en redonda) y sobreviviendo donde no ('del shock' en cursiva en el header de p8).
- **p6 header**: sustituido por imagen (fallback de región) — visualmente correcto. Primer fallback que funciona, aunque pierde el texto seleccionable de esa zona.

**Regresión nueva R10 — filetes fabricados:** 15 barras negras sólidas (rectángulos `draw_rect` con fill negro) dibujadas en 7 páginas **donde el original no tiene nada**: p1 y=200–203 x=271–365; p4 y=88–91 x=104–189 (pegado al header); p6 y=1147–1151 x=65–161 y x=231–382; etc. (verificado a nivel de píxel en los renderizados y contra el original, que no tiene línea alguna en esas posiciones). Causa probable: `mark_rules` acepta como filete cualquier "línea" OCR delgada y ancha (h < 0,35·body y w > 5·h), y el ruido del escaneo produce pseudo-líneas; ahora además se pintan como rectángulo negro macizo en `rebuild_page`. **Ironía medida: filetes falsos donde no hay y el filete real de la nota al pie de p8 sigue ausente (p8 drawings = 0).**

**Persisten:** p3 header `Agradecimientos 1/` ("17"→"1/"); p8 header pierde "La doctrina" ('22' + 'del shock' en cursiva falsa); nota al pie p8 sin filete, orden de extracción entrelazado (`'Hillary' / 'en donde' / 'que hace falta…'`), `Il: takes a village`; `r`→`:` reaparece en palabras nuevas (`organ:zó`); negrita de los headers verso perdida (p2/p4 ahora redondos).

**Lectura:** el patrón se repite por tercera vez — cada fix corrige el defecto apuntado y fabrica uno nuevo porque **no hay banco de pruebas que mida globalmente** (tokens, estilos, nº de dibujos vs original, encabezados vs plantilla). El motor de colocación (dy ~0,7 pt) está listo; el sistema de heurísticas de estilo/filete no puede convergir a base de umbrales ad hoc.

## 6. Pregunta para el auditor

**¿Por qué cada ronda de fixes empeora el resultado?** Hipótesis a validar sobre el código del apéndice:

1. Los fixes se aplican sobre heurísticas visuales (stroke ratio, slant) calibradas sin fixture de regresión: **no existe un test que mida "tokens extraídos == palabras OCR" ni "% de falsos estilos en página plana"**. Cada fix mueve un umbral y rompe otra cosa.
2. La arquitectura coloca texto por fragmentos (spans/palabras) que preservan la geometría visual pero no garantizan una capa de texto íntegra (espacios, orden, estilos). La reconstrucción debería partir de la LÍNEA OCR completa como unidad de texto, y los estilos ser adornos dentro de ella, nunca causa de partición.
3. El re-OCR de regiones (`_refine_line`) acepta resultados con criterio débil (`mean_conf >= max(mean_conf_previa, min_conf) OR len(words) > len(prev)`), lo que permite sustituir un header correcto por uno peor (R3/R5).
4. No hay gating de calidad real de extremo a extremo: `evaluate_page` decide por media de página y el fallback de región casi nunca dispara (R9).
5. **R10 muestra que las heurísticas se aplican sin contrastar contra el original**: un detector de filetes debería verificar tinta real en la imagen original en ese rectángulo antes de pintar; y los tests no comparan nº de dibujos/objetos del resultado contra el original.

Orden de trabajo recomendado ANTES de cualquier nuevo fix: (1) construir el fixture (original + salida + tests de las secciones 1.3–1.6); (2) hacer verde el caso base (tokens, estilos, encabezados, nº de dibujos ≤ nº del original); (3) solo entonces, un fix por defecto con test por defecto. **No seguir iterando sin medir.** Tres iteraciones confirman la tendencia: sin fixture, cada ronda corrige a lo que apunta y rompe algo al lado (D-fixes→R1/R2→R10).

## 7. Verificación de la auditoría técnica independiente

Una auditoría externa (ChatGPT) sobre este expediente y el intento 3 fue verificada hallazgo a hallazgo contra el código real del PR #1. **Los 6 hallazgos existen en el código tal como se describen.** Evidencia por hallazgo:

| Hallazgo de la auditoría | Veredicto | Evidencia en el código |
|---|---|---|
| H1 — el pipeline ignora el `ok` de `_refine_line()` | ✅ confirmado | `pipeline.py:231`: `ok, fb = _refine_line(...)`; `ok` no se vuelve a usar |
| H2 — detección de cursivas por palabra excesivamente sensible | ✅ confirmado | coincide con las mediciones del intento 3 (§5): 597 palabras con estilo falso |
| H3 — herencia indiscriminada de estilos de línea a palabra | ✅ confirmado | `rebuild.py:92`: `style = (w.bold or line_bold, w.italic or line_italic)` |
| H4 — filetes morfológicos → barras negras; `mark_rules` sobrescrito por `_classify` | ✅ confirmado | `detect_rules()` en `layout.py:264` (cv2.MORPH_OPEN); `mark_rules` en `layout.py:345` seguido de `ln.kind = _classify(...)` en `:348` que sobrescribe incondicionalmente |
| H5 — orden de lectura de notas al pie con heurística simple | ✅ confirmado | `_sort_blocks_reading_order` en `layout.py:318` |
| H6 — el re-OCR se acepta con un criterio débil | ✅ confirmado | `pipeline.py:84-85`: `... or len(new_words) > len(line.words)` — "más palabras" sin comparar calidad (causa medida de "20 — Ladoctrina" y "1/") |

### Correcciones que la auditoría necesita antes de aplicar

1. **Base de trabajo desactualizada.** La auditoría audita `9d4ce81`, pero el HEAD del PR #1 es **`7da8947`**, que añade el soporte de entrada ocrmypdf (capa OCR invisible → reconstrucción; `PageInfo.has_ocr_layer`, texto visible vs. invisible en `pdf_analyzer`, silencio de errores ICC de MuPDF) con 2 tests e2e nuevos. Ningún hallazgo H1–H6 se ve afectado por ese commit, pero **todo fix debe partir de `7da8947`**, o se perderá el soporte ocrmypdf.
2. **H1 requiere un matiz que cambia el fix.** `fb` SÍ cubre cabeceras/pies/números/notas con condiciones explícitas (`pipeline.py:94-104`: low_ratio > 0,3, regex de número de página, pérdida de dígitos, conf. media). **El agujero real de ignorar `ok` son las líneas de CUERPO** con `needs_refine=True` que no mejoran: se dibujan como texto vectorial sin garantía. El fix correcto: usar `ok=False` para forzar re-OCR adicional o fallback a imagen **solo si además la conf. media de la línea queda bajo el umbral** — no por el simple hecho de no haber mejorado (un recorte de imagen por línea de cuerpo es un híbrido indeseable).
3. **H2 mezcla dos números.** Mediciones del intento 3: **597 palabras con estilo falso de 3.174 = 18,8 %** (568 cursiva + 27 negrita + 2 negritacursiva). El "568 → 17,9 %" de la auditoría es solo la cursiva. Fijar 597/18,8 % como métrica de referencia del fix.
4. **H4: añadir la evidencia ya medida y el invariante que la habría cazado.** Coordenadas de las 15 barras en §5 (p1 y=200–203 x=271–365; p4 y=88–91 x=104–189; p6 y=1147–1151 x=65–161 y x=231–382…). Invariante de test: **nº de elementos gráficos del resultado ≤ nº del original** (aquí 15 > 1, y el filete real de p8 sigue sin detectarse). Ese test habría cazado R10 automáticamente.
5. **El fixture no debe romper lo ya verde.** La batería debe incluir los tests existentes: `tests/test_regression_styles.py` (estilos <1 %, tokens ≥80 %), los 2 tests de entrada ocrmypdf de `tests/test_pipeline_e2e.py` (0 copiadas, capa invisible no persiste), suite completa (34 tests) + `ruff check` + `ruff format --check` tras cada fix, como exige `AGENTS.md`.

### Nota sobre el resto del documento de auditoría

El plan de trabajo (congelar fixture → correcciones → un cambio por vez con métricas globales) y el criterio conservador de su sección 5 coinciden con la conclusión de las tres evaluaciones de este expediente (patrón D-fixes→R1/R2→R10: iterar sin batería global empeora el producto) y con la norma del `AGENTS.md` del repo ("una página de baja confianza se conserva como imagen antes que imprimir texto dudoso"). La métrica 5 (error geométrico) debe fijar el método para ser reproducible: OCR externo a 300 dpi como referencia y mediana/p90/p95/máx en pt, tal como se describe en §1.

---


## 8. Verificación de la segunda auditoría externa (reproducción del intento 3)

Una segunda auditoría independiente reprodujo el intento 3 desde el código del Apéndice (Tesseract 5.3.4, modo balanced, 300 dpi) y trazó cada defecto a su línea de código. Sus tres alegaciones centrales fueron verificadas contra el código y contra el escaneo real:

| Alegación | Veredicto | Evidencia |
|---|---|---|
| R10: las barras provienen de la vía morfológica `detect_rules`, no de `mark_rules` | ✅ confirmado | `layout.py:264-285`: kernel `(img_w//50, 2)` = 62×2 px a 300 dpi; filtro `w < 0,03·img_w` = 94 px; exclusión solo por CENTRO del componente dentro del bbox de línea existente; sin chequeo de densidad. `rebuild.py:371-372` pinta `draw_rect(fill=(0,0,0))` |
| R1: la señal del slant por palabra está INVERTIDA (palabras rectas miden "más cursivas" que las cursivas reales) | ✅ confirmado empíricamente | Medido sobre el binario del escaneo real con `_word_slant` del propio código: palabras rectas de p1 — 'cada' −1,000, 'fiel' −0,721, 'para' −0,500, 'de' −0,333 (×4), 'el' −0,325; cursivas REALES de p7 — 'Neoliberalism),' −0,062, 'History' 0,000. La cursiva real no se distingue del ruido; ninguna recalibración de umbral lo arregla |
| Headers: el re-OCR acepta resultados sin validación de plantilla; el daño varía entre entornos | ✅ confirmado con un matiz | `pipeline.py:84-85` (`or len(new_words) > len(line.words)`). El matiz: con el mismo binario y la misma versión de Tesseract el resultado es determinista; lo que varía entre la reproducción y el intento 3 es el ENTORNO (versión de Tesseract/preprocesado). La solución es la misma: validación de plantilla, no confiar en que el re-OCR acierte |

Coincidencias de la reproducción: mismas barras en las mismas zonas (el recuento 10 vs 15 confirma que la detección morfológica es MARGINAL — pequeños cambios de render activan o desactivan componentes), misma distribución de falsos cursivos ('de' y 'el' al frente). Esto valida el diagnóstico de causa raíz: el bucle de desarrollo no mide la salida.

**Correcciones y actualizaciones a la segunda auditoría:**

1. Su "Nota sobre la entrada" (un PDF con capa ocrmypdf se copiaría sin reconstruir) es cierta para `9d4ce81`, pero **está corregida en `7da8947`**: un input con capa OCR invisible (render mode 3) se marca `has_ocr_layer` y SE RECONSTRUYE, con nota en el informe y sin perder la reducción de peso. La advertencia ya no aplica al HEAD.
2. Su observación de que la capa ocrmypdf de referencia tiene los acentos destrozados (Tesseract sin `-l spa`) es correcta y su mitigación también: usarla solo como referencia de segmentación/posiciones y regenerar con `ocrmypdf -l spa` si se quiere referencia diacrítica.
3. Su script `verificar_salida.py` es la pieza más valiosa (el fixture que faltaba), pero tiene **3 defectos detectados al probarlo**:
   - `MAX_BARRAS = 0` penaliza también el filete REAL de la nota al pie reconstruido correctamente (un filete correcto es, geométricamente, una barra negra fina). Corregido: solo se penalizan barras fuera de la zona de notas (y > 80 % de la página).
   - El voto de headers ignora la paridad verso/recto: un libro alterna dos plantillas ("N La doctrina del shock" / "Agradecimientos N") y el voto global fallaría SIEMPRE (4 y 4). Corregido: voto por mayoría separado por paridad.
   - `Y_TITULO = 1050` pt descarta las últimas líneas del cuerpo en páginas de 1224–1253 pt. Corregido: exclusión por fracción de altura (y > 80 %), no por constante absoluta.
   La versión corregida (`verificar_salida.py` v2) está en el **Apéndice B**, probada contra `naomi-prueba3.pdf`: detecta las 15 barras con sus coordenadas, los estilos falsos por página (24–47), los headers rotos de p3 ("Agradecimientos 1/") y p8 ("22" + "del shock"), y el filete ausente de p8 (columna "pie" = 0). **22 fallos contra el intento 3; una reconstrucción sana debe dar 0.**

El plan de acción propuesto (fixture primero, densidad de tinta en `detect_rules`, retirar slant por palabra, votación de headers, medir la salida en `evaluate_page`) es correcto y compatible con §6-§7. Con la verificación empírica del slant invertido, el paso 3 (retirar la detección por palabra) pasa de "recomendable" a "obligatorio".

---


---
---

# Apéndice A — Código completo del programa (commit `7da8947`, HEAD vigente del PR #1)

Estructura:

```
bookrebuilder/
├── __init__.py
├── __main__.py
├── AGENTS.md
    ├── cli.py
└── core/
    ├── __init__.py
    ├── config.py
    ├── figures.py
    ├── fonts.py
    ├── image_clean.py
    ├── layout.py
    ├── model.py
    ├── ocr/
    │   ├── __init__.py
    │   ├── base.py
    │   ├── rapidocr_engine.py
    │   └── tesseract_engine.py
    ├── pdf_analyzer.py
    ├── pipeline.py
    ├── quality.py
    ├── rebuild.py
    └── renderer.py
tests/
├── conftest.py
├── test_config.py
├── test_figures.py
├── test_geometry_fonts.py
├── test_layout.py
├── test_ocr_tesseract.py
├── test_pipeline_e2e.py
└── test_regression_styles.py
```
---

# Apéndice B — Fixture de regresión corregido (`verificar_salida.py` v2)

```python
#!/usr/bin/env python3
"""Fixture de regresión para BookRebuilder (v2, corregida).

Compara un PDF reconstruido contra la capa de texto de ocrmypdf del escaneo
original (referencia de segmentación y posiciones; los acentos de la capa no
son fiables, así que la comparación de tokens es insensible a tildes).

Uso:
    python3 verificar_salida.py original_con_ocr.pdf reconstruido.pdf

Devuelve 0 si todo pasa, 1 si alguna comprobación falla. Pensado para CI:
cada commit del pipeline debe pasar contra las mismas páginas de prueba.

Correcciones sobre la v1 de la auditoría:
  - Barras: solo se marcan como fallo las barras negras finas FUERA de la zona
    de notas al pie (y > 80 % de la página); un filete real reconstruido en
    esa zona es correcto y no debe fallar. Un filete en mitad del cuerpo es
    siempre un defecto (R10).
  - Headers: voto por mayoría SEPARADO por paridad (versos/rectos); un libro
    alterna dos plantillas y el voto global de la v1 fallaba siempre.
  - Estilos: la zona excluida es la de nota al pie (y > 80 %), no un corte fijo
    en 1050 pt que descartaba las últimas líneas del cuerpo en páginas altas.
  - Añadida comprobación de dimensiones de página.
"""

import re
import sys
import unicodedata
from collections import Counter

import pymupdf

MAX_DIF_PALABRAS = 0.15      # ±15% de palabras por página
MAX_ESTILOS_CUERPO = 20      # máx. palabras estilizadas fuera de títulos/headers/notas
MAX_BARRAS_CUERPO = 0        # cero barras negras fuera de la zona de notas
MIN_TOKENS_OK = 0.80         # 80% de tokens de la referencia presentes y en orden
Y_HEADER = 120               # pt: por encima = header
FRAC_PIE = 0.80              # y > 80% de la altura = zona de nota al pie (con su filete)


def sin_tildes(s: str) -> str:
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return unicodedata.normalize("NFC", s).lower()


def tokens_pagina(page) -> list[str]:
    """Tokens de texto en orden de lectura, excluidos headers."""
    out = []
    for w in page.get_text("words"):
        if w[1] < Y_HEADER:
            continue
        t = sin_tildes(w[4])
        t = re.sub(r"[^\wáéíóúñü]", "", t, flags=re.UNICODE)
        if t:
            out.append(t)
    return out


def estilos_cuerpo(page) -> list[str]:
    """Palabras con fuente Bold/Italic en el cuerpo (fuera de header y nota al pie)."""
    alto = page.rect.height
    res = []
    d = page.get_text("dict")
    for b in d["blocks"]:
        if b["type"] != 0:
            continue
        for l in b["lines"]:
            for s in l["spans"]:
                t = s["text"].strip()
                y = s["bbox"][1]
                if not t or y < Y_HEADER or y > FRAC_PIE * alto:
                    continue
                if "Bold" in s["font"] or "Italic" in s["font"] or "Oblique" in s["font"]:
                    res.append(t)
    return res


def barras_negras_cuerpo(page) -> list:
    """Rectángulos negros finos y anchos FUERA de la zona de notas: defecto R10.

    En la zona de notas al pie (y > 80 % de la página) un filete reconstruido
    es CORRECTO y no se penaliza.
    """
    alto = page.rect.height
    res = []
    for dr in page.get_drawings():
        r = dr["rect"]
        if dr["type"] == "f" and r.height < 8 and r.width > 30 and r.y0 <= FRAC_PIE * alto:
            res.append((round(r.x0), round(r.y0), round(r.x1), round(r.y1)))
    return res


def filete_pie(page) -> int:
    """Filetes (rects negros finos) presentes en la zona de nota al pie."""
    alto = page.rect.height
    n = 0
    for dr in page.get_drawings():
        r = dr["rect"]
        if dr["type"] == "f" and r.height < 8 and r.width > 30 and r.y0 > FRAC_PIE * alto:
            n += 1
    return n


def headers(page) -> list[str]:
    out = []
    d = page.get_text("dict")
    for b in d["blocks"]:
        if b["type"] != 0:
            continue
        for l in b["lines"]:
            if l["bbox"][1] < Y_HEADER:
                out.append(" ".join(s["text"] for s in l["spans"]).strip())
    return out


def subsecuencia_en_orden(ref: list[str], sal: list[str]) -> float:
    """Similitud de secuencia de tokens (0-1) entre referencia y salida."""
    import difflib

    sm = difflib.SequenceMatcher(a=ref, b=sal, autojunk=False)
    return sm.ratio()


def plantilla_header(h: str) -> str:
    return sin_tildes(re.sub(r"\d+", "N", h))


def main(origen: str, salida: str) -> int:
    ref = pymupdf.open(origen)
    rec = pymupdf.open(salida)
    if ref.page_count != rec.page_count:
        print(f"FATAL: {ref.page_count} páginas en el original vs {rec.page_count} en la salida")
        return 1

    fallos = 0
    print(f"{'pág':>4} {'palabras ref/sal':>16} {'tokens ok':>9} {'estilos':>8} {'barras':>7} {'pie':>4}  headers")
    for i in range(ref.page_count):
        pr, ps = ref[i], rec[i]
        if abs(pr.rect.width - ps.rect.width) > 0.5 or abs(pr.rect.height - ps.rect.height) > 0.5:
            print(f"FATAL: página {i+1} cambia de tamaño ({pr.rect} -> {ps.rect})")
            return 1
        tr, ts = tokens_pagina(pr), tokens_pagina(ps)
        dif = abs(len(ts) - len(tr)) / max(1, len(tr))
        ok_tokens = subsecuencia_en_orden(tr, ts)
        est = estilos_cuerpo(ps)
        barras = barras_negras_cuerpo(ps)
        pie = filete_pie(ps)
        hdrs = headers(ps)

        problemas = []
        if dif > MAX_DIF_PALABRAS:
            problemas.append(f"palabras ±{dif*100:.0f}%")
        if ok_tokens < MIN_TOKENS_OK:
            problemas.append(f"tokens {ok_tokens*100:.0f}%")
        if len(est) > MAX_ESTILOS_CUERPO:
            problemas.append(f"estilos {len(est)}")
        if len(barras) > MAX_BARRAS_CUERPO:
            problemas.append(f"barras {len(barras)} en {barras}")
        fallos += len(problemas)
        print(
            f"{i+1:>4} {len(tr):>7}/{len(ts):<7} {ok_tokens*100:>8.0f}% {len(est):>8} {len(barras):>7} {pie:>4}  "
            + " | ".join(hdrs)
            + ("   FALLO: " + ", ".join(problemas) if problemas else "")
        )

    # consistencia de headers: voto por mayoría separado por paridad (verso/recto)
    for paridad in (0, 1):
        todos = []
        for i in range(rec.page_count):
            if i % 2 == paridad:
                todos.extend(headers(rec[i]))
        norm = [plantilla_header(h) for h in todos]
        if not norm:
            continue
        plantilla, veces = Counter(norm).most_common(1)[0]
        desviados = [h for h, n in zip(todos, norm) if n != plantilla]
        if desviados:
            print(
                f"FALLO: headers {'pares' if paridad == 0 else 'impares'} desviados de la plantilla "
                f"mayoritaria '{plantilla}' ({veces}/{len(norm)}): {desviados}"
            )
            fallos += 1

    print(f"\n{'OK: sin fallos' if fallos == 0 else f'FALLOS: {fallos}'}")
    return 0 if fallos == 0 else 1


if __name__ == "__main__":
    if len(sys.argv) != 2 + 1:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1], sys.argv[2]))
```


## Archivo: `AGENTS.md`

```markdown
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
  - Estilos (negrita/cursiva) por palabra con umbrales estrictos (doble contraste de trazo;
    sesgo negativo relativo) para evitar falsos estilos; spans con espacio real entre ellos.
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
    │                 #   estilos por palabra (negrita por trazo, cursiva por sesgo), filetes,
    │                 #   clasificación título/cabecera/pie/nota/nº página
    ├── figures.py    # figuras = tinta no reclamada por OCR; se descartan las de aspecto de
    │                 #   texto, sólidas (manchas) y de borde
    ├── fonts.py      # fontconfig + escaneo de dirs; cadena Noto Serif→Liberation→EB Garamond→DejaVu
    ├── rebuild.py    # colocación geométrica línea a línea (x, baseline) con spans por estilo,
    │                 #   tamaño de cuerpo cuantizado a la mediana, filetes como vectores,
    │                 #   figuras embebidas, fallback de región/página a imagen
    ├── quality.py    # umbrales de confianza; páginas/regiones a revisar
    └── pipeline.py   # orquestación, prefetch paralelo del OCR, re-OCR de cabeceras/notas,
                      # progreso por fase, escritura atómica en temporal, informe final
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
- **GUI** (Fase 4, pendiente): PySide6, mismo `core.pipeline` con los mismos `JobConfig` y callbacks.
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
- Trabajo por fases (1 investigación ✅, 2 prototipo CLI ✅, 3 validación ✅, 4 GUI pendiente,
  5 optimización en curso, 6 distribución pendiente).
- Entrega: rama `vibe/<slug>-fe9118`, PR en borrador contra `main` (PR #1 existente); no hacer
  push a `main` ni force-push; no crear repositorios nuevos.
- Rendimiento: perfilar antes de optimizar (>94 % del tiempo está en motores nativos: OCR ~60 %);
  apalancas: `-j` (workers = núcleos), `--ocr-dpi`, limpieza/figuras a resolución nativa.
  No reescribir en Rust salvo un módulo puntual vía PyO3 si el perfil lo demuestra.

## 10. Estado actual (última actualización: commit `cd8fd79` + fixes posteriores)

Rama `vibe/bookrebuilder-fase2-fe9118`, PR #1 (borrador) en github.com/marconort/book-rebuilder.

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

Pendiente (orden recomendado):

1. **Fase 4 — GUI PySide6** con vista previa comparativa original|reconstruido (zoom sincronizado,
   navegación), controles de config y progreso; mismo `core.pipeline`.
2. **Selección automática de fuente por métrica** (sección 3): puntuar fuentes instaladas contra las
   cajas OCR de la página y elegir la más parecida; fuentes por sección.
3. Diccionario (hunspell/lista propia) para palabras fusionadas y nombres propios; validación de
   cabeceras contra plantilla (título + nº de página esperado).
4. Fase 6 — distribución: PyInstaller + AppImage con tesseract/tessdata/fuentes empaquetados; docs.
5. Re-evaluación externa con fixture fijo (extracto Naomi Klein) y con capítulo con figuras,
   notas densas y 2 columnas; métricas: geometría p90, CER, % estilos falsos, filetes, cabeceras.
```

## Archivo: `pyproject.toml`

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "bookrebuilder"
version = "0.1.0"
description = "Reconstrucción digital de libros escaneados: PDF de imágenes -> PDF con texto vectorial real conservando la geometría original"
readme = "README.md"
license = { text = "MIT" }
requires-python = ">=3.11"
authors = [{ name = "BookRebuilder contributors" }]
keywords = ["pdf", "ocr", "scanned", "reconstruction", "tesseract", "layout"]
classifiers = [
    "Development Status :: 3 - Alpha",
    "Environment :: Console",
    "Environment :: X11 Applications :: Qt",
    "Intended Audience :: Developers",
    "License :: OSI Approved :: MIT License",
    "Operating System :: POSIX :: Linux",
    "Programming Language :: Python :: 3",
    "Topic :: Multimedia :: Graphics",
    "Topic :: Text Processing",
]
dependencies = [
    "pymupdf>=1.24",
    "numpy>=1.26",
    "opencv-python-headless>=4.8",
    "pillow>=10.0",
]

[project.optional-dependencies]
rapidocr = ["rapidocr-onnxruntime>=1.3"]
gui = ["PySide6>=6.6"]
dev = ["pytest>=8.0", "ruff>=0.8"]

[project.scripts]
bookrebuilder = "bookrebuilder.cli:main"

[tool.hatch.build.targets.wheel]
packages = ["bookrebuilder"]

[tool.ruff]
target-version = "py311"
line-length = 120

[tool.ruff.lint]
select = ["E", "F", "W", "I", "UP", "B", "SIM"]
ignore = ["E501"]

[tool.pytest.ini_options]
testpaths = ["tests"]
```

## Archivo: `bookrebuilder/__init__.py`

```python
"""BookRebuilder — reconstrucción digital de libros escaneados.

Convierte PDF escaneados (páginas = imágenes) en PDF reconstruidos con texto
vectorial real, conservando dimensiones, número de páginas y la geometría
original de líneas, bloques y columnas.
"""

__version__ = "0.1.0"
```

## Archivo: `bookrebuilder/__main__.py`

```python
"""Permite ejecutar ``python -m bookrebuilder``."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
```

## Archivo: `bookrebuilder/cli.py`

```python
"""Interfaz de línea de comandos de BookRebuilder.

Ejemplos:
    bookrebuilder libro.pdf -o libro-reconstruido.pdf
    bookrebuilder libro.pdf -o out.pdf --language spa --font "EB Garamond"
    bookrebuilder libro.pdf -o out.pdf --mode aggressive --quality high
    bookrebuilder libro.pdf -o out.pdf --pages 1-50 --preview
    bookrebuilder carpeta/ -o salidas/ --batch

Códigos de salida: 0 = correcto, 1 = algunas páginas fallaron, 2 = error grave.
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

from . import __version__
from .core.config import MODES, QUALITY_PRESETS, JobConfig, parse_page_range
from .core.ocr import engine_available
from .core.pipeline import run_job

log = logging.getLogger("bookrebuilder")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="bookrebuilder",
        description="Reconstruye libros escaneados (PDF de imágenes) como PDF con texto vectorial real, "
        "conservando dimensiones, número de páginas y la geometría original de cada página.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Ejemplos:\n"
        "  bookrebuilder libro.pdf -o libro-reconstruido.pdf\n"
        '  bookrebuilder libro.pdf -o out.pdf --language spa --font "EB Garamond"\n'
        "  bookrebuilder libro.pdf -o out.pdf --mode aggressive --quality high\n"
        "  bookrebuilder libro.pdf -o out.pdf --pages 1-50 --preview\n"
        "  bookrebuilder carpeta/ -o salidas/ --batch\n",
    )
    p.add_argument("input", type=Path, help="PDF escaneado de entrada (o carpeta con --batch)")
    p.add_argument("-o", "--output", type=Path, default=None, help="PDF de salida (o carpeta con --batch)")
    p.add_argument("--language", "-l", default="spa", help="Idioma(s) del OCR, estilo Tesseract (defecto: spa)")
    p.add_argument(
        "--engine",
        default="auto",
        choices=["auto", "tesseract", "rapidocr"],
        help="Motor OCR (defecto: auto = tesseract si está instalado, si no rapidocr)",
    )
    p.add_argument("--font", default=None, help='Fuente serif global, p. ej. "EB Garamond"')
    p.add_argument("--font-headings", default=None, help="Fuente para títulos (opcional)")
    p.add_argument(
        "--mode", default="balanced", choices=list(MODES), help="Nivel de reconstrucción (defecto: balanced)"
    )
    p.add_argument(
        "--quality", default="medium", choices=list(QUALITY_PRESETS), help="Calidad de imágenes (defecto: medium)"
    )
    p.add_argument("--pages", "-n", default=None, help="Páginas a procesar, estilo impresora: 1,3-5,10-20")
    p.add_argument("--dpi", type=int, default=300, help="DPI de renderizado si no hay imagen embebida (defecto: 300)")
    p.add_argument(
        "--ocr-dpi",
        type=int,
        default=300,
        help="DPI al que se reescala la imagen para el OCR (defecto: 300; bajar a 200-250 acelera a costa de precisión)",
    )
    p.add_argument(
        "--placement", default="line", choices=["line", "word", "block"], help="Colocación del texto (defecto: line)"
    )
    p.add_argument("--min-confidence", type=float, default=None, help="Confianza mínima por palabra OCR")
    p.add_argument("--page-min-confidence", type=float, default=None, help="Confianza media mínima por página")
    p.add_argument("--no-figures", action="store_true", help="No conservar ilustraciones detectadas")
    p.add_argument("--preview", action="store_true", help="Genera vista previa comparativa (PNG lado a lado)")
    p.add_argument("--preview-pages", type=int, default=5, help="Cuántas páginas incluir en la vista previa")
    p.add_argument(
        "--workers",
        "-j",
        type=int,
        default=0,
        help="Hilos de OCR en paralelo (defecto: 0 = número de núcleos, máx. 16)",
    )
    p.add_argument("--config", type=Path, default=None, help="Archivo de configuración TOML opcional")
    p.add_argument("--batch", action="store_true", help="Tratar la entrada como carpeta de PDFs")
    p.add_argument("--overwrite", action="store_true", help="Sobrescribir la salida si existe")
    p.add_argument("--keep-temp", action="store_true", help="No usar temporales (depuración)")
    p.add_argument("-v", "--verbose", action="count", default=0, help="-v INFO, -vv DEBUG")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


_ETA_WINDOW: list[tuple[int, float]] = []


def _progress_bar(phase: str, current: int, total: int, message: str, t0: float, bar_width: int = 32) -> None:
    """Barra de progreso con ETA suavizado por media móvil de las últimas páginas.

    La ETA acumulada (elapsed/current) es muy pesimista al inicio por el
    calentamiento (fuentes, primer modelo OCR), así que se estima la velocidad
    con una ventana de las últimas ~10 páginas.
    """
    global _ETA_WINDOW
    pct = current / total if total else 0
    filled = int(bar_width * pct)
    bar = "█" * filled + "░" * (bar_width - filled)
    now = time.monotonic()
    elapsed = now - t0
    _ETA_WINDOW.append((current, elapsed))
    if len(_ETA_WINDOW) > 12:
        _ETA_WINDOW.pop(0)
    eta = 0.0
    if len(_ETA_WINDOW) >= 2 and current < total:
        c0, e0 = _ETA_WINDOW[0]
        c1, e1 = _ETA_WINDOW[-1]
        if c1 > c0 and e1 > e0:
            rate = (c1 - c0) / (e1 - e0)
            eta = (total - current) / rate if rate > 0 else 0.0
    elif current and current < total:
        eta = elapsed / current * (total - current)
    sys.stderr.write(f"\r[{bar}] {pct:6.1%} {phase:<14} {message:<40} {elapsed:5.1f}s ETA {eta:5.0f}s ")
    sys.stderr.flush()
    if current >= total:
        sys.stderr.write("\n")
        _ETA_WINDOW.clear()


def _make_preview(src_path: Path, dst_path: Path, out_dir: Path, n_pages: int) -> int:
    """Genera PNG lado a lado (original | reconstruido) para las primeras páginas."""
    import pymupdf
    from PIL import Image

    out_dir.mkdir(parents=True, exist_ok=True)
    src = pymupdf.open(src_path)
    dst = pymupdf.open(dst_path)
    count = 0
    for i in range(min(n_pages, src.page_count, dst.page_count)):
        pix_a = src[i].get_pixmap(dpi=100, colorspace=pymupdf.csRGB)
        pix_b = dst[i].get_pixmap(dpi=100, colorspace=pymupdf.csRGB)
        img_a = Image.frombytes("RGB", (pix_a.width, pix_a.height), pix_a.samples)
        img_b = Image.frombytes("RGB", (pix_b.width, pix_b.height), pix_b.samples)
        w = img_a.width + img_b.width + 10
        h = max(img_a.height, img_b.height)
        canvas = Image.new("RGB", (w, h), (200, 200, 200))
        canvas.paste(img_a, (0, 0))
        canvas.paste(img_b, (img_a.width + 10, 0))
        canvas.save(out_dir / f"pagina-{i + 1:03d}-original-vs-reconstruida.png")
        count += 1
    src.close()
    dst.close()
    return count


def _job_from_args(args: argparse.Namespace, input_path: Path, output_path: Path | None) -> JobConfig:
    if args.config is not None:
        cfg = JobConfig.from_toml(
            args.config,
            input_path=input_path,
            output_path=output_path,
            language=args.language if args.language != "spa" else None,
            engine=args.engine if args.engine != "auto" else None,
            font=args.font,
            font_headings=args.font_headings,
            mode=args.mode if args.mode != "balanced" else None,
            quality=args.quality if args.quality != "medium" else None,
            pages=parse_page_range(args.pages) if args.pages else None,
            dpi=args.dpi if args.dpi != 300 else None,
            ocr_dpi=args.ocr_dpi if args.ocr_dpi != 300 else None,
            placement=args.placement if args.placement != "line" else None,
            min_word_conf=args.min_confidence,
            page_min_conf=args.page_min_confidence,
            keep_figures=False if args.no_figures else None,
            preview=args.preview or None,
            workers=args.workers if args.workers != 0 else None,
            overwrite=args.overwrite or None,
        )
        return cfg
    pages = parse_page_range(args.pages) if args.pages else None
    return JobConfig(
        input_path=input_path,
        output_path=output_path,
        language=args.language,
        engine=args.engine,
        font=args.font,
        font_headings=args.font_headings,
        mode=args.mode,
        quality=args.quality,
        pages=pages,
        dpi=args.dpi,
        ocr_dpi=args.ocr_dpi,
        placement=args.placement,
        keep_figures=not args.no_figures,
        min_word_conf=args.min_confidence,
        page_min_conf=args.page_min_confidence,
        preview=args.preview,
        preview_pages=args.preview_pages,
        workers=args.workers,
        overwrite=args.overwrite,
        keep_temp=args.keep_temp,
    )


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    level = logging.WARNING if args.verbose == 0 else (logging.INFO if args.verbose == 1 else logging.DEBUG)
    logging.basicConfig(level=level, format="%(levelname)s %(name)s: %(message)s")

    input_path: Path = args.input
    if not input_path.exists():
        print(f"error: no existe {input_path}", file=sys.stderr)
        return 2

    if args.batch or input_path.is_dir():
        if not input_path.is_dir():
            print("error: --batch requiere una carpeta de entrada", file=sys.stderr)
            return 2
        out_root = args.output
        if out_root is None:
            print("error: con --batch hay que indicar -o <carpeta de salida>", file=sys.stderr)
            return 2
        pdfs = sorted(p for p in input_path.rglob("*.pdf") if p.is_file())
        if not pdfs:
            print(f"error: no se encontraron PDFs en {input_path}", file=sys.stderr)
            return 2
        print(f"Lote: {len(pdfs)} PDF(s) -> {out_root}")
        failures = 0
        for pdf in pdfs:
            rel = pdf.relative_to(input_path)
            dst = out_root / rel.with_name(f"{pdf.stem}-reconstruido.pdf")
            cfg = _job_from_args(args, pdf, dst)
            try:
                report = run_job(cfg)
                print(
                    f"  ✓ {rel} -> {dst.relative_to(out_root)}  ({report.reduction_pct:.1f}% reducción, "
                    f"{report.pages_rebuilt}/{report.pages_total} páginas reconstruidas)"
                )
            except Exception as exc:
                failures += 1
                print(f"  ✗ {rel}: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1 if failures else 0

    cfg = _job_from_args(args, input_path, args.output)
    if not engine_available("tesseract") and cfg.engine in ("auto", "tesseract"):
        if engine_available("rapidocr"):
            print(
                "aviso: tesseract no está instalado; se usa rapidocr (instala tesseract para el motor por defecto)",
                file=sys.stderr,
            )
        else:
            print(
                "error: no hay ningún motor OCR disponible (instala tesseract o pip install bookrebuilder[rapidocr])",
                file=sys.stderr,
            )
            return 2
    try:
        t0 = time.monotonic()

        def on_progress(phase, current, total, message):
            _progress_bar(phase, current, total, message, t0)

        report = run_job(cfg, progress_cb=on_progress)
    except (FileNotFoundError, FileExistsError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        log.debug("traza completa", exc_info=True)
        print(f"error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    print()
    print(report.to_text())
    if args.preview:
        out_dir = (
            Path(cfg.resolved().output_path)
            .with_suffix("")
            .with_name(Path(cfg.resolved().output_path).stem + "-vista-previa")
        )
        n = _make_preview(report.src, report.dst, out_dir, args.preview_pages)
        print(f"Vista previa: {n} página(s) en {out_dir}/ (original | reconstruida)")
    if report.pages_failed:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

## Archivo: `bookrebuilder/core/__init__.py`

```python
"""Motor de procesamiento compartido por la CLI y la GUI."""
```

## Archivo: `bookrebuilder/core/config.py`

```python
"""Configuración de trabajos de reconstrucción (compartida CLI/GUI)."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, fields
from pathlib import Path

MODES: dict[str, dict] = {
    "conservative": {
        "min_word_conf": 50.0,
        "page_min_conf": 80.0,
        "page_low_conf_ratio": 0.15,
        "figure_min_area_frac": 0.004,
        "image_quality": 90,
        "keep_dubious_figures": True,
    },
    "balanced": {
        "min_word_conf": 40.0,
        "page_min_conf": 70.0,
        "page_low_conf_ratio": 0.30,
        "figure_min_area_frac": 0.008,
        "image_quality": 80,
        "keep_dubious_figures": True,
    },
    "aggressive": {
        "min_word_conf": 30.0,
        "page_min_conf": 55.0,
        "page_low_conf_ratio": 0.45,
        "figure_min_area_frac": 0.015,
        "image_quality": 65,
        "keep_dubious_figures": False,
    },
}

QUALITY_PRESETS: dict[str, int] = {"low": 55, "medium": 80, "high": 92, "lossless": 100}

DEFAULT_FONT_CHAIN = ["Noto Serif", "Liberation Serif", "EB Garamond", "DejaVu Serif"]


def parse_page_range(spec: str) -> set[int]:
    """Convierte una especificación estilo impresora ("1,3-5,10-20") en páginas 1-based."""
    pages: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            start_s, end_s = part.split("-", 1)
            start, end = int(start_s), int(end_s)
            if start > end:
                raise ValueError(f"Rango inválido: {part!r} (inicio > fin)")
            pages.update(range(start, end + 1))
        else:
            pages.add(int(part))
    if not pages:
        raise ValueError(f"Especificación de páginas vacía: {spec!r}")
    return pages


def format_page_set(pages: set[int]) -> str:
    """Formatea un conjunto de páginas como cadena compacta ("1-3,5,7-9")."""
    if not pages:
        return ""
    out: list[str] = []
    sorted_pages = sorted(pages)
    start = prev = sorted_pages[0]
    for p in sorted_pages[1:]:
        if p == prev + 1:
            prev = p
        else:
            out.append(f"{start}-{prev}" if start != prev else str(start))
            start = prev = p
    out.append(f"{start}-{prev}" if start != prev else str(start))
    return ",".join(out)


@dataclass
class JobConfig:
    """Parámetros de un trabajo de reconstrucción.

    Los valores ``None`` significan "usar el preset del modo elegido".
    """

    input_path: Path
    output_path: Path | None = None
    language: str = "spa"
    engine: str = "auto"
    font: str | None = None
    font_headings: str | None = None
    mode: str = "balanced"
    quality: str = "medium"
    pages: set[int] | None = None
    dpi: int = 300
    ocr_dpi: int = 300
    placement: str = "line"
    keep_figures: bool = True
    min_word_conf: float | None = None
    page_min_conf: float | None = None
    page_low_conf_ratio: float | None = None
    figure_min_area_frac: float | None = None
    image_quality: int | None = None
    keep_dubious_figures: bool | None = None
    workers: int = 0
    preview: bool = False
    preview_pages: int = 5
    extra_font_dirs: tuple[Path, ...] = ()
    overwrite: bool = False
    keep_temp: bool = False

    def resolved(self) -> JobConfig:
        """Devuelve una copia con los presets del modo aplicados a los campos ``None``."""
        if self.mode not in MODES:
            raise ValueError(f"Modo desconocido: {self.mode!r} (valores: {', '.join(MODES)})")
        preset = MODES[self.mode]
        qc = QUALITY_PRESETS.get(self.quality)
        if qc is None:
            raise ValueError(f"Calidad desconocida: {self.quality!r} (valores: {', '.join(QUALITY_PRESETS)})")
        cfg = JobConfig(**{f.name: getattr(self, f.name) for f in fields(self)})
        if cfg.min_word_conf is None:
            cfg.min_word_conf = preset["min_word_conf"]
        if cfg.page_min_conf is None:
            cfg.page_min_conf = preset["page_min_conf"]
        if cfg.page_low_conf_ratio is None:
            cfg.page_low_conf_ratio = preset["page_low_conf_ratio"]
        if cfg.figure_min_area_frac is None:
            cfg.figure_min_area_frac = preset["figure_min_area_frac"]
        if cfg.image_quality is None:
            cfg.image_quality = qc if self.image_quality is None else preset["image_quality"]
        if cfg.keep_dubious_figures is None:
            cfg.keep_dubious_figures = preset["keep_dubious_figures"]
        if cfg.output_path is None:
            cfg.output_path = self.input_path.with_name(f"{self.input_path.stem}-reconstruido.pdf")
        if cfg.workers <= 0:
            cfg.workers = min(16, os.cpu_count() or 4)
        if cfg.ocr_dpi <= 0:
            cfg.ocr_dpi = 300
        return cfg

    @classmethod
    def from_toml(cls, path: Path, **overrides) -> JobConfig:
        """Carga configuración desde un archivo TOML (sección [job]) con overrides del CLI."""
        data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
        job = dict(data.get("job", {}))
        if "pages" in job and isinstance(job["pages"], str):
            job["pages"] = parse_page_range(job["pages"])
        for key, value in overrides.items():
            if value is not None:
                job[key] = value
        if "input_path" not in job:
            raise ValueError(f"El archivo de configuración {path} no define job.input_path")
        job["input_path"] = Path(job["input_path"])
        if "output_path" in job:
            job["output_path"] = Path(job["output_path"])
        if "extra_font_dirs" in job:
            job["extra_font_dirs"] = tuple(Path(p) for p in job["extra_font_dirs"])
        return cls(**job)
```

## Archivo: `bookrebuilder/core/model.py`

```python
"""Modelo de datos compartido por todas las etapas del pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

BBox = tuple[float, float, float, float]


@dataclass
class RawWord:
    """Una palabra reconocida por el OCR, en píxeles de la imagen de página."""

    text: str
    x0: int
    y0: int
    x1: int
    y1: int
    conf: float
    block_hint: int = 0
    line_hint: int = 0
    bold: bool = False
    italic: bool = False
    low_conf: bool = False

    @property
    def w(self) -> int:
        return self.x1 - self.x0

    @property
    def h(self) -> int:
        return self.y1 - self.y0

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2


@dataclass
class OcrPage:
    """Salida normalizada de cualquier motor OCR."""

    words: list[RawWord]
    img_w: int
    img_h: int
    engine: str = ""

    @property
    def mean_conf(self) -> float:
        return sum(w.conf for w in self.words) / len(self.words) if self.words else 0.0


@dataclass
class Line:
    """Línea de texto agrupada geométricamente (píxeles)."""

    words: list[RawWord]
    bbox: BBox
    font_px: float = 0.0
    baseline_px: float = 0.0
    bold: bool = False
    italic: bool = False
    kind: str = "body"
    needs_refine: bool = False

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)


@dataclass
class Block:
    """Bloque/Columna: conjunto de líneas con solapamiento horizontal."""

    lines: list[Line] = field(default_factory=list)
    bbox: BBox = (0, 0, 0, 0)
    bold: bool = False

    @property
    def text(self) -> str:
        return "\n".join(ln.text for ln in self.lines)


@dataclass
class PageLayout:
    """Jerarquía línea/bloque de una página, en píxeles de la imagen."""

    blocks: list[Block]
    img_w: int
    img_h: int
    body_font_px: float = 0.0
    rules: list[Line] = field(default_factory=list)


@dataclass
class FigureRegion:
    """Región gráfica detectada (ilustración, foto, diagrama), en píxeles."""

    bbox: BBox
    kind: str = "lineart"
    dubious: bool = False


@dataclass
class PageInfo:
    """Análisis de una página del PDF de entrada (Módulo 1)."""

    index: int
    width_pt: float
    height_pt: float
    rotation: int
    has_digital_text: bool
    is_blank: bool
    color_mode: str
    image_dpi: float | None
    image_covers_page: bool
    ink_fraction: float
    has_ocr_layer: bool = False


@dataclass
class PageResult:
    """Resultado del procesamiento de una página."""

    index: int
    action: str
    words: int = 0
    mean_conf: float = 0.0
    low_conf_ratio: float = 0.0
    figures: int = 0
    lines: int = 0
    notes: list[str] = field(default_factory=list)

    @property
    def needs_review(self) -> bool:
        return any(n.startswith("REVISAR") for n in self.notes)


@dataclass
class Report:
    """Informe final de un trabajo."""

    src: Path
    dst: Path
    pages_total: int = 0
    pages_rebuilt: int = 0
    pages_copied: int = 0
    pages_image_fallback: int = 0
    pages_blank: int = 0
    pages_failed: list[int] = field(default_factory=list)
    words_total: int = 0
    figures_kept: int = 0
    mean_conf: float = 0.0
    review_pages: list[int] = field(default_factory=list)
    page_results: list[PageResult] = field(default_factory=list)
    src_bytes: int = 0
    dst_bytes: int = 0
    duration_s: float = 0.0

    @property
    def reduction_pct(self) -> float:
        if self.src_bytes <= 0:
            return 0.0
        return (1.0 - self.dst_bytes / self.src_bytes) * 100.0

    def to_text(self) -> str:
        lines = [
            "Informe de reconstrucción",
            f"  Origen:            {self.src} ({self.src_bytes / 1e6:.2f} MB)",
            f"  Salida:            {self.dst} ({self.dst_bytes / 1e6:.2f} MB)",
            f"  Reducción:         {self.reduction_pct:.1f} %",
            f"  Páginas totales:   {self.pages_total}",
            f"    reconstruidas:   {self.pages_rebuilt}",
            f"    copiadas:        {self.pages_copied}",
            f"    imagen (fallback): {self.pages_image_fallback}",
            f"    en blanco:       {self.pages_blank}",
            f"    fallidas:        {len(self.pages_failed)} {self.pages_failed or ''}",
            f"  Palabras OCR:      {self.words_total} (confianza media {self.mean_conf:.1f})",
            f"  Ilustraciones:     {self.figures_kept}",
            f"  Páginas a revisar: {self.review_pages or 'ninguna'}",
            f"  Tiempo:            {self.duration_s:.1f} s",
        ]
        return "\n".join(lines)
```

## Archivo: `bookrebuilder/core/pdf_analyzer.py`

```python
"""Módulo 1 — análisis del PDF de entrada.

Detecta número de páginas, dimensiones, orientación, resolución de las
imágenes embebidas, modo de color, páginas con texto digital ya presente y
páginas (casi) vacías.
"""

from __future__ import annotations

import pymupdf

from .model import PageInfo

_BLANK_INK_FRACTION = 0.0008
_COLOR_SATURATION_THRESHOLD = 8.0


def _classify_color(pix: pymupdf.Pixmap) -> str:
    """Clasifica una página renderizada a baja resolución como color/grises/bn."""
    import numpy as np

    arr = np.frombuffer(pix.samples, np.uint8)
    if pix.n >= 3:
        arr = arr.reshape(pix.height, pix.width, pix.n)[:, :, :3]
        sat = np.abs(arr[:, :, 0].astype(int) - arr[:, :, 2].astype(int)).mean()
        if sat > _COLOR_SATURATION_THRESHOLD:
            return "color"
        gray = arr.mean(axis=2)
    else:
        gray = arr.reshape(pix.height, pix.width)
    frac_extreme = float(((gray < 60) | (gray > 220)).mean())
    return "bn" if frac_extreme > 0.02 and float(gray.std()) > 40 else "grises"


def _has_visible_text(page: pymupdf.Page) -> bool:
    """Devuelve True si la página tiene texto visible (render mode != 3).

    Las capas OCR invisibles de otras herramientas (p. ej. ocrmypdf) usan el
    render mode 3: son texto para el extractor pero no son texto digital real;
    la página sigue siendo un escaneo y debe reconstruirse, no copiarse.
    """
    try:
        trace = page.get_texttrace()
    except Exception:
        return True
    return any(span["type"] != 3 and span["chars"] for span in trace)


def analyze_page(doc: pymupdf.Document, index: int) -> PageInfo:
    """Analiza la página ``index`` (0-based) del documento."""
    page = doc[index]
    rect = page.rect
    words = page.get_text("words")
    has_text = len(words) > 0
    has_visible = has_text and _has_visible_text(page)
    has_ocr_layer = has_text and not has_visible

    image_dpi = None
    best_area = 0.0
    for img in page.get_images(full=True):
        xref = img[0]
        try:
            rects = page.get_image_rects(xref)
        except Exception:
            continue
        for r in rects:
            area = r.width * r.height
            if area > best_area:
                best_area = area
                try:
                    info = doc.extract_image(xref)
                    iw = info["width"]
                    image_dpi = iw / (r.width / 72.0) if r.width > 0 else None
                except Exception:
                    image_dpi = None
    page_area = rect.width * rect.height
    image_covers = page_area > 0 and best_area >= 0.9 * page_area

    pix = page.get_pixmap(dpi=72, colorspace=pymupdf.csRGB, alpha=False)
    import numpy as np

    arr = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3]
    gray = arr.mean(axis=2)
    ink_fraction = float((gray < 200).mean())
    color_mode = _classify_color(pix)
    is_blank = ink_fraction < _BLANK_INK_FRACTION

    return PageInfo(
        index=index,
        width_pt=rect.width,
        height_pt=rect.height,
        rotation=page.rotation,
        has_digital_text=has_visible,
        has_ocr_layer=has_ocr_layer,
        is_blank=is_blank,
        color_mode=color_mode,
        image_dpi=image_dpi,
        image_covers_page=image_covers,
        ink_fraction=ink_fraction,
    )


def analyze_document(doc: pymupdf.Document) -> list[PageInfo]:
    """Analiza todas las páginas del documento."""
    return [analyze_page(doc, i) for i in range(doc.page_count)]
```

## Archivo: `bookrebuilder/core/image_clean.py`

```python
"""Limpieza de la imagen escaneada: deskew, blanqueado de fondo, denoise.

La versión limpia en escala de grises alimenta al OCR; la máscara binaria de
tinta alimenta la detección de figuras. Todo el código es una implementación
propia (inspirada en técnicas habituales de proyección y filtrado adaptativo).
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass
class CleanedPage:
    """Imagen de página ya limpiada."""

    gray: np.ndarray
    color: np.ndarray
    binary: np.ndarray
    angle: float


def to_gray(img: np.ndarray) -> np.ndarray:
    if img.ndim == 2:
        return img
    if img.shape[2] == 4:
        img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def to_color(img: np.ndarray) -> np.ndarray:
    if img.ndim == 2:
        return cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    if img.shape[2] == 4:
        return cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
    return img


def estimate_skew(gray: np.ndarray, max_angle: float = 8.0) -> float:
    """Estima el ángulo de inclinación por maximización de la varianza del
    perfil de proyección horizontal sobre una versión reducida y binarizada."""
    h, w = gray.shape
    scale = 800.0 / max(h, w)
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else gray
    binary = cv2.threshold(small, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)[1]
    sh, sw = binary.shape
    center = (sw / 2, sh / 2)

    def score_at(angle: float) -> float:
        m = cv2.getRotationMatrix2D(center, angle, 1.0)
        rot = cv2.warpAffine(binary, m, (sw, sh), flags=cv2.INTER_NEAREST, borderValue=0)
        profile = rot.sum(axis=1, dtype=np.float64)
        return float(np.var(profile))

    coarse = max(score_at(a) for a in np.arange(-max_angle, max_angle + 0.5, 0.5))
    best = max(np.arange(-max_angle, max_angle + 0.5, 0.5), key=score_at)
    fine_lo, fine_hi = best - 0.5, best + 0.5
    best_fine = max(np.arange(fine_lo, fine_hi + 0.05, 0.05), key=score_at)
    _ = coarse
    return float(best_fine)


def _rotate(img: np.ndarray, angle: float, border_value) -> np.ndarray:
    if abs(angle) < 0.05:
        return img
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    return cv2.warpAffine(
        img, m, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=border_value
    )


def whiten_background(gray: np.ndarray) -> np.ndarray:
    """Aclara el fondo del papel (amarillento, sombras) estimando el fondo local
    con un cierre morfológico grande y quedándose con la diferencia."""
    k = max(15, (min(gray.shape) // 40) | 1)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
    bg = cv2.morphologyEx(gray, cv2.MORPH_CLOSE, kernel)
    bg = cv2.GaussianBlur(bg, (0, 0), k / 3)
    diff = cv2.subtract(bg, gray)
    return cv2.normalize(diff, None, 0, 255, cv2.NORM_MINMAX)


def clean_image(img: np.ndarray, deskew: bool = True) -> CleanedPage:
    """Limpia una imagen de página (BGR o gris) para OCR y detección de figuras."""
    gray0 = to_gray(img)
    color0 = to_color(img)
    angle = estimate_skew(gray0) if deskew else 0.0
    gray = _rotate(gray0, angle, border_value=255)
    color = _rotate(color0, angle, border_value=(255, 255, 255))

    white = whiten_background(gray)
    white = cv2.medianBlur(white, 3)
    blur = cv2.GaussianBlur(white, (0, 0), 1.0)
    sharp = cv2.addWeighted(white, 1.5, blur, -0.5, 0)
    binary = cv2.adaptiveThreshold(sharp, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 31, 15)
    return CleanedPage(gray=sharp, color=color, binary=binary, angle=angle)


def clean_figure_crop(bgr: np.ndarray) -> np.ndarray:
    """Limpia un recorte gráfico: aclara el fondo y reduce speckle preservando bordes."""
    gray = to_gray(bgr)
    if min(gray.shape[:2]) < 25:
        return gray
    gray = whiten_background(gray)
    gray = cv2.fastNlMeansDenoising(gray, None, h=12, templateWindowSize=7, searchWindowSize=21)
    return np.where(gray > 200, 255, gray).astype(np.uint8)
```

## Archivo: `bookrebuilder/core/ocr/__init__.py`

```python
"""Registro de motores OCR disponibles."""

from __future__ import annotations

from .base import OcrEngine, engine_available

__all__ = ["OcrEngine", "engine_available", "get_engine"]


def get_engine(name: str = "auto", **kwargs) -> OcrEngine:
    """Devuelve un motor OCR por nombre.

    ``auto`` elige Tesseract si está instalado y, si no, RapidOCR.
    """
    from .rapidocr_engine import RapidOcrEngine
    from .tesseract_engine import TesseractEngine

    if name == "auto":
        name = "tesseract" if engine_available("tesseract") else "rapidocr"
    if name == "tesseract":
        return TesseractEngine(**kwargs)
    if name == "rapidocr":
        return RapidOcrEngine(**kwargs)
    raise ValueError(f"Motor OCR desconocido: {name!r} (disponibles: auto, tesseract, rapidocr)")
```

## Archivo: `bookrebuilder/core/ocr/base.py`

```python
"""Interfaz común de motores OCR.

Cada motor devuelve un :class:`OcrPage` normalizado (palabras con caja en
píxeles y confianza), de modo que el resto del pipeline es independiente del
motor concreto (Tesseract, PaddleOCR/RapidOCR, docTR...).
"""

from __future__ import annotations

from typing import Protocol

import numpy as np

from ..model import OcrPage


class OcrEngine(Protocol):
    """Protocolo que cumple cualquier motor OCR de BookRebuilder."""

    name: str

    def run(self, image_bgr: np.ndarray, language: str, psm: int | None = None) -> OcrPage:
        """Reconoce ``image_bgr`` (imagen BGR) y devuelve las palabras.

        ``psm`` permite cambiar el modo de segmentación de página para recortes
        (p. ej. 7 = una sola línea, 8 = una sola palabra).
        """


def engine_available(name: str) -> bool:
    """Indica si el motor pedido está disponible en este sistema."""
    import importlib.util
    import shutil

    if name == "tesseract":
        return shutil.which("tesseract") is not None
    if name == "rapidocr":
        return importlib.util.find_spec("rapidocr_onnxruntime") is not None
    return False
```

## Archivo: `bookrebuilder/core/ocr/tesseract_engine.py`

```python
"""Motor OCR Tesseract (por defecto): ejecuta el binario ``tesseract`` y parsea
su salida TSV, que incluye jerarquía bloque/párrafo/línea, caja y confianza de
cada palabra.
"""

from __future__ import annotations

import csv
import io
import shutil
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np

from ..model import OcrPage, RawWord


def parse_tsv(tsv_text: str, img_w: int, img_h: int, engine: str = "tesseract") -> OcrPage:
    """Parsea la salida TSV de Tesseract (nivel 5 = palabras) a un ``OcrPage``."""
    words: list[RawWord] = []
    reader = csv.DictReader(io.StringIO(tsv_text), delimiter="\t", quoting=csv.QUOTE_NONE)
    for row in reader:
        try:
            if int(row.get("level") or 0) != 5:
                continue
            text = (row.get("text") or "").strip()
            if not text:
                continue
            conf = float(row.get("conf") or -1)
            x, y = int(row["left"]), int(row["top"])
            w, h = int(row["width"]), int(row["height"])
            words.append(
                RawWord(
                    text=text,
                    x0=x,
                    y0=y,
                    x1=x + w,
                    y1=y + h,
                    conf=conf,
                    block_hint=int(row.get("block_num") or 0),
                    line_hint=int(row.get("line_num") or 0),
                )
            )
        except (ValueError, KeyError):
            continue
    return OcrPage(words=words, img_w=img_w, img_h=img_h, engine=engine)


class TesseractEngine:
    """Ejecuta Tesseract como subproceso produciendo TSV."""

    name = "tesseract"

    def __init__(self, tesseract_cmd: str = "tesseract", psm: int = 3, oem: int = 1):
        self.cmd = tesseract_cmd
        self.psm = psm
        self.oem = oem

    @staticmethod
    def available() -> bool:
        return shutil.which("tesseract") is not None

    def run(self, image_bgr: np.ndarray, language: str, psm: int | None = None) -> OcrPage:
        if not self.available():
            raise RuntimeError("El binario 'tesseract' no está instalado o no está en el PATH")
        h, w = image_bgr.shape[:2]
        with tempfile.TemporaryDirectory(prefix="bookrebuilder_ocr_") as tmp:
            img_path = Path(tmp) / "page.png"
            cv2.imwrite(str(img_path), image_bgr)
            proc = subprocess.run(
                [
                    self.cmd,
                    str(img_path),
                    "stdout",
                    "-l",
                    language,
                    "--oem",
                    str(self.oem),
                    "--psm",
                    str(psm if psm is not None else self.psm),
                    "tsv",
                ],
                capture_output=True,
                text=True,
            )
            if proc.returncode != 0:
                raise RuntimeError(f"tesseract falló (código {proc.returncode}): {proc.stderr[:400]}")
            return parse_tsv(proc.stdout, w, h, engine=self.name)
```

## Archivo: `bookrebuilder/core/ocr/rapidocr_engine.py`

```python
"""Motor OCR opcional RapidOCR (modelos PaddleOCR en ONNX, todo local).

Útil como motor adicional cuando Tesseract no está disponible o para
documentos difíciles. Devuelve la misma salida normalizada :class:`OcrPage`;
al no tener identificadores de línea, el agrupado en líneas se hace
geométricamente en ``layout``.
"""

from __future__ import annotations

import importlib.util

import numpy as np

from ..model import OcrPage, RawWord


class RapidOcrEngine:
    """Envuelve ``rapidocr_onnxruntime.RapidOCR`` en la interfaz común."""

    name = "rapidocr"

    def __init__(self):
        if importlib.util.find_spec("rapidocr_onnxruntime") is None:
            raise RuntimeError("rapidocr-onnxruntime no está instalado (extra 'rapidocr')")
        from rapidocr_onnxruntime import RapidOCR

        self._ocr = RapidOCR()

    @staticmethod
    def available() -> bool:
        return importlib.util.find_spec("rapidocr_onnxruntime") is not None

    def run(self, image_bgr: np.ndarray, language: str, psm: int | None = None) -> OcrPage:
        h, w = image_bgr.shape[:2]
        result, _elapse = self._ocr(image_bgr)
        words: list[RawWord] = []
        if result:
            for quad, text, score in result:
                xs = [p[0] for p in quad]
                ys = [p[1] for p in quad]
                words.append(
                    RawWord(
                        text=str(text).strip(),
                        x0=int(min(xs)),
                        y0=int(min(ys)),
                        x1=int(max(xs)),
                        y1=int(max(ys)),
                        conf=float(score) * 100.0,
                    )
                )
        return OcrPage(words=[w for w in words if w.text], img_w=w, img_h=h, engine=self.name)
```

## Archivo: `bookrebuilder/core/layout.py`

```python
"""Módulo 2 (parte geométrica) — de palabras OCR a líneas y bloques.

Agrupa las palabras en líneas por proximidad vertical y separa las columnas
por huecos horizontales grandes; agrupa líneas en bloques; ordena los bloques
en orden de lectura según el número real de columnas detectado; estima tamaño
de fuente, baseline y estilos (negrita/cursiva) **por palabra**; clasifica
título, encabezado, pie, número de página, nota a pie y filete; y marca las
líneas que necesitan re-OCR (cabeceras, notas, baja confianza). Todo en
píxeles de la imagen de entrada.
"""

from __future__ import annotations

import re
from statistics import median

import numpy as np

from .model import Block, Line, OcrPage, PageLayout, RawWord

_DESCENDERS = set("gjpqyßçðþ")
_PAGE_NUMBER_RE = re.compile(r"^\d{1,5}$")
_RULE_CHARS = set("-–—_=─━┄┅┈┉┊┋═")
_SUSPICIOUS_GLYPH_RE = re.compile(r"[A-Za-zÀ-ÿ]:[A-Za-zÀ-ÿ]")
_WORD_HEIGHT_FACTOR = 0.75
_LINE_HEIGHT_FACTOR = 0.72
_BOLD_FACTOR_PAGE = 1.50
_BOLD_FACTOR_LINE = 1.40
_BOLD_MIN_WORD_LEN = 4
_TITLE_RATIO = 1.35
_ITALIC_SLOPE_MIN = 0.10
_ITALIC_SLOPE_REL = 0.06
_ITALIC_MIN_WORD_H = 5
_ITALIC_WORD_DELTA = 0.20
_ITALIC_WORD_ABS = 0.18
_FOOTNOTE_Y = 0.80
_FOOTNOTE_SIZE_RATIO = 0.9
_LOW_CONF_FLOOR = 5.0


def _is_rule_text(text: str) -> bool:
    t = text.strip()
    return len(t) >= 2 and all(ch in _RULE_CHARS for ch in t)


def is_suspicious_word(text: str) -> bool:
    """Palabras con glifos imposibles (p. ej. 'd:v', 'trabaja:') que suelen ser
    un 'r' mal reconocido: candidatos a re-OCR del recorte."""
    return bool(_SUSPICIOUS_GLYPH_RE.search(text))


def _row_segments(words: list[RawWord]) -> list[list[RawWord]]:
    """Agrupa por filas (centro vertical) y segmenta cada fila por huecos grandes."""
    ordered = sorted(words, key=lambda w: (w.cy, w.x0))
    rows: list[list[RawWord]] = []
    for w in ordered:
        if rows:
            row = rows[-1]
            row_cy = sum(x.cy for x in row) / len(row)
            row_h = max(1.0, median(x.h for x in row))
            if abs(w.cy - row_cy) <= 0.5 * max(w.h, row_h):
                row.append(w)
                continue
        rows.append([w])
    segments: list[list[RawWord]] = []
    for row in rows:
        row.sort(key=lambda w: w.x0)
        row_h = max(1.0, median(w.h for w in row))
        gap_limit = 2.5 * row_h
        current: list[RawWord] = [row[0]]
        for w in row[1:]:
            if w.x0 - current[-1].x1 > gap_limit:
                segments.append(current)
                current = [w]
            else:
                current.append(w)
        segments.append(current)
    return segments


def _bbox_of(words: list[RawWord]) -> tuple[float, float, float, float]:
    return (
        min(w.x0 for w in words),
        min(w.y0 for w in words),
        max(w.x1 for w in words),
        max(w.y1 for w in words),
    )


def _estimate_baseline(words: list[RawWord], bbox) -> float:
    med_h = max(1.0, median(w.h for w in words))
    candidates = [w.y1 for w in words if not (set(w.text.lower()) & _DESCENDERS) and w.h >= 0.5 * med_h]
    if len(candidates) >= max(2, len(words) // 3):
        return float(median(candidates))
    return float(bbox[3] - 0.22 * (bbox[3] - bbox[1]))


def group_lines(words: list[RawWord]) -> list[Line]:
    """Agrupa palabras en líneas geométricamente."""
    lines: list[Line] = []
    for segment in _row_segments(words):
        bbox = _bbox_of(segment)
        med_h = max(1.0, median(w.h for w in segment))
        line_h = bbox[3] - bbox[1]
        font_px = 0.5 * (med_h / _WORD_HEIGHT_FACTOR + line_h * _LINE_HEIGHT_FACTOR)
        lines.append(Line(words=segment, bbox=bbox, font_px=font_px, baseline_px=_estimate_baseline(segment, bbox)))
    lines.sort(key=lambda ln: (ln.bbox[1], ln.bbox[0]))
    return lines


def _overlap_ratio(a0: float, a1: float, b0: float, b1: float) -> float:
    inter = max(0.0, min(a1, b1) - max(a0, b0))
    return inter / max(1.0, min(a1 - a0, b1 - b0))


def group_blocks(lines: list[Line]) -> list[Block]:
    """Agrupa líneas en bloques (columnas) por solapamiento horizontal."""
    blocks: list[Block] = []
    for line in sorted(lines, key=lambda ln: (ln.bbox[1], ln.bbox[0])):
        target = None
        best_ratio = 0.0
        for blk in blocks:
            if line.bbox[0] > blk.bbox[2] or line.bbox[2] < blk.bbox[0]:
                continue
            ratio = _overlap_ratio(line.bbox[0], line.bbox[2], blk.bbox[0], blk.bbox[2])
            gap = line.bbox[1] - blk.bbox[3]
            line_h = line.bbox[3] - line.bbox[1]
            if ratio > best_ratio and -line_h < gap < 3.0 * max(1.0, line_h):
                best_ratio = ratio
                target = blk
        if target is not None and best_ratio >= 0.5:
            target.lines.append(line)
            b = target.bbox
            target.bbox = (
                min(b[0], line.bbox[0]),
                min(b[1], line.bbox[1]),
                max(b[2], line.bbox[2]),
                max(b[3], line.bbox[3]),
            )
        else:
            blocks.append(Block(lines=[line], bbox=line.bbox))
    return blocks


def _stroke_ratio(binary: np.ndarray, bbox) -> float:
    import cv2

    x0, y0, x1, y1 = (int(v) for v in bbox)
    x0, y0 = max(0, x0 - 2), max(0, y0 - 2)
    x1 = min(binary.shape[1], x1 + 2)
    y1 = min(binary.shape[0], y1 + 2)
    crop = binary[y0:y1, x0:x1]
    ink = crop > 0
    if ink.sum() < 30:
        return 0.0
    dist = cv2.distanceTransform((ink * 255).astype(np.uint8), cv2.DIST_L2, 3)
    h = max(1.0, bbox[3] - bbox[1])
    return float(dist[ink].mean()) / h


def mark_bold(lines: list[Line], binary: np.ndarray | None, body_font_px: float = 0.0) -> None:
    """Marca en negrita palabras con trazo claramente más grueso que la mediana
    de página Y que la mediana de su propia línea (doble contraste, umbrales
    estrictos) para no marcar texto plano con ruido de escaneo. La línea hereda
    la mayoría."""
    if binary is None:
        return
    ratios = [(ln, w, _stroke_ratio(binary, (w.x0, w.y0, w.x1, w.y1))) for ln in lines for w in ln.words]
    valid = [r for _, _, r in ratios if r > 0]
    if not valid:
        return
    page_med = median(valid)
    min_h = 0.5 * body_font_px if body_font_px > 0 else _ITALIC_MIN_WORD_H
    for ln in lines:
        line_ratios = [r for l2, w2, r in ratios if l2 is ln and r > 0]
        line_med = median(line_ratios) if line_ratios else page_med
        for l2, w, r in ratios:
            if l2 is not ln or r <= 0:
                continue
            if (
                len(w.text.strip()) >= _BOLD_MIN_WORD_LEN
                and w.h >= min_h
                and r > page_med * _BOLD_FACTOR_PAGE
                and r > line_med * _BOLD_FACTOR_LINE
            ):
                w.bold = True
        n_bold = sum(1 for w in ln.words if w.bold)
        ln.bold = n_bold > len(ln.words) / 2


def _word_slant(binary: np.ndarray, bbox) -> float | None:
    """Sesgo de una palabra: pendiente del BORDE IZQUIERDO de tinta por fila,
    estimada con Theil-Sen (mediana de pendientes por pares). En coordenadas de
    imagen (y hacia abajo) la cursiva real (/) da pendiente NEGATIVA; el texto
    recto da ~0. Devuelve None si hay demasiadas pocas filas con tinta."""
    x0, y0, x1, y1 = (int(v) for v in bbox)
    x0, y0 = max(0, x0 - 1), max(0, y0 - 1)
    x1 = min(binary.shape[1], x1 + 1)
    y1 = min(binary.shape[0], y1 + 1)
    crop = binary[y0:y1, x0:x1] > 0
    pts = []
    for j in range(crop.shape[0]):
        xs = np.flatnonzero(crop[j])
        if len(xs) >= 1:
            pts.append((j, float(xs.min())))
    if len(pts) < 3:
        return None
    slopes = []
    for a in range(len(pts)):
        ya, xa = pts[a]
        for b in range(a + 1, len(pts)):
            yb, xb = pts[b]
            if yb > ya:
                slopes.append((xb - xa) / (yb - ya))
    if not slopes:
        return None
    return float(median(slopes))


def mark_italic(lines: list[Line], binary: np.ndarray | None) -> None:
    """Marca cursiva a nivel de línea (sesgo del borde izquierdo de toda la
    línea, umbral negativo relativo a la mediana de página) y a nivel de
    palabra (palabras con sesgo claramente más negativo que su propia línea,
    para detectar cursivas incrustadas en un párrafo recto)."""
    if binary is None:
        return
    line_slopes: dict[int, float] = {}
    for ln in lines:
        s = _word_slant(binary, ln.bbox)
        if s is not None:
            line_slopes[id(ln)] = s
    if not line_slopes:
        return
    page_median = float(median(line_slopes.values()))
    line_threshold = min(-_ITALIC_SLOPE_MIN, page_median - _ITALIC_SLOPE_REL)
    for ln in lines:
        ls = line_slopes.get(id(ln))
        if ls is not None and ls < line_threshold:
            ln.italic = True
        for w in ln.words:
            if w.h < _ITALIC_MIN_WORD_H:
                continue
            ws = _word_slant(binary, (w.x0, w.y0, w.x1, w.y1))
            if ws is None or ls is None:
                continue
            if ws < ls - _ITALIC_WORD_DELTA and ws < -_ITALIC_WORD_ABS:
                w.italic = True
        if not ln.italic:
            n_it = sum(1 for w in ln.words if w.italic)
            ln.italic = len(ln.words) > 0 and n_it > len(ln.words) / 2


def mark_rules(lines: list[Line], body_font_px: float) -> None:
    """Detecta filetes horizontales finos que el OCR devolvió como texto."""
    for ln in lines:
        if ln.kind == "rule":
            continue
        w = ln.bbox[2] - ln.bbox[0]
        h = ln.bbox[3] - ln.bbox[1]
        if _is_rule_text(ln.text) or (body_font_px > 0 and h < 0.35 * body_font_px and w > 5 * max(1.0, h)):
            ln.kind = "rule"


def detect_rules(binary: np.ndarray, img_w: int, img_h: int, existing: list[Line]) -> list[Line]:
    """Detecta filetes horizontales por morfología (líneas finas y anchas de tinta)
    aunque el OCR no haya producido ninguna palabra para ellos."""
    import cv2

    kw = max(15, img_w // 50)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (kw, 2))
    opened = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(opened, 8)
    rules: list[Line] = []
    for k in range(1, n):
        x, y, w, h, area = stats[k]
        if w < 0.03 * img_w or h > 0.03 * img_h or h < 2:
            continue
        if area < 0.0002 * img_w * img_h:
            continue
        bbox = (float(x), float(y), float(x + w), float(y + h))
        cx, cy = (bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2
        if any(e.bbox[0] <= cx <= e.bbox[2] and e.bbox[1] <= cy <= e.bbox[3] for e in existing):
            continue
        rules.append(Line(words=[], bbox=bbox, kind="rule"))
    return rules


def _classify(line: Line, img_h: int, body_font_px: float) -> str:
    cy = (line.bbox[1] + line.bbox[3]) / 2
    if _is_rule_text(line.text):
        return "rule"
    if cy < 0.07 * img_h:
        return "page_number" if _PAGE_NUMBER_RE.match(line.text.strip()) else "header"
    if cy > 0.93 * img_h:
        return "page_number" if _PAGE_NUMBER_RE.match(line.text.strip()) else "footer"
    if cy > _FOOTNOTE_Y * img_h and body_font_px > 0 and line.font_px < body_font_px * _FOOTNOTE_SIZE_RATIO:
        return "footnote"
    if body_font_px > 0 and line.font_px > body_font_px * _TITLE_RATIO:
        return "title"
    return "body"


def _detect_column_boundaries(lines: list[Line], img_w: int) -> list[float]:
    """Detecta los huecos verticales que separan columnas (a partir de los bordes
    izquierdos de las líneas). Devuelve las x de los límites entre columnas."""
    x0s = sorted(ln.bbox[0] for ln in lines if ln.bbox[2] - ln.bbox[0] < 0.9 * img_w)
    if not x0s:
        return []
    boundaries: list[float] = []
    prev = x0s[0]
    for x in x0s[1:]:
        if x - prev > 0.08 * img_w:
            boundaries.append((prev + x) / 2)
        prev = x
    return boundaries


def _sort_blocks_reading_order(blocks: list[Block], lines: list[Line], img_w: int) -> list[Block]:
    """Orden de lectura: por columnas reales detectadas (si hay varias) y dentro
    de cada columna por y; si solo hay una columna, por y directamente."""
    boundaries = _detect_column_boundaries(lines, img_w)
    if len(boundaries) <= 1:
        return sorted(blocks, key=lambda b: b.bbox[1])

    def col_of(b: Block) -> int:
        cx = (b.bbox[0] + b.bbox[2]) / 2
        return sum(1 for bd in boundaries if cx > bd)

    return sorted(blocks, key=lambda b: (col_of(b), b.bbox[1]))


def build_layout(ocr: OcrPage, binary: np.ndarray | None = None, min_conf: float = 40.0) -> PageLayout:
    """Construye la jerarquía líneas/bloques de una página OCR, en orden de lectura.

    Las palabras con confianza entre ``_LOW_CONF_FLOOR`` y ``min_conf`` se
    conservan pero se marcan ``low_conf`` (nunca se pierden silenciosamente).
    """
    words = [w for w in ocr.words if w.text.strip() and w.conf >= _LOW_CONF_FLOOR]
    for w in words:
        w.low_conf = w.conf < min_conf
    lines = group_lines(words)
    sizes = sorted(ln.font_px for ln in lines if len(ln.words) >= 3)
    body_font_px = float(median(sizes)) if sizes else (median([ln.font_px for ln in lines]) if lines else 0.0)
    mark_bold(lines, binary, body_font_px)
    mark_rules(lines, body_font_px)
    mark_italic(lines, binary)
    for ln in lines:
        ln.kind = _classify(ln, ocr.img_h, body_font_px)
        low_ratio = sum(1 for w in ln.words if w.low_conf) / max(1, len(ln.words))
        ln.needs_refine = ln.kind in ("header", "footer", "page_number", "footnote") or low_ratio > 0.3
    text_rules = [ln for ln in lines if ln.kind == "rule"]
    morph_rules = detect_rules(binary, ocr.img_w, ocr.img_h, lines) if binary is not None else []
    rules = text_rules + morph_rules
    blocks = group_blocks([ln for ln in lines if ln.kind != "rule"])
    for blk in blocks:
        blk.bold = sum(1 for ln in blk.lines if ln.bold) > len(blk.lines) / 2
    blocks = _sort_blocks_reading_order(blocks, lines, ocr.img_w)
    return PageLayout(blocks=blocks, img_w=ocr.img_w, img_h=ocr.img_h, body_font_px=body_font_px, rules=rules)
```

## Archivo: `bookrebuilder/core/figures.py`

```python
"""Módulo 5 — detección y conservación de ilustraciones.

Heurística (reimplementada de forma independiente): la tinta que el OCR no
reclamó como texto es candidata a figura. Se enmascaran las cajas de las
palabras, se cierran los huecos con morfología y se filtran los contornos por
área, aspecto y densidad de tinta. Si la clasificación es dudosa se marca la
región como ``dubious`` y se conserva igualmente salvo en modo agresivo.
"""

from __future__ import annotations

import cv2
import numpy as np

from .model import FigureRegion, OcrPage


def _merge_overlapping(rects: list[tuple[float, float, float, float]]) -> list[tuple[float, float, float, float]]:
    boxes = [list(r) for r in rects]
    merged = True
    while merged:
        merged = False
        out: list[list[float]] = []
        for b in boxes:
            placed = False
            for o in out:
                if not (b[2] < o[0] or b[0] > o[2] or b[3] < o[1] or b[1] > o[3]):
                    o[0], o[1] = min(o[0], b[0]), min(o[1], b[1])
                    o[2], o[3] = max(o[2], b[2]), max(o[3], b[3])
                    placed = True
                    merged = True
                    break
            if not placed:
                out.append(b)
        boxes = out
    return [(b[0], b[1], b[2], b[3]) for b in boxes]


def _looks_like_text(roi: np.ndarray) -> bool:
    """Heurística: el texto produce muchas bandas horizontales de tinta
    (una por línea); los dibujos y fotos producen pocas bandas anchas."""
    if roi.size == 0:
        return False
    profile = (roi > 0).sum(axis=1)
    if profile.max() <= 0:
        return False
    thresh = max(1, int(0.15 * profile.max()))
    above = profile >= thresh
    bands = 0
    prev = False
    for v in above:
        if v and not prev:
            bands += 1
        prev = bool(v)
    return bands >= 4


def detect_figures(
    binary: np.ndarray,
    ocr: OcrPage,
    min_area_frac: float = 0.008,
    max_area_frac: float = 0.85,
    keep_dubious: bool = True,
) -> list[FigureRegion]:
    """Detecta regiones gráficas en la máscara binaria, excluyendo el texto OCR.

    Se descartan: regiones sólidas (manchas de tinta, densidad > 0,5), regiones
    que tocan el borde de la página (sombras del escáner) y regiones con
    aspecto de texto (bandas horizontales), que no son ilustraciones.
    """
    h, w = binary.shape
    page_area = float(h * w)
    text_mask = np.zeros((h, w), np.uint8)
    pad = max(2, int(0.004 * max(h, w)))
    for word in ocr.words:
        x0 = max(0, word.x0 - pad)
        y0 = max(0, word.y0 - pad)
        x1 = min(w, word.x1 + pad)
        y1 = min(h, word.y1 + pad)
        text_mask[y0:y1, x0:x1] = 255
    non_text = cv2.bitwise_and(binary, cv2.bitwise_not(text_mask))

    k = max(5, int(0.012 * max(h, w)))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
    blobs = cv2.morphologyEx(non_text, cv2.MORPH_CLOSE, kernel)
    blobs = cv2.dilate(blobs, kernel)

    contours, _ = cv2.findContours(blobs, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    rects: list[tuple[float, float, float, float]] = []
    for c in contours:
        x, y, bw, bh = cv2.boundingRect(c)
        area = bw * bh
        area_frac = area / page_area
        if area_frac < min_area_frac or area_frac > max_area_frac:
            continue
        aspect = max(bw, bh) / max(1, min(bw, bh))
        if aspect > 8:
            continue
        roi = non_text[y : y + bh, x : x + bw]
        if roi.size == 0:
            continue
        density = float((roi > 0).mean())
        if density < 0.02:
            continue
        if density > 0.5:
            continue
        margin = int(0.015 * max(h, w))
        if x <= margin or y <= margin or x + bw >= w - margin or y + bh >= h - margin:
            continue
        if _looks_like_text(roi):
            continue
        rects.append((x, y, x + bw, y + bh))

    regions: list[FigureRegion] = []
    for r in _merge_overlapping(rects):
        area_frac = (r[2] - r[0]) * (r[3] - r[1]) / page_area
        x0, y0, x1, y1 = (int(v) for v in r)
        roi = non_text[y0:y1, x0:x1]
        density = float((roi > 0).mean()) if roi.size else 0.0
        dubious = area_frac < 2 * min_area_frac or density < 0.04
        if dubious and not keep_dubious:
            continue
        regions.append(FigureRegion(bbox=r, kind="lineart", dubious=dubious))
    return regions


def classify_figure(color_img: np.ndarray, bbox) -> str:
    """Clasifica un recorte como 'photo' (color/medios tonos) o 'lineart'."""
    x0, y0, x1, y1 = (int(v) for v in bbox)
    h, w = color_img.shape[:2]
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(w, x1), min(h, y1)
    crop = color_img[y0:y1, x0:x1]
    if crop.size == 0:
        return "lineart"
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    saturation = float(hsv[:, :, 1].mean())
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    midtones = float(((gray > 60) & (gray < 200)).mean())
    if saturation > 18 or (midtones > 0.25 and float(gray.std()) > 45):
        return "photo"
    return "lineart"
```

## Archivo: `bookrebuilder/core/fonts.py`

```python
"""Descubrimiento y resolución de fuentes tipográficas (fontconfig + escaneo de
directorios), con cadena de fuentes serif por defecto y embebido en el PDF.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .config import DEFAULT_FONT_CHAIN

FONT_DIRS = (
    Path("/usr/share/fonts"),
    Path("/usr/local/share/fonts"),
    Path.home() / ".local/share/fonts",
    Path.home() / ".fonts",
)

_STYLE_KEYWORDS = {
    "bold_italic": ("bolditalic", "bold-italic", "bi.ttf", "z bold italic"),
    "bold": ("bold", "bd.ttf", "black", "semibold", "demi"),
    "italic": ("italic", "oblique", "it.ttf", "-it"),
    "regular": ("regular", "normal", "roman", "book", "-re", "re.ttf"),
}


def _normalize(name: str) -> str:
    return "".join(ch for ch in name.lower() if ch.isalnum())


def _style_of(filename: str) -> str:
    low = filename.lower()
    for style, keys in _STYLE_KEYWORDS.items():
        if any(k in low for k in keys):
            return style
    return "regular"


@dataclass
class FontSet:
    """Conjunto de archivos de una familia (regular/negrita/cursiva/negrita-cursiva)."""

    family: str
    regular: Path | None = None
    bold: Path | None = None
    italic: Path | None = None
    bold_italic: Path | None = None
    embedded: bool = True

    def file_for(self, bold: bool = False, italic: bool = False) -> Path | None:
        if bold and italic:
            return self.bold_italic or self.bold or self.regular
        if bold:
            return self.bold or self.regular
        if italic:
            return self.italic or self.regular
        return self.regular


def _fc_match(family: str, style: str) -> Path | None:
    if shutil.which("fc-match") is None:
        return None
    query = f"{family}:style={style}"
    try:
        proc = subprocess.run(["fc-match", "-f", "%{file}", query], capture_output=True, text=True, timeout=10)
        path = Path(proc.stdout.strip())
        if proc.returncode == 0 and path.is_file():
            return path
    except Exception:
        return None
    return None


def _scan_dirs(dirs: list[Path], family: str) -> FontSet:
    target = _normalize(family)
    found: dict[str, Path] = {}
    for d in dirs:
        if not d.is_dir():
            continue
        for f in d.rglob("*"):
            if f.suffix.lower() not in (".ttf", ".otf", ".ttc"):
                continue
            if target in _normalize(f.stem):
                style = _style_of(f.name)
                if style not in found or f.stat().st_size > found[style].stat().st_size:
                    found[style] = f
    if "regular" not in found and found:
        found["regular"] = next(iter(found.values()))
    return FontSet(
        family=family,
        regular=found.get("regular"),
        bold=found.get("bold"),
        italic=found.get("italic"),
        bold_italic=found.get("bold_italic"),
    )


def resolve_font_set(
    family: str | None = None,
    extra_dirs: tuple[Path, ...] = (),
    chain: list[str] = DEFAULT_FONT_CHAIN,
) -> FontSet:
    """Resuelve una familia pedida (o la primera disponible de la cadena).

    Usa ``fc-match`` si existe y, en cualquier caso, escanea los directorios
    estándar de fuentes de Linux más los adicionales indicados.
    """
    dirs = [Path(d) for d in extra_dirs if Path(d).is_dir()] + [d for d in FONT_DIRS if d.is_dir()]
    candidates = [family] if family else []
    candidates += [f for f in chain if f != family]
    for fam in candidates:
        if not fam:
            continue
        fc_files = {
            "regular": _fc_match(fam, "Regular"),
            "bold": _fc_match(fam, "Bold"),
            "italic": _fc_match(fam, "Italic"),
            "bold_italic": _fc_match(fam, "Bold Italic"),
        }
        scanned = _scan_dirs(dirs, fam)
        merged = FontSet(family=fam)
        for style in ("regular", "bold", "italic", "bold_italic"):
            merged.__dict__[style] = fc_files[style] or scanned.__dict__[style]
        if merged.regular is not None:
            return merged
        if scanned.regular is not None:
            return scanned
    return FontSet(family=family or chain[0], embedded=False)


_BASE14_FALLBACK = {
    (False, False): "tiro",
    (True, False): "tibo",
    (False, True): "tiit",
    (True, True): "tibi",
}


def base14_name(bold: bool = False, italic: bool = False) -> str:
    """Fuente base-14 de PyMuPDF (último recurso, no embebida)."""
    return _BASE14_FALLBACK[(bold, italic)]
```

## Archivo: `bookrebuilder/core/quality.py`

```python
"""Módulo 7 — control de calidad: umbrales de confianza y páginas a revisión.

Si una página tiene confianza insuficiente, es preferible conservarla como
imagen antes que generar texto incorrecto.
"""

from __future__ import annotations

from .config import JobConfig
from .model import OcrPage, PageInfo


def evaluate_page(ocr: OcrPage, info: PageInfo, cfg: JobConfig) -> tuple[str, list[str]]:
    """Decide la acción para una página: 'text', 'image_fallback' o 'blank'.

    Devuelve (acción, notas). Las notas que empiezan por 'REVISAR' marcan la
    página para el informe final.
    """
    if info.is_blank:
        return "blank", []
    if not ocr.words:
        return "image_fallback", ["REVISAR: la página tiene tinta pero el OCR no encontró texto"]
    mean = ocr.mean_conf
    low_ratio = sum(1 for w in ocr.words if w.conf < cfg.min_word_conf) / len(ocr.words)
    notes: list[str] = []
    if mean < cfg.page_min_conf:
        notes.append(
            f"REVISAR: confianza media {mean:.1f} < umbral {cfg.page_min_conf:.1f}; página conservada como imagen"
        )
        return "image_fallback", notes
    if low_ratio > cfg.page_low_conf_ratio:
        notes.append(
            f"REVISAR: {low_ratio:.0%} de palabras con confianza < {cfg.min_word_conf:.0f}; página conservada como imagen"
        )
        return "image_fallback", notes
    if mean < cfg.page_min_conf + 10:
        notes.append(f"confianza media baja ({mean:.1f})")
    return "text", notes
```

## Archivo: `bookrebuilder/core/renderer.py`

```python
"""Renderizado de páginas a imagen y conversión de coordenadas píxel↔puntos.

Prefiere extraer la imagen embebida a resolución nativa (más rápido y fiel);
si la página no tiene una imagen que cubra la página (o está rotada de forma
no trivial), la renderiza con PyMuPDF a ``dpi``.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
import pymupdf


@dataclass
class PageImage:
    """Imagen de una página en píxeles junto con el mapeo a puntos del PDF."""

    img: np.ndarray
    sx: float
    sy: float
    ox: float = 0.0
    oy: float = 0.0
    dpi: float = 300.0
    source: str = "rendered"
    raw_bytes: bytes | None = None
    _packed: bytes | None = None

    @property
    def w(self) -> int:
        if self.img is not None:
            return self.img.shape[1]
        if self._packed is not None:
            arr = cv2.imdecode(np.frombuffer(self._packed, np.uint8), cv2.IMREAD_COLOR)
            return arr.shape[1]
        return 0

    @property
    def h(self) -> int:
        if self.img is not None:
            return self.img.shape[0]
        if self._packed is not None:
            arr = cv2.imdecode(np.frombuffer(self._packed, np.uint8), cv2.IMREAD_COLOR)
            return arr.shape[0]
        return 0

    def pack(self, quality: int = 95) -> None:
        """Comprime la imagen a JPEG en memoria y libera el array (ahorra RAM)."""
        if self.img is not None and self._packed is None:
            ok, buf = cv2.imencode(".jpg", self.img, [cv2.IMWRITE_JPEG_QUALITY, quality])
            if ok:
                self._packed = buf.tobytes()
            self.img = None

    def color(self) -> np.ndarray:
        """Devuelve la imagen BGR (descomprimiendo si se había comprimido)."""
        if self.img is not None:
            return self.img
        if self._packed is not None:
            arr = cv2.imdecode(np.frombuffer(self._packed, np.uint8), cv2.IMREAD_COLOR)
            self.img = arr
            return arr
        raise RuntimeError("PageImage sin contenido de imagen")

    def x_pt(self, x_px: float) -> float:
        return self.ox + x_px * self.sx

    def y_pt(self, y_px: float) -> float:
        return self.oy + y_px * self.sy

    def rect_pt(self, bbox: tuple[float, float, float, float]) -> pymupdf.Rect:
        x0, y0, x1, y1 = bbox
        return pymupdf.Rect(self.x_pt(x0), self.y_pt(y0), self.x_pt(x1), self.y_pt(y1))


def _largest_covering_image(doc: pymupdf.Document, page: pymupdf.Page):
    """Devuelve (xref, rect, raw_bytes) de la imagen que más cubre la página."""
    best = None
    best_area = 0.0
    for img in page.get_images(full=True):
        xref = img[0]
        try:
            rects = page.get_image_rects(xref)
        except Exception:
            continue
        for r in rects:
            area = r.width * r.height
            if area > best_area:
                best_area = area
                best = (xref, r)
    if best is None:
        return None
    xref, rect = best
    page_area = page.rect.width * page.rect.height
    if page_area <= 0 or best_area < 0.9 * page_area:
        return None
    try:
        data = doc.extract_image(xref)["image"]
    except Exception:
        return None
    arr = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if arr is None:
        return None
    ih, iw = arr.shape[:2]
    aspect_img = iw / ih
    aspect_rect = rect.width / rect.height if rect.height else 0
    if aspect_rect <= 0 or abs(aspect_img - aspect_rect) / aspect_img > 0.02:
        return None
    return xref, rect, data, arr


def ensure_min_dpi(img: PageImage, min_dpi: float = 300.0) -> PageImage:
    """Reescala la imagen a al menos ``min_dpi`` para que el OCR trabaje bien.

    Muchos escaneos vienen a 75-150 dpi; el OCR (especialmente en texto
    pequeño como las notas a pie) necesita ~300 dpi. Devuelve un PageImage
    ampliado con sus factores px->pt actualizados.
    """
    if img.img is None or img.dpi >= min_dpi:
        return img
    factor = min_dpi / img.dpi
    h, w = img.img.shape[:2]
    big = cv2.resize(img.img, (int(w * factor), int(h * factor)), interpolation=cv2.INTER_CUBIC)
    return PageImage(
        img=big,
        sx=img.sx / factor,
        sy=img.sy / factor,
        ox=img.ox,
        oy=img.oy,
        dpi=min_dpi,
        source=f"{img.source}+upscaled",
        raw_bytes=img.raw_bytes,
    )


def render_page(doc: pymupdf.Document, index: int, dpi: float = 300.0) -> PageImage:
    """Obtiene la imagen de la página ``index`` (0-based) con su mapeo a puntos."""
    page = doc[index]
    if page.rotation == 0:
        found = _largest_covering_image(doc, page)
        if found is not None:
            _xref, rect, raw, arr = found
            sx = rect.width / arr.shape[1]
            sy = rect.height / arr.shape[0]
            img_dpi = arr.shape[1] / (rect.width / 72.0) if rect.width else dpi
            return PageImage(
                img=arr,
                sx=sx,
                sy=sy,
                ox=rect.x0,
                oy=rect.y0,
                dpi=img_dpi,
                source="embedded",
                raw_bytes=raw,
            )
    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB, alpha=False)
    arr = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)
    bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
    scale = 72.0 / dpi
    return PageImage(
        img=bgr,
        sx=scale,
        sy=scale,
        ox=0.0,
        oy=0.0,
        dpi=dpi,
        source="rendered",
        raw_bytes=None,
    )
```

## Archivo: `bookrebuilder/core/rebuild.py`

```python
"""Módulos 3 y 6 — reconstrucción tipográfica y generación de la página de salida.

Estrategia de colocación geométrica (núcleo de BookRebuilder):
- cada línea OCR se dibuja como texto vectorial real en su posición original:
  x = borde izquierdo de la línea, y = baseline estimada;
- el tamaño de fuente se estima de la altura de la línea y se corrige para que
  el ancho dibujado coincida con el ancho original de la línea (clamp ±30 %);
- con ``placement="word"`` cada palabra se coloca en su x original;
- los bloques con geometría rota se repliegan dentro de su rectángulo original
  (búsqueda binaria del mayor tamaño que cabe), nunca como texto corrido;
- las figuras se re-embuten como recortes optimizados en su rectángulo original;
- si la confianza es insuficiente, la página se conserva como imagen.
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pymupdf

from .config import JobConfig
from .figures import classify_figure
from .fonts import FontSet, base14_name
from .image_clean import clean_figure_crop
from .model import Block, FigureRegion, Line, OcrPage, PageLayout, PageResult
from .renderer import PageImage

_WIDTH_FIT_LO = 0.75
_WIDTH_FIT_HI = 1.30
_MIN_FS = 3.0
_MAX_FS = 200.0


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


class FontCache:
    """Cachea objetos ``pymupdf.Font`` por archivo y asigna alias para embeber."""

    def __init__(self, fontset: FontSet, headings: FontSet | None = None):
        self.fontset = fontset
        self.headings = headings
        self._fonts: dict[str, pymupdf.Font] = {}
        self._aliases: dict[str, str] = {}
        self._counter = 0

    def _font(self, path: str | None, bold: bool, italic: bool) -> pymupdf.Font:
        if path is None:
            return pymupdf.Font(fontname=base14_name(bold, italic))
        if path not in self._fonts:
            self._fonts[path] = pymupdf.Font(fontfile=path)
        return self._fonts[path]

    def entry(self, file: Path | str | None, bold: bool, italic: bool):
        """Devuelve (font, alias, fontfile) listos para insert_text."""
        file_str = str(file) if file is not None else None
        font = self._font(file_str, bold, italic)
        if file_str is None:
            return font, base14_name(bold, italic), None
        if file_str not in self._aliases:
            self._counter += 1
            self._aliases[file_str] = f"BRF{self._counter}"
        return font, self._aliases[file_str], file_str

    def set_for(self, line: Line, headings: FontSet | None) -> FontSet:
        if line.kind == "title" and headings is not None and headings.regular is not None:
            return headings
        return self.fontset


def _line_font_size(font: pymupdf.Font, text: str, target_w_pt: float, fs0: float) -> float:
    """Ajusta el tamaño para que el ancho de la línea coincida con el original."""
    fs = fs0
    if target_w_pt > 0 and text:
        w = font.text_length(text, fontsize=fs)
        if w > 0:
            fs = fs0 * _clamp(target_w_pt / w, _WIDTH_FIT_LO, _WIDTH_FIT_HI)
    return _clamp(fs, _MIN_FS, _MAX_FS)


_BODY_KINDS = ("body", "footnote", "header", "footer", "page_number")


def _line_spans(words, line_bold: bool, line_italic: bool):
    """Parte la línea en tramos consecutivos con el mismo estilo (bold, italic),
    usando los flags por palabra (con respaldo en los de la línea)."""
    spans = []
    for w in words:
        style = (w.bold or line_bold, w.italic or line_italic)
        if spans and spans[-1][0] == style:
            spans[-1][1].append(w)
        else:
            spans.append((style, [w]))
    return spans


def _place_line(
    page: pymupdf.Page,
    img: PageImage,
    line: Line,
    cache: FontCache,
    placement: str,
    body_fs_pt: float = 0.0,
) -> None:
    """Dibuja una línea como texto vectorial en su posición original.

    El texto del cuerpo usa el tamaño cuantizado de la página (mediana) para
    evitar ruido de tamaño línea a línea; los títulos sí ajustan por anchura.
    Cada tramo (span) con estilo propio (negrita/cursiva) se dibuja en la x de
    su primera palabra, lo que conserva las cursivas/negritas incrustadas.
    """
    words = line.words
    if not words or not "".join(w.text for w in words).strip():
        return
    fontset = cache.set_for(line, cache.headings)
    base_pt = img.y_pt(line.baseline_px)
    if line.kind in _BODY_KINDS and body_fs_pt > 0:
        fs = body_fs_pt
    else:
        fs = line.font_px * img.sy
        if line.kind == "title":
            font0 = (
                pymupdf.Font(fontfile=str(fontset.file_for()))
                if fontset.file_for()
                else pymupdf.Font(fontname=base14_name())
            )
            fs = _line_font_size(font0, line.text, (line.bbox[2] - line.bbox[0]) * img.sx, fs)
    for span_idx, ((bold, italic), span_words) in enumerate(_line_spans(words, line.bold, line.italic)):
        file = fontset.file_for(bold=bold, italic=italic)
        font, alias, fontfile = cache.entry(file, bold, italic)
        if placement == "word":
            for w in span_words:
                page.insert_text(
                    (img.x_pt(w.x0), base_pt),
                    w.text,
                    fontname=alias,
                    fontfile=fontfile,
                    fontsize=fs,
                    color=(0, 0, 0),
                )
        else:
            text = " ".join(w.text for w in span_words)
            x = img.x_pt(span_words[0].x0)
            if span_idx > 0:
                space_w = font.text_length(" ", fontsize=fs)
                text = " " + text
                x -= space_w
            page.insert_text(
                (x, base_pt),
                text,
                fontname=alias,
                fontfile=fontfile,
                fontsize=fs,
                color=(0, 0, 0),
            )


def _wrap_height(font: pymupdf.Font, text: str, width_pt: float, fs: float, lineheight: float) -> float:
    """Altura simulada del texto envuelto a ``width_pt`` con la fuente dada."""
    space_w = font.text_length(" ", fontsize=fs)
    lines = 1
    cur = 0.0
    for word in text.split():
        ww = font.text_length(word, fontsize=fs)
        if ww > width_pt:
            return float("inf")
        add = ww if cur == 0 else cur + space_w + ww
        if add > width_pt and cur > 0:
            lines += 1
            cur = ww
        else:
            cur = add
    return lines * fs * lineheight


def _fit_block_font(font: pymupdf.Font, text: str, width_pt: float, height_pt: float, lineheight: float) -> float:
    """Búsqueda binaria del mayor tamaño de fuente cuyo texto cabe en el rectángulo."""
    lo, hi = 3.0, 72.0
    for _ in range(16):
        mid = (lo + hi) / 2
        if _wrap_height(font, text, width_pt, mid, lineheight) <= height_pt:
            lo = mid
        else:
            hi = mid
    return lo


def _place_block_reflow(
    page: pymupdf.Page,
    img: PageImage,
    block: Block,
    cache: FontCache,
) -> None:
    """Repliegue de secours: el texto del bloque se envuelve dentro de su rectángulo."""
    text = " ".join(ln.text for ln in block.lines)
    if not text.strip():
        return
    fontset = cache.fontset
    file = fontset.file_for(bold=block.bold)
    font, alias, fontfile = cache.entry(file, block.bold, False)
    rect = img.rect_pt(block.bbox)
    rect = pymupdf.Rect(rect.x0 - 1, rect.y0 - 0.5, rect.x1 + 1, rect.y1)
    tops = sorted(ln.bbox[1] for ln in block.lines)
    heights = [ln.bbox[3] - ln.bbox[1] for ln in block.lines]
    med_h = max(1.0, float(np.median(heights))) if heights else 10.0
    gaps = [tops[i + 1] - tops[i] for i in range(len(tops) - 1) if tops[i + 1] - tops[i] > 0]
    leading = float(np.median(gaps)) if gaps else med_h * 1.45
    lineheight = _clamp(leading / med_h, 1.1, 1.7)
    fs = _fit_block_font(font, text, rect.width, rect.height, lineheight)
    page.insert_textbox(
        rect,
        text,
        fontname=alias,
        fontfile=fontfile,
        fontsize=fs,
        align=pymupdf.TEXT_ALIGN_JUSTIFY if len(block.lines) > 1 else pymupdf.TEXT_ALIGN_LEFT,
        lineheight=lineheight,
        color=(0, 0, 0),
    )


def _line_has_broken_geometry(line: Line) -> bool:
    if len(line.words) < 2:
        return False
    h = max(1.0, line.bbox[3] - line.bbox[1])
    return any(w.x0 - line.words[i - 1].x1 > 4 * h for i, w in enumerate(line.words) if i > 0)


def _block_mostly_inside_figure(block: Block, fig_rects) -> bool:
    x0, y0, x1, y1 = block.bbox
    area = max(1.0, (x1 - x0) * (y1 - y0))
    for fx0, fy0, fx1, fy1 in fig_rects:
        ix = max(0.0, min(x1, fx1) - max(x0, fx0))
        iy = max(0.0, min(y1, fy1) - max(y0, fy0))
        if (ix * iy) / area > 0.6:
            return True
    return False


def _embed_figures(
    page: pymupdf.Page,
    img: PageImage,
    figures: list[FigureRegion],
    image_quality: int,
    conservative: bool = False,
) -> int:
    """Re-embute cada figura como recorte optimizado en su posición original.

    Reglas de seguridad: nunca se emite una imagen mayoritariamente negra
    (eso sería una mancha); en modo conservador las regiones sólidas/dudosas
    se conservan como el recorte original en JPEG, sin procesar.
    """
    color = img.color()
    h, w = color.shape[:2]
    kept = 0
    for fig in figures:
        x0, y0, x1, y1 = (int(v) for v in fig.bbox)
        x0, y0 = max(0, x0 - 2), max(0, y0 - 2)
        x1, y1 = min(w, x1 + 2), min(h, y1 + 2)
        crop = color[y0:y1, x0:x1]
        if crop.size == 0:
            continue
        kind = classify_figure(color, fig.bbox)
        fig.kind = kind
        if kind == "photo":
            ok, buf = cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, int(image_quality)])
            if not ok:
                continue
        else:
            cleaned = clean_figure_crop(crop)
            dark_frac = float((cleaned < 60).mean()) if cleaned.size else 1.0
            if dark_frac > 0.5:
                if not conservative:
                    continue
                ok, buf = cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, int(image_quality)])
                if not ok:
                    continue
            else:
                ok, buf = cv2.imencode(".png", cleaned, [cv2.IMWRITE_PNG_COMPRESSION, 9])
                if not ok:
                    continue
        rect = img.rect_pt(fig.bbox)
        page.insert_image(rect, stream=buf.tobytes())
        kept += 1
    return kept


def insert_fallback_image(page: pymupdf.Page, img: PageImage, image_quality: int) -> None:
    """Conserva la página completa como imagen (página problemática)."""
    if img.raw_bytes is not None:
        page.insert_image(page.rect, stream=img.raw_bytes)
        return
    color = img.color()
    ok, buf = cv2.imencode(".jpg", color, [cv2.IMWRITE_JPEG_QUALITY, int(image_quality)])
    if ok:
        page.insert_image(page.rect, stream=buf.tobytes())
    else:
        ok_png, buf_png = cv2.imencode(".png", color)
        if ok_png:
            page.insert_image(page.rect, stream=buf_png.tobytes())


def new_output_page(out_doc: pymupdf.Document, src_page: pymupdf.Page) -> pymupdf.Page:
    """Crea una página de salida con exactamente las dimensiones y rotación originales."""
    page = out_doc.new_page(width=src_page.mediabox.width, height=src_page.mediabox.height)
    if src_page.rotation:
        page.set_rotation(src_page.rotation)
    return page


def _in_fallback(line: Line, regions) -> bool:
    x0, y0, x1, y1 = line.bbox
    for rx0, ry0, rx1, ry1 in regions:
        ix = max(0.0, min(x1, rx1) - max(x0, rx0))
        iy = max(0.0, min(y1, ry1) - max(y0, ry0))
        if ix > 0 and iy > 0:
            return True
    return False


def _embed_fallback_regions(page: pymupdf.Page, img: PageImage, regions, image_quality: int) -> int:
    """Embute como imagen los recortes de regiones que no se han podido reconstruir
    como texto fiable (cabeceras/notes muy dañadas): se conserva la información."""
    color = img.color()
    h, w = color.shape[:2]
    kept = 0
    for r in regions:
        x0, y0, x1, y1 = (int(v) for v in r)
        x0, y0 = max(0, x0 - 2), max(0, y0 - 2)
        x1, y1 = min(w, x1 + 2), min(h, y1 + 2)
        crop = color[y0:y1, x0:x1]
        if crop.size == 0:
            continue
        ok, buf = cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, int(image_quality)])
        if not ok:
            continue
        page.insert_image(img.rect_pt(r), stream=buf.tobytes())
        kept += 1
    return kept


def rebuild_page(
    out_doc: pymupdf.Document,
    src_page: pymupdf.Page,
    img: PageImage,
    layout: PageLayout,
    figures: list[FigureRegion],
    cache: FontCache,
    cfg: JobConfig,
    ocr: OcrPage,
    fallback_regions: list | None = None,
) -> PageResult:
    """Reconstruye una página: texto vectorial en posiciones originales + figuras.

    ``fallback_regions`` son rectángulos (px) de líneas/regiones cuyo OCR no es
    fiable: se embeben como imagen en lugar de texto.
    """
    page = new_output_page(out_doc, src_page)
    fig_rects = [f.bbox for f in figures]
    n_figures = (
        _embed_figures(page, img, figures, cfg.image_quality, conservative=(cfg.mode == "conservative"))
        if cfg.keep_figures
        else 0
    )
    fallback_regions = fallback_regions or []
    n_fallback = _embed_fallback_regions(page, img, fallback_regions, cfg.image_quality) if fallback_regions else 0

    for rule in layout.rules:
        page.draw_rect(img.rect_pt(rule.bbox), color=None, fill=(0, 0, 0))

    body_fs_pt = layout.body_font_px * img.sy if layout.body_font_px > 0 else 0.0
    n_lines = 0
    for block in layout.blocks:
        if _block_mostly_inside_figure(block, fig_rects):
            continue
        reflow = cfg.placement == "block" or any(_line_has_broken_geometry(ln) for ln in block.lines)
        if reflow:
            _place_block_reflow(page, img, block, cache)
            n_lines += len(block.lines)
        else:
            for line in block.lines:
                if line.kind == "rule":
                    page.draw_rect(img.rect_pt(line.bbox), color=None, fill=(0, 0, 0))
                elif _in_fallback(line, fallback_regions):
                    pass
                else:
                    _place_line(page, img, line, cache, cfg.placement, body_fs_pt=body_fs_pt)
                n_lines += 1

    return PageResult(
        index=src_page.number,
        action="rebuilt",
        words=len(ocr.words),
        mean_conf=ocr.mean_conf,
        low_conf_ratio=sum(1 for w in ocr.words if w.conf < cfg.min_word_conf) / max(1, len(ocr.words)),
        figures=n_figures + n_fallback,
        lines=n_lines,
    )
```

## Archivo: `bookrebuilder/core/pipeline.py`

```python
"""Pipeline del motor — compartido por CLI y GUI.

Orquesta por página: análisis -> imagen -> limpieza -> OCR (en paralelo con
prefetch) -> layout -> figuras -> evaluación de calidad -> reconstrucción o
conservación como imagen -> escritura del PDF de salida. El archivo original
nunca se modifica: la salida se escribe en un temporal y se mueve al destino.
"""

from __future__ import annotations

import contextlib
import os
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import pymupdf

from .config import JobConfig
from .figures import detect_figures
from .fonts import resolve_font_set
from .image_clean import clean_image
from .layout import _PAGE_NUMBER_RE, _bbox_of, _estimate_baseline, build_layout, is_suspicious_word
from .model import FigureRegion, Line, OcrPage, PageResult, RawWord, Report
from .ocr import get_engine
from .pdf_analyzer import analyze_document
from .quality import evaluate_page
from .rebuild import FontCache, insert_fallback_image, new_output_page, rebuild_page
from .renderer import PageImage, render_page


def _progress(progress_cb, phase: str, current: int, total: int, message: str) -> None:
    if progress_cb is not None:
        progress_cb(phase, current, total, message)


def _mean_conf(words) -> float:
    return sum(w.conf for w in words) / len(words) if words else 0.0


def _refine_region(engine, gray: np.ndarray, bbox, language: str, scale: int, psm: int, min_conf: float):
    """Re-OCR de un recorte (bbox en píxeles de ``gray``) reescalado ``scale``x.

    Devuelve la lista de palabras con coordenadas trasladadas al marco de
    ``gray``, o None si el motor no produjo nada.
    """
    x0, y0, x1, y1 = (int(v) for v in bbox)
    pad = 4
    x0, y0 = max(0, x0 - pad), max(0, y0 - pad)
    x1, y1 = min(gray.shape[1], x1 + pad), min(gray.shape[0], y1 + pad)
    crop = gray[y0:y1, x0:x1]
    if crop.size == 0:
        return None
    big = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    try:
        res = engine.run(big, language, psm=psm)
    except Exception:
        return None
    words = [
        RawWord(
            text=w.text,
            x0=x0 + int(round(w.x0 / scale)),
            y0=y0 + int(round(w.y0 / scale)),
            x1=x0 + int(round(w.x1 / scale)),
            y1=y0 + int(round(w.y1 / scale)),
            conf=w.conf,
            low_conf=w.conf < min_conf,
        )
        for w in res.words
        if w.text.strip()
    ]
    return words or None


def _refine_line(engine, gray, line: Line, language: str, min_conf: float):
    """Re-OCR de una línea completa a 3x (psm 7) y re-OCRa las palabras con glifos
    sospechosos. Devuelve (ok, fallback) donde fallback indica que la región debe
    conservarse como imagen."""
    old_text = line.text
    new_words = _refine_region(engine, gray, line.bbox, language, scale=3, psm=7, min_conf=min_conf)
    if new_words and (
        _mean_conf(new_words) >= max(_mean_conf(line.words), min_conf) or len(new_words) > len(line.words)
    ):
        line.words = new_words
        line.bbox = _bbox_of(new_words)
        line.baseline_px = _estimate_baseline(new_words, line.bbox)
        line.needs_refine = False
    for w in line.words:
        if is_suspicious_word(w.text) and not w.low_conf:
            fixed = _refine_region(engine, gray, (w.x0, w.y0, w.x1, w.y1), language, scale=4, psm=8, min_conf=min_conf)
            if fixed and len(fixed) == 1 and fixed[0].conf > w.conf and not is_suspicious_word(fixed[0].text):
                w.text, w.conf = fixed[0].text, fixed[0].conf
    if line.needs_refine and line.kind in ("header", "footer", "page_number", "footnote"):
        low_ratio = sum(1 for w in line.words if w.low_conf) / max(1, len(line.words))
        if low_ratio > 0.3:
            return False, True
        if line.kind == "page_number" and not _PAGE_NUMBER_RE.match(line.text.strip()):
            return False, True
        if (
            line.kind in ("header", "footer")
            and any(ch.isdigit() for ch in old_text)
            and not any(ch.isdigit() for ch in line.text)
        ):
            return False, True
        if _mean_conf([w for w in line.words if not w.low_conf]) < min_conf:
            return False, True
    return not line.needs_refine, False


def run_job(cfg: JobConfig, progress_cb=None) -> Report:
    """Ejecuta un trabajo de reconstrucción completo y devuelve el informe."""
    t0 = time.monotonic()
    cfg = cfg.resolved()
    src_path = Path(cfg.input_path).resolve()
    dst_path = Path(cfg.output_path).resolve()
    if not src_path.is_file():
        raise FileNotFoundError(f"No existe el archivo de entrada: {src_path}")
    if src_path == dst_path:
        raise ValueError("La salida debe ser distinta de la entrada (el original nunca se modifica)")
    if dst_path.exists() and not cfg.overwrite:
        raise FileExistsError(f"Ya existe {dst_path} (usa --overwrite para reemplazarla)")
    dst_path.parent.mkdir(parents=True, exist_ok=True)

    src = pymupdf.open(src_path)
    out = pymupdf.open()
    prev_mupdf_errors = pymupdf.TOOLS.mupdf_display_errors()
    pymupdf.TOOLS.mupdf_display_errors(False)
    try:
        out.set_metadata({k: v for k, v in (src.metadata or {}).items() if v})
        infos = analyze_document(src)
        total = src.page_count
        selected = cfg.pages if cfg.pages is not None else set(range(1, total + 1))
        selected = {p for p in selected if 1 <= p <= total}

        engine = get_engine(cfg.engine)
        fontset = resolve_font_set(cfg.font, cfg.extra_font_dirs)
        headings = resolve_font_set(cfg.font_headings, cfg.extra_font_dirs) if cfg.font_headings else None
        cache = FontCache(fontset, headings)

        results: list[PageResult] = []
        workers = max(1, cfg.workers)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            pending: dict[int, tuple] = {}

            def submit(index: int) -> None:
                """Renderiza y limpia a resolución nativa (barato) y lanza el OCR
                en paralelo sobre la imagen reescalada a ``cfg.ocr_dpi``."""
                info = infos[index]
                img = render_page(src, index, dpi=cfg.dpi)
                cleaned = clean_image(img.img)
                scale = max(1.0, cfg.ocr_dpi / img.dpi) if img.dpi > 0 else 1.0
                if scale > 1.0:
                    h, w = cleaned.gray.shape
                    size = (int(w * scale), int(h * scale))
                    gray_ocr = cv2.resize(cleaned.gray, size, interpolation=cv2.INTER_CUBIC)
                    color_ocr = cv2.resize(cleaned.color, size, interpolation=cv2.INTER_CUBIC)
                else:
                    gray_ocr = cleaned.gray
                    color_ocr = cleaned.color
                work = PageImage(
                    img=color_ocr,
                    sx=img.sx / scale,
                    sy=img.sy / scale,
                    ox=img.ox,
                    oy=img.oy,
                    dpi=img.dpi * scale,
                    source=f"{img.source}+ocr{int(img.dpi * scale)}",
                    raw_bytes=img.raw_bytes,
                )
                work.pack()
                future = pool.submit(engine.run, gray_ocr, cfg.language)
                pending[index] = (info, work, cleaned.binary, scale, future)

            for index in range(total):
                page_no = index + 1
                info = infos[index]
                _progress(progress_cb, "análisis", index, total, f"Página {page_no}/{total}")
                if page_no not in selected:
                    out.insert_pdf(src, from_page=index, to_page=index)
                    results.append(PageResult(index=index, action="copied_range", notes=["fuera del rango --pages"]))
                    continue
                if info.has_digital_text:
                    out.insert_pdf(src, from_page=index, to_page=index)
                    results.append(PageResult(index=index, action="copied_text", notes=["ya tenía texto digital"]))
                    continue
                if info.is_blank:
                    new_output_page(out, src[index])
                    results.append(PageResult(index=index, action="blank"))
                    continue

                if index not in pending:
                    submit(index)
                for ahead in range(1, workers + 1):
                    j = index + ahead
                    if (
                        j < total
                        and j not in pending
                        and (j + 1) in selected
                        and not infos[j].has_digital_text
                        and not infos[j].is_blank
                    ):
                        submit(j)

                _progress(progress_cb, "ocr", page_no, total, f"OCR página {page_no}/{total}")
                w_info, img, binary_native, scale, future = pending.pop(index)
                try:
                    ocr = future.result()
                except Exception as exc:
                    new_output_page(out, src[index])
                    insert_fallback_image(out[-1], img, cfg.image_quality)
                    results.append(
                        PageResult(index=index, action="image_fallback", notes=[f"REVISAR: error de OCR: {exc}"])
                    )
                    continue

                if scale > 1.0:
                    binary_ocr = cv2.resize(binary_native, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)
                else:
                    binary_ocr = binary_native
                layout = build_layout(ocr, binary_ocr, min_conf=cfg.min_word_conf)
                fallback_regions: list = []
                if any(ln.needs_refine for b in layout.blocks for ln in b.lines):
                    gray_ocr = cv2.cvtColor(img.color(), cv2.COLOR_BGR2GRAY)
                    for block in layout.blocks:
                        for line in block.lines:
                            if line.kind == "rule" or not line.needs_refine:
                                continue
                            ok, fb = _refine_line(engine, gray_ocr, line, cfg.language, cfg.min_word_conf)
                            if fb:
                                fallback_regions.append(line.bbox)
                if cfg.keep_figures:
                    if scale > 1.0:
                        ocr_native = OcrPage(
                            words=[
                                RawWord(
                                    text=w.text,
                                    x0=int(w.x0 / scale),
                                    y0=int(w.y0 / scale),
                                    x1=int(w.x1 / scale),
                                    y1=int(w.y1 / scale),
                                    conf=w.conf,
                                    block_hint=w.block_hint,
                                    line_hint=w.line_hint,
                                )
                                for w in ocr.words
                            ],
                            img_w=binary_native.shape[1],
                            img_h=binary_native.shape[0],
                            engine=ocr.engine,
                        )
                    else:
                        ocr_native = ocr
                    figs_native = detect_figures(
                        binary_native,
                        ocr_native,
                        min_area_frac=cfg.figure_min_area_frac,
                        keep_dubious=cfg.keep_dubious_figures,
                    )
                    figures = [
                        FigureRegion(
                            bbox=(f.bbox[0] * scale, f.bbox[1] * scale, f.bbox[2] * scale, f.bbox[3] * scale),
                            kind=f.kind,
                            dubious=f.dubious,
                        )
                        for f in figs_native
                    ]
                else:
                    figures = []
                action, notes = evaluate_page(ocr, w_info, cfg)

                _progress(progress_cb, "reconstrucción", page_no, total, f"Reconstruyendo página {page_no}/{total}")
                if action == "text":
                    res = rebuild_page(
                        out, src[index], img, layout, figures, cache, cfg, ocr, fallback_regions=fallback_regions
                    )
                    res.notes.extend(notes)
                    if fallback_regions:
                        res.notes.append(
                            f"{len(fallback_regions)} región(es) conservada(s) como imagen por baja confianza"
                        )
                else:
                    page = new_output_page(out, src[index])
                    insert_fallback_image(page, img, cfg.image_quality)
                    res = PageResult(
                        index=index,
                        action="image_fallback",
                        words=len(ocr.words),
                        mean_conf=ocr.mean_conf,
                        notes=notes,
                    )
                if w_info.has_ocr_layer:
                    res.notes.append("tenía capa OCR invisible (p. ej. ocrmypdf): reconstruida como texto vectorial")
                results.append(res)

        _progress(progress_cb, "guardado", total, total, "Guardando PDF de salida")
        fd, tmp_name = tempfile.mkstemp(prefix="bookrebuilder_", suffix=".pdf", dir=str(dst_path.parent))
        os.close(fd)
        try:
            out.save(tmp_name, garbage=4, deflate=True)
            os.replace(tmp_name, dst_path)
        except Exception:
            with contextlib.suppress(OSError):
                os.unlink(tmp_name)
            raise
    finally:
        pymupdf.TOOLS.mupdf_display_errors(prev_mupdf_errors)
        out.close()
        src.close()

    report = Report(src=src_path, dst=dst_path, pages_total=total)
    report.src_bytes = src_path.stat().st_size
    report.dst_bytes = dst_path.stat().st_size
    report.duration_s = time.monotonic() - t0
    report.page_results = results
    confs = [r.mean_conf for r in results if r.words > 0]
    for r in results:
        if r.action == "rebuilt":
            report.pages_rebuilt += 1
        elif r.action == "image_fallback":
            report.pages_image_fallback += 1
        elif r.action == "blank":
            report.pages_blank += 1
        else:
            report.pages_copied += 1
        report.words_total += r.words
        report.figures_kept += r.figures
        if r.needs_review:
            report.review_pages.append(r.index + 1)
    if confs:
        report.mean_conf = sum(confs) / len(confs)
    return report
```

## Archivo: `tests/conftest.py`

```python
"""Utilidades de test: genera PDF "escaneados" sintéticos a partir de PDF de texto."""

from __future__ import annotations

import cv2
import numpy as np
import pymupdf
import pytest

A4 = (595.0, 842.0)

SAMPLE_PAGES: list[list[tuple[str, float, float, float, bool]]] = [
    [
        ("Capítulo primero", 180.0, 120.0, 22.0, True),
        ("En un lugar de la Mancha", 72.0, 200.0, 11.0, False),
        ("de cuyo nombre no quiero acordarme, no ha mucho", 72.0, 220.0, 11.0, False),
        ("tiempo que vivía un hidalgo de los de lanza en", 72.0, 240.0, 11.0, False),
        ("astillero, adarga antigua, rocín flaco y galgo", 72.0, 260.0, 11.0, False),
        ("corredor.", 72.0, 280.0, 11.0, False),
        ("1", 290.0, 800.0, 10.0, False),
    ],
    [
        ("Segunda página del relato", 72.0, 100.0, 11.0, False),
        ("El texto continúa aquí con más aventuras del", 72.0, 130.0, 11.0, False),
        ("hidalgo famoso, narradas con todo detalle y", 72.0, 150.0, 11.0, False),
        ("prolijidad por el autor original.", 72.0, 170.0, 11.0, False),
        ("2", 290.0, 800.0, 10.0, False),
    ],
    [],
]


def make_text_pdf(path, pages=SAMPLE_PAGES, size=A4) -> None:
    """Crea un PDF born-digital con líneas de texto en posiciones conocidas."""
    doc = pymupdf.open()
    for lines in pages:
        page = doc.new_page(width=size[0], height=size[1])
        for text, x, y, fs, bold in lines:
            page.insert_text((x, y), text, fontname="tibo" if bold else "tiro", fontsize=fs)
    doc.save(str(path))
    doc.close()


def scanify(
    src_pdf,
    dst_pdf,
    dpi: int = 300,
    tint=(255, 240, 200),
    noise: float = 5.0,
    jpeg_quality: int = 85,
    noise_only_page: int | None = None,
) -> None:
    """Convierte un PDF de texto en un PDF "escaneado": cada página es una imagen JPEG
    amarillenta y con ruido. Si ``noise_only_page`` es un índice, esa página recibe
    solo ruido (sin texto), para probar el fallback a imagen."""
    src = pymupdf.open(src_pdf)
    out = pymupdf.open()
    rng = np.random.default_rng(42)
    for i, page in enumerate(src):
        w_pt, h_pt = page.rect.width, page.rect.height
        if noise_only_page is not None and i == noise_only_page:
            h_px, w_px = int(h_pt * dpi / 72), int(w_pt * dpi / 72)
            arr = np.full((h_px, w_px, 3), 190, np.float32)
            arr += rng.normal(0, 45, arr.shape)
            arr = np.clip(arr, 0, 255).astype(np.uint8)
        else:
            pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB)
            arr = (
                np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3].astype(np.float32)
            )
            factor = np.array([tint[0] / 255.0, tint[1] / 255.0, tint[2] / 255.0], np.float32)
            arr = arr * factor + rng.normal(0, noise, arr.shape)
            arr = np.clip(arr, 0, 255).astype(np.uint8)
        bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
        ok, buf = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, jpeg_quality])
        assert ok
        npage = out.new_page(width=w_pt, height=h_pt)
        npage.insert_image(npage.rect, stream=buf.tobytes())
    out.save(str(dst_pdf))
    out.close()
    src.close()


@pytest.fixture
def scanned_pdf(tmp_path):
    """PDF escaneado sintético de 3 páginas (la 3.ª solo tiene ruido)."""
    text_pdf = tmp_path / "original.pdf"
    scan_pdf = tmp_path / "escaneado.pdf"
    pages = [list(p) for p in SAMPLE_PAGES]
    make_text_pdf(text_pdf, pages)
    scanify(text_pdf, scan_pdf, noise_only_page=2)
    return scan_pdf, text_pdf
```

## Archivo: `tests/test_config.py`

```python
"""Tests de configuración: rangos de páginas, presets de modo y TOML."""

from __future__ import annotations

import pytest

from bookrebuilder.core.config import JobConfig, format_page_set, parse_page_range


def test_parse_page_range_simple():
    assert parse_page_range("1,3-5,10-20") == {1, 3, 4, 5, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20}


def test_parse_page_range_invalid():
    with pytest.raises(ValueError):
        parse_page_range("5-2")
    with pytest.raises(ValueError):
        parse_page_range("")


def test_format_page_set_roundtrip():
    pages = {1, 2, 3, 5, 7, 8, 9}
    assert format_page_set(pages) == "1-3,5,7-9"
    assert parse_page_range(format_page_set(pages)) == pages


def test_resolved_applies_mode_presets(tmp_path):
    cfg = JobConfig(input_path=tmp_path / "in.pdf", mode="aggressive")
    r = cfg.resolved()
    assert r.min_word_conf == 30.0
    assert r.page_min_conf == 55.0
    assert r.output_path.name == "in-reconstruido.pdf"


def test_resolved_quality_preset(tmp_path):
    cfg = JobConfig(input_path=tmp_path / "in.pdf", quality="high")
    assert cfg.resolved().image_quality == 92


def test_resolved_bad_mode(tmp_path):
    with pytest.raises(ValueError):
        JobConfig(input_path=tmp_path / "in.pdf", mode="inventado").resolved()


def test_from_toml(tmp_path):
    cfg_file = tmp_path / "job.toml"
    cfg_file.write_text(
        '[job]\ninput_path = "libro.pdf"\nlanguage = "spa"\npages = "1-10"\nmode = "conservative"\n',
        encoding="utf-8",
    )
    cfg = JobConfig.from_toml(cfg_file, input_path=tmp_path / "libro.pdf")
    assert cfg.language == "spa"
    assert cfg.pages == set(range(1, 11))
    assert cfg.mode == "conservative"
```

## Archivo: `tests/test_figures.py`

```python
"""Tests de detección de figuras: rechazo de texto disfrazado, manchas sólidas y bordes."""

from __future__ import annotations

import cv2
import numpy as np

from bookrebuilder.core.figures import _looks_like_text, detect_figures
from bookrebuilder.core.model import OcrPage, RawWord


def _ocr_with_words(words):
    return OcrPage(words=words, img_w=1000, img_h=1400)


def test_rejects_solid_black_blob():
    binary = np.zeros((1400, 1000), np.uint8)
    cv2.rectangle(binary, (400, 600), (600, 800), 255, -1)
    ocr = _ocr_with_words([])
    figs = detect_figures(binary, ocr, min_area_frac=0.005)
    assert figs == []


def test_rejects_border_shadow():
    binary = np.zeros((1400, 1000), np.uint8)
    binary[:, :30] = 255
    ocr = _ocr_with_words([])
    figs = detect_figures(binary, ocr, min_area_frac=0.005)
    assert figs == []


def test_rejects_textlike_region():
    binary = np.zeros((1400, 1000), np.uint8)
    for y in range(500, 700, 25):
        cv2.putText(binary, "texto de prueba", (400, y), cv2.FONT_HERSHEY_SIMPLEX, 0.8, 255, 2)
    ocr = _ocr_with_words([])
    figs = detect_figures(binary, ocr, min_area_frac=0.005)
    assert figs == []


def test_keeps_real_drawing():
    binary = np.zeros((1400, 1000), np.uint8)
    cv2.circle(binary, (500, 700), 120, 255, 6)
    cv2.line(binary, (350, 700), (650, 700), 255, 4)
    ocr = _ocr_with_words([])
    figs = detect_figures(binary, ocr, min_area_frac=0.005)
    assert len(figs) == 1
    assert not figs[0].dubious


def test_ocr_words_are_masked():
    binary = np.zeros((1400, 1000), np.uint8)
    cv2.putText(binary, "hola mundo", (100, 200), cv2.FONT_HERSHEY_SIMPLEX, 1.0, 255, 3)
    word = RawWord(text="hola mundo", x0=95, y0=165, x1=265, y1=215, conf=90)
    ocr = _ocr_with_words([word])
    figs = detect_figures(binary, ocr, min_area_frac=0.001)
    assert figs == []


def test_looks_like_text_bands():
    roi = np.zeros((200, 300), np.uint8)
    for y in range(20, 180, 30):
        roi[y : y + 8, 20:280] = 255
    assert _looks_like_text(roi)
    solid = np.zeros((200, 300), np.uint8)
    cv2.circle(solid, (150, 100), 80, 255, -1)
    assert not _looks_like_text(solid)
```

## Archivo: `tests/test_geometry_fonts.py`

```python
"""Tests de conversión de coordenadas píxel↔puntos y de resolución de fuentes."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from bookrebuilder.core.fonts import resolve_font_set
from bookrebuilder.core.renderer import PageImage


def test_page_image_coordinate_mapping():
    img = PageImage(img=np.zeros((3508, 2480, 3), np.uint8), sx=72 / 300, sy=72 / 300, dpi=300.0)
    assert img.x_pt(2480) == pytest.approx(595.2)
    assert img.y_pt(3508) == pytest.approx(841.92)
    r = img.rect_pt((100, 200, 300, 260))
    assert (r.x0, r.y0, r.x1, r.y1) == pytest.approx((24.0, 48.0, 72.0, 62.4))


def test_page_image_pack_unpack():
    arr = np.full((200, 100, 3), 128, np.uint8)
    img = PageImage(img=arr, sx=1.0, sy=1.0)
    img.pack()
    assert img.img is None
    back = img.color()
    assert back.shape == (200, 100, 3)
    assert back[0, 0, 0] > 100


def test_resolve_font_set_from_dirs():
    fonts_dir = Path.home() / ".local/share/fonts"
    if not fonts_dir.is_dir() or not any(fonts_dir.glob("*.ttf")):
        import pytest

        pytest.skip("no hay fuentes de prueba en el sistema")
    fs = resolve_font_set("DejaVu Serif", extra_dirs=(fonts_dir,))
    assert fs.regular is not None and fs.regular.is_file()
    assert fs.bold is not None
    assert fs.file_for(bold=True).name.endswith("Bold.ttf")


def test_resolve_unknown_family_falls_back():
    fs = resolve_font_set("FuenteQueNoExiste12345", extra_dirs=(Path.home() / ".local/share/fonts",))
    if fs.regular is None:
        assert fs.embedded is False
    else:
        assert fs.regular.is_file()
```

## Archivo: `tests/test_layout.py`

```python
"""Tests del agrupado geométrico de palabras en líneas y bloques."""

from __future__ import annotations

from bookrebuilder.core.layout import build_layout, group_lines
from bookrebuilder.core.model import OcrPage, RawWord


def _word(text, x0, y0, x1, y1, conf=95.0):
    return RawWord(text=text, x0=x0, y0=y0, x1=x1, y1=y1, conf=conf)


def test_group_lines_two_columns():
    words = []
    for y in (100, 140, 180):
        words += [_word("izq", 100, y, 160, y + 30), _word("col", 140, y, 200, y + 30)]
        words += [_word("der", 400, y, 460, y + 30), _word("col", 440, y, 500, y + 30)]
    lines = group_lines(words)
    assert len(lines) == 6
    for ln in lines:
        assert len(ln.words) == 2
    assert all(ln.font_px > 0 for ln in lines)
    assert all(ln.bbox[1] < ln.baseline_px <= ln.bbox[3] for ln in lines)


def test_build_layout_blocks_and_order():
    words = []
    for y in (100, 140, 180):
        words += [_word("a", 100, y, 150, y + 28), _word("b", 160, y, 210, y + 28)]
        words += [_word("c", 400, y, 450, y + 28), _word("d", 460, y, 510, y + 28)]
    title = [_word("TITULO", 200, 40, 390, 78)]
    ocr = OcrPage(words=words + title, img_w=600, img_h=800, engine="test")
    layout = build_layout(ocr, binary=None, min_conf=40.0)
    assert len(layout.blocks) == 3
    assert layout.blocks[0].lines[0].kind == "title"
    body_kinds = [ln.kind for b in layout.blocks[1:] for ln in b.lines]
    assert set(body_kinds) == {"body"}
    assert layout.body_font_px > 0


def test_low_conf_words_kept_but_flagged():
    words = [_word("bien", 100, 100, 150, 128, conf=90), _word("mal", 160, 100, 200, 128, conf=10)]
    ocr = OcrPage(words=words, img_w=600, img_h=800)
    layout = build_layout(ocr, binary=None, min_conf=40.0)
    all_words = [w for b in layout.blocks for ln in b.lines for w in ln.words]
    assert [w.text for w in all_words] == ["bien", "mal"]
    by_text = {w.text: w for w in all_words}
    assert by_text["mal"].low_conf is True and by_text["bien"].low_conf is False


def test_page_number_classification():
    words = [_word("42", 280, 760, 310, 790, conf=99)]
    ocr = OcrPage(words=words, img_w=600, img_h=800)
    layout = build_layout(ocr, binary=None, min_conf=40.0)
    assert layout.blocks[0].lines[0].kind in ("page_number", "footer")


def test_rule_detection():
    words = [
        _word("texto normal", 100, 100, 250, 128),
        _word("----", 100, 200, 400, 206),
        _word("nota", 100, 220, 160, 240),
    ]
    ocr = OcrPage(words=words, img_w=600, img_h=800)
    layout = build_layout(ocr, binary=None, min_conf=40.0)
    assert any(r.kind == "rule" for r in layout.rules)
    assert all(ln.kind != "rule" for b in layout.blocks for ln in b.lines)


def test_italic_slant_detection():
    import numpy as np

    h, w = 800, 600
    binary = np.zeros((h, w), np.uint8)
    for y in range(100, 170):
        x = 200 - int((y - 100) * 0.3)
        binary[y, x : x + 6] = 255
    for y in range(300, 370):
        binary[y, 100:106] = 255
    words = [
        _word("cursiva", 120, 95, 210, 175),
        _word("normal", 90, 295, 200, 375),
    ]
    ocr = OcrPage(words=words, img_w=w, img_h=h)
    layout = build_layout(ocr, binary=binary, min_conf=40.0)
    italic_flags = {ln.text: ln.italic for b in layout.blocks for ln in b.lines}
    assert italic_flags.get("cursiva") is True
    assert italic_flags.get("normal") is False


def test_ensure_min_dpi_upscales():
    import numpy as np

    from bookrebuilder.core.renderer import PageImage, ensure_min_dpi

    img = PageImage(img=np.zeros((100, 80, 3), np.uint8), sx=1.0, sy=1.0, dpi=87.0)
    big = ensure_min_dpi(img, min_dpi=300.0)
    assert big.dpi == 300.0
    assert big.w > 80 and big.h > 100
    assert abs(big.sx - 1.0 * 87 / 300) < 1e-9
    same = ensure_min_dpi(PageImage(img=np.zeros((10, 10, 3), np.uint8), sx=1, sy=1, dpi=300), 300.0)
    assert same.dpi == 300.0 and same.w == 10


def test_italic_no_false_positives_on_noisy_short_line():
    import numpy as np

    h, w = 800, 600
    binary = np.zeros((h, w), np.uint8)
    for y in range(100, 170):
        x = 200 - int((y - 100) * 0.3)
        binary[y, x : x + 6] = 255
    for y in range(300, 370):
        binary[y, 100:106] = 255
    for y in (500, 503, 506):
        binary[y, 200:230] = 255
    words = [
        _word("cursiva", 120, 95, 210, 175),
        _word("normal", 90, 295, 200, 375),
        _word("corta", 195, 495, 235, 510),
    ]
    ocr = OcrPage(words=words, img_w=w, img_h=h)
    layout = build_layout(ocr, binary=binary, min_conf=40.0)
    flags = {ln.text: ln.italic for b in layout.blocks for ln in b.lines}
    assert flags["cursiva"] is True
    assert flags["normal"] is False
    assert flags["corta"] is False
```

## Archivo: `tests/test_ocr_tesseract.py`

```python
"""Tests del parseo TSV del motor Tesseract (con datos de ejemplo, sin binario)."""

from __future__ import annotations

from bookrebuilder.core.ocr.tesseract_engine import parse_tsv

TSV_SAMPLE = """level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext
1\t1\t0\t0\t0\t0\t0\t0\t2480\t3508\t0\t
2\t1\t1\t0\t0\t0\t100\t100\t500\t80\t0\t
3\t1\t1\t1\t0\t0\t100\t100\t500\t40\t0\t
4\t1\t1\t1\t1\t0\t100\t100\t500\t40\t0\t
5\t1\t1\t1\t1\t1\t100\t100\t120\t30\t96.5\tHola
5\t1\t1\t1\t1\t2\t230\t100\t150\t30\t88.0\tmundo
5\t1\t1\t1\t2\t1\t100\t150\t200\t32\t-1\t
"""


def test_parse_tsv_words():
    page = parse_tsv(TSV_SAMPLE, img_w=2480, img_h=3508)
    assert len(page.words) == 2
    w0, w1 = page.words
    assert w0.text == "Hola"
    assert (w0.x0, w0.y0, w0.x1, w0.y1) == (100, 100, 220, 130)
    assert w0.conf == 96.5
    assert w0.block_hint == 1 and w0.line_hint == 1
    assert w1.text == "mundo" and w1.conf == 88.0
    assert page.img_w == 2480
    assert abs(page.mean_conf - 92.25) < 1e-6


def test_parse_tsv_empty():
    page = parse_tsv("level\tpage_num\n1\t1\n", img_w=100, img_h=100)
    assert page.words == []
    assert page.mean_conf == 0.0
```

## Archivo: `tests/test_pipeline_e2e.py`

```python
"""Test end-to-end: PDF escaneado sintético -> PDF reconstruido con texto vectorial.

Usa el primer motor OCR disponible (tesseract o rapidocr).
"""

from __future__ import annotations

import hashlib

import pymupdf
import pytest

from bookrebuilder.core.config import JobConfig
from bookrebuilder.core.ocr import engine_available
from bookrebuilder.core.pipeline import run_job

pytestmark = pytest.mark.skipif(
    not (engine_available("tesseract") or engine_available("rapidocr")),
    reason="no hay motor OCR disponible en este entorno",
)


def _sha256(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_e2e_rebuild(scanned_pdf, tmp_path):
    scan_pdf, _text_pdf = scanned_pdf
    out_pdf = tmp_path / "reconstruido.pdf"
    before = _sha256(scan_pdf)

    cfg = JobConfig(
        input_path=scan_pdf,
        output_path=out_pdf,
        language="spa",
        engine="auto",
        font="DejaVu Serif",
        mode="balanced",
        pages={1, 2, 3},
        workers=2,
        overwrite=True,
    )
    report = run_job(cfg)

    assert _sha256(scan_pdf) == before, "el archivo original no debe modificarse"
    assert out_pdf.is_file()
    assert report.pages_total == 3
    assert report.pages_rebuilt >= 1
    assert report.pages_image_fallback == 1
    assert 3 in report.review_pages

    src = pymupdf.open(scan_pdf)
    dst = pymupdf.open(out_pdf)
    assert dst.page_count == src.page_count == 3
    for i in range(3):
        assert abs(dst[i].rect.width - src[i].rect.width) < 0.01
        assert abs(dst[i].rect.height - src[i].rect.height) < 0.01

    page0_text = dst[0].get_text()
    assert "Cap" in page0_text or "apitulo" in page0_text
    words = dst[0].get_text("words")
    assert words, "la página reconstruida debe tener texto seleccionable"
    xs = [w[0] for w in words]
    assert min(xs) < 90, "el margen izquierdo original (~72 pt) debe conservarse"

    assert report.dst_bytes < report.src_bytes, "el PDF reconstruido debe ser más pequeño"
    assert report.reduction_pct > 0
    src.close()
    dst.close()


def test_e2e_pages_subset(scanned_pdf, tmp_path):
    scan_pdf, _ = scanned_pdf
    out_pdf = tmp_path / "parcial.pdf"
    cfg = JobConfig(
        input_path=scan_pdf,
        output_path=out_pdf,
        engine="auto",
        pages={2},
        overwrite=True,
    )
    report = run_job(cfg)
    assert report.pages_total == 3
    assert report.pages_rebuilt == 1
    assert report.pages_copied == 2
    with pymupdf.open(out_pdf) as dst:
        assert dst.page_count == 3
        assert "Segunda" in dst[1].get_text()


def _add_invisible_ocr_layer(scan_pdf, dst_path):
    """Simula la capa de texto invisible de ocrmypdf (render mode 3) sobre el escaneo."""
    src = pymupdf.open(scan_pdf)
    out = pymupdf.open()
    out.insert_pdf(src)
    src.close()
    for page in out:
        page.insert_text((72.0, 120.0), "capa invisible uno", render_mode=3)
        page.insert_text((72.0, 140.0), "capa invisible dos", render_mode=3)
    out.save(str(dst_path))
    out.close()


def test_analyzer_invisible_layer_is_not_digital_text(scanned_pdf, tmp_path):
    scan_pdf, _ = scanned_pdf
    from bookrebuilder.core.pdf_analyzer import analyze_page

    with pymupdf.open(scan_pdf) as doc:
        info = analyze_page(doc, 0)
    assert not info.has_digital_text
    assert not info.has_ocr_layer

    layered = tmp_path / "con-ocrmypdf.pdf"
    _add_invisible_ocr_layer(scan_pdf, layered)
    with pymupdf.open(layered) as doc:
        info = analyze_page(doc, 0)
    assert not info.has_digital_text, "la capa invisible NO es texto digital real"
    assert info.has_ocr_layer, "debe detectarse como capa OCR de otra herramienta"

    with pymupdf.open(layered) as doc:
        doc[0].insert_text((72.0, 200.0), "texto visible", render_mode=0)
        info = analyze_page(doc, 0)
    assert info.has_digital_text, "el texto visible sí cuenta como texto digital"


def test_e2e_ocrmypdf_input_is_rebuilt(scanned_pdf, tmp_path):
    scan_pdf, _ = scanned_pdf
    layered = tmp_path / "con-ocrmypdf.pdf"
    out_pdf = tmp_path / "reconstruido.pdf"
    _add_invisible_ocr_layer(scan_pdf, layered)

    cfg = JobConfig(
        input_path=layered,
        output_path=out_pdf,
        language="spa",
        engine="auto",
        font="DejaVu Serif",
        mode="balanced",
        pages={1, 2, 3},
        workers=2,
        overwrite=True,
    )
    report = run_job(cfg)

    assert report.pages_copied == 0, "ninguna página debe copiarse por 'ya tenía texto'"
    assert report.pages_rebuilt >= 1, "el escaneo con capa invisible debe reconstruirse"
    assert report.dst_bytes < report.src_bytes, "la reconstrucción debe reducir el peso"

    with pymupdf.open(out_pdf) as dst:
        page0_text = dst[0].get_text()
        assert "capa invisible" not in page0_text, "la capa invisible original no debe persistir"
        words = dst[0].get_text("words")
        assert words, "la página reconstruida debe tener texto seleccionable"
    notes = [n for r in report.page_results for n in r.notes if "ocrmypdf" in n]
    assert notes, "el informe debe anotar que la capa invisible fue sustituida"
```

## Archivo: `tests/test_regression_styles.py`

```python
"""Tests de regresión tras la re-evaluación externa (intento 2 peor que intento 1):

R1: en una página de texto plano, <1 % de las palabras deben marcarse con estilo
    (negrita/cursiva) falso.
R2: los spans de estilo deben emitir espacios reales: el texto extraído del PDF
    reconstruido debe contener las palabras como tokens separados (buscable).
"""

from __future__ import annotations

import cv2
import numpy as np
import pymupdf

from bookrebuilder.core.fonts import resolve_font_set
from bookrebuilder.core.layout import build_layout
from bookrebuilder.core.model import Line, OcrPage, RawWord
from bookrebuilder.core.rebuild import FontCache, _place_line
from bookrebuilder.core.renderer import PageImage


def _plain_page_binary(n_lines=20, n_words=8):
    h, w = 1400, 1000
    binary = np.zeros((h, w), np.uint8)
    words = []
    y = 100
    for li in range(n_lines):
        x = 100
        for wi in range(n_words):
            text = f"palabra{li}{wi}"
            cv2.putText(binary, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, 0.9, 255, 2)
            tw = int(cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.9, 2)[0][0])
            words.append(RawWord(text=text, x0=x, y0=y - 30, x1=x + tw, y1=y + 8, conf=95))
            x += tw + 18
        y += 50
    return binary, words, w, h


def test_plain_page_has_less_than_1pct_styled_words():
    binary, words, w, h = _plain_page_binary()
    ocr = OcrPage(words=words, img_w=w, img_h=h)
    layout = build_layout(ocr, binary=binary, min_conf=40.0)
    all_words = [wd for b in layout.blocks for ln in b.lines for wd in ln.words]
    styled = [wd for wd in all_words if wd.bold or wd.italic]
    assert len(all_words) > 100
    assert len(styled) / len(all_words) < 0.01, f"{len(styled)}/{len(all_words)} palabras con estilo falso"


def test_spans_emit_real_spaces_so_text_stays_searchable():
    fs = resolve_font_set("DejaVu Serif")
    assert fs.regular is not None, "se necesita DejaVu Serif para el test"
    cache = FontCache(fs)
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    img = PageImage(img=np.zeros((3508, 2480, 3), np.uint8), sx=72 / 300, sy=72 / 300, dpi=300.0)
    words = [
        RawWord(text="Necesito", x0=300, y0=400, x1=450, y1=440, conf=95),
        RawWord(text="esa", x0=460, y0=400, x1=500, y1=440, conf=95, bold=True),
        RawWord(text="costumbre", x0=510, y0=400, x1=650, y1=440, conf=95, italic=True),
        RawWord(text="para", x0=660, y0=400, x1=720, y1=440, conf=95),
    ]
    line = Line(words=words, bbox=(300, 400, 720, 440), font_px=40, baseline_px=435)
    _place_line(page, img, line, cache, "line", body_fs_pt=12.0)
    text = page.get_text()
    tokens = text.split()
    for expected in ("Necesito", "esa", "costumbre", "para"):
        assert expected in tokens, f"{expected!r} no aparece como token separado en {tokens!r}"
    doc.close()


def test_e2e_extracted_tokens_match_ocr_words(scanned_pdf, tmp_path):
    from bookrebuilder.core.config import JobConfig
    from bookrebuilder.core.pipeline import run_job

    scan_pdf, text_pdf = scanned_pdf
    out_pdf = tmp_path / "out.pdf"
    cfg = JobConfig(input_path=scan_pdf, output_path=out_pdf, engine="auto", pages={1}, overwrite=True)
    rep = run_job(cfg)
    ocr_words = rep.page_results[0].words
    with pymupdf.open(out_pdf) as dst:
        extracted = len(dst[0].get_text("words"))
    assert extracted >= 0.8 * ocr_words, f"extraídas {extracted} de {ocr_words} palabras OCR (¿se fusionan spans?)"
    with pymupdf.open(text_pdf) as orig:
        orig_tokens = set(orig[0].get_text().split())
    with pymupdf.open(out_pdf) as dst:
        out_tokens = set(dst[0].get_text().split())
    common = orig_tokens & out_tokens
    assert len(common) >= 0.5 * len(orig_tokens), "la mayoría de palabras del original deberían ser buscables"
```
