"""Deterministic quantity engine.

Logic is a 1:1 port of the MEASUREMENT sheet in Civil_TakeOff_2Sheet_v4.xlsx
(same as TAKEOFF in Civil_Structure_TakeOff_v3.xlsx). Every result keeps its formula,
the numbers substituted into it and the rules used, so a QS can re-check it by hand.
"""
from __future__ import annotations
import math
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Dict, Tuple
from .model import Element, Quantity, Issue, QS_REVIEW
from .rules import Ruleset, lib, TRADES, AG_COAT_TYPES, GROUT_TYPES


def _r(x: float, n: int) -> float:
    """Excel ROUND (half away from zero), not Python banker's rounding."""
    q = Decimal(1).scaleb(-n)
    return float(Decimal(repr(round(x, 9))).quantize(q, rounding=ROUND_HALF_UP))  # 9-dp pre-round = Excel 15-digit behaviour


def _fmt(x) -> str:
    return f"{x:.3f}".rstrip("0").rstrip(".") if isinstance(x, float) else str(x)


class Base:
    """Per-element geometry before trade allocation (helper columns U..AB of the workbook)."""
    def __init__(self, e: Element, rs: Ruleset):
        self.e = e
        self.lib = lib(e.element_type)
        self.n = e.nos.value or 0
        self.L = e.v("L", 0.0)
        self.W = e.v("W", 0.0)
        T, bof, toc = e.v("T"), e.v("BOF"), e.v("TOC")
        self.bof, self.toc = bof, toc
        self.H = T if T is not None else ((toc - bof) if (toc is not None and bof is not None) else 0.0)
        self.H_src = "T" if T is not None else "TOC-BOF"
        shape = self.lib["shape"]
        if shape == "CIRC":
            self.A1, self.P1 = math.pi * self.L ** 2 / 4, math.pi * self.L
        elif shape == "LIN":
            self.A1, self.P1 = self.L * self.W, 2 * self.L
        else:
            self.A1, self.P1 = self.L * self.W, 2 * (self.L + self.W)
        self.ngl = e.v("NGL", rs["NGL_DEFAULT"])
        if e.dims.get("NGL") is not None and e.dims["NGL"].value is None:
            e.dims["NGL"].value = rs["NGL_DEFAULT"]   # value filled from rule, source stays ASSUMED
        rnd = rs["ROUND"]
        self.concv = _r(self.n * self.A1 * self.H, rnd)
        self.bgv = _r(self.n * self.A1 * max(0.0, min(self.H, self.ngl - bof)), rnd) if bof is not None else 0.0
        self.pa = self.n * self.A1
        ew = self.lib["earthwork"]
        self.dep = 0.0
        if ew in ("PIT", "TRENCH") and bof is not None:
            self.dep = max(0.0, self.ngl - (bof - (rs["LEAN_THK"] if self.lib["lean"] else 0.0) - (rs["SELECT_FILL_THK"] if self.lib["lean"] else 0.0)))
        ffl = e.v("FFL")
        # protection split level: FFL + offset when the drawing gives FFL, else NGL
        self.split = (ffl + rs["PROT_SPLIT_ABOVE_FFL"]) if ffl is not None else self.ngl
        self.split_src = f"FFL {ffl} + {rs['PROT_SPLIT_ABOVE_FFL']}" if ffl is not None else f"NGL {self.ngl}"
        self.chv = 0.0   # filled after children pass
        self.cha = 0.0


