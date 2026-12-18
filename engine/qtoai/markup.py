"""Marked-up PDF: boxes on every counted element, highlights on every schedule cell / note the engine read,
plus an appended QTO summary page. Also renders a PNG + pixel overlay map for the web viewer."""
from __future__ import annotations
import json, os
import pymupdf

COLORS = {"FOOTING": (0.05, 0.45, 0.85), "PEDESTAL": (0.9, 0.35, 0.0), "BEAM": (0.5, 0.2, 0.7), "OTHER": (0.1, 0.6, 0.3)}


def _col(t: str):
    t = t.upper()
    for k, c in COLORS.items():
        if k in t: return c
    return COLORS["OTHER"]


def markup_pdf(src: str, ledger: dict, out_pdf: str):
    doc = pymupdf.open(src)
    els = ledger["elements"]
    qty = {}
    for q in ledger["quantities"]:
        qty.setdefault(q["element_uid"], []).append(q)
    for e in els:
        c = _col(e["element_type"])
        for i, o in enumerate(e["occurrences"]):
            page = doc[o["page"]]
            r = pymupdf.Rect(*o["bbox"])
            page.draw_rect(r, color=c, width=1.4)
            tag = f"{e['mark']}" + (f"/{e['parent_mark']}" if e.get("parent_mark") else "") + f" #{i + 1}"
            page.insert_text((r.x0 + 1, r.y1 + 7), tag, fontsize=5.5, color=c)
        # source highlights (schedule cells, notes) in green
        for d in e["dims"].values():
            s = d["source"]
            if s.get("bbox") and s["kind"] in ("EXTRACTED", "DERIVED"):
                page = doc[s.get("page") or 0]
                annot = page.add_rect_annot(pymupdf.Rect(*s["bbox"]) + (-1, -1, 1, 1))
                annot.set_colors(stroke=(0, 0.6, 0) if s["kind"] == "EXTRACTED" else (0.9, 0.6, 0))
                annot.set_border(width=0.6); annot.update()
    for iss in ledger["issues"]:
        if iss.get("bbox") and iss.get("page") is not None:
            page = doc[iss["page"]]
            a = page.add_rect_annot(pymupdf.Rect(*iss["bbox"]) + (-2, -2, 2, 2))
            a.set_colors(stroke=(0.85, 0, 0)); a.set_border(width=1.2); a.set_info(content=iss["message"]); a.update()
    # summary page
    p0 = doc[0]
    pg = doc.new_page(width=p0.rect.width, height=p0.rect.height)
    y = 40
    pg.insert_text((40, y), "QTO-AI  -  QUANTITY SUMMARY (CALCULATED, PENDING QS VERIFICATION)", fontsize=13, color=(0.1, 0.2, 0.4)); y += 18
    src_ = ledger["source"]
    pg.insert_text((40, y), f"Source: {src_['file']}   sha256 {src_['sha256'][:16]}...   engine {ledger['engine']}   rules {ledger['rules']['version']}", fontsize=7); y += 20
    pg.insert_text((40, y), "TRADE", fontsize=8); pg.insert_text((260, y), "BOQ CODE", fontsize=8); pg.insert_text((430, y), "QTY", fontsize=8); pg.insert_text((500, y), "UNIT", fontsize=8); y += 4
    pg.draw_line((40, y), (560, y)); y += 11
    for k, v in ledger["totals"].items():
        t = ledger["trades"][k]
        pg.insert_text((40, y), t["label"], fontsize=8); pg.insert_text((260, y), t["boq_code"], fontsize=8)
        pg.insert_text((430, y), f"{v:,.3f}", fontsize=8); pg.insert_text((500, y), t["unit"], fontsize=8); y += 11
    y += 14
    pg.insert_text((40, y), "ELEMENTS COUNTED ON PLAN", fontsize=9, color=(0.1, 0.2, 0.4)); y += 13
    for e in els:
        d = e["dims"]
        dims = "  ".join(f"{k}={d[k]['value']}" + ("*" if d[k]["source"]["kind"] != "EXTRACTED" else "") for k in ("L", "W", "T", "BOF", "TOC", "NGL") if k in d)
        pg.insert_text((40, y), f"{e['mark']:<5}{'/' + e['parent_mark'] if e.get('parent_mark') else '':<6} {e['element_type']:<24} nos {int(e['nos']['value'])}   {dims}   conf {e['confidence']}", fontsize=7); y += 10
    pg.insert_text((40, y + 4), "* = DERIVED / ASSUMED value (see ledger source).  Green boxes on the drawing = values read; orange = derived; red = issues.", fontsize=6.5); y += 24
    pg.insert_text((40, y), f"ISSUES ({len(ledger['issues'])})", fontsize=9, color=(0.7, 0, 0)); y += 13
    for iss in ledger["issues"][:40]:
        pg.insert_text((40, y), f"[{iss['severity']}] {iss['code']}: {iss['message']}", fontsize=7); y += 10
    doc.save(out_pdf)


