# QTO-AI — Civil Quantity Intelligence Platform

**AI measures · Engine calculates · QS verifies · System reports**

QTO-AI turns civil foundation drawings into traceable, verifiable quantities. It is **not** a measuring tool and not an
Excel template: the drawing is read, every element is counted on the plan, every dimension keeps the exact place it was
read from, every quantity keeps its formula, and nothing becomes "approved" until a QS approves it.

![QTO-AI v0.3](docs/ui_v0.3.png)

## Run your private studio (add your own drawings)

[![Open QTO-AI Studio in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/AR-Prabhu/qto-ai?quickstart=1)

Your drawings are confidential: they are processed only on a machine you control and stored in `data/` (never committed).

**GitHub Codespaces (any browser):** repo → *Code* → *Codespaces* → *Create codespace on main*. First start installs everything (~5 min) and opens **QTO-AI Studio** on port 3000 (private to your GitHub login). Use **＋ Add drawing** or drag & drop PDFs. Stop the codespace when done.

**Your own Windows PC:** install Python 3.11+ and Node 20+, then double-click `scripts/studio_windows.bat`.

**Linux/macOS:** `bash scripts/setup.sh && bash scripts/studio.sh` → http://localhost:3000

## New in v0.3
- Tecnicas Reunidas-style sheet profile (slab table, plinth schedule, beams, levels across sheets) tested on real pipe-rack foundation drawings against a manual QS take-off (results kept private).
- AG coating, select fill, NS grout, anchor bolts; project `BOQ_MAP` / `EXCLUDE_TRADES` rules.
- 2030 UI: 2D → 3D digital twin with explode and click-to-select, coverage matrix, stickers, live ticker, Ctrl+K palette.
- See [CHANGELOG](CHANGELOG.md).

## What works today (v0.3 — Phase 1–3 + parts of 4, 5, 6, 7, 8)

| Capability | Status |
|---|---|
| Vector PDF reading (text + geometry with coordinates) | ✅ PyMuPDF |
| DXF reading | ✅ ezdxf |
| Native DWG | ⚠️ via ODA File Converter → DXF if installed on the server (licence by user). Not bundled, never faked |
| SHX/ROMANS text (outlined glyphs) | ✅ comments layer, else glyph-layer OCR with `OCR_USED` warning |
| Title block: drawing no, rev, title, scale, structure | ✅ with source bbox |
| Foundation schedule table reading (MARK / TYPE / L / W / D / BOF / TOC, mm→m) | ✅ |
| Plan mark counting (F1 × 6 …) without duplicates | ✅ |
| Pedestal → parent footing association by geometry (containment) | ✅ P1 on F1 × 2, P2 on F1 × 4 … |
| Plan outline vs schedule size check using drawing scale | ✅ conflict → `ERROR`, element `BLOCKED` |
| Rules read from drawing notes (lean thk, projection) with origin | ✅ |
| Geometry engine = exact port of `Civil_TakeOff_2Sheet_v4.xlsx` | ✅ regression test: all 14 trade totals equal the workbook |
| Excavation depth bands, prismoidal / frustum, backfill with child deductions, disposal, PE, lean, concrete, 5 formwork classes, UG coat, rebar (BBS or flagged estimate) | ✅ |
| Quantity ledger JSON (single source of truth) | ✅ |
| Marked-up PDF (element boxes, green = value read, orange = derived, red = issue, summary page) | ✅ |
| Excel report: MEASUREMENT · CALC_LEDGER · SUMMARY · QA_AUDIT · REVISION_DELTA | ✅ |
| QS workflow `QS_REVIEW → QS_VERIFIED → APPROVED / REJECTED`, `BLOCKED` needs a resolution comment, audit trail | ✅ API + UI |
| Revision Delta (new / deleted / changed dims, levels, counts, net BOQ impact) | ✅ |
| Web review UI: drawing overlay, element detail with sources, formulas, verify buttons, KPI strip, 3D build-up | ✅ Next.js + Three.js |
| Multi-project, users/permissions, PostgreSQL, object storage, queue | 🔜 production phase (filesystem job store now) |

## Repository layout

```
engine/   Python core (qtoai): readers, intel (drawing intelligence), geometry, rules, pipeline, markup, excel, delta, cli
api/      FastAPI service: upload (≤200 MB), background processing, ledger, files, QS review, revision compare
web/      Next.js + TypeScript review UI (demo mode runs with bundled sample output, API mode with NEXT_PUBLIC_API_URL)
samples/  Synthetic, clearly-stamped test drawings (Rev 00, Rev 01, faulty QA sheet, DXF) + generated outputs
docs/     Architecture, data model, phase plan
```

## Run

```bash
# engine + tests
pip install -r engine/requirements.txt
cd engine && python -m pytest -q tests && cd ..
python -m qtoai.cli process samples/TEST_866-PR-009C_foundation.pdf --out out      # run from engine/
# API
pip install -r api/requirements.txt && uvicorn api.main:app --port 8000
# Web
cd web && npm install && NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev     # or plain `npm run dev` for demo data
```

## Accuracy rules built into the code
- A dimension that cannot be read stays empty and raises an `ERROR`; the element is `BLOCKED`.
- Every value is tagged `EXTRACTED` / `DERIVED` / `RULE` / `ASSUMED` / `USER` with page, bbox and raw text.
- Spec clauses are never generated: the `clause` field is empty until the QS enters it from the contract.
- Plan geometry is cross-checked against the schedule at the drawing scale.
- Quantities are always `QS_REVIEW` (or `BLOCKED`) after processing; approval only through the review workflow.

## Important
The bundled drawings are **synthetic test drawings** generated from the workbook sample (structure 866-PR-009C).
Acceptance needs real project PDFs/DWGs and manually verified QS quantities — see `docs/ARCHITECTURE.md` §7.
