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
