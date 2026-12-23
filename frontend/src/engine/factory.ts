/**
 * The factory hall around the line (config.scene.factory, opt-in): a concrete floor with
 * expansion joints, yellow safety markings and a walkway, back and side walls with high windows,
 * steel columns and roof beams, hanging lamps, and a switchable group of props: pallets with crates,
 * a storage rack, cabinets, a forklift, bollards, grey decorative production lines behind the real
 * one, and details on the real line (cable tray, control pedestals, guard fence).
 *
 * Everything here is decoration: no labels, no data, never pickable, and nothing casts a shadow.
 * The decorative lines are static neutral-grey copies of the line's machine shapes: they never show
 * a state colour, never move, and carry no text, so they cannot be mistaken for machines with data.
 * Repeated parts are instanced (one draw call per kind), the textures are generated (nothing is
 * loaded), and the walls are one-sided (they face into the hall), so orbiting outside the hall
 * never hides the line. The layout is seeded: the same line always gets the same hall.
 */
import {
  Color,
  DataTexture,
  ExtrudeGeometry,
  FrontSide,
  Shape,
  Group,
  InstancedMesh,
  Matrix4,
  Mesh,
  MeshStandardMaterial,
  Object3D,
  RepeatWrapping,
  RGBAFormat,
  SRGBColorSpace,
  type BufferGeometry,
} from "three";

import type { FactoryConfig } from "./config.ts";
import type { GeometryCache } from "./geometry/shared.ts";
import type { Bounds, LineLayout, Placement } from "./layout.ts";
import type { ResourceTracker } from "./resources.ts";
import { greyTexture, makeCardboard, normalMap, rgbTexture } from "./geometry/finish.ts";

/**
 * A full machine model for a decorative line (the engine passes its own builder, so the copies
 * look like the real machines). Its materials are greyed out by the hall (greyOut).
 */
export interface GhostModel {
  root: Group;
  materials: MeshStandardMaterial[];
  /** Belt of a conveyor (local frame), for the static crates on it; null otherwise. */
  belt: { length: number; top: number } | null;
}

/** What the hall is built from: the engine's unit geometries and the layout's resource tracker. */
export interface HallContext {
  cache: GeometryCache;
  tracker: ResourceTracker;
  /**
   * Builds a full machine model for a decorative line (null: no model for this machine). Without
   * it the decorative lines are simple grey boxes.
   */
  ghost?: (placement: Placement) => GhostModel | null;
}

export interface FactoryHall {
  /** Everything (floor, markings, walls, steel, lamps, props). */
  root: Group;
  /** The switchable props (pallets, crates, rack, cabinets, forklift, bollards, extra lines, line details). */
  props: Group;
  /** The hall's floor rectangle (x0..x1, z0..z1). */
  extent: Bounds;
  /** Roof beams and hanging lamps: the engine hides them while the camera is above `ceilingY` (a cutaway). */
  ceiling: Group;
  ceilingY: number;
}

/** One placed box / plane / cylinder: centre, size (unit geometry scale) and a turn about y. */
interface Place {
  x: number;
  y: number;
  z: number;
  sx: number;
  sy: number;
  sz: number;
  rotY?: number;
  /** Turn about x (planes lie flat with -π/2). */
  rotX?: number;
}

