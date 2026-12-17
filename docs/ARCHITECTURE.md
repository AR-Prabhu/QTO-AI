# QTO-AI — Architecture, data model and phase plan

## 1. Workbook review (starting reference)
- **Civil_TakeOff_2Sheet_v4.xlsx** — `MEASUREMENT` (rules row 3, element rows, 13 helper columns, 18 trade columns) and `SUMMARY`
  (A item summary with BOQ code/rate/qty, B structure-wise matrix, C element rules).
- **Civil_Structure_TakeOff_v3.xlsx** — same engine split into `SETUP`, `BOQ_LIB`, `ELEM_LIB`, `STRUCTURES`, `TAKEOFF`,
  `STRUCTURE_SHEET`, `ITEM_SUMMARY`, `CHECKS`.
- Kept 1:1 in `engine/qtoai/geometry.py` (+ `rules.py` = ELEM_LIB / defaults / BOQ map). `tests/test_workbook_regression.py`
  feeds the same 13 rows and asserts every trade total equals the LibreOffice-recalculated workbook. Two fixes were needed to
  match Excel exactly: ROUND half-away-from-zero (Python rounds half-to-even) and a tolerance on level comparisons
  (−0.9 + 0.6 ≠ −0.3 in binary floating point).

## 2. Processing pipeline
```
file ─► readers (PDF vector | DXF | DWG→DXF via ODA) ─► Sheet{spans, rects}
     ─► intel: title block · schedule table · notes (NGL, lean) · plan mark occurrences · parent by containment · size check at scale
     ─► Elements (dims with Source) + Issues
     ─► rules: workbook defaults < drawing notes < project rules file   (origin recorded, clause only from QS)
     ─► geometry: deterministic quantities with formula + substituted numbers + rule refs
     ─► status: QS_REVIEW, or BLOCKED if any ERROR on the element
     ─► ledger JSON ─► marked-up PDF · Excel · overlay PNG/JSON · UI · dashboard · revision delta
```

## 3. Data model (ledger)
| Object | Key fields |
|---|---|
| Source | kind (EXTRACTED/DERIVED/RULE/ASSUMED/USER), page, bbox, raw text, ref, confidence |
| Dim | name, value, unit, Source |
| Element | uid, drawing_no, structure, mark, element_type, parent_mark, nos (Dim), dims{L,W,T,BOF,TOC,NGL,BBS}, occurrences[{page,bbox,parent}], status, notes, confidence |
| Quantity | uid, element_uid, trade, value, unit, formula, substituted, inputs, rule_refs, boq_code, status |
| Issue | severity, code, message, element_uid, page, bbox |
| Rule | id, value, unit, description, origin, clause (QS-entered only) |
| Audit event | at, event, by, detail (also appended to audit.jsonl) |

Production schema (PostgreSQL): projects · drawings · drawing_revisions (file hash, storage key) · sheets · elements ·
element_dims · quantities · issues · rulesets (versioned) · reviews · audit_events · jobs. Ledger JSON stays as the
immutable snapshot per processing run.

## 4. Drawing-reading technology (honest status)
| Input | Library | Notes |
|---|---|---|
| Vector PDF | PyMuPDF | exact text + coordinates + vector paths; works today |
| DXF | ezdxf | TEXT/MTEXT/LWPOLYLINE today; INSERT/ATTRIB blocks + DIMENSION entities next |
| DWG | ODA File Converter (free download, proprietary) or ODA Drawings SDK / Autodesk Platform Services (licensed) | no open-source library reads all DWG versions reliably; LibreDWG (GPL) is an option to evaluate |
| Scanned PDF | OCR (Tesseract / cloud OCR) + vision model | planned; ROMANS / SHX fonts must be tested on real drawings |
| AI vision | multimodal model for non-standard layouts (tables drawn as lines, notes in sections) | only proposes; the deterministic checks decide |

## 5. Verification workflow
`AI_DETECTED → (calculated) → QS_REVIEW → QS_VERIFIED → APPROVED`, side states `REJECTED`, `BLOCKED`.
API enforces transitions; approving requires prior verification; `BLOCKED` requires a written resolution; element
decisions cascade to its quantities; every action is audited.

## 6. Phase plan (next)
1. **Real drawing acceptance set** — 10–20 real foundation drawings (PDF + DWG) with your manual QS quantities; measure
   count accuracy, dimension accuracy, quantity variance per trade. Tune the schedule/plan readers.
2. DXF blocks/attributes + DIMENSION entities; multi-page / multi-sheet PDFs; plan ↔ section cross-reference.
3. OCR adapter + vision-assisted table detection for scanned drawings.
4. Stepped / multi-level / polygonal footings in geometry; rebar from BBS import (your BBS checker format).
5. PostgreSQL + object storage + job queue; users/roles; project BOQ import from your BOQ_LIB.
6. IFC / Tekla quantities via Trimble Connect export; model-vs-drawing delta.

## 7. Acceptance criteria per phase
- Element count = manual count on 100% of test sheets, or the sheet is flagged.
- Every extracted dimension matches the drawing text; zero silent assumptions.
- Trade totals within ±0.5% of verified QS quantities (rounding only) on accepted sheets.
- Regression tests stay green (workbook + drawing pipeline + API workflow).
