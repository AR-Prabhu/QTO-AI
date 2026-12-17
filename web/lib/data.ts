import type { Ledger, Overlay, Delta, Status } from "./types";

/** API mode when NEXT_PUBLIC_API_URL is set. Otherwise DEMO mode: results the engine actually produced for the bundled
 *  synthetic test drawings (web/public/demo/<set>), review decisions kept in this browser only. */
export const API = process.env.NEXT_PUBLIC_API_URL || "";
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
  if (!API) return DEMO_SETS;
  return (await j<JobInfo[]>(`${API}/api/jobs`)) || [];
}

export async function jobStatus(job: string): Promise<JobInfo | null> { return API ? j<JobInfo>(`${API}/api/jobs/${job}`) : null; }

export async function upload(file: File, project = "default"): Promise<string | null> {
  if (!API) return null;
  const fd = new FormData(); fd.append("file", file);
  const r = await fetch(`${API}/api/drawings?project=${encodeURIComponent(project)}`, { method: "POST", body: fd });
  return r.ok ? (await r.json()).job : null;
}

export async function postReview(job: string | null, body: { target: string; kind: "element" | "quantity"; action: string; by: string; comment: string }):
  Promise<{ ok: boolean; status?: Status; error?: string }> {
  if (!API || !job || job.startsWith("demo:")) return { ok: true };   // demo: caller applies locally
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
