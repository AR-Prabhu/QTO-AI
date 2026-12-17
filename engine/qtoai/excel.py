"""Excel report from the ledger (values = engine results; formulas kept as text in CALC_LEDGER for re-checking)."""
from __future__ import annotations
import json
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter as CL
from openpyxl.formatting.rule import FormulaRule

F = "Arial"
NAVY, TEAL, GREEN = "1F3864", "0E7C86", "548235"
fill = lambda c: PatternFill("solid", start_color=c, end_color=c)
thin = Side(style="thin", color="BFBFBF"); BOX = Border(left=thin, right=thin, top=thin, bottom=thin)
NUM = '#,##0.000;[Red]-#,##0.000;"-"'
SRCFILL = {"EXTRACTED": "E2EFDA", "DERIVED": "FFF2CC", "RULE": "DDEBF7", "ASSUMED": "F8CBAD", "USER": "EDEDED"}


def _h(ws, r, c, t, w=None, f=NAVY):
    x = ws.cell(row=r, column=c, value=t)
    x.font = Font(name=F, bold=True, color="FFFFFF", size=9); x.fill = fill(f); x.border = BOX
    x.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    if w: ws.column_dimensions[CL(c)].width = w


def _c(ws, r, c, v, fmt=None, bold=False, bg=None):
    x = ws.cell(row=r, column=c, value=v)
    x.font = Font(name=F, size=9, bold=bold); x.border = BOX
    if fmt: x.number_format = fmt
    if bg: x.fill = fill(bg)
    return x


def _title(ws, t, sub):
    ws["A1"] = t; ws["A1"].font = Font(name=F, bold=True, size=14, color=NAVY)
    ws["A2"] = sub; ws["A2"].font = Font(name=F, italic=True, size=9, color="595959")
    ws.sheet_view.showGridLines = False


