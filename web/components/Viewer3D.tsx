"use client";
import { useEffect, useRef } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import type { Element, Ledger } from "@/lib/types";

const num = (e: Element | undefined, k: string): number | null => {
  const v = e?.dims[k]?.value; return typeof v === "number" ? v : null;
};

/** 3D of one foundation family: excavation (wire), lean, footing, pedestal, NGL plane. Geometry comes only from ledger dims. */
export default function Viewer3D({ ledger, selected }: { ledger: Ledger; selected: Element | null }) {
  const host = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = host.current; if (!el || !selected) return;
    const W = el.clientWidth, H = el.clientHeight;
    const scene = new THREE.Scene(); scene.background = new THREE.Color("#0f1b2d");
    const cam = new THREE.PerspectiveCamera(40, W / H, 0.05, 500);
    const ren = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true }); ren.setSize(W, H); ren.setPixelRatio(Math.min(2, window.devicePixelRatio));
    el.innerHTML = ""; el.appendChild(ren.domElement);
    scene.add(new THREE.AmbientLight(0xffffff, 0.55));
    const sun = new THREE.DirectionalLight(0xffffff, 1.1); sun.position.set(6, 10, 7); scene.add(sun);

    const parent = selected.parent_mark
      ? ledger.elements.find(e => e.structure === selected.structure && e.mark === selected.parent_mark && !e.parent_mark) : selected;
    const child = selected.parent_mark ? selected
      : ledger.elements.find(e => e.parent_mark === selected.mark && e.structure === selected.structure);
    const R = ledger.rules.rules;
    const LT = Number(R.LEAN_THK.value), LP = Number(R.LEAN_PROJ.value), WS = Number(R.WORK_SPACE.value);
    const lib = parent ? ledger.element_library[parent.element_type] : undefined;
    const ngl = num(parent, "NGL") ?? Number(R.NGL_DEFAULT.value);
    const parts: { mesh: THREE.Object3D; delay: number }[] = [];
    const box = (l: number, w: number, h: number, y0: number, color: string, opts: { wire?: boolean; op?: number; circ?: boolean } = {}) => {
      const g = opts.circ ? new THREE.CylinderGeometry(l / 2, l / 2, h, 48) : new THREE.BoxGeometry(l, h, w);
      const m = opts.wire
        ? new THREE.LineSegments(new THREE.EdgesGeometry(g), new THREE.LineBasicMaterial({ color }))
        : new THREE.Mesh(g, new THREE.MeshStandardMaterial({ color, transparent: (opts.op ?? 1) < 1, opacity: opts.op ?? 1, roughness: 0.7 }));
      m.position.y = y0 - ngl + h / 2; scene.add(m); return m;
    };
    if (parent && lib) {
      const L = num(parent, "L") ?? 1, Wd = num(parent, "W") ?? L, bof = num(parent, "BOF") ?? ngl - 1;
      const T = num(parent, "T") ?? ((num(parent, "TOC") ?? bof + 0.5) - bof);
      const circ = lib.shape === "CIRC";
      let d = 0.2;
      if (lib.earthwork !== "N") {
        const dep = ngl - (bof - (lib.lean ? LT : 0)); const off = LP + WS;
        parts.push({ mesh: box(L + 2 * off, Wd + 2 * off, dep, ngl - dep, "#c9a26b", { wire: true, circ }), delay: d }); d += 0.5;
      }
      if (lib.lean) { parts.push({ mesh: box(L + 2 * LP, Wd + 2 * LP, LT, bof - LT, "#9aa3ad", { circ }), delay: d }); d += 0.5; }
      parts.push({ mesh: box(L, Wd, T, bof, "#2f7fd8", { circ }), delay: d }); d += 0.5;
      if (child && child !== parent) {
        const l = num(child, "L") ?? 0.5, w = num(child, "W") ?? l, cb = num(child, "BOF") ?? bof + T, ct = num(child, "TOC") ?? cb + 1;
        parts.push({ mesh: box(l, w, ct - cb, cb, "#e8772e", { circ: ledger.element_library[child.element_type]?.shape === "CIRC" }), delay: d }); d += 0.5;
      }
      const plane = new THREE.Mesh(new THREE.PlaneGeometry(L * 2.4, Wd * 2.4), new THREE.MeshBasicMaterial({ color: "#3fbf7f", transparent: true, opacity: 0.18, side: THREE.DoubleSide }));
      plane.rotation.x = -Math.PI / 2; scene.add(plane); parts.push({ mesh: plane, delay: 0 });
      const span = Math.max(L, Wd, 3);
      cam.position.set(span * 1.3, span * 0.9, span * 1.5); cam.lookAt(0, -1, 0);
      const grid = new THREE.GridHelper(span * 3, 12, 0x33506f, 0x22364d); grid.position.y = bof - ngl - LT - 0.01; scene.add(grid);
    }
    const ctl = new OrbitControls(cam, ren.domElement); ctl.target.set(0, -1, 0); ctl.enableDamping = true;
    parts.forEach(p => p.mesh.scale.set(1, 0.001, 1));
    const t0 = performance.now(); let raf = 0;
    const loop = () => {
      const t = (performance.now() - t0) / 1000;
      for (const p of parts) { const k = Math.min(1, Math.max(0.001, (t - p.delay) / 0.45)); p.mesh.scale.set(1, k, 1); }
      ctl.update(); ren.render(scene, cam); raf = requestAnimationFrame(loop);
    };
    loop();
    const onResize = () => { const w = el.clientWidth, h = el.clientHeight; ren.setSize(w, h); cam.aspect = w / h; cam.updateProjectionMatrix(); };
    window.addEventListener("resize", onResize);
    return () => { cancelAnimationFrame(raf); window.removeEventListener("resize", onResize); ctl.dispose(); ren.dispose(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ledger.source.sha256, selected?.uid]);
  return (
    <div className="v3d">
      <div ref={host} className="v3d-canvas" />
      <div className="v3d-legend">
        <span><i style={{ background: "#c9a26b" }} />Excavation</span><span><i style={{ background: "#9aa3ad" }} />Lean</span>
        <span><i style={{ background: "#2f7fd8" }} />Footing</span><span><i style={{ background: "#e8772e" }} />Pedestal</span>
        <span><i style={{ background: "#3fbf7f" }} />NGL</span>
      </div>
      {!selected && <div className="v3d-empty">Select an element on the drawing</div>}
    </div>
  );
}
