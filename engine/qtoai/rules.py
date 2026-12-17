"""Project measurement rules, element library and BOQ map.

Defaults are taken from the user's workbooks (Civil_TakeOff_2Sheet_v4 / Civil_Structure_TakeOff_v3).
They are ASSUMPTIONS until the QS links them to the contract method of measurement.
`clause` is left empty on purpose: the engine never invents a specification clause.
"""
from __future__ import annotations
import json
from dataclasses import dataclass, field, asdict
from typing import Dict, Optional

RULESET_VERSION = "R-0.2-workbook-defaults"


@dataclass
class Rule:
    id: str
    value: object
    unit: str
    description: str
    origin: str = "Workbook default (assumption)"
    clause: str = ""   # filled only from the contract spec / method of measurement


DEFAULT_RULES: Dict[str, Rule] = {r.id: r for r in [
    Rule("NGL_DEFAULT", 99.5, "m", "Natural ground level used when the drawing gives none"),
    Rule("LEAN_THK", 0.075, "m", "Lean concrete thickness"),
    Rule("LEAN_PROJ", 0.10, "m", "Lean projection beyond element, each side"),
    Rule("WORK_SPACE", 0.0, "m", "Working space beyond lean, each side"),
    Rule("SIDE_SLOPE", 0.0, "H:1V", "Excavation side slope (0 = vertical)"),
    Rule("EXC_BAND_1", 3.0, "m", "Upper depth of excavation band 1"),
    Rule("EXC_BAND_2", 6.0, "m", "Upper depth of excavation band 2"),
    Rule("DISPOSAL_BASIS", "EXC-BF", "-", "Disposal = excavation - backfill (EXC-BF) or full excavation (EXC)"),
    Rule("REBAR_MIN", 40, "kg/m3", "Rebar ratio check lower limit"),
    Rule("REBAR_MAX", 250, "kg/m3", "Rebar ratio check upper limit"),
    Rule("ROUND", 3, "dec", "Rounding of every quantity"),
    Rule("SELECT_FILL_THK", 0.0, "m", "Select fill under lean concrete (0 = none); added to excavation depth"),
    Rule("GROUT_THK", 0.025, "m", "Non-shrink grout under plinth base plates"),
    Rule("PROT_SPLIT_ABOVE_FFL", 0.1, "m", "UG / AG protection split = FFL + this (used only when FFL is on the drawing; otherwise NGL)"),
    Rule("BOQ_MAP", {}, "-", "Project BOQ code per trade, overrides the default codes"),
    Rule("EXCLUDE_TRADES", [], "-", "Trades not measured on this project (e.g. PE sheet) - listed, never silently dropped"),
]}

# element library = ELEM_LIB / SUMMARY part C of the workbooks
# shape, earthwork, lean, pe, concrete col, formwork col, add soffit, ug coat, rebar kg/m3
ELEMENT_LIB = {
    "ISOLATED FOOTING":        ("RECT", "PIT", True, True, "F", "F", False, True, 90),
    "COMBINED FOOTING / RAFT": ("RECT", "PIT", True, True, "F", "F", False, True, 100),
    "CIRCULAR FOOTING":        ("CIRC", "PIT", True, True, "F", "C", False, True, 90),
    "STRIP / WALL FOOTING":    ("LIN", "TRENCH", True, True, "F", "F", False, True, 80),
    "GRADE / TIE BEAM":        ("LIN", "TRENCH", True, True, "E", "B", False, True, 120),
    "PIT / SUMP BASE":         ("RECT", "PIT", True, True, "F", "F", False, True, 100),
    "PEDESTAL (RECT)":         ("RECT", "N", False, False, "E", "P", False, True, 150),
    "PEDESTAL (CIRC)":         ("CIRC", "N", False, False, "E", "C", False, True, 150),
    "RC WALL":                 ("LIN", "N", False, False, "E", "P", False, True, 110),
    "RC COLUMN":               ("RECT", "N", False, False, "E", "P", False, False, 180),
    "RC BEAM (SUSPENDED)":     ("LIN", "N", False, False, "E", "S", True, False, 150),
    "SUSPENDED SLAB":          ("RECT", "N", False, False, "E", "S", True, False, 100),
    "SLAB ON GRADE":           ("RECT", "N", False, True, "F", "F", False, False, 60),
    "TANK RING WALL":          ("LIN", "PIT", True, True, "F", "C", False, True, 110),
    "EPOXY GROUT":             ("RECT", "N", False, False, "G", "N", False, False, 0),
    "PLINTH BEAM (ON FOUNDATION)": ("RECT", "N", False, False, "E", "B", False, True, 120),
}
LIB_FIELDS = ["shape", "earthwork", "lean", "pe", "conc", "fw", "soffit", "coat", "rebar_density"]


