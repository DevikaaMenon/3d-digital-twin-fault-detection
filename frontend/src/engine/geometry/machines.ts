/**
 * Procedural machine models (no external model files). Local frame: material flows along +x,
 * y is up, the footprint is centred on the origin.
 *
 * Every machine exposes its config parts as named groups (`parts`), so a part can be outlined,
 * flashed or highlighted. Parts the kind's builder does not know get a small generic housing
 * (`ensureParts`), so every part in the line config is always addressable.
 *
 * Finishes follow a machine-tool convention: light grey painted sheet metal for enclosures and
 * cabinets, graphite for bases, frames and trim, brushed steel for bare metal (rollers, rails,
 * the turntable), rubber for the belt, dark glass for screens. State colours never appear here:
 * the machine model adds them (outline, flash, signal tower).
 *
 * Static structure goes through `kit.solid` and is merged per material (one draw call each);
 * config parts and moving groups stay separate meshes, so outlines and animation still work.
 */
import { Group, InstancedMesh, Matrix4, Mesh, Quaternion, Vector3, type BufferGeometry, type Texture } from "three";

import type { LineMachine } from "../../api/types.ts";
import type { Footprint } from "../config.ts";
import { PartKit, type BuildContext, type PartMaterial } from "./shared.ts";

/** Advances the machine's motion; `rate` 1 = nominal speed, 0 = stopped. */
export type Animator = (dt: number, rate: number) => void;

export interface BuiltMachine {
  /** Model root (local frame); the engine places and rotates it. */
  root: Group;
  parts: Map<string, Group>;
  materials: PartMaterial[];
  animate: Animator;
  /** Top of the model (m), for beacons and labels. */
  height: number;
  /** Belt geometry for moving items (conveyors only). */
  belt: { length: number; top: number } | null;
  /** Where the signal tower stands (local frame, its foot). */
  signal: readonly [number, number, number];
}

type Built = Omit<BuiltMachine, "root" | "parts" | "materials">;

export function buildMachine(ctx: BuildContext, machine: LineMachine, fp: Footprint): BuiltMachine {
  const kit = new PartKit(ctx);
  const root = new Group();
  root.name = machine.id;
  let built: Built;
  switch (machine.kind) {
    case "CONVEYOR":
      built = conveyor(kit, root, fp);
      break;
    case "CNC":
      built = cnc(kit, root);
      break;
    case "INSPECTION":
      built = inspection(kit, root);
      break;
    default:
      built = generic(kit, fp);
  }
  ensureParts(kit, root, machine.parts, fp);
  kit.flush(root);
  smallCastNoShadow(root);
  return { root, parts: kit.parts, materials: kit.materials, ...built };
}

/**
 * Small separate meshes (fins, bearings, lenses) cast no shadow: their shadows are a few pixels,
 * but each would cost a draw call in the shadow pass. Merged structure and large parts still cast.
 */
function smallCastNoShadow(root: Group): void {
  root.traverse((o) => {
    if (!(o instanceof Mesh) || o.name === "structure" || o.name === "rollers") return;
    const mesh = o as Mesh;
    const g: BufferGeometry = mesh.geometry;
    if (g.boundingSphere === null) g.computeBoundingSphere();
    const r = (g.boundingSphere?.radius ?? 1) * Math.max(mesh.scale.x, mesh.scale.y, mesh.scale.z);
    if (r < 0.2) mesh.castShadow = false;
  });
}

/** A small housing for every config part the builder did not create. */
export function ensureParts(kit: PartKit, root: Group, parts: readonly string[], fp: Footprint): void {
  const missing = parts.filter((p) => !kit.parts.has(p));
  missing.forEach((name, i) => {
    const group = kit.part(name, root);
    const mat = kit.material(kit.ctx.cfg.colors.motor, name, { metalness: 0.4, roughness: 0.5 });
    const x = -fp.length / 2 + 0.2 + i * 0.32;
    kit.rbox(mat, [0.24, 0.24, 0.24], [x, 0.12, fp.width / 2 - 0.15], group, 0.02);
  });
}

