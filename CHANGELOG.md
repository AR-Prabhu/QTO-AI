# Changelog

## 0.8.0 — 2026-12-18
- **Cloud mode (Vercel)**: `web/api/qto.py` runs the engine as a Vercel Python function. The drawing is processed in the function's temporary folder and deleted before the reply; nothing is stored. Files over 4 MB go through a temporary Vercel Blob upload that the browser deletes right after. Results (ledger, overlay, Excel) live only in that browser tab; the page image is rendered in the browser with pdf.js.
- Optional `QTOAI_ACCESS_KEY` env var locks the function and the upload route.
- Viewer shows the **plan page** (page with most measured elements) instead of always page 1 — fixes overlay on multi-page drawings.
- `web/_engine` is a copy of `engine/qtoai` for the function; `scripts/sync_engine.sh` + a test keep them identical.

## 0.7.0 — 2026-12-18
- **Tolerance / sensitivity** panel beside the 3D twin: plan dims ± mm and depth/height ± mm re-run every LxBxD row (links kept), showing − / as-read / + and ± % per trade; > 5 % flagged red. No rates.
- **QA cards with review controls**: each issue shows OPEN / FLAGGED / RESOLVED / REJECTED and Verify · Approve · Reject · ⚑ Flag (flags are session follow-ups / RFI markers; the state machine still blocks illegal transitions).
- **Exports**: QTO lines CSV and full ledger JSON added to the ⬇ Export menu (beside LxBxD Excel, full report, marked-up PDF, print).
- Summary tab shows the selected element's quantity per trade.

## 0.6.0 — 2026-12-18
- **LxBxD measurement**: every quantity now carries its Nos × L × B × D × factor rows (deductions negative, "from above" links for backfill / disposal / rebar estimate). A test proves the rows reproduce every engine quantity (samples + real drawings).
- **Excel**: new `LxBxD` sheet with live formulas — row QTY = ±PRODUCT(Nos:Factor), element sub-totals ROUND(SUM), trade totals SUMIF, CHECK column vs engine (must be 0). SUMMARY and MEASUREMENT now link to it by formula. Inputs blue, deductions red, landscape print setup.
- **Web**: LxBxD tab (row-by-row, ✓ = engine), ⬇ Export menu; LxBxD Excel is built in the browser (works in the offline demo file too).
- Richer backgrounds: aurora + blueprint grid with nodes and a slow light sweep (dark), engineering-paper grid (gold).

## 0.5.0 — 2026-12-17
- **Theme toggle**: Dark Cyber ↔ Executive Light / Titanium-Gold (ivory #FAF8F5, white cards, navy #0F2342, gold #B8860B/#C59B27), print / PDF styles for boardroom use. Choice remembered in the browser.
- **EN ↔ தமிழ்** quick switch: UI labels, KPI names, tabs, trade names, element types, 3D legend. BOQ codes, marks, numbers and units stay unchanged.
- **4D build**: play / scrub phases (1 excavation dig, 2 PCC & foundation, 3 columns/pedestals & slabs, 4 finishes: coatings, grout, backfill). The 3D twin digs, pours and backfills in step; live cumulative cost and progress; steel / concrete % sensitivity on the material share.
- Unit rates are typed by the QS and kept in that browser only — no default rates are invented; unpriced trades are listed. Without rates, progress is shown by quantity lines.
- **Brief me (30 s)**: one spoken summary (Web Speech), only on click. Phase sound is off by default.
- `engine/qtoai/cost.py` mirrors the 4D rules for CLI/Excel use, with tests.

## 0.4.0 — 2026-12-17
- **Private studio**: one Next.js server forwards `/qto/*` to the engine on the same machine (`QTOAI_ENGINE`), so the engine port is never exposed. CORS is off unless `QTOAI_CORS` is set.
- GitHub Codespaces setup (`.devcontainer/`): create a codespace and the studio opens on a private port 3000. Windows one-click: `scripts/studio_windows.bat`.
- Drawings and results stay in `data/` on that machine (git-ignored, never pushed).
- UI: boot sequence, **＋ Add drawing** button and drag-and-drop anywhere, processing hologram, PRIVATE STUDIO badge, tidier header.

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
