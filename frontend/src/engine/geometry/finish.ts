/**
 * Surface textures for the machines and the hall, all generated (nothing is loaded) and created
 * once per engine or hall. DataTextures only: they work without a DOM (unit tests run in Node).
 *
 * Machine finishes (`Finishes`, shared by every model):
 * - `paint`: painted sheet metal: faint mottling and speckle, soft darkening towards the edges of
 *   each face (box faces map the texture once, so this reads as ambient occlusion along edges and
 *   seams) and a little grime at the bottom of side faces.
 * - `brushed` / `brushedColor`: fine streaks along u (roughness and a faint colour variation), so
 *   bare steel catches the light unevenly; on cylinders they run round, like turning marks.
 * - `cardboard`: kraft board fibres with a strip of packing tape across the middle of each face.
 * - `disc`: a soft radial falloff, used as an alpha map (three reads alpha maps from the green
 *   channel) for contact shadows and the selection glow.
 *
 * The helpers (tiling value noise, normal maps from a height field) are shared with the hall
 * (factory.ts: concrete, cladding, wood).
 */
import { DataTexture, LinearFilter, LinearMipmapLinearFilter, NoColorSpace, RepeatWrapping, RGBAFormat, SRGBColorSpace, type Texture } from "three";

import type { ResourceTracker } from "../resources.ts";

export interface Finishes {
  brushed: Texture;
  brushedColor: Texture;
  paint: Texture;
  cardboard: Texture;
  disc: Texture;
}

/** Deterministic noise (the same textures every run). */
export function rng(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Smooth value noise on a gx x gy grid that wraps, so a texture made from it tiles without seams. */
export function tileNoise(r: () => number, gx: number, gy = gx): (u: number, v: number) => number {
  const grid = Array.from({ length: gx * gy }, () => r());
  const at = (i: number, j: number): number => grid[(((j % gy) + gy) % gy) * gx + (((i % gx) + gx) % gx)] ?? 0.5;
  const ease = (t: number): number => t * t * (3 - 2 * t);
  return (u, v) => {
    const x = u * gx;
    const y = v * gy;
    const x0 = Math.floor(x);
    const y0 = Math.floor(y);
    const fx = ease(x - x0);
    const fy = ease(y - y0);
    const top = at(x0, y0) * (1 - fx) + at(x0 + 1, y0) * fx;
    const bottom = at(x0, y0 + 1) * (1 - fx) + at(x0 + 1, y0 + 1) * fx;
    return top * (1 - fy) + bottom * fy;
  };
}

export interface TexOptions {
  /** sRGB colour data (colour maps); false: linear data (roughness, normal, alpha maps). */
  srgb?: boolean;
  repeat?: boolean;
}

/** A texture from per-pixel RGB values in 0..1. */
export function rgbTexture(w: number, h: number, value: (x: number, y: number) => readonly [number, number, number], opts: TexOptions = {}): DataTexture {
  const data = new Uint8Array(w * h * 4);
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x++) {
      const [r, g, b] = value(x, y);
      const i = (y * w + x) * 4;
      data[i] = Math.round(Math.min(1, Math.max(0, r)) * 255);
      data[i + 1] = Math.round(Math.min(1, Math.max(0, g)) * 255);
      data[i + 2] = Math.round(Math.min(1, Math.max(0, b)) * 255);
      data[i + 3] = 255;
    }
  const tex = new DataTexture(data, w, h, RGBAFormat);
  if (opts.repeat !== false) {
    tex.wrapS = RepeatWrapping;
    tex.wrapT = RepeatWrapping;
  }
  tex.colorSpace = opts.srgb === false ? NoColorSpace : SRGBColorSpace;
  tex.magFilter = LinearFilter;
  tex.minFilter = LinearMipmapLinearFilter;
  tex.generateMipmaps = true;
  tex.needsUpdate = true;
  return tex;
}

/** A greyscale texture from per-pixel values in 0..1. */
export function greyTexture(w: number, h: number, value: (x: number, y: number) => number, opts: TexOptions = {}): DataTexture {
  return rgbTexture(
    w,
    h,
    (x, y) => {
      const v = value(x, y);
      return [v, v, v];
    },
    opts,
  );
}

/**
 * A tangent-space normal map from a height field (0..1, `w` x `h`, wrapping at the edges):
 * `strength` scales the slopes (higher = deeper relief).
 */
