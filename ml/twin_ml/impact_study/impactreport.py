"""Report of the impact study: ``<report_dir>/<report_name>.{json,md,png}``.

Reads ``<out_dir>/rows.jsonl`` of :mod:`twin_ml.impact_study.impact`. Per assumption setting, alarm
condition and policy:

* lost parts per run (= per hour; each run is one hour): no-fault reference parts minus the
  policy's parts, plus ``falsealarm_parts`` per false action;
* benefit = lost(none) - lost(policy), paired by run; the model seeds are averaged per run first;
  95 % percentile bootstrap over runs (``eval.yaml`` resamples and seed); spread over seeds;
* the decision of ``impact.yaml`` (benefit / harm / no clear benefit);
* starved, blocked and down time, and the action counts, as means per run.

Every number is computed here from the simulated rows. Run: ``uv run poe impact-study-report``.
"""

from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from twin_ml.impact_study.impact import DEFAULT_CONFIG, ImpactConfig, load_impact_config

COUNTS = ("actions", "prevented", "late", "false_actions", "trips", "skipped_in_maintenance")
TIMES = ("starved_s", "blocked_s", "downtime_s")
NAMES = {
    "none": "No early warning",
    "threshold": "Threshold rule",
    "gru": "GRU",
    "combined": "Combined (GRU or autoencoder)",
    "autoencoder": "Autoencoder",
}


def readrows(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def bootmean(x: np.ndarray, n: int, seed: int, ci: float) -> tuple[float, float, float]:
    """Mean and percentile CI of the mean, resampling runs."""
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, x.size, size=(n, x.size))
    means = x[idx].mean(axis=1)
    a = (1 - ci) / 2
    return float(x.mean()), float(np.quantile(means, a)), float(np.quantile(means, 1 - a))


def decide(lo: float, hi: float) -> str:
    if lo > 0:
        return "benefit"
    if hi < 0:
        return "harm"
    return "no clear benefit"


def summarise(cfg: ImpactConfig, rows: list[dict[str, Any]], root: Path) -> dict[str, Any]:
    from twin_ml.config import load_eval_config
    from twin_ml.impact_study.config import load_combined_config

    ccfg = load_combined_config(root / cfg.combined_config)
    b = load_eval_config(root / ccfg.eval_config).bootstrap
    ref = {r["run"]: r["produced"] for r in rows if r["policy"] == "nofault"}
    runs = sorted(ref)
    bysim: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        if r["policy"] != "nofault" and r["setting"] != "check":
            bysim[r["simkey"]].append(r)
    out: dict[str, Any] = {
        "label": cfg.label,
        "runs": len(runs),
        "bootstrap": {"n_resamples": b.n_resamples, "seed": b.seed, "ci": b.ci},
        "base": cfg.base.model_dump(mode="json"),
        "settings": [],
    }
    conds = [cfg.alarm_condition, *cfg.secondary_conditions]
    for name, value, a in cfg.settings():
        group = bysim[a.simkey()]
        cost = a.falsealarm_parts
        nonerow = {r["run"]: r for r in group if r["policy"] == "none"}
        if set(nonerow) != set(runs):
            raise ValueError(f"setting {name}={value}: 'none' rows missing for some runs")
        lostnone = np.array([ref[r] - nonerow[r]["produced"] for r in runs], dtype=float)
        entry: dict[str, Any] = {
            "setting": name,
            "value": value,
            "assumptions": a.model_dump(mode="json"),
            "none": {
                "lost_parts": float(lostnone.mean()),
                **{k: float(np.mean([nonerow[r][k] for r in runs])) for k in TIMES + COUNTS},
            },
            "conditions": {},
        }
        for cond in conds:
            if cond != cfg.alarm_condition and name != "base":
                continue
            res: dict[str, Any] = {}
            for p in cfg.policies:
                if p == "none":
                    continue
                prow = [r for r in group if r["policy"] == p and r["cond"] == cond]
                if not prow:
                    continue
                seeds = sorted({r["seed"] for r in prow}, key=lambda s: -1 if s is None else s)
                per: dict[Any, dict[str, dict[str, Any]]] = {
                    s: {r["run"]: r for r in prow if r["seed"] == s} for s in seeds
                }
                lost = np.array(
                    [
                        [
                            ref[r] - per[s][r]["produced"] + cost * per[s][r]["false_actions"]
                            for r in runs
                        ]
                        for s in seeds
                    ],
                    dtype=float,
                )
                benefit = lostnone[None, :] - lost  # (seeds, runs)
                mean, lo, hi = bootmean(benefit.mean(axis=0), b.n_resamples, b.seed, b.ci)
                seedmeans = benefit.mean(axis=1)
                extra = {
                    k: float(np.mean([[per[s][r][k] for r in runs] for s in seeds]))
                    for k in TIMES + COUNTS
                }
                d = {}
                for k in ("starved_s", "blocked_s"):
                    diff = np.array(
                        [[nonerow[r][k] - per[s][r][k] for r in runs] for s in seeds], dtype=float
                    ).mean(axis=0)
                    m2, l2, h2 = bootmean(diff, b.n_resamples, b.seed, b.ci)
                    d[f"{k}_saved"] = {"mean": m2, "lo": l2, "hi": h2}
                res[p] = {
                    "lost_parts": float(lost.mean()),
                    "benefit": {"mean": mean, "lo": lo, "hi": hi},
                    "decision": decide(lo, hi),
                    "seeds": [None if s is None else int(s) for s in seeds],
                    "seed_benefit": [float(v) for v in seedmeans],
                    "seed_min": float(seedmeans.min()),
                    "seed_max": float(seedmeans.max()),
                    **extra,
                    **d,
                }
            entry["conditions"][cond] = res
        out["settings"].append(entry)
    out["nofault_parts_mean"] = float(np.mean([ref[r] for r in runs]))
    out["no_benefit_or_harm"] = [
        {
            "setting": e["setting"],
            "value": e["value"],
            "policy": p,
            "decision": v["decision"],
            "benefit": v["benefit"],
        }
        for e in out["settings"]
        for p, v in e["conditions"].get(cfg.alarm_condition, {}).items()
        if v["decision"] != "benefit"
    ]
    return out