/** The shared finishes of one machine (structural: no config part). */
function finishes(kit: PartKit): {
  paint: ReturnType<PartKit["material"]>;
  trim: ReturnType<PartKit["material"]>;
  steel: ReturnType<PartKit["material"]>;
  dark: ReturnType<PartKit["material"]>;
  rubber: ReturnType<PartKit["material"]>;
  screen: ReturnType<PartKit["material"]>;
} {
  const c = kit.ctx.cfg.colors;
  return {
    paint: kit.material(c.body, null, { metalness: 0.15, roughness: 0.5, surface: "paint" }),
    trim: kit.material(c.trim, null, { metalness: 0.3, roughness: 0.55, surface: "paint" }),
    steel: kit.material(c.steel, null, { metalness: 0.9, roughness: 0.35, surface: "brushed" }),
    dark: kit.material(c.accent, null, { metalness: 0.5, roughness: 0.45 }),
    rubber: kit.material(c.rubber, null, { metalness: 0, roughness: 0.85 }),
    screen: kit.material(c.screen, null, { metalness: 0.2, roughness: 0.12, envMapIntensity: 1.4 }),
  };
}

// ---------------------------------------------------------------- conveyor
function conveyor(kit: PartKit, root: Group, fp: Footprint): Built {
  const { cfg } = kit.ctx;
  const c = cfg.colors;
  const L = fp.length;
  const W = cfg.conveyor.beltWidth;
  const H = cfg.conveyor.height;
  const f = finishes(kit);
  const frame = kit.material(c.frame, null, { metalness: 0.35, roughness: 0.5, surface: "paint" });
  const side = W / 2 + 0.05;

  // Side frames: C-channels (web + two flanges turned inwards).
  for (const s of [-1, 1]) {
    const z = s * side;
    kit.solid(frame, "box", [L, 0.16, 0.012], [0, H - 0.09, z]);
    kit.solid(frame, "box", [L, 0.012, 0.05], [0, H - 0.016, z - s * 0.025]);
    kit.solid(frame, "box", [L, 0.012, 0.05], [0, H - 0.164, z - s * 0.025]);
  }

  // Legs with levelling feet, cross ties and a diagonal brace per bay.
  const legX = L > 3 ? [-(L / 2 - 0.25), 0, L / 2 - 0.25] : [-(L / 2 - 0.2), L / 2 - 0.2];
  const legTop = H - 0.17;
  const lz = side - 0.04;
  for (const x of legX) {
    for (const s of [-1, 1]) {
      kit.solid(frame, "box", [0.06, legTop - 0.05, 0.06], [x, 0.05 + (legTop - 0.05) / 2, s * lz]);
      if (kit.full) {
        kit.solid(f.steel, "cyl", [0.022, 0.05, 0.022], [x, 0.03, s * lz]);
        kit.solid(f.trim, "cyl", [0.09, 0.012, 0.09], [x, 0.006, s * lz]);
      }
    }
    kit.solid(frame, "box", [0.045, 0.045, 2 * lz], [x, 0.3, 0]);
  }
  const first = legX[0] ?? 0;
  const lastX = legX[legX.length - 1] ?? 0;
  for (const s of [-1, 1]) {
    kit.solid(frame, "box", [lastX - first, 0.045, 0.045], [(first + lastX) / 2, 0.3, s * lz]);
    for (let i = 1; i < legX.length; i++) {
      const a = legX[i - 1] ?? 0;
      const b = legX[i] ?? 0;
      const dx = b - a - 0.06;
      const dy = legTop - 0.3 - 0.05;
      const len = Math.hypot(dx, dy);
      kit.solid(frame, "box", [len, 0.035, 0.025], [(a + b) / 2, 0.3 + dy / 2, s * lz], { rot: [0, 0, Math.atan2(dy, dx) * (i % 2 === 0 ? -1 : 1)] });
    }
  }

  // Rollers: one InstancedMesh per conveyor, bright zinc.
  const rollerMat = kit.material(c.steel, null, { metalness: 0.85, roughness: 0.3, surface: "brushed" });
  const count = Math.max(1, Math.floor(L / cfg.conveyor.rollerPitch));
  const rollers = new InstancedMesh(kit.ctx.cache.cylinder, rollerMat, count);
  rollers.name = "rollers";
  const q = new Quaternion().setFromAxisAngle(new Vector3(1, 0, 0), Math.PI / 2);
  const s = new Vector3(0.09, W + 0.04, 0.09);
  const m = new Matrix4();
  for (let i = 0; i < count; i++) {
    const x = -L / 2 + (L / count) * (i + 0.5);
    rollers.setMatrixAt(i, m.compose(new Vector3(x, H - 0.06, 0), q, s));
  }
  rollers.instanceMatrix.needsUpdate = true;
  rollers.receiveShadow = true;
  rollers.castShadow = true;
  kit.ctx.tracker.track(rollers);
  root.add(rollers);

  // Guide rails above the belt on brackets, and a photo-eye at each end.
  for (const s2 of [-1, 1]) {
    const z = s2 * (W / 2 + 0.03);
    kit.solid(f.steel, "cyl", [0.024, L - 0.2, 0.024], [0, H + 0.1, z], { axis: "x" });
    const n = kit.full ? Math.max(2, Math.round(L / 1.0) + 1) : 0;
    for (let i = 0; i < n; i++) {
      const x = -(L / 2 - 0.15) + ((L - 0.3) * i) / (n - 1);
      kit.solid(f.trim, "box", [0.03, 0.12, 0.02], [x, H + 0.045, s2 * (W / 2 + 0.045)]);
    }
  }
  for (const x of kit.full ? [-(L / 2 - 0.35), L / 2 - 0.35] : []) {
    kit.solid(f.dark, "rbox", [0.05, 0.07, 0.04], [x, H + 0.13, side + 0.02], { r: 0.008 });
    kit.solid(f.screen, "cyl", [0.024, 0.01, 0.024], [x, H + 0.13, -(side - 0.02)], { axis: "z" });
    kit.solid(f.dark, "rbox", [0.05, 0.07, 0.04], [x, H + 0.13, -(side + 0.02)], { r: 0.008 });
  }

  // Belt: a textured plane whose offset scrolls with the belt speed, plus the end drums.
  const repeatLength = 0.5;
  const tex: Texture = kit.ctx.tracker.track(kit.ctx.beltTexture.clone());
  tex.repeat.set((L - 0.1) / repeatLength, 1);
  tex.needsUpdate = true;
  const belt = kit.part("belt", root);
  const beltMat = kit.material(c.belt, "belt", { metalness: 0, roughness: 0.82, map: tex });
  // The map carries the colour; keep the base white so the stripes are not darkened twice.
  beltMat.color.set(0xffffff);
  const last = kit.materials[kit.materials.length - 1];
  if (last !== undefined) last.base.set(0xffffff);
  const plane = kit.mesh(kit.ctx.cache.plane, beltMat, [L - 0.1, W, 1], [0, H + 0.005, 0], belt);
  plane.rotation.x = -Math.PI / 2;
  const drumMat = kit.material(c.steel, "belt", { metalness: 0.85, roughness: 0.3, surface: "brushed" });
  const drums: Mesh[] = [-1, 1].map((d) => kit.cylinder(drumMat, 0.07, W + 0.02, [d * (L / 2 - 0.05), H - 0.065, 0], belt, "z"));
  // end guards over the drums (sheet metal hoods)
  for (const d of [-1, 1]) kit.solid(f.trim, "box", [0.1, 0.012, W + 0.1], [d * (L / 2 - 0.02), H - 0.17, 0]);

  // Gear motor on the back of the discharge end: gearbox, finned motor, fan cover, terminal box.
  const motor = kit.part("motor", root);
  const motorMat = kit.material(c.motor, "motor", { metalness: 0.35, roughness: 0.45, surface: "paint" });
  const mx = L / 2 - 0.25;
  const my = H - 0.24;
  kit.rbox(motorMat, [0.22, 0.24, 0.16], [mx, my, -(side + 0.09)], motor, 0.03);
  kit.cylinder(motorMat, 0.1, 0.3, [mx, my, -(side + 0.32)], motor, "z");
  // cooling fins: one ring each (separate meshes, so few of them)
  if (kit.full) for (let i = 0; i < 3; i++) kit.cylinder(motorMat, 0.108, 0.02, [mx, my, -(side + 0.22 + i * 0.09)], motor, "z");
  kit.cylinder(kit.material(c.trim, "motor", { metalness: 0.3, roughness: 0.6 }), 0.092, 0.07, [mx, my, -(side + 0.5)], motor, "z");
  kit.rbox(motorMat, [0.1, 0.06, 0.1], [mx, my + 0.13, -(side + 0.3)], motor, 0.01);

  // Pillow-block bearings at both drum ends.
  const bearing = kit.part("bearing", root);
  const bearingMat = kit.material(c.cast, "bearing", { metalness: 0.55, roughness: 0.45 });
  for (const x of [-(L / 2 - 0.05), L / 2 - 0.05]) {
    for (const z of [-(side + 0.035), side + 0.035]) {
      if (kit.full) kit.rbox(bearingMat, [0.15, 0.04, 0.06], [x, H - 0.115, z], bearing, 0.008);
      kit.cylinder(bearingMat, 0.05, 0.06, [x, H - 0.065, z], bearing, "z");
    }
  }

  const travelPerS = cfg.beltSpeed;
  return {
    height: H + 0.15,
    belt: { length: L - 0.3, top: H + 0.01 },
    signal: [L / 2 - 0.12, H + 0.02, -(side + 0.06)],
    animate: (dt, rate) => {
      if (rate <= 0) return;
      const metres = travelPerS * rate * dt;
      tex.offset.x = (tex.offset.x - metres / repeatLength) % 1;
      for (const drum of drums) drum.rotation.y -= metres / 0.07;
    },
  };
}

