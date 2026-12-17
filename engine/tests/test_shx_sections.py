"""v0.3: ROMANS/SHX drawings (PDFSHX comments and plotted geometry via OCR) and plan-to-section mapping."""
import os, sys, shutil, pytest
HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, ".."))
from qtoai.pipeline import process

S = os.path.join(HERE, "..", "..", "samples")
EXPECT = {("F1", None): 6, ("F2", None): 3, ("P1", "F1"): 2, ("P2", "F1"): 4, ("P1", "F2"): 1, ("P2", "F2"): 2}


def counts(l):
    return {(e["mark"], e.get("parent_mark")): int(e["nos"]["value"]) for e in l["elements"]}


def test_shx_comments_same_as_clean():
    a = process(os.path.join(S, "TEST_866-PR-009C_foundation.pdf"))
    b = process(os.path.join(S, "TEST_SHX_comments.pdf"))
    assert b["meta"][0]["text_mode"] == "SHX_COMMENT"
    assert counts(b) == EXPECT and a["totals"] == b["totals"]


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="Tesseract not installed")
def test_shx_geometry_ocr_same_quantities_lower_confidence():
    a = process(os.path.join(S, "TEST_866-PR-009C_foundation.pdf"))
    b = process(os.path.join(S, "TEST_SHX_geometry.pdf"))
    assert b["meta"][0]["text_mode"] == "OCR"
    assert counts(b) == EXPECT and a["totals"] == b["totals"]
    assert "OCR_USED" in {i["code"] for i in b["issues"]}
    assert max(e["confidence"] for e in b["elements"]) < min(e["confidence"] for e in a["elements"])


def test_section_link_and_levels():
    l = process(os.path.join(S, "TEST_866-PR-009C_foundation_REV01.pdf"))
    f1 = next(e for e in l["elements"] if e["mark"] == "F1")
    assert f1["section"]["id"] == "A" and f1["section"]["levels"]["BOF"] == 97.4
    assert "confirmed by SECTION A-A" in f1["dims"]["BOF"]["source"]["ref"]
    p1 = next(e for e in l["elements"] if e["mark"] == "P1" and e["parent_mark"] == "F3")
    assert p1["section"]["id"] == "C"
    # section text (F1 / PED labels inside sections) must not be counted as plan elements
    assert int(f1["nos"]["value"]) == 6


def test_section_conflict_blocks_element():
    l = process(os.path.join(S, "TEST_QA_faulty_sheet.pdf"))
    c = [i for i in l["issues"] if i["code"] == "CONFLICT_SECTION"]
    assert c and "F2" in c[0]["message"] and "97.6" in c[0]["message"]
    assert next(e for e in l["elements"] if e["mark"] == "F2")["status"] == "BLOCKED"


def test_ag_protection():
    l = process(os.path.join(S, "TEST_866-PR-009C_foundation.pdf"))
    assert abs(l["totals"]["AG_COAT"] - 14.82) < 1e-6   # (3 x 2.4 + 6 x 2.6) x (100.15 - 99.5)
