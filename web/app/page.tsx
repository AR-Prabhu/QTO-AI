"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import dynamic from "next/dynamic";
import type { Element, Ledger, Quantity, Status } from "@/lib/types";
import { API, loadJob, listJobs, upload, postReview, NEXT, type JobFiles } from "@/lib/data";

const Viewer3D = dynamic(() => import("@/components/Viewer3D"), { ssr: false });
const STATUS_COLOR: Record<string, string> = { QS_REVIEW: "#f2b134", BLOCKED: "#e5484d", QS_VERIFIED: "#3fbf7f", APPROVED: "#1f9d55", REJECTED: "#8a94a3", AI_DETECTED: "#5aa9ff" };
const SRC_COLOR: Record<string, string> = { EXTRACTED: "#3fbf7f", DERIVED: "#f2b134", RULE: "#5aa9ff", ASSUMED: "#e5484d", USER: "#b48cff" };
const fmt = (v: number, d = 3) => v.toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
type Tab = "element" | "summary" | "issues" | "delta" | "rules" | "audit";

export default function Home() {
  const [job, setJob] = useState<string | null>(null);
  const [jobs, setJobs] = useState<{ job: string; file: string; state: string; created: string }[]>([]);
  const [data, setData] = useState<JobFiles | null>(null);
  const [sel, setSel] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("element");
  const [zoom, setZoom] = useState(1);
  const [by, setBy] = useState("Prabhu A R");
  const [comment, setComment] = useState("");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const q = new URLSearchParams(window.location.search).get("job");
    setJob(q);
    listJobs().then(setJobs);
  }, []);
  useEffect(() => { loadJob(job).then(d => { setData(d); setSel(d?.ledger.elements[0]?.uid ?? null); }); }, [job]);

  const L = data?.ledger;
  useEffect(() => {   // bring the selected element into view on the drawing
    const b = data?.overlay?.boxes.find(x => x.element_uid === sel && x.kind === "occurrence");
    if (b && wrap.current) wrap.current.scrollTo({ left: Math.max(0, b.x * zoom - 200), top: Math.max(0, b.y * zoom - 150), behavior: "smooth" });
  }, [sel, data, zoom]);
  const el = useMemo(() => L?.elements.find(e => e.uid === sel) ?? null, [L, sel]);
  const kpi = useMemo(() => {
    if (!L) return null;
    const t = L.totals, s = (keys: string[]) => keys.reduce((a, k) => a + (t[k] || 0), 0);
    const pending = L.elements.filter(e => !["QS_VERIFIED", "APPROVED"].includes(e.status)).length;
    return {
      structures: Object.keys(L.by_structure).length, elements: L.elements.reduce((a, e) => a + Number(e.nos.value || 0), 0),
      concrete: s(["CONC_F", "CONC_E"]), excavation: s(["EXC_0_3", "EXC_3_6", "EXC_6_9", "EXC_TR"]),
      formwork: s(["FW_F", "FW_P", "FW_B", "FW_S", "FW_C"]), rebar: (t.REBAR || 0) / 1000, pending,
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
    if (it.status === "BLOCKED" && !comment.trim()) { setMsg("BLOCKED item: type the QS resolution comment first"); return; }
    const r = await postReview(job, { target, kind, action, by, comment });
    if (!r.ok) { setMsg(r.error || "failed"); return; }
    const old = it.status;
    it.status = to;
    if (kind === "element") L.quantities.forEach(q => { if (q.element_uid === target && (allowed.includes(q.status) || q.status === old)) q.status = to; });
    L.audit.push({ at: new Date().toISOString().slice(0, 19) + "Z", event: `${action.toUpperCase()} ${kind}`, by, detail: `${target}: ${old} -> ${to}. ${comment}` });
    setData({ ...data!, ledger: { ...L } }); setMsg(`${action} -> ${to}`); setComment("");
  }

  async function onUpload(f: File | undefined) {
    if (!f) return; setBusy(true); setMsg("Uploading...");
    const id = await upload(f);
    if (!id) { setBusy(false); setMsg("Upload failed"); return; }
    for (let i = 0; i < 300; i++) {
      await new Promise(r => setTimeout(r, 1000));
      const s = await fetch(`${API}/api/jobs/${id}`).then(r => r.json());
      setMsg(`Processing: ${s.state}`);
      if (s.state === "DONE") { setJob(id); history.replaceState(null, "", `?job=${id}`); listJobs().then(setJobs); break; }
      if (s.state === "FAILED") { setMsg(`Failed: ${s.error}`); break; }
    }
    setBusy(false);
  }

  if (!L || !kpi) return <main className="loading">Loading ledger... {API ? `(API ${API})` : "(demo data)"}</main>;
  const d0 = L.drawings[0];
  const ov = data!.overlay;
  const qs = el ? L.quantities.filter(q => q.element_uid === el.uid) : [];
  const elIssues = el ? L.issues.filter(i => i.element_uid === el.uid) : [];

  return (
    <main className="app">
      <header className="top">
        <div className="brand"><b>QTO-AI</b><span>AI measures · Engine calculates · QS verifies</span></div>
        <div className="dwg">
          <span>{String(d0?.drawing_no?.value ?? "-")}</span><span>Rev {String(d0?.revision?.value ?? "-")}</span>
          <span>{String(d0?.structure?.value ?? "")}</span><span className="muted">{L.source.file}</span>
        </div>
        <div className="actions">
          {API ? (<>
            <select value={job ?? ""} onChange={e => { setJob(e.target.value); history.replaceState(null, "", `?job=${e.target.value}`); }}>
              <option value="" disabled>Select processed drawing</option>
              {jobs.map(j => <option key={j.job} value={j.job}>{j.file} · {j.state}</option>)}
            </select>
            <label className="btn">{busy ? "Working..." : "Upload drawing"}<input type="file" accept=".pdf,.dxf,.dwg" hidden onChange={e => onUpload(e.target.files?.[0])} /></label>
          </>) : <span className="pill">DEMO DATA · synthetic test drawing</span>}
          <a className="btn ghost" href={data!.excel}>Excel</a>
          {data!.pdf && <a className="btn ghost" href={data!.pdf} target="_blank">Marked-up PDF</a>}
        </div>
      </header>

      <section className="kpis">
        {[["Structures", kpi.structures, 0, ""], ["Elements (nos)", kpi.elements, 0, ""], ["Concrete", kpi.concrete, 2, "m³"], ["Excavation", kpi.excavation, 2, "m³"],
          ["Formwork", kpi.formwork, 2, "m²"], ["Rebar", kpi.rebar, 2, "t"], ["Pending QS", kpi.pending, 0, "rows"], ["Errors", kpi.errors, 0, ""],
          ["AI confidence", kpi.conf * 100, 0, "%"], ["Verified qty", kpi.verified * 100, 0, "%"]].map(([k, v, d, u]) => (
          <div key={String(k)} className={`kpi ${k === "Errors" && Number(v) > 0 ? "bad" : ""}`}><small>{k}</small><b>{fmt(Number(v), Number(d))}</b><i>{u}</i></div>))}
      </section>

      <section className="grid">
        <div className="panel drawing">
          <div className="ptitle">Drawing intelligence <span className="muted">click an element · boxes coloured by QS status</span>
            <input type="range" min={0.6} max={2.5} step={0.1} value={zoom} onChange={e => setZoom(Number(e.target.value))} /></div>
          <div className="dwgwrap" ref={wrap}>
            {ov && data!.image ? (
              <div style={{ position: "relative", width: ov.width * zoom, height: ov.height * zoom }}>
                <img src={data!.image} width={ov.width * zoom} height={ov.height * zoom} alt="drawing" />
                <svg viewBox={`0 0 ${ov.width} ${ov.height}`} width={ov.width * zoom} height={ov.height * zoom} style={{ position: "absolute", inset: 0 }}>
                  {ov.boxes.map((b, i) => {
                    const e = L.elements.find(x => x.uid === b.element_uid); if (!e) return null;
                    const on = e.uid === sel;
                    if (b.kind === "occurrence") return (
                      <g key={i} onClick={() => { setSel(e.uid); setTab("element"); }} style={{ cursor: "pointer" }}>
                        <rect x={b.x} y={b.y} width={b.w} height={b.h} fill={on ? "rgba(90,169,255,.18)" : "rgba(0,0,0,0.01)"} stroke={STATUS_COLOR[e.status]} strokeWidth={on ? 3 : 1.6} />
                        {on && <text x={b.x + 2} y={b.y - 3} fontSize={10} fill="#1f3864" fontWeight={700}>{e.mark}{e.parent_mark ? "/" + e.parent_mark : ""} #{b.n}</text>}
                      </g>);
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
                <i style={{ background: STATUS_COLOR[e.status] }} />{e.mark}{e.parent_mark ? `/${e.parent_mark}` : ""} × {Number(e.nos.value)}
              </button>))}
          </div>
        </div>

        <div className="side">
          <div className="panel p3d"><div className="ptitle">3D build-up <span className="muted">{el ? `${el.mark} family · drag to rotate` : ""}</span></div>
            <Viewer3D ledger={L} selected={el} /></div>
          <div className="panel tabs">
            <nav>{(["element", "summary", "issues", "delta", "rules", "audit"] as Tab[]).map(t =>
              <button key={t} className={tab === t ? "on" : ""} onClick={() => setTab(t)}>{t === "delta" ? "revision Δ" : t}{t === "issues" && L.issues.length ? ` (${L.issues.length})` : ""}</button>)}</nav>
            <div className="tabbody">
              {tab === "element" && el && (<div>
                <div className="elhead">
                  <h3>{el.mark}{el.parent_mark ? ` on ${el.parent_mark}` : ""} <small>{el.element_type}</small></h3>
                  <span className="status" style={{ background: STATUS_COLOR[el.status] }}>{el.status}</span>
                  <span className="pill">conf {Math.round(el.confidence * 100)}%</span>
                </div>
                <table className="t"><thead><tr><th>Dim</th><th>Value</th><th>Source</th><th>Read as / reference</th></tr></thead><tbody>
                  <tr><td>NOS</td><td><b>{Number(el.nos.value)}</b></td><td><span className="src" style={{ background: SRC_COLOR[el.nos.source.kind] }}>{el.nos.source.kind}</span></td><td>{el.nos.source.text}</td></tr>
                  {Object.entries(el.dims).map(([k, d]) => (<tr key={k}><td>{k}</td><td><b>{d.value === null ? "—" : String(d.value)}</b> {d.unit}</td>
                    <td><span className="src" style={{ background: SRC_COLOR[d.source.kind] }}>{d.source.kind}</span></td><td>{d.source.text ? `"${d.source.text}" · ` : ""}{d.source.ref}</td></tr>))}
                </tbody></table>
                {el.notes.map((n, i) => <div key={i} className="note">{n}</div>)}
                {elIssues.map((i, k) => <div key={k} className={`iss ${i.severity}`}>{i.severity} · {i.code}: {i.message}</div>)}
                <div className="review">
                  <input value={by} onChange={e => setBy(e.target.value)} placeholder="QS name" />
                  <input value={comment} onChange={e => setComment(e.target.value)} placeholder="Comment / resolution (required for BLOCKED)" />
                  {["verify", "approve", "reject", "reopen"].map(a => <button key={a} className={`btn ${a}`} onClick={() => act("element", el.uid, a)}>{a}</button>)}
                  {msg && <span className="muted">{msg}</span>}
                </div>
                <table className="t q"><thead><tr><th>Trade</th><th>Qty</th><th>BOQ</th><th>Calculation (traceable)</th><th>Status</th><th></th></tr></thead><tbody>
                  {qs.map(q => (<tr key={q.uid}><td>{L.trades[q.trade]?.label}</td><td className="r"><b>{fmt(q.value)}</b> {q.unit}</td><td className="code">{q.boq_code}</td>
                    <td><div className="f">{q.formula}</div><div className="s">{q.substituted}</div>{q.rule_refs.length > 0 && <div className="rr">{q.rule_refs.join(" · ")}</div>}</td>
                    <td><span className="status" style={{ background: STATUS_COLOR[q.status] }}>{q.status}</span></td>
                    <td><button className="mini" onClick={() => act("quantity", q.uid, "verify")}>✓</button></td></tr>))}
                </tbody></table>
              </div>)}
              {tab === "summary" && (<div>
                <table className="t"><thead><tr><th>Trade</th><th>BOQ code</th><th className="r">Calculated</th><th className="r">QS verified</th><th>Unit</th></tr></thead><tbody>
                  {Object.entries(L.totals).map(([k, v]) => {
                    const ver = L.quantities.filter(q => q.trade === k && ["QS_VERIFIED", "APPROVED"].includes(q.status)).reduce((a, q) => a + q.value, 0);
                    return (<tr key={k}><td>{L.trades[k].label}</td><td className="code">{L.trades[k].boq_code}</td><td className="r">{fmt(v)}</td>
                      <td className="r"><div className="bar"><span style={{ width: `${Math.min(100, (ver / (v || 1)) * 100)}%` }} /></div>{fmt(ver)}</td><td>{L.trades[k].unit}</td></tr>);
                  })}</tbody></table>
                <h4>Structure-wise</h4>
                {Object.entries(L.by_structure).map(([s, t]) => <div key={s} className="note"><b>{s}</b> — concrete {fmt((t.CONC_F || 0) + (t.CONC_E || 0))} m³ · excavation {fmt((t.EXC_0_3 || 0) + (t.EXC_3_6 || 0) + (t.EXC_6_9 || 0) + (t.EXC_TR || 0))} m³ · rebar {fmt((t.REBAR || 0) / 1000)} t</div>)}
              </div>)}
              {tab === "issues" && (<div>{L.issues.length === 0 && <div className="note">No issues.</div>}
                {L.issues.map((i, k) => <div key={k} className={`iss ${i.severity}`} onClick={() => { if (i.element_uid) { setSel(i.element_uid); setTab("element"); } }}>{i.severity} · {i.code}: {i.message}</div>)}</div>)}
              {tab === "delta" && (data!.delta ? (<div>
                <div className="note">{data!.delta.old.file} → {data!.delta.new.file}</div>
                <table className="t"><thead><tr><th>Change</th><th>Element</th><th>Field</th><th>Old</th><th>New</th></tr></thead><tbody>
                  {data!.delta.element_changes.map((c, k) => <tr key={k}><td><span className={`chg ${c.change}`}>{c.change}</span></td><td>{c.element}</td><td>{c.field || c.note}</td><td>{String(c.old ?? "")}</td><td>{String(c.new ?? "")}</td></tr>)}
                </tbody></table>
                <table className="t"><thead><tr><th>Trade</th><th className="r">Old</th><th className="r">New</th><th className="r">Net BOQ impact</th></tr></thead><tbody>
                  {Object.values(data!.delta.trade_changes).map(t => <tr key={t.label}><td>{t.label}</td><td className="r">{fmt(t.old)}</td><td className="r">{fmt(t.new)}</td>
                    <td className={`r ${t.delta > 0 ? "up" : t.delta < 0 ? "down" : ""}`}>{t.delta > 0 ? "+" : ""}{fmt(t.delta)} {t.unit}</td></tr>)}
                </tbody></table></div>) : <div className="note">No previous revision compared for this drawing.</div>)}
              {tab === "rules" && (<table className="t"><thead><tr><th>Rule</th><th>Value</th><th>Origin</th><th>Spec clause</th></tr></thead><tbody>
                {Object.values(L.rules.rules).map(r => <tr key={r.id}><td>{r.id}<div className="s">{r.description}</div></td><td>{String(r.value)} {r.unit}</td><td>{r.origin}</td><td className="muted">{r.clause || "— not provided (never invented)"}</td></tr>)}
              </tbody></table>)}
              {tab === "audit" && (<table className="t"><tbody>{L.audit.map((a, k) => <tr key={k}><td>{a.at}</td><td>{a.event}</td><td>{a.by}</td><td>{a.detail}</td></tr>)}</tbody></table>)}
            </div>
          </div>
        </div>
      </section>
      <footer className="foot">{L.engine} · rules {L.rules.version} · processed {L.processed_at} · sha256 {L.source.sha256.slice(0, 16)}… · quantities are CALCULATED until a QS verifies them</footer>
    </main>
  );
}
