"""Revision Delta Engine: compares two ledgers element-by-element and trade-by-trade."""
from __future__ import annotations


def _key(e):
    return f"{e['structure']} {e['mark']}" + (f"/{e['parent_mark']}" if e.get("parent_mark") else "")


def compare(old: dict, new: dict) -> dict:
    o = {_key(e): e for e in old["elements"]}
    n = {_key(e): e for e in new["elements"]}
    ch = []
    for k in sorted(set(o) | set(n)):
        if k not in o:
            ch.append({"change": "NEW", "element": k, "note": f"{n[k]['element_type']} x {int(n[k]['nos']['value'])}"}); continue
        if k not in n:
            ch.append({"change": "DELETED", "element": k, "note": f"{o[k]['element_type']} x {int(o[k]['nos']['value'])}"}); continue
        if o[k]["nos"]["value"] != n[k]["nos"]["value"]:
            ch.append({"change": "COUNT", "element": k, "field": "NOS", "old": o[k]["nos"]["value"], "new": n[k]["nos"]["value"]})
        for f in ("L", "W", "T", "BOF", "TOC", "NGL"):
            a = (o[k]["dims"].get(f) or {}).get("value"); b = (n[k]["dims"].get(f) or {}).get("value")
            if a != b:
                ch.append({"change": "DIMENSION" if f in ("L", "W", "T") else "LEVEL", "element": k, "field": f, "old": a, "new": b,
                           "note": (n[k]["dims"].get(f) or {}).get("source", {}).get("text", "")})
    tc = {}
    for t in sorted(set(old["totals"]) | set(new["totals"])):
        a, b = old["totals"].get(t, 0.0), new["totals"].get(t, 0.0)
        tr = new["trades"].get(t) or old["trades"][t]
        tc[t] = {"label": tr["label"], "boq_code": tr["boq_code"], "unit": tr["unit"], "old": a, "new": b, "delta": round(b - a, 3)}
    return {"old": old["source"], "new": new["source"], "element_changes": ch, "trade_changes": tc}
