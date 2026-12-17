import type { Ledger, Overlay, Delta, Status } from "./types";

/** API mode when NEXT_PUBLIC_API_URL is set, otherwise demo mode reading /public/demo (review kept in the browser). */
export const API = process.env.NEXT_PUBLIC_API_URL || "";

export interface JobFiles { ledger: Ledger; overlay: Overlay | null; image: string | null; delta: Delta | null; excel: string; pdf: string | null }

async function j<T>(url: string): Promise<T | null> {
  try { const r = await fetch(url, { cache: "no-store" }); return r.ok ? ((await r.json()) as T) : null; } catch { return null; }
}

export async function loadJob(job: string | null): Promise<JobFiles | null> {
  const base = API && job ? `${API}/api/jobs/${job}` : "";
  if (base) {
    const ledger = await j<Ledger>(`${base}/ledger`);
    if (!ledger) return null;
    return { ledger, overlay: await j<Overlay>(`${base}/files/overlay.json`), image: `${base}/files/page1.png`,
      delta: await j<Delta>(`${base}/files/revision_delta.json`), excel: `${base}/files/QTO_report.xlsx`, pdf: `${base}/files/marked_up.pdf` };
  }
  const ledger = await j<Ledger>("/demo/quantity_ledger.json");
  if (!ledger) return null;
  return { ledger, overlay: await j<Overlay>("/demo/overlay.json"), image: "/demo/page1.png", delta: await j<Delta>("/demo/revision_delta.json"),
    excel: "/demo/QTO_report.xlsx", pdf: "/demo/marked_up.pdf" };
}

export async function listJobs(): Promise<{ job: string; file: string; state: string; created: string }[]> {
  if (!API) return [];
  return (await j(`${API}/api/jobs`)) || [];
}

export async function upload(file: File): Promise<string | null> {
  if (!API) return null;
  const fd = new FormData(); fd.append("file", file);
  const r = await fetch(`${API}/api/drawings`, { method: "POST", body: fd });
  return r.ok ? (await r.json()).job : null;
}

export async function postReview(job: string | null, body: { target: string; kind: "element" | "quantity"; action: string; by: string; comment: string }):
  Promise<{ ok: boolean; status?: Status; error?: string }> {
  if (!API || !job) return { ok: true };   // demo: caller applies locally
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
