/**
 * Shared building blocks: unit geometries reused by every machine (scaled per mesh), bevelled
 * boxes (cached per size, so their edges keep the same radius), a material/mesh kit that records
 * which part every material belongs to, and procedural textures. Nothing is loaded from files.
 *
 * Static structure (frames, panels, legs: parts that belong to no config part and never move) is
 * merged into one mesh per material when the model is finished (`PartKit.flush`), so a detailed
 * machine still costs only a few draw calls.
 */
import {
  BoxGeometry,
  Color,
  ConeGeometry,
  CylinderGeometry,
  DataTexture,
  LinearMipmapLinearFilter,
  Group,
  Mesh,
  MeshStandardMaterial,
  OctahedronGeometry,
  PlaneGeometry,
  RepeatWrapping,
  RGBAFormat,
  RingGeometry,
  SphereGeometry,
  SRGBColorSpace,
  TorusGeometry,
  type BufferGeometry,
  type Material,
  type Object3D,
  type Texture,
  Matrix4,
  Euler,
  Quaternion,
  Vector3,
} from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";

import type { VisualConfig } from "../config.ts";
import type { ResourceTracker } from "../resources.ts";
import type { Finishes } from "./finish.ts";

/** Unit geometries (size 1, cylinders of diameter 1), created once per engine. */
export class GeometryCache {
  readonly box: BoxGeometry;
  readonly cylinder: CylinderGeometry;
  readonly cone: ConeGeometry;
  readonly sphere: SphereGeometry;
  readonly octahedron: OctahedronGeometry;
  readonly plane: PlaneGeometry;
  readonly ring: RingGeometry;
  readonly torus: TorusGeometry;
  /** Low-poly cylinder for small round parts (handles, feet, fins). */
  readonly cylinderLow: CylinderGeometry;
  private readonly rounded = new Map<string, BufferGeometry>();

  constructor(private readonly tracker: ResourceTracker) {
    const t = <G extends BufferGeometry>(g: G): G => tracker.track(g);
    this.box = t(new BoxGeometry(1, 1, 1));
    this.cylinder = t(new CylinderGeometry(0.5, 0.5, 1, 24));
    this.cone = t(new ConeGeometry(0.5, 1, 16));
    this.sphere = t(new SphereGeometry(0.5, 16, 12));
    this.octahedron = t(new OctahedronGeometry(0.5));
    this.plane = t(new PlaneGeometry(1, 1));
    this.ring = t(new RingGeometry(0.9, 1, 48));
    this.torus = t(new TorusGeometry(1, 0.025, 8, 64));
    this.cylinderLow = t(new CylinderGeometry(0.5, 0.5, 1, 10));
  }

  /**
   * A box with rounded edges of radius `r` at its real size (cached: machines repeat sizes). One
   * bevel segment (a chamfer, about 100 triangles): at viewing distance it catches the light like
   * a rounded edge, at a third of the cost of a smoother one.
   */
  roundedBox(w: number, h: number, d: number, r: number): BufferGeometry {
    const radius = Math.min(r, w / 2, h / 2, d / 2) * 0.999;
    const key = [w, h, d, radius].map((v) => v.toFixed(4)).join("|");
    let g = this.rounded.get(key);
    if (g === undefined) {
      g = this.tracker.track(new RoundedBoxGeometry(w, h, d, 1, radius));
      this.rounded.set(key, g);
    }
    return g;
  }
}

/** A material of a machine, with its as-built colour and the config part it belongs to. */
export interface PartMaterial {
  material: MeshStandardMaterial;
  base: Color;
  baseOpacity: number;
  /** Config part name, or null for structural parts. */
  part: string | null;
}

export interface BuildContext {
  cfg: VisualConfig;
  cache: GeometryCache;
  /** Owns everything created for the current layout. */
  tracker: ResourceTracker;
  /** Shared belt texture source (cloned per conveyor so each scrolls on its own). */
  beltTexture: Texture;
  /** Invisible material of the pick boxes (one box per machine / buffer). */
  pickMaterial: Material;
  /** Shared surface textures (brushed steel, paint, soft disc); null: plain colours. */
  finishes?: Finishes | null;
  /** "low": a background copy (decorative lines): no bevels, no small details. Default full. */
  detail?: "full" | "low";
}

/** Surface of a material: plain colour, painted sheet metal, or brushed bare steel. */
export type Surface = "plain" | "paint" | "brushed";

export interface MaterialOptions {
  opacity?: number;
  metalness?: number;
  roughness?: number;
  map?: Texture;
  surface?: Surface;
  /** Reflections of the environment map (1 = as configured for the scene). */
  envMapIntensity?: number;
  /** Light the part gives off itself (lamps, ring lights); never a state colour. */
  emissive?: number;
  emissiveIntensity?: number;
}

