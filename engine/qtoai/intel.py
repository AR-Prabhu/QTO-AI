"""Drawing intelligence: Sheet -> Drawing header, Elements (with counted occurrences), Issues.

Rules of the road (from the master prompt):
- never invent a dimension: if a value is not readable it stays None and an ERROR is raised;
- every value keeps page + bbox + raw text;
- derived / assumed values are labelled as such;
- plan geometry is cross-checked against the schedule using the drawing scale.
"""
from __future__ import annotations
import re
from collections import defaultdict
from typing import List, Dict, Optional, Tuple
from .readers import Sheet, Span, Rect
from .model import Drawing, Element, Dim, Source, Occurrence, Issue, AI_DETECTED
from .rules import ELEMENT_LIB

NUM = re.compile(r"^[+-]?\d+(?:\.\d+)?$")
MARKLIKE = re.compile(r"^[A-Z]{1,3}-?\d{1,3}[A-Z]?$")
PT_MM = 25.4 / 72  # paper mm per PDF point

LABELS = {"drawing_no": ["DRAWING NO", "DWG NO", "DRAWING NUMBER", "DOC NO"], "revision": ["REV"],
          "title": ["TITLE"], "scale": ["SCALE"], "structure": ["STRUCTURE", "TAG NO", "TAG"]}
HEAD = {"mark": ["MARK"], "type": ["TYPE", "DESCRIPTION"], "L": ["L ", "L(", "LENGTH", "DIA"], "W": ["W ", "W(", "WIDTH", "B ("],
        "T": ["D ", "D(", "DEPTH", "THK", "THICK", "H ("], "bof": ["BOF", "BOTTOM"], "toc": ["TOC", "TOP OF CONC", "T.O.C"]}
CHILD_TYPES = ("PEDESTAL", "RC WALL", "RC COLUMN")


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", t.upper().strip())


def _same_row(a: Span, b: Span, k=0.6) -> bool:
    return abs(a.cy - b.cy) <= max(a.y1 - a.y0, b.y1 - b.y0) * k


def classify(type_text: str, has_width: bool) -> Optional[str]:
    t = _norm(type_text)
    circ = any(k in t for k in ("CIRC", "ROUND", "DIA", "Ø"))
    has_width = not circ   # shape comes from the drawing text, never from a blank cell
    if "PEDESTAL" in t:
        return "PEDESTAL (RECT)" if has_width else "PEDESTAL (CIRC)"
    if "GROUT" in t: return "EPOXY GROUT"
    if "COMBINED" in t or "RAFT" in t or "MAT" in t: return "COMBINED FOOTING / RAFT"
    if "STRIP" in t or "WALL FOOTING" in t: return "STRIP / WALL FOOTING"
    if "GRADE BEAM" in t or "TIE BEAM" in t: return "GRADE / TIE BEAM"
    if "RING" in t: return "TANK RING WALL"
    if "PIT" in t or "SUMP" in t: return "PIT / SUMP BASE"
    if "SLAB" in t: return "SLAB ON GRADE"
    if "COLUMN" in t: return "RC COLUMN"
    if "WALL" in t: return "RC WALL"
    if "FOOTING" in t or "FOUNDATION" in t:
        return "ISOLATED FOOTING" if has_width else "CIRCULAR FOOTING"
    return None


