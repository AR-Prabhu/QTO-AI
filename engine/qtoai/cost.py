"""4D phase assignment and cumulative cost (mirror of web/lib/cost.ts).

No rates are built in: rates come from the user (project rules "RATES" or the browser). Quantities without a rate
stay unpriced and are listed, never guessed.
"""
from typing import Dict, List

PHASES = [
    (1, "Excavation dig", "மண் தோண்டுதல்"),
    (2, "PCC & raft / foundation", "PCC & அடித்தளம்"),
    (3, "Columns & slabs / superstructure", "தூண்கள் & தளங்கள்"),
    (4, "Finishes & MEP", "பூச்சு & MEP பணிகள்"),
]
STEEL = {"REBAR", "ANCHOR_BOLTS"}
CONCRETE = {"LEAN", "CONC_F", "CONC_E", "GROUT", "NS_GROUT"}


def phase_of(trade: str, is_child: bool) -> int:
    if trade.startswith("EXC_"):
        return 1
    if trade in ("UG_COAT", "AG_COAT", "NS_GROUT", "GROUT", "BACKFILL", "DISPOSAL"):
        return 4
    if trade in ("CONC_E", "FW_P", "FW_B", "FW_S", "FW_C", "ANCHOR_BOLTS"):
        return 3
    if trade == "REBAR":
        return 3 if is_child else 2
    return 2


def adjusted_rate(trade: str, base: float, steel_pct=0.0, conc_pct=0.0, material_share=0.65) -> float:
    m = 1 + steel_pct / 100 if trade in STEEL else 1 + conc_pct / 100 if trade in CONCRETE else 1.0
    return base * (material_share * m + (1 - material_share))


def build_4d(ledger: Dict, rates: Dict[str, float], steel_pct=0.0, conc_pct=0.0, material_share=0.65, lang="en") -> Dict:
    child = {e["uid"] for e in ledger["elements"] if e.get("parent_mark")}
    cost, lines, unpriced = [0.0] * 4, [0] * 4, set()
    for q in ledger["quantities"]:
        if q["status"] == "REJECTED":
            continue
        p = phase_of(q["trade"], q["element_uid"] in child)
        lines[p - 1] += 1
        r = rates.get(q["trade"])
        if r and r > 0:
            cost[p - 1] += q["value"] * adjusted_rate(q["trade"], r, steel_pct, conc_pct, material_share)
        else:
            unpriced.add(q["trade"])
    total, cum, out = sum(cost), 0.0, []
    for (n, en, ta), c, l in zip(PHASES, cost, lines):
        cum += c
        out.append({"phase": n, "name": ta if lang == "ta" else en, "lines": l, "phase_cost": round(c, 2),
                    "cumulative_cost": round(cum, 2), "cumulative_pct": round(cum / total * 100, 1) if total else None})
    return {"total": round(total, 2), "phases": out, "unpriced": sorted(unpriced)}
