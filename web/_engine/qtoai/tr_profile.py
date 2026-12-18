"""Drawing profile: Tecnicas Reunidas-style foundation sheets (slab table, plinth schedule, plan at 1/100).

Layout learnt from real IFC sheets (not guessed):
  - sheet 1 = cover / isometric (no quantities)            -> skipped with a note
  - FOUNDATION PLAN at 1/100: slabs and plinths are vector rectangles, labels F-01 / P-01 sit OUTSIDE the outlines
  - SLAB TYPE | EL. (BOC) | THICKNESS (Hf) table           -> bottom level and thickness per slab type
  - "PLINTH SCHEDULE - TYPE P-01 (08 Uds)" blocks           -> plinth type and scheduled count (cross-checked with the plan)
  - levels EL.+100.000 TOC, EL.+99.700 FFL in sections      -> plinth / beam top, protection split
  - "CONCRETE BEAM" on the plan                             -> beam rectangles inside slabs
  - ROMANS / ISOCPEUR SHX text is exported as Type3 text with a Unicode map (readable)
Sizes come from the plan geometry at the drawing scale; nothing is copied between drawings.
"""
from __future__ import annotations
import re
from collections import defaultdict
from typing import List, Dict, Optional, Tuple
from .readers import Sheet, Span, Rect
from .model import Drawing, Element, Dim, Source, Occurrence, Issue, AI_DETECTED
from .intel import PT_MM, _norm, sconf, stxt

DWG_NO = re.compile(r"\b\d{5}-\d{2}-[A-Z_]{2,4}-[A-Z]{3}-[A-Z]{3}-\d{3}\b")
PLINTH = re.compile(r"PLINTH SCHEDULE\s*-\s*TYPE\s+([A-Z]{1,2}-?\d{1,3})\s*\((\d+)\s*UDS?\.?\)", re.I)
LEVEL = re.compile(r"EL\.?\s*\+?\s*(\d{2,3}\.\d{3})")
SLAB_MARK = re.compile(r"^F-?\d{1,3}$")
PED_MARK = re.compile(r"^P-?\d{1,3}$")


def is_tr(sh: Sheet) -> bool:
    t = " ".join(s.text.upper() for s in sh.spans)
    return ("PLINTH SCHEDULE" in t or ("SLAB" in t and "THICKNESS" in t)) or "TECNICAS REUNIDAS" in t


def _near(a: Span, b: Span) -> float:
    return ((a.cx - b.cx) ** 2 + (a.cy - b.cy) ** 2) ** 0.5


def _rect_dist(s: Span, r: Rect) -> float:
    dx = max(r.x0 - s.cx, 0, s.cx - r.x1)
    dy = max(r.y0 - s.cy, 0, s.cy - r.y1)
    return (dx * dx + dy * dy) ** 0.5


def _src(sh, sp: Span, ref: str, base=0.95) -> Source:
    return Source("EXTRACTED", sh.page, sp.bbox, stxt(sp), ref, sconf(sp, base))