/** Deterministic pseudo-random numbers (mulberry32): the same seed builds the same hall. */
export function seededRandom(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Light-grey insulated cladding, the colour `wallLift` mixes the walls towards. */
const WALL_CLADDING = 0xa9aca9;

/** Wall colour: the floor colour mixed towards the background (0 = floor, 1 = background). */
export function wallColor(floor: number, background: number, tone: number): number {
  return new Color(floor).lerp(new Color(background), Math.min(1, Math.max(0, tone))).getHex();
}

/** Mix two colours in sRGB (as they look on screen): 0 = a, 1 = b; t is clamped. */
export function mixSrgb(a: number, b: number, t: number): number {
  const k = Math.min(1, Math.max(0, t));
  let out = 0;
  for (const shift of [16, 8, 0]) out |= Math.round(((a >> shift) & 0xff) * (1 - k) + ((b >> shift) & 0xff) * k) << shift;
  return out;
}

/** sRGB luminance of a colour, 0..1. */
function luminance(color: number): number {
  return (0.2126 * ((color >> 16) & 0xff) + 0.7152 * ((color >> 8) & 0xff) + 0.0722 * (color & 0xff)) / 255;
}

/**
 * Turn a machine model into a decorative copy: every material becomes a neutral grey (light parts
 * light, dark parts dark, between `dark` and `light`, then faded towards the floor by `fade`), no
 * glow and no textures; every mesh is unpickable, casts no shadow and loses its config-part tag,
 * so nothing can treat it as a real machine.
 */
export function greyOut(model: GhostModel, tone: { dark: number; light: number; floor: number; fade: number }): void {
  for (const mat of model.materials) {
    const grey = mixSrgb(mixSrgb(tone.dark, tone.light, luminance(mat.color.getHex())), tone.floor, tone.fade);
    mat.color.setHex(grey);
    mat.emissive.setHex(0x000000);
    mat.emissiveIntensity = 0;
    // plain grey: no paint or brushed-steel texture on a background copy (cheaper to draw)
    if (mat.map !== null || mat.roughnessMap !== null) {
      mat.map = null;
      mat.roughnessMap = null;
      mat.needsUpdate = true;
    }
  }
  model.root.traverse((o) => {
    o.userData.noPick = true;
    delete o.userData.part;
    if ("isMesh" in o) {
      o.castShadow = false;
      o.receiveShadow = false;
    }
  });
}

/** Smooth value noise on a g x g grid that wraps, so the texture tiles without seams. */
function valueNoise(rnd: () => number, g: number): (u: number, v: number) => number {
  const grid = Array.from({ length: g * g }, () => rnd());
  const at = (i: number, j: number): number => grid[(((j % g) + g) % g) * g + (((i % g) + g) % g)] ?? 0.5;
  const ease = (t: number): number => t * t * (3 - 2 * t);
  return (u, v) => {
    const x = u * g;
    const y = v * g;
    const x0 = Math.floor(x);
    const y0 = Math.floor(y);
    const fx = ease(x - x0);
    const fy = ease(y - y0);
    const top = at(x0, y0) * (1 - fx) + at(x0 + 1, y0) * fx;
    const bottom = at(x0, y0 + 1) * (1 - fx) + at(x0 + 1, y0 + 1) * fx;
    return top * (1 - fy) + bottom * fy;
  };
}


/** The fields one concrete slab is drawn from (tiling; values per pixel, row 0 = v 0). */
interface ConcreteFields {
  size: number;
  /** Albedo factor 0..1 (multiplied with the floor colour). */
  tone: Float32Array;
  /** Relief 0..1: the saw cut and the aggregate pits are low. */
  height: Float32Array;
  /** Roughness 0..1: worn traffic paths and oil stains are smoother. */
  rough: Float32Array;
}

function concreteFields(seed: number, size: number): ConcreteFields {
  const rnd = seededRandom(seed);
  const broad = valueNoise(rnd, 4);
  const mid = valueNoise(rnd, 12);
  const fine = valueNoise(rnd, 48);
  const wear = valueNoise(rnd, 3);
  const stains = Array.from({ length: 4 }, () => ({ x: 0.1 + rnd() * 0.8, y: 0.1 + rnd() * 0.8, r: 0.04 + rnd() * 0.1, k: 0.05 + rnd() * 0.06 }));
  const n = size * size;
  const tone = new Float32Array(n);
  const height = new Float32Array(n);
  const rough = new Float32Array(n);
  const joint = Math.max(1, Math.round(size / 96));
  for (let y = 0; y < size; y++)
    for (let x = 0; x < size; x++) {
      const i = y * size + x;
      if (x < joint || y < joint) {
        tone[i] = 0.6; // the saw cut between two slabs
        height[i] = 0;
        rough[i] = 0.95;
        continue;
      }
      const u = x / size;
      const v = y / size;
      let t = 0.9 + (broad(u, v) - 0.5) * 0.1 + (mid(u, v) - 0.5) * 0.06 + (fine(u, v) - 0.5) * 0.05;
      let h = 0.75 + (fine(u, v) - 0.5) * 0.2;
      const speck = rnd();
      if (speck < 0.03) {
        t -= 0.06 + 0.06 * rnd(); // exposed aggregate, a little darker and lower
        h -= 0.25;
      } else if (speck > 0.985) t += 0.05;
      else t += (rnd() - 0.5) * 0.03;
      let r = 0.86 - (wear(u, v) - 0.3) * 0.3; // worn, smoother paths
      for (const st of stains) {
        const d = Math.hypot(u - st.x, v - st.y) / st.r;
        if (d < 1) {
          const k = 1 - d * d;
          t -= st.k * k;
          r -= 0.25 * k; // oily: smoother
        }
      }
      tone[i] = t;
      height[i] = Math.max(0, h);
      rough[i] = r;
    }
  return { size, tone, height, rough };
}

/**
 * One concrete slab as a greyscale texture (multiplied with the floor colour): broad cloudy
 * variation and finer mottling (both tiling seamlessly), exposed aggregate, a few faint stains, and
 * darker saw-cut joints along two edges, so a repeat draws the expansion joints.
 */
export function makeConcreteTexture(tracker: ResourceTracker, seed: number, size = 256): DataTexture {
  const f = concreteFields(seed, size);
  return tracker.track(greyTexture(size, size, (x, y) => f.tone[y * size + x] ?? 0.9));
}

/** The floor's full set: colour, relief (normal map) and roughness, from the same slab. */
export function makeConcreteMaps(tracker: ResourceTracker, seed: number, size = 512): { map: DataTexture; normal: DataTexture; roughness: DataTexture } {
  const f = concreteFields(seed, size);
  return {
    map: tracker.track(greyTexture(size, size, (x, y) => f.tone[y * size + x] ?? 0.9)),
    normal: tracker.track(normalMap(f.height, size, size, 1.6)),
    roughness: tracker.track(greyTexture(size, size, (x, y) => f.rough[y * size + x] ?? 0.85, { srgb: false })),
  };
}

/**
 * Insulated wall cladding over the full wall height, eight ribs of a trapezoidal sheet profile
 * across u: colour (faint shading, rain streaks running down from the top, grime above the plinth)
 * and a normal map, so the ribs are lit like real sheet metal.
 */
export function makeCladdingTexture(tracker: ResourceTracker): DataTexture {
  return makeCladdingMaps(tracker).map;
}

export const CLADDING_RIBS = 8;

export function makeCladdingMaps(tracker: ResourceTracker): { map: DataTexture; normal: DataTexture } {
  const w = 256;
  const h = 256;
  const rib = w / CLADDING_RIBS;
  const r = seededRandom(91);
  const profile = (x: number): number => {
    const t = (x % rib) / rib;
    if (t < 0.16) return 1; // rib crown
    if (t < 0.26) return 1 - (t - 0.16) / 0.1; // flank down
    if (t < 0.9) return 0; // pan
    return (t - 0.9) / 0.1; // flank up
  };
  const streaks = Array.from({ length: w }, () => (r() < 0.12 ? 0.04 + r() * 0.08 : 0));
  const smooth = valueNoise(r, 8);
  const height = new Float32Array(w * h);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) height[y * w + x] = profile(x);
  const map = greyTexture(w, h, (x, y) => {
    const v = y / h; // 0 = bottom of the wall
    const p = profile(x);
    // a run of dirt hangs from the top and fades out downwards
    const run = (streaks[x] ?? 0) * Math.max(0, v - 0.35) / 0.65;
    const grime = 0.1 * Math.max(0, 1 - (v - 0.2) / 0.12) * (v > 0.2 ? 1 : 0);
    return (0.9 + p * 0.05 + (smooth(x / w, v) - 0.5) * 0.06) * (1 - run - grime);
  });
  return { map: tracker.track(map), normal: tracker.track(normalMap(height, w, h, 3)) };
}

/** Pallet wood: five boards along u with dark gaps between them, grain and knots along the boards. */
export function makeWoodTexture(tracker: ResourceTracker): DataTexture {
  const size = 128;
  const r = seededRandom(57);
  const grain = valueNoise(r, 3);
  const knots = Array.from({ length: 4 }, () => ({ x: r(), y: r() }));
  return tracker.track(
    rgbTexture(size, size, (x, y) => {
      const u = x / size;
      const v = y / size;
      const board = Math.floor(v * 5);
      const inBoard = (v * 5) % 1;
      if (inBoard < 0.07) return [0.25, 0.22, 0.19]; // the gap between two boards
      const lines = 0.5 + 0.5 * Math.sin((v * 5 + board * 0.37) * 60 + grain(u * 0.3, v) * 8);
      let k = 0.82 + lines * 0.1 + (board % 2) * 0.05 + (r() - 0.5) * 0.04;
      for (const kn of knots) if (Math.hypot((u - kn.x) * 0.5, v - kn.y) < 0.02) k *= 0.7;
      return [k, k * 0.96, k * 0.9];
    }),
  );
}

