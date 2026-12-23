/**
 * Surface finishes for the machines and the hall: small generated textures (nothing is loaded),
 * created once per engine and shared by every model.
 *
 * - `brushed`: fine streaks along u, used as a roughness map, so bare steel catches light unevenly.
 * - `paint`: very low-contrast mottling for painted sheet metal (a colour map near white).
 * - `disc`: a soft radial falloff (white in the centre, black at the edge), used as an alpha map
 *   (three reads alpha maps from the green channel) for contact shadows and the selection glow.
 *
 * DataTextures only: they work without a DOM (unit tests run in Node).
 */
import { DataTexture, LinearFilter, RepeatWrapping, RGBAFormat, SRGBColorSpace, type Texture } from "three";

import type { ResourceTracker } from "../resources.ts";

export interface Finishes {
  brushed: Texture;
  paint: Texture;
  disc: Texture;
}

/** Deterministic noise (the same textures every run). */
function rng(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function texture(data: Uint8Array, size: number, repeat: boolean, srgb: boolean): DataTexture {
  const tex = new DataTexture(data, size, size, RGBAFormat);
  if (repeat) {
    tex.wrapS = RepeatWrapping;
    tex.wrapT = RepeatWrapping;
  }
  if (srgb) tex.colorSpace = SRGBColorSpace;
  tex.magFilter = LinearFilter;
  tex.generateMipmaps = true;
  tex.needsUpdate = true;
  return tex;
}

/** Streaks along x: each row has its own level, with fine grain on top (roughness 0.25..0.55). */
export function makeBrushed(size = 128): DataTexture {
  const r = rng(11);
  const data = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    const row = r();
    for (let x = 0; x < size; x++) {
      const v = 0.3 + row * 0.18 + (r() - 0.5) * 0.08;
      const b = Math.round(Math.min(1, Math.max(0, v)) * 255);
      const i = (y * size + x) * 4;
      data[i] = b;
      data[i + 1] = b;
      data[i + 2] = b;
      data[i + 3] = 255;
    }
  }
  return texture(data, size, true, false);
}

/** Painted steel: near-white with soft, low-contrast blotches (multiplied with the paint colour). */
export function makePaint(size = 64): DataTexture {
  const r = rng(23);
  const g = 6;
  const coarse = Array.from({ length: (g + 1) * (g + 1) }, () => r());
  const at = (i: number, j: number): number => coarse[(j % g) * (g + 1) + (i % g)] ?? 0.5;
  const data = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const u = (x / size) * g;
      const v = (y / size) * g;
      const x0 = Math.floor(u);
      const y0 = Math.floor(v);
      const fx = u - x0;
      const fy = v - y0;
      const top = at(x0, y0) * (1 - fx) + at(x0 + 1, y0) * fx;
      const bottom = at(x0, y0 + 1) * (1 - fx) + at(x0 + 1, y0 + 1) * fx;
      const n = top * (1 - fy) + bottom * fy;
      const b = Math.round((0.93 + n * 0.07 + (r() - 0.5) * 0.015) * 255);
      const i = (y * size + x) * 4;
      data[i] = b;
      data[i + 1] = b;
      data[i + 2] = b;
      data[i + 3] = 255;
    }
  }
  return texture(data, size, true, true);
}

/** Grey disc that falls off smoothly from white in the centre to black at the edge. */
export function makeDisc(size = 64): DataTexture {
  const data = new Uint8Array(size * size * 4);
  const c = (size - 1) / 2;
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const d = Math.min(1, Math.hypot(x - c, y - c) / c);
      const a = Math.round((1 - d * d) ** 2 * 255); // smooth falloff, zero at the rim
      const i = (y * size + x) * 4;
      data[i] = a;
      data[i + 1] = a;
      data[i + 2] = a;
      data[i + 3] = 255;
    }
  }
  return texture(data, size, false, false);
}

export function makeFinishes(tracker: ResourceTracker): Finishes {
  return {
    brushed: tracker.track(makeBrushed()),
    paint: tracker.track(makePaint()),
    disc: tracker.track(makeDisc()),
  };
}
