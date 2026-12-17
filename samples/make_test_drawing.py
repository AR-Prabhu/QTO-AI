"""Generates a SYNTHETIC foundation drawing (vector PDF + DXF) for pipeline testing.

It reproduces structure 866-PR-009C from the user's workbook sample (F1 x6 3.0x3.0x0.5,
F2 x3 3.0x2.0x0.5, pedestals P1 600 sq / P2 650 sq, NGL 99.500, lean 75 thk) at scale 1:100.
It is clearly stamped as a test drawing. Real project drawings must be used for acceptance tests.
"""
import sys, os
from reportlab.lib.pagesizes import A3, landscape
from reportlab.pdfgen import canvas
import ezdxf

OUT = os.path.dirname(os.path.abspath(__file__))
PT_PER_M = 1000 / 100 / 0.352778   # 1 m at 1:100 in PDF points (=28.35 pt)

TB = {"DRAWING NO.": "YB-176148", "REV.": "00", "TITLE": "FOUNDATION PLAN AND SCHEDULE - PIPE RACK",
      "STRUCTURE": "866-PR-009C", "SCALE": "1:100", "PROJECT": "JAFURAH GAS PLANT (TEST)"}
SCHED = [  # mark, type, L, W, D (mm), BOF, TOC
    ("F1", "ISOLATED FOOTING", 3000, 3000, 500, "97.500", "98.000"),
    ("F2", "ISOLATED FOOTING", 3000, 2000, 500, "97.500", "98.000"),
    ("P1", "PEDESTAL", 600, 600, "-", "TOF", "100.150"),
    ("P2", "PEDESTAL", 650, 650, "-", "TOF", "100.150"),
]
DIMS = {r[0]: (r[2] / 1000, r[3] / 1000) for r in SCHED}
# grid layout: rows A,B = F1, row C = F2 ; pedestal per footing
LAYOUT = [("A", 1, "F1", "P1"), ("A", 2, "F1", "P2"), ("A", 3, "F1", "P2"),
          ("B", 1, "F1", "P1"), ("B", 2, "F1", "P2"), ("B", 3, "F1", "P2"),
          ("C", 1, "F2", "P1"), ("C", 2, "F2", "P2"), ("C", 3, "F2", "P2")]
PLAN_DIMS = {}
SECT_OF = {"F1": "A", "F2": "B", "F3": "C"}
SECTION_LEVELS = {}   # per-section overrides (QA conflict test)
GX = {1: 0.0, 2: 6.0, 3: 12.0}      # m
GY = {"A": 0.0, "B": 6.0, "C": 12.0}


