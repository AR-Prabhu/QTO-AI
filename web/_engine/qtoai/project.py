"""Multi-drawing project processing + revision register.

- every file is processed on its own (its own schedule, its own evidence - nothing is transferred between drawings)
- drawings are grouped by drawing number; the highest revision is CURRENT, older ones SUPERSEDED
- a revision delta is produced automatically between consecutive revisions
- project totals use CURRENT revisions only
- cross-drawing check: the same structure + mark on two current drawings is flagged (double counting risk)
"""
from __future__ import annotations
import json, os, re, datetime as dt
from collections import defaultdict
from typing import List, Optional
from .pipeline import process, save
from .delta import compare
from .excel import export

DRAWING_EXT = (".pdf", ".dxf", ".dwg")


def rev_key(rev: str):
    """Pre-issue letters (A, B, C...) sort before numbered issues (0, 1, 2...)."""
    r = (rev or "").strip().upper()
    if re.fullmatch(r"\d+", r):
        return (1, int(r), "")
    m = re.fullmatch(r"([A-Z]+)(\d*)", r)
    if m:
        return (0, 0, r)
    return (0, -1, r)


def _val(d, k):
    x = d.get(k)
    return x.get("value") if isinstance(x, dict) else None


def collect(paths: List[str]) -> List[str]:
    out = []
    for p in paths:
        if os.path.isdir(p):
            out += sorted(os.path.join(p, f) for f in os.listdir(p) if f.lower().endswith(DRAWING_EXT))
        elif p.lower().endswith(DRAWING_EXT):
            out.append(p)
    return out


def process_project(paths: List[str], out_dir: str, rules: Optional[str] = None, markup: bool = True) -> dict:
    files = collect(paths)
    os.makedirs(out_dir, exist_ok=True)
    runs = []
    for i, f in enumerate(files):
        sub = os.path.join(out_dir, "drawings", f"{i + 1:03d}_" + os.path.splitext(os.path.basename(f))[0])
        try:
            led = process(f, rules)
        except Exception as ex:          # error recovery: one bad file never stops the batch
            runs.append({"file": os.path.basename(f), "state": "FAILED", "error": f"{type(ex).__name__}: {ex}"}); continue
        save(led, sub)
        export(led, os.path.join(sub, "QTO_report.xlsx"))
        if markup and f.lower().endswith(".pdf"):
            from .markup import markup_pdf, render_view
            markup_pdf(f, led, os.path.join(sub, "marked_up.pdf")); render_view(f, led, sub)
        d0 = led["drawings"][0] if led["drawings"] else {}
        runs.append({"file": os.path.basename(f), "state": "DONE", "dir": os.path.relpath(sub, out_dir),
                     "drawing_no": _val(d0, "drawing_no") or os.path.basename(f), "revision": str(_val(d0, "revision") or ""),
                     "title": _val(d0, "title"), "structure": _val(d0, "structure"), "text_mode": led["meta"][0].get("text_mode"),
                     "elements": len(led["elements"]), "errors": sum(1 for x in led["issues"] if x["severity"] == "ERROR"),
                     "ledger": led})
    groups = defaultdict(list)
    for r in runs:
        if r["state"] == "DONE":
            groups[r["drawing_no"]].append(r)
    issues, deltas = [], []
    for dno, rs in groups.items():
        rs.sort(key=lambda r: rev_key(r["revision"]))
        seen = defaultdict(int)
        for r in rs:
            seen[r["revision"]] += 1
        for rev, n in seen.items():
            if n > 1:
                issues.append({"severity": "WARNING", "code": "DUPLICATE_REVISION", "message": f"{dno} rev {rev} supplied {n} times - only the last file is used"})
        for r in rs[:-1]:
            r["status"] = "SUPERSEDED"
        rs[-1]["status"] = "CURRENT"
        for a, b in zip(rs, rs[1:]):
            if a["revision"] != b["revision"]:
                dl = compare(a["ledger"], b["ledger"])
                dl["drawing_no"] = dno; dl["from_rev"] = a["revision"]; dl["to_rev"] = b["revision"]
                deltas.append(dl)
                with open(os.path.join(out_dir, b["dir"], "revision_delta.json"), "w") as f:
                    json.dump(dl, f, indent=1)
    current = [r for r in runs if r.get("status") == "CURRENT"]
    # cross-drawing duplicate structure+mark
    owner = defaultdict(list)
    for r in current:
        for e in r["ledger"]["elements"]:
            owner[(e["structure"], e["mark"], e.get("parent_mark"))].append(r["drawing_no"])
    for (st, mk, par), ds in owner.items():
        if len(set(ds)) > 1:
            issues.append({"severity": "WARNING", "code": "SAME_ELEMENT_ON_SEVERAL_DRAWINGS",
                           "message": f"{st} {mk}{'/' + par if par else ''} appears on {', '.join(sorted(set(ds)))} - check for double counting"})
    totals, by_drawing = defaultdict(float), {}
    for r in current:
        by_drawing[r["drawing_no"]] = r["ledger"]["totals"]
        for k, v in r["ledger"]["totals"].items():
            totals[k] = round(totals[k] + v, 3)
    trades = next((r["ledger"]["trades"] for r in runs if r.get("ledger")), {})
    reg = {
        "processed_at": dt.datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
        "files": len(files),
        "register": [{k: v for k, v in r.items() if k != "ledger"} for r in runs],
        "issues": issues, "deltas": deltas, "totals": dict(totals), "by_drawing": by_drawing, "trades": trades,
        "pending_qs": sum(1 for r in current for e in r["ledger"]["elements"] if e["status"] not in ("QS_VERIFIED", "APPROVED")),
    }
    with open(os.path.join(out_dir, "project_register.json"), "w") as f:
        json.dump(reg, f, indent=1)
    export_project(reg, os.path.join(out_dir, "PROJECT_QTO.xlsx"))
    return reg