/** Glazing: 4 x 2 panes with thin dark mullions and transoms (the frame does not glow). */
export function makeWindowTexture(tracker: ResourceTracker): DataTexture {
  const w = 128;
  const h = 32;
  return tracker.track(
    greyTexture(w, h, (x, y) => {
      const fx = (x % (w / 4)) / (w / 4);
      const fy = (y % (h / 2)) / (h / 2);
      if (fx < 0.05 || fx > 0.95 || fy < 0.1 || fy > 0.9) return 0.12;
      return 0.82 + 0.14 * (y / h); // a little lighter towards the top
    }),
  );
}

/** Black and yellow diagonal hazard stripes (sRGB colour texture). */
export function makeHazardTexture(tracker: ResourceTracker, yellow: number, black: number): DataTexture {
  const n = 32;
  const data = new Uint8Array(n * n * 4);
  for (let y = 0; y < n; y++)
    for (let x = 0; x < n; x++) {
      const c = (x + y) % 16 < 8 ? yellow : black;
      const i = (y * n + x) * 4;
      data[i] = (c >> 16) & 0xff;
      data[i + 1] = (c >> 8) & 0xff;
      data[i + 2] = c & 0xff;
      data[i + 3] = 255;
    }
  const tex = new DataTexture(data, n, n, RGBAFormat);
  tex.wrapS = RepeatWrapping;
  tex.wrapT = RepeatWrapping;
  tex.colorSpace = SRGBColorSpace;
  tex.needsUpdate = true;
  return tracker.track(tex);
}

/** A unit I-section (flange width 1 along x, depth 1 along z, length 1 along y), centred. */
export function makeIBeam(tracker: ResourceTracker): BufferGeometry {
  const tf = 0.14; // flange thickness
  const tw = 0.12; // web thickness
  const sh = new Shape();
  sh.moveTo(-0.5, -0.5);
  sh.lineTo(0.5, -0.5);
  sh.lineTo(0.5, -0.5 + tf);
  sh.lineTo(tw / 2, -0.5 + tf);
  sh.lineTo(tw / 2, 0.5 - tf);
  sh.lineTo(0.5, 0.5 - tf);
  sh.lineTo(0.5, 0.5);
  sh.lineTo(-0.5, 0.5);
  sh.lineTo(-0.5, 0.5 - tf);
  sh.lineTo(-tw / 2, 0.5 - tf);
  sh.lineTo(-tw / 2, -0.5 + tf);
  sh.lineTo(-0.5, -0.5 + tf);
  sh.closePath();
  const g = new ExtrudeGeometry(sh, { depth: 1, bevelEnabled: false });
  // the profile lies in x/y and is extruded along z: turn the length onto y and centre it
  g.translate(0, 0, -0.5);
  g.rotateX(-Math.PI / 2);
  return tracker.track(g);
}

/** One draw call for many copies of a unit geometry (never pickable, no shadows). */
function instanced(ctx: HallContext, geometry: BufferGeometry, material: MeshStandardMaterial, places: readonly Place[], name: string): InstancedMesh {
  const mesh = ctx.tracker.track(new InstancedMesh(geometry, material, Math.max(1, places.length)));
  const dummy = new Object3D();
  places.forEach((p, i) => {
    dummy.position.set(p.x, p.y, p.z);
    // YXZ: lay a plane flat (x) first, then turn it about the vertical (y)
    dummy.rotation.set(p.rotX ?? 0, p.rotY ?? 0, 0, "YXZ");
    dummy.scale.set(p.sx, p.sy, p.sz);
    dummy.updateMatrix();
    mesh.setMatrixAt(i, dummy.matrix);
  });
  if (places.length === 0) mesh.setMatrixAt(0, new Matrix4().makeScale(0, 0, 0));
  mesh.count = places.length;
  mesh.instanceMatrix.needsUpdate = true;
  mesh.computeBoundingSphere();
  mesh.castShadow = false;
  mesh.receiveShadow = false;
  mesh.userData.noPick = true;
  mesh.name = name;
  return mesh;
}

function material(ctx: HallContext, color: number, opts: { roughness?: number; metalness?: number; emissive?: number; emissiveIntensity?: number } = {}): MeshStandardMaterial {
  return ctx.tracker.track(
    new MeshStandardMaterial({
      color,
      roughness: opts.roughness ?? 0.85,
      metalness: opts.metalness ?? 0,
      emissive: opts.emissive ?? 0x000000,
      emissiveIntensity: opts.emissiveIntensity ?? 1,
      side: FrontSide,
    }),
  );
}

function textured(mat: MeshStandardMaterial, map: DataTexture): MeshStandardMaterial {
  mat.map = map;
  return mat;
}

/** A flat strip on the floor (a plane laid down), from (x0, z0) to (x1, z1), `w` wide. */
function strip(x0: number, z0: number, x1: number, z1: number, w: number, y = 0.004): Place {
  const len = Math.hypot(x1 - x0, z1 - z0);
  return { x: (x0 + x1) / 2, y, z: (z0 + z1) / 2, sx: len, sy: w, sz: 1, rotX: -Math.PI / 2, rotY: -Math.atan2(z1 - z0, x1 - x0) };
}

/** Dashed strip: dashes of `dash` with `gap` between, along a straight line. */
function dashed(x0: number, z0: number, x1: number, z1: number, w: number, dash: number, gap: number): Place[] {
  const len = Math.hypot(x1 - x0, z1 - z0);
  const ux = (x1 - x0) / len;
  const uz = (z1 - z0) / len;
  const out: Place[] = [];
  for (let s = 0; s + dash <= len; s += dash + gap) out.push(strip(x0 + ux * s, z0 + uz * s, x0 + ux * (s + dash), z0 + uz * (s + dash), w));
  return out;
}

/** World-space half extents of a placement's footprint (its rotation taken into account). */
function halfExtents(p: Placement): { hx: number; hz: number } {
  const c = Math.abs(Math.cos(p.rotationY));
  const s = Math.abs(Math.sin(p.rotationY));
  const { length: L, width: Wd } = p.footprint;
  return { hx: (c * L + s * Wd) / 2, hz: (s * L + c * Wd) / 2 };
}