def read_title_tr(sh: Sheet, issues: List[Issue]) -> Dict[str, Dim]:
    W, H = sh.width, sh.height
    out = {}
    tb = [s for s in sh.spans if s.x0 > 0.74 * W and s.y0 > 0.80 * H]
    for s in sorted(tb, key=lambda s: -s.y0):
        m = DWG_NO.search(s.text)
        if m:
            out["drawing_no"] = Dim("drawing_no", m.group(0), "text", _src(sh, s, "title block / DRAWING N"))
            break
    # revision = highest revision number listed in the REVISIONS table (top right)
    revs = [s for s in sh.spans if s.x0 > 0.74 * W and s.y1 < 0.25 * H and re.fullmatch(r"\d{2}", s.text.strip())]
    dated = [s for s in revs if any(re.fullmatch(r"\d{2}/\d{2}/\d{4}", o.text.strip()) and abs(o.cy - s.cy) < 3 and o.x0 > s.x1 for o in sh.spans)]
    if dated:
        r = max(dated, key=lambda s: int(s.text))
        out["revision"] = Dim("revision", r.text.strip(), "text", _src(sh, r, "REVISIONS table (latest row)"))
    lab = next((s for s in tb if _norm(s.text) == "TITLE"), None)
    if lab:
        parts = sorted([s for s in tb if s.x0 > lab.x1 - 1 and lab.y0 - 4 <= s.cy <= lab.y1 + 28 and "DRAWING" not in _norm(s.text)], key=lambda s: (s.y0, s.x0))
        if parts:
            title = " ".join(p.text.strip() for p in parts)
            out["title"] = Dim("title", title, "text", Source("EXTRACTED", sh.page, parts[0].bbox, title, "title block / TITLE", 0.95))
            m = re.match(r"\s*([A-Z]{1,4}-?\d{1,4}[A-Z]?)\b", title)
            if m:
                out["structure"] = Dim("structure", m.group(1).replace("-", ""), "text", Source("EXTRACTED", sh.page, parts[0].bbox, title, "first word of title", 0.9))
    for k in ("drawing_no", "revision"):
        if k not in out:
            issues.append(Issue("ERROR", "TITLE_" + k.upper(), f"{k} not found in the TR title block / revision table", page=sh.page))
    return out


def plan_scale(sh: Sheet) -> Tuple[Optional[float], Optional[Span], Optional[Span]]:
    lab = next((s for s in sh.spans if _norm(s.text) == "FOUNDATION PLAN"), None)
    if not lab:
        return None, None, None
    cands = [s for s in sh.spans if re.fullmatch(r"1\s*/\s*\d{2,4}", s.text.strip()) and s.cy > lab.cy and abs(s.x0 - lab.x0) < 40 and s.y0 - lab.y1 < 25]
    if not cands:
        return None, lab, None
    sc = min(cands, key=lambda s: s.y0)
    return float(sc.text.split("/")[1]), lab, sc


def read_slab_table(sh: Sheet):
    th = [s for s in sh.spans if _norm(s.text) in ("THICKNESS", "THICKNESS (HF)", "(HF)", "HF")]
    for t in th:
        h = t.y1 - t.y0
        band = [s for s in sh.spans if abs(s.cy - t.cy) < 2.2 * h and abs(s.cx - t.cx) < 160]
        typ = min([s for s in band if _norm(s.text) in ("SLAB", "TYPE", "SLAB TYPE")] or [None], key=lambda s: s.x0 if s else 0)
        boc = next((s for s in band if "BOC" in _norm(s.text) or _norm(s.text) in ("EL.", "EL")), None)
        if not typ or not boc:
            continue
        rows = sorted([s for s in sh.spans if SLAB_MARK.match(_norm(s.text)) and s.cy > t.cy and abs(s.cx - typ.cx) < 25 and s.cy - t.cy < 14 * h], key=lambda s: s.cy)
        out = {}
        for r in rows:
            same = [s for s in sh.spans if abs(s.cy - r.cy) < 0.6 * h and s is not r]
            bv = [s for s in same if re.fullmatch(r"[±+]?\d{2,3}\.\d{3}", s.text.strip())]
            tv = [s for s in same if re.fullmatch(r"\d{2,4}", s.text.strip())]
            b = min(bv, key=lambda s: abs(s.cx - boc.cx)) if bv else None
            tt = min(tv, key=lambda s: abs(s.cx - t.cx)) if tv else None
            out[_norm(r.text)] = {"row": r, "boc": b if b and abs(b.cx - boc.cx) < 40 else None, "thk": tt if tt and abs(tt.cx - t.cx) < 40 else None}
        if out:
            return out, [min(typ.x0, boc.x0) - 5, t.y0 - 3 * h, t.x1 + 30, max(r.y1 for r in rows) + h]
    return {}, None


