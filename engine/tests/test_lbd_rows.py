"""Every quantity must be reproducible from its LxBxD rows (what the Excel LxBxD sheet shows with formulas)."""
import glob, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from qtoai.pipeline import process
from qtoai.geometry import rows_value
from qtoai.model import to_dict

SAMPLES = sorted(glob.glob(os.path.join(os.path.dirname(__file__), "..", "..", "samples", "*.pdf")))


def test_rows_reproduce_every_quantity():
    checked = 0
    for f in SAMPLES:
        led = process(f)
        for e in led["elements"]:
            mine = {q["trade"]: q["value"] for q in led["quantities"] if q["element_uid"] == e["uid"]}
            for q in (q for q in led["quantities"] if q["element_uid"] == e["uid"]):
                assert q["rows"], q["uid"]
                assert abs(rows_value(q, mine) - q["value"]) < 1e-9, (f, q["uid"], rows_value(q, mine), q["value"])
                checked += 1
    assert checked > 50