/**
 * The simplified shape of one machine kind in its own frame (x along the flow, y up, centred on the
 * footprint): `body` parts take the light grey, `base` parts the darker one. Shapes only: no belt,
 * no spindle, no lamp, nothing that could show a state.
 */
function ghostShape(kind: string, length: number, width: number): { body: Place[]; base: Place[] } {
  const L = length;
  const W = width;
  if (kind === "CONVEYOR") {
    const h = 0.85;
    const legs: Place[] = [];
    for (const lx of [-L / 2 + 0.2, 0, L / 2 - 0.2]) for (const lz of [-W * 0.32, W * 0.32]) legs.push({ x: lx, y: h / 2, z: lz, sx: 0.08, sy: h, sz: 0.08 });
    return { body: [{ x: 0, y: h, z: 0, sx: L, sy: 0.12, sz: W * 0.72 }], base: legs };
  }
  if (kind === "CNC")
    return {
      body: [{ x: 0, y: 0.5 + 0.8, z: 0, sx: L * 0.9, sy: 1.6, sz: W * 0.88 }],
      base: [{ x: 0, y: 0.25, z: 0, sx: L, sy: 0.5, sz: W }],
    };
  if (kind === "INSPECTION")
    return {
      body: [
        { x: 0, y: 0.35, z: 0, sx: L * 0.9, sy: 0.7, sz: W * 0.8 },
        { x: 0, y: 2.1, z: 0, sx: 0.14, sy: 0.14, sz: W * 0.9 },
      ],
      base: [
        { x: 0, y: 1.05, z: -W * 0.42, sx: 0.12, sy: 2.1, sz: 0.12 },
        { x: 0, y: 1.05, z: W * 0.42, sx: 0.12, sy: 2.1, sz: 0.12 },
      ],
    };
  return { body: [{ x: 0, y: 0.6, z: 0, sx: L * 0.9, sy: 1.2, sz: W * 0.9 }], base: [] };
}

/** A part from a placement's own frame into the world, moved back by `dz`. */
function toWorld(p: Placement, part: Place, dz: number): Place {
  const c = Math.cos(p.rotationY);
  const s = Math.sin(p.rotationY);
  return { ...part, x: p.x + part.x * c + part.z * s, z: p.z - part.x * s + part.z * c + dz, rotY: p.rotationY + (part.rotY ?? 0) };
}

/**
 * Build the hall around the line's footprint. `floor` and `background` are the theme colours (the
 * walls are mixed from them, so the hall follows the light / dark theme).
 */