def read_plinths(sh: Sheet):
    out = {}
    for s in sh.spans:
        m = PLINTH.search(s.text)
        if m:
            mk = m.group(1).upper()
            h = s.y1 - s.y0
            region = [s.x0 - 5, s.y0 - 2, s.x0 + 3.6 * (s.x1 - s.x0), s.y1 + 26 * h]
            inside = [o for o in sh.spans if region[0] <= o.cx <= region[2] and region[1] <= o.cy <= region[3] and o is not s]
            nums = [int(o.text) for o in inside if re.fullmatch(r"\d{3,4}", o.text.strip())]
            ab = None
            for o in inside:
                mm = re.search(r"(\d+)\s+ANCHOR BOLTS", o.text.upper())
                if mm:
                    ab = (int(mm.group(1)), o, (o.text + " " + " ".join(x.text for x in inside if x.cy > o.cy and abs(x.cy - o.cy) < 2 * h and abs(x.x0 - o.x0) < 30)).strip())
            out[mk] = {"title": s, "count": int(m.group(2)), "region": region, "nums": nums, "ab": ab}
    return out


def read_levels(sh: Sheet) -> Dict[str, Tuple[float, Span]]:
    """EL. values tied to a TOC / FFL label next to them. Falls back to nothing - the caller decides."""
    found: Dict[str, Tuple[float, Span]] = {}
    labs = [s for s in sh.spans if _norm(s.text) in ("TOC", "T.O.C", "T.O.C.", "FFL", "F.F.L", "F.F.L.", "FGL", "F.G.L", "F.G.L.")]
    for s in sh.spans:
        m = LEVEL.search(s.text.replace(" ", ""))
        if not m:
            continue
        v = float(m.group(1)); h = s.y1 - s.y0
        lab = [l for l in labs if _near(l, s) < 4 * h]
        inline = re.search(r"\b(TOC|FFL)\b", _norm(s.text))
        key = inline.group(1) if inline else (min(lab, key=lambda l: _near(l, s)).text.replace(".", "").upper().strip() if lab else None)
        key = "FFL" if key == "FGL" else key       # finished ground / floor level: both are the protection split reference
        if key in ("TOC", "FFL") and key not in found:
            found[key] = (v, s)
    return found