# ------------------------------------------------------------------ title block
def read_title(sh: Sheet) -> Tuple[Dict[str, Dim], List[Issue]]:
    out, issues = {}, []
    for key, labels in LABELS.items():
        best = None
        for s in sh.spans:
            n = _norm(s.text).rstrip(".:")
            if any(n == l or n == l + "." or n.startswith(l + " :") or n.startswith(l + ":") for l in labels) or (key == "revision" and n in ("REV", "REVISION")):
                inline = re.split(r"[:]", s.text, 1)
                if len(inline) == 2 and inline[1].strip():
                    best = (inline[1].strip(), s); break
                right = [o for o in sh.spans if o is not s and _same_row(o, s) and o.x0 > s.x1 - 1 and o.x0 - s.x1 < 25 * max(s.y1 - s.y0, 1e-6)]
                if right:
                    v = min(right, key=lambda o: o.x0 - s.x1)
                    best = (v.text.strip(), v); break
        if best:
            v, sp = best
            out[key] = Dim(key, None, "text", Source("EXTRACTED", sh.page, sp.bbox, v, f"title block '{key}'", 0.95))
            out[key].value = v  # text value
        else:
            issues.append(Issue("WARNING" if key in ("structure", "title") else "ERROR", "TITLE_" + key.upper(), f"Title block field '{key}' not found", page=sh.page))
    # scale anywhere if not in title block
    if "scale" not in out:
        for s in sh.spans:
            m = re.search(r"1\s*:\s*(\d+)", s.text)
            if m:
                out["scale"] = Dim("scale", "1:" + m.group(1), "text", Source("EXTRACTED", sh.page, s.bbox, s.text, "scale note", 0.8))
                break
    return out, issues


def scale_factor(d: Optional[Dim]) -> Optional[float]:
    if not d: return None
    m = re.search(r"1\s*:\s*(\d+)", str(d.value))
    return float(m.group(1)) if m else None


# ------------------------------------------------------------------ schedule
def read_schedule(sh: Sheet):
    issues = []
    heads = [s for s in sh.spans if _norm(s.text) == "MARK"]
    for hm in heads:
        row = [s for s in sh.spans if _same_row(s, hm)]
        cols = {}
        for s in row:
            n = _norm(s.text) + " "
            for key, kws in HEAD.items():
                if key not in cols and any(n.startswith(k) or k.strip() == n.strip() for k in kws):
                    cols[key] = s; break
        if not {"mark", "L"} <= set(cols):
            continue
        mm = {k: ("MM" in _norm(v.text)) for k, v in cols.items()}
        xs = sorted(cols.items(), key=lambda kv: kv[1].cx)
        x_lo = min(s.x0 for s in row) - 5; x_hi = max(s.x1 for s in row) + 5
        h = hm.y1 - hm.y0
        cand = sorted([s for s in sh.spans if s.y0 > hm.y1 - 0.1 and x_lo <= s.cx <= x_hi], key=lambda s: s.cy)
        rows, last_y = [], hm.cy
        groups: List[List[Span]] = []
        for s in cand:
            if groups and _same_row(groups[-1][0], s):
                groups[-1].append(s)
            else:
                groups.append([s])
        for g in groups:
            gy = g[0].cy
            if gy - last_y > h * 4:
                break
            cells = {}
            for s in g:
                key = min(xs, key=lambda kv: abs(kv[1].cx - s.cx))[0]
                cells[key] = s
            if "mark" not in cells or not MARKLIKE.match(_norm(cells["mark"].text)):
                break
            rows.append(cells); last_y = gy
        bbox = [x_lo, hm.y0 - h * 3, x_hi, last_y + h]
        return rows, mm, bbox, issues
    issues.append(Issue("ERROR", "NO_SCHEDULE", "No foundation schedule (MARK / L / W ... header) found on this sheet", page=sh.page))
    return [], {}, None, issues


def _num(span: Optional[Span]) -> Optional[float]:
    if span is None: return None
    t = _norm(span.text).replace("+", "").replace(",", "")
    t = re.sub(r"^(EL\.?|LVL)\s*", "", t)
    return float(t) if NUM.match(t) else None


# ------------------------------------------------------------------ notes
def read_notes(sh: Sheet):
    found = {}
    for s in sh.spans:
        n = _norm(s.text)
        m = re.search(r"\b(?:NGL|N\.G\.L\.?|EXISTING GROUND|EGL)\b[^0-9+-]*([+-]?\d+\.\d+)", n)
        if m and "NGL" not in found:
            found["NGL"] = (float(m.group(1)), s)
        m = re.search(r"LEAN CONCRETE\s*(\d+)\s*(?:MM)?\s*THK", n) or re.search(r"(\d+)\s*(?:MM)?\s*THK\.?\s*LEAN", n)
        if m and "LEAN_THK" not in found:
            found["LEAN_THK"] = (float(m.group(1)) / 1000, s)
        m = re.search(r"(\d+)\s*(?:MM)?\s*PROJECTION", n)
        if m and "LEAN_PROJ" not in found and "LEAN" in n:
            found["LEAN_PROJ"] = (float(m.group(1)) / 1000, s)
    return found