def calculate(elements: List[Element], rs: Ruleset) -> Tuple[List[Quantity], List[Issue]]:
    rnd = rs["ROUND"]
    LT, LP, WS, SL = rs["LEAN_THK"], rs["LEAN_PROJ"], rs["WORK_SPACE"], rs["SIDE_SLOPE"]
    bases: Dict[str, Base] = {}
    issues: List[Issue] = []
    for e in elements:
        try:
            bases[e.uid] = Base(e, rs)
        except KeyError as ex:
            issues.append(Issue("ERROR", "TYPE", str(ex), e.uid))
    # children pass: below-NGL concrete and footprint of children deducted from the parent
    for e in elements:
        if e.parent_mark and e.uid in bases:
            par = [p for p in elements if p.structure == e.structure and p.mark == e.parent_mark and not p.parent_mark]
            if not par:
                issues.append(Issue("ERROR", "PARENT", f"{e.mark}: parent {e.parent_mark} not found in {e.structure}", e.uid))
                continue
            pb = bases[par[0].uid]
            pb.chv += bases[e.uid].bgv
            pb.cha += bases[e.uid].pa

    qs: List[Quantity] = []

    def add(e, trade, value, formula, subst, inputs, refs):
        if value is None or abs(value) < 1e-12:
            return
        label, unit, code = TRADES[trade]
        qs.append(Quantity(uid=f"{e.uid}:{trade}", element_uid=e.uid, trade=trade, value=_r(value, rnd), unit=unit,
                           formula=formula, substituted=subst, inputs=inputs, rule_refs=refs, boq_code=code, status=QS_REVIEW))

    for e in elements:
        b = bases.get(e.uid)
        if not b:
            continue
        lb = b.lib
        n, L, W, H, d = b.n, b.L, b.W, b.H, b.dep
        circ = lb["shape"] == "CIRC"
        # ---- excavation (prismoidal / frustum)
        exc = 0.0
        if d > 0:
            off = LP + WS
            if circ:
                Db = L + 2 * off; Dt = Db + 2 * SL * d
                exc = _r(n * math.pi * d / 12 * (Db ** 2 + Db * Dt + Dt ** 2), rnd)
                f = "n x pi x d/12 x (Db^2 + Db.Dt + Dt^2),  Db = D + 2(lean proj + work space), Dt = Db + 2.s.d"
                sub = f"{_fmt(n)} x pi x {_fmt(d)}/12 x ({_fmt(Db)}^2 + {_fmt(Db)}x{_fmt(Dt)} + {_fmt(Dt)}^2)"
            else:
                Lb, Wb = L + 2 * off, W + 2 * off
                Lt, Wt = Lb + 2 * SL * d, Wb + 2 * SL * d
                Lm, Wm = Lb + SL * d, Wb + SL * d
                exc = _r(n * d / 6 * (Lb * Wb + Lt * Wt + 4 * Lm * Wm), rnd)
                if SL == 0:
                    f = "n x (L + 2(lean proj + work space)) x (W + 2(lean proj + work space)) x depth"
                    sub = f"{_fmt(n)} x {_fmt(Lb)} x {_fmt(Wb)} x {_fmt(d)}"
                else:
                    f = "n x d/6 x (Ab + At + 4Am)  (prismoidal, side slope s)"
                    sub = f"{_fmt(n)} x {_fmt(d)}/6 x ({_fmt(Lb)}x{_fmt(Wb)} + {_fmt(Lt)}x{_fmt(Wt)} + 4x{_fmt(Lm)}x{_fmt(Wm)})"
            sf = rs["SELECT_FILL_THK"] if lb["lean"] else 0.0
            sub += f";  depth = NGL {_fmt(b.ngl)} - (BOF {_fmt(b.bof)} - lean {_fmt(LT if lb['lean'] else 0.0)}" + (f" - select fill {_fmt(sf)}" if sf else "") + f") = {_fmt(round(d, 4))}"
            refs = [rs.ref(k) for k in ("LEAN_PROJ", "WORK_SPACE", "SIDE_SLOPE", "LEAN_THK")]
            if lb["earthwork"] == "TRENCH":
                trade = "EXC_TR"
            else:
                trade = "EXC_0_3" if d <= rs["EXC_BAND_1"] else ("EXC_3_6" if d <= rs["EXC_BAND_2"] else "EXC_6_9")
                refs.append(rs.ref("EXC_BAND_1")); refs.append(rs.ref("EXC_BAND_2"))
            add(e, trade, exc, f, sub, {"n": n, "L": L, "W": W, "depth": d, "NGL": b.ngl, "BOF": b.bof}, refs)
        # ---- lean & PE
        leanA = math.pi * (L + 2 * LP) ** 2 / 4 if circ else (L + 2 * LP) * (W + 2 * LP)
        lean = 0.0
        if lb["lean"]:
            lean = _r(n * LT * leanA, rnd)
            add(e, "LEAN", lean, "n x (L + 2.proj) x (W + 2.proj) x lean thk",
                f"{_fmt(n)} x {_fmt(L + 2 * LP)} x {_fmt(W + 2 * LP)} x {_fmt(LT)}" if not circ else f"{_fmt(n)} x pi x {_fmt(L + 2 * LP)}^2/4 x {_fmt(LT)}",
                {"n": n, "L": L, "W": W}, [rs.ref("LEAN_THK"), rs.ref("LEAN_PROJ")])
        if lb["lean"] and rs["SELECT_FILL_THK"] > 0 and d > 0:
            add(e, "SELECT_FILL", _r(n * rs["SELECT_FILL_THK"] * leanA, rnd), "n x lean plan area x select fill thk",
                f"{_fmt(n)} x {_fmt(round(leanA, 4))} x {_fmt(rs['SELECT_FILL_THK'])}", {}, [rs.ref("SELECT_FILL_THK")])
        if lb["pe"]:
            pe = _r(n * (leanA if lb["lean"] else b.A1), rnd)
            add(e, "PE", pe, "n x lean plan area (or element plan area if no lean)", f"{_fmt(n)} x {_fmt(round(leanA if lb['lean'] else b.A1, 4))}",
                {"n": n}, [rs.ref("LEAN_PROJ")])
        # ---- concrete
        hs = f"H = {b.H_src} = {_fmt(round(H, 4))}"
        csub = (f"{_fmt(n)} x pi x {_fmt(L)}^2/4 x {_fmt(round(H, 4))}" if circ else f"{_fmt(n)} x {_fmt(L)} x {_fmt(W)} x {_fmt(round(H, 4))}") + f";  {hs}"
        ctrade = {"F": "CONC_F", "E": "CONC_E", "G": "GROUT"}[lb["conc"]]
        add(e, ctrade, b.concv, "n x plan area x H", csub, {"n": n, "L": L, "W": W, "H": H}, [])
        # ---- formwork
        if lb["fw"] != "N":
            fwv = _r(n * (b.P1 * H + (b.A1 if lb["soffit"] else 0.0)), rnd)
            add(e, "FW_" + lb["fw"], fwv, "n x (perimeter x H" + (" + soffit area)" if lb["soffit"] else ")"),
                f"{_fmt(n)} x ({_fmt(round(b.P1, 4))} x {_fmt(round(H, 4))}" + (f" + {_fmt(round(b.A1, 4))})" if lb["soffit"] else ")"),
                {"n": n, "perimeter": b.P1, "H": H}, [])
        # ---- backfill & disposal
        if exc > 0:
            sfv = _r(n * rs["SELECT_FILL_THK"] * leanA, rnd) if lb["lean"] else 0.0
            raw = exc - lean - sfv - b.bgv - b.chv
            if raw < 0:
                issues.append(Issue("ERROR", "BACKFILL_NEG", f"{e.mark}: deductions exceed excavation", e.uid))
            bf = _r(max(0.0, raw), rnd)
            add(e, "BACKFILL", bf, "excavation - lean" + (" - select fill" if sfv else "") + " - element below NGL - children below NGL",
                f"{_fmt(exc)} - {_fmt(lean)}" + (f" - {_fmt(sfv)}" if sfv else "") + f" - {_fmt(b.bgv)} - {_fmt(round(b.chv, 3))}", {"children_bg": b.chv}, [])
            disp = exc if rs["DISPOSAL_BASIS"] == "EXC" else _r(exc - bf, rnd)
            add(e, "DISPOSAL", disp, "excavation - backfill" if rs["DISPOSAL_BASIS"] != "EXC" else "excavation",
                f"{_fmt(exc)} - {_fmt(bf)}" if rs["DISPOSAL_BASIS"] != "EXC" else _fmt(exc), {}, [rs.ref("DISPOSAL_BASIS")])
        # ---- UG coating
        if lb["coat"] and b.bof is not None:
            side_h = max(0.0, min(H, b.split - b.bof))
            top = max(0.0, b.pa - b.cha) if (exc > 0 and b.bof + H < b.split - 1e-9) else 0.0
            coat = _r(n * b.P1 * side_h + top, rnd)
            add(e, "UG_COAT", coat, "n x perimeter x height below split level + exposed top (plan - children footprint, if top below split)",
                f"{_fmt(n)} x {_fmt(round(b.P1, 4))} x {_fmt(round(side_h, 4))} + {_fmt(round(top, 4))};  split = {b.split_src}", {}, [rs.ref("PROT_SPLIT_ABOVE_FFL")] if e.v("FFL") is not None else [])
        # ---- AG protection: sides from NGL up to TOC (top excluded - base plate / grout)
        if e.element_type in AG_COAT_TYPES and b.bof is not None:
            top = b.bof + H
            ag_h = max(0.0, top - max(b.bof, b.split))
            if ag_h > 1e-9:
                add(e, "AG_COAT", _r(n * b.P1 * ag_h, rnd), "n x perimeter x height above split level (top of element excluded)",
                    f"{_fmt(n)} x {_fmt(round(b.P1, 4))} x {_fmt(round(ag_h, 4))};  split = {b.split_src}", {}, ["AG protection rule (assumption: sides only)"])
        if e.element_type in GROUT_TYPES and e.v("FFL") is not None:
            add(e, "NS_GROUT", _r(n * b.A1 * rs["GROUT_THK"], rnd), "n x plinth plan area x grout thk",
                f"{_fmt(n)} x {_fmt(round(b.A1, 4))} x {_fmt(rs['GROUT_THK'])}", {}, [rs.ref("GROUT_THK")])
        if e.v("AB") is not None:
            add(e, "ANCHOR_BOLTS", n * e.v("AB"), "n plinths x bolts per plinth (PLINTH SCHEDULE)", f"{_fmt(n)} x {_fmt(e.v('AB'))}", {}, [])
        # ---- rebar
        bbs = e.v("BBS")
        if bbs is not None:
            add(e, "REBAR", bbs, "BBS total", f"{_fmt(bbs)} kg (BBS)", {}, [])
        elif lb["rebar_density"] and b.concv > 0:
            add(e, "REBAR", _r(b.concv * lb["rebar_density"], 1), "concrete x rebar density (ESTIMATE - replace with BBS)",
                f"{_fmt(b.concv)} x {lb['rebar_density']}", {}, ["ELEMENT_LIB rebar density (assumption)"])
            issues.append(Issue("INFO", "REBAR_EST", f"{e.mark}: rebar is an estimate - no BBS weight given", e.uid))
        if bbs is not None and b.concv > 0:
            ratio = bbs / b.concv
            if not (rs["REBAR_MIN"] <= ratio <= rs["REBAR_MAX"]):
                issues.append(Issue("WARNING", "REBAR_RATIO", f"{e.mark}: BBS {bbs} kg / {b.concv} m3 = {ratio:.0f} kg/m3 outside limits", e.uid))
        if H <= 0:
            issues.append(Issue("ERROR", "HEIGHT", f"{e.mark}: thickness / levels missing", e.uid))
    return qs, issues


def totals(qs: List[Quantity]) -> Dict[str, float]:
    out: Dict[str, float] = {}
    for q in qs:
        out[q.trade] = round(out.get(q.trade, 0.0) + q.value, 3)
    return out
