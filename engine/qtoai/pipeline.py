"""drawing file -> quantity ledger (JSON) : the single source of truth for Excel, PDF markup, UI and dashboard."""
from __future__ import annotations
import datetime as dt, hashlib, json, os
from collections import defaultdict
from typing import Optional, List
from .readers import read_any
from .intel import interpret
from .rules import Ruleset, TRADES, ELEMENT_LIB
from .geometry import calculate, totals
from .model import to_dict, Issue, QS_REVIEW

ENGINE_VERSION = "qto-ai 0.3.0"
BLOCKED = "BLOCKED"


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _confidence(e) -> float:
    vals = [d.source.confidence for d in e.dims.values()] + [e.nos.source.confidence]
    if any("MISMATCH" in n for n in e.notes):
        vals.append(0.6)
    return round(min(vals) if vals else 0.0, 2)


def process(path: str, project_rules: Optional[str] = None, progress=None) -> dict:
    step = progress or (lambda stage, detail="": None)
    step("READING", "vector text / SHX comments / OCR")
    sheets = read_any(path)
    step("INTERPRETING", f"{len(sheets)} sheet(s): title block, schedule, plan marks, sections")
    all_el, all_iss, drawings, metas = [], [], [], []
    from .tr_profile import is_tr, interpret_tr
    for sh in sheets:
        d, els, iss, meta = (interpret_tr if (not sh.needs_ocr and is_tr(sh)) else interpret)(sh)
        if meta.get("skipped"):
            metas.append(meta)
            if d.drawing_no and not any(x.drawing_no and x.drawing_no.value == d.drawing_no.value for x in drawings):
                drawings.append(d)
            continue
        drawings.append(d); all_el += els; all_iss += iss; metas.append(meta)
    # rules: workbook defaults < drawing notes < project rule file
    overrides = {}
    for m in metas:
        overrides.update(m.get("rule_overrides_from_drawing", {}))
    if project_rules:
        with open(project_rules) as f:
            overrides.update(json.load(f))
    # same drawing, other sheet: levels (TOC / FFL) may be shown only on a details sheet
    lv_by_dwg = {}
    for m in metas:
        for k, v in (m.get("levels") or {}).items():
            lv_by_dwg.setdefault((m.get("drawing_no"), k), (v, m.get("page")))
    from .model import Dim as _Dim, Source as _Src
    for e in all_el:
        for k, applies in (("FFL", True), ("TOC", e.element_type.startswith(("PEDESTAL", "PLINTH")))):
            if applies and k not in e.dims and (e.drawing_no, k) in lv_by_dwg:
                v, pg = lv_by_dwg[(e.drawing_no, k)]
                e.dims[k] = _Dim(k, v, "m", _Src("EXTRACTED", pg, None, f"EL. {v} {k}", f"sheet {(pg or 0) + 1} of the same drawing", 0.85))
                e.notes.append(f"{k} taken from sheet {(pg or 0) + 1} of the same drawing")
    if not all_el:
        why = "; ".join(sorted({m.get("skipped") for m in metas if m.get("skipped")})) or "no foundation schedule / plan recognised"
        all_iss.append(Issue("ERROR", "NOTHING_MEASURED",
                             f"No measurable foundation elements in this file ({why}). Layout or element family not supported yet "
                             f"(e.g. ring-wall tanks, steel structures) - nothing has been guessed."))
    rs = Ruleset(overrides)
    step("CALCULATING", f"{len(all_el)} elements")
    qs, ci = calculate(all_el, rs)
    all_iss += ci
    ex = set(rs["EXCLUDE_TRADES"] or [])
    if ex:
        dropped = [q for q in qs if q.trade in ex]
        qs = [q for q in qs if q.trade not in ex]
        if dropped:
            all_iss.append(Issue("INFO", "TRADES_EXCLUDED", f"{len(dropped)} quantities of {sorted(ex)} not reported (project rule EXCLUDE_TRADES)"))
    bmap = rs["BOQ_MAP"] or {}
    for q in qs:
        if q.trade in bmap:
            q.boq_code = bmap[q.trade]
    # duplicate guard: same structure + mark + parent must be unique
    seen = defaultdict(int)
    for e in all_el:
        seen[(e.structure, e.mark, e.parent_mark)] += 1
    for k, n in seen.items():
        if n > 1:
            all_iss.append(Issue("ERROR", "DUPLICATE", f"{k[1]} (parent {k[2]}) appears {n} times in {k[0]}"))
    # status: anything with an ERROR is BLOCKED (never silently promoted)
    err_el = {i.element_uid for i in all_iss if i.severity == "ERROR" and i.element_uid}
    for e in all_el:
        e.status = BLOCKED if e.uid in err_el else QS_REVIEW
    for q in qs:
        q.status = BLOCKED if q.element_uid in err_el else QS_REVIEW
    t = totals(qs)
    by_struct = defaultdict(lambda: defaultdict(float))
    emap = {e.uid: e for e in all_el}
    for q in qs:
        by_struct[emap[q.element_uid].structure][q.trade] = round(by_struct[emap[q.element_uid].structure][q.trade] + q.value, 3)
    ledger = {
        "engine": ENGINE_VERSION,
        "processed_at": dt.datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
        "source": {"file": os.path.basename(path), "sha256": sha256(path), "type": os.path.splitext(path)[1].lower().lstrip(".")},
        "drawings": to_dict(drawings),
        "meta": metas,
        "rules": rs.to_dict(),
        "trades": {k: {"label": v[0], "unit": v[1], "boq_code": (rs["BOQ_MAP"] or {}).get(k, v[2])} for k, v in TRADES.items()},
        "element_library": {k: dict(zip(["shape", "earthwork", "lean", "pe", "conc", "fw", "soffit", "coat", "rebar_density"], v)) for k, v in ELEMENT_LIB.items()},
        "elements": [dict(to_dict(e), confidence=_confidence(e)) for e in all_el],
        "quantities": to_dict(qs),
        "issues": to_dict(all_iss),
        "totals": t,
        "by_structure": {k: dict(v) for k, v in by_struct.items()},
        "workflow": ["AI_DETECTED", "CALCULATED", "QS_REVIEW", "QS_VERIFIED", "APPROVED", "REJECTED"],
        "audit": [{"at": dt.datetime.utcnow().replace(microsecond=0).isoformat() + "Z", "event": "PROCESSED",
                   "by": ENGINE_VERSION, "detail": f"{len(all_el)} elements, {len(qs)} quantities, {len(all_iss)} issues"}],
    }
    return ledger


def save(ledger: dict, out_dir: str) -> str:
    os.makedirs(out_dir, exist_ok=True)
    p = os.path.join(out_dir, "quantity_ledger.json")
    with open(p, "w") as f:
        json.dump(ledger, f, indent=1)
    return p
