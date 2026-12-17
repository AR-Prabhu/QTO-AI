"""Builds two 'AutoCAD SHX (ROMANS)'-style test PDFs from the clean Rev 00 test drawing:

1. TEST_SHX_geometry.pdf  - every text converted to thin stroked vector paths (no PDF text at all),
                            which is how AutoCAD plots SHX fonts such as ROMANS when PDFSHX = 0.
2. TEST_SHX_comments.pdf  - same geometry, plus each text stored as an invisible PDF comment,
                            which is what AutoCAD does when PDFSHX = 1.

Single-stroke ROMANS glyphs are approximated by thin outlines of a sans font (ROMANS.shx itself is an
Autodesk file and is not redistributed). Acceptance must still be done on real project drawings.
"""
import os
import pymupdf
from matplotlib.textpath import TextPath
from matplotlib.font_manager import FontProperties

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "TEST_866-PR-009C_foundation.pdf")
FP = FontProperties(family="DejaVu Sans")


def stroke_text(page, text, bbox, size):
    tp = TextPath((0, 0), text, size=size, prop=FP)
    x0, y0, x1, y1 = bbox
    base = y1 - size * 0.22
    shape = page.new_shape()
    for poly in tp.to_polygons():
        if len(poly) < 2:
            continue
        pts = [pymupdf.Point(x0 + px, base - py) for px, py in poly]
        shape.draw_polyline(pts + [pts[0]])
    # glyphs as filled vector paths (even-odd) - no text objects, like a plotted SHX font
    shape.finish(color=(0, 0, 0), fill=(0, 0, 0), width=0.05, even_odd=True, closePath=True)
    shape.commit()


def build(out, with_comments):
    doc = pymupdf.open(SRC)
    page = doc[0]
    spans = []
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            for sp in ln["spans"]:
                if sp["text"].strip():
                    spans.append((sp["text"], sp["bbox"], sp["size"]))
    for t, bb, sz in spans:
        page.add_redact_annot(pymupdf.Rect(bb))
    page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE)
    for t, bb, sz in spans:
        stroke_text(page, t, bb, sz)
        if with_comments:
            a = page.add_text_annot(pymupdf.Rect(bb).tl, t)
            a.set_info(title="AutoCAD SHX Text", content=t)
            a.set_rect(pymupdf.Rect(bb)); a.set_flags(pymupdf.PDF_ANNOT_IS_HIDDEN); a.update()
    doc.save(out)


if __name__ == "__main__":
    build(os.path.join(HERE, "TEST_SHX_geometry.pdf"), False)
    build(os.path.join(HERE, "TEST_SHX_comments.pdf"), True)
    for f in ("TEST_SHX_geometry.pdf", "TEST_SHX_comments.pdf"):
        p = pymupdf.open(os.path.join(HERE, f))[0]
        print(f, "text spans:", len(p.get_text("words")), "annots:", len(list(p.annots())), "paths:", len(p.get_drawings()))
