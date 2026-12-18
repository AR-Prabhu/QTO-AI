"use client";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import dynamic from "next/dynamic";
import type { Element, Quantity, Ledger } from "@/lib/types";
import { API, loadJob, listJobs, jobStatus, upload, postReview, NEXT, STAGES, detectCloud, canUpload, setAccessKey, KEY_REQUIRED, type JobFiles, type JobInfo } from "@/lib/data";

const Viewer3D = dynamic(() => import("@/components/Viewer3D"), { ssr: false });
import FourD from "@/components/FourD";
import Tolerance from "@/components/Tolerance";
import { t as tx, tradeLabel, typeLabel, type Lang } from "@/lib/i18n";
import { build4D, loadRates, PHASES, phaseName } from "@/lib/cost";
import { rowValue, elementRefs, qtyFromRows, exportLbdXlsx } from "@/lib/lbd";
const STATUS_COLOR: Record<string, string> = { QS_REVIEW: "#f2b134", BLOCKED: "#e5484d", QS_VERIFIED: "#3fbf7f", APPROVED: "#1f9d55", REJECTED: "#8a94a3", AI_DETECTED: "#5aa9ff" };
const SRC_COLOR: Record<string, string> = { EXTRACTED: "#3fbf7f", DERIVED: "#f2b134", RULE: "#5aa9ff", ASSUMED: "#e5484d", USER: "#b48cff" };
const fmt = (v: number, d = 3) => v.toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
type Tab = "element" | "lbd" | "qto" | "cover" | "qa" | "summary" | "delta" | "rules" | "audit";
const TABS: [Tab, string][] = [["element", "t_element"], ["lbd", "t_lbd"], ["qto", "t_qto"], ["cover", "t_cover"], ["qa", "t_qa"], ["summary", "t_summary"], ["delta", "t_delta"], ["rules", "t_rules"], ["audit", "t_audit"]];
type Theme = "dark-cyber" | "executive-gold";
const pref = (k: string, d: string) => { try { return localStorage.getItem(k) || d; } catch { return d; } };
const setPref = (k: string, v: string) => { try { localStorage.setItem(k, v); } catch { /* storage blocked */ } };

const baseName = (L: Ledger) => String(L.drawings[0]?.drawing_no?.value ?? L.source.file).replace(/[^\w.-]+/g, "_");
function downloadText(name: string, text: string, type: string) {
  const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([text], { type })); a.download = name;
  document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