def interpret_tr(sh: Sheet):
    issues: List[Issue] = []
    title = read_title_tr(sh, issues)
    dwg = Drawing(sh.source, title.get("drawing_no"), title.get("revision"), title.get("title"), None, title.get("structure"), 1, [sh.width, sh.height])
    dwg_no = str(title["drawing_no"].value) if "drawing_no" in title else "UNKNOWN"
    structure = str(title["structure"].value) if "structure" in title else dwg_no
    scale, plan_lab, sc_span = plan_scale(sh)
    meta = {"profile": "TECNICAS_REUNIDAS", "text_mode": sh.text_mode, "fonts": sh.fonts, "reader_notes": sh.notes,
            "structure": structure, "drawing_no": dwg_no, "scale": scale, "page": sh.page}
    if not plan_lab:
        meta["skipped"] = "no FOUNDATION PLAN on this sheet (cover / details only)"
        return dwg, [], issues, meta
    if sc_span:
        dwg.scale = Dim("scale", f"1/{int(scale)}", "text", _src(sh, sc_span, "scale under FOUNDATION PLAN"))
    else:
        issues.append(Issue("ERROR", "NO_SCALE", "FOUNDATION PLAN scale (1/100 ...) not found - plan sizes cannot be measured", page=sh.page))
        return dwg, [], issues, meta
    upm = 1000.0 / (PT_MM * scale)
    meta["units_per_m"] = upm
    slabs, tbox = read_slab_table(sh)
    plinths = read_plinths(sh)
    levels = read_levels(sh)
    if not slabs:
        issues.append(Issue("ERROR", "NO_SLAB_TABLE", "SLAB TYPE / EL.(BOC) / THICKNESS table not found", page=sh.page))
    lean_thk = None
    joined = []
    for s in sh.spans:
        if _norm(s.text) == "LEAN CONCRETE":
            nxt = [o for o in sh.spans if 0 < o.cy - s.cy < 2.5 * (s.y1 - s.y0) and abs(o.x0 - s.x0) < 15]
            if nxt:
                joined.append(Span(s.text + " " + min(nxt, key=lambda o: o.cy).text, s.x0, s.y0, s.x1, s.y1, s.page, s.size, s.origin))
    for s in joined + sh.spans:
        m = re.search(r"LEAN CONCRETE\s*THK\.?\s*[:=]?\s*(\d{2,3})\s*MM", _norm(s.text))
        if m:
            lean_thk = (int(m.group(1)) / 1000.0, s); break
    rule_over = {}
    if lean_thk:
        rule_over["LEAN_THK"] = {"value": lean_thk[0], "origin": f"Drawing note: '{lean_thk[1].text.strip()}' (page {sh.page + 1})"}
    gr = next((s for s in sh.spans if re.fullmatch(r"(\d{2})\s*GROUT", _norm(s.text))), None)
    if gr:
        rule_over["GROUT_THK"] = {"value": int(re.match(r"\d+", gr.text.strip()).group(0)) / 1000.0, "origin": f"Drawing: '{gr.text.strip()}' in plinth section"}
    meta["rule_overrides_from_drawing"] = rule_over

    def excluded(s: Span) -> bool:
        if tbox and tbox[0] <= s.cx <= tbox[2] and tbox[1] <= s.cy <= tbox[3]:
            return True
        if any(p["region"][0] <= s.cx <= p["region"][2] and p["region"][1] <= s.cy <= p["region"][3] for p in plinths.values()):
            return True
        return s.x0 > 0.74 * sh.width or (plan_lab and s.cy > plan_lab.y1 + 30)

    big = [r for r in sh.rects if 1.5 * upm < r.w < 60 * upm and 1.5 * upm < r.h < 60 * upm
           and r.w < 0.6 * sh.width and r.h < 0.6 * sh.height]          # page frames / viewports excluded
    # dimension strings on the plan (e.g. 9000, 700) - used to snap measured outlines to the designed size
    plan_dims = sorted({int(s.text) for s in sh.spans if re.fullmatch(r"\d{3,5}", s.text.strip()) and not excluded(s)})
    meta["plan_dimension_strings"] = plan_dims
    small = [r for r in sh.rects if 0.25 * upm < r.w < 3.0 * upm and 0.25 * upm < r.h < 3.0 * upm]
    # ---- slabs on plan: label -> nearest large outline
    slab_occ: Dict[str, List[Rect]] = defaultdict(list)
    used = set()
    for s in sorted([s for s in sh.spans if SLAB_MARK.match(_norm(s.text)) and not excluded(s)], key=lambda s: s.cy):
        cand = [r for r in big if id(r) not in used and _rect_dist(s, r) < 30]
        if not cand:
            issues.append(Issue("WARNING", "LABEL_WITHOUT_OUTLINE", f"{_norm(s.text)}: no slab outline next to the label", page=sh.page, bbox=s.bbox)); continue
        r = min(cand, key=lambda r: (round(_rect_dist(s, r) / 5), r.w * r.h))   # closest, then the smallest outline
        used.add(id(r)); slab_occ[_norm(s.text)].append(r)
    # ---- plinths: label -> nearest small square; parent = slab containing it
    ped_occ: Dict[Tuple[str, str], List[Rect]] = defaultdict(list)
    sused = set()
    for s in [s for s in sh.spans if PED_MARK.match(_norm(s.text)) and not excluded(s)]:
        cand = [r for r in small if id(r) not in sused and _rect_dist(s, r) < 25]
        if not cand:
            issues.append(Issue("WARNING", "LABEL_WITHOUT_OUTLINE", f"{_norm(s.text)}: no plinth outline next to the label", page=sh.page, bbox=s.bbox)); continue
        r = min(cand, key=lambda r: _rect_dist(s, r))
        for o in small:          # the same plinth is often drawn twice (outline + hatch): consume duplicates
            if abs(o.x0 - r.x0) < 3 and abs(o.y0 - r.y0) < 3 and abs(o.x1 - r.x1) < 3:
                sused.add(id(o))
        host = [(m, b) for m, bl in slab_occ.items() for b in bl if b.contains((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)]
        parent = host[0][0] if host else None
        if not host:
            issues.append(Issue("WARNING", "PLINTH_OUTSIDE_SLAB", f"{_norm(s.text)} outline is not inside any slab outline", page=sh.page, bbox=r.bbox))
        ped_occ[(_norm(s.text), parent)].append(r)
    # ---- concrete beams (only when the plan calls them out)
    beams: Dict[str, List[Rect]] = defaultdict(list)
    beam_labels = [s for s in sh.spans if re.fullmatch(r"B-?\d{1,2}", _norm(s.text)) and not excluded(s)]
    beam_mark = _norm(beam_labels[0].text) if beam_labels else "B-01"
    if beam_labels or any("CONCRETE BEAM" in _norm(s.text) or (_norm(s.text) == "CONCRETE" and any(_norm(o.text).startswith("BEAM") and abs(o.cx - s.cx) < 30 and 0 < o.cy - s.cy < 20 for o in sh.spans)) for s in sh.spans):
        for m, bl in slab_occ.items():
            for b in bl:
                side = max(b.w, b.h)
                inner = [r for r in sh.rects if b.contains(r.x0, r.y0) and b.contains(r.x1, r.y1) and r is not b
                         and min(r.w, r.h) > 0.3 * upm and max(r.w, r.h) > 0.5 * side and max(r.w, r.h) / max(min(r.w, r.h), 1e-6) > 4]
                keep = []
                for r in sorted(inner, key=lambda r: -(r.w * r.h)):
                    # inner duplicate lines of the same beam are dropped (keep the outer outline)
                    if not any(k.contains((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2) and abs(min(k.w, k.h) - min(r.w, r.h)) < 0.15 * upm for k in keep):
                        keep.append(r)
                beams[m] += keep
    if beam_labels and not any(beams.values()):
        for bl in beam_labels:
            host = [(m, b) for m, bs in slab_occ.items() for b in bs if _rect_dist(bl, b) < 5]
            if not host:
                continue
            m, slab = host[0]
            best = None
            for orient in ("h", "v"):
                segs = [l for l in sh.lines if (orient == "h" and abs(l[1] - l[3]) < 0.3 or orient == "v" and abs(l[0] - l[2]) < 0.3)
                        and slab.contains(l[0], l[1]) and slab.contains(l[2], l[3])]
                key = (lambda l: l[1]) if orient == "h" else (lambda l: l[0])
                near = [l for l in segs if abs(key(l) - (bl.cy if orient == "h" else bl.cx)) < 1.5 * upm]
                for a in near:
                    for b in near:
                        gap = key(b) - key(a)
                        if not (0.2 * upm <= gap <= 1.2 * upm):
                            continue
                        lo = max(a[0], b[0]) if orient == "h" else max(a[1], b[1])
                        hi = min(a[2], b[2]) if orient == "h" else min(a[3], b[3])
                        if hi - lo < 1.0 * upm:
                            continue
                        cand = (gap, hi - lo, a, b, orient, lo, hi)
                        if best is None or (cand[0], cand[1]) > (best[0], best[1]):
                            best = cand
            if best:
                gap, ln, a, b, orient, lo, hi = best
                r = Rect(lo, a[1], hi, b[1], sh.page) if orient == "h" else Rect(a[0], lo, b[0], hi, sh.page)
                beams[m].append(r)
    elements: List[Element] = []
    toc = levels.get("TOC"); ffl = levels.get("FFL")
    if not toc:
        issues.append(Issue("ERROR", "NO_TOC", "Plinth / beam top level (EL. ... TOC) not found", page=sh.page))
    meta["levels"] = {k: v[0] for k, v in levels.items()}

    def snap(mm: float):
        """measured mm -> designed size: nearest dimension string on the plan within 1.5 %, else nearest 5 mm."""
        c = [d for d in plan_dims if abs(d - mm) <= 0.015 * mm]
        if c:
            d = min(c, key=lambda d: abs(d - mm))
            return d / 1000.0, f"= dimension '{d}' on plan (measured {mm:.0f} mm)"
        return round(mm / 5) * 5 / 1000.0, f"measured {mm:.0f} mm, no matching dimension string - rounded to 5 mm"

    def size_dims(rs: List[Rect], ref: str) -> Dict[str, Dim]:
        r = rs[0]
        sizes = {(round(max(x.w, x.h) / upm, 1), round(min(x.w, x.h) / upm, 1)) for x in rs}
        if len(sizes) > 1:
            issues.append(Issue("ERROR", "SIZE_VARIES", f"{ref}: same mark drawn with different sizes {sorted(sizes)}", page=sh.page))
        (L, nl), (W, nw) = snap(max(r.w, r.h) / upm * 1000), snap(min(r.w, r.h) / upm * 1000)
        mk = lambda note: Source("DERIVED", sh.page, r.bbox, f"plan outline {r.w:.1f} x {r.h:.1f} pt at 1/{int(scale)}",
                                 f"{ref}: FOUNDATION PLAN outline; {note}", 0.93 if note.startswith("=") else 0.8)
        return {"L": Dim("L", L, "m", mk(nl)), "W": Dim("W", W, "m", mk(nw))}

    for mk, rs in sorted(slab_occ.items()):
        row = slabs.get(mk)
        dims = size_dims(rs, mk)
        if row and row["thk"]:
            dims["T"] = Dim("T", int(row["thk"].text) / 1000.0, "m", _src(sh, row["thk"], f"SLAB table {mk} / THICKNESS"))
        else:
            issues.append(Issue("ERROR", "MISSING_T", f"{mk}: thickness not in slab table", None, sh.page))
        if row and row["boc"]:
            dims["BOF"] = Dim("BOF", float(row["boc"].text.strip().lstrip("±+")), "m", _src(sh, row["boc"], f"SLAB table {mk} / EL.(BOC)"))
        else:
            issues.append(Issue("ERROR", "MISSING_BOF", f"{mk}: EL.(BOC) not in slab table", None, sh.page))
        if ffl:
            dims["FFL"] = Dim("FFL", ffl[0], "m", _src(sh, ffl[1], "section level FFL", 0.9))
        uid = f"{dwg_no}|{mk}"
        e = Element(uid, dwg_no, structure, mk, "COMBINED FOOTING / RAFT", None,
                    Dim("nos", float(len(rs)), "nr", Source("EXTRACTED", sh.page, None, f"{len(rs)} outlines labelled {mk} on plan", "plan count", 0.95)),
                    dims, [Occurrence(sh.page, r.bbox) for r in rs], AI_DETECTED)
        e.notes.append(f"Plan size {dims['L'].value} x {dims['W'].value} m measured from vector outline at 1/{int(scale)}")
        elements.append(e)
    for mk in slabs:
        if mk not in slab_occ:
            issues.append(Issue("WARNING", "NOT_ON_PLAN", f"{mk} is in the slab table but not labelled on the plan", page=sh.page))
    for (mk, par), rs in sorted(ped_occ.items(), key=lambda kv: (kv[0][0], str(kv[0][1]))):
        pe = next((e for e in elements if e.mark == par), None)
        dims = size_dims(rs, mk)
        if pe and pe.v("BOF") is not None and pe.v("T") is not None:
            top = round(pe.v("BOF") + pe.v("T"), 3)
            dims["BOF"] = Dim("BOF", top, "m", Source("DERIVED", sh.page, None, None, f"= top of {par} (BOC {pe.v('BOF')} + {pe.v('T')})", 0.9))
        if toc:
            dims["TOC"] = Dim("TOC", toc[0], "m", _src(sh, toc[1], "plinth section EL. TOC", 0.9))
        if ffl:
            dims["FFL"] = Dim("FFL", ffl[0], "m", _src(sh, ffl[1], "section level FFL", 0.9))
        pl = plinths.get(mk)
        if pl and pl["ab"]:
            dims["AB"] = Dim("AB", float(pl["ab"][0]), "nr", _src(sh, pl["ab"][1], f"PLINTH SCHEDULE {mk}: '{pl['ab'][2][:60]}'"))
        if pl and pl["nums"]:
            ok = set(pl["nums"]) | {2 * n for n in pl["nums"]}          # geometry is dimensioned in halves (350 + 350)
            for k in ("L", "W"):
                want = round(dims[k].value * 1000)
                if want in ok:
                    dims[k].source.ref += f"; confirmed by PLINTH SCHEDULE geometry"
                elif not any(i.code == "PLINTH_SIZE_CHECK" and f"{mk} {k}" in i.message for i in issues):
                    issues.append(Issue("WARNING", "PLINTH_SIZE_CHECK", f"{mk} {k}: plan size {want} mm not confirmed by PLINTH SCHEDULE dimensions "
                                        f"{sorted(set(pl['nums']))[:12]} - QS check", page=sh.page))
        uid = f"{dwg_no}|{mk}@{par}"
        e = Element(uid, dwg_no, structure, mk, "PEDESTAL (RECT)", par,
                    Dim("nos", float(len(rs)), "nr", Source("EXTRACTED", sh.page, None, f"{len(rs)} plinths labelled {mk} inside {par}", "plan count", 0.95)),
                    dims, [Occurrence(sh.page, r.bbox, par) for r in rs], AI_DETECTED)
        elements.append(e)
    for mk, pl in plinths.items():
        n = sum(len(rs) for (m, _), rs in ped_occ.items() if m == mk)
        if n != pl["count"]:
            issues.append(Issue("ERROR", "COUNT_MISMATCH", f"{mk}: {n} on plan but PLINTH SCHEDULE says {pl['count']} Uds", page=sh.page, bbox=pl["title"].bbox))
        else:
            for e in elements:
                if e.mark == mk:
                    e.nos.source.ref += f"; = PLINTH SCHEDULE '{pl['title'].text.strip()}'"
    for par, rs in beams.items():
        if not rs:
            continue
        pe = next((e for e in elements if e.mark == par), None)
        dims = size_dims(rs, f"beam on {par}")
        if pe and pe.v("BOF") is not None and pe.v("T") is not None:
            dims["BOF"] = Dim("BOF", round(pe.v("BOF") + pe.v("T"), 3), "m", Source("DERIVED", sh.page, None, None, f"= top of {par}", 0.9))
        if toc:
            dims["TOC"] = Dim("TOC", toc[0], "m", Source("DERIVED", sh.page, toc[1].bbox, stxt(toc[1]), "beam top taken at plinth TOC (section A-A shows beam to TOC) - QS confirm", 0.8))
        if ffl:
            dims["FFL"] = Dim("FFL", ffl[0], "m", _src(sh, ffl[1], "section level FFL", 0.9))
        e = Element(f"{dwg_no}|{beam_mark}@{par}", dwg_no, structure, beam_mark, "PLINTH BEAM (ON FOUNDATION)", par,
                    Dim("nos", float(len(rs)), "nr", Source("EXTRACTED", sh.page, None, f"{len(rs)} beam outline(s) inside {par}", "plan (CONCRETE BEAM)", 0.85)),
                    dims, [Occurrence(sh.page, r.bbox, par) for r in rs], AI_DETECTED)
        e.notes.append(f"Beam mark '{beam_mark}' read on plan" if beam_labels else "Beam mark not printed on plan - named B-01 by the engine")
        elements.append(e)
    issues.append(Issue("WARNING", "NGL_ASSUMED", "TR foundation sheets give no NGL - project NGL rule used (ASSUMED); confirm with survey", page=sh.page))
    for e in elements:
        if "NGL" not in e.dims:
            e.dims["NGL"] = Dim("NGL", None, "m", Source("ASSUMED", sh.page, None, None, "not on drawing -> rule NGL_DEFAULT", 0.5))
    meta["schedule_rows"] = len(slabs)
    meta["plinth_schedules"] = {k: {"count": v["count"], "anchor_bolts": v["ab"][0] if v["ab"] else None} for k, v in plinths.items()}
    return dwg, elements, issues, meta