def pdf(path):
    W, H = landscape(A3)
    c = canvas.Canvas(path, pagesize=(W, H))
    c.setLineWidth(1.2); c.rect(20, 20, W - 40, H - 40)
    ox, oy = 110, H - 120                     # plan origin (grid 1/A) ; y downwards in sheet terms
    X = lambda m: ox + m * PT_PER_M
    Y = lambda m: oy - m * PT_PER_M
    c.setFont("Helvetica-Bold", 12); c.drawString(ox - 40, H - 60, "FOUNDATION PLAN")
    c.setFont("Helvetica", 7); c.drawString(ox - 40, H - 72, "SCALE 1:100")
    # grids
    c.setDash(6, 3); c.setLineWidth(0.3)
    for n, gx in GX.items():
        c.line(X(gx), Y(-2), X(gx), Y(14)); c.circle(X(gx), Y(-2.6), 9, stroke=1, fill=0)
    for a, gy in GY.items():
        c.line(X(-2), Y(gy), X(14), Y(gy)); c.circle(X(-2.6), Y(gy), 9, stroke=1, fill=0)
    c.setDash()
    c.setFont("Helvetica-Bold", 8)
    for n, gx in GX.items(): c.drawCentredString(X(gx), Y(-2.6) - 3, str(n))
    for a, gy in GY.items(): c.drawCentredString(X(-2.6), Y(gy) - 3, a)
    # footings + pedestals
    for row, col, fm, pm in LAYOUT:
        cx, cy = GX[col], GY[row]
        L, B = PLAN_DIMS.get(fm, DIMS[fm]); l, b = DIMS[pm]
        c.setLineWidth(0.8); c.rect(X(cx - L / 2), Y(cy + B / 2), L * PT_PER_M, B * PT_PER_M)
        c.setLineWidth(0.6); c.rect(X(cx - l / 2), Y(cy + b / 2), l * PT_PER_M, b * PT_PER_M)
        c.setFont("Helvetica-Bold", 8); c.drawCentredString(X(cx), Y(cy - B / 2 + 0.45), fm)
        c.setFont("Helvetica", 6.5); c.drawCentredString(X(cx), Y(cy + b / 2 + 0.35), pm)
    # dimension strings (one per footing type, for humans)
    c.setFont("Helvetica", 6)
    c.drawCentredString(X(0), Y(12 - 1.4), "3000 x 2000")
    # schedule table
    tx, ty = 690, H - 90
    cols = [("MARK", 40), ("TYPE", 110), ("L (mm)", 45), ("W (mm)", 45), ("D (mm)", 45), ("BOF EL.", 50), ("TOC EL.", 50), ("SEC.", 30)]
    c.setFont("Helvetica-Bold", 10); c.drawString(tx, ty + 14, "FOUNDATION SCHEDULE")
    rh = 16; x = tx
    c.setLineWidth(0.5)
    tw = sum(w for _, w in cols)
    for i in range(len(SCHED) + 2): c.line(tx, ty - i * rh, tx + tw, ty - i * rh)
    for _, w in cols + [("", 0)]:
        c.line(x, ty, x, ty - (len(SCHED) + 1) * rh); x += w
    x = tx; c.setFont("Helvetica-Bold", 7)
    for name, w in cols: c.drawCentredString(x + w / 2, ty - 11, name); x += w
    c.setFont("Helvetica", 7)
    for i, r in enumerate(SCHED):
        x = tx
        for (name, w), v in zip(cols, tuple(r) + (SECT_OF.get(r[0], "-"),)):
            c.drawCentredString(x + w / 2, ty - (i + 2) * rh + 5, str(v)); x += w
    c.setFont("Helvetica", 6.5)
    c.drawString(tx, ty - (len(SCHED) + 2) * rh - 4, "TOF = TOP OF FOOTING")
    # one section per footing type (plan-to-section evidence)
    sx, sy = 700, H - 330
    rows = {r[0]: r for r in SCHED}
    peds = [r for r in SCHED if r[1] == "PEDESTAL"]
    for k, (fm, sid) in enumerate(sorted((m, v) for m, v in SECT_OF.items() if m in rows and v != "-")):
        x0 = sx + k * 140
        lv = {"BOF": rows[fm][5], "TOF": rows[fm][6], "TOP": peds[0][6] if peds else "", "NGL": "99.500"}
        lv.update(SECTION_LEVELS.get(sid, {}))
        c.setFont("Helvetica-Bold", 9); c.drawString(x0, sy + 40, f"SECTION {sid}-{sid}")
        c.setLineWidth(0.8); c.rect(x0 + 10, sy - 60, 60, 12); c.rect(x0 + 32, sy - 48, 16, 62)
        c.setDash(4, 2); c.line(x0, sy - 10, x0 + 125, sy - 10); c.setDash()
        c.setFont("Helvetica", 6)
        c.drawString(x0 + 12, sy - 57, fm); c.drawString(x0 + 34, sy - 30, "PED")
        c.drawString(x0 + 75, sy + 14, f"TOP EL +{lv['TOP']}")
        c.drawString(x0 + 75, sy - 8, f"NGL EL +{lv['NGL']}")
        c.drawString(x0 + 75, sy - 47, f"TOF EL +{lv['TOF']}")
        c.drawString(x0 + 75, sy - 60, f"BOF EL +{lv['BOF']}")
    c.setFont("Helvetica-Bold", 9); c.drawString(sx, sy - 100, "NOTES")
    c.setFont("Helvetica", 7)
    for i, t in enumerate(["1. ALL DIMENSIONS IN MM, LEVELS IN M.", "2. LEAN CONCRETE 75 THK UNDER ALL FOOTINGS, 100 PROJECTION.",
                           "3. CONCRETE GRADE C30 FOR ALL FOUNDATIONS AND PEDESTALS.", "4. BITUMEN COATING ON ALL BURIED SURFACES."]):
        c.drawString(sx, sy - 112 - i * 10, t)
    # title block
    bx, by, bw = W - 400, 30, 370
    c.setLineWidth(0.8); c.rect(bx, by, bw, 110)
    c.setFont("Helvetica-Bold", 8); c.setFillColorRGB(0.8, 0, 0)
    c.drawString(bx + 8, by + 96, "SYNTHETIC TEST DRAWING - NOT FOR CONSTRUCTION")
    c.setFillColorRGB(0, 0, 0)
    for i, (k, v) in enumerate(TB.items()):
        yy = by + 80 - i * 13
        c.setFont("Helvetica", 6.5); c.drawString(bx + 8, yy, k)
        c.setFont("Helvetica-Bold", 8); c.drawString(bx + 80, yy, v)
    c.showPage(); c.save()