# ------------------------------------------------------------------ main
def interpret(sh: Sheet) -> Tuple[Drawing, List[Element], List[Issue], Dict]:
    issues: List[Issue] = []
    if sh.needs_ocr:
        issues.append(Issue("ERROR", "OCR_REQUIRED", "Page has no vector text (scanned). OCR adapter required - nothing extracted.", page=sh.page))
        return Drawing(sh.source, pages=1, page_size=[sh.width, sh.height]), [], issues, {}
    title, ti = read_title(sh); issues += ti
    dwg = Drawing(sh.source, title.get("drawing_no"), title.get("revision"), title.get("title"), title.get("scale"), title.get("structure"),
                  1, [sh.width, sh.height])
    dwg_no = str(title["drawing_no"].value) if "drawing_no" in title else "UNKNOWN"
    structure = str(title["structure"].value) if "structure" in title else dwg_no
    scale = scale_factor(title.get("scale"))
    units_per_m = None
    if sh.kind == "PDF" and scale:
        units_per_m = 1000.0 / (PT_MM * scale)
    elif sh.kind == "DXF":
        units_per_m = 1000.0   # assumes model in mm; checked below by schedule match
    rows, mm, tbox, si = read_schedule(sh); issues += si
    notes = read_notes(sh)
    rule_overrides = {}
    for k in ("LEAN_THK", "LEAN_PROJ"):
        if k in notes:
            v, s = notes[k]
            rule_overrides[k] = {"value": v, "origin": f"Drawing note: '{s.text.strip()}' (page {sh.page + 1})"}
    ngl_dim = None
    if "NGL" in notes:
        v, s = notes["NGL"]
        ngl_dim = Dim("NGL", v, "m", Source("EXTRACTED", sh.page, s.bbox, s.text, "level note", 0.9))

    # title block region = anything right/below the drawing-no label; exclude it and the schedule from plan search
    tb_y = min((d.source.bbox[1] for d in title.values() if d.source.bbox), default=sh.height + 1) - 40
    tb_x = min((d.source.bbox[0] for d in title.values() if d.source.bbox), default=sh.width + 1) - 120

    def in_excluded(s: Span) -> bool:
        if tbox and tbox[0] <= s.cx <= tbox[2] and tbox[1] <= s.cy <= tbox[3]: return True
        return s.cy >= tb_y and s.cx >= tb_x

    sched = {}
    for r in rows:
        mk = _norm(r["mark"].text)
        sched[mk] = r
    occ_by_mark = defaultdict(list)
    for s in sh.spans:
        n = _norm(s.text)
        if in_excluded(s): continue
        if n in sched:
            occ_by_mark[n].append(s)
        elif MARKLIKE.match(n) and not re.match(r"^EL", n):
            issues.append(Issue("WARNING", "UNSCHEDULED_MARK", f"Mark '{n}' on plan is not in the schedule", page=sh.page, bbox=s.bbox))

    def mdim(key, r, mk) -> Optional[Dim]:
        sp = r.get(key)
        v = _num(sp)
        if v is None: return None
        unit_mm = mm.get(key) or (key in ("L", "W", "T") and v > 50)
        val = round(v / 1000, 4) if (key in ("L", "W", "T") and unit_mm) else v
        return Dim(key, val, "m", Source("EXTRACTED", sh.page, sp.bbox, sp.text, f"schedule {mk} / {key}", 0.95))

    # classify
    types = {}
    for mk, r in sched.items():
        has_w = _num(r.get("W")) is not None
        et = classify(r["type"].text if "type" in r else "", has_w)
        if not et:
            issues.append(Issue("ERROR", "TYPE", f"{mk}: element type '{r.get('type').text if r.get('type') else ''}' not recognised", page=sh.page))
        types[mk] = et

    def rect_for(s: Span, want: Tuple[float, float], inside: Optional[Rect] = None) -> Optional[Rect]:
        """Closest drawn rectangle that matches the expected plan size (at scale)."""
        if not units_per_m: return None
        cands = [r for r in sh.rects if (inside is None or (inside.contains(r.x0, r.y0) and inside.contains(r.x1, r.y1)))
                 and r is not inside and r.w > 2 and r.h > 2]
        if inside is None:
            cands = [r for r in cands if r.contains(s.cx, s.cy)]
        if not cands: return None
        ew, eh = want[0] * units_per_m, want[1] * units_per_m
        def score(r):
            size_err = min(abs(r.w - ew) + abs(r.h - eh), abs(r.w - eh) + abs(r.h - ew))
            dist = 0 if r.contains(s.cx, s.cy) else min(abs(s.cy - r.y0), abs(s.cy - r.y1)) + abs(s.cx - (r.x0 + r.x1) / 2)
            return size_err + dist * 0.5
        return min(cands, key=score)

    def size_check(mk, r: Optional[Rect], L, W) -> Tuple[str, float]:
        if r is None or not units_per_m or L is None:
            return "NO OUTLINE", 0.75
        mw, mh = r.w / units_per_m, r.h / units_per_m
        Wv = W if W is not None else L
        ok = (abs(mw - L) <= 0.02 * L + 0.01 and abs(mh - Wv) <= 0.02 * Wv + 0.01) or (abs(mw - Wv) <= 0.02 * Wv + 0.01 and abs(mh - L) <= 0.02 * L + 0.01)
        if not ok:
            conflicts.setdefault(mk, []).append((mw, mh, r.bbox, L, Wv))
            return f"MISMATCH plan {mw:.3f}x{mh:.3f}", 0.6
        return f"MATCH plan {mw:.3f}x{mh:.3f}", 0.97

    conflicts: Dict[str, list] = {}
    parents = {mk for mk, t in types.items() if t and not t.startswith(CHILD_TYPES)}
    children = {mk for mk, t in types.items() if t and t.startswith(CHILD_TYPES)}
    parent_occ: List[Tuple[str, Span, Optional[Rect]]] = []
    elements: List[Element] = []
    geo_note = {}
    for mk in sorted(parents):
        r = sched[mk]; L, W = _num(r.get("L")), _num(r.get("W"))
        f = (1 / 1000 if (mm.get("L") or (L or 0) > 50) else 1)
        Lm, Wm = (L * f if L else None), (W * f if W else None)
        occs = []
        for s in occ_by_mark.get(mk, []):
            rc = rect_for(s, (Lm or 0, Wm or Lm or 0))
            parent_occ.append((mk, s, rc))
            chk, conf = size_check(mk, rc, Lm, Wm)
            geo_note.setdefault(mk, set()).add(chk.split(" plan")[0])
            occs.append(Occurrence(sh.page, (rc.bbox if rc else s.bbox)))
        elements.append(_mk_element(mk, None, types[mk], occs, r, mdim, dwg_no, structure, sh, ngl_dim, issues))
    # children grouped by parent occurrence containing them
    for mk in sorted(children):
        r = sched[mk]; L, W = _num(r.get("L")), _num(r.get("W"))
        f = (1 / 1000 if (mm.get("L") or (L or 0) > 50) else 1)
        Lm, Wm = (L * f if L else None), (W * f if W else None)
        by_parent = defaultdict(list)
        for s in occ_by_mark.get(mk, []):
            host = [(pm, ps, pr) for pm, ps, pr in parent_occ if pr and pr.contains(s.cx, s.cy)]
            if not host:
                near = sorted(parent_occ, key=lambda t: (t[1].cx - s.cx) ** 2 + (t[1].cy - s.cy) ** 2)
                host = near[:1]
                issues.append(Issue("WARNING", "PARENT_BY_DISTANCE", f"{mk}: parent taken as nearest footing mark (no outline containment)", page=sh.page, bbox=s.bbox))
            pm, ps, pr = host[0] if host else (None, None, None)
            rc = rect_for(s, (Lm or 0, Wm or Lm or 0), inside=pr)
            chk, conf = size_check(mk, rc, Lm, Wm)
            geo_note.setdefault(mk, set()).add(chk.split(" plan")[0])
            by_parent[pm].append(Occurrence(sh.page, rc.bbox if rc else s.bbox, pm))
        if not by_parent:
            elements.append(_mk_element(mk, None, types[mk], [], r, mdim, dwg_no, structure, sh, ngl_dim, issues))
        for pm, occs in sorted(by_parent.items(), key=lambda kv: str(kv[0])):
            elements.append(_mk_element(mk, pm, types[mk], occs, r, mdim, dwg_no, structure, sh, ngl_dim, issues, elements))
    for mk, cl in conflicts.items():
        mw, mh, bb, L, Wv = cl[0]
        for e in elements:
            if e.mark == mk:
                issues.append(Issue("ERROR", "CONFLICT_PLAN_SCHEDULE",
                                    f"{mk}: {len(cl)} plan outline(s) measure {mw:.3f} x {mh:.3f} m at scale but schedule says {L} x {Wv} m - QS to confirm",
                                    e.uid, sh.page, bb))
    if ngl_dim is None:
        issues.append(Issue("WARNING", "NGL_ASSUMED", "No NGL / existing ground level found on the drawing - project default used (ASSUMED)", page=sh.page))
    for e in elements:
        g = geo_note.get(e.mark, set())
        e.notes.append("Plan outline vs schedule: " + (", ".join(sorted(g)) if g else "not checked"))
    meta = {"structure": structure, "drawing_no": dwg_no, "scale": scale, "units_per_m": units_per_m,
            "schedule_bbox": tbox, "rule_overrides_from_drawing": rule_overrides, "schedule_rows": len(rows)}
    return dwg, elements, issues, meta


