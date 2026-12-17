/** 4D build sequence + cumulative cost. Runs in the browser only: unit rates are typed by the QS and kept in this
 *  browser's storage; nothing is sent anywhere and no default rates are invented. */
import type { Ledger, Quantity } from "./types";
import type { Lang } from "./i18n";

export interface PhaseDef { n: 1 | 2 | 3 | 4; en: string; ta: string; scope_en: string; scope_ta: string }
export const PHASES: PhaseDef[] = [
  { n: 1, en: "Excavation dig", ta: "மண் தோண்டுதல்", scope_en: "excavation by depth band", scope_ta: "ஆழ வரம்பு வாரியாக தோண்டுதல்" },
  { n: 2, en: "PCC & raft / foundation", ta: "PCC & அடித்தளம்", scope_en: "select fill, PE, lean, footing concrete, formwork, rebar", scope_ta: "தேர்ந்த மண், PE, லீன், அடித்தள கான்கிரீட், ஷட்டரிங், கம்பி" },
  { n: 3, en: "Columns & slabs / superstructure", ta: "தூண்கள் & தளங்கள்", scope_en: "pedestals, beams, walls, slabs, anchor bolts", scope_ta: "பீடம், பீம், சுவர், தளம், ஆங்கர் போல்ட்" },
  { n: 4, en: "Finishes & MEP", ta: "பூச்சு & MEP பணிகள்", scope_en: "protection coatings, grout, backfill, disposal", scope_ta: "பாதுகாப்பு பூச்சு, க்ரௌட், மண் நிரப்புதல், அகற்றுதல்" },
];
export const phaseName = (p: PhaseDef, lang: Lang) => (lang === "ta" ? p.ta : p.en);

/** which phase a quantity is built in; rebar and formwork follow their element (footing = 2, element on it = 3) */
export function phaseOf(q: Quantity, isChild: boolean): 1 | 2 | 3 | 4 {
  const t = q.trade;
  if (t.startsWith("EXC_")) return 1;
  if (["UG_COAT", "AG_COAT", "NS_GROUT", "GROUT", "BACKFILL", "DISPOSAL"].includes(t)) return 4;
  if (["CONC_E", "FW_P", "FW_B", "FW_S", "FW_C", "ANCHOR_BOLTS"].includes(t)) return 3;
  if (t === "REBAR") return isChild ? 3 : 2;
  return 2;   // SELECT_FILL, PE, LEAN, CONC_F, FW_F
}
const STEEL = new Set(["REBAR", "ANCHOR_BOLTS"]);
const CONCRETE = new Set(["LEAN", "CONC_F", "CONC_E", "GROUT", "NS_GROUT"]);

export interface Sens { steelPct: number; concPct: number; materialShare: number }
export interface Rates { currency: string; byTrade: Record<string, number> }
export const NO_RATES: Rates = { currency: "AED", byTrade: {} };

export function adjustedRate(trade: string, base: number, s: Sens) {
  const m = STEEL.has(trade) ? 1 + s.steelPct / 100 : CONCRETE.has(trade) ? 1 + s.concPct / 100 : 1;
  return base * (s.materialShare * m + (1 - s.materialShare));
}

export interface Line { q: Quantity; phase: 1 | 2 | 3 | 4; rate: number | null; amount: number | null }
export interface FourD { lines: Line[]; phaseCost: number[]; phaseLines: number[]; total: number; priced: number; unpriced: string[] }

export function build4D(L: Ledger, rates: Rates, s: Sens): FourD {
  const child = new Set(L.elements.filter(e => e.parent_mark).map(e => e.uid));
  const phaseCost = [0, 0, 0, 0], phaseLines = [0, 0, 0, 0]; let priced = 0;
  const unpriced = new Set<string>();
  const lines = L.quantities.filter(q => q.status !== "REJECTED").map(q => {
    const phase = phaseOf(q, child.has(q.element_uid));
    const base = rates.byTrade[q.trade];
    const rate = typeof base === "number" && base > 0 ? adjustedRate(q.trade, base, s) : null;
    const amount = rate === null ? null : q.value * rate;
    phaseLines[phase - 1]++;
    if (amount !== null) { phaseCost[phase - 1] += amount; priced++; } else unpriced.add(q.trade);
    return { q, phase, rate, amount };
  });
  return { lines, phaseCost, phaseLines, total: phaseCost.reduce((a, b) => a + b, 0), priced, unpriced: [...unpriced] };
}

/** value at slider position t (0..4): finished phases in full, the running phase pro rata */
export function cumulativeAt(f: FourD, t: number) {
  let cost = 0, lines = 0;
  for (let p = 0; p < 4; p++) {
    const k = Math.min(1, Math.max(0, t - p));
    cost += f.phaseCost[p] * k; lines += f.phaseLines[p] * k;
  }
  const all = f.phaseLines.reduce((a, b) => a + b, 0) || 1;
  return { cost, pct: f.total > 0 ? (cost / f.total) * 100 : (lines / all) * 100, basis: f.total > 0 ? "cost" : "lines" as "cost" | "lines" };
}

const KEY = "qtoai.rates.v1";
export function loadRates(): Rates { try { const r = JSON.parse(localStorage.getItem(KEY) || ""); if (r && r.byTrade) return r; } catch { /* none yet */ } return NO_RATES; }
export function saveRates(r: Rates) { try { localStorage.setItem(KEY, JSON.stringify(r)); } catch { /* storage blocked: rates live for this visit only */ } }