export function normalMap(height: Float32Array, w: number, h: number, strength: number): DataTexture {
  const at = (x: number, y: number): number => height[((y + h) % h) * w + ((x + w) % w)] ?? 0;
  return rgbTexture(
    w,
    h,
    (x, y) => {
      const dx = (at(x + 1, y) - at(x - 1, y)) * strength;
      const dy = (at(x, y + 1) - at(x, y - 1)) * strength;
      const len = Math.hypot(dx, dy, 1);
      // a DataTexture's rows run with v, so the y slope is the slope along v
      return [(-dx / len) * 0.5 + 0.5, (-dy / len) * 0.5 + 0.5, 1 / len / 2 + 0.5];
    },
    { srgb: false },
  );
}

/** Streaks along u: each row its own level plus long, faint waves and fine grain (roughness 0.22..0.5). */
function brushedField(size: number): Float32Array {
  const r = rng(11);
  const wave = tileNoise(r, 2, 32);
  const out = new Float32Array(size * size);
  for (let y = 0; y < size; y++) {
    const row = r();
    for (let x = 0; x < size; x++) out[y * size + x] = row * 0.6 + wave(x / size, y / size) * 0.3 + r() * 0.1;
  }
  return out;
}

export function makeBrushed(size = 256): { roughness: DataTexture; color: DataTexture } {
  const f = brushedField(size);
  return {
    roughness: greyTexture(size, size, (x, y) => 0.22 + (f[y * size + x] ?? 0) * 0.28, { srgb: false }),
    color: greyTexture(size, size, (x, y) => 0.9 + (f[y * size + x] ?? 0) * 0.1),
  };
}

/**
 * Painted sheet metal, mapped once per face: near-white with faint mottling and speckle, darker
 * towards the face edges (a soft occlusion along edges and seams) and a little grime towards the
 * bottom of side faces (v = 0 is the bottom of a box's side face).
 */
export function makePaint(size = 128): DataTexture {
  const r = rng(23);
  const mottle = tileNoise(r, 6);
  const fine = tileNoise(r, 24);
  const edge = (t: number): number => Math.min(1, Math.min(t, 1 - t) / 0.06);
  return greyTexture(size, size, (x, y) => {
    const u = (x + 0.5) / size;
    const v = (y + 0.5) / size; // a DataTexture's first row is v = 0 (the bottom)
    const ao = 0.88 + 0.12 * Math.sqrt(edge(u) * edge(v));
    const grime = 1 - 0.07 * Math.max(0, 1 - v / 0.3) ** 2;
    const tone = 0.95 + (mottle(u, v) - 0.5) * 0.05 + (fine(u, v) - 0.5) * 0.025 + (r() - 0.5) * 0.012;
    return tone * ao * grime;
  });
}

/** Kraft cardboard: fibre streaks, mottling, darker edges, and a band of brown packing tape across v. */
export function makeCardboard(size = 128): DataTexture {
  const r = rng(31);
  const mottle = tileNoise(r, 5);
  const fibre = tileNoise(r, 64, 6);
  const edge = (t: number): number => Math.min(1, Math.min(t, 1 - t) / 0.04);
  return rgbTexture(size, size, (x, y) => {
    const u = (x + 0.5) / size;
    const v = (y + 0.5) / size;
    const ao = 0.85 + 0.15 * Math.min(edge(u), edge(v));
    const base = (0.9 + (mottle(u, v) - 0.5) * 0.1 + (fibre(u, v) - 0.5) * 0.06 + (r() - 0.5) * 0.03) * ao;
    if (Math.abs(u - 0.5) < 0.09) {
      // packing tape: a little glossier and more saturated, with a faint crease along its middle
      const crease = Math.abs(u - 0.5) < 0.006 ? 0.92 : 1;
      return [base * 1.05 * crease, base * 0.93 * crease, base * 0.74 * crease];
    }
    return [base, base, base];
  });
}

/** Grey disc that falls off smoothly from white in the centre to black at the edge. */
export function makeDisc(size = 64): DataTexture {
  const c = (size - 1) / 2;
  return greyTexture(
    size,
    size,
    (x, y) => {
      const d = Math.min(1, Math.hypot(x - c, y - c) / c);
      return (1 - d * d) ** 2; // smooth falloff, zero at the rim
    },
    { srgb: false, repeat: false },
  );
}

export function makeFinishes(tracker: ResourceTracker): Finishes {
  const brushed = makeBrushed();
  return {
    brushed: tracker.track(brushed.roughness),
    brushedColor: tracker.track(brushed.color),
    paint: tracker.track(makePaint()),
    cardboard: tracker.track(makeCardboard()),
    disc: tracker.track(makeDisc()),
  };
}