def render_view(src: str, ledger: dict, out_dir: str, dpi: int = 110):
    """PNG of page 1 + overlay JSON in pixel coordinates for the web viewer."""
    doc = pymupdf.open(src)
    pg = min(plan_page(ledger), len(doc) - 1)
    page = doc[pg]
    pix = page.get_pixmap(dpi=dpi)
    png = os.path.join(out_dir, "page1.png"); pix.save(png)
    ov = overlay_for(ledger, pix.width, pix.height, dpi, pg)
    with open(os.path.join(out_dir, "overlay.json"), "w") as f:
        json.dump(ov, f)
    return png


def plan_page(ledger: dict) -> int:
    """page (0-based) holding most element occurrences = the plan the viewer should show"""
    cnt: dict = {}
    for e in ledger["elements"]:
        for o in e["occurrences"]:
            cnt[o.get("page") or 0] = cnt.get(o.get("page") or 0, 0) + 1
    return max(cnt, key=cnt.get) if cnt else 0


def overlay_for(ledger: dict, width: int, height: int, dpi: int = 110, page: int = 0) -> dict:
    """overlay boxes in pixel coordinates of `page` rendered at `dpi` (the browser can render the page itself)."""
    k = dpi / 72.0
    ov = {"image": "page1.png", "width": width, "height": height, "dpi": dpi, "page": page, "boxes": []}
    on = lambda pg: (pg or 0) == page
    for e in ledger["elements"]:
        for i, o in enumerate(e["occurrences"]):
            if not on(o.get("page")):
                continue
            x0, y0, x1, y1 = o["bbox"]
            ov["boxes"].append({"element_uid": e["uid"], "kind": "occurrence", "n": i + 1, "x": x0 * k, "y": y0 * k, "w": (x1 - x0) * k, "h": (y1 - y0) * k})
        for name, d in e["dims"].items():
            s = d["source"]
            if s.get("bbox") and on(s.get("page")):
                x0, y0, x1, y1 = s["bbox"]
                ov["boxes"].append({"element_uid": e["uid"], "kind": "source:" + s["kind"], "dim": name, "x": x0 * k, "y": y0 * k, "w": (x1 - x0) * k, "h": (y1 - y0) * k})
        sec = e.get("section")
        if sec and sec.get("region") and on(sec.get("page")):
            x0, y0, x1, y1 = sec["region"]
            ov["boxes"].append({"element_uid": e["uid"], "kind": "section", "dim": sec["id"], "x": x0 * k, "y": y0 * k, "w": (x1 - x0) * k, "h": (y1 - y0) * k})
    for iss in ledger["issues"]:
        if iss.get("bbox") and on(iss.get("page")):
            x0, y0, x1, y1 = iss["bbox"]
            ov["boxes"].append({"element_uid": iss.get("element_uid") or "", "kind": "issue:" + iss["severity"], "dim": iss["code"],
                                "x": x0 * k, "y": y0 * k, "w": (x1 - x0) * k, "h": (y1 - y0) * k})
    return ov
