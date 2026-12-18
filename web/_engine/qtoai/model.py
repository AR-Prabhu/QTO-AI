"""Core data model. Every number carries its source so a QS can trace it.

Source kinds
------------
EXTRACTED : read from the drawing (page + bbox + raw text kept)
DERIVED   : computed from other extracted values (e.g. pedestal BOF = parent TOC)
RULE      : project measurement rule / default (rule id kept)
ASSUMED   : nothing on the drawing - default used, must be confirmed by QS
USER      : typed or corrected by the QS
"""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
from typing import Optional, List, Dict, Any

# verification workflow (never auto-approved)
AI_DETECTED = "AI_DETECTED"
CALCULATED = "CALCULATED"
QS_REVIEW = "QS_REVIEW"
QS_VERIFIED = "QS_VERIFIED"
APPROVED = "APPROVED"
REJECTED = "REJECTED"
STATUSES = [AI_DETECTED, CALCULATED, QS_REVIEW, QS_VERIFIED, APPROVED, REJECTED]


@dataclass
class Source:
    kind: str                      # EXTRACTED / DERIVED / RULE / ASSUMED / USER
    page: Optional[int] = None
    bbox: Optional[List[float]] = None   # [x0,y0,x1,y1] in drawing units (PDF pt / DXF units)
    text: Optional[str] = None     # raw text as read
    ref: Optional[str] = None      # e.g. "schedule row F1, col L" or rule id
    confidence: float = 1.0


@dataclass
class Dim:
    name: str
    value: Optional[float]
    unit: str
    source: Source


@dataclass
class Occurrence:
    """One place a mark appears on the plan."""
    page: int
    bbox: List[float]
    parent_mark: Optional[str] = None


@dataclass
class Element:
    uid: str
    drawing_no: str
    structure: str
    mark: str
    element_type: str
    parent_mark: Optional[str]
    nos: Dim
    dims: Dict[str, Dim] = field(default_factory=dict)   # L, W, T, BOF, TOC, NGL
    occurrences: List[Occurrence] = field(default_factory=list)
    status: str = AI_DETECTED
    notes: List[str] = field(default_factory=list)
    section: Optional[Dict[str, Any]] = None     # plan-to-section link + levels read in that section

    def v(self, key: str, default=None):
        d = self.dims.get(key)
        return d.value if d and d.value is not None else default


@dataclass
class Quantity:
    uid: str
    element_uid: str
    trade: str
    value: float
    unit: str
    formula: str                   # symbolic formula
    substituted: str               # formula with numbers
    inputs: Dict[str, Any]
    rule_refs: List[str]
    boq_code: Optional[str] = None
    status: str = QS_REVIEW
    # LxBxD measurement rows: {desc, n, L, B, D, f, sign, ref}; qty = ROUND(sum(sign x [ref qty] x product of given values), dp)
    rows: List[Dict[str, Any]] = field(default_factory=list)
    dp: int = 3


@dataclass
class Issue:
    severity: str                  # ERROR / WARNING / INFO
    code: str
    message: str
    element_uid: Optional[str] = None
    page: Optional[int] = None
    bbox: Optional[List[float]] = None


@dataclass
class Drawing:
    file: str
    drawing_no: Optional[Dim] = None
    revision: Optional[Dim] = None
    title: Optional[Dim] = None
    scale: Optional[Dim] = None
    structure: Optional[Dim] = None
    pages: int = 1
    page_size: Optional[List[float]] = None


def to_dict(obj) -> Any:
    if isinstance(obj, list):
        return [to_dict(o) for o in obj]
    if hasattr(obj, "__dataclass_fields__"):
        return asdict(obj)
    return obj