def lib(element_type: str) -> dict:
    t = ELEMENT_LIB.get(element_type.upper())
    if not t:
        raise KeyError(f"Element type not in library: {element_type}")
    return dict(zip(LIB_FIELDS, t))


# trade -> (label, unit, BOQ code)  - sample code format; replace per project with BOQ_MAP
TRADES = {
    "EXC_0_3":  ("Excavation 0-3 m", "m3", "CW03EXFD_ATME0000U03"),
    "EXC_3_6":  ("Excavation 3-6 m", "m3", "CW03EXFD_ATME0003R06"),
    "EXC_6_9":  ("Excavation 6-9 m", "m3", "CW03EXFD_ATME0006R09"),
    "EXC_TR":   ("Trench excavation", "m3", "CW03EXTR_ATME0000U03"),
    "BACKFILL": ("Backfill", "m3", "CW03BKFD_EM000100S"),
    "DISPOSAL": ("Disposal", "m3", "CW03TR_OU000000S"),
    "PE":       ("PE sheet", "m2", "CW04STTR_PS000100S"),
    "LEAN":     ("Lean concrete", "m3", "CW04LN_LNFN0005R10"),
    "CONC_F":   ("Concrete - foundation", "m3", "CW04CO30_FD000000S"),
    "CONC_E":   ("Concrete - ped/wall/beam/slab", "m3", "CW04CO30_EL000000S"),
    "GROUT":    ("Grout", "m3", "CW04MO_ER000100S"),
    "FW_F":     ("Formwork - foundation", "m2", "CW04FWSI_FD000100S"),
    "FW_P":     ("Formwork - pedestal/wall", "m2", "CW04FWSI_PI000100S"),
    "FW_B":     ("Formwork - beam", "m2", "CW04FWSI_BE000100S"),
    "FW_S":     ("Formwork - slab/soffit", "m2", "CW04FWSI_SL000100S"),
    "FW_C":     ("Formwork - curved", "m2", "CW04FWMS_000100S"),
    "REBAR":    ("Rebar (estimate unless BBS)", "kg", "CW04RB_SI000200S"),
    "UG_COAT":  ("UG protection coating", "m2", "CW04STTR_002000S"),
    "AG_COAT":  ("AG protection coating (sides above split level)", "m2", "CW04STTR_AC000300S"),
    "SELECT_FILL": ("Select fill under lean", "m3", "CW03BKFD_SF000000S"),
    "NS_GROUT": ("Non-shrink grout under base plates", "m3", "CW04MO_NS000100S"),
    "ANCHOR_BOLTS": ("Anchor bolts (count - weight from AB table)", "nr", "CW04ABST_CS030U350"),
}
# element types that get above-ground protection on their sides between NGL and TOC
AG_COAT_TYPES = {"PEDESTAL (RECT)", "PEDESTAL (CIRC)", "RC WALL", "PLINTH BEAM (ON FOUNDATION)"}
GROUT_TYPES = {"PEDESTAL (RECT)", "PEDESTAL (CIRC)"}


class Ruleset:
    def __init__(self, overrides: Optional[dict] = None):
        self.rules = {k: Rule(**asdict(v)) for k, v in DEFAULT_RULES.items()}
        self.version = RULESET_VERSION
        for k, v in (overrides or {}).items():
            if k in self.rules:
                if isinstance(v, dict):
                    for kk, vv in v.items():
                        setattr(self.rules[k], kk, vv)
                else:
                    self.rules[k].value = v
                    self.rules[k].origin = "Project override"
        if overrides:
            self.version += "+override"

    def __getitem__(self, k):
        return self.rules[k].value

    def ref(self, k) -> str:
        r = self.rules[k]
        return f"{k}={r.value}{'' if r.unit == '-' else ' ' + r.unit} ({r.origin}{'; ' + r.clause if r.clause else ''})"

    def to_dict(self):
        return {"version": self.version, "rules": {k: asdict(v) for k, v in self.rules.items()}}

    @classmethod
    def load(cls, path: Optional[str]):
        if not path:
            return cls()
        with open(path) as f:
            return cls(json.load(f))