def export(ledger: dict, path: str, delta: dict | None = None):
    wb = Workbook()
    trades = [k for k in ledger["trades"] if k in ledger["totals"]]
    src = ledger["source"]
    sub = f"Source {src['file']} | sha256 {src['sha256'][:12]} | {ledger['engine']} | rules {ledger['rules']['version']} | {ledger['processed_at']}"
    qmap = {}
    for q in ledger["quantities"]:
        qmap[(q["element_uid"], q["trade"])] = q

    # ---------------- MEASUREMENT
    ws = wb.active; ws.title = "MEASUREMENT"
    _title(ws, "MEASUREMENT - element-wise take-off (AI extracted, engine calculated, pending QS verification)", sub)
    cols = [("STRUCTURE", 16), ("DRAWING", 14), ("MARK", 7), ("PARENT", 7), ("ELEMENT TYPE", 22), ("NOS", 6), ("L (m)", 8), ("W (m)", 8),
            ("THK (m)", 8), ("BOF", 9), ("TOC", 9), ("NGL", 9), ("CONF.", 7), ("STATUS", 11)]
    for i, (t, w) in enumerate(cols): _h(ws, 4, i + 1, t, w)
    for j, k in enumerate(trades):
        tr = ledger["trades"][k]; _h(ws, 4, len(cols) + 1 + j, f"{tr['label']}\n({tr['unit']})", 12, GREEN)
        c = ws.cell(row=3, column=len(cols) + 1 + j, value=tr["boq_code"]); c.font = Font(name=F, size=7, color="0000FF")
    nc = len(cols) + len(trades)
    _h(ws, 4, nc + 1, "PLAN CHECK / NOTES", 34)
    ws.row_dimensions[4].height = 40
    r = 5
    for e in ledger["elements"]:
        d = e["dims"]
        vals = [e["structure"], e["drawing_no"], e["mark"], e.get("parent_mark") or "", e["element_type"], e["nos"]["value"]]
        for i, v in enumerate(vals): _c(ws, r, i + 1, v, "0" if i == 5 else None)
        for i, k in enumerate(("L", "W", "T", "BOF", "TOC", "NGL")):
            dv = d.get(k)
            _c(ws, r, 7 + i, dv["value"] if dv else None, "0.000", bg=SRCFILL.get(dv["source"]["kind"]) if dv else None)
            if dv:
                s = dv["source"]
                ws.cell(row=r, column=7 + i).comment = None
        _c(ws, r, 13, e["confidence"], "0.00"); _c(ws, r, 14, e["status"], bold=True)
        for j, k in enumerate(trades):
            q = qmap.get((e["uid"], k))
            _c(ws, r, len(cols) + 1 + j, q["value"] if q else 0, NUM)
        _c(ws, r, nc + 1, "; ".join(e["notes"]))
        r += 1
    _c(ws, r, 5, "TOTAL", bold=True)
    for j in range(len(trades)):
        col = CL(len(cols) + 1 + j); _c(ws, r, len(cols) + 1 + j, f"=SUM({col}5:{col}{r - 1})", NUM, True)
    leg = r + 2
    ws.cell(row=leg, column=1, value="Dimension cell colour = source:").font = Font(name=F, bold=True, size=8)
    for i, (k, c) in enumerate(SRCFILL.items()):
        x = ws.cell(row=leg, column=3 + i * 2, value=k); x.fill = fill(c); x.font = Font(name=F, size=8)
    ws.conditional_formatting.add(f"N5:N{r - 1}", FormulaRule(formula=['N5="BLOCKED"'], fill=fill("F8CBAD")))
    ws.freeze_panes = "F5"

    # ---------------- CALC_LEDGER
    cl = wb.create_sheet("CALC_LEDGER")
    _title(cl, "CALC_LEDGER - every quantity with formula, substituted numbers and rules (QS signs here)", sub)
    hd = [("ELEMENT", 16), ("TRADE", 22), ("BOQ CODE", 22), ("QTY", 11), ("UNIT", 6), ("FORMULA", 46), ("SUBSTITUTED", 60), ("RULES USED", 60),
          ("STATUS", 11), ("QS VERIFIED BY", 14), ("DATE", 11), ("QS COMMENT", 24)]
    for i, (t, w) in enumerate(hd): _h(cl, 4, i + 1, t, w)
    emap = {e["uid"]: e for e in ledger["elements"]}
    for i, q in enumerate(ledger["quantities"]):
        rr = 5 + i; e = emap[q["element_uid"]]
        vals = [f"{e['structure']} {e['mark']}" + (f"/{e['parent_mark']}" if e.get("parent_mark") else ""), ledger["trades"][q["trade"]]["label"],
                q["boq_code"], q["value"], q["unit"], q["formula"], q["substituted"], " | ".join(q["rule_refs"]), q["status"]]
        for j, v in enumerate(vals): _c(cl, rr, j + 1, v, NUM if j == 3 else None)
        for j in range(3): _c(cl, rr, 10 + j, None, bg="FFF9DB")
    cl.freeze_panes = "B5"

    # ---------------- SUMMARY
    sm = wb.create_sheet("SUMMARY")
    _title(sm, "SUMMARY - trade-wise, structure-wise, drawing register", sub)
    for i, (t, w) in enumerate([("TRADE", 30), ("BOQ CODE", 24), ("UNIT", 7), ("CALCULATED QTY", 15), ("QS VERIFIED QTY", 15), ("ELEMENTS", 10)]): _h(sm, 4, i + 1, t, w)
    for i, k in enumerate(trades):
        tr = ledger["trades"][k]; rr = 5 + i
        n = len({q["element_uid"] for q in ledger["quantities"] if q["trade"] == k})
        ver = sum(q["value"] for q in ledger["quantities"] if q["trade"] == k and q["status"] in ("QS_VERIFIED", "APPROVED"))
        for j, v in enumerate([tr["label"], tr["boq_code"], tr["unit"], ledger["totals"][k], ver, n]): _c(sm, rr, j + 1, v, NUM if j in (3, 4) else None)
    r0 = 7 + len(trades)
    sm.cell(row=r0 - 1, column=1, value="STRUCTURE-WISE").font = Font(name=F, bold=True, size=11, color=NAVY)
    _h(sm, r0, 1, "STRUCTURE")
    for j, k in enumerate(trades): _h(sm, r0, 2 + j, ledger["trades"][k]["label"], 13, GREEN)
    for i, (st, tv) in enumerate(ledger["by_structure"].items()):
        _c(sm, r0 + 1 + i, 1, st, bold=True)
        for j, k in enumerate(trades): _c(sm, r0 + 1 + i, 2 + j, tv.get(k, 0), NUM)
    r1 = r0 + 3 + len(ledger["by_structure"])
    sm.cell(row=r1 - 1, column=1, value="DRAWING REGISTER").font = Font(name=F, bold=True, size=11, color=NAVY)
    for i, t in enumerate(["DRAWING NO", "REV", "TITLE", "SCALE", "STRUCTURE", "FILE"]): _h(sm, r1, i + 1, t)
    for i, d in enumerate(ledger["drawings"]):
        g = lambda k: (d.get(k) or {}).get("value") if d.get(k) else None
        for j, v in enumerate([g("drawing_no"), g("revision"), g("title"), g("scale"), g("structure"), d["file"]]): _c(sm, r1 + 1 + i, j + 1, v)

    # ---------------- QA_AUDIT
    qa = wb.create_sheet("QA_AUDIT")
    _title(qa, "QA_AUDIT - issues, rules applied (with origin), processing trail", sub)
    for i, (t, w) in enumerate([("SEVERITY", 10), ("CODE", 20), ("MESSAGE", 80), ("ELEMENT", 22)]): _h(qa, 4, i + 1, t, w)
    rr = 5
    for iss in ledger["issues"]:
        bg = {"ERROR": "F8CBAD", "WARNING": "FFEB9C", "INFO": "DDEBF7"}[iss["severity"]]
        for j, v in enumerate([iss["severity"], iss["code"], iss["message"], iss.get("element_uid") or ""]): _c(qa, rr, j + 1, v, bg=bg if j == 0 else None)
        rr += 1
    if not ledger["issues"]:
        _c(qa, rr, 1, "OK"); _c(qa, rr, 3, "No issues raised"); rr += 1
    rr += 2
    for i, t in enumerate(["RULE", "VALUE", "UNIT", "ORIGIN (default / drawing note / project file)", "SPEC CLAUSE (QS to fill - never invented)"]): _h(qa, rr, i + 1, t)
    for k, v in ledger["rules"]["rules"].items():
        rr += 1
        val = v["value"] if isinstance(v["value"], (int, float, str)) or v["value"] is None else (json.dumps(v["value"]) if v["value"] else "-")
        for j, x in enumerate([k, val, v["unit"], v["origin"], v["clause"]]): _c(qa, rr, j + 1, x, bg="FFF9DB" if j == 4 else None)
    rr += 3
    for i, t in enumerate(["AT", "EVENT", "BY", "DETAIL"]): _h(qa, rr, i + 1, t)
    for a in ledger["audit"]:
        rr += 1
        for j, x in enumerate([a["at"], a["event"], a["by"], a["detail"]]): _c(qa, rr, j + 1, x)

    if delta:
        dl = wb.create_sheet("REVISION_DELTA")
        _title(dl, f"REVISION DELTA - {delta['old']['file']} -> {delta['new']['file']}", "Element and quantity changes between revisions")
        for i, (t, w) in enumerate([("CHANGE", 12), ("ELEMENT", 18), ("FIELD", 14), ("OLD", 12), ("NEW", 12), ("NOTE", 40)]): _h(dl, 4, i + 1, t, w)
        rr = 5
        for ch in delta["element_changes"]:
            for j, x in enumerate([ch["change"], ch["element"], ch.get("field", ""), ch.get("old"), ch.get("new"), ch.get("note", "")]): _c(dl, rr, j + 1, x)
            rr += 1
        rr += 2
        for i, t in enumerate(["TRADE", "BOQ CODE", "OLD QTY", "NEW QTY", "NET CHANGE", "UNIT"]): _h(dl, rr, i + 1, t)
        for k, v in delta["trade_changes"].items():
            rr += 1
            for j, x in enumerate([v["label"], v["boq_code"], v["old"], v["new"], v["delta"], v["unit"]]):
                _c(dl, rr, j + 1, x, NUM if j in (2, 3, 4) else None, bg=("C6EFCE" if v["delta"] < 0 else "F8CBAD") if j == 4 and v["delta"] else None)
    wb.save(path)