def num(v: Any, d: int = 1) -> str:
    if v is None or (isinstance(v, float) and not math.isfinite(v)):
        return "n/a"
    return f"{v:.{d}f}"


def ci(x: dict[str, float]) -> str:
    return f"{num(x['mean'])} [{num(x['lo'])}, {num(x['hi'])}]"


def markdown(cfg: ImpactConfig, res: dict[str, Any]) -> str:
    b = res["bootstrap"]
    base = res["settings"][0]
    lines = [
        "# Downstream impact of early warning (simulation estimate)",
        "",
        f"> **{res['label']}.** Every number below is a simulation estimate under the "
        "assumptions in `config/impact_study/impact.yaml` (A1 to A6 in its header). It is not a "
        "measurement on a real line.",
        "",
        "Generated by `uv run poe impact-study-report`. "
        f"{res['runs']} E1 test runs of Line 1, each one hour. Mean parts made by the no-fault "
        f"reference run: {num(res['nofault_parts_mean'])}. Benefit = parts lost without early "
        "warning minus parts lost with the policy, per run (per hour), model seeds averaged; "
        f"[{b['ci']:.0%} CI, {b['n_resamples']} run resamples, seed {b['seed']}].",
        "",
        "## Base assumptions",
        "",
        "| assumption | value |",
        "|---|---|",
    ]
    lines += [f"| {k} | {v} |" for k, v in res["base"].items()]
    for cond, pols in base["conditions"].items():
        lines += [
            "",
            f"## Base case, alarms from `{cond}` data",
            "",
            "| policy | lost parts / h | benefit / h | decision | seeds min-max"
            " | starved s saved / h | blocked s saved / h"
            " | actions | prevented | late | false | trips |",
            "|" + "---|" * 12,
        ]
        n = base["none"]
        lines.append(
            f"| {NAMES['none']} | {num(n['lost_parts'])} | - | - | - | - | - | "
            f"{num(n['actions'])} | {num(n['prevented'])} | {num(n['late'])} | "
            f"{num(n['false_actions'])} | {num(n['trips'])} |"
        )
        for p, v in pols.items():
            lines.append(
                f"| {NAMES[p]} | {num(v['lost_parts'])} | {ci(v['benefit'])} | {v['decision']} | "
                f"{num(v['seed_min'])}-{num(v['seed_max'])} | {ci(v['starved_s_saved'])} | "
                f"{ci(v['blocked_s_saved'])} | {num(v['actions'])} | {num(v['prevented'])} | "
                f"{num(v['late'])} | {num(v['false_actions'])} | {num(v['trips'])} |"
            )
    lines += ["", "## Sensitivity (one assumption at a time, alarms from clean data)", ""]
    pols = [p for p in cfg.policies if p != "none"]
    lines += ["| assumption | value | " + " | ".join(NAMES[p] for p in pols) + " |"]
    lines += ["|" + "---|" * (len(pols) + 2)]
    for e in res["settings"][1:]:
        c = e["conditions"][cfg.alarm_condition]
        cells = [f"{ci(c[p]['benefit'])} {mark(c[p]['decision'])}" for p in pols if p in c]
        lines.append(f"| {e['setting']} | {e['value']} | " + " | ".join(cells) + " |")
    lines += [
        "",
        "Marks: `+` benefit (CI above 0), `-` harm (CI below 0), "
        "`0` no clear benefit (CI contains 0).",
        "",
        "## Where early warning gives no clear benefit or does harm",
        "",
    ]
    if res["no_benefit_or_harm"]:
        for x in res["no_benefit_or_harm"]:
            lines.append(
                f"- {x['setting']} = {x['value']}: {NAMES[x['policy']]}, {x['decision']} "
                f"(benefit {ci(x['benefit'])} parts / h)"
            )
    else:
        lines.append("- none of the settings run")
    lines.append("")
    return "\n".join(lines)


