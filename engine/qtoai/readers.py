"""Drawing readers -> one neutral 'Sheet' (text spans + closed rectangles) per page.

PDF  : PyMuPDF vector text + vector paths (exact coordinates, no OCR needed).
DXF  : ezdxf TEXT / MTEXT / closed LWPOLYLINE (Y flipped so all readers share 'y down').
DWG  : NOT read directly. Converted to DXF first through ODA File Converter (free download, proprietary
       licence) if it is installed on the server; otherwise a clear error is raised.
Scanned PDF : no vector text -> flagged 'OCR_REQUIRED' (OCR adapter is a later phase).
"""
from __future__ import annotations
import os, shutil, subprocess, tempfile
from dataclasses import dataclass, field
from typing import List


@dataclass
class Span:
    text: str
    x0: float; y0: float; x1: float; y1: float
    page: int = 0
    size: float = 0.0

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
    unit_note: str = ""          # PDF: points on paper ; DXF: model units
    needs_ocr: bool = False


def read_pdf(path: str) -> List[Sheet]:
    import pymupdf
    doc = pymupdf.open(path)
    sheets = []
    for pno, page in enumerate(doc):
        sh = Sheet(path, "PDF", pno, page.rect.width, page.rect.height, unit_note="pt")
        for b in page.get_text("dict")["blocks"]:
            for ln in b.get("lines", []):
                for sp in ln["spans"]:
                    t = sp["text"].strip()
                    if t:
                        x0, y0, x1, y1 = sp["bbox"]
                        sh.spans.append(Span(t, x0, y0, x1, y1, pno, sp["size"]))
        for d in page.get_drawings():
            for it in d["items"]:
                if it[0] == "re":
                    r = it[1]
                    sh.rects.append(Rect(r.x0, r.y0, r.x1, r.y1, pno))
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
                    spans.append(Span(line, x, yy - h, x + 0.8 * h * len(line), yy, 0, h))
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
