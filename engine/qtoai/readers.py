"""Drawing readers -> one neutral 'Sheet' (text spans + closed rectangles) per page.

PDF  : PyMuPDF vector text + vector paths (exact coordinates).
       AutoCAD SHX fonts (ROMANS etc.) are usually plotted as line strokes, not text. Order of attempts:
         1. real PDF text (checked for garbling - Type3 SHX fonts often have no Unicode map)
         2. AutoCAD PDFSHX comments (hidden annotations that carry the SHX text)
         3. OCR of the rendered page (Tesseract via PyMuPDF), lower confidence
       Every span keeps its origin so confidence can be scored downstream.
DXF  : ezdxf TEXT / MTEXT / closed LWPOLYLINE (Y flipped so all readers share 'y down').
DWG  : NOT read directly. Converted to DXF first through ODA File Converter (free download, proprietary
       licence) if it is installed on the server; otherwise a clear error is raised.
Scanned PDF : no vector text -> flagged 'OCR_REQUIRED' (OCR adapter is a later phase).
"""
from __future__ import annotations
import os, re, shutil, subprocess, tempfile
from dataclasses import dataclass, field
from typing import List


@dataclass
class Span:
    text: str
    x0: float; y0: float; x1: float; y1: float
    page: int = 0
    size: float = 0.0
    origin: str = "PDF_TEXT"     # PDF_TEXT / SHX_COMMENT / OCR / DXF_TEXT
    raw: str = ""                # original OCR text when normalised (e.g. 'Fl' -> 'F1')

    @property
    def cx(self): return (self.x0 + self.x1) / 2
    @property
    def cy(self): return (self.y0 + self.y1) / 2
    @property
    def bbox(self): return [round(self.x0, 2), round(self.y0, 2), round(self.x1, 2), round(self.y1, 2)]


@dataclass
class Rect:
    x0: float; y0: float; x1: float; y1: float
    page: int = 0
    @property
    def w(self): return self.x1 - self.x0
    @property
    def h(self): return self.y1 - self.y0
    def contains(self, x, y, tol=0.5):
        return self.x0 - tol <= x <= self.x1 + tol and self.y0 - tol <= y <= self.y1 + tol
    @property
    def bbox(self): return [round(self.x0, 2), round(self.y0, 2), round(self.x1, 2), round(self.y1, 2)]


@dataclass
class Sheet:
    source: str
    kind: str                    # PDF / DXF
    page: int
    width: float
    height: float
    spans: List[Span] = field(default_factory=list)
    rects: List[Rect] = field(default_factory=list)
    lines: List[tuple] = field(default_factory=list)     # axis-aligned segments (x0, y0, x1, y1), length > 8 units
    unit_note: str = ""          # PDF: points on paper ; DXF: model units
    needs_ocr: bool = False
    text_mode: str = "PDF_TEXT"  # PDF_TEXT / SHX_COMMENT / OCR / NONE
    fonts: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)


def _tessdata():
    import glob
    for c in [os.environ.get("TESSDATA_PREFIX", ""), *glob.glob("/usr/share/tesseract-ocr/*/tessdata"), "/usr/local/share/tessdata",
              r"C:\Program Files\Tesseract-OCR\tessdata"]:
        if c and os.path.exists(os.path.join(c, "eng.traineddata")):
            return c
    return None


def _garbled(spans: List["Span"]) -> bool:
    """Type3 SHX fonts without a Unicode map come out as private-use / control characters."""
    txt = "".join(s.text for s in spans)
    if not txt:
        return False
    bad = sum(1 for ch in txt if not (32 <= ord(ch) < 127 or ch in "°±Øø²³×"))
    return bad / len(txt) > 0.2


def _dict_spans(page, pno, origin, textpage=None) -> List[Span]:
    out = []
    d = page.get_text("dict", textpage=textpage) if textpage else page.get_text("dict")
    for b in d["blocks"]:
        for ln in b.get("lines", []):
            for sp in ln["spans"]:
                t = sp["text"].strip()
                if t:
                    x0, y0, x1, y1 = sp["bbox"]
                    out.append(Span(t, x0, y0, x1, y1, pno, sp["size"], origin))
    return out


MARK_OCR = re.compile(r"^([A-Z]{1,3}-?)([0-9lI|iO]{1,3})([A-Z]?)$")