type Vec3 = readonly [number, number, number];

const M = new Matrix4();
const Q = new Quaternion();
const E = new Euler();
const P = new Vector3();
const S = new Vector3();

/** Creates meshes and per-part materials for one machine. */
export class PartKit {
  readonly materials: PartMaterial[] = [];
  readonly parts = new Map<string, Group>();
  /** Static structure waiting to be merged (flush), per material and parent. */
  private readonly statics = new Map<MeshStandardMaterial, Map<Object3D, BufferGeometry[]>>();

  constructor(readonly ctx: BuildContext) {}

  material(color: number, part: string | null, opts: MaterialOptions = {}): MeshStandardMaterial {
    const opacity = opts.opacity ?? 1;
    const fin = this.ctx.finishes ?? null;
    const surface = opts.surface ?? "plain";
    const map = opts.map ?? (surface === "paint" && fin !== null ? fin.paint : undefined);
    const mat = this.ctx.tracker.track(
      new MeshStandardMaterial({
        color,
        metalness: opts.metalness ?? 0.35,
        roughness: opts.roughness ?? 0.55,
        transparent: opacity < 1,
        opacity,
        depthWrite: opacity >= 1,
        ...(map === undefined ? {} : { map }),
        ...(surface === "brushed" && fin !== null ? { roughnessMap: fin.brushed, ...(map === undefined ? { map: fin.brushedColor } : {}) } : {}),
        ...(opts.envMapIntensity === undefined ? {} : { envMapIntensity: opts.envMapIntensity }),
      }),
    );
    if (opts.emissive !== undefined) {
      mat.emissive.set(opts.emissive);
      mat.emissiveIntensity = opts.emissiveIntensity ?? 1;
      mat.userData.glow = opts.emissive; // own light: kept when no highlight or flash is shown
    }
    this.materials.push({ material: mat, base: new Color(color), baseOpacity: opacity, part });
    return mat;
  }

  /** A bevelled box at its real size (edges catch the light; see GeometryCache.roundedBox). */
  rbox(mat: MeshStandardMaterial, size: Vec3, pos: Vec3, parent: Object3D, radius = 0.02): Mesh {
    if (!this.bevelled(size)) return this.box(mat, size, pos, parent);
    const m = new Mesh(this.ctx.cache.roundedBox(size[0], size[1], size[2], radius), mat);
    m.position.set(pos[0], pos[1], pos[2]);
    m.castShadow = true;
    m.receiveShadow = true;
    parent.add(m);
    return m;
  }

  /** Bevels only where they show: parts at least 0.3 m long, and never on a low-detail copy. */
  private bevelled(size: Vec3): boolean {
    return this.ctx.detail !== "low" && Math.max(size[0], size[1], size[2]) >= 0.3;
  }

  /** Small details (fins, keys, sensors) are left out of a low-detail copy. */
  get full(): boolean {
    return this.ctx.detail !== "low";
  }

  /**
   * Static structure: a box (`shape` "box"), bevelled box ("rbox", edge radius `r`) or cylinder
   * ("cyl", along `axis`) that never moves on its own. Merged per material at flush().
   */
  solid(
    mat: MeshStandardMaterial,
    shape: "box" | "rbox" | "cyl",
    size: Vec3,
    pos: Vec3,
    opts: { parent?: Object3D; rot?: Vec3; axis?: "x" | "y" | "z"; r?: number } = {},
  ): void {
    const cache = this.ctx.cache;
    let geom: BufferGeometry;
    let scale: Vec3 = size;
    if (shape === "rbox" && this.bevelled(size)) {
      geom = cache.roundedBox(size[0], size[1], size[2], opts.r ?? 0.02);
      scale = [1, 1, 1];
    } else if (shape === "cyl") geom = Math.min(size[0], size[2]) < 0.12 || !this.full ? cache.cylinderLow : cache.cylinder;
    else geom = cache.box;
    const rot = opts.rot ?? [0, 0, 0];
    E.set(rot[0], rot[1], rot[2]);
    Q.setFromEuler(E);
    if (shape === "cyl" && opts.axis !== undefined && opts.axis !== "y") {
      // the unit cylinder stands along y: turn it onto the requested axis first
      const turn = new Quaternion().setFromEuler(new Euler(opts.axis === "z" ? Math.PI / 2 : 0, 0, opts.axis === "x" ? Math.PI / 2 : 0));
      Q.multiply(turn);
    }
    M.compose(P.set(pos[0], pos[1], pos[2]), Q, S.set(scale[0], scale[1], scale[2]));
    const g = (geom.index === null ? geom.clone() : geom.toNonIndexed()).applyMatrix4(M);
    const parent = opts.parent ?? null;
    const key = parent ?? STATIC_ROOT;
    let byParent = this.statics.get(mat);
    if (byParent === undefined) {
      byParent = new Map();
      this.statics.set(mat, byParent);
    }
    const list = byParent.get(key) ?? [];
    list.push(g);
    byParent.set(key, list);
  }

