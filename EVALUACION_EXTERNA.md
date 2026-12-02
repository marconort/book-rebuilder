# BookRebuilder — Informe de evaluación externa y entrega de código para auditoría independiente

**Repositorio:** `marconort/book-rebuilder`, PR #1 (`vibe/bookrebuilder-fase2-fe9118`)
**Código incluido:** Apéndice A regenerado en el HEAD evaluado del intento 13 (rama del PR #1). Los estados evaluados por intento fueron: intento 1 = base del PR; intento 2 = `9383900`; intento 3 = `9d4ce81`; intento 13 = código de Claude reubicado y fusionado (ver §9)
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


## 9. Cuarta evaluación (intentó 13, `naomi-prueba13.pdf`, código de Claude en `9b2f2df`)

**Cierre del expediente: por primera vez la iteración es globalmente mejor que todas las anteriores.** Estrategia ganadora: reutilizar una capa OCR de calidad (`ocrmypdf -l spa`) como fuente del texto (`pdf-layer`), en lugar de heurísticas de re-OCR, más los fixes de R10/filetes/estilos/plantilla de headers y la puerta de calidad de salida.

| Métrica | Intento 1 | Intento 3 | **Intento 13** |
|---|---|---|---|
| Páginas reconstruidas/copiadas | 8/0 | 8/0 | 8/0 |
| Palabras extraíbles | 3.159 | 3.174 | 3.189 |
| Barras fabricadas (R10) | 0 | 15 | **0** |
| Estilos falsos en texto plano | ~0 | 597 (18,8 %) | **~0** (las 70 cursivas son las reales: *The Guardian*, *the Nation*, *Commanding Heights*, "shock", "tsunami") |
| Headers correctos | 4/8 | 6/8 | **8/8** — p3 "Agradecimientos 17" (D2 corregido); p8 → fallback a imagen por plantilla (capa traía "Ladoctrina" fusionado): criterio conservador funcionando |
| Acentos/ñ | ✅ | ✅ | ✅ (capa `-l spa` propagada; cero rastro de la capa rota) |
| Nota al pie p8 | desordenada, sin filete | desordenada, sin filete | **texto correcto y EN ORDEN**; filete aún ausente |
| Geometría \|dy\| mediana/p90/máx (pt) | 0,64/1,8/141 | 0,75/1,8/161 | **0,77/1,81/22,7** (máx 7× mejor) |
| `verificar_salida.py` v2 (ref. rapidocr) | — | 22 fallos | 5 fallos (todos ruido de la referencia rapidocr; con la capa spa real los tokens son ~100 % idénticos por construcción) |
| Tamaño | 1,01 MB (−84,6 %) | 1,45 MB | **678 KB (−89,7 % vs escaneo limpio)** |
| Puerta de calidad de salida | nunca activa | nunca activa | **activa** (p7: estilos dudosos fuera; p8: header dudoso → imagen) |

**Defectos restantes (menores, no bloqueantes):**
1. Filete de la nota al pie de p8 sigue sin dibujarse (último superviviente de D6).
2. Error de la capa propagado: "It takes a village" → `!z takes a village` y `(N. de la T` sin punto final. El motor `pdf-layer` confía al 100 % en la capa: la calidad del texto final == calidad de la capa. La puerta valida plantillas/estilos pero NO diacríticos: una capa mala se propagaría en silencio (riesgo documentado: la prueba 12 se ejecutó sobre la capa sin `-l spa` y habría salido con "investigacién" sin ningún REVISAR).
3. Doble espacio en headers verso ("del  shock") por spans separados — cosmético.
4. 4 fusiones y 1 glifo raro heredados de la capa (`cC`/`cB`/`cG`, `k:z`) — aislados.

**Conclusión final del expediente:** el patrón de regresiones (D-fixes → R1/R2 → R10) se rompió al incorporar (a) la batería de salida como puerta de calidad, (b) una fuente OCR buena en vez de heurísticas, y (c) el criterio conservador aplicado de verdad. Para libros de este tipo el resultado ya es **utilizable**: texto íntegro y buscable, acentos correctos, geometría fiel, −90 % de peso, 0 artefactos fabricados.

**Pendiente para la próxima ronda:** (1) filete de nota al pie; (2) puerta diacrítica/validación de capa en `pdf-layer` (muestra de re-OCR o heurística de acentos antes de confiar en la capa); (3) re-evaluar con un extracto con figuras y multicolumna (sin cobertura en ninguna de las 4 evaluaciones); (4) la GUI (Fase 4, `bookrebuilder/gui/`) queda pendiente de verificación externa.

---

## 10. Nuevas clases de defecto detectadas al ampliar el corpus (D14 y D15)

Las evaluaciones 1-13 cubrían solo páginas de texto corrido. Al probar páginas de índice y portada aparecen dos clases nuevas, registradas con la misma disciplina (causa → fix → criterio de aceptación).

### D14 — Entradas de índice con puntos de guía (dot leaders)

**Síntoma medido** (captura del usuario sobre un índice reconstruido): los puntos de guía `..............................` se convierten en basura textual (`o o 0`, `OLIEDEMCS eco roomornrsrmoergrrma a A`) impresa como texto vectorial, y el número de página pierde su anclaje. Ejemplo real: `5. «Ninguna relación»: cómo una ideología fue absuelta de sus crímenes ................ 159` → `5. «Ninguna relación»: ... OLIEDEMCS eco roomornrsrmoergrrma a A eng 199`.

**Causa:** Tesseract (el de la capa ocrmypdf o el propio) no lee corridas de puntos como texto: devuelve letras ruido; con el motor `pdf-layer` esa basura llega al PDF final con confianza 100 y ninguna puerta la caza. No existe detector de "línea de índice".

**Fix:** (1) detector de entrada de índice en `layout.py`: línea `título + corrida de tokens de tinta ínfima (puntos) + número`, reconociendo la corrida aunque el OCR la lea como letras (bbox bajo, glifos redondos, densidad de tinta ínfima entre título y número); (2) render conservador de la guía: puntos reales `'.'` espaciados regularmente hasta la x del número (buscable y fiel), nunca la basura; alternativa: recorte como imagen; (3) número anclado a su x original; (4) puerta de calidad: entrada que "parece" índice sin corrida limpia → REVISAR/imagen; (5) fixture sintético de índice (entradas, títulos largos con sangrado francés) y métrica en `verificar_salida.py`: cero tokens basura en guías.

**Criterio de aceptación:** una entrada de índice se extrae como `título . . . N` con el número en su x original y cero tokens basura.

### D15 — Portadas y páginas plenas de arte se "reconstruyen" destruyéndolas

**Síntoma medido** (ejecución del pipeline sobre `klein-con_portada.pdf`, escaneo a 86 dpi, 8 págs): la portada (p1, 34,8 % de tinta, arte a toda página) se marca `rebuilt` con solo 10 palabras y **todo el arte, color y maquetación de la portada se pierden**: salida p1 = texto suelto sobre blanco, con palabras además rotas (`LA DOCTRINA DEL CK`, `ELAUGE DEL`). Peso global −97,9 % (5,01 MB → 106 KB) a costa de destruir la página. El resto del libro (p2-p8) sí se beneficia.

**Causa:** no existe clase de página "portada/plenamente ilustrada": el OCR encuentra texto sobre el arte (con confianzas decentes) y la puerta de calidad solo ve palabras, no la naturaleza de la página. `image_covers_page` ya se calcula en `pdf_analyzer` pero no se usa para esto.

**Fix:** (1) detector de página plena de arte: `image_covers_page` (≥90 %) + densidad de tinta alta (umbral ~15 %) + pocas palabras relativas al área + opcionalmente presencia de color (saturación); aplicar en las primeras páginas del documento y en cualquier página que lo cumpla; (2) acción: conservar como imagen (`insert_fallback_image`) con recompresión JPEG a `image_quality` y downsample al dpi objetivo — ahí va la reducción de peso que pide el caso de uso (PNG de portada de 1 MB → JPEG de decenas de KB); (3) jamás intentar texto vectorial sobre arte; nota en el informe ("portada conservada como imagen"); (4) fixture sintético de portada (imagen a página completa con texto superpuesto) y test: salida con imgs=1, 0 palabras, dimensiones 1:1, peso de la página menor que el original.

**Criterio de aceptación:** la portada del fixture sale como imagen re-optimizada (dimensiones exactas, sin texto añadido) y el peso total del libro sigue bajando porque el cuerpo se reconstruye.

**Nota de proceso:** ambos defectos son del mismo tipo estructural que R10/D6: heurísticas sin validación contra el original. Las puertas nuevas (línea de índice, página de arte) deben validarse contra la tinta real de la página original antes de decidir, como ya exige el criterio conservador del `AGENTS.md`.

---

---
---

# Apéndice A — Código completo del programa (HEAD del PR #1 evaluado en el intento 13)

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

Pendiente (orden recomendado):

1. **Negrita de líneas enteras** (títulos/cabeceras salen en redonda): la regla de doble contraste
   compara la palabra con la mediana de SU línea (imposible si toda la línea es negrita) y el binario
   adaptativo (bloque 31 px) vacía los trazos gruesos (un título de 22 pt en negrita mide 0,51× el
   trazo del cuerpo). Requiere medir sobre un binario Otsu/Sauvola y validar con `verificar_salida.py`
   sobre el extracto real (riesgo R1). Ver `DECISIONES.md` §5.
2. Validar v0.2.0 sobre el extracto Naomi Klein (`naomi-prueba5.pdf`) con `verificar_salida.py` = 0
   fallos y comparar tamaño de cuerpo/fuente elegidos.
3. Diccionario (hunspell/lista propia) para palabras fusionadas y nombres propios; validación de
   cabeceras contra plantilla (título + nº de página esperado).
4. Fase 6 — distribución: PyInstaller + AppImage con tesseract/tessdata/fuentes empaquetados; docs.
5. Re-evaluación externa con fixture fijo (extracto Naomi Klein) y con capítulo con figuras,
   notas densas y 2 columnas; métricas: geometría p90, CER, % estilos falsos, filetes, cabeceras.
```

## Archivo: `DECISIONES.md`

```markdown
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
```

## Archivo: `instrucciones.md`

```markdown
# instrucciones.md — Contexto para Claude (o cualquier agente de IA)

**Proyecto:** BookRebuilder (`marconort/book-rebuilder`, PR #1 en borrador, rama `vibe/bookrebuilder-fase2-fe9118`)
**Estado al escribir esto:** commit `57f8adc` (motor completo, soporte ocrmypdf, puerta de calidad de salida, detector de cursiva por proyección vertical, módulos `headers`/`docmodel`, batería de tests ampliada)
**Complementa a `AGENTS.md`** (normas operativas del proyecto) — léelo también; este archivo aporta el contexto de las sesiones de trabajo, no lo sustituye.

---

## 1. Objetivo del proyecto

BookRebuilder transforma **libros escaneados en PDF (páginas = imagen)** en **PDF reconstruidos digitalmente**: cada línea de texto se redibuja como texto vectorial real en las coordenadas originales detectadas por OCR, conservando dimensiones exactas, nº de páginas, márgenes, columnas, encabezados/pies, números de página, notas al pie (con su filete) e ilustraciones. El archivo original nunca se modifica. Todo es local (Tesseract por defecto; RapidOCR y una capa ocrmypdf existente como motores opcionales). Prioridad: **fidelidad documental sobre tamaño o estética aparente**.

---

## 2. Contexto de la sesión de Evaluación (de donde vienen los datos duros)

Un evaluador externo independiente ha auditado el programa con un extracto real de 8 páginas (agradecimientos de *La doctrina del shock*, Naomi Klein, ed. Paidós) y tres iteraciones del pipeline sobre el mismo escaneo. Todo el expediente, con métricas medidas y reproducción del código, está en **`EVALUACION_EXTERNA.md` (PR #2)**. Resumen de lo que ya está establecido como hecho — no lo re-discutas:

**Lo que funciona (no lo toques salvo regresión):**
- **Motor de colocación geométrica**: desviación vertical mediana por línea de 0,64–0,75 pt en las tres iteraciones; dimensiones 1:1; fuentes embebidas y subconjuntos.
- **Soporte de entrada ocrmypdf** (`PageInfo.has_ocr_layer` en `pdf_analyzer`): una capa OCR invisible (render mode 3) ya no hace que la página se copie sin reconstruir; se reconstruye con texto vectorial y se anota en el informe.
- **Tamaño**: el intento 1 logró −84,6 % sobre el escaneo con texto buscable íntegro.

**Las tres iteraciones y su patrón (por qué este archivo existe):**
- **Intento 1** (base del PR): texto íntegro (3.159 palabras), geometría excelente, pero 4/8 encabezados rotos, nota al pie sin filete y con CER ~13 %, tamaños de fuente con ruido.
- **Intento 2** (fixes de la 1ª auditoría): **peor**: 721 tokens soldados sin espacios (texto NO buscable) y 37,9 % de palabras con estilos falsos. Causa: los fixes de estilos por palabra dispararon falsos positivos y la fragmentación en spans dejó de emitir espacios.
- **Intento 3**: recupera el texto (3.174 palabras, R2 corregido) pero fabrica **15 barras negras** (filetes falsos por `detect_rules` morfológico sobre serifs del pie de las letras) mientras pierde el filete real de la nota al pie de p8; aún 18,8 % de estilos falsos (597 de 3.174), headers de p3/p8 rotos, nota al pie desordenada.
- **Conclusión medida**: cada ronda de fixes corregía lo apuntado y rompía otra cosa porque el bucle de desarrollo **no medía la salida** (la puerta de calidad solo miraba la confianza del OCR de entrada). Dos auditorías independientes (ChatGPT y Thaura con reproducción desde el código) confirmaron las causas raíz con evidencia `archivo:línea`.

**Hechos medidos clave (verificados, no hipótesis):**
1. El slant por palabra del borde izquierdo está **invertido**: palabras rectas miden más "cursivas" ('cada' −1,0; 'de' −0,333) que las cursivas reales del libro (−0,062). Ningún umbral lo arregla.
2. `detect_rules` confundía serifs con filetes por no comprobar densidad de tinta y excluir componentes solo por su centro; el filete real de p8 quedaba troceado bajo el filtro de anchura.
3. El re-OCR de cabeceras sin plantilla es sensible al entorno (daña headers distintos según versión de Tesseract); la protección válida es la plantilla por paridad ("N La doctrina del shock" en pares / "Agradecimientos N" en impares) y nº de página == índice + offset.
4. La capa de referencia ocrmypdf sin `-l spa` tiene los acentos destrozados: sirve como referencia de segmentación/posiciones, no diacrítica.

**Herramienta entregada por la evaluación:** `tests/verificar_salida.py` (v2 corregida; también en Apéndice B de `EVALUACION_EXTERNA.md`): fixture de CI que compara la salida contra la capa OCR del original — recuento de palabras, integridad de tokens en orden, estilos falsos en cuerpo, barras negras fuera de la zona de notas, filete presente en zona de notas, coherencia de headers por paridad. **El intento 3 da 22 fallos; una salida sana debe dar 0.**

## 3. Contexto de la sesión de Constructor (lo que ya está hecho)

La sesión Constructor trabaja en la rama del PR #1 aplicando las auditorías. Estado:

- **Fase 2 (CLI + motor geométrico)** y **Fase 3 (validación con libro real)** completadas.
- **Fixes de la 1ª auditoría (H1–H6)** aplicados: uso del `ok` de `_refine_line`, estilos por palabra estrictos, herencia palabra>línea, verificación de tinta en filetes, orden de lectura por regiones, validación de plantilla en headers.
- **Soporte ocrmypdf** añadido y probado (commit `7da8947` + tests e2e).
- **Último estado (`57f8adc`)**: detector de cursiva por proyección vertical, puerta de calidad de la capa OCR existente, módulos nuevos (`core/headers.py`, `core/docmodel.py`, `core/ocr/ocrmypdf_engine.py`), `tests/verificar_salida.py` integrado como test, batería ampliada (alineación, notas al pie, headers, quality, width calibration, word placement…).

**Pendiente según el expediente (orden):** validar sobre el extracto real que todo lo anterior produce `naomi-prueba5.pdf` con `verificar_salida.py` en **0 fallos**. La **Fase 4 (GUI PySide6)** y la **selección automática de fuente por métrica** quedaron implementadas en v0.2.0 (ver `DECISIONES.md` y AGENTS.md §10); la validación con el extracto real sigue pendiente porque no forma parte del repositorio. Los criterios de aceptación completos de la siguiente evaluación están en la sección final de `EVALUACION_EXTERNA.md` y en el prompt de la sesión Constructor.

## 4. Reglas operativas (vinculantes; detalle completo en `AGENTS.md`)

1. **Criterio conservador ante la duda**: región no fiable OCR → imagen; filete sin tinta confirmada en el original → no se dibuja; re-OCR que empeora → se conserva lo anterior; fix que introduce regresiones → se revierte.
2. **Un fix por commit con su test**; suite pytest completa + `ruff check` + `ruff format --check` en verde antes de cada push; nunca ajustar umbrales a ojo sin pasar `verificar_salida.py` y los tests de regresión (estilos <1 % en página plana, tokens ≥80 %, páginas 1:1).
3. No romper los tests existentes, incluidos los de entrada ocrmypdf y los del fixture de salida.
4. Entrega en `vibe/bookrebuilder-fase2-fe9118` (PR #1), nunca en `main`; sin force-push; original intacto; sin servicios externos.
5. Antes de "arreglar" un defecto, consulta `EVALUACION_EXTERNA.md`: casi todo defecto conocido ya tiene su causa raíz medida y su criterio de aceptación. Evita re-aplicar un fix que ya demostró romper otra métrica (los casos D8/D10 → R1/R2 y detect_rules → R10 están documentados).
```

## Archivo: `pyproject.toml`

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "bookrebuilder"
version = "0.2.0"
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

[project.gui-scripts]
bookrebuilder-gui = "bookrebuilder.gui.app:main"

[tool.hatch.build.targets.wheel]
packages = ["bookrebuilder"]

[tool.ruff]
target-version = "py311"
line-length = 120

[tool.ruff.lint]
select = ["E", "F", "W", "I", "UP", "B", "SIM"]
ignore = ["E501"]

[tool.ruff.lint.per-file-ignores]
# Fixture externo de la auditoría (Apéndice B del PR #2): se mantiene verbatim.
"tests/verificar_salida.py" = ["E741", "B905"]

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

__version__ = "0.2.0"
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
import contextlib
import logging
import sys
from pathlib import Path

from . import __version__
from .core.config import FONT_AUTO_MODES, MODES, QUALITY_PRESETS, JobConfig, parse_page_range
from .core.ocr import engine_available
from .core.pipeline import JobCancelled, run_job
from .core.progress import EtaEstimator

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
        choices=["auto", "tesseract", "rapidocr", "ocrmypdf"],
        help="Motor OCR (defecto: auto = tesseract si está instalado, si no rapidocr; "
        "ocrmypdf reutiliza el preprocesado de ocrmypdf y extrae su capa con coordenadas)",
    )
    p.add_argument("--font", default=None, help='Fuente serif global, p. ej. "EB Garamond"')
    p.add_argument("--font-headings", default=None, help="Fuente para títulos (opcional)")
    p.add_argument(
        "--font-auto",
        default="document",
        choices=list(FONT_AUTO_MODES),
        help="Elección de familia por métrica de tinta frente a las cajas OCR: document = una familia para todo "
        "el libro (defecto), page = además permite cambiar en páginas claramente distintas, off = cadena por "
        "defecto. --font fija la familia de cuerpo; el tamaño se mide igualmente por métrica",
    )
    p.add_argument(
        "--font-candidates",
        default=None,
        help='Familias candidatas adicionales separadas por comas, p. ej. "Minion Pro,Sabon"',
    )
    p.add_argument(
        "--font-dir",
        action="append",
        type=Path,
        default=None,
        help="Directorio adicional de fuentes (repetible)",
    )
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
    p.add_argument(
        "--reuse-ocr-layer",
        choices=("auto", "always", "never"),
        default="auto",
        help="Reutilizar la capa OCR invisible existente (p. ej. ocrmypdf) en vez de re-OCRear "
        "la imagen: auto = reutiliza si la capa tiene >= 30 palabras y calidad >= --ocr-layer-min-quality (defecto)",
    )
    p.add_argument(
        "--ocr-layer-min-quality",
        type=float,
        default=0.80,
        help="Calidad mínima (0..1) de una capa OCR existente para reutilizarla; si es menor, "
        "se re-OCRea la imagen con el motor elegido (defecto: 0.80)",
    )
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


def _progress_bar(
    phase: str, current: int, total: int, message: str, eta_est: EtaEstimator, bar_width: int = 32
) -> None:
    """Barra de progreso con ETA suavizada (``core.progress.EtaEstimator``,
    compartida con la GUI)."""
    pct = current / total if total else 0
    filled = int(bar_width * pct)
    bar = "█" * filled + "░" * (bar_width - filled)
    elapsed, eta = eta_est.update(current, total)
    sys.stderr.write(f"\r[{bar}] {pct:6.1%} {phase:<14} {message:<40} {elapsed:5.1f}s ETA {eta:5.0f}s ")
    sys.stderr.flush()
    if current >= total and phase == "guardado":
        sys.stderr.write("\n")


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


def _split_families(spec: str | None) -> tuple[str, ...] | None:
    if not spec:
        return None
    return tuple(f.strip() for f in spec.split(",") if f.strip()) or None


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
            font_auto=args.font_auto if args.font_auto != "document" else None,
            font_candidates=_split_families(args.font_candidates),
            extra_font_dirs=tuple(args.font_dir) if args.font_dir else None,
            reuse_ocr_layer=args.reuse_ocr_layer if args.reuse_ocr_layer != "auto" else None,
            ocr_layer_min_quality=args.ocr_layer_min_quality if args.ocr_layer_min_quality != 0.80 else None,
            preview_pages=args.preview_pages if args.preview_pages != 5 else None,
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
        font_auto=args.font_auto,
        font_candidates=_split_families(args.font_candidates) or (),
        extra_font_dirs=tuple(args.font_dir or ()),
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
        reuse_ocr_layer=args.reuse_ocr_layer,
        ocr_layer_min_quality=args.ocr_layer_min_quality,
        workers=args.workers,
        overwrite=args.overwrite,
        keep_temp=args.keep_temp,
    )


def write_sidecar(report) -> Path:
    """Escribe ``<salida>.informe.txt`` con el informe y las notas por página."""
    sidecar = Path(report.dst).with_name(Path(report.dst).stem + ".informe.txt")
    sidecar.write_text(report.detail_text(), encoding="utf-8")
    return sidecar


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
    if cfg.engine == "ocrmypdf" and not engine_available("ocrmypdf"):
        print(
            "error: ocrmypdf no está instalado (pip install ocrmypdf; requiere tesseract y ghostscript)",
            file=sys.stderr,
        )
        return 2
    if not engine_available("tesseract") and cfg.engine in ("auto", "tesseract"):
        if engine_available("rapidocr"):
            print(
                "aviso: tesseract no está instalado; se usa rapidocr (instala tesseract para el motor por defecto)",
                file=sys.stderr,
            )
        else:
            print(
                "error: no hay ningún motor OCR disponible (instala tesseract, ocrmypdf o pip install bookrebuilder[rapidocr])",
                file=sys.stderr,
            )
            return 2
    try:
        eta_est = EtaEstimator()

        def on_progress(phase, current, total, message):
            _progress_bar(phase, current, total, message, eta_est)

        report = run_job(cfg, progress_cb=on_progress)
    except JobCancelled as exc:
        print(f"\n{exc}", file=sys.stderr)
        return 2
    except (FileNotFoundError, FileExistsError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        log.debug("traza completa", exc_info=True)
        print(f"error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    print()
    print(report.to_text())
    with contextlib.suppress(OSError):
        write_sidecar(report)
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

FONT_AUTO_MODES = ("off", "document", "page")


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
    font_auto: str = "document"
    font_candidates: tuple[str, ...] = ()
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
    out_min_token_ratio: float = 0.80
    out_max_styled_words: int = 20
    workers: int = 0
    preview: bool = False
    preview_pages: int = 5
    reuse_ocr_layer: str = "auto"
    ocr_layer_min_quality: float = 0.80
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
        if cfg.font_auto not in FONT_AUTO_MODES:
            raise ValueError(f"font_auto desconocido: {cfg.font_auto!r} (valores: {', '.join(FONT_AUTO_MODES)})")
        if isinstance(cfg.font_candidates, str):
            cfg.font_candidates = tuple(f.strip() for f in cfg.font_candidates.split(",") if f.strip())
        if cfg.reuse_ocr_layer not in ("auto", "always", "never"):
            raise ValueError(f"reuse_ocr_layer desconocido: {cfg.reuse_ocr_layer!r} (valores: auto, always, never)")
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
        if "font_candidates" in job and isinstance(job["font_candidates"], list):
            job["font_candidates"] = tuple(job["font_candidates"])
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
    font_notes: list[str] = field(default_factory=list)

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
        if self.font_notes:
            lines.append("  Tipografía:")
            lines.extend(f"    - {n}" for n in self.font_notes)
        return "\n".join(lines)

    def detail_text(self) -> str:
        """Informe + notas por página (contenido del sidecar ``.informe.txt``)."""
        lines = [self.to_text(), "", "Notas por página:"]
        for r in self.page_results:
            if r.notes:
                lines.append(f"  p{r.index + 1} [{r.action}]: " + " | ".join(r.notes))
        return "\n".join(lines)
```

## Archivo: `bookrebuilder/core/docmodel.py`

```python
"""Modelo estructural del documento (Tarea 5 de la auditoría, PR #2).

Antes de reconstruir, un libro se modela a partir de una muestra de páginas ya
OCR: plantillas de cabecera por paridad y secuencia de folios (HeaderModel),
tamaño de cuerpo GLOBAL (mediana de font_px de la muestra, no por página) y
caja de texto común (márgenes, en fracciones de página). Las páginas que se
procesan después se clasifican con esos priors en lugar de umbrales absolutos
por página.

Reglas: el modelo registra su propia confianza (nº de muestras y quórum de
cabeceras); una página que contradiga el modelo (apertura de capítulo sin
cabecera, página sin folio) es una excepción justificada (se conserva como
imagen esa región), nunca se fuerza la plantilla.
"""

from __future__ import annotations

from dataclasses import dataclass
from statistics import median

import numpy as np

from .headers import MAX_SAMPLES, HeaderModel, build_header_model


@dataclass
class DocumentModel:
    """Priors del documento en la escala de píxeles del OCR."""

    header: HeaderModel | None = None
    body_font_px: float = 0.0
    text_box: tuple[float, float, float, float] | None = None  # fracciones (x0, y0, x1, y1)
    n_samples: int = 0

    @property
    def confidence(self) -> float:
        """Confianza del modelo: 0 sin muestras, ~1 con >= 8 muestras y quórum
        de cabeceras conseguido."""
        conf = min(1.0, self.n_samples / MAX_SAMPLES)
        if self.header is not None and self.header.templates:
            conf = min(1.0, conf + 0.25)
        if self.body_font_px > 0:
            conf = min(1.0, conf + 0.1)
        return conf


def build_document_model(samples: list[dict]) -> DocumentModel:
    """Construye el modelo a partir de muestras: dicts con ``index``,
    ``header_text``, ``body_font_px`` y ``box`` (fracciones de página)."""
    header = build_header_model([(s["index"], s["header_text"]) for s in samples if s.get("header_text")])
    fonts = [s["body_font_px"] for s in samples if s.get("body_font_px", 0.0) > 0]
    body = float(median(fonts)) if fonts else 0.0
    boxes = [s["box"] for s in samples if s.get("box")]
    if boxes:
        arr = np.asarray(boxes, dtype=float)
        text_box = tuple(float(np.percentile(arr[:, k], 5 if k < 2 else 95)) for k in range(4))
    else:
        text_box = None
    return DocumentModel(header=header, body_font_px=body, text_box=text_box, n_samples=len(samples))
```

## Archivo: `bookrebuilder/core/fontmatch.py`

```python
"""Selección automática de fuente y tamaño por métrica (AGENTS.md §3).

Idea: las cajas OCR (Tesseract) son cajas de TINTA. Para cada palabra, con las
métricas de tinta reales de una fuente candidata (altura de tinta y anchura de
tinta del texto, en em) se obtienen dos tamaños implícitos:

- ``fs_h = alto_px / alto_em``  (tamaño que explica la altura de la palabra)
- ``fs_w = ancho_px / ancho_em`` (tamaño que explica su anchura)

Con la fuente correcta ambos coinciden en TODAS las palabras (salvo ruido de
±1 px). Una fuente más ancha/estrecha desplaza la mediana de ``log(fs_w/fs_h)``
y una fuente con proporciones de glifo distintas la dispersa. La puntuación es
``|mediana(r)| + 1,4826·MAD(r)`` con ``r = log(fs_w/fs_h)`` (menor = mejor).

Además, la mediana de ``fs_h`` con la fuente elegida es una medida directa del
tamaño de cuerpo (independiente de heurísticas de altura de caja), que se usa
para corregir el sesgo del estimador de ``layout`` (un único escalar por página,
sin ruido línea a línea).

Las métricas de tinta se miden RASTERIZANDO cada glifo con PyMuPDF (su
``Font.glyph_bbox`` devuelve la caja de la fuente entera, no la del glifo), con
caché por archivo de fuente. Nunca se deforman glifos: solo se elige familia y
tamaño uniforme.

Reglas conservadoras: solo se cambia de la fuente por defecto de la cadena si la
mejor candidata la mejora claramente (``SWITCH_RATIO``) con suficientes palabras
medibles; una candidata sin todos los glifos del texto se descarta; las capas OCR
reutilizadas (``pdf-layer``) no tienen cajas de tinta y no se usan para medir.
"""

from __future__ import annotations

import math
import shutil
import subprocess
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np
import pymupdf

from .config import DEFAULT_FONT_CHAIN
from .fonts import FontSet, _normalize, base14_name, resolve_font_set

EXTRA_SERIF_CANDIDATES = [
    "TeX Gyre Termes",
    "TeX Gyre Pagella",
    "TeX Gyre Schola",
    "TeX Gyre Bonum",
    "Libertinus Serif",
    "Linux Libertine O",
    "Crimson Pro",
    "Crimson Text",
    "Libre Baskerville",
    "Libre Caslon Text",
    "Source Serif 4",
    "Source Serif Pro",
    "PT Serif",
    "Gelasio",
    "Cardo",
    "Charis SIL",
    "Gentium Plus",
    "Gentium Book Plus",
    "Bitstream Charter",
    "Caladea",
    "Merriweather",
    "Lora",
    "Spectral",
    "Alegreya",
    "FreeSerif",
]

MIN_WORDS_DOCUMENT = 40
MIN_WORDS_PAGE = 60
MIN_WORDS_SIZE = 12
MIN_WORDS_TITLE = 12
SWITCH_RATIO = 0.85
PAGE_SWITCH_RATIO = 0.75
TITLE_SWITCH_RATIO = 0.80
MIN_COVERAGE = 0.999
MISSING_STYLE_PENALTY = 0.02
MIN_WORD_CONF = 80.0
MIN_WORD_H_PX = 8

_EMBEDDABLE = (".ttf", ".otf", ".ttc")
_RENDER_FS = 60.0
_CELL = 130.0
_COLS = 16
_ZOOM = 2.0


@dataclass(frozen=True)
class WordSample:
    """Palabra medible: texto y tamaño de su caja de tinta en píxeles de OCR."""

    text: str
    w_px: float
    h_px: float


@dataclass
class GlyphInk:
    """Tinta de un glifo en em: ``top``/``bottom`` respecto a la línea base
    (positivo hacia arriba), ``lsb``/``rsb`` márgenes de tinta respecto a la
    caja de avance, ``adv`` avance."""

    top: float
    bottom: float
    lsb: float
    rsb: float
    adv: float


class InkMetrics:
    """Métricas de tinta por carácter de un archivo de fuente (o base-14 si
    ``path`` es None), medidas rasterizando y cacheadas de forma perezosa."""

    def __init__(self, path: str | None):
        self.path = path
        self.font = pymupdf.Font(fontfile=path) if path else pymupdf.Font(fontname=base14_name())
        self.ink: dict[str, GlyphInk | None] = {}

    def has_glyph(self, ch: str) -> bool:
        return bool(self.font.has_glyph(ord(ch)))

    def ensure(self, chars: set[str]) -> None:
        """Mide los caracteres que aún no estén en caché (en un único render)."""
        todo = sorted(c for c in chars if c not in self.ink and not c.isspace())
        if not todo:
            return
        for c in todo:
            if not self.has_glyph(c):
                self.ink[c] = None
        todo = [c for c in todo if c not in self.ink]
        if not todo:
            return
        rows = math.ceil(len(todo) / _COLS)
        doc = pymupdf.open()
        page = doc.new_page(width=_COLS * _CELL, height=rows * _CELL)
        origins: list[tuple[float, float]] = []
        for k, c in enumerate(todo):
            x = (k % _COLS) * _CELL + 0.35 * _CELL
            y = (k // _COLS) * _CELL + 0.75 * _CELL
            origins.append((x, y))
            if self.path:
                page.insert_text((x, y), c, fontname="F0", fontfile=self.path, fontsize=_RENDER_FS)
            else:
                page.insert_text((x, y), c, fontname=base14_name(), fontsize=_RENDER_FS)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(_ZOOM, _ZOOM), colorspace=pymupdf.csGRAY)
        arr = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width)
        doc.close()
        for k, c in enumerate(todo):
            col, row = k % _COLS, k // _COLS
            x0, y0 = int(col * _CELL * _ZOOM), int(row * _CELL * _ZOOM)
            cell = arr[y0 : y0 + int(_CELL * _ZOOM), x0 : x0 + int(_CELL * _ZOOM)]
            ys, xs = np.nonzero(cell < 128)
            if ys.size == 0:
                self.ink[c] = None
                continue
            ox, oy = origins[k]
            adv = float(self.font.glyph_advance(ord(c)))
            top = (oy - (y0 + ys.min()) / _ZOOM) / _RENDER_FS
            bottom = (oy - (y0 + ys.max() + 1) / _ZOOM) / _RENDER_FS
            left = ((x0 + xs.min()) / _ZOOM - ox) / _RENDER_FS
            right = ((x0 + xs.max() + 1) / _ZOOM - ox) / _RENDER_FS
            self.ink[c] = GlyphInk(top=top, bottom=bottom, lsb=left, rsb=adv - right, adv=adv)

    def word_em(self, text: str) -> tuple[float, float] | None:
        """(alto_em, ancho_em) de la tinta de ``text``; None si falta algún glifo."""
        inks = [self.ink.get(c) for c in text]
        if not inks or any(g is None for g in inks):
            return None
        top = max(g.top for g in inks)
        bottom = min(g.bottom for g in inks)
        width = sum(g.adv for g in inks) - inks[0].lsb - inks[-1].rsb
        h = top - bottom
        if h <= 0.05 or width <= 0.05:
            return None
        return h, width


@lru_cache(maxsize=64)
def _ink_metrics(path: str | None) -> InkMetrics:
    return InkMetrics(path)


def ink_metrics_for(fontset: FontSet) -> InkMetrics:
    """Métricas de tinta de la variante regular de ``fontset`` (cacheadas)."""
    regular = fontset.file_for()
    return _ink_metrics(str(regular) if regular else None)


def qualifies(text: str, conf: float, h_px: float, bold: bool = False, italic: bool = False) -> bool:
    """Palabra útil para medir: >= 3 caracteres, mayoritariamente letras,
    confianza alta, altura suficiente y en redonda (las negritas/cursivas usan
    otros archivos de la familia)."""
    t = text.strip()
    if len(t) < 3 or bold or italic or conf < MIN_WORD_CONF or h_px < MIN_WORD_H_PX:
        return False
    return sum(ch.isalpha() for ch in t) >= 2 * len(t) / 3


def samples_from_lines(lines, kinds=("body",)) -> list[WordSample]:
    """Extrae palabras medibles de líneas de layout de los tipos indicados."""
    out: list[WordSample] = []
    for ln in lines:
        if ln.kind not in kinds:
            continue
        for w in ln.words:
            if getattr(w, "low_conf", False):
                continue
            if qualifies(w.text, w.conf, w.h, w.bold, w.italic):
                out.append(WordSample(w.text.strip(), float(w.w), float(w.h)))
    return out


def _ratios(metrics: InkMetrics, words: list[WordSample]) -> tuple[np.ndarray, np.ndarray]:
    """(log fs_w - log fs_h, log fs_h) por palabra medible con esta fuente."""
    metrics.ensure({c for w in words for c in w.text})
    r: list[float] = []
    lh: list[float] = []
    for w in words:
        em = metrics.word_em(w.text)
        if em is None:
            continue
        h_em, w_em = em
        log_h = math.log(w.h_px / h_em)
        r.append(math.log(w.w_px / w_em) - log_h)
        lh.append(log_h)
    return np.asarray(r), np.asarray(lh)


def coverage(metrics: InkMetrics, texts: list[str]) -> float:
    """Fracción de apariciones de caracteres (sin espacios) con glifo en la fuente."""
    total = 0
    ok = 0
    for t in texts:
        for ch in t:
            if ch.isspace():
                continue
            total += 1
            ok += metrics.has_glyph(ch)
    return ok / total if total else 1.0


def score_font(metrics: InkMetrics, words: list[WordSample]) -> tuple[float, int]:
    """Puntuación de parecido (menor = mejor) y nº de palabras medidas."""
    r, _ = _ratios(metrics, words)
    if r.size == 0:
        return float("inf"), 0
    med = float(np.median(r))
    mad = float(np.median(np.abs(r - med)))
    return abs(med) + 1.4826 * mad, int(r.size)


def estimate_size_px(metrics: InkMetrics, words: list[WordSample]) -> float | None:
    """Tamaño de fuente (px de OCR) que explica la altura de tinta de las palabras
    con esta fuente: mediana geométrica de ``fs_h``. None si hay pocas palabras."""
    _, lh = _ratios(metrics, words)
    if lh.size < MIN_WORDS_SIZE:
        return None
    return float(math.exp(float(np.median(lh))))


@lru_cache(maxsize=1)
def _installed_families() -> frozenset[str] | None:
    """Familias instaladas según ``fc-list`` (normalizadas); None si no hay fontconfig."""
    if shutil.which("fc-list") is None:
        return None
    try:
        proc = subprocess.run(["fc-list", ":", "family"], capture_output=True, text=True, timeout=20)
    except Exception:
        return None
    fams: set[str] = set()
    for line in proc.stdout.splitlines():
        for fam in line.split(","):
            if fam.strip():
                fams.add(_normalize(fam))
    return frozenset(fams)


@dataclass
class Candidate:
    """Familia candidata resuelta con sus métricas."""

    family: str
    fontset: FontSet
    metrics: InkMetrics
    score: float = float("inf")
    n_words: int = 0
    penalty: float = 0.0

    @property
    def total(self) -> float:
        return self.score + self.penalty


@dataclass
class FontChoice:
    """Resultado de la selección (para el informe)."""

    fontset: FontSet
    headings: FontSet | None
    notes: list[str] = field(default_factory=list)


class FontSelector:
    """Selección de familia por métrica, compartida por todo el trabajo.

    ``fixed_family`` (``--font``) desactiva la elección de familia de cuerpo
    (el usuario manda), pero el tamaño se sigue midiendo con su métrica.
    """

    def __init__(
        self,
        fixed_family: str | None = None,
        fixed_headings: str | None = None,
        mode: str = "document",
        extra_candidates: tuple[str, ...] = (),
        extra_dirs: tuple[Path, ...] = (),
    ):
        self.mode = mode
        self.extra_dirs = extra_dirs
        self.fixed_family = fixed_family
        self.fixed_headings = fixed_headings
        self.default = resolve_font_set(fixed_family, extra_dirs)
        self.headings = resolve_font_set(fixed_headings, extra_dirs) if fixed_headings else None
        self.current = self.default
        self.notes: list[str] = []
        self._extra = tuple(extra_candidates)
        self._candidates: list[Candidate] | None = None
        self._doc_score: float | None = None
        self.chosen = False
        self.fixed_missing = bool(fixed_family) and _normalize(self.default.family) != _normalize(fixed_family)
        if self.fixed_missing:
            self.notes.append(
                f"REVISAR: la fuente pedida {fixed_family!r} no está instalada; se elige la sustituta por métrica"
            )
        if (
            fixed_headings
            and self.headings is not None
            and _normalize(self.headings.family) != _normalize(fixed_headings)
        ):
            self.notes.append(
                f"REVISAR: la fuente de títulos pedida {fixed_headings!r} no está instalada; "
                f"se usa {self.headings.family!r}"
            )
        if self.default.regular is None:
            self.notes.append("REVISAR: ninguna fuente de la cadena instalada; se usa Times base-14 (no embebida)")

    @property
    def auto_body(self) -> bool:
        return self.mode != "off" and (not self.fixed_family or self.fixed_missing)

    @property
    def auto_headings(self) -> bool:
        return self.mode != "off" and not self.fixed_headings

    def candidates(self) -> list[Candidate]:
        """Familias candidatas INSTALADAS (cadena por defecto primero)."""
        if self._candidates is not None:
            return self._candidates
        installed = _installed_families()
        seen: set[str] = set()
        out: list[Candidate] = []
        for fam in [*self._extra, *DEFAULT_FONT_CHAIN, *EXTRA_SERIF_CANDIDATES]:
            key = _normalize(fam)
            if key in seen:
                continue
            seen.add(key)
            if installed is not None and key not in installed and not self.extra_dirs:
                continue
            fs = resolve_font_set(fam, self.extra_dirs, chain=[])
            if fs.regular is None or _normalize(fs.family) != key:
                continue
            if fs.regular.suffix.lower() not in _EMBEDDABLE:
                continue
            penalty = (MISSING_STYLE_PENALTY if fs.italic is None else 0.0) + (
                MISSING_STYLE_PENALTY if fs.bold is None else 0.0
            )
            out.append(Candidate(family=fam, fontset=fs, metrics=ink_metrics_for(fs), penalty=penalty))
        self._candidates = out
        return out

    def _rank(self, words: list[WordSample], texts: list[str]) -> list[Candidate]:
        ranked: list[Candidate] = []
        for cand in self.candidates():
            if coverage(cand.metrics, texts) < MIN_COVERAGE:
                continue
            cand.score, cand.n_words = score_font(cand.metrics, words)
            if cand.n_words > 0:
                ranked.append(cand)
        ranked.sort(key=lambda c: c.total)
        return ranked

    def _default_total(self, words: list[WordSample]) -> float:
        metrics = ink_metrics_for(self.default)
        score, n = score_font(metrics, words)
        if n == 0:
            return float("inf")
        penalty = (MISSING_STYLE_PENALTY if self.default.italic is None else 0.0) + (
            MISSING_STYLE_PENALTY if self.default.bold is None else 0.0
        )
        return score + penalty

    def choose_document(
        self,
        body: list[WordSample],
        titles: list[WordSample],
        texts: list[str],
        source: str = "muestra del documento",
    ) -> None:
        """Elige la familia de cuerpo (y de títulos) a partir de palabras medibles.

        Solo se cambia de la fuente por defecto si la mejor candidata la mejora
        en al menos ``1 - SWITCH_RATIO`` y hay ``MIN_WORDS_DOCUMENT`` palabras."""
        if self.chosen:
            return
        self.chosen = True
        if self.auto_body:
            if len(body) < MIN_WORDS_DOCUMENT:
                self.notes.append(
                    f"fuente de cuerpo: {self.default.family} (cadena por defecto; solo {len(body)} palabras "
                    f"medibles en la {source}, mínimo {MIN_WORDS_DOCUMENT})"
                )
            else:
                ranked = self._rank(body, texts)
                base = self._default_total(body)
                self._doc_score = base
                if (
                    ranked
                    and ranked[0].total <= SWITCH_RATIO * base
                    and ranked[0].fontset.regular != self.default.regular
                ):
                    best = ranked[0]
                    self.current = best.fontset
                    self._doc_score = best.total
                    self.notes.append(
                        f"fuente de cuerpo: {best.fontset.family} (elegida por métrica sobre {best.n_words} palabras: "
                        f"puntuación {best.total:.3f} frente a {base:.3f} de {self.default.family})"
                    )
                else:
                    alt = ", ".join(f"{c.fontset.family} {c.total:.3f}" for c in ranked[:3])
                    self.notes.append(
                        f"fuente de cuerpo: {self.default.family} (puntuación {base:.3f}; ninguna candidata la mejora "
                        f"un {100 * (1 - SWITCH_RATIO):.0f} %; mejores: {alt or '—'})"
                    )
        else:
            self.notes.append(f"fuente de cuerpo: {self.default.family} (fijada por el usuario)")
        if self.auto_headings and len(titles) >= MIN_WORDS_TITLE:
            ranked = self._rank(titles, texts)
            body_metrics = ink_metrics_for(self.current)
            body_score, n = score_font(body_metrics, titles)
            if (
                ranked
                and n > 0
                and ranked[0].fontset.regular != self.current.regular
                and ranked[0].total <= TITLE_SWITCH_RATIO * body_score
            ):
                self.headings = ranked[0].fontset
                self.notes.append(
                    f"fuente de títulos: {self.headings.family} (elegida por métrica sobre {ranked[0].n_words} "
                    f"palabras de título: {ranked[0].total:.3f} frente a {body_score:.3f} de {self.current.family})"
                )

    def page_fontset(self, words: list[WordSample], texts: list[str]) -> tuple[FontSet, str | None]:
        """Modo ``page``: familia para una página concreta. Se conserva la del
        documento salvo que otra la mejore claramente (``PAGE_SWITCH_RATIO``)
        con ``MIN_WORDS_PAGE`` palabras; devuelve (fontset, nota o None)."""
        if self.mode != "page" or not self.auto_body or len(words) < MIN_WORDS_PAGE:
            return self.current, None
        ranked = self._rank(words, texts)
        cur_score, n = score_font(ink_metrics_for(self.current), words)
        if not ranked or n == 0:
            return self.current, None
        best = ranked[0]
        if best.fontset.regular != self.current.regular and best.total <= PAGE_SWITCH_RATIO * cur_score:
            return best.fontset, (
                f"fuente de página: {best.fontset.family} ({best.total:.3f} frente a {cur_score:.3f} "
                f"de {self.current.family})"
            )
        return self.current, None
```

## Archivo: `bookrebuilder/core/progress.py`

```python
"""Estimación de progreso y ETA compartida por CLI y GUI.

La ETA acumulada (transcurrido/actual) es muy pesimista al inicio por el
calentamiento (fuentes, primer modelo OCR, pre-pasada de muestreo), así que la
velocidad se estima con una ventana móvil de las últimas ~12 actualizaciones.
"""

from __future__ import annotations

import time
from collections import deque


class EtaEstimator:
    """ETA suavizada por ventana móvil. ``update`` devuelve (transcurrido, eta) en s."""

    def __init__(self, window: int = 12, clock=time.monotonic):
        self._clock = clock
        self._t0 = clock()
        self._window: deque[tuple[int, float]] = deque(maxlen=window)

    def reset(self) -> None:
        self._t0 = self._clock()
        self._window.clear()

    def update(self, current: int, total: int) -> tuple[float, float]:
        elapsed = self._clock() - self._t0
        self._window.append((current, elapsed))
        eta = 0.0
        if current >= total:
            return elapsed, 0.0
        if len(self._window) >= 2:
            c0, e0 = self._window[0]
            c1, e1 = self._window[-1]
            if c1 > c0 and e1 > e0:
                rate = (c1 - c0) / (e1 - e0)
                eta = (total - current) / rate if rate > 0 else 0.0
        elif current:
            eta = elapsed / current * (total - current)
        return elapsed, eta


def format_seconds(s: float) -> str:
    """'1 h 02 min', '3 min 05 s' o '12 s'."""
    s = max(0, int(round(s)))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    if h:
        return f"{h} h {m:02d} min"
    if m:
        return f"{m} min {sec:02d} s"
    return f"{sec} s"
```

## Archivo: `bookrebuilder/core/headers.py`

```python
"""Plantillas de cabecera por paridad (PR #2, paso 4).

Los running heads de un libro son predecibles y alternan por paridad (p. ej.
pares "N La doctrina del shock", impares "Agradecimientos N"). Se hace una
pasada barata de OCR sobre la franja superior (y < 12 %) de unas pocas páginas,
se vota la plantilla mayoritaria por paridad (dígitos -> N) y se calcula el
offset como mediana(número de cabecera - índice de página).

En el bucle principal, una cabecera que no case con la plantilla mayoritaria de
su paridad cae a imagen (región), salvo que la re-OCR la respalde; si la forma
casa pero el número no, se reconstruye con la plantilla y el número esperado
(índice + offset). Sin quórum, la cabecera dudosa cae a imagen.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from statistics import median

from .model import Block, Line, PageLayout, RawWord

MIN_SAMPLES = 4
QUORUM_MIN_VOTES = 2
QUORUM_FRAC = 0.5
MAX_SAMPLES = 8
_TITLE_RATIO = 1.35


def sin_tildes(s: str) -> str:
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return unicodedata.normalize("NFC", s).lower()


def plantilla(text: str) -> str:
    """Plantilla de una cabecera: sin tildes, minúsculas y dígitos -> N."""
    return sin_tildes(re.sub(r"\d+", "N", text.strip()))


def _tokens(text: str) -> list[str]:
    """Tokens de palabra reales: [^\\W_]+ descarta puntuación y guiones bajos
    sueltos ('~—_—' de un OCR malo no mete token '_')."""
    return re.findall(r"[^\W_]+", sin_tildes(text))


def _shape(text: str) -> str:
    """Forma de la cabecera por tokens ORDENADOS (insensible al orden de lectura
    del OCR): cada token que sea solo dígitos pasa a n y se ignora la puntuación
    pegada ('Agradecimientos 1/' -> 'agradecimientos n')."""
    return " ".join(sorted("n" if tok.isdigit() else tok for tok in _tokens(text)))


_JUNK_CHARS = set("~=^°|\\/_")


def _clean_text(text: str) -> str:
    """Limpia la basura del OCR en cabeceras ('~=', '_' suelto, '1/') conservando
    los tokens con caracteres alfanuméricos y la puntuación normal ('—')."""
    cleaned = "".join(ch for ch in text if ch not in _JUNK_CHARS)
    return " ".join(cleaned.split())


def _fix_number_text(text: str, expected: int) -> str:
    """Sustituye el token con dígitos por el número esperado, conservando el resto
    del texto original ('Agradecimientos 1/' -> 'Agradecimientos 17')."""
    return " ".join(str(expected) if re.search(r"\d", tok) else tok for tok in text.split())


def first_number(text: str) -> str:
    m = re.search(r"\d+", text)
    return m.group(0) if m else ""


@dataclass
class HeaderModel:
    """Plantillas de cabecera por paridad (índice % 2) + offset de numeración.

    ``templates`` guarda la FORMA (tokens ordenados, dígitos->n) para comparar;
    ``raw`` guarda el texto crudo más votado (en orden de lectura) para
    reconstruir cabeceras limpias (quita la basura del OCR como '~=')."""

    templates: dict[int, str] = field(default_factory=dict)
    raw: dict[int, str] = field(default_factory=dict)
    offsets: dict[int, int] = field(default_factory=dict)
    votes: dict[int, int] = field(default_factory=dict)

    def expected_number(self, index: int) -> int | None:
        off = self.offsets.get(index % 2)
        return None if off is None else index + off

    def shape_matches(self, index: int, text: str) -> bool:
        tmpl = self.templates.get(index % 2)
        return tmpl is not None and _shape(text) == tmpl

    def number_matches(self, index: int, text: str) -> bool:
        exp = self.expected_number(index)
        return exp is not None and first_number(text) == str(exp)

    def check(self, index: int, text: str) -> str:
        """'ok' si casa con la plantilla (forma y, si la hay, número); 'fix_number'
        si la forma casa pero el número no; 'mismatch' si no casa con la plantilla."""
        tmpl = self.templates.get(index % 2)
        if tmpl is None:
            return "no_quorum"
        if not self.shape_matches(index, text):
            return "mismatch"
        if "n" in tmpl and not self.number_matches(index, text):
            return "fix_number"
        return "ok"


def build_header_model(samples: list[tuple[int, str]]) -> HeaderModel | None:
    """Construye el modelo a partir de muestras (índice de página, texto de cabecera).

    Voto por mayoría SEPARADO por paridad: la plantilla gana si tiene al menos
    ``QUORUM_MIN_VOTES`` votos y al menos ``QUORUM_FRAC`` de las muestras de su
    paridad. Devuelve None si no hay ``MIN_SAMPLES`` muestras en total.
    """
    samples = [(i, t) for i, t in samples if t.strip()]
    if len(samples) < MIN_SAMPLES:
        return None
    model = HeaderModel()
    by_parity: dict[int, list[tuple[int, str]]] = {0: [], 1: []}
    for idx, txt in samples:
        by_parity[idx % 2].append((idx, txt))
    for parity, items in by_parity.items():
        if not items:
            continue
        counts = Counter(_shape(txt) for _, txt in items)
        tmpl, votes = counts.most_common(1)[0]
        if votes < QUORUM_MIN_VOTES or votes <= QUORUM_FRAC * len(items):
            continue
        model.templates[parity] = tmpl
        model.votes[parity] = votes
        raw_counts = Counter(" ".join(txt.split()) for _, txt in items if _shape(txt) == tmpl)
        if raw_counts:
            model.raw[parity] = raw_counts.most_common(1)[0][0]
        offs = [int(first_number(txt)) - idx for idx, txt in items if first_number(txt)]
        if offs:
            model.offsets[parity] = int(median(offs))
    return model


def _replace_words(line: Line, text: str) -> None:
    """Sustituye las palabras de la línea por una única palabra con ``text``,
    conservando bbox, baseline y estilo de línea."""
    x0, y0, x1, y1 = line.bbox
    line.words = [RawWord(text=text, x0=int(x0), y0=int(y0), x1=int(x1), y1=int(y1), conf=100.0, bold=line.bold)]
    line.needs_refine = False


def apply_header_model(layout: PageLayout, index: int, model: HeaderModel | None, fallback_regions: list) -> list[str]:
    """Valida las cabeceras/números de página de una página contra el modelo.

    - page_number con número != índice+offset -> se corrige al número esperado.
    - header cuya forma no casa con la plantilla de su paridad -> región a imagen.
    - header cuya forma casa pero el número no -> se reconstruye con la plantilla.
    - líneas de tamaño de título dentro de la zona de cabecera no se tocan.
    Devuelve notas para el informe.
    """
    notes: list[str] = []
    if model is None or not model.templates:
        return _sanitize_header_lines(layout, notes)
    body = layout.body_font_px
    for block in layout.blocks:
        for line in block.lines:
            if line.kind == "page_number":
                exp = model.expected_number(index)
                if exp is None:
                    _sanitize_header_lines(_single_block_layout(line), notes)
                    continue
                if first_number(line.text) != str(exp):
                    _replace_words(line, str(exp))
                    notes.append(f"número de página corregido a {exp} (índice + offset)")
                continue
            if line.kind != "header":
                continue
            if body > 0 and line.font_px > body * _TITLE_RATIO:
                continue
            verdict = model.check(index, line.text)
            if verdict == "no_quorum":
                _sanitize_header_lines(_single_block_layout(line), notes)
            elif verdict == "mismatch":
                if line.bbox not in fallback_regions:
                    fallback_regions.append(line.bbox)
                notes.append(
                    f"REVISAR: cabecera {line.text!r} no casa con la plantilla de su paridad "
                    f"({model.templates.get(index % 2)!r}); región conservada como imagen"
                )
            elif verdict in ("ok", "fix_number"):
                exp = model.expected_number(index)
                tmpl = model.templates.get(index % 2, "")
                base = model.raw.get(index % 2) or line.text
                cleaned = _clean_text(base)
                if exp is not None and "n" in tmpl:
                    cleaned = _fix_number_text(cleaned, exp)
                if cleaned and cleaned != line.text:
                    _replace_words(line, cleaned)
                    notes.append(f"cabecera normalizada con la plantilla de su paridad: {cleaned!r}")
    return notes


def _single_block_layout(line: Line) -> PageLayout:
    return PageLayout(blocks=[Block(lines=[line], bbox=line.bbox)], img_w=1, img_h=1, body_font_px=0.0)


def _sanitize_header_lines(layout: PageLayout, notes: list[str]) -> list[str]:
    """Sin plantilla disponible (pocas páginas muestreadas), al menos se limpia
    la basura del OCR ('~=', '_' suelto) de cabeceras, pies y números de página."""
    for block in layout.blocks:
        for line in block.lines:
            if line.kind not in ("header", "footer", "page_number"):
                continue
            cleaned = _clean_text(line.text)
            if line.kind == "page_number":
                digits = "".join(ch for ch in cleaned if ch.isdigit())
                if digits:
                    cleaned = digits
            if cleaned and cleaned != line.text:
                _replace_words(line, cleaned)
                notes.append(f"cabecera limpiada de basura OCR: {cleaned!r}")
    return notes
```

## Archivo: `bookrebuilder/core/pdf_analyzer.py`

```python
"""Módulo 1 — análisis del PDF de entrada.

Detecta número de páginas, dimensiones, orientación, resolución de las
imágenes embebidas, modo de color, páginas con texto digital ya presente y
páginas (casi) vacías.
"""

from __future__ import annotations

import re

import pymupdf

from .model import OcrPage, PageInfo, RawWord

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


def ocr_from_pdf_layer(page: pymupdf.Page, work) -> OcrPage | None:
    """Extrae la capa de texto invisible existente (p. ej. ocrmypdf) como OcrPage.

    Las coordenadas (puntos del PDF) se trasladan a píxeles del espacio de
    ``work`` (la imagen de la página reescalada a ocr_dpi) con el mismo mapeo
    que usa PageImage: px = (pt - o) / s. Confianza 100 (la capa ya fue producida
    por otro motor con sus propios umbrales). Devuelve None si la página no tiene
    capa utilizable (rotación, pocas palabras, texto vacío)."""
    if page.rotation:
        return None
    words: list[RawWord] = []
    for w in page.get_text("words"):
        text = w[4]
        if not text.strip():
            continue
        words.append(
            RawWord(
                text=text,
                x0=round((w[0] - work.ox) / work.sx),
                y0=round((w[1] - work.oy) / work.sy),
                x1=round((w[2] - work.ox) / work.sx),
                y1=round((w[3] - work.oy) / work.sy),
                conf=100.0,
            )
        )
    if len(words) < 10:
        return None
    return OcrPage(words=words, img_w=work.w, img_h=work.h, engine="pdf-layer")


def layer_quality(words) -> float:
    """Calidad estimada de una capa OCR existente (0..1): fracción de tokens con
    al menos un carácter alfanumérico y longitud >= 2 (o dígitos). Una capa
    basura ('~ __ ::' ...) puntúa bajo y se descarta para re-OCRear la imagen."""
    toks = [w.text.strip() for w in words if w.text.strip()]
    if not toks:
        return 0.0
    good = sum(1 for t in toks if re.search(r"[^\W_]", t) and (len(t) >= 2 or t.isdigit() or t.isalpha()))
    return good / len(toks)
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
    """Limpia una imagen de página (BGR o gris) para OCR y detección de figuras.

    Todo (gray para OCR, color para figuras/fallback, binary para filetes y
    estilos) queda en el MISMO marco deskew: así el texto reconstruido sale recto
    y con los márgenes del libro, no con la inclinación del escaneo.
    """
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
    ``ocrmypdf`` usa el binario ocrmypdf (con su preprocesado) y extrae la capa
    resultante con coordenadas.
    """
    from .ocrmypdf_engine import OcrMyPdfEngine
    from .rapidocr_engine import RapidOcrEngine
    from .tesseract_engine import TesseractEngine

    if name == "auto":
        name = "tesseract" if engine_available("tesseract") else "rapidocr"
    if name == "tesseract":
        if not engine_available("tesseract"):
            raise ValueError("tesseract no está instalado (instálalo o usa --engine rapidocr/ocrmypdf)")
        return TesseractEngine(**kwargs)
    if name == "rapidocr":
        return RapidOcrEngine(**kwargs)
    if name == "ocrmypdf":
        if not engine_available("ocrmypdf"):
            raise ValueError("ocrmypdf no está instalado (pip install ocrmypdf, con tesseract y ghostscript)")
        return OcrMyPdfEngine(**kwargs)
    raise ValueError(f"Motor OCR desconocido: {name!r} (disponibles: auto, tesseract, rapidocr, ocrmypdf)")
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
    if name == "ocrmypdf":
        return shutil.which("ocrmypdf") is not None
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

## Archivo: `bookrebuilder/core/ocr/ocrmypdf_engine.py`

```python
"""Motor OCR ocrmypdf: envuelve la imagen en un PDF de una página, ejecuta
``ocrmypdf`` (que aporta su preprocesado: deskew, limpieza, umbralado) y
extrae la capa de texto invisible resultante con coordenadas vía pymupdf — el
mismo mecanismo que reutilizar una capa OCR ya existente
(:func:`bookrebuilder.core.pdf_analyzer.ocr_from_pdf_layer`).

Las coordenadas del PDF de salida (puntos) se pasan a píxeles de la imagen
original con la escala del dpi lógico usado al envolver la imagen.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np

from ..model import OcrPage

_WRAP_DPI = 300.0
_TIMEOUT_S = 900


class OcrMyPdfEngine:
    """Ejecuta ``ocrmypdf`` como subproceso sobre un PDF temporal de una página."""

    name = "ocrmypdf"

    def __init__(self, ocrmypdf_cmd: str = "ocrmypdf", extra_args: tuple[str, ...] = ()):
        self.cmd = ocrmypdf_cmd
        self.extra_args = extra_args

    def run(self, image_bgr: np.ndarray, language: str, psm: int | None = None) -> OcrPage:
        import pymupdf

        from ..pdf_analyzer import ocr_from_pdf_layer

        h, w = image_bgr.shape[:2]
        rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
        ok, buf = cv2.imencode(".png", rgb)
        if not ok:
            raise RuntimeError("no se pudo codificar la imagen para ocrmypdf")
        doc = pymupdf.open()
        page = doc.new_page(width=w * 72.0 / _WRAP_DPI, height=h * 72.0 / _WRAP_DPI)
        page.insert_image(page.rect, stream=buf.tobytes())
        with tempfile.TemporaryDirectory(prefix="bookrebuilder_ocrmypdf_") as td:
            inp = Path(td) / "in.pdf"
            outp = Path(td) / "out.pdf"
            doc.save(str(inp))
            doc.close()
            base = [
                self.cmd,
                "-l",
                language,
                "--skip-text",
                "--output-type",
                "pdf",
                "--quiet",
                *self.extra_args,
                str(inp),
                str(outp),
            ]
            cmd = base if psm is None else base[:-2] + ["--tesseract-args", f"--psm {psm}", str(inp), str(outp)]
            try:
                subprocess.run(cmd, check=True, capture_output=True, timeout=_TIMEOUT_S)
            except subprocess.CalledProcessError:
                if psm is None:
                    raise
                # la versión instalada no admite --tesseract-args: reintento sin psm
                subprocess.run(base, check=True, capture_output=True, timeout=_TIMEOUT_S)
            with pymupdf.open(str(outp)) as odoc:
                work = SimpleNamespace(ox=0.0, oy=0.0, sx=72.0 / _WRAP_DPI, sy=72.0 / _WRAP_DPI, w=w, h=h)
                ocr = ocr_from_pdf_layer(odoc[0], work)
            if ocr is None:
                return OcrPage(words=[], img_w=w, img_h=h, engine=self.name)
            ocr.engine = self.name
            return ocr


def ocrmypdf_available() -> bool:
    return shutil.which("ocrmypdf") is not None
```

## Archivo: `bookrebuilder/core/layout.py`

```python
"""Módulo 2 (parte geométrica) — de palabras OCR a líneas y bloques.

Agrupa las palabras en líneas por proximidad vertical y separa las columnas
por huecos horizontales grandes; agrupa líneas en bloques; ordena los bloques
en orden de lectura según el número real de columnas detectado; estima tamaño
de fuente, baseline y estilos (negrita por palabra, cursiva solo por línea); clasifica
título, encabezado, pie, número de página, nota a pie y filete; y marca las
líneas que necesitan re-OCR (cabeceras, notas, baja confianza). Todo en
píxeles de la imagen de entrada.
"""

from __future__ import annotations

import re
from statistics import median

import numpy as np

from .docmodel import DocumentModel
from .model import Block, Line, OcrPage, PageLayout, RawWord

_DESCENDERS = set("gjpqyßçðþ")
_PAGE_NUMBER_RE = re.compile(r"^\d{1,5}$")
_FOOTNOTE_MARKER_RE = re.compile(r"^[*†‡§¶#]\s|^\d{1,3}[.)]\s")
_RULE_CHARS = set("-–—_=─━┄┅┈┉┊┋═")
_SUSPICIOUS_GLYPH_RE = re.compile(r"[A-Za-zÀ-ÿ]:[A-Za-zÀ-ÿ]")
_WORD_HEIGHT_FACTOR = 0.75
_LINE_HEIGHT_FACTOR = 0.72
_BOLD_FACTOR_PAGE = 1.50
_BOLD_FACTOR_LINE = 1.40
_BOLD_FILL_FACTOR = 1.25
_BOLD_MIN_WORD_LEN = 6
_BOLD_MIN_H_FRAC = 0.6
_TITLE_RATIO = 1.35
_ITALIC_THETA_MIN = 0.15  # ~8,5 grados de sesgo hacia la derecha (cursiva real ~0,2-0,3)
_ITALIC_THETA_REL = 0.10
_ITALIC_WORD_THETA = 0.10  # cursiva incrustada en línea recta (D10): rectas miden 0,0, cursivas 0,05-0,20
_ITALIC_WORD_REL = 0.05
_ITALIC_WORD_MIN_H = 8
_ITALIC_WORD_MIN_LEN = 3
_ITALIC_MIN_WORD_H = 5
FOOTNOTE_ZONE_FRAC = 0.80
_FOOTNOTE_SIZE_RATIO = 0.9
LOW_CONF_FLOOR = 5.0
_LOW_CONF_FLOOR = LOW_CONF_FLOOR  # alias interno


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


def _ink_fill(binary: np.ndarray, bbox) -> float:
    """Fracción de tinta dentro del bbox de la palabra (densidad de negro)."""
    x0, y0, x1, y1 = (int(v) for v in bbox)
    x0, y0 = max(0, x0), max(0, y0)
    x1 = min(binary.shape[1], x1)
    y1 = min(binary.shape[0], y1)
    crop = binary[y0:y1, x0:x1]
    if crop.size == 0:
        return 0.0
    return float((crop > 0).mean())


def mark_bold(lines: list[Line], binary: np.ndarray | None, body_font_px: float = 0.0) -> None:
    """Marca en negrita palabras con trazo claramente más grueso que la mediana
    de página Y que la mediana de su propia línea (doble contraste de trazo),
    con relleno de tinta claramente mayor que el de su línea, palabras de
    >= 6 letras y altura >= 60 % del cuerpo: en escaneos ruidosos las palabras
    cortas ('de', 'como') falsean por la anatomía de las letras. La línea
    hereda la mayoría."""
    if binary is None:
        return
    ratios = [
        (ln, w, _stroke_ratio(binary, (w.x0, w.y0, w.x1, w.y1)), _ink_fill(binary, (w.x0, w.y0, w.x1, w.y1)))
        for ln in lines
        for w in ln.words
    ]
    valid = [r for _, _, r, _ in ratios if r > 0]
    if not valid:
        return
    page_med = median(valid)
    page_fill_med = median([f for _, _, r, f in ratios if r > 0])
    min_h = _BOLD_MIN_H_FRAC * body_font_px if body_font_px > 0 else _ITALIC_MIN_WORD_H
    for ln in lines:
        line_ratios = [r for l2, _, r, _ in ratios if l2 is ln and r > 0]
        line_fills = [f for l2, _, r, f in ratios if l2 is ln and r > 0]
        line_med = median(line_ratios) if line_ratios else page_med
        line_fill_med = median(line_fills) if line_fills else page_fill_med
        for l2, w, r, f in ratios:
            if l2 is not ln or r <= 0:
                continue
            if (
                len(w.text.strip()) >= _BOLD_MIN_WORD_LEN
                and w.h >= min_h
                and r > page_med * _BOLD_FACTOR_PAGE
                and r > line_med * _BOLD_FACTOR_LINE
                and f > line_fill_med * _BOLD_FILL_FACTOR
            ):
                w.bold = True
        n_bold = sum(1 for w in ln.words if w.bold)
        if n_bold > len(ln.words) / 2:
            ln.bold = True
            for w in ln.words:
                w.bold = True


def _line_slant(binary: np.ndarray, bbox) -> float | None:
    """Sesgo de una línea por PROYECCIÓN VERTICAL (robusto): para cada ángulo
    candidato theta se esquiva el recorte (x' = x + theta*y) y se mide la
    concentración de la proyección en columnas (suma de cuadrados). El texto
    recto concentra en theta ~ 0; la cursiva (que se inclina a la derecha abajo)
    concentra en theta positivo (~0,2-0,3). A diferencia del borde izquierdo por
    fila (Theil-Sen sobre xmin), la proyección usa TODA la tinta de la línea y no
    se falsea con acentos (É, è) o comas del borde izquierdo: en el extracto
    Vidal daba falsas cursivas de hasta -1,1 con borde izquierdo y 0,00 con
    proyección. Devuelve None si hay poca tinta."""
    import cv2

    x0, y0, x1, y1 = (int(v) for v in bbox)
    x0, y0 = max(0, x0 - 1), max(0, y0 - 1)
    x1 = min(binary.shape[1], x1 + 1)
    y1 = min(binary.shape[0], y1 + 1)
    crop = (binary[y0:y1, x0:x1] > 0).astype(np.float32)
    h, w = crop.shape
    if h < 3 or w < 3 or crop.sum() < 30:
        return None
    best_theta, best_score = 0.0, -1.0
    for theta in np.arange(-1.0, 1.01, 0.05):
        m = np.float32([[1, theta, 0], [0, 1, 0]])
        shifted = cv2.warpAffine(crop, m, (w, h), flags=cv2.INTER_LINEAR, borderValue=0)
        colsum = shifted.sum(axis=0)
        score = float((colsum**2).sum())
        if score > best_score:
            best_score, best_theta = score, float(theta)
    return best_theta


def mark_italic(lines: list[Line], binary: np.ndarray | None) -> None:
    """Marca cursiva SOLO a nivel de línea y con EVIDENCIA FUERTE: sesgo por
    proyección vertical (theta) >= max(0,15, mediana de página + 0,10). Medido:
    texto recto da theta ~ 0 (±0,05) incluso con acentos; la cursiva real da
    ~0,2-0,3; el método de borde izquierdo daba falsas cursivas hasta -1,1 en
    libros con acentos (Vidal). La detección por palabra sigue DESACTIVADA (el
    slant por palabra está invertido, auditoría PR #2). Limitación conocida:
    las cursivas incrustadas en un párrafo recto quedan como redonda."""
    if binary is None:
        return
    line_thetas: dict[int, float] = {}
    for ln in lines:
        t = _line_slant(binary, ln.bbox)
        if t is not None:
            line_thetas[id(ln)] = t
    if not line_thetas:
        return
    page_median = float(median(line_thetas.values()))
    theta_threshold = max(_ITALIC_THETA_MIN, page_median + _ITALIC_THETA_REL)
    for ln in lines:
        t = line_thetas.get(id(ln))
        if t is None or t < theta_threshold:
            continue
        letters = [c for c in ln.text if c.isalpha()]
        if letters and sum(c.isupper() for c in letters) / len(letters) > 0.9:
            continue  # línea en VERSALES (títulos): la proyección se falsea (É, È)
        ln.italic = True
        for w in ln.words:
            w.italic = True
    # cursiva incrustada en línea recta (D10): por palabra con la MISMA proyección,
    # umbral relativo al de la línea (medido en vidal: palabra cursiva 0,20, resto 0,00)
    for ln in lines:
        if ln.italic:
            continue
        line_theta = line_thetas.get(id(ln)) or 0.0
        word_thr = max(_ITALIC_WORD_THETA, line_theta + _ITALIC_WORD_REL)
        for w in ln.words:
            if len(w.text.strip()) < _ITALIC_WORD_MIN_LEN or w.h < _ITALIC_WORD_MIN_H:
                continue
            wt = _line_slant(binary, (w.x0, w.y0, w.x1, w.y1))
            if wt is not None and wt >= word_thr:
                w.italic = True


def mark_rules(lines: list[Line], body_font_px: float) -> None:
    """Detecta filetes horizontales que el OCR devolvió como TEXTO de guiones.

    La detección geométrica sobre líneas con texto real queda deliberadamente
    desactivada: una línea de texto delgada y ancha no es un filete (causó las
    barras negras falsas R10). Los filetes sin texto los detecta detect_rules().
    """
    for ln in lines:
        if ln.kind == "rule":
            continue
        if _is_rule_text(ln.text):
            ln.kind = "rule"


def _is_rule_component(w: int, h: int, area: int, img_w: int, img_h: int) -> bool:
    """Un componente del abierto horizontal es filete si es fino y ancho con
    densidad de tinta > 50% del bbox. Si es casi sólido (>= 90%) se relaja el
    ancho mínimo: recupera filetes reales troceados en segmentos cortos (p. ej.
    el de la nota al pie de p8)."""
    if h < 2 or h > 0.02 * img_h:
        return False
    fill = area / max(1, w * h)
    if fill <= 0.5:
        return False
    min_w = 0.02 * img_w if fill >= 0.9 else 0.05 * img_w
    return w >= min_w


def _overlaps_line(bbox: tuple[float, float, float, float], lines: list[Line]) -> bool:
    """Exclusión por SOLAPE real con el bbox de una línea de texto (no solo por
    centro): un componente que cae dentro de una línea es texto (serifs de las
    letras, R10), no un filete."""
    x0, y0, x1, y1 = bbox
    w = max(1.0, x1 - x0)
    h = max(1.0, y1 - y0)
    for e in lines:
        iw = min(x1, e.bbox[2]) - max(x0, e.bbox[0])
        ih = min(y1, e.bbox[3]) - max(y0, e.bbox[1])
        if iw > 0.3 * w and ih > 0.5 * h:
            return True
    return False


def _row_isolation(binary: np.ndarray, x: int, y: int, w: int, h: int) -> float:
    """Fracción de la tinta de las filas del componente que cae dentro de su
    propio rango x: ~1.0 si el componente es la única tinta de esas filas (un
    filete aislado), y baja si comparte fila con el resto de una línea de texto
    (serifs/fragmentos, R10)."""
    band = binary[y : y + h, :]
    total = int((band > 0).sum())
    if total == 0:
        return 0.0
    inside = int((band[:, x : x + w] > 0).sum())
    return inside / total


def _clear_above(binary: np.ndarray, x: int, y: int, w: int, img_h: int) -> bool:
    """True si la banda inmediatamente superior al componente está vacía dentro
    de su rango x: un filete real va precedido de un hueco en blanco; una fila de
    serifs va pegada al cuerpo de las letras (tinta justo encima). La banda
    termina en y-1 porque el abierto desplaza el componente 1 px hacia abajo."""
    d = max(10, int(0.004 * img_h))
    band = binary[max(0, y - d) : max(0, y - 1), x : x + w]
    if band.size == 0:
        return True
    return (band > 0).mean() < 0.02


def detect_rules(binary: np.ndarray, img_w: int, img_h: int, existing: list[Line]) -> list[Line]:
    """Detecta filetes horizontales por morfología (líneas finas y anchas de tinta)
    aunque el OCR no haya producido ninguna palabra para ellos.

    A prueba de serifs (R10) y de líneas de texto no reclamadas por el OCR: un
    componente solo se acepta como filete si es la única tinta de sus filas
    (aislamiento de fila >= 60 %), aunque su bbox solape el de una línea OCR
    (el filete de la nota al pie de p8 queda dentro del bbox de la primera
    línea de la nota). Densidad > 50% del bbox + ancho mínimo relajado para
    componentes casi sólidos."""
    import cv2

    kw = max(15, img_w // 50)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (kw, 2))
    opened = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(opened, 8)
    rules: list[Line] = []
    for k in range(1, n):
        x, y, w, h, area = stats[k]
        if not _is_rule_component(w, h, area, img_w, img_h):
            continue
        bbox = (float(x), float(y), float(x + w), float(y + h))
        if any(e.kind == "rule" and e.bbox == bbox for e in existing):
            continue
        if _row_isolation(binary, x, y, w, h) < 0.6:
            continue
        if not _clear_above(binary, x, y, w, img_h):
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
    if (
        cy > FOOTNOTE_ZONE_FRAC * img_h
        and body_font_px > 0
        and (line.font_px < body_font_px * _FOOTNOTE_SIZE_RATIO or _FOOTNOTE_MARKER_RE.match(line.text.strip()))
    ):
        return "footnote"
    if body_font_px > 0 and line.font_px > body_font_px * _TITLE_RATIO:
        return "title"
    return "body"


def _detect_column_boundaries(lines: list[Line], img_w: int) -> list[float]:
    """Detecta los huecos verticales que separan columnas a partir de los bordes
    izquierdos de las líneas de CUERPO/TÍTULO (cabeceras, pies y notas no cuentan:
    creaban columnas fantasma y rompían el orden de lectura, H5).

    Un hueco solo es columna REAL si hay líneas suficientes a AMBOS lados (>= 3 y
    >= 15 % del total): en una página de una columna con párrafos sangrados, un
    único x0 atípico no debe crear columnas fantasma que reordenen la lectura."""
    body_lines = [ln for ln in lines if ln.kind in ("body", "title")]
    x0s = sorted(ln.bbox[0] for ln in body_lines if ln.bbox[2] - ln.bbox[0] < 0.9 * img_w)
    if len(x0s) < 6:
        return []
    boundaries: list[float] = []
    prev = x0s[0]
    for x in x0s[1:]:
        if x - prev > 0.08 * img_w:
            cand = (prev + x) / 2
            left = sum(1 for v in x0s if v < cand)
            right = len(x0s) - left
            if left >= 3 and right >= 3 and left >= 0.15 * len(x0s) and right >= 0.15 * len(x0s):
                boundaries.append(cand)
        prev = x
    return boundaries


def _merge_footnote_block(blocks: list[Block]) -> list[Block]:
    """Une TODAS las líneas de nota al pie en UN único bloque (Paso 5, D7): dentro
    de la nota el orden de lectura es solo por y, nunca por columnas."""
    fn_lines: list[Line] = []
    rest: list[Block] = []
    for b in blocks:
        keep = [ln for ln in b.lines if ln.kind != "footnote"]
        fn_lines.extend(ln for ln in b.lines if ln.kind == "footnote")
        if keep:
            b.lines = keep
            b.bbox = (
                min(ln.bbox[0] for ln in keep),
                min(ln.bbox[1] for ln in keep),
                max(ln.bbox[2] for ln in keep),
                max(ln.bbox[3] for ln in keep),
            )
            rest.append(b)
    if fn_lines:
        fn_lines.sort(key=lambda ln: ln.bbox[1])
        rest.append(
            Block(
                lines=fn_lines,
                bbox=(
                    min(ln.bbox[0] for ln in fn_lines),
                    min(ln.bbox[1] for ln in fn_lines),
                    max(ln.bbox[2] for ln in fn_lines),
                    max(ln.bbox[3] for ln in fn_lines),
                ),
            )
        )
    return rest


def _sort_blocks_reading_order(blocks: list[Block], lines: list[Line], img_w: int) -> list[Block]:
    """Orden de lectura: cuerpo por columnas reales detectadas (si hay varias) y
    dentro de cada columna por y; la región de nota al pie va SIEMPRE al final y
    solo ordenada por y (nunca el sort de columnas dentro de la nota)."""
    boundaries = _detect_column_boundaries(lines, img_w)
    foot_ids = {id(b) for b in blocks if any(ln.kind == "footnote" for ln in b.lines)}
    rest = [b for b in blocks if id(b) not in foot_ids]
    foot = [b for b in blocks if id(b) in foot_ids]
    if len(boundaries) <= 1:
        rest = sorted(rest, key=lambda b: b.bbox[1])
    else:

        def col_of(b: Block) -> int:
            cx = (b.bbox[0] + b.bbox[2]) / 2
            return sum(1 for bd in boundaries if cx > bd)

        rest = sorted(rest, key=lambda b: (col_of(b), b.bbox[1]))
    return rest + sorted(foot, key=lambda b: b.bbox[1])


def _rule_position_ok(
    bbox: tuple[float, float, float, float],
    lines: list[Line],
    img_w: int,
    img_h: int,
    text_box: tuple[float, float, float, float] | None,
) -> bool:
    """Verificación de POSICIÓN de un filete (Tarea 5.3/5.4, segunda barrera anti-R10):
    un filete solo existe en la zona de notas al pie (y > 80 %), dentro de la caja de
    texto común del documento e inmediatamente encima de un bloque de letra más
    pequeña. Fuera de ahí es anómalo por posición, da igual su densidad de tinta."""
    cy = (bbox[1] + bbox[3]) / 2
    if cy < FOOTNOTE_ZONE_FRAC * img_h:
        return False
    if text_box is not None:
        tx0, ty0, tx1, ty1 = text_box
        if bbox[0] < tx0 * img_w - 0.02 * img_w or bbox[2] > tx1 * img_w + 0.02 * img_w:
            return False
        if bbox[1] < ty0 * img_h - 0.02 * img_h or bbox[3] > ty1 * img_h + 0.02 * img_h:
            return False
    below = [
        ln
        for ln in lines
        if ln.kind == "footnote" and ln.bbox[1] >= bbox[1] - 2 and ln.bbox[1] - bbox[3] < 0.10 * img_h
    ]
    return bool(below)


def build_layout(
    ocr: OcrPage,
    binary: np.ndarray | None = None,
    min_conf: float = 40.0,
    native_binary: np.ndarray | None = None,
    native_scale: float = 1.0,
    model: DocumentModel | None = None,
) -> PageLayout:
    """Construye la jerarquía líneas/bloques de una página OCR, en orden de lectura.

    Las palabras con confianza entre ``_LOW_CONF_FLOOR`` y ``min_conf`` se
    conservan pero se marcan ``low_conf`` (nunca se pierden silenciosamente).
    Si se pasa ``native_binary`` (binario a resolución nativa) con
    ``native_scale`` > 1, los filetes morfológicos se detectan a resolución
    nativa (un filete fino de 1-2 px puede perderse al reescalar el binario a
    dpi de OCR) y sus bboxes se reescalan a la escala de ``ocr``. Si se pasa
    ``model`` (modelo del documento), la clasificación de título/nota usa el
    tamaño de cuerpo GLOBAL del modelo y los filetes se filtran por posición
    (zona de notas + caja de texto común).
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
    body_ref = model.body_font_px if model is not None and model.body_font_px > 0 else body_font_px
    for ln in lines:
        if ln.kind != "rule":
            ln.kind = _classify(ln, ocr.img_h, body_ref)
        low_ratio = sum(1 for w in ln.words if w.low_conf) / max(1, len(ln.words))
        ln.needs_refine = ln.kind in ("header", "footer", "page_number", "footnote") or low_ratio > 0.3
    text_rules = [ln for ln in lines if ln.kind == "rule"]
    if native_binary is not None and native_scale > 1.0:
        nh, nw = native_binary.shape[:2]
        morph_rules = [
            Line(words=[], bbox=tuple(v * native_scale for v in r.bbox), kind="rule")
            for r in detect_rules(native_binary, nw, nh, lines)
        ]
    else:
        morph_rules = detect_rules(binary, ocr.img_w, ocr.img_h, lines) if binary is not None else []
    text_box = model.text_box if model is not None else None
    morph_rules = [r for r in morph_rules if _rule_position_ok(r.bbox, lines, ocr.img_w, ocr.img_h, text_box)]
    rules = text_rules + morph_rules
    blocks = group_blocks([ln for ln in lines if ln.kind != "rule"])
    blocks = _merge_footnote_block(blocks)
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
    """Archivo de ``family`` con el estilo pedido según fontconfig.

    ``fc-match`` SIEMPRE devuelve alguna fuente (la sustituta más cercana): si la
    familia no está instalada devolvería p. ej. una sans-serif cualquiera. Por eso
    se exige que alguna de las familias declaradas por el archivo devuelto coincida
    con la pedida; si no, se devuelve None y la cadena pasa a la siguiente familia.
    """
    if shutil.which("fc-match") is None:
        return None
    query = f"{family}:style={style}"
    try:
        proc = subprocess.run(
            ["fc-match", "-f", "%{family}\n%{file}", query], capture_output=True, text=True, timeout=10
        )
        if proc.returncode != 0:
            return None
        families, _, file = proc.stdout.strip().partition("\n")
        path = Path(file.strip())
        if not path.is_file():
            return None
        if _normalize(family) not in {_normalize(f) for f in families.split(",")}:
            return None
        return path
    except Exception:
        return None


_STYLE_TOKENS = (
    "bolditalic",
    "boldoblique",
    "regular",
    "normal",
    "roman",
    "book",
    "bold",
    "italic",
    "oblique",
    "wdth",
    "wght",
    "opsz",
    "ital",
    "bd",
    "bi",
    "it",
    "re",
    "z",
)


def _stem_is_family(stem: str, target: str) -> bool:
    """True si el nombre de archivo es ``<familia><estilo>`` y nada más.

    Antes bastaba con que la familia apareciese como subcadena, y "Noto Serif"
    aceptaba ``NotoSerifCJK-Medium.ttc`` (otra familia, otro peso) y "DejaVu Serif"
    ``DejaVuSerifCondensed``. Ahora el resto del nombre tras la familia debe
    componerse solo de palabras de estilo conocidas (o ejes de fuente variable).
    """
    norm = _normalize(stem)
    if not norm.startswith(target):
        return False
    rest = norm[len(target) :]
    while rest:
        for tok in _STYLE_TOKENS:
            if rest.startswith(tok):
                rest = rest[len(tok) :]
                break
        else:
            return False
    return True


def _scan_dirs(dirs: list[Path], family: str) -> FontSet:
    target = _normalize(family)
    found: dict[str, Path] = {}
    for d in dirs:
        if not d.is_dir():
            continue
        for f in d.rglob("*"):
            if f.suffix.lower() not in (".ttf", ".otf", ".ttc"):
                continue
            if _stem_is_family(f.stem, target):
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


def list_families() -> list[str]:
    """Familias instaladas según fontconfig (nombre visible, ordenadas). Vacía si
    no hay ``fc-list``; la usa la GUI para el selector de fuente."""
    if shutil.which("fc-list") is None:
        return []
    try:
        proc = subprocess.run(["fc-list", ":", "family"], capture_output=True, text=True, timeout=20)
    except Exception:
        return []
    names = {line.split(",")[0].strip() for line in proc.stdout.splitlines() if line.strip()}
    return sorted(n for n in names if n)
```

## Archivo: `bookrebuilder/core/quality.py`

```python
"""Módulo 7 — control de calidad: umbrales de confianza y páginas a revisión.

Si una página tiene confianza insuficiente, es preferible conservarla como
imagen antes que generar texto incorrecto. Las condiciones de SALIDA
(auditoría externa, PR #2: barras fuera de la zona de notas, estilos de
cuerpo por encima del umbral, similitud de tokens contra el propio OCR) ya NO
tiran la página a imagen completa: se reparan IN SITU (las barras no
confirmadas no se dibujan, los estilos excedentes se retiran) y la página
se reconstruye como texto y se marca REVISAR. El fallback a imagen completa
queda reservado a entrada irrecuperable (0 palabras o confianza media muy baja).
"""

from __future__ import annotations

import re
import unicodedata

from .config import JobConfig
from .layout import FOOTNOTE_ZONE_FRAC, LOW_CONF_FLOOR
from .model import OcrPage, PageInfo, PageLayout


def _token(text: str) -> str:
    t = unicodedata.normalize("NFD", text.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^\w]", "", t, flags=re.UNICODE)


def _ordered_token_ratio(ref: list[str], out: list[str]) -> float:
    """Fracción de tokens de ``ref`` presentes en ``out`` en el mismo orden
    (emparejamiento voraz con dos punteros). Si un token no aparece, el puntero
    NO se adelanta hasta el final: los siguientes tokens aún pueden casar."""
    if not ref:
        return 1.0
    j = 0
    matched = 0
    for tok in ref:
        try:
            p = out.index(tok, j)
        except ValueError:
            continue
        matched += 1
        j = p + 1
    return matched / len(ref)


def _token_multiset_ratio(ref: list[str], out: list[str]) -> float:
    """Fracción de tokens de ``ref`` presentes en ``out`` SIN importar el orden
    (intersección de multiconjuntos). La puerta de salida mide PÉRDIDA de
    palabras, no orden de lectura: el orden del layout (bloques/cabeceras) puede
    diferir legítimamente del orden crudo del motor OCR."""
    if not ref:
        return 1.0
    from collections import Counter

    out_counts = Counter(out)
    matched = sum(min(n, out_counts.get(tok, 0)) for tok, n in Counter(ref).items())
    return matched / len(ref)


def _styled_span_count(layout: PageLayout) -> int:
    """Número de tramos con estilo (negrita/cursiva) en líneas de cuerpo/título,
    contando RUNS de palabras consecutivas con estilo (igual que los spans que
    emite el renderer y que cuenta la batería verificar_salida.py)."""
    count = 0
    for b in layout.blocks:
        for ln in b.lines:
            if ln.kind not in ("body", "title"):
                continue
            prev_styled = False
            for w in ln.words:
                styled = w.bold or w.italic
                if styled and not prev_styled:
                    count += 1
                prev_styled = styled
    return count


def output_gate_failures(ocr: OcrPage, layout: PageLayout, cfg: JobConfig) -> list[str]:
    """Condiciones de SALIDA que la acción "text" debe cumplir por página.

    Devuelve la lista de fallos (vacía si la página puede reconstruirse como
    texto vectorial sin defectos medibles). La referencia de tokens excluye las
    palabras con confianza < LOW_CONF_FLOOR: son imposibles de colocar
    (build_layout las descarta) y no miden la fidelidad de la colocación.
    """
    fails: list[str] = []
    foot_y = FOOTNOTE_ZONE_FRAC * layout.img_h
    bad_bars = [r for r in layout.rules if (r.bbox[1] + r.bbox[3]) / 2 < foot_y]
    if bad_bars:
        fails.append(f"{len(bad_bars)} barra(s) fuera de la zona de notas")
    styled = _styled_span_count(layout)
    if styled > cfg.out_max_styled_words:
        fails.append(f"{styled} spans con estilo en el cuerpo (umbral {cfg.out_max_styled_words})")
    ref_tokens = [_token(w.text) for w in ocr.words if w.text.strip() and w.conf >= LOW_CONF_FLOOR]
    out_tokens = [_token(w.text) for b in layout.blocks for ln in b.lines for w in ln.words if w.text.strip()]
    if ref_tokens:
        ratio = _token_multiset_ratio(ref_tokens, out_tokens)
        if ratio < cfg.out_min_token_ratio:
            fails.append(f"similitud de tokens vs OCR {ratio:.0%} < {cfg.out_min_token_ratio:.0%}")
    return fails


def repair_output_gates(layout: PageLayout, cfg: JobConfig) -> list[str]:
    """Repara IN SITU los fallos de salida reparables y devuelve notas REVISAR.

    - Barras fuera de la zona de notas: se retiran del layout (una barra no
      confirmada en zona de notas es una barra fabricada; nunca se dibuja).
    - Estilos de cuerpo/título por encima del umbral: se conservan los
      primeros ``out_max_styled_words`` runs con estilo y se quitan los demás
      (un estilo falso es peor que ningún estilo; cabeceras/pies no se tocan).
    El fallo de similitud de tokens no es reparable aquí (viene del OCR y del
    refinado); solo se anota.
    """
    notes: list[str] = []
    foot_y = FOOTNOTE_ZONE_FRAC * layout.img_h
    bad_ids = {id(r) for r in layout.rules if (r.bbox[1] + r.bbox[3]) / 2 < foot_y}
    if bad_ids:
        n = len(bad_ids)
        layout.rules = [r for r in layout.rules if id(r) not in bad_ids]
        notes.append(
            f"REVISAR: {n} barra(s) fuera de la zona de notas retirada(s) (no se dibujan barras no confirmadas)"
        )
    styled = _styled_span_count(layout)
    if styled > cfg.out_max_styled_words:
        budget = cfg.out_max_styled_words
        for b in layout.blocks:
            for ln in b.lines:
                if ln.kind not in ("body", "title"):
                    continue
                prev_styled = False
                for w in ln.words:
                    is_styled = w.bold or w.italic
                    if is_styled and not prev_styled:
                        budget -= 1
                    if is_styled and budget < 0:
                        w.bold = False
                        w.italic = False
                    prev_styled = is_styled
        notes.append(
            f"REVISAR: {styled} spans con estilo en el cuerpo superaban el umbral "
            f"{cfg.out_max_styled_words}; se conservan {cfg.out_max_styled_words} y se quitan los estilos dudosos"
        )
    return notes


def evaluate_page(
    ocr: OcrPage, info: PageInfo, cfg: JobConfig, layout: PageLayout | None = None
) -> tuple[str, list[str]]:
    """Decide la acción para una página: 'text', 'image_fallback' o 'blank'.

    Devuelve (acción, notas). Las notas que empiezan por 'REVISAR' marcan la
    página para el informe final. Si se pasa ``layout``, los fallos de las
    condiciones de salida de ``output_gate_failures`` se reparan in situ con
    ``repair_output_gates`` y la página se reconstruye como texto igualmente
    (marcada REVISAR): el fallback a imagen completa queda solo para entrada
    irrecuperable (0 palabras o confianza media bajo el umbral).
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
            f"REVISAR: {low_ratio:.0%} de palabras con confianza < {cfg.min_word_conf:.0f} "
            f"(umbral {cfg.page_low_conf_ratio:.0%}); se reconstruye como texto y se marca para revisión"
        )
    if mean < cfg.page_min_conf + 10:
        notes.append(f"confianza media baja ({mean:.1f})")
    if layout is not None:
        fails = output_gate_failures(ocr, layout, cfg)
        if fails:
            notes.extend(repair_output_gates(layout, cfg))
            for f in fails:
                if "tokens" in f:
                    notes.append(f"REVISAR: {f}; la página se reconstruye como texto y se marca para revisión")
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
- el tamaño del cuerpo es UNO por página: medido con las métricas de tinta de la
  fuente elegida (``fontmatch``) o, si no hay palabras medibles, la mediana
  heurística de la página; un único factor corrige también el resto de líneas
  (notas, títulos) y una calibración global de ancho (clamp [0,90, 1,12]) ajusta
  el borde derecho; solo los títulos se ajustan por anchura (clamp ±30 %);
- las líneas llenas del cuerpo se colocan palabra a palabra re-justificadas;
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
_SIZE_K_LO = 0.75
_SIZE_K_HI = 1.40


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


def _line_spans(words):
    """Parte la línea en tramos consecutivos con el mismo estilo (bold, italic),
    usando los flags por palabra (el estilo de línea ya se propagó a las palabras)."""
    spans = []
    for w in words:
        style = (w.bold, w.italic)
        if spans and spans[-1][0] == style:
            spans[-1][1].append(w)
        else:
            spans.append((style, [w]))
    return spans


def _word_layout(img: PageImage, line: Line, spans, cache: FontCache, fontset: FontSet, fs: float):
    """Colocación palabra a palabra RE-JUSTIFICADA: distribuye el slack de la
    línea (ancho original - suma de anchos renderizados) en gaps uniformes
    entre palabras, como hacía el componedor original. Así el borde derecho
    queda EXACTO (la última palabra termina en el x1 original) sea cual sea la
    fuente digital, y cada palabra lleva espacio final real (los tokens nunca
    se sueldan en la extracción). Devuelve (widths, gap) o None si la fuente es
    más ancha que la línea original (slack insuficiente) -> colocación de línea."""
    words = [w for _, span_words in spans for w in span_words]
    widths: list[float] = []
    space_w = 0.0
    for (bold, italic), span_words in spans:
        file = fontset.file_for(bold=bold, italic=italic)
        font, _, _ = cache.entry(file, bold, italic)
        space_w = max(space_w, font.text_length(" ", fontsize=fs))
        widths.extend(font.text_length(w.text, fontsize=fs) for w in span_words)
    line_w = (line.bbox[2] - line.bbox[0]) * img.sx
    avail = line_w - sum(widths)
    n = len(words)
    min_gap = max(0.25 * space_w, 0.4)
    if n > 1 and avail >= (n - 1) * min_gap:
        return widths, avail / (n - 1)
    return None


def _place_line(
    page: pymupdf.Page,
    img: PageImage,
    line: Line,
    cache: FontCache,
    placement: str,
    body_fs_pt: float = 0.0,
    justify_right_px: float = 0.0,
    size_k: float = 1.0,
) -> None:
    """Dibuja una línea como texto vectorial en su posición original.

    El texto del cuerpo usa el tamaño cuantizado de la página (mediana) para
    evitar ruido de tamaño línea a línea; los títulos sí ajustan por anchura.
    Cada tramo (span) con estilo propio (negrita/cursiva) se dibuja en la x de
    su primera palabra, lo que conserva las cursivas/negritas incrustadas.
    Las líneas de cuerpo "llenas" (su x1 llega al borde derecho común) se colocan
    palabra a palabra RE-JUSTIFICADAS (_word_layout): el slack de la línea se
    distribuye en gaps uniformes, así el borde derecho queda exacto con
    cualquier fuente digital y cada palabra lleva espacio final real (los
    tokens nunca se sueldan en la extracción). Si la fuente es más ancha que la
    línea original, se usa la colocación de línea completa con espacios reales.
    ``size_k`` corrige el sesgo del tamaño heurístico (``line.font_px``) de las
    líneas que no usan el tamaño de cuerpo (notas, títulos): es el cociente entre
    el tamaño de cuerpo medido por métrica y el heurístico de la página.
    """
    words = line.words
    if not words or not "".join(w.text for w in words).strip():
        return
    fontset = cache.set_for(line, cache.headings)
    base_pt = img.y_pt(line.baseline_px)
    if line.kind == "footnote" and body_fs_pt > 0:
        # la nota al pie usa su propio tamaño estimado (más pequeña que el cuerpo)
        fs = _clamp(line.font_px * size_k * img.sy, 0.6 * body_fs_pt, body_fs_pt)
    elif line.kind in _BODY_KINDS and body_fs_pt > 0:
        fs = body_fs_pt
    else:
        fs = line.font_px * size_k * img.sy
        if line.kind == "title":
            font0 = (
                pymupdf.Font(fontfile=str(fontset.file_for()))
                if fontset.file_for()
                else pymupdf.Font(fontname=base14_name())
            )
            fs = _line_font_size(font0, line.text, (line.bbox[2] - line.bbox[0]) * img.sx, fs)
    spans = _line_spans(words)
    word_fit = None
    if (
        placement != "block"
        and line.kind in _BODY_KINDS
        and justify_right_px > 0
        and len(words) >= 4
        and line.bbox[2] >= justify_right_px - 0.02 * img.w
    ):
        word_fit = _word_layout(img, line, spans, cache, fontset, fs)
    if word_fit is not None:
        widths, gap = word_fit
        x = img.x_pt(line.bbox[0])
        i = 0
        for (bold, italic), span_words in spans:
            file = fontset.file_for(bold=bold, italic=italic)
            font, alias, fontfile = cache.entry(file, bold, italic)
            for w in span_words:
                page.insert_text(
                    (x, base_pt),
                    w.text + " ",
                    fontname=alias,
                    fontfile=fontfile,
                    fontsize=fs,
                    color=(0, 0, 0),
                )
                x += widths[i] + gap
                i += 1
        return
    for span_idx, ((bold, italic), span_words) in enumerate(spans):
        file = fontset.file_for(bold=bold, italic=italic)
        font, alias, fontfile = cache.entry(file, bold, italic)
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
) -> bool:
    """Repliegue de secours: el texto del bloque se envuelve dentro de su rectángulo.

    Devuelve False si insert_textbox no consiguió dibujar nada (retorno < 0:
    la simulación de _wrap_height no coincide con el ajuste real del motor y el
    texto no cabe): se reintenta reduciendo el tamaño; si aun así no cabe, el
    llamador debe colocar las líneas una a una."""
    text = " ".join(ln.text for ln in block.lines)
    if not text.strip():
        return True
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
    align = pymupdf.TEXT_ALIGN_JUSTIFY if len(block.lines) > 1 else pymupdf.TEXT_ALIGN_LEFT
    rc = page.insert_textbox(
        rect, text, fontname=alias, fontfile=fontfile, fontsize=fs, align=align, lineheight=lineheight, color=(0, 0, 0)
    )
    if rc >= 0:
        return True
    for _ in range(12):
        fs = max(_MIN_FS, fs * 0.85)
        rc = page.insert_textbox(
            rect,
            text,
            fontname=alias,
            fontfile=fontfile,
            fontsize=fs,
            align=align,
            lineheight=lineheight,
            color=(0, 0, 0),
        )
        if rc >= 0:
            return True
    return False


def _calibrate_body_width(img: PageImage, layout: PageLayout, cache: FontCache, body_fs_pt: float) -> float:
    """Un ÚNICO factor de escala de ancho por página: la mediana de
    (ancho original de la línea / ancho renderizado con la fuente digital) en
    líneas de cuerpo con >= 4 palabras, clamp [0,90, 1,12]. Así las líneas
    completas terminan en el borde derecho original aunque la fuente elegida sea
    algo más ancha o estrecha que la del escaneo, SIN ruido de tamaño línea a
    línea (un solo escalar por página, no un ajuste por línea como el D9)."""
    fontset = cache.fontset
    file = fontset.file_for()
    font, _, _ = cache.entry(file, False, False)
    ratios: list[float] = []
    for b in layout.blocks:
        for ln in b.lines:
            if ln.kind != "body" or len(ln.words) < 4:
                continue
            text = " ".join(w.text for w in ln.words)
            w_pt = font.text_length(text, fontsize=body_fs_pt)
            target = (ln.bbox[2] - ln.bbox[0]) * img.sx
            if w_pt > 0 and target > 0:
                ratios.append(target / w_pt)
    if not ratios:
        return body_fs_pt
    return body_fs_pt * _clamp(float(np.median(ratios)), 0.90, 1.12)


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
    body_size_pt: float | None = None,
) -> PageResult:
    """Reconstruye una página: texto vectorial en posiciones originales + figuras.

    ``fallback_regions`` son rectángulos (px) de líneas/regiones cuyo OCR no es
    fiable: se embeben como imagen en lugar de texto. ``body_size_pt`` es el
    tamaño de cuerpo medido por métrica de tinta con la fuente en uso
    (``fontmatch.estimate_size_px``); si se da, sustituye al heurístico y el
    mismo factor (clamp [0,75, 1,40]) corrige notas y títulos.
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
    size_k = 1.0
    if body_size_pt and body_fs_pt > 0:
        size_k = _clamp(body_size_pt / body_fs_pt, _SIZE_K_LO, _SIZE_K_HI)
        body_fs_pt *= size_k
    if body_fs_pt > 0:
        body_fs_pt = _calibrate_body_width(img, layout, cache, body_fs_pt)
    # borde derecho común del cuerpo (percentil 90 de los x1 de líneas con >= 5 palabras):
    # las líneas que llegan ahí están justificadas en el original
    x1s = [ln.bbox[2] for b in layout.blocks for ln in b.lines if ln.kind in _BODY_KINDS and len(ln.words) >= 5]
    justify_right_px = float(np.percentile(x1s, 90)) if x1s else 0.0
    n_lines = 0
    for block in layout.blocks:
        if _block_mostly_inside_figure(block, fig_rects):
            continue
        reflow = cfg.placement == "block" or any(_line_has_broken_geometry(ln) for ln in block.lines)
        if reflow:
            if not _place_block_reflow(page, img, block, cache):
                for line in block.lines:
                    if line.kind != "rule" and not _in_fallback(line, fallback_regions):
                        _place_line(
                            page,
                            img,
                            line,
                            cache,
                            cfg.placement,
                            body_fs_pt=body_fs_pt,
                            justify_right_px=justify_right_px,
                            size_k=size_k,
                        )
            n_lines += len(block.lines)
        else:
            for line in block.lines:
                if line.kind == "rule":
                    page.draw_rect(img.rect_pt(line.bbox), color=None, fill=(0, 0, 0))
                elif _in_fallback(line, fallback_regions):
                    pass
                else:
                    _place_line(
                        page,
                        img,
                        line,
                        cache,
                        cfg.placement,
                        body_fs_pt=body_fs_pt,
                        justify_right_px=justify_right_px,
                        size_k=size_k,
                    )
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
from .docmodel import build_document_model
from .figures import detect_figures
from .fontmatch import FontSelector, WordSample, estimate_size_px, ink_metrics_for, samples_from_lines
from .headers import MAX_SAMPLES, MIN_SAMPLES, apply_header_model
from .image_clean import clean_image
from .layout import _PAGE_NUMBER_RE, _bbox_of, _estimate_baseline, build_layout, group_lines, is_suspicious_word
from .model import Block, FigureRegion, Line, OcrPage, PageLayout, PageResult, RawWord, Report
from .ocr import get_engine
from .pdf_analyzer import analyze_document, layer_quality, ocr_from_pdf_layer
from .quality import evaluate_page
from .rebuild import FontCache, _in_fallback, insert_fallback_image, new_output_page, rebuild_page
from .renderer import PageImage, render_page


def _progress(progress_cb, phase: str, current: int, total: int, message: str) -> None:
    if progress_cb is not None:
        progress_cb(phase, current, total, message)


def _mean_conf(words) -> float:
    return sum(w.conf for w in words) / len(words) if words else 0.0


_LAYER_MIN_WORDS_AUTO = 30


def _layer_ocr_for(src, index: int, info, work: PageImage, cfg: JobConfig):
    """OcrPage de la capa OCR invisible existente (p. ej. ocrmypdf) si conviene
    reutilizarla según ``cfg.reuse_ocr_layer``: 'always' reutiliza cualquier capa
    con >= 10 palabras; 'auto' solo si tiene >= 30 palabras (una capa densa y
    fiable); 'never' no reutiliza. Así no se re-OCRea una imagen que ya trae un
    buen OCR con coordenadas (p. ej. 'Mandela' no pasa a 'Mandcla')."""
    if cfg.reuse_ocr_layer == "never" or not info.has_ocr_layer:
        return None
    layer = ocr_from_pdf_layer(src[index], work)
    if layer is None:
        return None
    min_words = 10 if cfg.reuse_ocr_layer == "always" else _LAYER_MIN_WORDS_AUTO
    if len(layer.words) < min_words:
        return None
    if layer_quality(layer.words) < cfg.ocr_layer_min_quality:
        return None  # capa deficiente: se re-OCRea la imagen con el motor elegido
    return layer


def _resolve_ocr(source, src, index: int, info, work: PageImage, cfg: JobConfig) -> OcrPage:
    """Resuelve el OcrPage de una página: si ``source`` ya es un OcrPage (capa
    reutilizada, ya calculado en submit) se usa tal cual; si es un future, se
    comprueba antes si conviene la capa existente y, si no, se espera el OCR."""
    if isinstance(source, OcrPage):
        return source
    layer = _layer_ocr_for(src, index, info, work, cfg)
    if layer is not None:
        return layer
    return source.result()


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
    if new_words and _mean_conf(new_words) > _mean_conf(line.words) and _mean_conf(new_words) >= min_conf:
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


def _prepare_page(src, index: int, cfg: JobConfig):
    """Renderiza y limpia una página a resolución nativa y prepara la imagen de OCR
    reescalada a ``cfg.ocr_dpi``. Devuelve (work, binary_native, scale, gray_ocr)."""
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
    return work, cleaned.binary, scale, gray_ocr


class FontSamples:
    """Palabras medibles de la pre-pasada para elegir fuente y tamaño (fontmatch)."""

    def __init__(self) -> None:
        self.body: list[WordSample] = []
        self.titles: list[WordSample] = []
        self.texts: list[str] = []
        self.per_page: list[tuple[list[WordSample], float]] = []


def _sample_document_model(pool, src, infos, selected, cfg: JobConfig, engine, pending: dict):
    """Pre-pasada (Tarea 5): OCR completo de hasta MAX_SAMPLES páginas elegidas
    uniformemente —cuyos resultados quedan cacheados en ``pending`` para el bucle
    principal, sin re-OCR— y construcción del modelo del documento: plantillas de
    cabecera por paridad + folios, tamaño de cuerpo GLOBAL y caja de texto común.
    Devuelve (modelo o None si hay menos de MIN_SAMPLES páginas, FontSamples):
    las palabras medibles se recogen aunque haya pocas páginas (la elección de
    fuente se hace ANTES de reconstruir la primera página, para que todo el libro
    use la misma familia). Las capas OCR reutilizadas (pdf-layer) no tienen cajas
    de tinta y no aportan palabras."""
    font_samples = FontSamples()
    candidates = [
        p - 1
        for p in sorted(selected)
        if 1 <= p <= len(infos) and not infos[p - 1].has_digital_text and not infos[p - 1].is_blank
    ]
    if not candidates:
        return None, font_samples
    if len(candidates) > MAX_SAMPLES:
        step = len(candidates) / MAX_SAMPLES
        sample = sorted({candidates[int(k * step)] for k in range(MAX_SAMPLES)})
    else:
        sample = candidates
    for i in sample:
        if i not in pending:
            work, binary_native, scale, gray_ocr = _prepare_page(src, i, cfg)
            layer = _layer_ocr_for(src, i, infos[i], work, cfg)
            source = layer if layer is not None else pool.submit(engine.run, gray_ocr, cfg.language)
            pending[i] = (infos[i], work, binary_native, scale, source)
    samples: list[dict] = []
    for i in sample:
        try:
            _, work, binary_native, scale, source = pending[i]
            ocr = _resolve_ocr(source, src, i, infos[i], work, cfg)
        except Exception:
            continue
        if scale > 1.0:
            binary_ocr = cv2.resize(binary_native, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)
        else:
            binary_ocr = binary_native
        layout = build_layout(
            ocr, binary_ocr, min_conf=cfg.min_word_conf, native_binary=binary_native, native_scale=scale
        )
        if ocr.engine != "pdf-layer":
            all_lines = [ln for b in layout.blocks for ln in b.lines]
            body_words = samples_from_lines(all_lines, kinds=("body",))
            font_samples.body.extend(body_words)
            font_samples.titles.extend(samples_from_lines(all_lines, kinds=("title",)))
            font_samples.texts.extend(ln.text for ln in all_lines)
            font_samples.per_page.append((body_words, work.sy))
        header_text = ""
        for b in layout.blocks:
            for ln in b.lines:
                if ln.kind in ("header", "page_number"):
                    header_text = ln.text
                    break
            if header_text:
                break
        body_lines = [ln for b in layout.blocks for ln in b.lines if ln.kind in ("body", "title")]
        box = None
        if body_lines and layout.img_w > 0 and layout.img_h > 0:
            box = (
                min(ln.bbox[0] for ln in body_lines) / layout.img_w,
                min(ln.bbox[1] for ln in body_lines) / layout.img_h,
                max(ln.bbox[2] for ln in body_lines) / layout.img_w,
                max(ln.bbox[3] for ln in body_lines) / layout.img_h,
            )
        samples.append({"index": i, "header_text": header_text, "body_font_px": layout.body_font_px, "box": box})
    if len(samples) < MIN_SAMPLES:
        return None, font_samples
    return build_document_model(samples), font_samples


def _document_body_size_pt(selector: FontSelector, font_samples: FontSamples) -> float | None:
    """Tamaño de cuerpo del documento (pt) con la fuente elegida: mediana de las
    estimaciones por página de la muestra."""
    metrics = ink_metrics_for(selector.current)
    sizes = []
    for words, sy in font_samples.per_page:
        px = estimate_size_px(metrics, words)
        if px:
            sizes.append(px * sy)
    return float(np.median(sizes)) if sizes else None


_PAGE_SIZE_TOLERANCE = 0.03


def _page_body_size_pt(metrics, words: list[WordSample], sy: float, doc_size_pt: float | None) -> float | None:
    """Tamaño de cuerpo de UNA página: si su propia medida está a ±3 % del tamaño
    del documento se usa el del documento (un único tamaño en todo el libro, sin
    ruido de página a página); si difiere más, la página es distinta (otra
    escala de escaneo, preliminares) y se usa su medida; sin palabras medibles,
    el del documento (o None: se queda el heurístico)."""
    px = estimate_size_px(metrics, words)
    if px is None:
        return doc_size_pt
    page_pt = px * sy
    if doc_size_pt and abs(page_pt / doc_size_pt - 1.0) <= _PAGE_SIZE_TOLERANCE:
        return doc_size_pt
    return page_pt


def _refine_footnote_region(engine, gray, layout: PageLayout, language: str, min_conf: float):
    """Paso 5 (D5/D7): re-OCR de la REGIÓN de nota al pie completa (recorte
    reescalado 3x, psm 6) y sustitución de sus líneas, ordenadas por y dentro de
    la región. Devuelve el bbox de la región para conservarla como imagen si la
    nota falla (confianza baja antes y después); None si queda bien."""
    fn_lines = [ln for b in layout.blocks for ln in b.lines if ln.kind == "footnote"]
    if not fn_lines:
        return None
    bbox = (
        min(ln.bbox[0] for ln in fn_lines),
        min(ln.bbox[1] for ln in fn_lines),
        max(ln.bbox[2] for ln in fn_lines),
        max(ln.bbox[3] for ln in fn_lines),
    )
    old_words = [w for ln in fn_lines for w in ln.words]
    old_mean = _mean_conf(old_words)
    new_words = _refine_region(engine, gray, bbox, language, scale=3, psm=6, min_conf=min_conf)
    if new_words:
        new_mean = _mean_conf(new_words)
        if new_mean > old_mean or len(new_words) > len(old_words):
            new_lines = group_lines(new_words)
            for ln in new_lines:
                ln.kind = "footnote"
                ln.needs_refine = False
            new_lines.sort(key=lambda ln: ln.bbox[1])
            target = next((b for b in layout.blocks if any(ln.kind == "footnote" for ln in b.lines)), None)
            if target is None:
                target = Block(lines=[], bbox=bbox)
                layout.blocks.append(target)
            target.lines = new_lines
            target.bbox = (
                min(ln.bbox[0] for ln in new_lines),
                min(ln.bbox[1] for ln in new_lines),
                max(ln.bbox[2] for ln in new_lines),
                max(ln.bbox[3] for ln in new_lines),
            )
            return bbox if new_mean < min_conf else None
    return bbox if old_mean < min_conf else None


def _fallback_covers_page(layout: PageLayout, fallback_regions: list) -> bool:
    """True si las regiones fallback cubren > 90 % de las líneas de texto: la
    página quedaría casi vacía de texto vectorial, así que es mejor conservarla
    como imagen completa."""
    total = sum(len(b.lines) for b in layout.blocks)
    if total == 0:
        return False
    n_fb = sum(1 for b in layout.blocks for ln in b.lines if _in_fallback(ln, fallback_regions))
    return n_fb / total > 0.9


class JobCancelled(Exception):
    """El trabajo se canceló a petición del usuario (GUI); no se escribe salida."""


def _check_cancel(cancel_event, pool: ThreadPoolExecutor | None = None) -> None:
    """Lanza JobCancelled si se pidió cancelar; descarta antes los OCR en cola."""
    if cancel_event is not None and cancel_event.is_set():
        if pool is not None:
            pool.shutdown(wait=False, cancel_futures=True)
        raise JobCancelled("trabajo cancelado por el usuario")


def run_job(cfg: JobConfig, progress_cb=None, cancel_event=None) -> Report:
    """Ejecuta un trabajo de reconstrucción completo y devuelve el informe.

    ``progress_cb(fase, actual, total, mensaje)`` informa del avance;
    ``cancel_event`` (``threading.Event``) permite cancelar entre páginas: se
    lanza ``JobCancelled`` y el destino no se toca (la salida solo se escribe al
    final, en un temporal que se mueve atómicamente)."""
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
        selector = FontSelector(
            fixed_family=cfg.font,
            fixed_headings=cfg.font_headings,
            mode=cfg.font_auto,
            extra_candidates=tuple(cfg.font_candidates),
            extra_dirs=tuple(cfg.extra_font_dirs),
        )

        results: list[PageResult] = []
        workers = max(1, cfg.workers)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            pending: dict[int, tuple] = {}
            _check_cancel(cancel_event)
            _progress(progress_cb, "muestreo", 0, total, "Modelo del documento y elección de fuente")
            doc_model, font_samples = _sample_document_model(pool, src, infos, selected, cfg, engine, pending)
            header_model = doc_model.header if doc_model is not None else None
            _check_cancel(cancel_event, pool)
            selector.choose_document(font_samples.body, font_samples.titles, font_samples.texts)
            doc_size_pt = _document_body_size_pt(selector, font_samples)
            if doc_size_pt:
                selector.notes.append(f"tamaño de cuerpo medido por métrica: {doc_size_pt:.2f} pt")
            cache = FontCache(selector.current, selector.headings)

            def submit(index: int) -> None:
                """Renderiza y limpia a resolución nativa (barato) y lanza el OCR
                en paralelo sobre la imagen reescalada a ``cfg.ocr_dpi``. Si la
                página ya tiene capa OCR invisible reutilizable, no se lanza OCR."""
                work, binary_native, scale, gray_ocr = _prepare_page(src, index, cfg)
                layer = _layer_ocr_for(src, index, infos[index], work, cfg)
                source = layer if layer is not None else pool.submit(engine.run, gray_ocr, cfg.language)
                pending[index] = (infos[index], work, binary_native, scale, source)

            for index in range(total):
                _check_cancel(cancel_event, pool)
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
                w_info, img, binary_native, scale, source = pending.pop(index)
                try:
                    ocr = _resolve_ocr(source, src, index, w_info, img, cfg)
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
                layout = build_layout(
                    ocr,
                    binary_ocr,
                    min_conf=cfg.min_word_conf,
                    native_binary=binary_native,
                    native_scale=scale,
                    model=doc_model,
                )
                fallback_regions: list = []
                footnote_dubious = any(
                    ln.kind == "footnote" and (ln.needs_refine or any(w.low_conf for w in ln.words))
                    for b in layout.blocks
                    for ln in b.lines
                )
                if any(ln.needs_refine for b in layout.blocks for ln in b.lines) or footnote_dubious:
                    gray_ocr = cv2.cvtColor(img.color(), cv2.COLOR_BGR2GRAY)
                    for block in layout.blocks:
                        for line in block.lines:
                            if line.kind in ("rule", "footnote") or not line.needs_refine:
                                continue
                            ok, fb = _refine_line(engine, gray_ocr, line, cfg.language, cfg.min_word_conf)
                            if fb or (
                                not ok and _mean_conf([w for w in line.words if not w.low_conf]) < cfg.min_word_conf
                            ):
                                fallback_regions.append(line.bbox)
                    if footnote_dubious:
                        fb_region = _refine_footnote_region(engine, gray_ocr, layout, cfg.language, cfg.min_word_conf)
                        if fb_region is not None and fb_region not in fallback_regions:
                            fallback_regions.append(fb_region)
                # siempre se ejecuta: con modelo valida/corrige por plantilla;
                # sin modelo (pocas páginas) al menos limpia la basura del OCR
                header_notes: list[str] = apply_header_model(layout, index, header_model, fallback_regions)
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
                action, notes = evaluate_page(ocr, w_info, cfg, layout)
                if action == "text" and fallback_regions and _fallback_covers_page(layout, fallback_regions):
                    action = "image_fallback"
                    notes = notes + [
                        "REVISAR: >90 % de las líneas cayó en fallback de región; página conservada como imagen completa"
                    ]

                _progress(progress_cb, "reconstrucción", page_no, total, f"Reconstruyendo página {page_no}/{total}")
                if action == "text":
                    body_size_pt = None
                    font_note = None
                    doc_fontset = cache.fontset
                    if ocr.engine != "pdf-layer":
                        page_lines = [ln for b in layout.blocks for ln in b.lines]
                        page_words = samples_from_lines(page_lines, kinds=("body",))
                        page_fontset, font_note = selector.page_fontset(page_words, [ln.text for ln in page_lines])
                        cache.fontset = page_fontset
                        page_doc_size = doc_size_pt if page_fontset is doc_fontset else None
                        body_size_pt = _page_body_size_pt(
                            ink_metrics_for(page_fontset), page_words, img.sy, page_doc_size
                        )
                    try:
                        res = rebuild_page(
                            out,
                            src[index],
                            img,
                            layout,
                            figures,
                            cache,
                            cfg,
                            ocr,
                            fallback_regions=fallback_regions,
                            body_size_pt=body_size_pt,
                        )
                    finally:
                        cache.fontset = doc_fontset
                    if font_note:
                        res.notes.append(font_note)
                    res.notes.extend(notes)
                    res.notes.extend(header_notes)
                    if fallback_regions:
                        res.notes.append(
                            f"{len(fallback_regions)} región(es) conservada(s) como imagen por baja confianza o cabecera dudosa"
                        )
                else:
                    page = new_output_page(out, src[index])
                    insert_fallback_image(page, img, cfg.image_quality)
                    res = PageResult(
                        index=index,
                        action="image_fallback",
                        words=len(ocr.words),
                        mean_conf=ocr.mean_conf,
                        notes=notes + header_notes,
                    )
                if w_info.has_ocr_layer:
                    if ocr.engine == "pdf-layer":
                        res.notes.append(
                            "capa OCR existente reutilizada (pdf-layer): reconstruida como texto vectorial sin re-OCR"
                        )
                    else:
                        res.notes.append(
                            "tenía capa OCR invisible (p. ej. ocrmypdf) pero se re-OCRó la imagen: reconstruida como texto vectorial"
                        )
                results.append(res)

        _check_cancel(cancel_event)
        _progress(progress_cb, "guardado", total, total, "Guardando PDF de salida")
        try:
            out.subset_fonts()
        except Exception as exc:
            selector.notes.append(f"no se pudo subsetear las fuentes ({type(exc).__name__}); embebidas completas")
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
    report.font_notes = list(selector.notes)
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

## Archivo: `bookrebuilder/gui/__init__.py`

```python
"""Interfaz gráfica (Fase 4, PySide6). Usa exactamente el mismo motor que la CLI
(``bookrebuilder.core.pipeline.run_job`` con un ``JobConfig``): la GUI solo
construye la configuración, muestra el progreso y presenta resultados."""
```

## Archivo: `bookrebuilder/gui/app.py`

```python
"""Punto de entrada de la GUI: ``bookrebuilder-gui [libro.pdf]``."""

from __future__ import annotations

import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        print("error: la GUI necesita PySide6 (pip install 'bookrebuilder[gui]')", file=sys.stderr)
        return 2
    from .main_window import MainWindow

    app = QApplication.instance() or QApplication(argv)
    app.setApplicationName("BookRebuilder")
    win = MainWindow()
    win.show()
    for arg in argv[1:]:
        path = Path(arg)
        if path.suffix.lower() == ".pdf" and path.is_file():
            win.load_input(path)
            break
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
```

## Archivo: `bookrebuilder/gui/main_window.py`

```python
"""Ventana principal de BookRebuilder (Fase 4)."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pymupdf
from PySide6.QtCore import QObject, QRunnable, QSettings, Qt, QThread, QThreadPool, QUrl, Signal, Slot
from PySide6.QtGui import QAction, QBrush, QColor, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..core.model import PageInfo, Report
from ..core.pdf_analyzer import analyze_document
from ..core.progress import EtaEstimator, format_seconds
from .preview import ComparisonView
from .settings import SettingsPanel
from .worker import JobWorker

PHASES = [
    ("muestreo", "Muestreo y fuente"),
    ("análisis", "Análisis"),
    ("ocr", "OCR"),
    ("reconstrucción", "Reconstrucción"),
    ("guardado", "Guardado"),
]
_ACTION_LABELS = {
    "rebuilt": "reconstruida",
    "image_fallback": "imagen (fallback)",
    "copied_text": "copiada (texto digital)",
    "copied_range": "copiada (fuera de rango)",
    "blank": "en blanco",
}


def default_output_for(path: Path) -> Path:
    return path.with_name(f"{path.stem}-reconstruido.pdf")


def describe_original(path: Path, infos: list[PageInfo]) -> str:
    """Resumen legible del PDF de entrada (para el panel «Original»)."""
    n = len(infos)
    size_mb = path.stat().st_size / 1e6
    lines = [f"<b>{path.name}</b>", f"{n} página(s), {size_mb:.2f} MB"]
    if infos:
        first = infos[0]
        lines.append(
            f"Tamaño de página: {first.width_pt:.0f} × {first.height_pt:.0f} pt "
            f"({first.width_pt / 72 * 25.4:.0f} × {first.height_pt / 72 * 25.4:.0f} mm)"
        )
        dpis = sorted(i.image_dpi for i in infos if i.image_dpi)
        if dpis:
            lines.append(f"Resolución de escaneo: ~{dpis[len(dpis) // 2]:.0f} dpi")
        colors: dict[str, int] = {}
        for i in infos:
            colors[i.color_mode] = colors.get(i.color_mode, 0) + 1
        lines.append("Color: " + ", ".join(f"{k} {v}" for k, v in sorted(colors.items())))
        digital = sum(1 for i in infos if i.has_digital_text)
        layer = sum(1 for i in infos if i.has_ocr_layer)
        blank = sum(1 for i in infos if i.is_blank)
        lines.append(f"Con texto digital (se copian): {digital}")
        lines.append(f"Con capa OCR invisible: {layer}")
        lines.append(f"En blanco: {blank}")
        lines.append(f"A reconstruir: {n - digital - blank}")
    return "<br>".join(lines)


class _AnalyzeSignals(QObject):
    done = Signal(object, object)
    failed = Signal(object, str)


class _AnalyzeTask(QRunnable):
    """Analiza el PDF de entrada fuera del hilo de la interfaz."""

    def __init__(self, path: Path):
        super().__init__()
        self.path = path
        self.signals = _AnalyzeSignals()

    def run(self) -> None:
        try:
            with pymupdf.open(self.path) as doc:
                infos = analyze_document(doc)
        except Exception as exc:
            self.signals.failed.emit(self.path, f"{type(exc).__name__}: {exc}")
            return
        self.signals.done.emit(self.path, infos)


class MainWindow(QMainWindow):
    """Arrastrar y soltar, ajustes, vista previa comparativa, progreso e informe."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"BookRebuilder {__version__}")
        self.resize(1400, 900)
        self.setAcceptDrops(True)
        self.settings_store = QSettings("BookRebuilder", "BookRebuilder")

        self.input_path: Path | None = None
        self.infos: list[PageInfo] = []
        self.report: Report | None = None
        self._thread: QThread | None = None
        self._worker: JobWorker | None = None
        self._job_kind = ""
        self._eta = EtaEstimator()
        self._tmpdir = tempfile.TemporaryDirectory(prefix="bookrebuilder-gui-")

        self.input_edit = QLineEdit()
        self.input_edit.setReadOnly(True)
        self.input_edit.setPlaceholderText("Arrastra aquí un PDF escaneado…")
        self.open_btn = QPushButton("Abrir…")
        self.output_edit = QLineEdit()
        self.output_edit.setPlaceholderText("PDF de salida")
        self.output_btn = QPushButton("Guardar como…")
        top = QHBoxLayout()
        top.addWidget(QLabel("Original:"))
        top.addWidget(self.input_edit, 3)
        top.addWidget(self.open_btn)
        top.addSpacing(16)
        top.addWidget(QLabel("Salida:"))
        top.addWidget(self.output_edit, 3)
        top.addWidget(self.output_btn)

        self.settings = SettingsPanel()
        self.info_label = QLabel("Ningún archivo cargado.")
        self.info_label.setWordWrap(True)
        self.info_label.setTextFormat(Qt.TextFormat.RichText)
        info_box = QGroupBox("Original")
        QVBoxLayout(info_box).addWidget(self.info_label)
        left = QWidget()
        left_lay = QVBoxLayout(left)
        left_lay.addWidget(info_box)
        left_lay.addWidget(self.settings)
        scroll = QScrollArea()
        scroll.setWidget(left)
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(340)

        self.compare = ComparisonView()
        self.report_text = QPlainTextEdit()
        self.report_text.setReadOnly(True)
        self.page_table = QTableWidget(0, 5)
        self.page_table.setHorizontalHeaderLabels(["Página", "Acción", "Palabras", "Confianza", "Notas"])
        self.page_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.page_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.page_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.page_table.verticalHeader().setVisible(False)
        report_tab = QSplitter(Qt.Orientation.Vertical)
        report_tab.addWidget(self.report_text)
        report_tab.addWidget(self.page_table)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.compare, "Comparación original | reconstruido")
        self.tabs.addTab(report_tab, "Informe")

        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(scroll)
        split.addWidget(self.tabs)
        split.setStretchFactor(1, 1)
        split.setSizes([380, 1020])

        self.phase_labels: dict[str, QLabel] = {}
        phases_row = QHBoxLayout()
        for key, label in PHASES:
            lbl = QLabel(label)
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.phase_labels[key] = lbl
            phases_row.addWidget(lbl)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress_msg = QLabel("Listo.")
        self.time_label = QLabel("")
        self.test_btn = QPushButton("Probar página actual")
        self.test_btn.setToolTip("Reconstruye solo la página visible en un temporal y la muestra a la derecha")
        self.run_btn = QPushButton("Reconstruir")
        self.run_btn.setDefault(True)
        self.cancel_btn = QPushButton("Cancelar")
        self.open_out_btn = QPushButton("Abrir salida")
        self.save_report_btn = QPushButton("Guardar informe…")
        buttons = QHBoxLayout()
        buttons.addWidget(self.progress_msg, 1)
        buttons.addWidget(self.time_label)
        for b in (self.test_btn, self.run_btn, self.cancel_btn, self.open_out_btn, self.save_report_btn):
            buttons.addWidget(b)

        central = QWidget()
        root = QVBoxLayout(central)
        root.addLayout(top)
        root.addWidget(split, 1)
        root.addLayout(phases_row)
        root.addWidget(self.progress)
        root.addLayout(buttons)
        self.setCentralWidget(central)

        open_act = QAction("Abrir…", self)
        open_act.setShortcut(QKeySequence.StandardKey.Open)
        open_act.triggered.connect(self.choose_input)
        quit_act = QAction("Salir", self)
        quit_act.setShortcut(QKeySequence.StandardKey.Quit)
        quit_act.triggered.connect(self.close)
        menu = self.menuBar().addMenu("&Archivo")
        menu.addAction(open_act)
        menu.addSeparator()
        menu.addAction(quit_act)

        self.open_btn.clicked.connect(self.choose_input)
        self.output_btn.clicked.connect(self.choose_output)
        self.run_btn.clicked.connect(self.run_full)
        self.test_btn.clicked.connect(self.run_current_page)
        self.cancel_btn.clicked.connect(self.cancel_job)
        self.open_out_btn.clicked.connect(self.open_output)
        self.save_report_btn.clicked.connect(self.save_report)
        self.page_table.cellDoubleClicked.connect(self._on_table_double_click)
        self._set_phase(None)
        self._update_buttons()

    def dragEnterEvent(self, event):  # noqa: N802 (API de Qt)
        urls = event.mimeData().urls()
        if urls and any(u.toLocalFile().lower().endswith(".pdf") for u in urls):
            event.acceptProposedAction()

    def dropEvent(self, event):  # noqa: N802 (API de Qt)
        for url in event.mimeData().urls():
            path = Path(url.toLocalFile())
            if path.suffix.lower() == ".pdf" and path.is_file():
                self.load_input(path)
                event.acceptProposedAction()
                return

    def choose_input(self) -> None:
        start = str(self.settings_store.value("last_dir", str(Path.home())))
        name, _ = QFileDialog.getOpenFileName(self, "Abrir PDF escaneado", start, "PDF (*.pdf)")
        if name:
            self.load_input(Path(name))

    def choose_output(self) -> None:
        start = self.output_edit.text() or str(Path.home())
        name, _ = QFileDialog.getSaveFileName(self, "PDF de salida", start, "PDF (*.pdf)")
        if name:
            if not name.lower().endswith(".pdf"):
                name += ".pdf"
            self.output_edit.setText(name)

    def load_input(self, path: Path) -> None:
        """Carga un PDF: vista previa del original inmediata y análisis en segundo plano."""
        if self._thread is not None:
            return
        path = path.resolve()
        self.input_path = path
        self.report = None
        self.infos = []
        self.settings_store.setValue("last_dir", str(path.parent))
        self.input_edit.setText(str(path))
        self.output_edit.setText(str(default_output_for(path)))
        self.report_text.clear()
        self.page_table.setRowCount(0)
        try:
            with pymupdf.open(path) as doc:
                n = doc.page_count
        except Exception as exc:
            QMessageBox.critical(self, "BookRebuilder", f"No se puede abrir {path.name}:\n{exc}")
            self.input_path = None
            self._update_buttons()
            return
        self.compare.set_original(path, n)
        self.info_label.setText(f"<b>{path.name}</b><br>{n} página(s) — analizando…")
        task = _AnalyzeTask(path)
        task.signals.done.connect(self._on_analyzed)
        task.signals.failed.connect(lambda p, msg: self.info_label.setText(f"Error al analizar: {msg}"))
        QThreadPool.globalInstance().start(task)
        self._update_buttons()
        self.tabs.setCurrentIndex(0)

    @Slot(object, object)
    def _on_analyzed(self, path: Path, infos: list[PageInfo]) -> None:
        if path != self.input_path:
            return
        self.infos = infos
        self.info_label.setText(describe_original(path, infos))

    def _output_path(self) -> Path | None:
        text = self.output_edit.text().strip()
        return Path(text).expanduser().resolve() if text else None

    def run_full(self) -> None:
        if self.input_path is None or self._thread is not None:
            return
        out = self._output_path()
        if out is None:
            QMessageBox.warning(self, "BookRebuilder", "Indica un PDF de salida.")
            return
        if out == self.input_path:
            QMessageBox.warning(self, "BookRebuilder", "La salida debe ser distinta del original (nunca se modifica).")
            return
        if out.exists():
            ans = QMessageBox.question(self, "BookRebuilder", f"{out.name} ya existe. ¿Reemplazarlo?")
            if ans != QMessageBox.StandardButton.Yes:
                return
        self._start(out, pages=None, kind="full")

    def run_current_page(self) -> None:
        if self.input_path is None or self._thread is not None:
            return
        page_no = self.compare.page_index + 1
        out = Path(self._tmpdir.name) / f"prueba-p{page_no}.pdf"
        self._start(out, pages={page_no}, kind="page")

    def _start(self, out: Path, pages: set[int] | None, kind: str) -> None:
        try:
            cfg = self.settings.to_config(self.input_path, out)
        except ValueError as exc:
            QMessageBox.warning(self, "BookRebuilder", f"Ajuste no válido: {exc}")
            return
        if pages is not None:
            cfg.pages = pages
        self._job_kind = kind
        self._eta.reset()
        self.progress.setValue(0)
        self.progress_msg.setText("Preparando…")
        self.time_label.setText("")
        self._worker = JobWorker(cfg, tag=kind)
        self._thread = QThread(self)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished.connect(self._on_finished)
        self._worker.failed.connect(self._on_failed)
        self._worker.cancelled.connect(self._on_cancelled)
        for sig in (self._worker.finished, self._worker.failed, self._worker.cancelled):
            sig.connect(self._thread.quit)
        self._thread.finished.connect(self._cleanup_thread)
        self._thread.start()
        self._update_buttons()

    def cancel_job(self) -> None:
        if self._worker is not None:
            self._worker.cancel()
            self.progress_msg.setText("Cancelando (al terminar la página en curso)…")
            self.cancel_btn.setEnabled(False)

    @Slot(str, int, int, str)
    def _on_progress(self, phase: str, current: int, total: int, message: str) -> None:
        self._set_phase(phase)
        if total > 0:
            done = current + 1 if phase == "análisis" else current
            self.progress.setValue(int(100 * min(done, total) / total))
            if phase in ("reconstrucción", "análisis", "guardado"):
                elapsed, eta = self._eta.update(min(done, total), total)
                eta_txt = f" — quedan ~{format_seconds(eta)}" if eta > 0 else ""
                self.time_label.setText(f"{format_seconds(elapsed)}{eta_txt}")
        self.progress_msg.setText(message)

    @Slot(object)
    def _on_finished(self, report: Report) -> None:
        self._set_phase(None)
        self.progress.setValue(100)
        if self._job_kind == "page":
            idx = self.compare.page_index
            self.compare.set_rebuilt(report.dst, f"reconstruido (prueba de la página {idx + 1})")
            notes = next((r.notes for r in report.page_results if r.index == idx), [])
            self.progress_msg.setText(
                f"Prueba de la página {idx + 1} lista" + (": " + " | ".join(notes) if notes else ".")
            )
            self.report_text.setPlainText(report.detail_text())
            return
        self.report = report
        self.compare.set_rebuilt(report.dst, "reconstruido")
        try:
            sidecar = report.dst.with_name(report.dst.stem + ".informe.txt")
            sidecar.write_text(report.detail_text(), encoding="utf-8")
        except OSError:
            pass
        self.show_report(report)
        review = len(report.review_pages)
        self.progress_msg.setText(
            f"Hecho: {report.pages_rebuilt}/{report.pages_total} reconstruidas, "
            f"{report.reduction_pct:.1f} % de reducción" + (f", {review} página(s) a revisar" if review else "")
        )

    def show_report(self, report: Report) -> None:
        self.report_text.setPlainText(report.detail_text())
        self.page_table.setRowCount(len(report.page_results))
        review_brush = QBrush(QColor(255, 236, 179))
        for row, r in enumerate(report.page_results):
            cells = [
                str(r.index + 1),
                _ACTION_LABELS.get(r.action, r.action),
                str(r.words) if r.words else "",
                f"{r.mean_conf:.1f}" if r.words else "",
                " | ".join(r.notes),
            ]
            for col, text in enumerate(cells):
                item = QTableWidgetItem(text)
                if col == 0:
                    item.setData(Qt.ItemDataRole.UserRole, r.index)
                if r.needs_review:
                    item.setBackground(review_brush)
                self.page_table.setItem(row, col, item)
        if report.review_pages:
            self.tabs.setCurrentIndex(1)

    def _on_table_double_click(self, row: int, _col: int) -> None:
        item = self.page_table.item(row, 0)
        if item is None:
            return
        self.compare.go_to(int(item.data(Qt.ItemDataRole.UserRole)))
        self.tabs.setCurrentIndex(0)

    @Slot(str)
    def _on_failed(self, message: str) -> None:
        self._set_phase(None)
        self.progress_msg.setText("Error.")
        QMessageBox.critical(self, "BookRebuilder", f"La reconstrucción falló:\n{message}")

    @Slot()
    def _on_cancelled(self) -> None:
        self._set_phase(None)
        self.progress.setValue(0)
        self.progress_msg.setText("Cancelado. No se ha escrito ninguna salida.")

    def _cleanup_thread(self) -> None:
        if self._thread is not None:
            self._thread.deleteLater()
        if self._worker is not None:
            self._worker.deleteLater()
        self._thread = None
        self._worker = None
        self._update_buttons()

    def _set_phase(self, phase: str | None) -> None:
        for key, lbl in self.phase_labels.items():
            active = key == phase
            lbl.setStyleSheet(
                "padding:3px; border-radius:4px; background:#2f6fde; color:white; font-weight:bold;"
                if active
                else "padding:3px; color:palette(mid);"
            )

    def _update_buttons(self) -> None:
        busy = self._thread is not None
        has_input = self.input_path is not None
        self.run_btn.setEnabled(has_input and not busy)
        self.test_btn.setEnabled(has_input and not busy)
        self.cancel_btn.setEnabled(busy)
        self.open_btn.setEnabled(not busy)
        self.settings.setEnabled(not busy)
        self.open_out_btn.setEnabled(self.report is not None and not busy)
        self.save_report_btn.setEnabled(self.report is not None and not busy)

    def open_output(self) -> None:
        if self.report is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.report.dst)))

    def save_report(self) -> None:
        if self.report is None:
            return
        start = str(self.report.dst.with_name(self.report.dst.stem + ".informe.txt"))
        name, _ = QFileDialog.getSaveFileName(self, "Guardar informe", start, "Texto (*.txt)")
        if name:
            Path(name).write_text(self.report.detail_text(), encoding="utf-8")

    def closeEvent(self, event):  # noqa: N802 (API de Qt)
        if self._thread is not None:
            ans = QMessageBox.question(self, "BookRebuilder", "Hay una reconstrucción en curso. ¿Cancelarla y salir?")
            if ans != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            if self._worker is not None:
                self._worker.cancel()
            self._thread.quit()
            self._thread.wait()
        self._tmpdir.cleanup()
        event.accept()
```

## Archivo: `bookrebuilder/gui/preview.py`

```python
"""Vista previa comparativa original | reconstruido con zoom y desplazamiento
sincronizados y navegación por páginas."""

from __future__ import annotations

from pathlib import Path

import pymupdf
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

MIN_ZOOM = 0.1
MAX_ZOOM = 6.0


def render_page(path: Path, index: int, zoom: float, dpr: float = 1.0) -> QImage | None:
    """Renderiza una página a ``zoom`` (1.0 = 72 dpi) como QImage RGB."""
    try:
        with pymupdf.open(path) as doc:
            if not 0 <= index < doc.page_count:
                return None
            pix = doc[index].get_pixmap(matrix=pymupdf.Matrix(zoom * dpr, zoom * dpr), colorspace=pymupdf.csRGB)
    except Exception:
        return None
    img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888).copy()
    img.setDevicePixelRatio(dpr)
    return img


class PageView(QGraphicsView):
    """Vista de una página; Ctrl+rueda hace zoom (la vista emite la petición y el
    comparador aplica el mismo zoom a ambos lados)."""

    zoom_requested = Signal(float)

    def __init__(self, placeholder: str):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setBackgroundBrush(Qt.GlobalColor.darkGray)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self._item = QGraphicsPixmapItem()
        self.scene().addItem(self._item)
        self._placeholder = self.scene().addText(placeholder)
        self._placeholder.setDefaultTextColor(Qt.GlobalColor.white)

    def set_image(self, img: QImage | None, placeholder: str = "") -> None:
        if img is None:
            self._item.setPixmap(QPixmap())
            self._placeholder.setPlainText(placeholder)
            self._placeholder.setVisible(True)
            self.scene().setSceneRect(self._placeholder.boundingRect())
            return
        self._placeholder.setVisible(False)
        self._item.setPixmap(QPixmap.fromImage(img))
        self.scene().setSceneRect(self._item.boundingRect())

    def has_image(self) -> bool:
        return not self._item.pixmap().isNull()

    def wheelEvent(self, event):  # noqa: N802 (API de Qt)
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.zoom_requested.emit(1.15 if event.angleDelta().y() > 0 else 1 / 1.15)
            event.accept()
            return
        super().wheelEvent(event)


class ComparisonView(QWidget):
    """Original a la izquierda, reconstruido a la derecha: mismo zoom, mismo
    desplazamiento, misma página."""

    page_changed = Signal(int)

    def __init__(self):
        super().__init__()
        self.original: Path | None = None
        self.rebuilt: Path | None = None
        self.rebuilt_label = "reconstruido"
        self.page_count = 0
        self.zoom = 1.0
        self._syncing = False

        self.left = PageView("Arrastra un PDF escaneado a la ventana o usa «Abrir…»")
        self.right = PageView("Aún no hay reconstrucción")
        self.left_title = QLabel("Original")
        self.right_title = QLabel("Reconstruido")
        for lbl in (self.left_title, self.right_title):
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        split = QSplitter(Qt.Orientation.Horizontal)
        for title, view in ((self.left_title, self.left), (self.right_title, self.right)):
            box = QWidget()
            lay = QVBoxLayout(box)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.addWidget(title)
            lay.addWidget(view)
            split.addWidget(box)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 1)
        split.setChildrenCollapsible(False)
        self._split = split

        self.prev_btn = QPushButton("◀")
        self.next_btn = QPushButton("▶")
        self.page_spin = QSpinBox()
        self.page_spin.setMinimum(1)
        self.page_spin.setMaximum(1)
        self.page_total = QLabel("/ 0")
        self.zoom_out_btn = QPushButton("−")
        self.zoom_in_btn = QPushButton("+")
        self.fit_btn = QPushButton("Ajustar ancho")
        self.zoom_label = QLabel("100 %")

        nav = QHBoxLayout()
        nav.addWidget(QLabel("Página"))
        for w in (self.prev_btn, self.page_spin, self.page_total, self.next_btn):
            nav.addWidget(w)
        nav.addStretch(1)
        nav.addWidget(QLabel("Zoom (Ctrl+rueda)"))
        for w in (self.zoom_out_btn, self.zoom_label, self.zoom_in_btn, self.fit_btn):
            nav.addWidget(w)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addLayout(nav)
        root.addWidget(split, 1)

        self.prev_btn.clicked.connect(lambda: self.page_spin.setValue(self.page_spin.value() - 1))
        self.next_btn.clicked.connect(lambda: self.page_spin.setValue(self.page_spin.value() + 1))
        self.page_spin.valueChanged.connect(self._on_page)
        self.zoom_in_btn.clicked.connect(lambda: self.set_zoom(self.zoom * 1.25))
        self.zoom_out_btn.clicked.connect(lambda: self.set_zoom(self.zoom / 1.25))
        self.fit_btn.clicked.connect(self.fit_width)
        for v in (self.left, self.right):
            v.zoom_requested.connect(lambda f: self.set_zoom(self.zoom * f))
        for a, b in ((self.left, self.right), (self.right, self.left)):
            a.horizontalScrollBar().valueChanged.connect(lambda val, b=b: self._sync(b.horizontalScrollBar(), val))
            a.verticalScrollBar().valueChanged.connect(lambda val, b=b: self._sync(b.verticalScrollBar(), val))

        self._render_timer = QTimer(self)
        self._render_timer.setSingleShot(True)
        self._render_timer.setInterval(60)
        self._render_timer.timeout.connect(self.refresh)

    @property
    def page_index(self) -> int:
        return self.page_spin.value() - 1

    def _sync(self, other_bar, value: int) -> None:
        if self._syncing:
            return
        self._syncing = True
        other_bar.setValue(value)
        self._syncing = False

    def resizeEvent(self, event):  # noqa: N802 (API de Qt)
        super().resizeEvent(event)
        half = max(1, self._split.width() // 2)
        self._split.setSizes([half, half])

    def set_original(self, path: Path | None, page_count: int) -> None:
        self.original = path
        self.rebuilt = None
        self.page_count = page_count
        self.page_spin.blockSignals(True)
        self.page_spin.setMaximum(max(1, page_count))
        self.page_spin.setValue(1)
        self.page_spin.blockSignals(False)
        self.page_total.setText(f"/ {page_count}")
        self.fit_width()
        self._render_timer.stop()
        self.refresh()

    def set_rebuilt(self, path: Path | None, label: str = "reconstruido") -> None:
        self.rebuilt = path
        self.rebuilt_label = label
        self.right_title.setText(label.capitalize())
        self.refresh()

    def go_to(self, page_index: int) -> None:
        self.page_spin.setValue(page_index + 1)

    def _on_page(self, _value: int) -> None:
        self.refresh()
        self.page_changed.emit(self.page_index)

    def set_zoom(self, zoom: float) -> None:
        zoom = max(MIN_ZOOM, min(MAX_ZOOM, zoom))
        if abs(zoom - self.zoom) < 1e-3:
            return
        self.zoom = zoom
        self.zoom_label.setText(f"{zoom * 100:.0f} %")
        self._render_timer.start()

    def fit_width(self) -> None:
        if self.original is None:
            return
        try:
            with pymupdf.open(self.original) as doc:
                width_pt = doc[min(self.page_index, doc.page_count - 1)].rect.width
        except Exception:
            return
        avail = max(200, self.left.viewport().width() - 24)
        self.zoom = 0.0
        self.set_zoom(avail / max(1.0, width_pt))

    def refresh(self) -> None:
        dpr = self.devicePixelRatioF() or 1.0
        idx = self.page_index
        if self.original is not None:
            self.left.set_image(render_page(self.original, idx, self.zoom, dpr), "No se pudo renderizar")
        else:
            self.left.set_image(None, "Arrastra un PDF escaneado a la ventana o usa «Abrir…»")
        if self.rebuilt is not None:
            self.right.set_image(render_page(self.rebuilt, idx, self.zoom, dpr), "Página no disponible")
        else:
            self.right.set_image(None, "Aún no hay reconstrucción")
        self.prev_btn.setEnabled(idx > 0)
        self.next_btn.setEnabled(idx + 1 < self.page_count)
```

## Archivo: `bookrebuilder/gui/settings.py`

```python
"""Panel de ajustes de la GUI: construye el MISMO ``JobConfig`` que la CLI."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QLineEdit,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..core.config import FONT_AUTO_MODES, MODES, QUALITY_PRESETS, JobConfig, parse_page_range
from ..core.fonts import list_families
from ..core.ocr import engine_available

AUTO_FONT = "(automática por métrica)"
SAME_AS_BODY = "(como el cuerpo / automática)"

_ENGINES = ("auto", "tesseract", "rapidocr", "ocrmypdf")
_FONT_AUTO_LABELS = {
    "document": "una familia para todo el libro",
    "page": "por página si difiere claramente",
    "off": "desactivada (cadena por defecto)",
}
_LANGS = ("spa", "eng", "spa+eng", "fra", "deu", "ita", "por", "cat")


def _combo(items, current: str | None = None, editable: bool = False) -> QComboBox:
    box = QComboBox()
    box.setEditable(editable)
    for it in items:
        box.addItem(it)
    if current is not None:
        box.setCurrentText(current)
    return box


def _preset_spin(lo: float, hi: float, step: float, decimals: int = 1) -> QDoubleSpinBox:
    """Spin con valor especial «según modo» (= None en JobConfig)."""
    spin = QDoubleSpinBox()
    spin.setRange(lo - step, hi)
    spin.setSingleStep(step)
    spin.setDecimals(decimals)
    spin.setSpecialValueText("según modo")
    spin.setValue(lo - step)
    return spin


class SettingsPanel(QWidget):
    """Ajustes de idioma, motor, tipografía, modo, calidad, ilustraciones y umbrales."""

    def __init__(self):
        super().__init__()
        families = list_families()

        self.language = _combo(_LANGS, "spa", editable=True)
        engines = [e for e in _ENGINES if e == "auto" or engine_available(e)]
        self.engine = _combo(engines, "auto")
        self.reuse_layer = _combo(("auto", "always", "never"), "auto")
        self.ocr_dpi = QSpinBox()
        self.ocr_dpi.setRange(150, 600)
        self.ocr_dpi.setSingleStep(25)
        self.ocr_dpi.setValue(300)

        self.font = _combo([AUTO_FONT, *families], AUTO_FONT, editable=True)
        self.font_headings = _combo([SAME_AS_BODY, *families], SAME_AS_BODY, editable=True)
        self.font_auto = QComboBox()
        for key in FONT_AUTO_MODES:
            self.font_auto.addItem(_FONT_AUTO_LABELS[key], key)
        self.font_auto.setCurrentIndex(list(FONT_AUTO_MODES).index("document"))

        self.mode = _combo(list(MODES), "balanced")
        self.quality = _combo(list(QUALITY_PRESETS), "medium")
        self.placement = _combo(("line", "word", "block"), "line")
        self.pages = QLineEdit()
        self.pages.setPlaceholderText("todas (p. ej. 1-20,35)")
        self.keep_figures = QCheckBox("Conservar ilustraciones")
        self.keep_figures.setChecked(True)
        self.keep_dubious = QCheckBox("Conservar también regiones dudosas")
        self.keep_dubious.setTristate(True)
        self.keep_dubious.setCheckState(Qt.CheckState.PartiallyChecked)
        self.keep_dubious.setToolTip("Parcial = según el modo elegido")
        self.workers = QSpinBox()
        self.workers.setRange(0, 64)
        self.workers.setSpecialValueText(f"automático ({min(16, os.cpu_count() or 4)})")

        self.min_conf = _preset_spin(0, 100, 5)
        self.page_min_conf = _preset_spin(0, 100, 5)
        self.layer_quality = QDoubleSpinBox()
        self.layer_quality.setRange(0.0, 1.0)
        self.layer_quality.setSingleStep(0.05)
        self.layer_quality.setValue(0.80)

        ocr_box = QGroupBox("OCR")
        f = QFormLayout(ocr_box)
        f.addRow("Idioma", self.language)
        f.addRow("Motor", self.engine)
        f.addRow("Capa OCR existente", self.reuse_layer)
        f.addRow("DPI de OCR", self.ocr_dpi)
        f.addRow("Hilos", self.workers)

        font_box = QGroupBox("Tipografía")
        f = QFormLayout(font_box)
        f.addRow("Fuente del cuerpo", self.font)
        f.addRow("Fuente de títulos", self.font_headings)
        f.addRow("Elección por métrica", self.font_auto)

        rb_box = QGroupBox("Reconstrucción")
        f = QFormLayout(rb_box)
        f.addRow("Modo", self.mode)
        f.addRow("Calidad de imágenes", self.quality)
        f.addRow("Colocación", self.placement)
        f.addRow("Páginas", self.pages)
        f.addRow(self.keep_figures)
        f.addRow(self.keep_dubious)

        th_box = QGroupBox("Umbrales de calidad")
        f = QFormLayout(th_box)
        f.addRow("Confianza mínima por palabra", self.min_conf)
        f.addRow("Confianza media mínima por página", self.page_min_conf)
        f.addRow("Calidad mínima de capa OCR", self.layer_quality)

        lay = QVBoxLayout(self)
        for box in (ocr_box, font_box, rb_box, th_box):
            lay.addWidget(box)
        lay.addStretch(1)
        self.keep_figures.toggled.connect(self.keep_dubious.setEnabled)

    def to_config(self, input_path: Path, output_path: Path | None) -> JobConfig:
        """JobConfig equivalente a la línea de comandos; lanza ValueError si un
        campo no es válido (p. ej. el rango de páginas)."""
        font = self.font.currentText().strip()
        headings = self.font_headings.currentText().strip()
        pages_spec = self.pages.text().strip()
        keep_dubious = {
            Qt.CheckState.Checked: True,
            Qt.CheckState.Unchecked: False,
        }.get(self.keep_dubious.checkState())
        min_conf = self.min_conf.value()
        page_min = self.page_min_conf.value()
        return JobConfig(
            input_path=Path(input_path),
            output_path=Path(output_path) if output_path else None,
            language=self.language.currentText().strip() or "spa",
            engine=self.engine.currentText(),
            font=None if font in ("", AUTO_FONT) else font,
            font_headings=None if headings in ("", SAME_AS_BODY) else headings,
            font_auto=self.font_auto.currentData(),
            mode=self.mode.currentText(),
            quality=self.quality.currentText(),
            pages=parse_page_range(pages_spec) if pages_spec else None,
            ocr_dpi=self.ocr_dpi.value(),
            placement=self.placement.currentText(),
            keep_figures=self.keep_figures.isChecked(),
            keep_dubious_figures=keep_dubious,
            min_word_conf=None if min_conf < 0 else min_conf,
            page_min_conf=None if page_min < 0 else page_min,
            reuse_ocr_layer=self.reuse_layer.currentText(),
            ocr_layer_min_quality=self.layer_quality.value(),
            workers=self.workers.value(),
            overwrite=True,
        )
```

## Archivo: `bookrebuilder/gui/worker.py`

```python
"""Ejecución de ``run_job`` en un hilo de Qt, con señales de progreso y cancelación."""

from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Signal, Slot

from ..core.config import JobConfig
from ..core.pipeline import JobCancelled, run_job


class JobWorker(QObject):
    """Envuelve ``run_job``: las señales cruzan de hilo con conexión en cola, así
    la GUI nunca toca el motor desde el hilo de la interfaz ni al revés."""

    progress = Signal(str, int, int, str)
    finished = Signal(object)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, cfg: JobConfig, tag: str = "job"):
        super().__init__()
        self.cfg = cfg
        self.tag = tag
        self._cancel = threading.Event()

    def cancel(self) -> None:
        """Pide cancelar; el motor lo comprueba entre páginas."""
        self._cancel.set()

    @Slot()
    def run(self) -> None:
        try:
            report = run_job(self.cfg, progress_cb=self.progress.emit, cancel_event=self._cancel)
        except JobCancelled:
            self.cancelled.emit()
            return
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")
            return
        self.finished.emit(report)
```

## Archivo: `tests/verificar_salida.py`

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

MAX_DIF_PALABRAS = 0.15  # ±15% de palabras por página
MAX_ESTILOS_CUERPO = 20  # máx. palabras estilizadas fuera de títulos/headers/notas
MAX_BARRAS_CUERPO = 0  # cero barras negras fuera de la zona de notas
MIN_TOKENS_OK = 0.80  # 80% de tokens de la referencia presentes y en orden
Y_HEADER = 120  # pt: por encima = header
FRAC_PIE = 0.80  # y > 80% de la altura = zona de nota al pie (con su filete)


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
            print(f"FATAL: página {i + 1} cambia de tamaño ({pr.rect} -> {ps.rect})")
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
            problemas.append(f"palabras ±{dif * 100:.0f}%")
        if ok_tokens < MIN_TOKENS_OK:
            problemas.append(f"tokens {ok_tokens * 100:.0f}%")
        if len(est) > MAX_ESTILOS_CUERPO:
            problemas.append(f"estilos {len(est)}")
        if len(barras) > MAX_BARRAS_CUERPO:
            problemas.append(f"barras {len(barras)} en {barras}")
        fallos += len(problemas)
        print(
            f"{i + 1:>4} {len(tr):>7}/{len(ts):<7} {ok_tokens * 100:>8.0f}% {len(est):>8} {len(barras):>7} {pie:>4}  "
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