def _norm_ocr(t: str) -> str:
    """Only for OCR text: fix the classic l/I/| -> 1 and O -> 0 confusions inside mark-like tokens and numbers."""
    m = MARK_OCR.match(t)
    if m and any(c.isdigit() for c in m.group(2)) or (m and m.group(2) in ("l", "I", "|", "i")):
        return m.group(1) + m.group(2).translate(str.maketrans("lI|iO", "1111" + "0")) + m.group(3)
    if re.fullmatch(r"[+-]?[0-9O.,]+", t) and any(c.isdigit() for c in t):
        return t.replace("O", "0")
    return t


def _glyph_layer(page):
    """Redraw only glyph-sized vector paths (plotted SHX text) on a blank page: grids, outlines and
    dimension lines are left out, so they cannot cut through the letters during OCR."""
    import pymupdf
    doc = pymupdf.open(); np_ = doc.new_page(width=page.rect.width, height=page.rect.height)
    sh = np_.new_shape(); n = 0
    for d in page.get_drawings():
        r, items = d["rect"], d["items"]
        if any(it[0] == "re" for it in items) or not (1.5 < r.height < 16 and r.width > 1 and len(items) >= 3):
            continue
        for it in items:
            if it[0] == "l": sh.draw_line(it[1], it[2])
            elif it[0] == "c": sh.draw_bezier(it[1], it[2], it[3], it[4])
            elif it[0] == "qu": sh.draw_quad(it[1])
        sh.finish(color=(0, 0, 0), fill=(0, 0, 0) if d.get("fill") else None, even_odd=d.get("even_odd", False), width=d.get("width") or 0.3)
        n += 1
    sh.commit()
    return doc, np_, n


def _ocr_spans(page, pno, dpi=400) -> List[Span]:
    import pymupdf, pytesseract
    from PIL import Image
    import io
    doc, gp, n = _glyph_layer(page)
    src = gp if n >= 20 else page            # fall back to the full page for raster scans
    pix = src.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
    img = Image.open(io.BytesIO(pix.tobytes("png")))
    td = _tessdata()
    cfg = "--psm 11 --oem 1" + (f' --tessdata-dir "{td}"' if td else "")
    d = pytesseract.image_to_data(img, config=cfg, output_type=pytesseract.Output.DICT)
    k = 72.0 / dpi
    words = [(d["block_num"][i], d["par_num"][i], d["line_num"][i], d["left"][i] * k, d["top"][i] * k,
              (d["left"][i] + d["width"][i]) * k, (d["top"][i] + d["height"][i]) * k, d["text"][i].strip(), float(d["conf"][i]))
             for i in range(len(d["text"])) if d["text"][i].strip()]
    words.sort(key=lambda w: (w[0], w[1], w[2], w[3]))
    spans: List[Span] = []
    cur = None
    for w in words:   # merge words of one line into phrases unless separated by a wide gap (table columns)
        key, x0, y0, x1, y1, t = (w[0], w[1], w[2]), w[3], w[4], w[5], w[6], w[7]
        if cur and cur[0] == key and x0 - cur[3] < 0.9 * max(y1 - y0, cur[4] - cur[2]):
            cur = [key, cur[1], min(cur[2], y0), x1, max(cur[4], y1), cur[5] + " " + t]
        else:
            if cur: spans.append(cur)
            cur = [key, x0, y0, x1, y1, t]
    if cur: spans.append(cur)
    out = []
    for _, x0, y0, x1, y1, t in spans:
        nt = " ".join(_norm_ocr(tok) for tok in t.split(" "))
        out.append(Span(nt, x0, y0, x1, y1, pno, y1 - y0, "OCR", t if nt != t else ""))
    return out


