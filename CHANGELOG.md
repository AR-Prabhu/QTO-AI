# Changelog

## 0.3.0 — 2026-12-17
**Engine**
- Tecnicas Reunidas drawing profile (`tr_profile.py`): slab table (SLAB TYPE / EL.(BOC) / THICKNESS Hf), plinth schedule (count, anchor bolts), TOC / FFL / F.G.L levels, plan scale, slab / plinth outlines, beams from rectangles or parallel line pairs, snapping to plan dimension strings (never silently: unmatched sizes are rounded to 5 mm and noted).
- Levels shared across sheets of one drawing; latest revision read from the REVISIONS table.
- New trades: AG protection coating, select fill, non-shrink grout, anchor bolts. Project rules: `BOQ_MAP`, `EXCLUDE_TRADES`, `SELECT_FILL_THK`, `GROUT_THK` (drawing note "25 GROUT" overrides default with origin recorded).
- Checks: COUNT_MISMATCH (plan vs plinth schedule), PLINTH_SIZE_CHECK, NOTHING_MEASURED for unsupported families (ring-wall tanks, steel structures) — nothing guessed.
- `acceptance.py`: compares engine trades with a QS take-off per drawing (±0.5 %).
- Real-drawing acceptance tests are kept outside this repository (project drawings are confidential and never committed).

**Web (2030 UI)**
- Glass / aurora theme, animated KPI counters, live engine ticker, AI scan beam over the drawing on load, status stickers on every foundation outline.
- 2D → 3D digital twin: all elements placed at their plan positions and drawing levels, build-up animation, explode / assemble, click a 3D block to select it in 2D.
- Coverage matrix (every element × every trade), confidence ring, command palette (Ctrl+K).
- `prefers-reduced-motion` respected.

## 0.2.0
Drawing-to-quantity engine, provenance ledger, review workflow, FastAPI jobs, Next.js review UI.
