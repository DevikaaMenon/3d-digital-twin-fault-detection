/**
 * The 3D scene's look for the dashboard (DESIGN.md §10), applied through the engine's public
 * `config` option, never by editing the engine. Status colours mirror the dark fills in
 * tokens.css (the scene is lit, so it uses the saturated values in both themes):
 * purple only for "unusual behaviour, cause unknown"; data quality uses the degraded colour;
 * STARVED / BLOCKED / OFFLINE use the inactive grey; the selection uses the bone accent.
 */
import type { SceneConfig, VisualConfig } from "../engine/config.ts";

export const SCENE_COLORS = {
  // machine finishes: warm light-grey paint, graphite trim and frames, natural steel
  frame: 0x3a3f45,
  body: 0x9ea09b,
  accent: 0x2c3136,
  belt: 0x232629,
  beltStripe: 0x34383c,
  glass: 0xa9c1cc,
  trim: 0x2f3337,
  steel: 0xb7bcc1,
  motor: 0x505a63,
  cast: 0x62686e,
  rubber: 0x1b1d1f,
  screen: 0x0b0e11,
  lamp: 0xfff1dc,
  item: 0xb89a6a,
  neutral: 0x8e97a1,
  running: 0x6fc28e,
  warning: 0xf4a42c,
  fault: 0xff5b4f,
  waiting: 0xa0a8b1,
  maintenance: 0x6e9bff,
  offline: 0xa0a8b1,
  dataQuality: 0xe6dc5a,
  highlight: 0x3fe0e8,
  unusual: 0xc58aff,
  selection: 0xe8dfc8,
  alert: { INFO: 0x6e9bff, WARNING: 0xf4a42c, CRITICAL: 0xff5b4f },
  label: { text: 0xeceef0, background: 0x0d0f12 },
} as const satisfies Partial<VisualConfig["colors"]>;

/**
 * Scene realism (engine config.scene, all opt-in): warm key / cool fill / rim light, soft and
 * tight shadows, neutral studio reflections for metal and glass, fog that fades the floor out.
 */
export const SCENE_REALISM: SceneConfig = {
  // daylight through the roof and high windows: a warm-white key from high up (the shadows), a
  // neutral fill from the other side, a soft rim from the back windows; no coloured light
  lighting: {
    hemi: { sky: 0xf2efe8, ground: 0x2a2a28, intensity: 0.85 },
    key: { color: 0xfff3e2, intensity: 2.6, direction: [-0.45, 1.25, 0.55] },
    fill: { color: 0xe6ecf2, intensity: 0.55, direction: [0.9, 0.6, 0.35] },
    rim: { color: 0xfff8ee, intensity: 0.8, direction: [0.25, 0.8, -1] },
  },
  softShadows: { radius: 4, mapSize: 2048, intensity: 0.75 },
  shadowEvery: 3,
  exposure: 1.0,
  environment: { intensity: 0.55 },
  // farther than without the hall, so the back wall reads as a wall and only fades a little
  fog: { near: 1.6, far: 4.4 },
  factory: {
    margin: { side: 6, back: 9, front: 6 },
    wallHeight: 7,
    dadoHeight: 1.4,
    wallTone: 0.3,
    wallLift: 0.32,
    slab: 6,
    bayWidth: 6,
    columnSize: 0.35,
    windows: { bottom: 4.2, height: 1.6, glow: 0.16 },
    lamps: { spacing: 4, drop: 1.6, glow: 1.1 },
    markingInset: 1.1,
    lineWidth: 0.1,
    walkway: { offset: 1.6, width: 1.6 },
    // two grey, static decorative lines behind the real one (no data, no labels, never picked)
    extraLines: { count: 2, gap: 5, fade: 0.3 },
    details: { trayHeight: 3.2, pedestalGap: 0.6, fenceGap: 0.7, fenceHeight: 1.0, postSpacing: 1.6 },
    props: true,
    seed: 7,
    // muted on purpose: no prop may read as a machine state (warning amber, fault red, running
    // green, maintenance blue, unusual purple), and crates differ from the line's moving items
    colors: {
      safety: 0xd8b13a,
      walkway: 0xe8e6df,
      steel: 0x3d4248,
      window: 0xa9b4bb,
      lamp: 0xfff1d6,
      wood: 0x8a6a45,
      crate: 0x9a8064,
      rack: 0x3f454c,
      rackShelf: 0x7d6a58,
      cabinet: 0x8a939c,
      forklift: 0x5d6167,
      // the decorative lines: neutral grey, lighter than any machine body, never a state colour
      ghost: 0xa4a8ae,
      ghostDark: 0x868b93,
      pedestal: 0x8f99a3,
      panel: 0x3b4048,
    },
  },
};

/** The engine defaults with the dashboard's palette, a calmer fault blink, a flatter lens and the realism above. */
export function sceneConfig(base: VisualConfig): VisualConfig {
  return {
    ...base,
    colors: { ...base.colors, ...SCENE_COLORS, alert: { ...SCENE_COLORS.alert }, label: { ...SCENE_COLORS.label } },
    flashHz: 1.25,
    // the line signs: graphite boards with light lettering, like painted plant signage
    lineTags: { ...base.lineTags, background: 0x2b2f34, text: 0xece9e2 },
    // a three-quarter view from the front left, so the line's depth and the machines' sides show
    render: { ...base.render, fov: 38, yawDeg: 24 },
    scene: SCENE_REALISM,
  };
}