def dxf(path):
    doc = ezdxf.new("R2010"); msp = doc.modelspace()
    mm = 1000.0   # drawing units = mm
    def t(s, x, y, h=250): msp.add_text(s, dxfattribs={"height": h}).set_placement((x, y))
    for row, col, fm, pm in LAYOUT:
        cx, cy = GX[col] * mm, -GY[row] * mm
        L, B = DIMS[fm]; l, b = DIMS[pm]
        msp.add_lwpolyline([(cx - L * mm / 2, cy - B * mm / 2), (cx + L * mm / 2, cy - B * mm / 2), (cx + L * mm / 2, cy + B * mm / 2), (cx - L * mm / 2, cy + B * mm / 2)], close=True)
        msp.add_lwpolyline([(cx - l * mm / 2, cy - b * mm / 2), (cx + l * mm / 2, cy - b * mm / 2), (cx + l * mm / 2, cy + b * mm / 2), (cx - l * mm / 2, cy + b * mm / 2)], close=True)
        t(fm, cx - 150, cy + B * mm / 2 - 600); t(pm, cx - 150, cy - b * mm / 2 - 500, 180)
    tx, ty = 20000, 0
    heads = ["MARK", "TYPE", "L (mm)", "W (mm)", "D (mm)", "BOF EL.", "TOC EL."]
    xs = [tx + i * 2500 for i in range(len(heads))]
    t("FOUNDATION SCHEDULE", tx, ty + 600, 350)
    for x, h_ in zip(xs, heads): t(h_, x, ty)
    for i, r in enumerate(SCHED):
        for x, v in zip(xs, r): t(str(v), x, ty - (i + 1) * 500)
    t("NGL EL +99.500", 20000, -5000); t("LEAN CONCRETE 75 THK UNDER ALL FOOTINGS", 20000, -6000)
    for i, (k, v) in enumerate(TB.items()):
        t(k, 30000, -10000 - i * 500, 200); t(v, 33000, -10000 - i * 500, 200)
    doc.saveas(path)


def rev01():
    """Revision 01 for the Revision Delta demo: F2 enlarged, F1 deeper, new row D with 3 x F3."""
    global SCHED, DIMS, LAYOUT, GY, TB
    TB = dict(TB, **{"REV.": "01"})
    SCHED = [("F1", "ISOLATED FOOTING", 3000, 3000, 600, "97.400", "98.000"),
             ("F2", "ISOLATED FOOTING", 3200, 2200, 500, "97.500", "98.000"),
             ("F3", "ISOLATED FOOTING", 2500, 2500, 500, "97.500", "98.000")] + SCHED[2:]
    DIMS = {r[0]: (r[2] / 1000, r[3] / 1000) for r in SCHED}
    GY = dict(GY, D=17.0)
    LAYOUT = LAYOUT + [("D", 1, "F3", "P1"), ("D", 2, "F3", "P1"), ("D", 3, "F3", "P1")]


def issues_variant():
    """Deliberately faulty sheet for QA tests: F2 outline drawn 2.5x2.0 (schedule 3.0x2.0),
    P2 width blank in schedule, extra mark F4 on plan not in schedule, no NGL note."""
    global SCHED, PLAN_DIMS, LAYOUT, TB, SECTION_LEVELS
    TB = dict(TB, **{"REV.": "QA"})
    SECTION_LEVELS = {"B": {"BOF": "97.600"}}   # section B-B disagrees with schedule BOF 97.500
    SCHED = [SCHED[0], SCHED[1], SCHED[2], ("P2", "PEDESTAL", 650, "", "-", "TOF", "100.150")]
    PLAN_DIMS = {"F2": (2.5, 2.0)}


import copy
_BASE = copy.deepcopy({k: globals()[k] for k in ("SCHED", "DIMS", "LAYOUT", "GY", "TB", "PLAN_DIMS", "SECT_OF", "SECTION_LEVELS")})


def reset():
    globals().update(copy.deepcopy(_BASE))


def faulty_sheet(path):
    reset(); issues_variant(); pdf(path)
    import pymupdf
    d = pymupdf.open(path); pg = d[0]
    pg.insert_text((330, 600), "F4", fontsize=8)          # stray mark not in schedule
    for r in pg.search_for("NGL EL +99.500"):              # remove the NGL note
        pg.add_redact_annot(r)
    pg.apply_redactions()
    d.save(path, incremental=True, encryption=0); d.close()


def other_drawing():
    """A second drawing that reuses mark F1 with a DIFFERENT size - must never borrow YB-176148's F1."""
    global SCHED, DIMS, LAYOUT, TB, SECT_OF
    TB = dict(TB, **{"DRAWING NO.": "YB-176149", "STRUCTURE": "866-PR-009D", "TITLE": "FOUNDATION PLAN AND SCHEDULE - PIPE RACK 009D"})
    SCHED = [("F1", "ISOLATED FOOTING", 2500, 2500, 450, "97.700", "98.150"), ("P1", "PEDESTAL", 600, 600, "-", "TOF", "100.150")]
    DIMS = {r[0]: (r[2] / 1000, r[3] / 1000) for r in SCHED}
    LAYOUT = [("A", c, "F1", "P1") for c in (1, 2, 3)] + [("B", c, "F1", "P1") for c in (1, 2)]
    SECT_OF = {"F1": "A"}


if __name__ == "__main__":
    reset(); other_drawing(); pdf(os.path.join(OUT, "TEST_866-PR-009D_foundation.pdf"))
    reset(); pdf(os.path.join(OUT, "TEST_866-PR-009C_foundation.pdf")); dxf(os.path.join(OUT, "TEST_866-PR-009C_foundation.dxf"))
    reset(); rev01(); pdf(os.path.join(OUT, "TEST_866-PR-009C_foundation_REV01.pdf"))
    faulty_sheet(os.path.join(OUT, "TEST_QA_faulty_sheet.pdf"))
    print("written")