// ---------------------------------------------------------------- CNC
function cnc(kit: PartKit, root: Group): Built {
  const { cfg } = kit.ctx;
  const c = cfg.colors;
  const f = finishes(kit);
  const glass = kit.material(c.glass, null, { opacity: 0.14, metalness: 0, roughness: 0.04, envMapIntensity: 1.6 });

  // Machine inside: cast bed, table with T-slots and a vice, column.
  kit.solid(f.trim, "rbox", [2.0, 0.8, 1.6], [0, 0.4, 0], { r: 0.04 });
  kit.solid(f.steel, "rbox", [1.4, 0.1, 0.9], [0, 0.85, 0.1], { r: 0.01 });
  if (kit.full) {
    for (let i = -2; i <= 2; i++) kit.solid(f.dark, "box", [1.38, 0.004, 0.025], [0, 0.901, 0.1 + i * 0.16]);
    kit.solid(f.dark, "rbox", [0.3, 0.12, 0.18], [0.1, 0.96, 0.12], { r: 0.01 });
  }
  kit.solid(f.paint, "rbox", [0.55, 1.7, 0.55], [0, 1.65, -0.55], { r: 0.04 });

  const head = new Group();
  head.position.set(0, 1.95, -0.12);
  root.add(head);
  const motor = kit.part("spindle_motor", head);
  const motorMat = kit.material(c.motor, "spindle_motor", { metalness: 0.35, roughness: 0.45, surface: "paint" });
  kit.rbox(motorMat, [0.42, 0.5, 0.42], [0, 0.22, 0], motor, 0.04);
  kit.cylinder(motorMat, 0.13, 0.12, [0, 0.53, 0], motor);
  const bearing = kit.part("spindle_bearing", head);
  kit.cylinder(kit.material(c.cast, "spindle_bearing", { metalness: 0.6, roughness: 0.4 }), 0.13, 0.2, [0, -0.15, 0], bearing);
  const spindle = kit.part("spindle", head);
  const spindleMat = kit.material(c.steel, "spindle", { metalness: 0.95, roughness: 0.2, surface: "brushed" });
  kit.cylinder(spindleMat, 0.05, 0.4, [0, -0.45, 0], spindle);
  const tool = kit.mesh(kit.ctx.cache.cone, spindleMat, [0.08, 0.14, 0.08], [0, -0.72, 0], spindle);
  tool.rotation.x = Math.PI; // tip down

  // Enclosure: graphite plinth and corner posts, painted lower panels, framed sliding doors with
  // windows, glazed side windows and a glazed roof (the spindle stays visible from every side).
  const ex = 1.25;
  const ez = 1.1;
  const eh = 2.55;
  const t = 0.03;
  kit.solid(f.trim, "rbox", [ex * 2, 0.14, ez * 2], [0, 0.07, 0], { r: 0.02 });
  for (const x of [-ex, ex]) for (const z of [-ez, ez]) kit.solid(f.trim, "rbox", [0.09, eh - 0.14, 0.09], [x, 0.14 + (eh - 0.14) / 2, z], { r: 0.015 });
  // front: lower panel, two sliding doors (frames + glass), header band
  kit.solid(f.paint, "rbox", [ex * 2 - 0.09, 0.72, t], [0, 0.5, ez], { r: 0.01 });
  const doorY0 = 0.88;
  const doorY1 = 2.2;
  const dh = doorY1 - doorY0;
  for (const [k, dx] of [
    [0, -0.6],
    [1, 0.6],
  ] as const) {
    const z = ez + 0.02 + k * 0.035; // the doors overlap like real sliding doors
    const w = 1.22;
    kit.solid(f.paint, "box", [w, 0.12, t], [dx, doorY0 + 0.06, z]);
    kit.solid(f.paint, "box", [w, 0.1, t], [dx, doorY1 - 0.05, z]);
    for (const sx of [-1, 1]) kit.solid(f.paint, "box", [0.1, dh, t], [dx + (sx * (w - 0.1)) / 2, doorY0 + dh / 2, z]);
    kit.solid(glass, "box", [w - 0.2, dh - 0.22, 0.008], [dx, doorY0 + 0.12 + (dh - 0.22) / 2, z]);
    // handle on the inner edge
    if (kit.full) kit.solid(f.steel, "cyl", [0.024, 0.42, 0.024], [dx - Math.sign(dx) * (w / 2 - 0.16), doorY0 + dh * 0.5, z + 0.05]);
  }
  kit.solid(f.paint, "rbox", [ex * 2 - 0.09, eh - doorY1, t], [0, doorY1 + (eh - doorY1) / 2, ez], { r: 0.01 });
  // sides: solid below, window above; back: solid with a vent grille
  for (const sx of [-1, 1]) {
    const x = sx * ex;
    kit.solid(f.paint, "rbox", [t, 0.95, ez * 2 - 0.09], [x, 0.14 + 0.475, 0], { r: 0.01 });
    kit.solid(f.paint, "box", [t, 0.14, ez * 2 - 0.09], [x, eh - 0.07, 0]);
    for (const z of [-(ez - 0.15), ez - 0.15]) kit.solid(f.paint, "box", [t, eh - 1.09 - 0.14, 0.22], [x, 1.09 + (eh - 1.23) / 2, z]);
    kit.solid(glass, "box", [0.008, eh - 1.23, ez * 2 - 0.4], [x, 1.09 + (eh - 1.23) / 2, 0]);
  }
  kit.solid(f.paint, "rbox", [ex * 2 - 0.09, eh - 0.14, t], [0, 0.14 + (eh - 0.14) / 2, -ez], { r: 0.01 });
  if (kit.full) for (let i = 0; i < 7; i++) kit.solid(f.trim, "box", [0.5, 0.02, 0.012], [-0.7, 1.7 + i * 0.05, -ez - 0.02]);
  // roof: painted frame around a glazed panel
  for (const z of [-(ez - 0.12), ez - 0.12]) kit.solid(f.paint, "box", [ex * 2, t, 0.24], [0, eh, z]);
  for (const x of [-(ex - 0.12), ex - 0.12]) kit.solid(f.paint, "box", [0.24, t, ez * 2 - 0.48], [x, eh, 0]);
  kit.solid(glass, "box", [ex * 2 - 0.48, 0.008, ez * 2 - 0.48], [0, eh, 0]);
  // work light under the header, inside (warm white, faint)
  const work = kit.material(c.lamp, null, { metalness: 0, roughness: 0.4, emissive: c.lamp, emissiveIntensity: 0.6 });
  kit.solid(work, "box", [1.2, 0.02, 0.05], [0, doorY1 - 0.02, ez - 0.12]);

  // Electrical cabinet and coolant tank behind the machine.
  kit.solid(f.paint, "rbox", [0.8, 1.9, 0.4], [0.62, 0.95, -ez - 0.22], { r: 0.025 });
  if (kit.full) for (let i = 0; i < 5; i++) kit.solid(f.trim, "box", [0.012, 0.02, 0.3], [0.62 + 0.4 + 0.004, 1.4 + i * 0.05, -ez - 0.22]);
  kit.solid(f.steel, "cyl", [0.02, 0.22, 0.02], [0.32, 1.0, -ez - 0.02 - 0.4]);
  kit.solid(f.trim, "rbox", [0.8, 0.55, 0.38], [-0.55, 0.275, -ez - 0.21], { r: 0.02 });

  // Operator pendant on an arm at the front right corner: dark screen (no text), keys, knob.
  const pendant = new Group();
  pendant.position.set(ex + 0.18, 1.5, ez - 0.05);
  pendant.rotation.y = -0.55;
  root.add(pendant);
  kit.solid(f.trim, "box", [0.32, 0.05, 0.05], [-0.16, 0.28, -0.12], { parent: pendant, rot: [0, 0.55, 0] });
  kit.solid(f.trim, "rbox", [0.44, 0.56, 0.09], [0, 0, 0], { parent: pendant, r: 0.025 });
  kit.solid(f.screen, "box", [0.36, 0.24, 0.006], [0, 0.1, 0.047], { parent: pendant });
  for (let r = 0; r < (kit.full ? 3 : 0); r++)
    for (let k = 0; k < 5; k++) kit.solid(f.dark, "rbox", [0.045, 0.03, 0.012], [-0.12 + k * 0.06, -0.08 - r * 0.045, 0.048], { parent: pendant, r: 0.004 });
  kit.solid(f.steel, "cyl", [0.05, 0.02, 0.05], [0.15, -0.21, 0.05], { parent: pendant, axis: "z" });

  const spin = cfg.spindleTurnsPerS * 2 * Math.PI;
  let phase = 0;
  return {
    height: eh,
    belt: null,
    signal: [ex - 0.12, eh + 0.015, -ez + 0.12],
    animate: (dt, rate) => {
      if (rate <= 0) return;
      spindle.rotation.y += spin * rate * dt;
      phase += rate * dt;
      head.position.y = 1.95 - 0.08 * (0.5 + 0.5 * Math.sin(phase * 1.3));
    },
  };
}