/** one line per quantity with element, dims and formula - opens in Excel */
function toCsv(L: Ledger) {
  const esc = (v: unknown) => { const s = v === null || v === undefined ? "" : String(v); return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
  const em = Object.fromEntries(L.elements.map(e => [e.uid, e]));
  const head = ["drawing", "element", "parent", "type", "nos", "L", "W", "T", "trade", "label", "boq_code", "qty", "unit", "status", "formula", "substituted"];
  const lines = L.quantities.map(q => { const e = em[q.element_uid]; const d = (k: string) => e.dims[k]?.value ?? "";
    return [e.drawing_no, e.mark, e.parent_mark ?? "", e.element_type, e.nos.value, d("L"), d("W"), d("T"), q.trade, L.trades[q.trade].label, q.boq_code ?? "", q.value, q.unit, q.status, q.formula, q.substituted].map(esc).join(","); });
  return "\uFEFF" + [head.join(","), ...lines].join("\r\n");
}

/** animated number: counts up when the value changes */
function Count({ v, d }: { v: number; d: number }) {
  const [x, setX] = useState(0);
  useEffect(() => {
    const t0 = performance.now(), from = 0; let raf = 0;
    const f = () => { const k = Math.min(1, (performance.now() - t0) / 900); setX(from + (v - from) * (1 - Math.pow(1 - k, 3))); if (k < 1) raf = requestAnimationFrame(f); };
    f(); return () => cancelAnimationFrame(raf);
  }, [v]);
  return <>{fmt(x, d)}</>;
}
const STICK: Record<string, string> = { AI_DETECTED: "AI", QS_REVIEW: "REVIEW", BLOCKED: "BLOCKED", QS_VERIFIED: "QS ✓", APPROVED: "APPROVED", REJECTED: "REJ" };

export default function Home() {
  const [job, setJob] = useState<string | null>(null);
  const [jobs, setJobs] = useState<JobInfo[]>([]);
  const [data, setData] = useState<JobFiles | null>(null);
  const [sel, setSel] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("element");
  const [zoom, setZoom] = useState(1);
  const [by, setBy] = useState("Prabhu A R");
  const [comment, setComment] = useState("");
  const [msg, setMsg] = useState("");
  const [proc, setProc] = useState<JobInfo | null>(null);
  const [flash, setFlash] = useState<string | null>(null);
  const [qf, setQf] = useState({ text: "", trade: "", status: "" });
  const [stickers, setStickers] = useState(true);
  const [scan, setScan] = useState(0);
  const [pal, setPal] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  const [boot, setBoot] = useState(true);
  const [dropOn, setDropOn] = useState(false);
  const [addInfo, setAddInfo] = useState(false);
  // v0.5: theme, language, 4D position (null = normal view), sound (off by default), spoken brief
  const [theme, setTheme] = useState<Theme>("dark-cyber");
  const [lang, setLang] = useState<Lang>("en");
  const [t4, setT4] = useState<number | null>(null);
  const [sound, setSound] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [flags, setFlags] = useState<Record<string, boolean>>({});   // QA issues flagged for follow-up (this session)
  const [sidePanel, setSidePanel] = useState<"4d" | "tol">("4d");
  const T = (k: string) => tx(k, lang);
  const TL = (k: string) => tradeLabel(k, data?.ledger.trades[k]?.label ?? k, lang);
  useEffect(() => { setTheme(pref("qtoai.theme", "dark-cyber") as Theme); setLang(pref("qtoai.lang", "en") as Lang); }, []);
  useEffect(() => { document.documentElement.dataset.theme = theme; setPref("qtoai.theme", theme); }, [theme]);
  useEffect(() => { document.documentElement.lang = lang; setPref("qtoai.lang", lang); }, [lang]);
  useEffect(() => () => { try { speechSynthesis.cancel(); } catch { /* no speech */ } }, []);
  const wrap = useRef<HTMLDivElement>(null);
  const drag = useRef<{ x: number; y: number; l: number; t: number } | null>(null);

  const [cloud, setCloud] = useState(false);
  useEffect(() => { setJob(new URLSearchParams(window.location.search).get("job")); detectCloud().then(c => { setCloud(c); listJobs().then(setJobs); }); }, []);
  const up = !!API || cloud;
  useEffect(() => { loadJob(job).then(d => { setData(d); setSel(d?.ledger.elements[0]?.uid ?? null); setScan(s => s + 1); }); }, [job]);
  useEffect(() => { const i = setInterval(() => setTick(t => t + 1), 3800); const b = setTimeout(() => setBoot(false), 2300); return () => { clearInterval(i); clearTimeout(b); }; }, []);
  useEffect(() => {
    const k = (ev: KeyboardEvent) => {
      if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === "k") { ev.preventDefault(); setPal(p => p === null ? "" : null); }
      if (ev.key === "Escape") setPal(null);
    };
    window.addEventListener("keydown", k); return () => window.removeEventListener("keydown", k);
  }, []);

  const L = data?.ledger;
  const ov = data?.overlay ?? null;
  const el = useMemo(() => L?.elements.find(e => e.uid === sel) ?? null, [L, sel]);

  const scrollTo = useCallback((x: number, y: number) => {
    wrap.current?.scrollTo({ left: Math.max(0, x * zoom - 220), top: Math.max(0, y * zoom - 160), behavior: "smooth" });
  }, [zoom]);
  useEffect(() => {
    const b = ov?.boxes.find(x => x.element_uid === sel && x.kind === "occurrence");
    if (b) scrollTo(b.x, b.y);
  }, [sel, ov, scrollTo]);

  // Ctrl/Alt + wheel zoom around the cursor, drag to pan
  const onWheel = (ev: React.WheelEvent) => {
    if (!ev.ctrlKey && !ev.metaKey && !ev.altKey) return;
    ev.preventDefault();
    const w = wrap.current!; const r = w.getBoundingClientRect();
    const px = (w.scrollLeft + ev.clientX - r.left) / zoom, py = (w.scrollTop + ev.clientY - r.top) / zoom;
    const z = Math.min(4, Math.max(0.4, zoom * (ev.deltaY < 0 ? 1.15 : 1 / 1.15)));
    setZoom(z);
    requestAnimationFrame(() => { w.scrollLeft = px * z - (ev.clientX - r.left); w.scrollTop = py * z - (ev.clientY - r.top); });
  };
  const onDown = (ev: React.MouseEvent) => { const w = wrap.current!; drag.current = { x: ev.clientX, y: ev.clientY, l: w.scrollLeft, t: w.scrollTop }; };
  const onMove = (ev: React.MouseEvent) => { const d = drag.current; if (!d) return; const w = wrap.current!; w.scrollLeft = d.l - (ev.clientX - d.x); w.scrollTop = d.t - (ev.clientY - d.y); };
  const onUp = () => { drag.current = null; };

  const kpi = useMemo(() => {
    if (!L) return null;
    const t = L.totals, s = (keys: string[]) => keys.reduce((a, k) => a + (t[k] || 0), 0);
    return {
      elements: L.elements.reduce((a, e) => a + Number(e.nos.value || 0), 0),
      concrete: s(["CONC_F", "CONC_E"]), excavation: s(["EXC_0_3", "EXC_3_6", "EXC_6_9", "EXC_TR"]),
      formwork: s(["FW_F", "FW_P", "FW_B", "FW_S", "FW_C"]), rebar: (t.REBAR || 0) / 1000,
      pending: L.elements.filter(e => !["QS_VERIFIED", "APPROVED"].includes(e.status)).length,
      blocked: L.elements.filter(e => e.status === "BLOCKED").length,
      errors: L.issues.filter(i => i.severity === "ERROR").length,
      conf: L.elements.reduce((a, e) => a + e.confidence, 0) / Math.max(1, L.elements.length),
      verified: L.quantities.filter(q => ["QS_VERIFIED", "APPROVED"].includes(q.status)).length / Math.max(1, L.quantities.length),
    };
  }, [L]);

  async function act(kind: "element" | "quantity", target: string, action: string) {
    if (!L) return;
    const items: (Element | Quantity)[] = kind === "element" ? L.elements : L.quantities;
    const it = items.find(x => x.uid === target); if (!it) return;
    const [to, allowed] = NEXT[action];
    if (!allowed.includes(it.status)) { setMsg(`Cannot ${action} from ${it.status}`); return; }
    if (it.status === "BLOCKED" && !comment.trim()) { setMsg("BLOCKED: type the QS resolution comment first"); return; }
    const r = await postReview(job, { target, kind, action, by, comment });
    if (!r.ok) { setMsg(r.error || "failed"); return; }
    const old = it.status; it.status = to;
    if (kind === "element") L.quantities.forEach(q => { if (q.element_uid === target && (allowed.includes(q.status) || q.status === old)) q.status = to; });
    L.audit.push({ at: new Date().toISOString().slice(0, 19) + "Z", event: `${action.toUpperCase()} ${kind}`, by, detail: `${target}: ${old} -> ${to}. ${comment}` });
    setData({ ...data!, ledger: { ...L } }); setMsg(`${action} → ${to}`); setComment("");
  }

  async function onUpload(files: FileList | null) {
    if (!files?.length) return;
    let last: string | null = null;
    for (const f of Array.from(files)) {
      setProc({ job: "", file: f.name, state: "UPLOADING", created: "", stage: "QUEUED" });
      if (cloud && KEY_REQUIRED && !(() => { try { return localStorage.getItem("qtoai.key"); } catch { return ""; } })()) {
        const k = window.prompt?.("Access key for this QTO-AI site") || ""; if (k) setAccessKey(k);
      }
      const id = await upload(f, "default", st => setProc({ job: "", file: f.name, state: "RUNNING", created: "", stage: st }));
      if (!id) { setProc({ job: "", file: f.name, state: "FAILED", created: "", error: "upload refused" }); continue; }
      for (let i = 0; i < 600; i++) {
        await new Promise(r => setTimeout(r, 700));
        const s = await jobStatus(id); if (!s) continue;
        setProc(s);
        if (s.state === "DONE" || s.state === "FAILED") break;
      }
      last = id;
    }
    listJobs().then(setJobs);
    if (last) { setJob(last); history.replaceState(null, "", `?job=${last}`); }
    setTimeout(() => setProc(null), 4000);
  }

  const showSection = (e: Element) => {
    const b = ov?.boxes.find(x => x.element_uid === e.uid && x.kind === "section");
    if (b) { scrollTo(b.x, b.y); setFlash(e.uid); setTimeout(() => setFlash(null), 2200); }
  };

  /** "Brief me": one spoken 30-second summary, only when the user presses the button */
  function brief() {
    if (!L || !kpi) return;
    try {
      if (speaking) { speechSynthesis.cancel(); setSpeaking(false); return; }
      const f = build4D(L, loadRates(), { steelPct: 0, concPct: 0, materialShare: 0.65 });
      const errs = L.issues.filter(i => i.severity === "ERROR"), warns = L.issues.filter(i => i.severity === "WARNING");
      const d = String(L.drawings[0]?.drawing_no?.value ?? "this drawing");
      const n = (v: number, dp = 1) => v.toLocaleString("en-US", { maximumFractionDigits: dp });
      const en = `Drawing ${d}. ${kpi.elements} elements measured. Concrete ${n(kpi.concrete)} cubic metres, excavation ${n(kpi.excavation)} cubic metres, formwork ${n(kpi.formwork)} square metres, rebar ${n(kpi.rebar, 2)} tonnes. `
        + (f.total > 0 ? `Priced total ${n(f.total, 0)} ${loadRates().currency}. ` : "")
        + (errs.length ? `${errs.length} errors need QS action, first: ${errs[0].code.replace(/_/g, " ").toLowerCase()}. ` : "No errors. ")
        + (warns.length ? `${warns.length} warnings. ` : "")
        + `${kpi.pending} items still waiting for QS verification. Average AI confidence ${Math.round(kpi.conf * 100)} percent.`;
      const ta = `வரைபடம் ${d}. ${kpi.elements} உறுப்புகள் அளக்கப்பட்டன. கான்கிரீட் ${n(kpi.concrete)} கன மீட்டர், மண் தோண்டுதல் ${n(kpi.excavation)} கன மீட்டர், ஷட்டரிங் ${n(kpi.formwork)} சதுர மீட்டர், கம்பி ${n(kpi.rebar, 2)} டன். `
        + (f.total > 0 ? `மொத்த மதிப்பு ${n(f.total, 0)} ${loadRates().currency}. ` : "")
        + (errs.length ? `${errs.length} பிழைகள் QS கவனிக்க வேண்டும். ` : "பிழைகள் இல்லை. ")
        + `${kpi.pending} உருப்படிகள் சரிபார்ப்புக்கு காத்திருக்கின்றன.`;
      const u = new SpeechSynthesisUtterance(lang === "ta" ? ta : en);
      const voices = speechSynthesis.getVoices();
      const v = voices.find(x => x.lang.startsWith(lang === "ta" ? "ta" : "en"));
      if (v) u.voice = v; else if (lang === "ta") u.text = en;   // no Tamil voice installed: speak English
      u.lang = v?.lang ?? "en-US"; u.rate = 1.02;
      u.onend = u.onerror = () => setSpeaking(false);
      speechSynthesis.cancel(); speechSynthesis.speak(u); setSpeaking(true);
    } catch { setMsg("Speech is not available in this browser"); }
  }

  const onDrop = (ev: React.DragEvent) => { ev.preventDefault(); setDropOn(false); if (canUpload()) onUpload(ev.dataTransfer.files); else setAddInfo(true); };
  if (!L || !kpi) return <main className="loading">Loading ledger… {API ? `(API ${API})` : "(demo)"}</main>;
  const d0 = L.drawings[0];
  const meta = L.meta?.[0] || {};
  const qs = el ? L.quantities.filter(q => q.element_uid === el.uid) : [];
  const elIssues = el ? L.issues.filter(i => i.element_uid === el.uid) : [];
  const emap: Record<string, Element> = Object.fromEntries(L.elements.map(e => [e.uid, e]));
  const qrows = L.quantities.filter(q => (!qf.trade || q.trade === qf.trade) && (!qf.status || q.status === qf.status) &&
    (!qf.text || `${emap[q.element_uid]?.mark} ${emap[q.element_uid]?.parent_mark ?? ""} ${q.boq_code}`.toLowerCase().includes(qf.text.toLowerCase())));
  const sev = ["ERROR", "WARNING", "INFO"];
  const groups = Object.entries(L.issues.reduce<Record<string, typeof L.issues>>((a, i) => { (a[i.code] ||= []).push(i); return a; }, {}))
    .sort((a, b) => sev.indexOf(a[1][0].severity) - sev.indexOf(b[1][0].severity));
  const feed = [
    `${L.elements.length} element families read · ${kpi.elements} nos`,
    ...L.issues.filter(i => i.severity !== "INFO").map(i => `${i.severity} · ${i.code}: ${i.message}`),
    ...Object.entries(L.totals).map(([k, v]) => `${L.trades[k].label} = ${fmt(v)} ${L.trades[k].unit}`),
  ];
  const palItems = pal === null ? [] : [
    ...L.elements.map(e => ({ k: `el:${e.uid}`, t: `${e.mark}${e.parent_mark ? "/" + e.parent_mark : ""} · ${e.element_type}`, go: () => { setSel(e.uid); setTab("element"); } })),
    ...TABS.map(([t, lb]) => ({ k: `tab:${t}`, t: `Open ${T(lb)}`, go: () => setTab(t) })),
    ...Object.keys(L.totals).map(k => ({ k: `tr:${k}`, t: `Filter QTO · ${L.trades[k].label}`, go: () => { setQf({ text: "", status: "", trade: k }); setTab("qto"); } })),
  ].filter(x => x.t.toLowerCase().includes((pal || "").toLowerCase())).slice(0, 12);
  const trades = Object.keys(L.trades).filter(k => L.totals[k] !== undefined);
  const covered = (uid: string, t: string) => L.quantities.find(q => q.element_uid === uid && q.trade === t);
  const missing = L.elements.flatMap(e => Object.values(e.dims).filter(d => d.source.kind === "ASSUMED" || d.value === null).map(d => ({ e, d })));

  return (
    <main className="app" onDragOver={e => { e.preventDefault(); setDropOn(true); }} onDragLeave={e => { if (e.currentTarget === e.target) setDropOn(false); }} onDrop={onDrop}>
      {boot && <div className="boot"><div className="bootcore"><div className="orb"><i /><i /><i /></div><b>QTO-AI</b>
        <div className="bootlines">{["Loading drawing intelligence", "Reading schedules & levels", "Building digital twin", "Ready for QS review"].map((t, i) =>
          <span key={t} style={{ animationDelay: `${0.3 + i * 0.42}s` }}>✓ {t}</span>)}</div></div></div>}
      {dropOn && <div className="dropzone"><div className="holo"><div className="sheet" /><b>Drop drawing PDF / DXF / DWG</b><small>{up ? (cloud ? "processed in memory · nothing stored on the server" : "processed privately on your studio") : "needs the private studio (see Add drawing)"}</small></div></div>}
      {addInfo && <div className="palette" onClick={() => setAddInfo(false)}><div className="pbox info" onClick={e => e.stopPropagation()}>
        <h3>Add your own drawings</h3>
        <p>This file is a <b>viewer only</b> — the drawing-reading engine (Python) is not inside it, so it cannot read a new PDF by itself. Two ways to add drawings:</p>
        <p><b>A · Quick:</b> send the PDF to Claude in your chat → you get back your own result file (same screen, your drawing) to open here.</p>
        <p><b>B · Your own private studio</b> (you add drawings yourself, processed only on your machine / your Codespace):</p>
        <ol><li>GitHub → your repo <b>qto-ai</b> → Code → Codespaces → <b>Create codespace on main</b> (first start ~5 min).</li>
          <li>The studio opens by itself on port 3000 → <b>Add drawing</b> or drag &amp; drop PDFs.</li>
          <li>Or on your own Windows PC: run <code>scripts\studio_windows.bat</code>.</li></ol>
        <button className="btn" onClick={() => setAddInfo(false)}>OK</button></div></div>}
      <header className="top">
        <div className="brand"><div className="logo"><span /></div><b>QTO-AI</b><span>{T("tagline")}</span></div>
        <div className="dwg">
          <span>{String(d0?.drawing_no?.value ?? "-")}</span><span>Rev {String(d0?.revision?.value ?? "-")}</span>
          <span>{String(d0?.structure?.value ?? "")}</span>
          <span className={`tm ${meta.text_mode}`}>{meta.text_mode === "OCR" ? "OCR (SHX/ROMANS)" : meta.text_mode === "SHX_COMMENT" ? "SHX comments" : "Vector text"}</span>
        </div>
        <div className="actions">
          <select value={job ?? (API ? "" : "demo:rev01")} onChange={e => { setJob(e.target.value); history.replaceState(null, "", `?job=${e.target.value}`); }}>
            {API && <option value="" disabled>Select processed drawing</option>}
            {jobs.map(j => <option key={j.job} value={j.job}>{j.drawing_no ? `${j.drawing_no} rev ${j.revision} · ${j.revision_status ?? ""} · ` : ""}{j.file}</option>)}
          </select>
          {up ? <label className="btn add">{T("add")}<input type="file" multiple accept=".pdf,.dxf,.dwg" hidden onChange={e => onUpload(e.target.files)} /></label>
            : <><button className="btn add" onClick={() => setAddInfo(true)}>{T("add")}</button><span className="pill" title="Results produced by the engine for the bundled synthetic test drawings">DEMO</span></>}
          {API && <span className="pill priv" title="Engine runs on this machine only; drawings stay in its data folder">🔒 PRIVATE STUDIO</span>}
          {cloud && <span className="pill priv" title="Drawing is processed in memory and deleted at once; results stay only in this browser tab">🔒 NOT STORED</span>}
          <div className="seg" role="group" aria-label="language">
            <button className={lang === "en" ? "on" : ""} onClick={() => setLang("en")}>EN</button>
            <button className={lang === "ta" ? "on" : ""} onClick={() => setLang("ta")}>தமிழ்</button></div>
          <button className={`themesw ${theme}`} onClick={() => setTheme(th => th === "dark-cyber" ? "executive-gold" : "dark-cyber")}
            title={theme === "dark-cyber" ? "Executive Light / Gold" : "Dark Cyber"} aria-label="theme"><i /></button>
          <button className={`btn ghost ${speaking ? "speaking" : ""}`} onClick={brief}>{speaking ? `■ ${T("stop")}` : `🔊 ${T("brief")}`}</button>
          <button className={`tg ${sound ? "on" : ""}`} onClick={() => setSound(x => !x)} title="phase sound (off by default)">♪ {T("sound")}</button>
          <button className="btn ghost" onClick={() => setPal("")} title="Command palette">⌘K</button>
          <details className="exp no-print"><summary className="btn">⬇ Export</summary><div className="expm">
            <button onClick={() => exportLbdXlsx(L).catch(() => setMsg("Excel export failed"))}>LxBxD measurement (Excel, live formulas)</button>
            {(API || data!.excel.startsWith("blob:")) && <a href={data!.excel} download={`${baseName(L)}_QTO_report.xlsx`}>Full QTO report (Excel: SUMMARY · LxBxD · MEASUREMENT · CALC_LEDGER · QA)</a>}
            {data!.pdf && <a href={data!.pdf} target="_blank">{T("pdf")}</a>}
            <button onClick={() => downloadText(`${baseName(L)}_QTO.csv`, toCsv(L), "text/csv")}>QTO lines (CSV)</button>
            <button onClick={() => downloadText(`${baseName(L)}_ledger.json`, JSON.stringify(L, null, 1), "application/json")}>Full ledger with provenance (JSON)</button>
            <button onClick={() => window.print()}>Print / PDF of this screen</button></div></details>
        </div>
      </header>

      <div className="ticker"><span className="live">LIVE</span><span key={tick} className="tk">{feed[tick % feed.length]}</span></div>
      {pal !== null && (<div className="palette" onClick={() => setPal(null)}>
        <div className="pbox" onClick={e => e.stopPropagation()}>
          <input autoFocus placeholder="Jump to element, trade or view…" value={pal} onChange={e => setPal(e.target.value)}
            onKeyDown={e => { if (e.key === "Enter" && palItems[0]) { palItems[0].go(); setPal(null); } }} />
          {palItems.map(x => <div key={x.k} className="pit" onClick={() => { x.go(); setPal(null); }}>{x.t}</div>)}
        </div></div>)}
      {proc && proc.state !== "DONE" && proc.state !== "FAILED" && <div className="procholo"><div className="sheet scan" /><b>{proc.file}</b><span>{proc.stage || proc.state}…</span></div>}
      {proc && (<section className="proc">
        <b>{proc.file}</b>
        {STAGES.map(s => {
          const idx = STAGES.indexOf(proc.stage || "QUEUED"), me = STAGES.indexOf(s);
          const cls = proc.state === "FAILED" ? "fail" : me < idx || proc.state === "DONE" ? "done" : me === idx ? "run" : "";
          return <span key={s} className={`stg ${cls}`}>{s}</span>;
        })}
        {proc.error && <span className="bad">{proc.error}</span>}
        {proc.state === "DONE" && <span className="ok">✓ {proc.drawing_no} rev {proc.revision} · {proc.revision_status} · {proc.errors} errors</span>}
      </section>)}

      <section className="kpis">
        {[["elements", kpi.elements, 0, ""], ["concrete", kpi.concrete, 2, "m³"], ["excavation", kpi.excavation, 2, "m³"], ["formwork", kpi.formwork, 2, "m²"],
          ["rebar", kpi.rebar, 2, "t"], ["pending", kpi.pending, 0, T("rows")], ["blocked", kpi.blocked, 0, T("rows")], ["errors", kpi.errors, 0, ""],
          ["aiconf", kpi.conf * 100, 0, "%"], ["verified", kpi.verified * 100, 0, "%"]].map(([k, v, d, u]) => (
          <div key={String(k)} className={`kpi ${(k === "errors" || k === "blocked") && Number(v) > 0 ? "bad" : ""}`}><small>{T(String(k))}</small><b><Count v={Number(v)} d={Number(d)} /></b><i>{u}</i></div>))}
      </section>

      <section className="grid">
        <div className="panel drawing">
          <div className="ptitle">{T("drawing")} <span className="muted">{T("draghint")}</span>
            <button className={`tg ${stickers ? "on" : ""}`} onClick={() => setStickers(x => !x)}>{T("stickers")}</button>
            <span className="zoom"><button onClick={() => setZoom(z => Math.max(0.4, z / 1.2))}>−</button>{Math.round(zoom * 100)}%<button onClick={() => setZoom(z => Math.min(4, z * 1.2))}>+</button></span></div>
          <div className="dwgwrap" ref={wrap} onWheel={onWheel} onMouseDown={onDown} onMouseMove={onMove} onMouseUp={onUp} onMouseLeave={onUp}>
            {ov && data!.image ? (
              <div style={{ position: "relative", width: ov.width * zoom, height: ov.height * zoom }}>
                <div key={scan} className="scanbeam" />
                <img src={data!.image} width={ov.width * zoom} height={ov.height * zoom} alt="drawing" draggable={false} />
                <svg viewBox={`0 0 ${ov.width} ${ov.height}`} width={ov.width * zoom} height={ov.height * zoom} style={{ position: "absolute", inset: 0 }}>
                  {ov.boxes.map((b, i) => {
                    if (b.kind.startsWith("issue:")) return <rect key={i} x={b.x - 3} y={b.y - 3} width={b.w + 6} height={b.h + 6} fill="none" stroke={b.kind.endsWith("ERROR") ? "#e5484d" : "#f2b134"} strokeWidth={1.5} strokeDasharray="2 2"><title>{b.dim}</title></rect>;
                    const e = emap[b.element_uid];
                    if (!e) return null;
                    const on = e.uid === sel;
                    if (b.kind === "occurrence") return (
                      <g key={i} onClick={() => { setSel(e.uid); setTab("element"); }} style={{ cursor: "pointer" }}>
                        <rect x={b.x} y={b.y} width={b.w} height={b.h} fill={on ? "rgba(90,169,255,.18)" : "rgba(0,0,0,0.01)"} stroke={STATUS_COLOR[e.status]} strokeWidth={on ? 3 : 1.6} />
                        {(on || (stickers && !e.parent_mark)) && <g className="stk" transform={`translate(${b.x},${b.y - 15})`}>
                          <rect width={46 + 6 * (e.mark.length + (STICK[e.status] || "").length)} height={13} rx={6.5} fill={on ? "#0ea5e9" : "#0f172a"} stroke={STATUS_COLOR[e.status]} />
                          <text x={6} y={9.6} fontSize={8.5} fill="#fff" fontWeight={700}>{e.mark}{e.parent_mark ? "/" + e.parent_mark : ""} · {STICK[e.status] || e.status} · {Math.round(e.confidence * 100)}%</text></g>}
                      </g>);
                    if (b.kind === "section") {
                      if (!on && flash !== e.uid) return null;
                      return <rect key={i} x={b.x} y={b.y} width={b.w} height={b.h} className={flash === e.uid ? "flash" : ""} fill="rgba(180,140,255,.10)" stroke="#8b5cf6" strokeWidth={2} strokeDasharray="6 3" />;
                    }
                    if (!on) return null;
                    const k = b.kind.split(":")[1];
                    return <rect key={i} x={b.x - 2} y={b.y - 2} width={b.w + 4} height={b.h + 4} fill="none" stroke={SRC_COLOR[k] || "#888"} strokeWidth={2} strokeDasharray="4 2" />;
                  })}
                </svg>
              </div>) : <div className="muted pad">No raster preview for this file type (DXF/DWG). Use the element list.</div>}
          </div>
          <div className="ellist">
            {L.elements.map(e => (
              <button key={e.uid} className={e.uid === sel ? "on" : ""} onClick={() => { setSel(e.uid); setTab("element"); }}>
                <i style={{ background: STATUS_COLOR[e.status] }} />{e.mark}{e.parent_mark ? `/${e.parent_mark}` : ""} × {Number(e.nos.value)}{e.section ? <em>§{e.section.id}</em> : null}
              </button>))}
          </div>
        </div>

        <div className="side">
          <div className="panel p3d"><div className="ptitle">{T("twin")} <span className="muted">{T("twinhint")}</span>
              {t4 === null ? <button className="tg fdgo" onClick={() => setT4(0)}>▶ {T("fourd")}</button>
                : <span className="fdtag">{T("fourd")} · {phaseName(PHASES[Math.max(0, Math.min(3, Math.ceil(t4) - 1))], lang)}</span>}</div>
            <Viewer3D ledger={L} selected={el} phase={t4} light={theme === "executive-gold"} tamil={lang === "ta"} onPick={uid => { setSel(uid); setTab("element"); }} />
            <div className="subtabs"><button className={sidePanel === "4d" ? "on" : ""} onClick={() => { setSidePanel("4d"); if (t4 === null) setT4(0); }}>4D build &amp; progress</button>
              <button className={sidePanel === "tol" ? "on" : ""} onClick={() => { setSidePanel("tol"); setT4(null); }}>Tolerance / sensitivity</button></div>
            {sidePanel === "4d" && t4 !== null && <FourD ledger={L} lang={lang} t={t4} setT={setT4} sound={sound} />}
            {sidePanel === "tol" && <Tolerance ledger={L} label={TL} />}</div>
          <div className="panel tabs">
            <nav>{TABS.map(([t, label]) => <button key={t} className={tab === t ? "on" : ""} onClick={() => setTab(t)}>{T(label)}{t === "qa" ? ` (${L.issues.filter(i => i.severity !== "INFO").length})` : ""}</button>)}</nav>
            <div className="tabbody">
              {tab === "element" && el && (<div>
                <div className="elhead">
                  <h3>{el.mark}{el.parent_mark ? ` on ${el.parent_mark}` : ""} <small>{typeLabel(el.element_type, lang)}</small></h3>
                  <span className="status" style={{ background: STATUS_COLOR[el.status] }}>{el.status}</span>
                  <span className="ring" style={{ ["--p" as string]: `${Math.round(el.confidence * 100)}` }}><b>{Math.round(el.confidence * 100)}</b></span>
                  {el.section && <button className="secchip" onClick={() => showSection(el)}>SECTION {el.section.id}-{el.section.id} ↗</button>}
                </div>
                <table className="t"><thead><tr><th>{T("dim")}</th><th>{T("value")}</th><th>{T("source")}</th><th>{T("readas")}</th></tr></thead><tbody>
                  <tr><td>NOS</td><td><b>{Number(el.nos.value)}</b></td><td><span className="src" style={{ background: SRC_COLOR[el.nos.source.kind] }}>{el.nos.source.kind}</span></td><td>{el.nos.source.text}</td></tr>
                  {Object.entries(el.dims).map(([k, d]) => (<tr key={k}><td>{k}</td><td><b>{d.value === null ? "—" : String(d.value)}</b> {d.unit}</td>
                    <td><span className="src" style={{ background: SRC_COLOR[d.source.kind] }}>{d.source.kind}</span></td><td>{d.source.text ? `"${d.source.text}" · ` : ""}{d.source.ref}</td></tr>))}
                </tbody></table>
                {el.section && <div className="note">Section {el.section.id}-{el.section.id} ({el.section.link}): {Object.entries(el.section.levels).map(([k, v]) => `${k} ${v}`).join(" · ")}</div>}
                {el.notes.filter(n => !n.startsWith("Section")).map((n, i) => <div key={i} className="note">{n}</div>)}
                {elIssues.map((i, k) => <div key={k} className={`iss ${i.severity}`}>{i.severity} · {i.code}: {i.message}</div>)}
                <div className="review">
                  <input value={by} onChange={e => setBy(e.target.value)} placeholder="QS name" />
                  <input value={comment} onChange={e => setComment(e.target.value)} placeholder="Comment / resolution (required for BLOCKED)" />
                  {["verify", "approve", "reject", "reopen"].map(a => <button key={a} className={`btn ${a}`} onClick={() => act("element", el.uid, a)}>{T(a)}</button>)}
                  {msg && <span className="muted">{msg}</span>}
                </div>
                <table className="t q"><thead><tr><th>{T("trade")}</th><th>{T("qty")}</th><th>BOQ</th><th>{T("calc")}</th><th>{T("status")}</th><th></th></tr></thead><tbody>
                  {qs.map(q => (<tr key={q.uid}><td>{TL(q.trade)}</td><td className="r"><b>{fmt(q.value)}</b> {q.unit}</td><td className="code">{q.boq_code}</td>
                    <td><div className="f">{q.formula}</div><div className="s">{q.substituted}</div>{q.rule_refs.length > 0 && <div className="rr">{q.rule_refs.join(" · ")}</div>}</td>
                    <td><span className="status" style={{ background: STATUS_COLOR[q.status] }}>{q.status}</span></td>
                    <td><button className="mini" title="verify this quantity" onClick={() => act("quantity", q.uid, "verify")}>✓</button></td></tr>))}
                </tbody></table>
              </div>)}

              {tab === "qto" && (<div>
                <div className="filters">
                  <input placeholder="search mark / BOQ code" value={qf.text} onChange={e => setQf({ ...qf, text: e.target.value })} />
                  <select value={qf.trade} onChange={e => setQf({ ...qf, trade: e.target.value })}><option value="">all trades</option>
                    {Object.keys(L.totals).map(k => <option key={k} value={k}>{TL(k)}</option>)}</select>
                  <select value={qf.status} onChange={e => setQf({ ...qf, status: e.target.value })}><option value="">all status</option>
                    {Object.keys(STATUS_COLOR).map(s => <option key={s}>{s}</option>)}</select>
                  <span className="muted">{qrows.length} rows{qf.trade ? ` · total ${fmt(qrows.reduce((a, q) => a + q.value, 0))} ${L.trades[qf.trade].unit}` : ""}</span>
                </div>
                <table className="t"><thead><tr><th>Element</th><th>NOS</th><th>Trade</th><th className="r">Qty</th><th>Unit</th><th>BOQ code</th><th>Status</th></tr></thead><tbody>
                  {qrows.map(q => { const e = emap[q.element_uid]; return (
                    <tr key={q.uid} className="click" onClick={() => { setSel(e.uid); setTab("element"); }}>
                      <td>{e.mark}{e.parent_mark ? `/${e.parent_mark}` : ""}</td><td>{Number(e.nos.value)}</td><td>{TL(q.trade)}</td>
                      <td className="r">{fmt(q.value)}</td><td>{q.unit}</td><td className="code">{q.boq_code}</td>
                      <td><span className="status" style={{ background: STATUS_COLOR[q.status] }}>{q.status}</span></td></tr>); })}
                </tbody></table></div>)}

              {tab === "lbd" && el && (<div>
                <div className="note">{T("lbdnote")}</div>
                {qs.map(q => { const ref = elementRefs(L, q.element_uid); const chk = qtyFromRows(L, q); return (
                  <div key={q.uid} className="lbd">
                    <div className="lbdh"><b>{TL(q.trade)}</b><span className="code">{q.boq_code}</span><span className="r"><b>{fmt(chk)}</b> {q.unit}</span>
                      <span className={Math.abs(chk - q.value) < 1e-9 ? "ok" : "bad"}>{Math.abs(chk - q.value) < 1e-9 ? "✓ = engine" : `≠ ${fmt(q.value)}`}</span></div>
                    <table className="t lbdt"><thead><tr><th>{T("desc")}</th><th>Nos</th><th>L</th><th>B</th><th>D</th><th>×</th><th>±</th><th>{T("qty")}</th></tr></thead><tbody>
                      {(q.rows ?? []).map((w, i) => (<tr key={i} className={w.sign < 0 ? "neg" : ""}><td>{w.desc}</td>
                        <td className="r">{w.n ?? ""}</td><td className="r">{w.ref ? <i title={`= ${TL(w.ref)}`}>{fmt(ref(w.ref))}</i> : w.L !== null ? fmt(w.L) : ""}</td>
                        <td className="r">{w.B !== null ? fmt(w.B) : ""}</td><td className="r">{w.D !== null ? fmt(w.D) : ""}</td>
                        <td className="r">{w.f !== null ? fmt(w.f, Math.abs(w.f - Math.round(w.f * 1000) / 1000) > 1e-12 ? 4 : 3) : ""}</td>
                        <td className="r">{w.sign < 0 ? "−" : "+"}</td><td className="r"><b>{fmt(rowValue(w, ref))}</b></td></tr>))}
                    </tbody></table></div>); })}
              </div>)}

              {tab === "cover" && (<div>
                <div className="note">Every element × every trade. ● measured · ○ not applicable by element rules{(L.rules.rules.EXCLUDE_TRADES?.value as string[] | undefined)?.length ? ` · excluded by project rule: ${(L.rules.rules.EXCLUDE_TRADES.value as string[]).join(", ")}` : ""}</div>
                <div className="covwrap"><table className="t cov"><thead><tr><th>Element</th>{trades.map(t => <th key={t} title={L.trades[t].label}><span>{TL(t)}</span></th>)}</tr></thead><tbody>
                  {L.elements.map(e => <tr key={e.uid} className="click" onClick={() => { setSel(e.uid); setTab("element"); }}>
                    <td>{e.mark}{e.parent_mark ? `/${e.parent_mark}` : ""}</td>
                    {trades.map(t => { const q = covered(e.uid, t); return <td key={t} className="c" title={q ? `${fmt(q.value)} ${q.unit}` : "n/a"}>{q ? <i className="dot" style={{ background: STATUS_COLOR[q.status] }} /> : <i className="dot off" />}</td>; })}</tr>)}
                </tbody></table></div></div>)}

              {tab === "qa" && (<div>
                <div className="qagrid">
                  {sev.map(s => <div key={s} className={`qacard ${s}`}><b>{L.issues.filter(i => i.severity === s).length}</b><small>{s}</small></div>)}
                  <div className="qacard"><b>{missing.length}</b><small>assumed / missing values</small></div>
                  <div className="qacard"><b>{kpi.blocked}</b><small>blocked elements</small></div>
                </div>
                {meta.reader_notes && meta.reader_notes.length > 0 && <div className="note">Reader: {meta.reader_notes.join(" · ")}</div>}
                {groups.length === 0 && <div className="note">No issues raised by the engine.</div>}
                {groups.map(([code, list]) => (<div key={code} className={`grp ${list[0].severity}`}>
                  <div className="gh">{list[0].severity} · {code} <span className="muted">× {list.length}</span></div>
                  {list.map((i, k) => { const id = `${code}|${i.element_uid}|${k}`; const e = L.elements.find(x => x.uid === i.element_uid);
                    const st = flags[id] ? "FLAGGED" : e && ["QS_VERIFIED", "APPROVED"].includes(e.status) ? "RESOLVED" : e?.status === "REJECTED" ? "REJECTED" : "OPEN";
                    return (<div key={k} className="gi qi">
                      <span className="msg" onClick={() => { if (i.element_uid) { setSel(i.element_uid); setTab("element"); } }}>{i.message}</span>
                      <span className={`ist ${st}`}>{st}</span>
                      {e && <span className="qbtn">
                        <button title="verify the element (QS)" onClick={() => act("element", e.uid, "verify")}>✓ Verify</button>
                        <button title="approve (after verify)" onClick={() => act("element", e.uid, "approve")}>Approve</button>
                        <button title="reject the element" onClick={() => act("element", e.uid, "reject")}>Reject</button>
                        <button className={flags[id] ? "on" : ""} title="flag for follow-up / RFI" onClick={() => setFlags(f => ({ ...f, [id]: !f[id] }))}>⚑ Flag</button></span>}
                    </div>); })}
                </div>))}
                {missing.length > 0 && <><h4>Assumed / missing values</h4>{missing.map(({ e, d }, k) =>
                  <div key={k} className="gi" onClick={() => { setSel(e.uid); setTab("element"); }}>{e.mark}{e.parent_mark ? `/${e.parent_mark}` : ""} · {d.name} = {d.value === null ? "—" : String(d.value)} ({d.source.kind}: {d.source.ref})</div>)}</>}
              </div>)}

              {tab === "summary" && (<div>
                <table className="t"><thead><tr><th>Trade</th><th>BOQ code</th><th className="r">Calculated</th><th className="r">QS verified</th><th className="r">Selected {el ? el.mark : ""}</th><th>Unit</th></tr></thead><tbody>
                  {Object.entries(L.totals).map(([k, v]) => {
                    const ver = L.quantities.filter(q => q.trade === k && ["QS_VERIFIED", "APPROVED"].includes(q.status)).reduce((a, q) => a + q.value, 0);
                    return (<tr key={k}><td>{TL(k)}<div className="s">{lang === "ta" ? L.trades[k].label : ""}</div></td><td className="code">{L.trades[k].boq_code}</td><td className="r">{fmt(v)}</td>
                      <td className="r"><div className="bar"><span style={{ width: `${Math.min(100, (ver / (v || 1)) * 100)}%` }} /></div>{fmt(ver)}</td>
                      <td className="r">{(() => { const q = el && L.quantities.find(x => x.element_uid === el.uid && x.trade === k); return q ? <b className="selq">{fmt(q.value)}</b> : ""; })()}</td><td>{L.trades[k].unit}</td></tr>);
                  })}</tbody></table>
                <h4>Structure-wise</h4>
                {Object.entries(L.by_structure).map(([s, t]) => <div key={s} className="note"><b>{s}</b> — concrete {fmt((t.CONC_F || 0) + (t.CONC_E || 0))} m³ · excavation {fmt((t.EXC_0_3 || 0) + (t.EXC_3_6 || 0) + (t.EXC_6_9 || 0) + (t.EXC_TR || 0))} m³ · rebar {fmt((t.REBAR || 0) / 1000)} t</div>)}
              </div>)}
              {tab === "delta" && (data!.delta ? (<div>
                <div className="note">{data!.delta.old.file} → {data!.delta.new.file}</div>
                <table className="t"><thead><tr><th>Change</th><th>Element</th><th>Field</th><th>Old</th><th>New</th></tr></thead><tbody>
                  {data!.delta.element_changes.map((c, k) => <tr key={k}><td><span className={`chg ${c.change}`}>{c.change}</span></td><td>{c.element}</td><td>{c.field || c.note}</td><td>{String(c.old ?? "")}</td><td>{String(c.new ?? "")}</td></tr>)}
                </tbody></table>
                <table className="t"><thead><tr><th>Trade</th><th className="r">Old</th><th className="r">New</th><th className="r">Net BOQ impact</th></tr></thead><tbody>
                  {Object.values(data!.delta.trade_changes).map(t => <tr key={t.label}><td>{t.label}</td><td className="r">{fmt(t.old)}</td><td className="r">{fmt(t.new)}</td>
                    <td className={`r ${t.delta > 0 ? "up" : t.delta < 0 ? "down" : ""}`}>{t.delta > 0 ? "+" : ""}{fmt(t.delta)} {t.unit}</td></tr>)}
                </tbody></table></div>) : <div className="note">No previous revision of this drawing has been processed.</div>)}
              {tab === "rules" && (<table className="t"><thead><tr><th>Rule</th><th>Value</th><th>Origin</th><th>Spec clause</th></tr></thead><tbody>
                {Object.values(L.rules.rules).map(r => <tr key={r.id}><td>{r.id}<div className="s">{r.description}</div></td><td>{String(r.value)} {r.unit}</td><td>{r.origin}</td><td className="muted">{r.clause || "— not provided (never invented)"}</td></tr>)}
              </tbody></table>)}
              {tab === "audit" && (<table className="t"><tbody>{L.audit.map((a, k) => <tr key={k}><td>{a.at}</td><td>{a.event}</td><td>{a.by}</td><td>{a.detail}</td></tr>)}</tbody></table>)}
            </div>
          </div>
        </div>
      </section>
      <footer className="foot">{L.engine} · rules {L.rules.version} · processed {L.processed_at} · {L.source.file} · sha256 {L.source.sha256.slice(0, 16)}… · quantities stay CALCULATED until a QS verifies them</footer>
    </main>
  );
}
