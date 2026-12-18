/** LxBxD measurement book: same arithmetic as engine/qtoai/geometry.rows_value and the Excel LxBxD sheet. */
import type { Ledger, LbdRow, Quantity } from "./types";

const round = (x: number, dp: number) => { const k = 10 ** dp; return Math.sign(x) * Math.round(Math.abs(x) * k + 1e-9) / k; };

export function rowValue(r: LbdRow, refQty: (trade: string) => number) {
  let v = r.sign;
  if (r.ref) v *= refQty(r.ref);
  for (const k of ["n", "L", "B", "D", "f"] as const) if (r[k] !== null && r[k] !== undefined) v *= r[k] as number;
  return r.r !== null && r.r !== undefined ? round(v, r.r) : v;
}

export function elementRefs(L: Ledger, elementUid: string) {
  const m: Record<string, number> = {};
  L.quantities.filter(q => q.element_uid === elementUid).forEach(q => { m[q.trade] = q.value; });
  return (t: string) => m[t] ?? 0;
}

export function qtyFromRows(L: Ledger, q: Quantity) {
  const ref = elementRefs(L, q.element_uid);
  return round((q.rows ?? []).reduce((a, r) => a + rowValue(r, ref), 0), q.dp ?? 3);
}

/** Excel export with live formulas (runs in the browser; works in the offline demo file too). */
export async function exportLbdXlsx(L: Ledger) {
  const XLSX = await import("xlsx");
  const aoa: (string | number | null | { f: string })[][] = [];
  const merges: string[] = [];
  const title = `LxBxD MEASUREMENT - ${L.source.file} - ${L.engine} - ${L.processed_at}`;
  aoa.push([title]); aoa.push(["QTY = (+1/-1) x PRODUCT(Nos, L, B, D, Factor); blank cells are skipped. Sub-total = ROUND(SUM, dp). CHECK = sub-total - engine value (must be 0). 'from above' rows link to that element's other sub-total."]);
  aoa.push([]);
  aoa.push(["SR", "DRAWING", "ELEMENT", "BOQ CODE", "DESCRIPTION", "NOS", "L (m)", "B (m)", "D (m)", "FACTOR", "+/-", "QTY", "UNIT", "ENGINE", "CHECK"]);
  const em = Object.fromEntries(L.elements.map(e => [e.uid, e]));
  const order = Object.keys(L.trades).filter(k => k in L.totals);
  // pass 1: row numbers so "from above" links can point to any sub-total
  const sub: Record<string, number> = {}, tot: Record<string, number> = {};
  let r = aoa.length + 1;
  for (const k of order) {
    r++;
    for (const q of L.quantities.filter(q => q.trade === k)) { r += (q.rows ?? []).length; sub[`${q.element_uid}|${k}`] = r; r++; }
    tot[k] = r; r += 2;
  }
  let sr = 0;
  for (const k of order) {
    const tr = L.trades[k]; const start = aoa.length + 1;
    aoa.push([null, k, null, tr.boq_code, tr.label, null, null, null, null, null, null, null, tr.unit]);
    for (const q of L.quantities.filter(q => q.trade === k)) {
      const e = em[q.element_uid]; const el = e.mark + (e.parent_mark ? `/${e.parent_mark}` : ""); const first = aoa.length + 1;
      for (const w of q.rows ?? []) {
        const rn = aoa.length + 1; sr++;
        const core = `K${rn}*PRODUCT(F${rn}:J${rn})`;
        const refCell = w.ref ? sub[`${q.element_uid}|${w.ref}`] : null;
        aoa.push([sr, e.drawing_no, el, q.boq_code ?? "", w.desc, w.n, w.ref ? (refCell ? { f: `L${refCell}` } : 0) : w.L, w.B, w.D, w.f, w.sign,
          { f: w.r !== null && w.r !== undefined ? `ROUND(${core},${w.r})` : core }, q.unit]);
      }
      const rn = aoa.length + 1;
      aoa.push([null, null, el, null, `Sub-total ${el} - ${tr.label}`, null, null, null, null, null, null, { f: `ROUND(SUM(L${first}:L${rn - 1}),${q.dp ?? 3})` }, q.unit, q.value, { f: `ROUND(L${rn}-N${rn},6)` }]);
    }
    const rn = aoa.length + 1;
    aoa.push([null, null, null, null, `TOTAL ${tr.label}`, null, null, null, null, null, null, { f: `SUMIF(E${start}:E${rn - 1},"Sub-total*",L${start}:L${rn - 1})` }, tr.unit, L.totals[k], { f: `ROUND(L${rn}-N${rn},6)` }]);
    aoa.push([]);
  }
  const toCell = (v: unknown) => (v && typeof v === "object" && "f" in (v as object)) ? { t: "n", f: (v as { f: string }).f } : v;
  const ws = XLSX.utils.aoa_to_sheet(aoa.map(row => row.map(c => (c && typeof c === "object") ? null : c)));
  aoa.forEach((row, i) => row.forEach((c, j) => { if (c && typeof c === "object") ws[XLSX.utils.encode_cell({ r: i, c: j })] = toCell(c); }));
  ws["!cols"] = [5, 24, 11, 22, 52, 6, 9, 9, 9, 10, 5, 12, 6, 11, 9].map(w => ({ wch: w }));
  void merges;
  // summary sheet linked to the trade totals
  const sm: (string | number | { f: string })[][] = [["TRADE", "BOQ CODE", "UNIT", "QTY (from LxBxD)"]];
  order.forEach(k => sm.push([L.trades[k].label, L.trades[k].boq_code, L.trades[k].unit, { f: `LxBxD!L${tot[k]}` }]));
  const ws2 = XLSX.utils.aoa_to_sheet(sm.map(row => row.map(c => (c && typeof c === "object") ? null : c)));
  sm.forEach((row, i) => row.forEach((c, j) => { if (c && typeof c === "object") ws2[XLSX.utils.encode_cell({ r: i, c: j })] = { t: "n", f: (c as { f: string }).f }; }));
  ws2["!cols"] = [{ wch: 34 }, { wch: 24 }, { wch: 7 }, { wch: 16 }];
  const wb = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(wb, ws2, "SUMMARY"); XLSX.utils.book_append_sheet(wb, ws, "LxBxD");
  const name = `${String(L.drawings[0]?.drawing_no?.value ?? L.source.file).replace(/[^\w.-]+/g, "_")}_LxBxD.xlsx`;
  XLSX.writeFile(wb, name);
}
