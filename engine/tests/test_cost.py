import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from qtoai.cost import build_4d, phase_of, adjusted_rate

LED = os.path.join(os.path.dirname(__file__), "..", "..", "web", "public", "demo", "rev01", "quantity_ledger.json")


def test_phase_rules():
    assert phase_of("EXC_0_3", False) == 1 and phase_of("CONC_F", False) == 2 and phase_of("REBAR", True) == 3
    assert phase_of("BACKFILL", False) == 4 and phase_of("ANCHOR_BOLTS", True) == 3


def test_sensitivity_only_moves_material_share():
    assert abs(adjusted_rate("REBAR", 100, steel_pct=10, material_share=0.65) - 106.5) < 1e-9
    assert adjusted_rate("FW_F", 100, steel_pct=10, conc_pct=10) == 100


def test_no_rates_means_no_cost_and_everything_listed_unpriced():
    led = json.load(open(LED))
    r = build_4d(led, {})
    assert r["total"] == 0 and set(r["unpriced"]) == set(led["totals"]) and sum(p["lines"] for p in r["phases"]) > 0


def test_cumulative_reaches_total():
    led = json.load(open(LED))
    r = build_4d(led, {"CONC_F": 650, "EXC_0_3": 40}, lang="ta")
    assert r["phases"][-1]["cumulative_cost"] == r["total"] and r["phases"][-1]["cumulative_pct"] == 100.0
    assert r["phases"][0]["name"] == "மண் தோண்டுதல்"