export function buildFactoryHall(
  ctx: HallContext,
  line: Pick<LineLayout, "bounds" | "machines"> & { lines?: readonly { bounds: Bounds }[] },
  cfg: FactoryConfig,
  theme: { floor: number; background: number },
): FactoryHall {
  const { bounds } = line;
  const placements = [...line.machines.values()];
  const root = new Group();
  root.name = "factory-hall";
  root.userData.noPick = true;
  const props = new Group();
  props.name = "factory-props";
  props.visible = cfg.props;
  const c = cfg.colors;
  const { box, plane, cylinder } = ctx.cache;
  const rnd = seededRandom(cfg.seed);

  const x0 = bounds.minX - cfg.margin.side;
  const x1 = bounds.maxX + cfg.margin.side;
  // the decorative lines stand behind the real one, each moved back by the line's depth plus the gap
  const lineShift = bounds.maxZ - bounds.minZ + cfg.extraLines.gap;
  const extraCount = Math.max(0, Math.floor(cfg.extraLines.count));
  const z0 = bounds.minZ - extraCount * lineShift - cfg.margin.back;
  const z1 = bounds.maxZ + cfg.margin.front;
  const W = x1 - x0;
  const D = z1 - z0;
  const H = cfg.wallHeight;
  const cx = (x0 + x1) / 2;
  const cz = (z0 + z1) / 2;

  // ---------------------------------------------------------------- floor: concrete slabs
  const slab = makeConcreteMaps(ctx.tracker, cfg.seed);
  const concrete = slab.map;
  for (const t of [slab.map, slab.normal, slab.roughness]) t.repeat.set(W / cfg.slab, D / cfg.slab);
  // sealed concrete: mostly matt, a faint sheen picks up the lamps and windows
  const floorMat = material(ctx, theme.floor, { roughness: 0.78 });
  floorMat.map = concrete;
  floorMat.normalMap = slab.normal;
  floorMat.normalScale.set(0.6, 0.6);
  floorMat.roughnessMap = slab.roughness;
  floorMat.roughness = 1; // the map holds the roughness (0.55 oily .. 0.95 in the joints)
  floorMat.envMapIntensity = 0.3;
  const floor = new Mesh(plane, floorMat);
  floor.name = "factory-floor";
  floor.rotation.x = -Math.PI / 2;
  floor.scale.set(W, D, 1);
  floor.position.set(cx, 0, cz);
  floor.receiveShadow = true;
  floor.userData.noPick = true;
  root.add(floor);

  // ---------------------------------------------------------------- safety markings and walkway
  const m = cfg.markingInset;
  const rx0 = bounds.minX - m;
  const rx1 = bounds.maxX + m;
  const rz0 = bounds.minZ - m;
  const rz1 = bounds.maxZ + m;
  const lw = cfg.lineWidth;
  // a plant of several lines (ADR 0033): each line gets its own outlined floor area, a walkway runs
  // between neighbouring lines, and the start of each row is left free for the line's sign
  const areas = (line.lines ?? []).length > 1 ? (line.lines ?? []).map((l) => l.bounds) : [bounds];
  const plant = areas.length > 1;
  const yellow: Place[] = [];
  for (const a of areas) {
    const ax0 = a.minX - m;
    const ax1 = a.maxX + m;
    const az0 = a.minZ - m;
    const az1 = a.maxZ + m;
    yellow.push(strip(ax0, az0, ax1, az0, lw), strip(ax0, az1, ax1, az1, lw), strip(ax0, az0, ax0, az1, lw), strip(ax1, az0, ax1, az1, lw));
    // hatched keep-clear bands at the ends of the line (diagonal yellow bars); a plant's row start holds its sign
    for (const ex of plant ? [ax1 + 0.2] : [ax0 - 1.4, ax1 + 0.2]) {
      for (let k = 0; k < 6; k++) {
        const z = az0 + ((az1 - az0) * (k + 0.5)) / 6;
        yellow.push(strip(ex, z - 0.25, ex + 1.2, z + 0.25, lw * 1.4));
      }
      yellow.push(strip(ex, az0, ex + 1.2, az0, lw), strip(ex, az1, ex + 1.2, az1, lw));
    }
  }
  const walkZ0 = rz1 + cfg.walkway.offset;
  const walkZ1 = walkZ0 + cfg.walkway.width;
  const walkway: Place[] = [
    strip(x0 + 0.6, walkZ0, x1 - 0.6, walkZ0, lw),
    strip(x0 + 0.6, walkZ1, x1 - 0.6, walkZ1, lw),
    ...dashed(x0 + 1, (walkZ0 + walkZ1) / 2, x1 - 1, (walkZ0 + walkZ1) / 2, lw * 0.8, 0.9, 0.7),
  ];
  // walkways between neighbouring lines, centred in the free floor between their outlines
  const byDepth = [...areas].sort((a, b) => b.maxZ - a.maxZ);
  for (let k = 1; k < byDepth.length; k++) {
    const front = byDepth[k - 1];
    const back = byDepth[k];
    if (front === undefined || back === undefined) continue;
    const mid = (front.minZ - m + back.maxZ + m) / 2;
    const half = Math.min(cfg.walkway.width / 2, (front.minZ - back.maxZ - 2 * m) / 2 - 0.3);
    if (half <= 0) continue;
    walkway.push(
      strip(x0 + 0.6, mid - half, x1 - 0.6, mid - half, lw),
      strip(x0 + 0.6, mid + half, x1 - 0.6, mid + half, lw),
      ...dashed(x0 + 1, mid, x1 - 1, mid, lw * 0.8, 0.9, 0.7),
    );
  }
  // painted lines take the concrete's grain, so they read as worn floor paint, not as tape
  const paint = (color: number): MeshStandardMaterial => {
    const mat = material(ctx, color, { roughness: 0.62 });
    mat.map = concrete;
    return mat;
  };
  root.add(
    instanced(ctx, plane, paint(c.safety), yellow, "factory-markings"),
    instanced(ctx, plane, paint(c.walkway), walkway, "factory-walkway"),
  );

  // ---------------------------------------------------------------- walls (one-sided, facing in)
  const wall = mixSrgb(wallColor(theme.floor, theme.background, cfg.wallTone), WALL_CLADDING, cfg.wallLift ?? 0);
  const dado = new Color(wall).multiplyScalar(0.78).getHex();
  const dh = cfg.dadoHeight;
  const backWall: Place[] = [{ x: cx, y: H / 2, z: z0, sx: W, sy: H, sz: 1 }];
  const sideWalls: Place[] = [
    { x: x0, y: H / 2, z: cz, sx: D, sy: H, sz: 1, rotY: Math.PI / 2 },
    { x: x1, y: H / 2, z: cz, sx: D, sy: H, sz: 1, rotY: -Math.PI / 2 },
  ];
  const dados: Place[] = [
    { x: cx, y: dh / 2, z: z0 + 0.01, sx: W, sy: dh, sz: 1 },
    { x: x0 + 0.01, y: dh / 2, z: cz, sx: D, sy: dh, sz: 1, rotY: Math.PI / 2 },
    { x: x1 - 0.01, y: dh / 2, z: cz, sx: D, sy: dh, sz: 1, rotY: -Math.PI / 2 },
  ];
  // high window bands between the columns
  const bay = cfg.bayWidth;
  const wy = cfg.windows.bottom + cfg.windows.height / 2;
  const windows: Place[] = [];
  const backBays = Math.max(1, Math.round(W / bay));
  for (let k = 0; k < backBays; k++) windows.push({ x: x0 + (W * (k + 0.5)) / backBays, y: wy, z: z0 + 0.02, sx: (W / backBays) * 0.72, sy: cfg.windows.height, sz: 1 });
  const sideBays = Math.max(1, Math.round(D / bay));
  for (let k = 0; k < sideBays; k++) {
    const z = z0 + (D * (k + 0.5)) / sideBays;
    const w = (D / sideBays) * 0.72;
    windows.push({ x: x0 + 0.02, y: wy, z, sx: w, sy: cfg.windows.height, sz: 1, rotY: Math.PI / 2 });
    windows.push({ x: x1 - 0.02, y: wy, z, sx: w, sy: cfg.windows.height, sz: 1, rotY: -Math.PI / 2 });
  }
  // insulated metal cladding: one rib every `rib` metres, the back wall and the sides apart so the
  // ribs keep the same spacing on both; the dado is a concrete plinth wall
  const rib = 0.3;
  const clad = (length: number): MeshStandardMaterial => {
    const mat = material(ctx, wall, { roughness: 0.6, metalness: 0.25 });
    const maps = makeCladdingMaps(ctx.tracker);
    for (const t of [maps.map, maps.normal]) t.repeat.set(length / (rib * CLADDING_RIBS), 1);
    mat.map = maps.map;
    mat.normalMap = maps.normal;
    return mat;
  };
  const dadoMat = material(ctx, dado, { roughness: 0.9 });
  dadoMat.map = concrete;
  const glazing = makeWindowTexture(ctx.tracker);
  const windowMat = material(ctx, c.window, { roughness: 0.15, metalness: 0.1, emissive: c.window, emissiveIntensity: cfg.windows.glow });
  windowMat.map = glazing;
  windowMat.emissiveMap = glazing; // the frames stay dark
  root.add(
    instanced(ctx, plane, clad(W), backWall, "factory-walls"),
    instanced(ctx, plane, clad(D), sideWalls, "factory-walls-side"),
    instanced(ctx, plane, dadoMat, dados, "factory-dado"),
    instanced(ctx, plane, windowMat, windows, "factory-windows"),
  );

  // ---------------------------------------------------------------- steel: columns and roof beams
  const cs = cfg.columnSize;
  const columns: Place[] = [];
  for (let k = 0; k <= backBays; k++) columns.push({ x: x0 + (W * k) / backBays, y: H / 2, z: z0 + cs / 2 + 0.02, sx: cs, sy: H, sz: cs });
  for (let k = 1; k <= sideBays; k++) {
    const z = z0 + (D * k) / sideBays;
    columns.push({ x: x0 + cs / 2 + 0.02, y: H / 2, z, sx: cs, sy: H, sz: cs });
    columns.push({ x: x1 - cs / 2 - 0.02, y: H / 2, z, sx: cs, sy: H, sz: cs });
  }
  // roof steel: I-section rafters across the hall over every column pair, an eaves beam along the
  // back wall, and light purlins along the hall carrying the roof
  const ibeam = makeIBeam(ctx.tracker);
  const beams: Place[] = [{ x: cx, y: H - 0.2, z: z0 + cs, sx: 0.22, sy: W, sz: 0.4, rotX: Math.PI / 2, rotY: Math.PI / 2 }];
  for (let k = 0; k <= backBays; k++) beams.push({ x: x0 + (W * k) / backBays, y: H - 0.2, z: cz, sx: 0.22, sy: D, sz: 0.4, rotX: Math.PI / 2 });
  const purlins: Place[] = [];
  for (let z = z0 + 3; z < z1 - 0.5; z += 3) purlins.push({ x: cx, y: H - 0.06, z, sx: W, sy: 0.12, sz: 0.07 });
  const steel = material(ctx, c.steel, { roughness: 0.55, metalness: 0.45 });
  // column feet: a base plate and a yellow / black impact guard (forklift protection)
  const plates: Place[] = columns.map((p) => ({ x: p.x, y: 0.012, z: p.z, sx: cs * 1.7, sy: 0.024, sz: cs * 1.7 }));
  const guards: Place[] = columns.map((p) => ({ x: p.x, y: 0.5, z: p.z, sx: cs * 1.25, sy: 1.0, sz: cs * 1.25 }));
  const guardMat = material(ctx, 0xffffff, { roughness: 0.6 });
  guardMat.map = makeHazardTexture(ctx.tracker, c.safety, 0x1d1e20);
  const ceiling = new Group();
  ceiling.name = "factory-ceiling";
  root.add(
    instanced(ctx, ibeam, steel, columns, "factory-columns"),
    instanced(ctx, box, steel, plates, "factory-column-plates"),
    instanced(ctx, box, guardMat, guards, "factory-column-guards"),
    ceiling,
  );
  ceiling.add(instanced(ctx, ibeam, steel, beams, "factory-beams"), instanced(ctx, box, steel, purlins, "factory-purlins"));

  // ---------------------------------------------------------------- hanging lamps over the line
  const lampY = H - cfg.lamps.drop;
  const shades: Place[] = [];
  const glows: Place[] = [];
  const cables: Place[] = [];
  // a plant: one lamp row straight over each line, so no lamp hangs between the camera and a line
  const lampRows = plant ? areas.map((a) => (a.minZ + a.maxZ) / 2) : [bounds.minZ - 0.5, bounds.maxZ + 0.5];
  for (let k = 1; k <= extraCount; k++) lampRows.push((bounds.minZ + bounds.maxZ) / 2 - k * lineShift);
  const lampCols = Math.max(2, Math.round((bounds.maxX - bounds.minX) / cfg.lamps.spacing) + 1);
  for (const z of lampRows)
    for (let k = 0; k < lampCols; k++) {
      const x = bounds.minX + ((bounds.maxX - bounds.minX) * k) / (lampCols - 1);
      shades.push({ x, y: lampY, z, sx: 0.62, sy: 0.34, sz: 0.62 });
      glows.push({ x, y: lampY - 0.17, z, sx: 0.5, sy: 0.02, sz: 0.5 });
      cables.push({ x, y: (lampY + H - 0.4) / 2, z, sx: 0.02, sy: H - 0.4 - lampY, sz: 0.02 });
    }
  ceiling.add(
    instanced(ctx, ctx.cache.cone, material(ctx, c.steel, { roughness: 0.4, metalness: 0.6 }), shades, "factory-lamp-shades"),
    instanced(ctx, cylinder, material(ctx, c.lamp, { roughness: 0.3, emissive: c.lamp, emissiveIntensity: cfg.lamps.glow }), glows, "factory-lamp-glow"),
    instanced(ctx, box, steel, cables, "factory-lamp-cables"),
  );

  // ---------------------------------------------------------------- props (switchable)
  const pallets: Place[] = [];
  const crates: Place[] = [];
  const stack = (px: number, pz: number, rotY: number): void => {
    pallets.push({ x: px, y: 0.07, z: pz, sx: 1.2, sy: 0.14, sz: 1.0, rotY });
    const layers = 1 + Math.floor(rnd() * 3);
    for (let l = 0; l < layers; l++)
      for (let i = 0; i < 2; i++)
        for (let j = 0; j < 2; j++) {
          if (l === layers - 1 && rnd() < 0.3) continue; // an incomplete top layer
          const s = 0.5 + rnd() * 0.04;
          const ox = (i - 0.5) * 0.56;
          const oz = (j - 0.5) * 0.46;
          const cr = Math.cos(rotY);
          const sr = Math.sin(rotY);
          crates.push({ x: px + ox * cr + oz * sr, y: 0.14 + s / 2 + l * 0.52, z: pz - ox * sr + oz * cr, sx: s, sy: s, sz: s * 0.9, rotY: rotY + (rnd() - 0.5) * 0.08 });
        }
  };
  // pallet stacks along the back wall, between the columns
  const backZ = z0 + 1.6;
  for (let k = 0; k < backBays; k++) {
    if (rnd() < 0.25) continue;
    const bx = x0 + (W * (k + 0.5)) / backBays;
    stack(bx - 0.75, backZ, 0);
    if (rnd() < 0.6) stack(bx + 0.75, backZ, 0);
  }
  // a storage rack along the left wall: uprights, three shelves, crates on the shelves
  const uprights: Place[] = [];
  const shelves: Place[] = [];
  const rackX = x0 + 1.2;
  const rackZ0 = Math.max(z0 + 3.5, bounds.minZ - 2);
  const rackZ1 = Math.min(z1 - 2, bounds.maxZ + 3);
  const rackLen = rackZ1 - rackZ0;
  if (rackLen > 2) {
    const sections = Math.max(1, Math.floor(rackLen / 2.6));
    const sl = rackLen / sections;
    for (let s = 0; s <= sections; s++)
      for (const dx of [-0.5, 0.5]) uprights.push({ x: rackX + dx, y: 1.6, z: rackZ0 + s * sl, sx: 0.08, sy: 3.2, sz: 0.08 });
    for (const h of [0.25, 1.3, 2.35]) {
      shelves.push({ x: rackX, y: h, z: (rackZ0 + rackZ1) / 2, sx: 1.1, sy: 0.06, sz: rackLen });
      for (let s = 0; s < sections; s++)
        for (let q = 0; q < 3; q++) {
          if (rnd() < 0.3) continue;
          const sz = 0.48 + rnd() * 0.12;
          crates.push({ x: rackX + (rnd() - 0.5) * 0.2, y: h + 0.03 + sz / 2, z: rackZ0 + s * sl + (sl * (q + 0.5)) / 3, sx: 0.7, sy: sz, sz: 0.6 });
        }
    }
  }
  // bollards at the corners of the marked line area
  const bollards: Place[] = [];
  for (const bx of [rx0 - 0.5, rx1 + 0.5]) for (const bz of [rz0 - 0.5, rz1 + 0.5]) bollards.push({ x: bx, y: 0.5, z: bz, sx: 0.16, sy: 1.0, sz: 0.16 });
  props.add(
    instanced(ctx, box, textured(material(ctx, c.wood, { roughness: 0.9 }), makeWoodTexture(ctx.tracker)), pallets, "factory-pallets"),
    instanced(ctx, box, textured(material(ctx, c.crate, { roughness: 0.8 }), ctx.tracker.track(makeCardboard())), crates, "factory-crates"),
    instanced(ctx, box, material(ctx, c.rack, { roughness: 0.5, metalness: 0.4 }), uprights, "factory-rack-uprights"),
    instanced(ctx, box, material(ctx, c.rackShelf, { roughness: 0.6, metalness: 0.3 }), shelves, "factory-rack-shelves"),
    instanced(ctx, cylinder, material(ctx, c.safety, { roughness: 0.5 }), bollards, "factory-bollards"),
  );

  // a cabinet against the right wall (a plain box: no screen, no text that could read as data)
  const cabMat = material(ctx, c.cabinet, { roughness: 0.6, metalness: 0.3 });
  const cabinets: Place[] = [];
  for (let k = 0; k < 3; k++) cabinets.push({ x: x1 - 0.45, y: 1.0, z: bounds.minZ - 1 + k * 0.85, sx: 0.6, sy: 2.0, sz: 0.8 });
  props.add(instanced(ctx, box, cabMat, cabinets, "factory-cabinets"));

  // a parked forklift near the front right corner
  const fork = new Group();
  fork.name = "factory-forklift";
  const fBody = material(ctx, c.forklift, { roughness: 0.55, metalness: 0.2 });
  const fDark = material(ctx, c.steel, { roughness: 0.6, metalness: 0.5 });
  // parts are collected per material and geometry and drawn instanced (a few draw calls in all)
  const groups = new Map<MeshStandardMaterial, Map<BufferGeometry, Place[]>>();
  const part = (mat: MeshStandardMaterial, geometry: BufferGeometry, p: Place): void => {
    const byGeom = groups.get(mat) ?? new Map<BufferGeometry, Place[]>();
    groups.set(mat, byGeom);
    byGeom.set(geometry, [...(byGeom.get(geometry) ?? []), p]);
  };
  // body, counterweight at the back, seat, overhead guard on four posts, mast with two forks
  const rubber = material(ctx, 0x1c1d1f, { roughness: 0.9 });
  part(fBody, box, { x: 0, y: 0.5, z: 0.05, sx: 1.0, sy: 0.6, sz: 1.5 });
  part(fBody, box, { x: 0, y: 0.75, z: 0.72, sx: 1.0, sy: 0.7, sz: 0.36 }); // counterweight
  part(fDark, box, { x: 0, y: 0.92, z: 0.25, sx: 0.5, sy: 0.12, sz: 0.45 }); // seat
  part(fDark, box, { x: 0, y: 1.12, z: 0.45, sx: 0.5, sy: 0.4, sz: 0.08 }); // backrest
  for (const dx of [-0.45, 0.45]) for (const dz of [-0.45, 0.55]) part(fDark, box, { x: dx, y: 1.45, z: dz, sx: 0.05, sy: 1.3, sz: 0.05 });
  part(fDark, box, { x: 0, y: 2.12, z: 0.05, sx: 0.95, sy: 0.05, sz: 1.1 }); // overhead guard
  for (const dx of [-0.3, 0.3]) part(fDark, box, { x: dx, y: 1.25, z: -0.78, sx: 0.08, sy: 2.4, sz: 0.1 }); // mast channels
  part(fDark, box, { x: 0, y: 0.35, z: -0.85, sx: 0.8, sy: 0.35, sz: 0.05 }); // fork carriage
  for (const dx of [-0.25, 0.25]) part(fDark, box, { x: dx, y: 0.06, z: -1.3, sx: 0.1, sy: 0.04, sz: 0.9 }); // forks
  // wheels: the cylinder's axis laid along x
  for (const dx of [-0.48, 0.48]) for (const dz of [-0.5, 0.5]) part(rubber, cylinder, { x: dx, y: 0.25, z: dz, sx: 0.5, sy: 0.2, sz: 0.5, rotX: Math.PI / 2, rotY: Math.PI / 2 });
  for (const [mat, byGeom] of groups) for (const [geometry, places] of byGeom) fork.add(instanced(ctx, geometry, mat, places, "factory-forklift-part"));
  fork.position.set(x1 - 2.6, 0, z1 - 1.8);
  fork.rotation.y = 0.6;
  props.add(fork);

  // ---------------------------------------------------------------- decorative extra lines (switchable)
  const ghostBody: Place[] = [];
  const ghostBase: Place[] = [];
  const ghostOutline: Place[] = [];
  const ghostModels: Group[] = [];
  const ghostCrates: Place[] = [];
  const tone = { dark: c.ghostDark, light: c.ghost, floor: theme.floor, fade: cfg.extraLines.fade };
  for (let k = 1; k <= extraCount; k++) {
    const dz = -k * lineShift;
    for (const p of placements) {
      const model = ctx.ghost?.(p) ?? null;
      if (model !== null) {
        // the real machine's model, greyed out and static (nothing ever animates it)
        greyOut(model, tone);
        model.root.name = `factory-extra-${p.id}-${String(k)}`;
        model.root.position.set(p.x, p.y, p.z + dz);
        model.root.rotation.y = p.rotationY;
        ghostModels.push(model.root);
        if (model.belt !== null) {
          // a few parts resting on the belt, so the copy reads as a production line (never moving)
          const size = 0.26;
          const n = Math.max(1, Math.floor(model.belt.length / 0.9));
          for (let i = 0; i < n; i++) {
            if (rnd() < 0.35) continue;
            const lx = -model.belt.length / 2 + (model.belt.length * (i + 0.5)) / n;
            ghostCrates.push(toWorld(p, { x: lx, y: model.belt.top + size / 2, z: 0, sx: size, sy: size, sz: size }, dz));
          }
        }
        continue;
      }
      const shape = ghostShape(p.kind, p.footprint.length, p.footprint.width);
      for (const part of shape.body) ghostBody.push(toWorld(p, part, dz));
      for (const part of shape.base) ghostBase.push(toWorld(p, part, dz));
    }
    // a plain walkway-coloured outline on the floor (no hatching: only the real line has a keep-clear zone)
    const oz0 = rz0 + dz;
    const oz1 = rz1 + dz;
    ghostOutline.push(strip(rx0, oz0, rx1, oz0, lw), strip(rx0, oz1, rx1, oz1, lw), strip(rx0, oz0, rx0, oz1, lw), strip(rx1, oz0, rx1, oz1, lw));
  }
  if (extraCount > 0) {
    const fade = (color: number): number => mixSrgb(color, theme.floor, cfg.extraLines.fade);
    const lines = new Group();
    lines.name = "factory-extra-lines";
    lines.userData.noPick = true;
    lines.add(instanced(ctx, plane, material(ctx, fade(c.walkway), { roughness: 0.6 }), ghostOutline, "factory-extra-outline"), ...ghostModels);
    if (ghostBody.length > 0)
      lines.add(
        instanced(ctx, box, material(ctx, fade(c.ghost), { roughness: 0.9 }), ghostBody, "factory-extra-body"),
        instanced(ctx, box, material(ctx, fade(c.ghostDark), { roughness: 0.9 }), ghostBase, "factory-extra-base"),
      );
    if (ghostCrates.length > 0) lines.add(instanced(ctx, box, material(ctx, fade(c.crate), { roughness: 0.85 }), ghostCrates, "factory-extra-crates"));
    props.add(lines);
  }

  // ---------------------------------------------------------------- details on the real line (switchable)
  const d = cfg.details;
  const pedestals: Place[] = [];
  const panels: Place[] = [];
  const tray: Place[] = [];
  const drops: Place[] = [];
  const posts: Place[] = [];
  const rails: Place[] = [];
  // one row per layout row and depth: the lines of a plant all have a row 0, at different depths
  const rows = new Map<string, Placement[]>();
  for (const p of placements) {
    const key = `${String(p.row)}@${p.z.toFixed(2)}`;
    rows.set(key, [...(rows.get(key) ?? []), p]);
  }
  for (const row of rows.values()) {
    let minX = Infinity;
    let maxX = -Infinity;
    let minZ = Infinity;
    for (const p of row) {
      const { hx, hz } = halfExtents(p);
      minX = Math.min(minX, p.x - hx);
      maxX = Math.max(maxX, p.x + hx);
      minZ = Math.min(minZ, p.z - hz);
    }
    // one pedestal behind every machine, all in a straight row; the tray runs above them
    const pz = minZ - d.pedestalGap;
    for (const p of row) {
      pedestals.push({ x: p.x, y: 0.6, z: pz, sx: 0.36, sy: 1.2, sz: 0.3 });
      panels.push({ x: p.x, y: 0.95, z: pz + 0.152, sx: 0.28, sy: 0.32, sz: 1 }); // blank front panel
      drops.push({ x: p.x, y: (1.2 + d.trayHeight) / 2, z: pz - 0.1, sx: 0.05, sy: d.trayHeight - 1.2, sz: 0.05 });
    }
    // a ladder cable tray: two side rails and a rung every 0.3 m
    const tx0 = minX - 0.5;
    const tx1 = maxX + 0.5;
    for (const dz of [-0.2, 0.2]) tray.push({ x: (tx0 + tx1) / 2, y: d.trayHeight, z: pz - 0.1 + dz, sx: tx1 - tx0, sy: 0.08, sz: 0.025 });
    for (let x = tx0 + 0.1; x < tx1; x += 0.3) tray.push({ x, y: d.trayHeight - 0.03, z: pz - 0.1, sx: 0.03, sy: 0.02, sz: 0.4 });
    const hangers = Math.max(1, Math.round((maxX - minX) / cfg.lamps.spacing));
    for (let i = 0; i <= hangers; i++)
      drops.push({ x: minX + ((maxX - minX) * i) / hangers, y: (d.trayHeight + H - 0.4) / 2, z: pz - 0.1, sx: 0.03, sy: H - 0.4 - d.trayHeight, sz: 0.03 }); // hangers
    // a low guard fence behind the pedestals: posts and two rails
    const fz = pz - d.fenceGap;
    const fx0 = minX - 0.5;
    const fx1 = maxX + 0.5;
    const n = Math.max(1, Math.round((fx1 - fx0) / d.postSpacing));
    for (let i = 0; i <= n; i++) posts.push({ x: fx0 + ((fx1 - fx0) * i) / n, y: d.fenceHeight / 2, z: fz, sx: 0.06, sy: d.fenceHeight, sz: 0.06 });
    for (const h of [d.fenceHeight * 0.5, d.fenceHeight]) rails.push({ x: (fx0 + fx1) / 2, y: h, z: fz, sx: fx1 - fx0, sy: 0.05, sz: 0.04 });
  }
  const detailGroup = new Group();
  detailGroup.name = "factory-line-details";
  detailGroup.add(
    instanced(ctx, box, material(ctx, c.pedestal, { roughness: 0.6, metalness: 0.3 }), pedestals, "factory-pedestals"),
    instanced(ctx, plane, material(ctx, c.panel, { roughness: 0.4 }), panels, "factory-pedestal-panels"),
    instanced(ctx, box, steel, [...tray, ...drops, ...posts], "factory-tray-and-posts"),
    instanced(ctx, box, material(ctx, c.safety, { roughness: 0.5 }), rails, "factory-fence-rails"),
  );
  props.add(detailGroup);

  root.add(props);
  return { root, props, extent: { minX: x0, maxX: x1, minZ: z0, maxZ: z1 }, ceiling, ceilingY: lampY - 0.4 };
}
