import type { Ledger, Overlay, Delta, Status } from "./types";

/** API mode when NEXT_PUBLIC_API_URL is set. Otherwise DEMO mode: results the engine actually produced for the bundled
 *  synthetic test drawings (web/public/demo/<set>), review decisions kept in this browser only. */
export const API = process.env.NEXT_PUBLIC_API_URL || "";

/** CLOUD mode: the site has the /api/qto function (Vercel). Drawings are processed in memory and nothing is stored on
 *  the server; results live only in this browser tab. */
export let CLOUD = false;
export let KEY_REQUIRED = false;
export async function detectCloud(): Promise<boolean> {
  if (API || typeof window === "undefined" || location.protocol === "file:") return false;
  try { const r = await fetch("/api/qto", { cache: "no-store" }); if (r.ok) { const j = await r.json(); CLOUD = !!j.ok; KEY_REQUIRED = !!j.key_required; } } catch { /* static demo */ }
  return CLOUD;
}
export const canUpload = () => !!API || CLOUD;
const accessKey = () => { try { return localStorage.getItem("qtoai.key") || ""; } catch { return ""; } };
export const setAccessKey = (k: string) => { try { localStorage.setItem("qtoai.key", k); } catch { /* blocked */ } };
const cloudJobs = new Map<string, { info: JobInfo; files: JobFiles | null }>();