def mark(decision: str) -> str:
    return {"benefit": "+", "harm": "-"}.get(decision, "0")


def plot(cfg: ImpactConfig, res: dict[str, Any], path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from twin_ml.impact_study.style import MUTED, POLICYCOLORS, styleaxes

    names = list(cfg.sweep)
    cols = 3
    rowsn = math.ceil(len(names) / cols)
    fig, axes = plt.subplots(rowsn, cols, figsize=(4.0 * cols, 3.0 * rowsn), squeeze=False)
    pols = [p for p in cfg.policies if p != "none"]
    for k, name in enumerate(names):
        ax = axes[k // cols][k % cols]
        es = [e for e in res["settings"] if e["setting"] == name]
        x = np.arange(len(es))
        for p in pols:
            v = [e["conditions"][cfg.alarm_condition][p]["benefit"] for e in es]
            y = np.array([u["mean"] for u in v])
            ax.plot(
                x, y, color=POLICYCOLORS[p], linewidth=2, marker="o", markersize=4, label=NAMES[p]
            )
            ax.fill_between(
                x,
                [u["lo"] for u in v],
                [u["hi"] for u in v],
                color=POLICYCOLORS[p],
                alpha=0.15,
                linewidth=0,
            )
        ax.axhline(0, color=MUTED, linewidth=0.8)
        ax.set_xticks(x, [label(e["value"]) for e in es], fontsize=7)
        ax.set_title(name, fontsize=9)
        styleaxes(ax)
        if k % cols == 0:
            ax.set_ylabel("benefit, parts / h", fontsize=8)
    for k in range(len(names), rowsn * cols):
        axes[k // cols][k % cols].axis("off")
    axes[0][0].legend(frameon=False, fontsize=7, loc="best")
    fig.suptitle(
        "Parts saved per hour vs no early warning (simulation estimate, 95 % CI by run)",
        fontsize=10,
    )
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def label(v: Any) -> str:
    if isinstance(v, list):
        return f"{v[0]:g}-{v[1]:g}"
    return f"{v:g}" if isinstance(v, int | float) else str(v)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m twin_ml.impact_study.impactreport")
    p.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    p.add_argument("--rows", type=Path, help="rows file (default <out_dir>/rows.jsonl)")
    args = p.parse_args(argv)
    root = Path()
    cfg = load_impact_config(args.config)
    rows = readrows(args.rows or root / cfg.out_dir / "rows.jsonl")
    res = summarise(cfg, rows, root)
    out = root / cfg.report_dir
    out.mkdir(parents=True, exist_ok=True)
    base = out / cfg.report_name
    base.with_suffix(".json").write_text(json.dumps(res, indent=2) + "\n", "utf-8")
    base.with_suffix(".md").write_text(markdown(cfg, res), "utf-8")
    plot(cfg, res, base.with_suffix(".png"))
    print(f"written {base}.json/.md/.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
