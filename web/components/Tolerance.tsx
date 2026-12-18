"use client";
import { useMemo, useState } from "react";
import type { Ledger } from "@/lib/types";
import { toleranceTotals } from "@/lib/tolerance";

const f3 = (v: number) => v.toLocaleString("en-US", { minimumFractionDigits: 3, maximumFractionDigits: 3 });

/** ± tolerance on plan dimensions and depth/height -> range of every trade total */
export default function Tolerance({ ledger, label }: { ledger: Ledger; label: (k: string) => string }) {
  const [plan, setPlan] = useState(10), [depth, setDepth] = useState(25);   // mm
  const rows = useMemo(() => {
    const base = toleranceTotals(ledger, 0, 0), hi = toleranceTotals(ledger, plan / 1000, depth / 1000), lo = toleranceTotals(ledger, -plan / 1000, -depth / 1000);
    return Object.keys(ledger.totals).filter(k => k !== "ANCHOR_BOLTS").map(k => ({ k, base: base[k] ?? 0, lo: lo[k] ?? 0, hi: hi[k] ?? 0 }));
  }, [ledger, plan, depth]);
  return (
    <div className="tol">
      <div className="tolc">
        <label>Plan dims L, B ± <b>{plan} mm</b><input type="range" min={0} max={50} step={1} value={plan} onChange={e => setPlan(Number(e.target.value))} /></label>
        <label>Depth / height D ± <b>{depth} mm</b><input type="range" min={0} max={150} step={5} value={depth} onChange={e => setDepth(Number(e.target.value))} /></label>
      </div>
      <table className="t tolt"><thead><tr><th>Trade</th><th className="r">− tol</th><th className="r">as read</th><th className="r">+ tol</th><th className="r">± %</th></tr></thead><tbody>
        {rows.map(r => { const pct = r.base ? Math.max(Math.abs(r.hi - r.base), Math.abs(r.base - r.lo)) / r.base * 100 : 0; return (
          <tr key={r.k}><td>{label(r.k)}</td><td className="r">{f3(r.lo)}</td><td className="r"><b>{f3(r.base)}</b></td><td className="r">{f3(r.hi)}</td>
            <td className="r"><span className={`tp ${pct > 5 ? "hi" : pct > 2 ? "mid" : ""}`}>{pct.toFixed(1)}%</span></td></tr>); })}
      </tbody></table>
      <div className="muted">Every LxBxD row re-run with L/B ± plan tol and D ± depth tol; backfill, disposal and rebar follow their links. Red = trade moves more than 5 %: check those dimensions first.</div>
    </div>
  );
}
