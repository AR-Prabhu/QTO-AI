"""v0.3: multi-drawing project, revision register, no dimension transfer between drawings."""
import os, sys, shutil, tempfile
HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, ".."))
from qtoai.project import process_project, rev_key

S = os.path.join(HERE, "..", "..", "samples")


def test_rev_order():
    assert sorted(["01", "A", "00", "B", "10", "2"], key=rev_key) == ["A", "B", "00", "01", "2", "10"]


def test_project_register_and_totals():
    d = tempfile.mkdtemp()
    for f in ("TEST_866-PR-009C_foundation.pdf", "TEST_866-PR-009C_foundation_REV01.pdf", "TEST_866-PR-009D_foundation.pdf"):
        shutil.copy(os.path.join(S, f), d)
    out = tempfile.mkdtemp()
    reg = process_project([d], out, markup=False)
    st = {(r["drawing_no"], r["revision"]): r["status"] for r in reg["register"]}
    assert st == {("YB-176148", "00"): "SUPERSEDED", ("YB-176148", "01"): "CURRENT", ("YB-176149", "00"): "CURRENT"}
    # each drawing keeps its own F1: 009C rev01 F1 3.0x3.0x0.6 (x6), 009D F1 2.5x2.5x0.45 (x5) - never mixed
    assert abs(reg["by_drawing"]["YB-176149"]["CONC_F"] - 14.063) < 1e-6
    assert abs(reg["by_drawing"]["YB-176148"]["CONC_F"] - 52.335) < 1e-6
    assert abs(reg["totals"]["CONC_F"] - 66.398) < 1e-6          # superseded rev 00 excluded
    assert len(reg["deltas"]) == 1 and reg["deltas"][0]["to_rev"] == "01"
    assert os.path.exists(os.path.join(out, "PROJECT_QTO.xlsx"))


def test_bad_file_does_not_stop_batch():
    d = tempfile.mkdtemp()
    shutil.copy(os.path.join(S, "TEST_866-PR-009D_foundation.pdf"), d)
    open(os.path.join(d, "broken.pdf"), "wb").write(b"not a pdf")
    reg = process_project([d], tempfile.mkdtemp(), markup=False)
    states = {r["file"]: r["state"] for r in reg["register"]}
    assert states["broken.pdf"] == "FAILED" and states["TEST_866-PR-009D_foundation.pdf"] == "DONE"
