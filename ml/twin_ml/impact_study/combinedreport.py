"""Report of the combined alarm evaluation (post-hoc): ``<report_dir>/<report_name>.{json,md,png}``.

Reads the npz files of :mod:`twin_ml.impact_study.combined`. Per experiment (E1 to E5) and policy:

* the metric pooled over seeds (per-run sums added over seeds) with a 95 % bootstrap CI that
  resamples test runs (``eval.yaml`` bootstrap: resamples, seed, level);
* the per-seed points and their spread (min, max, sample standard deviation);
* the paired difference combined minus GRU on the same resampled runs.

Every number is computed here from the saved per-run sums; nothing is typed by hand. Run:
``uv run poe combined-alarm-report``.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from twin_ml.impact_study.combined import DEFAULT_CONFIG, outpath
from twin_ml.impact_study.config import CombinedConfig, load_combined_config

PAIRS = (("combined", "gru"), ("combined", "autoencoder"), ("gru", "threshold"))
NAMES = {
    "gru": "GRU alone",
    "autoencoder": "Autoencoder alone",
    "combined": "Combined (live rule)",
    "threshold": "Threshold rule",
}
TITLES = {
    "miss_rate": "Miss rate (fault episodes not warned)",
    "lead_mean_s": "Mean lead time, s",
    "rel_lead_mean_s": "Lead before the simulator WARNING state, s",
    "false_alarms_per_h": "False alarms per hour",
}
UNITS = {
    "miss_rate": "",
    "lead_mean_s": " s",
    "rel_lead_mean_s": " s",
    "false_alarms_per_h": " /h",
}


def readsums(path: Path) -> tuple[dict[str, dict[str, np.ndarray]], dict[str, Any]]:
    """({condition|policy: sums}, meta) of one (group, seed) file."""
    with np.load(path, allow_pickle=False) as npz:
        meta = json.loads(str(npz["meta"][0]))
        out: dict[str, dict[str, np.ndarray]] = {}
        for k in npz.files:
            if ":" in k or "|" not in k:
                continue
            g, f = k.rsplit("|", 1)
            out.setdefault(g, {})[f] = np.asarray(npz[k], dtype=np.float64)
        runs = {k[5:]: [str(r) for r in npz[k]] for k in npz.files if k.startswith("runs:")}
    meta["runs"] = runs
    return out, meta


def pool(parts: list[dict[str, np.ndarray]]) -> dict[str, np.ndarray]:
    """Per-run sums added over seeds (same runs, same order)."""
    return {f: np.sum([p[f] for p in parts], axis=0) for f in parts[0]}


def spread(values: list[float]) -> dict[str, float]:
    v = np.asarray([x for x in values if math.isfinite(x)], dtype=np.float64)
    if not v.size:
        return {"min": float("nan"), "max": float("nan"), "sd": float("nan")}
    sd = float(v.std(ddof=1)) if v.size > 1 else float("nan")
    return {"min": float(v.min()), "max": float(v.max()), "sd": sd}


def summarise(cfg: CombinedConfig, root: Path) -> dict[str, Any]:
    from twin_ml.config import load_eval_config
    from twin_ml.evaluate import run_sums

    b = load_eval_config(root / cfg.eval_config).bootstrap
    data: dict[str, dict[int, Any]] = {}
    for g in cfg.groups:
        data[g] = {}
        for s in cfg.seeds:
            path = outpath(cfg, root, g, s)
            if not path.is_file():
                raise FileNotFoundError(f"{path} missing: run uv run poe combined-alarm first")
            data[g][s] = readsums(path)

    def condition(g: str, cond: str) -> dict[str, Any]:
        seeds = cfg.seeds
        runs = data[g][seeds[0]][1]["runs"][cond]
        for s in seeds[1:]:
            if data[g][s][1]["runs"][cond] != runs:
                raise ValueError(f"{g}/{cond}: seeds were evaluated on different runs")
        pooled = {p: pool([data[g][s][0][f"{cond}|{p}"] for s in seeds]) for p in cfg.policies}
        res: dict[str, Any] = {"n_runs": len(runs), "policies": {}, "paired": {}}
        for p in cfg.policies:
            boot = run_sums.bootstrap(pooled[p], b.n_resamples, b.seed, b.ci)
            per = {s: run_sums.point(data[g][s][0][f"{cond}|{p}"]) for s in seeds}
            res["policies"][p] = {
                m: {
                    "pooled": boot[m]["point"],
                    "lo": boot[m]["lo"],
                    "hi": boot[m]["hi"],
                    "seeds": {str(s): per[s].get(m, float("nan")) for s in seeds},
                    "spread": spread([per[s].get(m, float("nan")) for s in seeds]),
                }
                for m in cfg.metrics
            }
            res["policies"][p]["episodes"] = float(pooled[p]["episodes"].sum()) / len(seeds)
            res["policies"][p]["negative_h"] = (
                float(pooled[p]["negative_s"].sum()) / len(seeds) / 3600.0
            )
        drift = {}
        for p in ("autoencoder", "combined"):
            key = f"{cond}|p9{p}"
            if all(key in data[g][s][0] for s in seeds):
                old = run_sums.point(pool([data[g][s][0][key] for s in seeds]))
                new = run_sums.point(pooled[p])
                drift[p] = {m: {"refit": new[m], "p9": old[m]} for m in cfg.metrics}
        res["p9drift"] = drift
        for a, c in PAIRS:
            if a in pooled and c in pooled:
                res["paired"][f"{a}-{c}"] = run_sums.paired(
                    pooled[a], pooled[c], b.n_resamples, b.seed, b.ci, cfg.metrics
                )
        return res

    out: dict[str, Any] = {
        "label": cfg.label,
        "rule": {
            "supervised": cfg.supervised,
            "detector": cfg.detector,
            "percentile": cfg.percentile,
            "horizon_s": cfg.horizon,
            "combined": f"{cfg.supervised} OR {cfg.detector}, each sustained",
        },
        "seeds": cfg.seeds,
        "bootstrap": {"n_resamples": b.n_resamples, "seed": b.seed, "ci": b.ci},
        "experiments": {},
        "secondary": {},
        "checks": {},
    }
    for label, (g, cond) in cfg.experiments().items():
        out["experiments"][label] = {"group": g, "condition": cond} | condition(g, cond)
    for g, gc in cfg.groups.items():
        for cond in gc.secondary:
            out["secondary"][cond] = {"group": g} | condition(g, cond)
        for s in cfg.seeds:
            chk = data[g][s][1]["checks"]
            out["checks"][f"{g}/seed{s}"] = {
                "p9_match": {k[9:]: v for k, v in chk.items() if k.startswith("p9_match")},
                "predictions": {k[12:]: v for k, v in chk.items() if k.startswith("predictions:")},
                "source_runs": {k[11:]: v for k, v in chk.items() if k.startswith("source_run:")},
            }
    return out


def fmt(v: float, m: str) -> str:
    if not math.isfinite(v):
        return "n/a"
    if m == "miss_rate":
        return f"{v:.3f}"
    if m == "false_alarms_per_h":
        return f"{v:.3f}"
    return f"{v:.1f}"


def cell(r: dict[str, Any], m: str) -> str:
    sp = r["spread"]
    return (
        f"{fmt(r['pooled'], m)} [{fmt(r['lo'], m)}, {fmt(r['hi'], m)}]"
        f" (seeds {fmt(sp['min'], m)}-{fmt(sp['max'], m)})"
    )


def markdown(cfg: CombinedConfig, res: dict[str, Any]) -> str:
    b = res["bootstrap"]
    lines = [
        f"# Combined alarm evaluation ({res['label'].upper()})",
        "",
        f"> **{res['label'].upper()}.** The test sets of E1 to E5 were already used in earlier "
        "phases. These results are exploratory and were not pre-registered. No model, "
        "threshold or sustain time was changed for them.",
        "",
        "Generated by `uv run poe combined-alarm-report` from `config/impact_study/combined.yaml`. "
        f"Rule: {res['rule']['combined']}; autoencoder threshold at the per-kind "
        f"p{res['rule']['percentile']:g}; horizon +{res['rule']['horizon_s']} s. "
        f"Cells: seed-pooled value [{b['ci']:.0%} CI, {b['n_resamples']} run resamples, seed "
        f"{b['seed']}] (seeds min-max over {len(res['seeds'])} seeds {res['seeds']}).",
        "",
    ]

    def table(title: str, items: dict[str, Any], key: str) -> None:
        for m in cfg.metrics:
            lines.extend([f"### {title}: {m}", ""])
            head = "| " + key + " | runs | " + " | ".join(NAMES[p] for p in cfg.policies) + " |"
            lines.extend([head, "|" + "---|" * (len(cfg.policies) + 2)])
            for name, r in items.items():
                label = f"{name} ({r['condition']})" if "condition" in r else name
                row = [cell(r["policies"][p][m], m) for p in cfg.policies]
                lines.append(f"| {label} | {r['n_runs']} | " + " | ".join(row) + " |")
            lines.append("")

    table("Primary", res["experiments"], "experiment")
    lines.extend(["## Paired differences (same resampled runs)", ""])
    lines.append("| experiment | pair | " + " | ".join(cfg.metrics) + " |")
    lines.append("|" + "---|" * (len(cfg.metrics) + 2))
    for name, r in res["experiments"].items():
        for pair, d in r["paired"].items():
            row = []
            for m in cfg.metrics:
                x = d[m]
                star = " *" if x["excludes_zero"] else ""
                row.append(f"{fmt(x['point'], m)} [{fmt(x['lo'], m)}, {fmt(x['hi'], m)}]{star}")
            lines.append(f"| {name} | {pair} | " + " | ".join(row) + " |")
    lines.extend(["", "`*` = the CI excludes zero.", ""])
    if res["secondary"]:
        lines.extend(["## Secondary conditions", ""])
        table("Secondary", res["secondary"], "condition")
    lines.extend(["## Checks", ""])
    lines.append(
        "The autoencoder is refitted from its fixed seed (Phase 9 did not store the fitted "
        "model). Where Phase 9 stored its alarms for the same windows, the counts below give the "
        "windows whose recomputed sustained alarm differs; the table after them gives the same "
        "metrics computed from the stored Phase 9 alarms (seed-pooled point values)."
    )
    lines.append("")
    for k, c in res["checks"].items():
        parts = [
            f"{n} {v['differ']}/{v['windows']}" for n, v in c["p9_match"].items() if v is not None
        ]
        lines.append(
            f"- {k}: windows differing from Phase 9: " + ("; ".join(parts) or "none stored")
        )
        for n, v in c["predictions"].items():
            lines.append(f"  - stored clean test predictions, {n}: {json.dumps(v, default=str)}")
    lines.extend(
        ["", "| condition | policy | metric | refit | Phase 9 alarms |", "|---|---|---|---|---|"]
    )
    for items in (res["experiments"], res["secondary"]):
        for name, r in items.items():
            for p, ms in r.get("p9drift", {}).items():
                for m, v in ms.items():
                    lines.append(
                        f"| {name} | {p} | {m} | {fmt(v['refit'], m)} | {fmt(v['p9'], m)} |"
                    )
    lines.append("")
    return "\n".join(lines)


def plot(cfg: CombinedConfig, res: dict[str, Any], path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from twin_ml.impact_study.style import POLICYCOLORS, styleaxes

    exps = list(res["experiments"])
    shown = [m for m in ("miss_rate", "lead_mean_s", "false_alarms_per_h") if m in cfg.metrics]
    fig, axes = plt.subplots(1, len(shown), figsize=(4.2 * len(shown), 3.6), squeeze=False)
    width = 0.8 / len(cfg.policies)
    for ax, m in zip(axes[0], shown, strict=True):
        for i, p in enumerate(cfg.policies):
            x = np.arange(len(exps)) + (i - (len(cfg.policies) - 1) / 2) * width
            r = [res["experiments"][e]["policies"][p][m] for e in exps]
            y = np.array([v["pooled"] for v in r])
            lo = np.array([v["lo"] for v in r])
            hi = np.array([v["hi"] for v in r])
            err = np.vstack([np.maximum(y - lo, 0), np.maximum(hi - y, 0)])
            ax.bar(x, y, width, color=POLICYCOLORS[p], label=NAMES[p])
            ax.errorbar(x, y, yerr=err, fmt="none", ecolor="#444444", elinewidth=0.8, capsize=2)
        ax.set_xticks(np.arange(len(exps)), exps)
        ax.set_title(TITLES.get(m, m))
        styleaxes(ax)
    axes[0][0].legend(frameon=False, fontsize=8, loc="upper left")
    fig.suptitle(f"Combined alarm, {res['label']} (95 % CI by run)", fontsize=10)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m twin_ml.impact_study.combinedreport")
    p.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    args = p.parse_args(argv)
    root = Path()
    cfg = load_combined_config(args.config)
    res = summarise(cfg, root)
    out = root / cfg.report_dir
    out.mkdir(parents=True, exist_ok=True)
    base = out / cfg.report_name
    base.with_suffix(".json").write_text(json.dumps(res, indent=2, default=str) + "\n", "utf-8")
    base.with_suffix(".md").write_text(markdown(cfg, res), "utf-8")
    plot(cfg, res, base.with_suffix(".png"))
    print(f"written {base}.json/.md/.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