  /** Merge the static structure into one mesh per material and parent (call once, at the end). */
  flush(root: Object3D): void {
    for (const [mat, byParent] of this.statics) {
      for (const [parent, list] of byParent) {
        const merged = list.length === 1 ? list[0] : mergeGeometries(list, false);
        for (const g of list) if (g !== merged) g.dispose();
        if (merged === undefined) continue;
        const mesh = new Mesh(this.ctx.tracker.track(merged), mat);
        mesh.castShadow = true;
        mesh.receiveShadow = true;
        mesh.name = "structure";
        (parent === STATIC_ROOT ? root : parent).add(mesh);
      }
    }
    this.statics.clear();
  }

  /** The named group of a config part (created on first use). */
  part(name: string, parent: Object3D): Group {
    let group = this.parts.get(name);
    if (group === undefined) {
      group = new Group();
      group.name = name;
      group.userData.part = name;
      parent.add(group);
      this.parts.set(name, group);
    }
    return group;
  }

  box(mat: MeshStandardMaterial, size: Vec3, pos: Vec3, parent: Object3D): Mesh {
    return this.mesh(this.ctx.cache.box, mat, size, pos, parent);
  }

  /** A cylinder of the given radius and length along an axis. */
  cylinder(
    mat: MeshStandardMaterial,
    radius: number,
    length: number,
    pos: Vec3,
    parent: Object3D,
    axis: "x" | "y" | "z" = "y",
  ): Mesh {
    const geom = radius < 0.06 || !this.full ? this.ctx.cache.cylinderLow : this.ctx.cache.cylinder;
    const m = this.mesh(geom, mat, [radius * 2, length, radius * 2], pos, parent);
    if (axis === "x") m.rotation.z = Math.PI / 2;
    if (axis === "z") m.rotation.x = Math.PI / 2;
    return m;
  }

  mesh(geometry: BufferGeometry, mat: MeshStandardMaterial, size: Vec3, pos: Vec3, parent: Object3D): Mesh {
    const m = new Mesh(geometry, mat);
    m.scale.set(size[0], size[1], size[2]);
    m.position.set(pos[0], pos[1], pos[2]);
    m.castShadow = true;
    m.receiveShadow = true;
    parent.add(m);
    return m;
  }
}

/** Stand-in key for "the model root" in PartKit.statics. */
const STATIC_ROOT = new Group();

/**
 * The belt surface (DataTexture: works without a DOM): dark rubber with a fine fabric grain, faint
 * wear along the middle where the parts ride, and a splice line across the belt every repeat, so
 * scrolling the texture offset along u (the flow direction) makes the belt visibly move.
 */
export function makeBeltTexture(cfg: VisualConfig, tracker: ResourceTracker): DataTexture {
  const w = 128;
  const h = 32;
  // sRGB bytes of the config colours (not three's Color, which holds linear values)
  const bytes = (hex: number): [number, number, number] => [(hex >> 16) & 0xff, (hex >> 8) & 0xff, hex & 0xff];
  const base = bytes(cfg.colors.belt);
  const line = bytes(cfg.colors.beltStripe);
  let seed = 0x2f6b;
  const rnd = (): number => {
    seed = (seed * 1103515245 + 12345) & 0x7fffffff;
    return seed / 0x7fffffff;
  };
  const data = new Uint8Array(w * h * 4);
  for (let y = 0; y < h; y++) {
    const across = Math.abs(y / (h - 1) - 0.5) * 2; // 0 in the middle, 1 at the edges
    const wear = 1 + 0.08 * (1 - across) ** 2;
    for (let x = 0; x < w; x++) {
      const weave = (x + y) % 4 === 0 || (x - y + 64) % 4 === 0 ? 0.94 : 1;
      const grain = 0.94 + rnd() * 0.12;
      const splice = x % 64 < 3; // two splice lines per repeat
      const c = splice ? line : base;
      const k = (splice ? 1 : weave * grain) * wear;
      const i = (y * w + x) * 4;
      data[i] = Math.min(255, Math.round(c[0] * k));
      data[i + 1] = Math.min(255, Math.round(c[1] * k));
      data[i + 2] = Math.min(255, Math.round(c[2] * k));
      data[i + 3] = 255;
    }
  }
  const tex = new DataTexture(data, w, h, RGBAFormat);
  tex.wrapS = RepeatWrapping;
  tex.wrapT = RepeatWrapping;
  tex.colorSpace = SRGBColorSpace;
  tex.generateMipmaps = true;
  tex.minFilter = LinearMipmapLinearFilter;
  tex.needsUpdate = true;
  return tracker.track(tex);
}
