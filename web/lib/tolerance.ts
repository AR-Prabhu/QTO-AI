/** Measurement tolerance: re-run every LxBxD row with plan dims (L, B) changed by dPlan and depth/height (D) by dDepth
 *  (metres), keeping links between trades (backfill / disposal / rebar follow). Shows how sensitive each trade is to
 *  drawing-reading error. No rates involved. */
import type { Ledger, Quantity } from "./types";

const round = (x: number, dp: number) => { const k = 10 ** dp; return Math.sign(x) * Math.round(Math.abs(x) * k + 1e-9) / k; };

function elementTotals(qs: Quantity[], dPlan: number, dDepth: number) {
  const out: Record<string, number> = {};
  let pending = qs.slice();
  for (let pass = 0; pass < 6 && pending.length; pass++) {
    const next: Quantity[] = [];
    for (const q of pending) {
      const rows = q.rows ?? [];
      if (rows.some(r => r.ref && !(r.ref in out) && qs.some(x => x.trade === r.ref))) { next.push(q); continue; }
      let tot = 0;
      for (const r of rows) {
        let v = r.sign;
        if (r.ref) v *= out[r.ref] ?? 0;
        if (r.n !== null) v *= r.n;
        if (r.L !== null && !r.ref) v *= Math.max(0, r.L + dPlan);
        if (r.B !== null) v *= Math.max(0, r.B + dPlan);
        if (r.D !== null) v *= Math.max(0, r.D + dDepth);
        if (r.f !== null) v *= r.f;
        tot += r.r !== null && r.r !== undefined ? round(v, r.r) : v;
      }
      out[q.trade] = round(Math.max(0, tot), q.dp ?? 3);
    }
    pending = next;
  }
  return out;
}

export function toleranceTotals(L: Ledger, dPlan: number, dDepth: number) {
  const byEl: Record<string, Quantity[]> = {};
  L.quantities.forEach(q => { (byEl[q.element_uid] ||= []).push(q); });
  const tot: Record<string, number> = {};
  Object.values(byEl).forEach(qs => { const t = elementTotals(qs, dPlan, dDepth); for (const k in t) tot[k] = (tot[k] || 0) + t[k]; });
  return tot;
}