async function cloudProcess(file: File, onStage: (s: string) => void): Promise<string | null> {
  const id = `cloud:${Date.now().toString(36)}`;
  const info: JobInfo = { job: id, file: file.name, state: "RUNNING", created: new Date().toISOString().slice(0, 19) + "Z", stage: "UPLOADING" };
  cloudJobs.set(id, { info, files: null });
  const stage = (st: string) => { info.stage = st; onStage(st); };
  const hdr: Record<string, string> = KEY_REQUIRED ? { "x-qtoai-key": accessKey() } : {};
  let blobUrl: string | null = null;
  try {
    let r: Response;
    if (file.size <= 4 * 1024 * 1024) {
      const fd = new FormData(); fd.append("file", file);
      stage("READING"); r = await fetch("/api/qto", { method: "POST", body: fd, headers: hdr });
    } else {
      const { upload } = await import("@vercel/blob/client");
      const b = await upload(`qto-tmp/${file.name}`, file, { access: "private", handleUploadUrl: "/api/blob", clientPayload: accessKey(), multipart: file.size > 50 * 1024 * 1024 });
      blobUrl = b.url;
      stage("READING"); r = await fetch("/api/qto", { method: "POST", body: JSON.stringify({ url: b.url, name: file.name }), headers: { ...hdr, "Content-Type": "application/json" } });
    }
    stage("CALCULATING");
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `engine error ${r.status}`);
    const out = await r.json();
    stage("EXPORTING");
    // drawing picture is drawn here in the browser; never wait more than 45 s for it (results still open without it)
    const timeout = new Promise<null>(res => setTimeout(() => res(null), 45000));
    const image = file.name.toLowerCase().endsWith(".pdf")
      ? await Promise.race([(await import("./pdfpage")).renderFirstPage(file, out.overlay?.dpi ?? 110, out.overlay?.page ?? 0), timeout]) : null;
    const xbin = Uint8Array.from(atob(out.xlsx_b64), c => c.charCodeAt(0));
    const excel = URL.createObjectURL(new Blob([xbin], { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" }));
    const L = out.ledger as Ledger;
    Object.assign(info, { state: "DONE", stage: "DONE", drawing_no: String(L.drawings[0]?.drawing_no?.value ?? ""), revision: String(L.drawings[0]?.revision?.value ?? ""),
      errors: L.issues.filter(i => i.severity === "ERROR").length });
    cloudJobs.set(id, { info, files: { ledger: L, overlay: image ? out.overlay : null, image, delta: null, excel, pdf: null } });
    return id;
  } catch (e) {
    Object.assign(info, { state: "FAILED", stage: "FAILED", error: (e as Error).message });
    return id;
  } finally {
    if (blobUrl) fetch("/api/blob/delete", { method: "POST", body: JSON.stringify({ url: blobUrl }), headers: { ...hdr, "Content-Type": "application/json" } }).catch(() => {});
  }
}
export const DEMO_SETS = [
  { job: "demo:rev01", file: "TEST_866-PR-009C_foundation_REV01.pdf (with Rev 00 delta)", state: "DONE", created: "" },
  { job: "demo:qa", file: "TEST_QA_faulty_sheet.pdf (deliberate errors)", state: "DONE", created: "" },
  { job: "demo:shx", file: "TEST_SHX_geometry.pdf (ROMANS-style, OCR)", state: "DONE", created: "" },
];

export interface JobFiles { ledger: Ledger; overlay: Overlay | null; image: string | null; delta: Delta | null; excel: string; pdf: string | null }
export interface JobInfo { job: string; file: string; state: string; created: string; stage?: string; drawing_no?: string; revision?: string;
  revision_status?: string; errors?: number; stages?: { stage: string; at: string; detail: string }[]; error?: string }

async function j<T>(url: string): Promise<T | null> {
  try { const r = await fetch(url, { cache: "no-store" }); return r.ok ? ((await r.json()) as T) : null; } catch { return null; }
}

export async function loadJob(job: string | null): Promise<JobFiles | null> {
  if (job && job.startsWith("cloud:")) return cloudJobs.get(job)?.files ?? null;
  if (API && job && !job.startsWith("demo:")) {
    const base = `${API}/api/jobs/${job}`;
    const ledger = await j<Ledger>(`${base}/ledger`);
    if (!ledger) return null;
    return { ledger, overlay: await j<Overlay>(`${base}/files/overlay.json`), image: `${base}/files/page1.png`,
      delta: await j<Delta>(`${base}/files/revision_delta.json`), excel: `${base}/files/QTO_report.xlsx`, pdf: `${base}/files/marked_up.pdf` };
  }
  const set = (job && job.startsWith("demo:") ? job.slice(5) : "rev01");
  const b = `/demo/${set}`;
  const ledger = await j<Ledger>(`${b}/quantity_ledger.json`);
  if (!ledger) return null;
  return { ledger, overlay: await j<Overlay>(`${b}/overlay.json`), image: `${b}/page1.png`, delta: await j<Delta>(`${b}/revision_delta.json`),
    excel: `${b}/QTO_report.xlsx`, pdf: `${b}/marked_up.pdf` };
}

export async function listJobs(): Promise<JobInfo[]> {
  if (CLOUD) return [...[...cloudJobs.values()].map(c => c.info).filter(i => i.state === "DONE").reverse(), ...DEMO_SETS];
  if (!API) return DEMO_SETS;
  return (await j<JobInfo[]>(`${API}/api/jobs`)) || [];
}

export async function jobStatus(job: string): Promise<JobInfo | null> {
  if (job.startsWith("cloud:")) return cloudJobs.get(job)?.info ?? null;
  return API ? j<JobInfo>(`${API}/api/jobs/${job}`) : null;
}

export async function upload(file: File, project = "default", onStage: (s: string) => void = () => {}): Promise<string | null> {
  if (CLOUD) return cloudProcess(file, onStage);
  if (!API) return null;
  const fd = new FormData(); fd.append("file", file);
  const r = await fetch(`${API}/api/drawings?project=${encodeURIComponent(project)}`, { method: "POST", body: fd });
  return r.ok ? (await r.json()).job : null;
}

export async function postReview(job: string | null, body: { target: string; kind: "element" | "quantity"; action: string; by: string; comment: string }):
  Promise<{ ok: boolean; status?: Status; error?: string }> {
  if (!API || !job || job.startsWith("demo:") || job.startsWith("cloud:")) return { ok: true };   // demo / cloud: applied in this browser
  const r = await fetch(`${API}/api/jobs/${job}/review`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok) return { ok: false, error: (await r.json()).detail };
  return { ok: true, status: (await r.json()).status };
}

/** same transition table as the API, so demo mode behaves the same */
export const NEXT: Record<string, [Status, Status[]]> = {
  verify: ["QS_VERIFIED", ["QS_REVIEW", "BLOCKED", "REJECTED"]],
  approve: ["APPROVED", ["QS_VERIFIED"]],
  reject: ["REJECTED", ["QS_REVIEW", "QS_VERIFIED", "BLOCKED", "APPROVED"]],
  reopen: ["QS_REVIEW", ["QS_VERIFIED", "APPROVED", "REJECTED"]],
};
export const STAGES = ["QUEUED", "READING", "INTERPRETING", "CALCULATING", "EXPORTING", "DONE"];
