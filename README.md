# BookRebuilder

> Instrucciones del proyecto para sesiones de código: ver [AGENTS.md](AGENTS.md).

Reconstrucción digital de libros escaneados: convierte un PDF cuyas páginas
son imágenes en un **PDF reconstruido** con texto vectorial real, conservando
dimensiones, número de páginas y la **geometría original** de cada línea,
bloque y columna. Todo el procesamiento es **local** (sin servicios externos).

> No es OCRmyPDF: no añade una capa de texto invisible sobre la imagen, sino
> que sustituye la imagen de las páginas de texto por tipografía digital
> colocada en las coordenadas originales detectadas por el OCR.

## Instalación (Linux)

```bash
sudo apt install tesseract-ocr tesseract-ocr-spa fontconfig   # motor OCR + fuentes del sistema
pip install .            # o: pip install .[rapidocr] para motor adicional opcional
```

## Uso (CLI)

```bash
bookrebuilder libro.pdf -o libro-reconstruido.pdf
bookrebuilder libro.pdf -o out.pdf --language spa
bookrebuilder libro.pdf -o out.pdf --font "EB Garamond"       # fija la familia (si no está, sustituta por métrica)
bookrebuilder libro.pdf -o out.pdf --font-auto page            # | document (defecto) | off
bookrebuilder libro.pdf -o out.pdf --font-candidates "Sabon,Minion Pro" --font-dir ~/fuentes
bookrebuilder libro.pdf -o out.pdf --mode conservative     # | balanced | aggressive
bookrebuilder libro.pdf -o out.pdf --quality high          # | low | medium | lossless
bookrebuilder libro.pdf -o out.pdf --pages 1-50
bookrebuilder libro.pdf -o out.pdf --ocr-dpi 220 -j 8     # más rápido (OCR a menor resolución)
bookrebuilder libro.pdf -o out.pdf --preview               # PNG original | reconstruido
bookrebuilder carpeta/ -o salidas/ --batch                  # ejecución por lotes
bookrebuilder libro.pdf -o out.pdf --config trabajo.toml   # configuración opcional
```

Códigos de salida: `0` correcto, `1` páginas fallidas, `2` error grave (o cancelado).

Junto a la salida se escribe `<salida>.informe.txt` con el informe, la
tipografía elegida (familia, puntuación y tamaño de cuerpo medido) y las notas
por página (`REVISAR` = revisar a mano).

## Interfaz gráfica

```bash
pip install '.[gui]'          # PySide6
bookrebuilder-gui [libro.pdf]
```

Arrastra un PDF a la ventana (o «Abrir…»). La GUI usa el mismo motor y el
mismo `JobConfig` que la CLI e incluye: información del original, todos los
ajustes (idioma, motor, fuentes, modo, calidad, ilustraciones, umbrales),
**comparación original | reconstruido con zoom y desplazamiento sincronizados**
(Ctrl+rueda, «Ajustar ancho», navegación por páginas), **«Probar página
actual»** (reconstruye solo la página visible en un temporal), progreso por
fase con tiempo restante, cancelación (no se escribe nada) e informe con tabla
por página (doble clic en una fila lleva a esa página en la comparación).

## Arquitectura

```
bookrebuilder/
├── cli.py               # CLI (argparse); comparte el motor con la GUI
└── core/                # motor único
    ├── config.py        # JobConfig, presets de modo/calidad, TOML
    ├── model.py         # dataclasses compartidas (palabras, líneas, bloques, informe)
    ├── pdf_analyzer.py  # Módulo 1: páginas, dimensiones, color, texto existente, vacías
    ├── renderer.py      # imagen embebida nativa o renderizado a DPI; conversión px↔pt
    ├── image_clean.py   # deskew, blanqueado de fondo, denoise, máscara de tinta
    ├── ocr/             # motores: tesseract (TSV, por defecto) y rapidocr (opcional)
    ├── layout.py        # palabras -> líneas -> bloques; orden de lectura; tamaños; negrita
    ├── figures.py       # detección de ilustraciones por tinta no reclamada por el OCR
    ├── fonts.py         # fontconfig + escaneo de directorios; cadena serif por defecto
    ├── fontmatch.py     # elección de familia y tamaño por métricas de tinta de los glifos
    ├── progress.py      # ETA suavizada compartida CLI/GUI
    ├── rebuild.py       # colocación geométrica línea a línea + figuras + fallback
    ├── quality.py       # umbrales de confianza; páginas conservadas como imagen
    └── pipeline.py      # orquestación, progreso, cancelación, informe; nunca modifica el original
gui/                     # PySide6: ventana, ajustes, comparación, hilo de trabajo
```

### Cómo se conserva la posición del texto

Cada línea reconocida se dibuja como texto real en su posición original
(`x` = inicio de línea, `y` = baseline estimada). La familia tipográfica se
elige comparando las cajas de tinta del OCR con las métricas de tinta reales de
las fuentes serif instaladas (para la fuente correcta, el tamaño que explica la
altura de cada palabra coincide con el que explica su anchura), y esa misma
medida da el tamaño de cuerpo: uno solo para todo el libro, sin ruido línea a
línea. Las líneas llenas se re-justifican palabra a palabra (con espacios
reales: el texto sigue siendo buscable). Las fuentes se embeben como
subconjunto. Las figuras se re-embuten como recortes en su rectángulo original.
Si la confianza OCR de una página es insuficiente, la página se conserva como
imagen y se marca para revisión.

## Licencias

BookRebuilder es **MIT**. Parte de las ideas y código provienen de
[scan2pdf](https://github.com/chen3feng/scan2pdf) (MIT, ver `NOTICE`).
Las técnicas de [pdfclean](https://github.com/killerwolf/pdfclean) (sin
licencia) sirvieron de inspiración y fueron reimplementadas de forma
independiente.

## Desarrollo

```bash
pip install -e .[dev,gui]
QT_QPA_PLATFORM=offscreen pytest
python examples/make_sample_scan.py ejemplo.pdf
bookrebuilder ejemplo.pdf -o ejemplo-reconstruido.pdf --preview
```