// ---------------------------------------------------------------- inspection
function inspection(kit: PartKit, root: Group): Built {
  const { cfg } = kit.ctx;
  const c = cfg.colors;
  const f = finishes(kit);
  const alu = kit.material(c.steel, null, { metalness: 0.75, roughness: 0.4, surface: "brushed" });

  // Base cabinet: plinth, painted body with door seams and handles, steel worktop.
  kit.solid(f.trim, "rbox", [1.8, 0.08, 1.6], [0, 0.04, 0], { r: 0.015 });
  kit.solid(f.paint, "rbox", [1.76, 0.66, 1.56], [0, 0.41, 0], { r: 0.03 });
  if (kit.full) for (const x of [-0.3, 0.3]) kit.solid(f.dark, "box", [0.006, 0.56, 0.006], [x, 0.42, 0.782]);
  if (kit.full) for (const x of [-0.36, 0.24]) kit.solid(f.steel, "rbox", [0.12, 0.025, 0.03], [x, 0.62, 0.795], { r: 0.008 });
  kit.solid(f.steel, "rbox", [1.8, 0.03, 1.6], [0, 0.755, 0], { r: 0.008 });

  const bearing = kit.part("bearing", root);
  kit.cylinder(kit.material(c.cast, "bearing", { metalness: 0.6, roughness: 0.4 }), 0.35, 0.08, [0, 0.81, 0], bearing);
  const indexer = kit.part("indexer", root);
  indexer.position.set(0, 0.87, 0);
  const indexerMat = kit.material(c.steel, "indexer", { metalness: 0.85, roughness: 0.3, surface: "brushed" });
  const nestMat = kit.material(c.trim, "indexer", { metalness: 0.3, roughness: 0.5 });
  kit.cylinder(indexerMat, 0.65, 0.05, [0, 0, 0], indexer);
  kit.cylinder(nestMat, 0.12, 0.06, [0, 0.05, 0], indexer);
  for (let i = 0; i < 4; i++) {
    const a = (i * Math.PI) / 2;
    kit.rbox(nestMat, [0.2, 0.08, 0.2], [Math.cos(a) * 0.45, 0.065, Math.sin(a) * 0.45], indexer, 0.015);
  }
  const motor = kit.part("motor", root);
  const motorMat = kit.material(c.motor, "motor", { metalness: 0.35, roughness: 0.45, surface: "paint" });
  kit.rbox(motorMat, [0.3, 0.26, 0.24], [0.62, 0.45, 0.9], motor, 0.03);
  kit.cylinder(motorMat, 0.09, 0.14, [0.62, 0.45, 1.08], motor, "z");

  // Gantry: aluminium profile uprights on foot plates, cross beam with slot lines.
  for (const x of [-0.85, 0.85]) {
    kit.solid(alu, "rbox", [0.1, 1.45, 0.1], [x, 0.77 + 0.725, -0.1], { r: 0.012 });
    kit.solid(f.trim, "box", [0.18, 0.015, 0.18], [x, 0.777, -0.1]);
    if (kit.full) kit.solid(f.dark, "box", [0.006, 1.4, 0.006], [x, 0.77 + 0.725, -0.048]);
  }
  kit.solid(alu, "rbox", [1.86, 0.12, 0.12], [0, 2.2, -0.1], { r: 0.012 });
  if (kit.full) for (const y of [2.17, 2.23]) kit.solid(f.dark, "box", [1.84, 0.008, 0.004], [0, y, -0.038]);
  // bar lights on the uprights, angled at the table (warm white, faint)
  const lamp = kit.material(c.lamp, null, { metalness: 0, roughness: 0.4, emissive: c.lamp, emissiveIntensity: 0.7 });
  for (const s of [-1, 1]) {
    kit.solid(f.trim, "rbox", [0.06, 0.34, 0.07], [s * 0.76, 1.4, -0.05], { r: 0.01, rot: [0, 0, s * 0.35] });
    kit.solid(lamp, "box", [0.006, 0.3, 0.05], [s * 0.725, 1.39, -0.05], { rot: [0, 0, s * 0.35] });
  }
  // light-curtain sensors at the loading side
  if (kit.full) for (const z of [-0.7, 0.7]) kit.solid(f.dark, "rbox", [0.04, 0.5, 0.04], [-0.86, 1.03, z], { r: 0.008 });

  // Camera head on a carriage: dark body, steel lens barrel, ring light round the lens.
  const camera = new Group();
  camera.position.set(0, 2.0, -0.1);
  root.add(camera);
  const head = kit.material(c.trim, null, { metalness: 0.4, roughness: 0.4 });
  kit.rbox(head, [0.24, 0.16, 0.05], [0, 0.12, 0.04], camera, 0.01);
  kit.rbox(head, [0.15, 0.2, 0.15], [0, 0, 0], camera, 0.015);
  kit.cylinder(kit.material(c.steel, null, { metalness: 0.9, roughness: 0.25 }), 0.045, 0.09, [0, -0.14, 0], camera);
  kit.cylinder(kit.material(c.screen, null, { metalness: 0.2, roughness: 0.05, envMapIntensity: 1.6 }), 0.034, 0.006, [0, -0.187, 0], camera);
  kit.cylinder(kit.material(c.lamp, null, { metalness: 0, roughness: 0.4, emissive: c.lamp, emissiveIntensity: 0.9 }), 0.085, 0.018, [0, -0.17, 0], camera);

  // Operator screen on a pole at the front right corner (dark, no text).
  const hmi = new Group();
  hmi.position.set(0.72, 0.77, 0.66);
  hmi.rotation.y = -0.4;
  root.add(hmi);
  kit.solid(f.trim, "cyl", [0.04, 0.62, 0.04], [0, 0.31, 0], { parent: hmi });
  kit.solid(f.trim, "rbox", [0.36, 0.25, 0.04], [0, 0.72, 0.02], { parent: hmi, r: 0.012, rot: [-0.25, 0, 0] });
  kit.solid(f.screen, "box", [0.32, 0.2, 0.004], [0, 0.723, 0.042], { parent: hmi, rot: [-0.25, 0, 0] });

  const spin = cfg.indexerTurnsPerS * 2 * Math.PI;
  const sweep = cfg.cameraSweepHz * 2 * Math.PI;
  let phase = 0;
  return {
    height: 2.3,
    belt: null,
    signal: [0.85, 2.26, -0.1],
    animate: (dt, rate) => {
      if (rate <= 0) return;
      indexer.rotation.y += spin * rate * dt;
      phase += rate * dt;
      camera.position.x = 0.6 * Math.sin(phase * sweep);
    },
  };
}

// ---------------------------------------------------------------- unknown kind
function generic(kit: PartKit, fp: Footprint): Built {
  const f = finishes(kit);
  kit.solid(f.trim, "rbox", [fp.length * 0.82, 0.08, fp.width * 0.82], [0, 0.04, 0], { r: 0.015 });
  kit.solid(f.paint, "rbox", [fp.length * 0.8, 0.92, fp.width * 0.8], [0, 0.54, 0], { r: 0.03 });
  return { height: 1.0, belt: null, signal: [fp.length * 0.35, 1.0, -fp.width * 0.35], animate: () => undefined };
}