def export_project(reg: dict, path: str):
    from openpyxl import Workbook
    from .excel import _h, _c, _title, NUM
    wb = Workbook()
    ws = wb.active; ws.title = "DRAWING_REGISTER"
    _title(ws, "DRAWING REGISTER - all files processed", f"{reg['files']} files | processed {reg['processed_at']}")
    cols = [("FILE", 34), ("DRAWING NO", 20), ("REV", 6), ("STATUS", 13), ("STRUCTURE", 16), ("TEXT SOURCE", 13), ("ELEMENTS", 9), ("ERRORS", 8), ("NOTE", 40)]
    for i, (t, w) in enumerate(cols): _h(ws, 4, i + 1, t, w)
    for j, r in enumerate(reg["register"]):
        vals = [r["file"], r.get("drawing_no"), r.get("revision"), r.get("status", r["state"]), r.get("structure"), r.get("text_mode"),
                r.get("elements"), r.get("errors"), r.get("error", "")]
        for i, v in enumerate(vals):
            _c(ws, 5 + j, i + 1, v, bg=("F8CBAD" if r["state"] == "FAILED" or (i == 7 and v) else ("D9D9D9" if r.get("status") == "SUPERSEDED" else None)))
    sm = wb.create_sheet("PROJECT_SUMMARY")
    _title(sm, "PROJECT SUMMARY - CURRENT revisions only", "Calculated quantities, pending QS verification")
    dws = list(reg["by_drawing"])
    _h(sm, 4, 1, "TRADE", 32); _h(sm, 4, 2, "BOQ CODE", 24); _h(sm, 4, 3, "UNIT", 7); _h(sm, 4, 4, "PROJECT TOTAL", 15)
    for j, d in enumerate(dws): _h(sm, 4, 5 + j, d, 15)
    for i, (k, v) in enumerate(reg["totals"].items()):
        t = reg["trades"].get(k, {"label": k, "boq_code": "", "unit": ""})
        for c, x in enumerate([t["label"], t["boq_code"], t["unit"], v]): _c(sm, 5 + i, c + 1, x, NUM if c == 3 else None, bold=c == 3)
        for j, d in enumerate(dws): _c(sm, 5 + i, 5 + j, reg["by_drawing"][d].get(k, 0), NUM)
    iss = wb.create_sheet("PROJECT_CHECKS")
    _title(iss, "PROJECT CHECKS - revisions and cross-drawing", "")
    for i, (t, w) in enumerate([("SEVERITY", 10), ("CODE", 32), ("MESSAGE", 90)]): _h(iss, 4, i + 1, t, w)
    for j, x in enumerate(reg["issues"] or [{"severity": "OK", "code": "-", "message": "No project-level issues"}]):
        for i, k in enumerate(("severity", "code", "message")): _c(iss, 5 + j, i + 1, x[k])
    dl = wb.create_sheet("REVISION_DELTAS")
    _title(dl, "REVISION DELTAS - automatic, consecutive revisions", "")
    r = 4
    for d in reg["deltas"]:
        _c(dl, r, 1, f"{d['drawing_no']}  rev {d['from_rev']} -> {d['to_rev']}", bold=True); r += 1
        for i, t in enumerate(["CHANGE", "ELEMENT", "FIELD", "OLD", "NEW"]): _h(dl, r, i + 1, t, 18)
        for ch in d["element_changes"]:
            r += 1
            for i, x in enumerate([ch["change"], ch["element"], ch.get("field") or ch.get("note"), ch.get("old"), ch.get("new")]): _c(dl, r, i + 1, x)
        r += 2
        for i, t in enumerate(["TRADE", "OLD", "NEW", "NET", "UNIT"]): _h(dl, r, i + 1, t, 18)
        for v in d["trade_changes"].values():
            r += 1
            for i, x in enumerate([v["label"], v["old"], v["new"], v["delta"], v["unit"]]): _c(dl, r, i + 1, x, NUM if i in (1, 2, 3) else None)
        r += 3
    wb.save(path)
