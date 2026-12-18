"""Acceptance harness: engine quantities vs manually verified QS quantities, per drawing and per BOQ group.

QS rows come from the project QTY_BREAKDOWN (one row per measured line, signed). Rows are grouped into the
same trade buckets as the engine. Only QS groups the engine claims to measure are scored; the rest are listed
as 'not measured by engine' so nothing is hidden.
"""
from __future__ import annotations
import json, os, re
from collections import defaultdict
from typing import Dict, List

# QS BOQ code prefix / description -> engine trade bucket
BUCKETS = [
    ("EXC", lambda c, d: c.startswith("CW03EX"), ["EXC_0_3", "EXC_3_6", "EXC_6_9", "EXC_TR"]),
    ("BACKFILL", lambda c, d: c.startswith("CW03BKFD_EM"), ["BACKFILL"]),
    ("DISPOSAL", lambda c, d: c.startswith("CW03TR_OU") and "BACKFILL" not in d.upper(), ["DISPOSAL"]),
    ("SELECT_FILL", lambda c, d: c.startswith("CW03BKFD_SF"), ["SELECT_FILL"]),
    ("LEAN", lambda c, d: c.startswith("CW04LN"), ["LEAN"]),
    ("CONC_FOUNDATION", lambda c, d: re.match(r"CW04CO\d\d_FD", c), ["CONC_F"]),
    ("CONC_PED_BEAM", lambda c, d: re.match(r"CW04CO\d\d_EL", c), ["CONC_E"]),
    ("FW_FOUNDATION", lambda c, d: c.startswith("CW04FWSI_FD"), ["FW_F"]),
    ("FW_PED_BEAM", lambda c, d: c.startswith("CW04FWSI_PI") or c.startswith("CW04FWSI_BE"), ["FW_P", "FW_B"]),
    ("FW_CURVED", lambda c, d: c.startswith("CW04FWMS_0001"), ["FW_C"]),
    ("UG_PROTECTION", lambda c, d: c.startswith("CW04STTR_002"), ["UG_COAT"]),
    ("AG_PROTECTION", lambda c, d: c.startswith("CW04STTR_AC"), ["AG_COAT"]),
    ("NS_GROUT", lambda c, d: c.startswith("CW04MO_NS"), ["NS_GROUT"]),
    ("ANCHOR_BOLTS_NR", lambda c, d: c.startswith("CW04ABST"), ["ANCHOR_BOLTS"]),
]


def qs_groups(rows: List[dict]) -> Dict[str, dict]:
    out = defaultdict(lambda: {"qty": 0.0, "lines": 0, "codes": set()})
    for r in rows:
        c, d = str(r.get("code") or ""), str(r.get("desc") or "")
        for name, f, _ in BUCKETS:
            if f(c, d):
                g = out[name]
                # anchor bolts: QS measures kg; the count (Q) is what the drawing gives
                g["qty"] += float(r.get("Q") or 0) if name == "ANCHOR_BOLTS_NR" else float(r.get("qty") or 0)
                g["lines"] += 1; g["codes"].add(c)
                break
        else:
            out["~NOT_MEASURED_BY_ENGINE: " + (c or "?")]["qty"] += float(r.get("qty") or 0)
            out["~NOT_MEASURED_BY_ENGINE: " + (c or "?")]["lines"] += 1
    return out


def compare_drawing(ledger: dict, rows: List[dict], tol_pct: float = 0.5) -> dict:
    t = ledger["totals"]
    g = qs_groups(rows)
    res = []
    for name, _, trades in BUCKETS:
        e = round(sum(t.get(x, 0.0) for x in trades), 3)
        q = round(g[name]["qty"], 3) if name in g else None
        if q is None and not e:
            continue
        if q is None:
            status, pct = "ENGINE_ONLY", None
        elif not e:
            status, pct = "MISSING_IN_ENGINE", None
        else:
            pct = round((e - q) / q * 100, 2) if q else None
            status = "MATCH" if pct is not None and abs(pct) <= tol_pct else "DIFF"
        res.append({"group": name, "engine": e, "qs": q, "diff": None if q is None else round(e - q, 3), "pct": pct, "status": status})
    extra = [{"group": k[2:], "qs": round(v["qty"], 3), "lines": v["lines"]} for k, v in g.items() if k.startswith("~")]
    sc = [r for r in res if r["status"] in ("MATCH", "DIFF", "MISSING_IN_ENGINE")]
    return {"rows": res, "not_measured": extra, "score": f"{sum(r['status'] == 'MATCH' for r in sc)}/{len(sc)} groups within ±{tol_pct}%"}
