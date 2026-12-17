"use client";
import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import type { Element, Ledger } from "@/lib/types";

const num = (e: Element | undefined, k: string): number | null => {
  const v = e?.dims[k]?.value; return typeof v === "number" ? v : null;
};
export const C3D: Record<string, string> = { exc: "#e0a96d", lean: "#94a3b8", slab: "#3b82f6", ped: "#ff7a1a", beam: "#c084fc", ngl: "#34d399" };

/**
 * Digital twin. Every element is placed where it was found on the plan (occurrence bbox -> metres through the
 * drawing scale) at the levels read from the drawing. Nothing is drawn that is not in the ledger.
 */
/** phase: null = normal build-up animation; 0..4 = 4D scrubber position (1 dig, 2 foundation, 3 elements on it, 4 backfill).
 *  light: Executive Light/Gold theme colours for the scene. */
export default function Viewer3D({ ledger, selected, onPick, phase = null, light = false, tamil = false }:
  { ledger: Ledger; selected: Element | null; onPick?: (uid: string) => void; phase?: number | null; light?: boolean; tamil?: boolean }) {
  const host = useRef<HTMLDivElement>(null);
  const [mode, setMode] = useState<"twin" | "family">("twin");
  const [exploded, setExploded] = useState(false);
  const [spin, setSpin] = useState(true);
  const live = useRef({ exploded: false, spin: true, sel: null as string | null, phase: null as number | null });
  const meshes = useRef<{ uid: string; mesh: THREE.Mesh }[]>([]);

  live.current.exploded = exploded; live.current.spin = spin; live.current.phase = phase;
  useEffect(() => {
    live.current.sel = selected?.uid ?? null;
    for (const { uid, mesh } of meshes.current) {
      const m = mesh.material as THREE.MeshStandardMaterial, on = uid === live.current.sel;
      m.emissive.set(on ? "#7dd3fc" : "#000000"); m.emissiveIntensity = on ? 0.55 : 0;
      m.opacity = live.current.sel && !on ? 0.42 : 1; m.transparent = m.opacity < 1;
    }
  }, [selected?.uid, mode]);

  const famKey = mode === "family" ? (selected?.parent_mark ?? selected?.mark ?? "") + (selected?.drawing_no ?? "") : "";
  useEffect(() => {
    const el = host.current; if (!el) return;
    const W = el.clientWidth, H = el.clientHeight;
    const scene = new THREE.Scene(); scene.fog = new THREE.Fog(light ? "#faf8f5" : "#050a16", 30, 160);
    const cam = new THREE.PerspectiveCamera(36, W / H, 0.05, 1000);
    const ren = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
    ren.setSize(W, H); ren.setPixelRatio(Math.min(2, window.devicePixelRatio));
    el.innerHTML = ""; el.appendChild(ren.domElement);
    scene.add(new THREE.HemisphereLight(0xcfe3ff, 0x1a1f2b, 0.95));
    const sun = new THREE.DirectionalLight(0xffffff, 1.25); sun.position.set(25, 40, 18); scene.add(sun);
    const rim = new THREE.DirectionalLight(0x7c3aed, 0.6); rim.position.set(-20, 10, -25); scene.add(rim);

    const R = ledger.rules.rules;
    const val = (k: string, d = 0) => Number(R[k]?.value ?? d);
    const LT = val("LEAN_THK"), LP = val("LEAN_PROJ"), WS = val("WORK_SPACE"), SF = val("SELECT_FILL_THK");
    const upm = Number(ledger.meta?.map(m => (m as { units_per_m?: number }).units_per_m).find(Boolean) ?? 28.3465);
    const all = ledger.elements;
    const famRoot = selected?.parent_mark
      ? all.find(e => !e.parent_mark && e.mark === selected.parent_mark && e.drawing_no === selected.drawing_no) : selected;
    const list = mode === "twin" ? all : famRoot ? [famRoot, ...all.filter(e => e.parent_mark === famRoot.mark && e.drawing_no === famRoot.drawing_no)] : [];
    // one plan page: the page holding most foundation occurrences
    const pc: Record<number, number> = {};
    list.filter(e => !e.parent_mark).forEach(e => e.occurrences.forEach(o => { pc[o.page] = (pc[o.page] || 0) + 1; }));
    const page = Number(Object.entries(pc).sort((a, b) => b[1] - a[1])[0]?.[0] ?? 0);
    const occ = list.flatMap(e => e.occurrences.filter(o => o.page === page).map(o => o.bbox));
    const x0 = Math.min(...occ.map(b => b[0])), x1 = Math.max(...occ.map(b => b[2]));
    const y0 = Math.min(...occ.map(b => b[1])), y1 = Math.max(...occ.map(b => b[3]));
    const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    const span = occ.length ? Math.max((x1 - x0) / upm, (y1 - y0) / upm, 4) : 8;
    const ngl0 = num(list.find(e => !e.parent_mark), "NGL") ?? val("NGL_DEFAULT", 100);

    meshes.current = [];
    // ph = 4D phase, ord = order inside the phase (0..1), dig = grows downwards from NGL
    const parts: { obj: THREE.Object3D; delay: number; lift: number; base: number; h: number; ph: number; ord: number; dig: boolean }[] = [];
    const add = (uid: string | null, l: number, w: number, h: number, x: number, z: number, bot: number, color: string,
      o: { wire?: boolean; circ?: boolean; delay: number; lift: number; rot?: boolean; ph: number; ord: number; dig?: boolean; ghost?: boolean }) => {
      if (!(l > 0 && w > 0 && h > 0)) return;
      const g = o.circ ? new THREE.CylinderGeometry(l / 2, l / 2, h, 40) : new THREE.BoxGeometry(o.rot ? w : l, h, o.rot ? l : w);
      let obj: THREE.Object3D;
      if (o.ghost) obj = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ color, transparent: true, opacity: 0.28, depthWrite: false }));
      else if (o.wire) obj = new THREE.LineSegments(new THREE.EdgesGeometry(g), new THREE.LineBasicMaterial({ color, transparent: true, opacity: 0.9 }));
      else {
        const m = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ color, roughness: 0.45, metalness: 0.15 }));
        m.add(new THREE.LineSegments(new THREE.EdgesGeometry(g), new THREE.LineBasicMaterial({ color: "#e2e8f0", transparent: true, opacity: 0.25 })));
        if (uid) { m.userData.uid = uid; meshes.current.push({ uid, mesh: m }); }
        obj = m;
      }
      const base = bot - ngl0 + h / 2;
      obj.position.set(x, base, z); scene.add(obj); parts.push({ obj, delay: o.delay, lift: o.lift, base, h, ph: o.ph, ord: o.ord, dig: !!o.dig });
    };

    list.forEach(e => {
      const lib = ledger.element_library[e.element_type]; if (!lib) return;
      const L = num(e, "L") ?? 1, Wd = num(e, "W") ?? L, bof = num(e, "BOF") ?? ngl0 - 1, toc = num(e, "TOC");
      const T = e.parent_mark && toc !== null ? toc - bof : (num(e, "T") ?? (toc ?? bof + 0.5) - bof);
      const ngl = num(e, "NGL") ?? ngl0, circ = lib.shape === "CIRC";
      const isRoot = !e.parent_mark, isBeam = e.element_type.startsWith("PLINTH BEAM") || e.mark.startsWith("B");
      const occs = e.occurrences.filter(o => o.page === page), nE = list.length;
      const ord = (list.indexOf(e) + 0.5) / Math.max(1, nE);
      occs.forEach((o, i) => {
        const x = ((o.bbox[0] + o.bbox[2]) / 2 - cx) / upm, z = ((o.bbox[1] + o.bbox[3]) / 2 - cy) / upm;
        const rot = !circ && (o.bbox[3] - o.bbox[1]) > (o.bbox[2] - o.bbox[0]) * 1.2 && L > Wd * 1.2;
        const st = i * 0.08;
        if (isRoot && lib.earthwork !== "N") {
          const dep = ngl - (bof - (lib.lean ? LT + SF : 0)), off = LP + WS;
          add(null, L + 2 * off, Wd + 2 * off, dep, x, z, ngl - dep, C3D.exc, { wire: true, circ, delay: 0.1 + st, lift: 0, rot, ph: 1, ord, dig: true });
          if (lib.lean) add(null, L + 2 * LP, Wd + 2 * LP, LT, x, z, bof - LT, C3D.lean, { circ, delay: 0.6 + st, lift: 0.8, rot, ph: 2, ord: ord * 0.5 });
          // backfill: shown only in the 4D view (phase 4) as a translucent earth volume over the excavation
          add(null, L + 2 * off, Wd + 2 * off, dep, x, z, ngl - dep, "#a16207", { ghost: true, circ, delay: 99, lift: 0, rot, ph: 4, ord });
        }
        add(e.uid, L, Wd, T, x, z, bof, isRoot ? C3D.slab : isBeam ? C3D.beam : C3D.ped,
          { circ, delay: (isRoot ? 1.0 : isBeam ? 1.9 : 1.5) + st, lift: isRoot ? 1.8 : 3.8, rot, ph: isRoot ? 2 : 3, ord: isRoot ? 0.3 + ord * 0.7 : ord });
      });
    });
    const s = Math.max(span, 6);
    const plane = new THREE.Mesh(new THREE.PlaneGeometry(s * 1.7, s * 1.7), new THREE.MeshBasicMaterial({ color: C3D.ngl, transparent: true, opacity: 0.07, side: THREE.DoubleSide, depthWrite: false }));
    plane.rotation.x = -Math.PI / 2; scene.add(plane);
    const grid = new THREE.GridHelper(s * 1.7, 28, light ? 0xb8860b : 0x22d3ee, light ? 0xd9d2c3 : 0x13314d); (grid.material as THREE.Material).transparent = true; (grid.material as THREE.Material).opacity = 0.45; scene.add(grid);
    // scan ring sweeping the site while it builds
    const ring = new THREE.Mesh(new THREE.RingGeometry(0.98, 1, 96), new THREE.MeshBasicMaterial({ color: "#22d3ee", transparent: true, opacity: 0.8, side: THREE.DoubleSide }));
    ring.rotation.x = -Math.PI / 2; ring.position.y = 0.01; scene.add(ring);

    cam.position.set(s * 0.9, s * 0.7, s * 1.1);
    const ctl = new OrbitControls(cam, ren.domElement); ctl.target.set(0, -1, 0); ctl.enableDamping = true; ctl.autoRotateSpeed = 0.5;
    parts.forEach(p => p.obj.scale.set(1, 0.001, 1));
    const t0 = performance.now(); let raf = 0, lift = 0;
    const loop = () => {
      const t = (performance.now() - t0) / 1000;
      lift += ((live.current.exploded ? 1 : 0) - lift) * 0.08;
      const ph4 = live.current.phase;
      for (const p of parts) {
        let k: number;
        if (ph4 === null) k = p.delay > 50 ? 0.001 : Math.min(1, Math.max(0.001, (t - p.delay) / 0.55));   // normal build-up
        else k = Math.min(1, Math.max(0.001, (ph4 - (p.ph - 1) - p.ord * 0.7) / 0.3));                  // 4D scrubber
        const e = 1 - Math.pow(1 - k, 3);
        p.obj.visible = k > 0.002;
        p.obj.scale.set(1, e, 1);
        // dig: keep the top at NGL so the pit grows downwards
        p.obj.position.y = (p.dig ? p.base + (p.h / 2) * (1 - e) : p.base) + p.lift * lift;
      }
      const rk = (t % 3.2) / 3.2; ring.scale.setScalar(0.2 + rk * s * 0.9); (ring.material as THREE.MeshBasicMaterial).opacity = 0.7 * (1 - rk) * (t < 6.4 ? 1 : 0.25);
      ctl.autoRotate = live.current.spin; ctl.update(); ren.render(scene, cam); raf = requestAnimationFrame(loop);
    };
    loop();
    const ray = new THREE.Raycaster(), mouse = new THREE.Vector2();
    let down = { x: 0, y: 0 };
    const onDown = (ev: PointerEvent) => { down = { x: ev.clientX, y: ev.clientY }; };
    const onClick = (ev: MouseEvent) => {
      if (Math.abs(ev.clientX - down.x) + Math.abs(ev.clientY - down.y) > 4) return;
      const r = ren.domElement.getBoundingClientRect();
      mouse.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
      ray.setFromCamera(mouse, cam);
      const hit = ray.intersectObjects(meshes.current.map(m => m.mesh), false)[0];
      if (hit && onPick) onPick(hit.object.userData.uid as string);
    };
    ren.domElement.addEventListener("pointerdown", onDown); ren.domElement.addEventListener("click", onClick);
    const onResize = () => { const w = el.clientWidth, h = el.clientHeight; ren.setSize(w, h); cam.aspect = w / h; cam.updateProjectionMatrix(); };
    window.addEventListener("resize", onResize);
    // re-apply highlight on the fresh meshes
    for (const { uid, mesh } of meshes.current) {
      const m = mesh.material as THREE.MeshStandardMaterial, on = uid === live.current.sel;
      m.emissive.set(on ? "#7dd3fc" : "#000000"); m.emissiveIntensity = on ? 0.55 : 0;
      m.opacity = live.current.sel && !on ? 0.42 : 1; m.transparent = m.opacity < 1;
    }
    return () => {
      cancelAnimationFrame(raf); window.removeEventListener("resize", onResize);
      ren.domElement.removeEventListener("pointerdown", onDown); ren.domElement.removeEventListener("click", onClick);
      ctl.dispose(); ren.dispose();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ledger.source.sha256, mode, famKey, light]);

  return (
    <div className="v3d">
      <div ref={host} className="v3d-canvas" />
      <div className="v3d-tools">
        <button className={mode === "twin" ? "on" : ""} onClick={() => setMode("twin")}>Digital twin</button>
        <button className={mode === "family" ? "on" : ""} onClick={() => setMode("family")} disabled={!selected}>Selected family</button>
        <button className={exploded ? "on" : ""} onClick={() => setExploded(x => !x)}>{exploded ? "Assemble" : "Explode"}</button>
        <button className={spin ? "on" : ""} onClick={() => setSpin(x => !x)}>⟳</button>
      </div>
      <div className="v3d-legend">
        {(tamil ? [["exc", "தோண்டுதல்"], ["lean", "லீன்"], ["slab", "அடித்தளம்"], ["ped", "பீடம்"], ["beam", "பீம்"], ["ngl", "NGL"]]
          : [["exc", "Excavation"], ["lean", "Lean"], ["slab", "Foundation"], ["ped", "Plinth / pedestal"], ["beam", "Beam"], ["ngl", "NGL"]]).map(([k, t]) =>
          <span key={k}><i style={{ background: C3D[k as keyof typeof C3D] }} />{t}</span>)}
      </div>
    </div>
  );
}
