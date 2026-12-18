export type SourceKind = "EXTRACTED" | "DERIVED" | "RULE" | "ASSUMED" | "USER";
export interface Source { kind: SourceKind; page?: number | null; bbox?: number[] | null; text?: string | null; ref?: string | null; confidence: number }
export interface Dim { name: string; value: number | string | null; unit: string; source: Source }
export interface Occurrence { page: number; bbox: number[]; parent_mark?: string | null }
export type Status = "AI_DETECTED" | "CALCULATED" | "QS_REVIEW" | "QS_VERIFIED" | "APPROVED" | "REJECTED" | "BLOCKED";
export interface Element {
  uid: string; drawing_no: string; structure: string; mark: string; element_type: string; parent_mark?: string | null;
  nos: Dim; dims: Record<string, Dim>; occurrences: Occurrence[]; status: Status; notes: string[]; confidence: number;
  section?: { id: string; title: string; title_bbox: number[]; region: number[]; link: string; levels: Record<string, number> } | null;
}
export interface Quantity {
  uid: string; element_uid: string; trade: string; value: number; unit: string; formula: string; substituted: string;
  inputs: Record<string, unknown>; rule_refs: string[]; boq_code?: string; status: Status;
  rows?: LbdRow[]; dp?: number;
}
/** one LxBxD measurement row: qty = sign x [ref qty] x product of the given values (blank = skipped) */
export interface LbdRow { desc: string; n: number | null; L: number | null; B: number | null; D: number | null; f: number | null; sign: number; ref: string | null; r: number | null }
export interface Issue { severity: "ERROR" | "WARNING" | "INFO"; code: string; message: string; element_uid?: string | null; page?: number | null; bbox?: number[] | null }
export interface Ledger {
  engine: string; processed_at: string; source: { file: string; sha256: string; type: string };
  drawings: { drawing_no?: Dim; revision?: Dim; title?: Dim; scale?: Dim; structure?: Dim; file: string }[];
  rules: { version: string; rules: Record<string, { id: string; value: unknown; unit: string; description: string; origin: string; clause: string }> };
  trades: Record<string, { label: string; unit: string; boq_code: string }>;
  element_library: Record<string, { shape: string; earthwork: string; lean: boolean; pe: boolean; conc: string; fw: string; soffit: boolean; coat: boolean; rebar_density: number }>;
  elements: Element[]; quantities: Quantity[]; issues: Issue[]; totals: Record<string, number>;
  meta: { text_mode?: string; fonts?: string[]; reader_notes?: string[]; sections?: Record<string, unknown> }[];
  by_structure: Record<string, Record<string, number>>; audit: { at: string; event: string; by: string; detail: string }[];
}
export interface OverlayBox { element_uid: string; kind: string; n?: number; dim?: string; x: number; y: number; w: number; h: number }
export interface Overlay { image: string; width: number; height: number; boxes: OverlayBox[] }
export interface Delta {
  old: { file: string }; new: { file: string };
  element_changes: { change: string; element: string; field?: string; old?: unknown; new?: unknown; note?: string }[];
  trade_changes: Record<string, { label: string; boq_code: string; unit: string; old: number; new: number; delta: number }>;
}
