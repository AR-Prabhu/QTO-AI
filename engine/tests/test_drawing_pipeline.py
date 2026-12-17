"""End-to-end: drawing file -> ledger. Uses the synthetic test drawings in /samples."""
import os, sys
HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, ".."))
from qtoai.pipeline import process
from qtoai.delta import compare

S = os.path.join(HERE, "..", "..", "samples")


def counts(l):
    return {(e["mark"], e.get("parent_mark")): int(e["nos"]["value"]) for e in l["elements"]}


def test_pdf_counts_and_parents():
    l = process(os.path.join(S, "TEST_866-PR-009C_foundation.pdf"))
    assert counts(l) == {("F1", None): 6, ("F2", None): 3, ("P1", "F1"): 2, ("P2", "F1"): 4, ("P1", "F2"): 1, ("P2", "F2"): 2}
    assert not [i for i in l["issues"] if i["severity"] == "ERROR"]
    t = l["totals"]
    assert abs(t["EXC_0_3"] - 171.312) < 1e-6 and abs(t["CONC_F"] - 36.0) < 1e-6 and abs(t["LEAN"] - 6.192) < 1e-6
    f1 = next(e for e in l["elements"] if e["mark"] == "F1")
    assert f1["dims"]["L"]["source"]["kind"] == "EXTRACTED" and f1["dims"]["L"]["source"]["bbox"]
    p1 = next(e for e in l["elements"] if e["mark"] == "P1")
    assert p1["dims"]["BOF"]["source"]["kind"] == "DERIVED"
    assert l["rules"]["rules"]["LEAN_THK"]["origin"].startswith("Drawing note")
    assert all(q["status"] == "QS_REVIEW" for q in l["quantities"])   # never auto-approved


def test_dxf_matches_pdf():
    a = process(os.path.join(S, "TEST_866-PR-009C_foundation.pdf"))
    b = process(os.path.join(S, "TEST_866-PR-009C_foundation.dxf"))
    assert counts(a) == counts(b)
    for k in ("EXC_0_3", "CONC_F", "CONC_E", "BACKFILL"):
        assert abs(a["totals"][k] - b["totals"][k]) < 1e-6


def test_faulty_sheet_is_blocked_not_guessed():
    l = process(os.path.join(S, "TEST_QA_faulty_sheet.pdf"))
    codes = {i["code"] for i in l["issues"]}
    assert {"UNSCHEDULED_MARK", "MISSING_W", "CONFLICT_PLAN_SCHEDULE", "NGL_ASSUMED"} <= codes
    st = {(e["mark"], e.get("parent_mark")): e["status"] for e in l["elements"]}
    assert st[("F2", None)] == "BLOCKED" and st[("P2", "F1")] == "BLOCKED"
    f1 = next(e for e in l["elements"] if e["mark"] == "F1")
    assert f1["dims"]["NGL"]["source"]["kind"] == "ASSUMED"


def test_revision_delta():
    a = process(os.path.join(S, "TEST_866-PR-009C_foundation.pdf"))
    b = process(os.path.join(S, "TEST_866-PR-009C_foundation_REV01.pdf"))
    d = compare(a, b)
    ch = {(c["change"], c["element"], c.get("field")) for c in d["element_changes"]}
    assert ("NEW", "866-PR-009C F3", None) in ch and ("DIMENSION", "866-PR-009C F2", "L") in ch and ("LEVEL", "866-PR-009C F1", "BOF") in ch
    assert abs(d["trade_changes"]["CONC_F"]["delta"] - 16.335) < 1e-6   # 32.4 + 10.56 + 9.375 - 36


if __name__ == "__main__":
    for f in (test_pdf_counts_and_parents, test_dxf_matches_pdf, test_faulty_sheet_is_blocked_not_guessed, test_revision_delta):
        f(); print("PASS", f.__name__)