def read_pdf(path: str, ocr: bool = True) -> List[Sheet]:
    import pymupdf
    doc = pymupdf.open(path)
    sheets = []
    for pno, page in enumerate(doc):
        sh = Sheet(path, "PDF", pno, page.rect.width, page.rect.height, unit_note="pt")
        sh.fonts = sorted({f[3] for f in page.get_fonts()})
        if any("ROMAN" in f.upper() or "SHX" in f.upper() for f in sh.fonts):
            sh.notes.append("SHX/ROMANS font detected: " + ", ".join(sh.fonts))
        spans = _dict_spans(page, pno, "PDF_TEXT")
        if spans and _garbled(spans):
            sh.notes.append("PDF text is garbled (SHX Type3 font without Unicode map) - ignored")
            spans = []
        if len(spans) < 5:   # try AutoCAD PDFSHX comments
            com = []
            for a in page.annots() or []:
                c = (a.info.get("content") or "").strip()
                if c:
                    r = a.rect
                    for i, line in enumerate(c.splitlines()):
                        if line.strip():
                            hgt = r.height / max(1, len(c.splitlines()))
                            com.append(Span(line.strip(), r.x0, r.y0 + i * hgt, r.x1, r.y0 + (i + 1) * hgt, pno, hgt, "SHX_COMMENT"))
            if len(com) >= 5:
                spans, sh.text_mode = com, "SHX_COMMENT"
                sh.notes.append(f"Text taken from {len(com)} AutoCAD SHX comments (PDFSHX)")
        if len(spans) < 5 and ocr:
            try:
                spans, sh.text_mode = _ocr_spans(page, pno), "OCR"
                fixed = sum(1 for s_ in spans if s_.raw)
                sh.notes.append(f"No usable PDF text - OCR (glyph layer, 400 dpi) produced {len(spans)} text items, "
                                f"{fixed} normalised (l/I->1, O->0); confidence lowered")
            except Exception as ex:   # no Tesseract on this machine
                sh.notes.append(f"No usable PDF text and OCR unavailable ({type(ex).__name__}) - nothing extracted")
        sh.spans = spans
        if not spans:
            sh.text_mode = "NONE"
        for d in page.get_drawings():
            for it in d["items"]:
                if it[0] == "re":
                    r = it[1]
                    sh.rects.append(Rect(r.x0, r.y0, r.x1, r.y1, pno))
                elif it[0] == "l":
                    a, b = it[1], it[2]
                    if (abs(a.y - b.y) < 0.3 and abs(a.x - b.x) > 8) or (abs(a.x - b.x) < 0.3 and abs(a.y - b.y) > 8):
                        sh.lines.append((min(a.x, b.x), min(a.y, b.y), max(a.x, b.x), max(a.y, b.y)))
        sh.needs_ocr = len(sh.spans) < 5
        sheets.append(sh)
    return sheets


def read_dxf(path: str) -> List[Sheet]:
    import ezdxf
    doc = ezdxf.readfile(path)
    msp = doc.modelspace()
    spans, rects = [], []
    for e in msp:
        tp = e.dxftype()
        if tp in ("TEXT", "MTEXT"):
            txt = e.plain_text() if tp == "MTEXT" else e.dxf.text
            h = e.dxf.char_height if tp == "MTEXT" else e.dxf.height
            x, y = e.dxf.insert.x, e.dxf.insert.y
            for i, line in enumerate(str(txt).split("\n")):
                line = line.strip()
                if line:
                    yy = -(y - i * h * 1.4)
                    spans.append(Span(line, x, yy - h, x + 0.8 * h * len(line), yy, 0, h, "DXF_TEXT"))
        elif tp == "LWPOLYLINE" and e.closed:
            pts = [(p[0], -p[1]) for p in e.get_points()]
            if len(pts) == 4:
                xs, ys = [p[0] for p in pts], [p[1] for p in pts]
                rects.append(Rect(min(xs), min(ys), max(xs), max(ys), 0))
    allx = [s.x0 for s in spans] + [r.x0 for r in rects] + [s.x1 for s in spans] + [r.x1 for r in rects]
    ally = [s.y0 for s in spans] + [r.y0 for r in rects] + [s.y1 for s in spans] + [r.y1 for r in rects]
    sh = Sheet(path, "DXF", 0, max(allx) - min(allx) if allx else 0, max(ally) - min(ally) if ally else 0, spans, rects, "model units")
    return [sh]


def read_dwg(path: str) -> List[Sheet]:
    conv = shutil.which("ODAFileConverter")
    if not conv:
        raise RuntimeError("Native DWG needs ODA File Converter (or a licensed ODA/Autodesk SDK) on the server. "
                           "Install it, or export DXF/PDF from AutoCAD. The engine does not guess DWG content.")
    out = tempfile.mkdtemp()
    src = os.path.dirname(os.path.abspath(path))
    subprocess.run([conv, src, out, "ACAD2018", "DXF", "0", "1", os.path.basename(path)], check=True, timeout=600)
    dxf = os.path.join(out, os.path.splitext(os.path.basename(path))[0] + ".dxf")
    return read_dxf(dxf)


def read_any(path: str) -> List[Sheet]:
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        return read_pdf(path)
    if ext == ".dxf":
        return read_dxf(path)
    if ext == ".dwg":
        return read_dwg(path)
    raise ValueError(f"Unsupported drawing type: {ext}")
