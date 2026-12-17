"""Regression: engine must reproduce Civil_TakeOff_2Sheet_v4.xlsx (LibreOffice-recalculated values)
for the same 13 sample rows. Any change to geometry.py that breaks these numbers is a bug."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from qtoai.model import Element, Dim, Source
from qtoai.rules import Ruleset
from qtoai.geometry import calculate, totals

ROWS = [  # structure, mark, type, parent, nos, L, W, T, BOF, TOC, NGL, BBS
 ("866-PR-009C","F1","ISOLATED FOOTING",None,6,3,3,0.5,97.5,98.0,None,None),
 ("866-PR-009C","F2","ISOLATED FOOTING",None,3,3,2,0.5,97.5,98.0,None,None),
 ("866-PR-009C","P1","PEDESTAL (RECT)","F1",2,0.6,0.6,None,98.0,100.15,None,None),
 ("866-PR-009C","P2","PEDESTAL (RECT)","F1",4,0.65,0.65,None,98.0,100.15,None,None),
 ("866-PR-009C","P1","PEDESTAL (RECT)","F2",1,0.6,0.6,None,98.1,100.15,None,None),
 ("866-PR-009C","P2","PEDESTAL (RECT)","F2",2,0.65,0.65,None,98.1,100.15,None,None),
 ("GAS STATION BLDG","F1","ISOLATED FOOTING",None,7,1.8,1.8,0.5,-1.5,-1.0,-0.3,1150),
 ("GAS STATION BLDG","PD1","PEDESTAL (RECT)","F1",7,0.6,0.6,None,-1.0,0.0,-0.3,None),
 ("GAS STATION BLDG","GB1","GRADE / TIE BEAM",None,1,66.1,0.54,0.6,-0.9,-0.3,-0.3,None),
 ("GAS STATION BLDG","SOG","SLAB ON GRADE",None,1,20,12,0.15,-0.15,0.0,-0.3,None),
 ("10EKH15AN001","FDN","COMBINED FOOTING / RAFT",None,1,20.5,9,1.35,98.65,100.0,99.68,None),
 ("10EKH15AN001","PED","PEDESTAL (RECT)","FDN",1,3.94,2.6,None,100.0,101.67,99.68,None),
 ("10EKH15AN001","GR","EPOXY GROUT",None,1,7.3,4.91,0.05,None,None,99.68,None),
]
# values read from the recalculated workbook SUMMARY (Part A, TAKE-OFF QTY)
WORKBOOK = {"EXC_0_3": 417.448, "EXC_TR": 33.117, "BACKFILL": 158.453, "DISPOSAL": 292.112, "PE": 590.062,
            "LEAN": 26.255, "CONC_F": 332.415, "CONC_E": 48.695, "GROUT": 1.792, "FW_F": 165.45, "FW_P": 86.904,
            "FW_B": 79.32, "REBAR": 38119.3, "UG_COAT": 350.035}
PR009C = {"EXC_0_3": 171.312, "BACKFILL": 123.818, "DISPOSAL": 47.494, "PE": 82.56, "LEAN": 6.192, "CONC_F": 36.0,
          "CONC_E": 7.652, "FW_F": 51.0, "FW_P": 48.26, "REBAR": 4387.8, "UG_COAT": 152.825}


def build():
    els = []
    for i, (st, mk, ty, par, n, L, W, T, bof, toc, ngl, bbs) in enumerate(ROWS):
        s = Source("USER", ref="workbook row")
        dims = {k: Dim(k, v, "m", s) for k, v in (("L", L), ("W", W), ("T", T), ("BOF", bof), ("TOC", toc), ("NGL", ngl), ("BBS", bbs)) if v is not None}
        els.append(Element(f"E{i}", "", st, mk, ty, par, Dim("nos", n, "nr", s), dims))
    return els


def test_totals_match_workbook():
    els = build()
    qs, _ = calculate(els, Ruleset())
    t = totals(qs)
    for k, v in WORKBOOK.items():
        assert abs(t.get(k, 0) - v) < 0.002, (k, t.get(k), v)


def test_structure_866_pr_009c():
    els = build()
    qs, _ = calculate(els, Ruleset())
    ids = {e.uid for e in els if e.structure == "866-PR-009C"}
    t = totals([q for q in qs if q.element_uid in ids])
    for k, v in PR009C.items():
        assert abs(t.get(k, 0) - v) < 0.002, (k, t.get(k), v)


if __name__ == "__main__":
    test_totals_match_workbook(); test_structure_866_pr_009c(); print("workbook regression: PASS")
