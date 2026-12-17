"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import type { Ledger } from "@/lib/types";
import { t as tr, tradeLabel, type Lang } from "@/lib/i18n";
import { PHASES, phaseName, build4D, cumulativeAt, loadRates, saveRates, type Rates, type Sens } from "@/lib/cost";

const money = (v: number, c: string) => `${c} ${v.toLocaleString("en-US", { maximumFractionDigits: 0 })}`;

/** subtle tick on phase change; only when the user turned sound on */
function tick(on: boolean) {
  if (!on) return;
  try {
    const A = (window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext);
    const a = new A(), o = a.createOscillator(), g = a.createGain();
    o.frequency.value = 880; g.gain.value = 0.03; o.connect(g); g.connect(a.destination);
    o.start(); g.gain.exponentialRampToValueAtTime(0.0001, a.currentTime + 0.12); o.stop(a.currentTime + 0.13);
  } catch { /* audio not allowed */ }
}

/** 4D scrubber + live cumulative cost; `t` (0..4) is shared with the 3D viewer, null = normal build-up view */
export default function FourD({ ledger, lang, t, setT, sound }: { ledger: Ledger; lang: Lang; t: number | null; setT: (v: number | null) => void; sound: boolean }) {
  const [rates, setRates] = useState<Rates>({ currency: "AED", byTrade: {} });
  const [sens, setSens] = useState<Sens>({ steelPct: 0, concPct: 0, materialShare: 0.65 });
  const [playing, setPlaying] = useState(false);
  const [edit, setEdit] = useState(false);
  const [draft, setDraft] = useState<Rates | null>(null);
  const tRef = useRef(t); tRef.current = t;
  const lastPhase = useRef(0);

  useEffect(() => { setRates(loadRates()); }, []);
  const f = useMemo(() => build4D(ledger, rates, sens), [ledger, rates, sens]);
  const pos = t ?? 4;
  const cum = cumulativeAt(f, pos);
  const curPhase = Math.min(4, Math.floor(pos) + (pos % 1 > 0 ? 1 : 0)) || 0;

  useEffect(() => { if (curPhase !== lastPhase.current) { tick(sound); lastPhase.current = curPhase; } }, [curPhase, sound]);

  // play: 3 s per phase, from the current position (restarts from 0 at the end)
  useEffect(() => {
    if (!playing) return;
    let raf = 0, prev = performance.now();
    if ((tRef.current ?? 4) >= 4) setT(0);
    const step = (now: number) => {
      const v = Math.min(4, (tRef.current ?? 0) + (now - prev) / 3000); prev = now;
      setT(v); if (v >= 4) { setPlaying(false); return; } raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step); return () => cancelAnimationFrame(raf);
  }, [playing, setT]);

  const trades = Object.keys(ledger.totals);
  return (
    <div className="fourd">
      <div className="fd-row">
        <button className="fd-play" onClick={() => setPlaying(p => !p)} title={tr(playing ? "pause" : "play", lang)}>{playing ? "❚❚" : "▶"}</button>
        <input className="fd-range" type="range" min={0} max={4} step={0.01} value={pos} aria-label="4D phase"
          onChange={e => { setPlaying(false); setT(Number(e.target.value)); }} />
        <button className="fd-mini" onClick={() => { setPlaying(false); setT(null); }} title="exit 4D">✕</button>
      </div>
      <div className="fd-phases">
        {PHASES.map(p => {
          const k = Math.min(1, Math.max(0, pos - (p.n - 1)));
          return (<button key={p.n} className={`fd-ph ${k >= 1 ? "done" : k > 0 ? "run" : ""}`} onClick={() => { setPlaying(false); setT(p.n); }}
            title={lang === "ta" ? p.scope_ta : p.scope_en}>
            <i style={{ width: `${k * 100}%` }} /><b>{p.n}</b> {phaseName(p, lang)}
            <small>{f.phaseLines[p.n - 1] ? (f.total > 0 ? money(f.phaseCost[p.n - 1], rates.currency) : `${f.phaseLines[p.n - 1]} ${tr("rows", lang)}`) : tr("noitems", lang)}</small>
          </button>);
        })}
      </div>
      <div className="fd-read">
        <div><small>{tr("cost", lang)}</small><b>{f.total > 0 ? money(cum.cost, rates.currency) : "—"}</b></div>
        <div className="fd-prog"><small>{tr("progress", lang)} ({cum.basis === "cost" ? "by cost" : "by lines"})</small>
          <div className="bar"><span style={{ width: `${cum.pct}%` }} /></div><b>{cum.pct.toFixed(1)}%</b></div>
        <button className="btn ghost" onClick={() => { setDraft(JSON.parse(JSON.stringify(rates))); setEdit(true); }}>{tr("rates", lang)}</button>
      </div>
      {f.total === 0 && <div className="muted">{tr("norates", lang)}</div>}
      {f.total > 0 && f.unpriced.length > 0 && <div className="muted">Unpriced: {f.unpriced.map(k => tradeLabel(k, ledger.trades[k]?.label ?? k, lang)).join(" · ")}</div>}
      <div className="fd-sens">
        <label>{tr("steel", lang)} {sens.steelPct > 0 ? "+" : ""}{sens.steelPct}%<input type="range" min={-30} max={30} step={1} value={sens.steelPct} onChange={e => setSens({ ...sens, steelPct: Number(e.target.value) })} /></label>
        <label>{tr("conc", lang)} {sens.concPct > 0 ? "+" : ""}{sens.concPct}%<input type="range" min={-30} max={30} step={1} value={sens.concPct} onChange={e => setSens({ ...sens, concPct: Number(e.target.value) })} /></label>
        <label>{tr("matshare", lang)} {Math.round(sens.materialShare * 100)}%<input type="range" min={0} max={1} step={0.05} value={sens.materialShare} onChange={e => setSens({ ...sens, materialShare: Number(e.target.value) })} /></label>
      </div>

      {edit && draft && (<div className="palette" onClick={() => setEdit(false)}><div className="pbox info" onClick={e => e.stopPropagation()}>
        <h3>{tr("rates", lang)}</h3>
        <p className="muted">{tr("norates", lang)}. Steel / concrete sliders change only the material share of these rates.</p>
        <label className="rrow">{tr("currency", lang)} <input value={draft.currency} onChange={e => setDraft({ ...draft, currency: e.target.value.slice(0, 5) })} /></label>
        <div className="rgrid">{trades.map(k => (
          <label key={k} className="rrow"><span>{tradeLabel(k, ledger.trades[k].label, lang)}<em className="code"> {ledger.trades[k].boq_code}</em></span>
            <input type="number" min={0} step="any" value={draft.byTrade[k] ?? ""} placeholder={`per ${ledger.trades[k].unit}`}
              onChange={e => { const v = e.target.value === "" ? undefined : Number(e.target.value); const b = { ...draft.byTrade }; if (v === undefined) delete b[k]; else b[k] = v; setDraft({ ...draft, byTrade: b }); }} /></label>))}
        </div>
        <div className="review"><button className="btn" onClick={() => { setRates(draft); saveRates(draft); setEdit(false); }}>{tr("save", lang)}</button>
          <button className="btn ghost" onClick={() => setEdit(false)}>{tr("close", lang)}</button></div>
      </div></div>)}
    </div>
  );
}
