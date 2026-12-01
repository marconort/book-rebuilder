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
bookrebuilder libro.pdf -o out.pdf --font "EB Garamond"
bookrebuilder libro.pdf -o out.pdf --mode conservative     # | balanced | aggressive
bookrebuilder libro.pdf -o out.pdf --quality high          # | low | medium | lossless
bookrebuilder libro.pdf -o out.pdf --pages 1-50
bookrebuilder libro.pdf -o out.pdf --ocr-dpi 220 -j 8     # más rápido (OCR a menor resolución)
bookrebuilder libro.pdf -o out.pdf --preview               # PNG original | reconstruido
bookrebuilder carpeta/ -o salidas/ --batch                  # ejecución por lotes
bookrebuilder libro.pdf -o out.pdf --config trabajo.toml   # configuración opcional
```

Códigos de salida: `0` correcto, `1` páginas fallidas, `2` error grave.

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
    ├── rebuild.py       # colocación geométrica línea a línea + figuras + fallback
    ├── quality.py       # umbrales de confianza; páginas conservadas como imagen
    └── pipeline.py      # orquestación, progreso, informe; nunca modifica el original
```

### Cómo se conserva la posición del texto

Cada línea reconocida se dibuja como texto real en su posición original
(`x` = inicio de línea, `y` = baseline estimada); el tamaño de fuente se
corrige para que el ancho de la línea coincida con el original. Las figuras se
re-embuten como recortes en su rectángulo original. Si la confianza OCR de una
página es insuficiente, la página se conserva como imagen y se marca para
revisión.

## Licencias

BookRebuilder es **MIT**. Parte de las ideas y código provienen de
[scan2pdf](https://github.com/chen3feng/scan2pdf) (MIT, ver `NOTICE`).
Las técnicas de [pdfclean](https://github.com/killerwolf/pdfclean) (sin
licencia) sirvieron de inspiración y fueron reimplementadas de forma
independiente.

## Desarrollo

```bash
pip install -e .[dev]
pytest
python examples/make_sample_scan.py ejemplo.pdf
bookrebuilder ejemplo.pdf -o ejemplo-reconstruido.pdf --preview
```