def _mk_element(mk, parent, et, occs, r, mdim, dwg_no, structure, sh, ngl_dim, issues, existing=None) -> Element:
    uid = f"{dwg_no}|{mk}" + (f"@{parent}" if parent else "")
    n = len(occs)
    nos = Dim("nos", float(n), "nr", Source("EXTRACTED", sh.page, None, f"{n} occurrences on plan", "plan count", 0.95 if n else 0.0))
    dims = {}
    for k in ("L", "W", "T", "TOC"):
        d = mdim(k if k != "TOC" else "toc", r, mk)
        if d: dims[k] = d
    bof = mdim("bof", r, mk)
    if bof:
        dims["BOF"] = bof
    elif parent and existing is not None:
        par = next((e for e in existing if e.mark == parent and e.parent_mark is None), None)
        if par and par.v("TOC") is not None:
            raw = r.get("bof").text if r.get("bof") else ""
            dims["BOF"] = Dim("BOF", par.v("TOC"), "m", Source("DERIVED", sh.page, r["bof"].bbox if r.get("bof") else None, raw,
                                                               f"= TOC of parent {parent} ('{raw}' in schedule)", 0.9))
    if ngl_dim:
        dims["NGL"] = ngl_dim
    elif et and ELEMENT_LIB.get(et, ("", "N"))[1] != "N":
        dims["NGL"] = Dim("NGL", None, "m", Source("ASSUMED", sh.page, None, None, "not on drawing -> rule NGL_DEFAULT", 0.5))
    if "W" not in dims and et and not et.endswith("(CIRC)") and et != "CIRCULAR FOOTING":
        issues.append(Issue("ERROR", "MISSING_W", f"{mk}: width not readable in schedule", uid, sh.page))
    if "L" not in dims:
        issues.append(Issue("ERROR", "MISSING_L", f"{mk}: length not readable in schedule", uid, sh.page))
    if "BOF" not in dims:
        issues.append(Issue("ERROR", "MISSING_BOF", f"{mk}: bottom level not readable / derivable", uid, sh.page))
    if n == 0:
        issues.append(Issue("WARNING", "NOT_ON_PLAN", f"{mk}: in schedule but no occurrence found on plan - nos = 0", uid, sh.page))
    return Element(uid, dwg_no, structure, mk, et or "UNKNOWN", parent, nos, dims, occs, AI_DETECTED)
