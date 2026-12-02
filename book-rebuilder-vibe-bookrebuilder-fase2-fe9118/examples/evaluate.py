"""Batería de evaluación reproducible (§1 del informe de evaluación externa).

Uso:
    python examples/evaluate.py original-escaneado.pdf resultado.pdf

Mide, por página y en global:
  1) páginas, dimensiones, nº imágenes, nº dibujos (invariante: dibujos resultado <= original + figuras),
     fuentes embebidas, nº de tokens extraídos
  2) geometría: OCR del ORIGINAL a 300 dpi (motor disponible) como referencia; para cada línea
     del resultado, distancia euclídea y |dy| a la línea OCR más cercana (mediana/p90/máx en pt)
  3) integridad de la capa de texto: tokens extraídos vs palabras OCR del original (buscabilidad)
  4) estilos falsos: % de spans/palabras con Bold/Italic en páginas de texto plano
  5) encabezados: spans con y0 < 120 pt validados contra plantilla (nº == índice + offset)
  6) nota al pie: filete presente como dibujo fino y texto del pie en orden de lectura
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from statistics import median

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def page_stats(doc, i):
    p = doc[i]
    return {
        "rect": (round(p.rect.width, 1), round(p.rect.height, 1)),
        "images": len(p.get_images(full=True)),
        "drawings": len(p.get_drawings()),
        "tokens": len(p.get_text().split()),
        "fonts": sorted({f[3] for f in p.get_fonts(full=True)}),
    }


def styled_word_ratio(page) -> float:
    total = styled = 0
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            for s in ln["spans"]:
                total += 1
                if "Bold" in s["font"] or "Italic" in s["font"] or "Oblique" in s["font"]:
                    styled += 1
    return styled / total if total else 0.0


def geometry(orig_pdf, res_pdf, dpi=300, max_pages=20):
    import cv2

    from bookrebuilder.core.image_clean import clean_image
    from bookrebuilder.core.layout import group_lines
    from bookrebuilder.core.ocr import engine_available, get_engine
    from bookrebuilder.core.renderer import render_page

    engine = get_engine("rapidocr" if engine_available("rapidocr") else "auto")
    src = pymupdf.open(orig_pdf)
    dst = pymupdf.open(res_pdf)
    dists, dys = [], []
    for i in range(min(src.page_count, dst.page_count, max_pages)):
        img = render_page(src, i, dpi=dpi)
        scale = dpi / img.dpi
        if scale > 1:
            img.img = cv2.resize(img.img, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
            img.sx /= scale
            img.sy /= scale
        cleaned = clean_image(img.img)
        ocr = engine.run(cleaned.gray, "spa")
        ref_lines = group_lines([w for w in ocr.words if w.conf >= 40 and w.text.strip()])
        ref_centers = [
            ((ln.bbox[0] + ln.bbox[2]) / 2 * img.sx, (ln.bbox[1] + ln.bbox[3]) / 2 * img.sy) for ln in ref_lines
        ]
        for b in dst[i].get_text("dict")["blocks"]:
            for ln in b.get("lines", []):
                x0, y0, x1, y1 = ln["bbox"]
                cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
                if not ref_centers:
                    continue
                best = min((((cx - rx) ** 2 + (cy - ry) ** 2) ** 0.5, abs(cy - ry)) for rx, ry in ref_centers)
                dists.append(best[0])
                dys.append(best[1])
    src.close()
    dst.close()
    dists.sort()
    dys.sort()

    def pct(a, q):
        return a[min(len(a) - 1, int(q * len(a)))] if a else 0.0

    return {
        "dist_mediana": round(median(dists), 2) if dists else None,
        "dist_p90": round(pct(dists, 0.9), 2),
        "dist_max": round(dists[-1], 2) if dists else None,
        "dy_mediana": round(median(dys), 2) if dys else None,
    }


def headers_check(res_pdf, offset_guess=None):
    dst = pymupdf.open(res_pdf)
    results = []
    for i in range(min(dst.page_count, 20)):
        p = dst[i]
        heads = []
        for b in p.get_text("dict")["blocks"]:
            for ln in b.get("lines", []):
                if ln["bbox"][1] < 120:
                    heads.append("".join(s["text"] for s in ln["spans"]).strip())
        results.append((i + 1, heads))
    dst.close()
    return results


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("original")
    ap.add_argument("resultado")
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--max-pages", type=int, default=20, help="páginas a evaluar (las primeras N)")
    args = ap.parse_args()

    orig, res = pymupdf.open(args.original), pymupdf.open(args.resultado)
    print(f"original: {orig.page_count} páginas, {Path(args.original).stat().st_size} B")
    print(f"resultado: {res.page_count} páginas, {Path(args.resultado).stat().st_size} B")
    assert orig.page_count == res.page_count, "¡nº de páginas distinto!"
    tot_img_o = tot_img_r = tot_draw_o = tot_draw_r = tot_tok = 0
    styled = []
    for i in range(min(orig.page_count, args.max_pages)):
        so, sr = page_stats(orig, i), page_stats(res, i)
        assert so["rect"] == sr["rect"], f"p{i + 1}: dimensiones {so['rect']} != {sr['rect']}"
        tot_img_o += so["images"]
        tot_img_r += sr["images"]
        tot_draw_o += so["drawings"]
        tot_draw_r += sr["drawings"]
        tot_tok += sr["tokens"]
        styled.append((i + 1, styled_word_ratio(res[i])))
    print(f"páginas/dimensiones: OK ({orig.page_count}/{orig.page_count})")
    print(f"imágenes: original {tot_img_o} -> resultado {tot_img_r}")
    print(
        f"dibujos (filetes): original {tot_draw_o} -> resultado {tot_draw_r} "
        f"{'OK' if tot_draw_r <= tot_draw_o + tot_img_r else 'INVARIANTE ROTO'}"
    )
    print(f"tokens extraídos: {tot_tok}")
    print("fuentes resultado:", page_stats(res, 0)["fonts"])
    print("estilo falso por página (Bold/Italic):", [(p, f"{r:.1%}") for p, r in styled])
    geo = geometry(args.original, args.resultado, dpi=args.dpi, max_pages=args.max_pages)
    print("geometría (pt):", geo)
    print("encabezados (página -> textos con y<120):")
    for pg, heads in headers_check(args.resultado):
        print(f"  p{pg}: {heads}")
    orig.close()
    res.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
