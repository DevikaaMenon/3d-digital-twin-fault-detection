"""Write chapter/impact.md and chapter/data/impact.csv from the saved impact simulation rows.

Adds what the generated report does not show: lost output, starved time and blocked time per
policy with 95 % CIs (run bootstrap, the same method and settings as the report), for the base
case and for every swept assumption value. Benefit decisions and the list of no-benefit / harm
cases are copied from experiments/results/chapter_impact.md by this script.

Inputs (read only): data/chapter/impact/rows.jsonl, config/chapter/impact.yaml,
experiments/results/chapter_impact.md, chapter/data/reprocheck.json.
Run from the repo root:  uv run python chapter/scripts/impact.py
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from twin_ml.chapter.config import load_combined_config
from twin_ml.chapter.impact import load_impact_config
from twin_ml.chapter.impactreport import bootmean, readrows
from twin_ml.config import load_eval_config

ROOT = Path(__file__).resolve().parents[2]
CFG = ROOT / "config" / "chapter" / "impact.yaml"
ROWS = ROOT / "data" / "chapter" / "impact" / "rows.jsonl"
REPORT = ROOT / "experiments" / "results" / "chapter_impact.md"
REPRO = ROOT / "chapter" / "data" / "reprocheck.json"
OUT = ROOT / "chapter" / "impact.md"
CSV = ROOT / "chapter" / "data" / "impact.csv"
NAMES = {
    "none": "No early warning",
    "threshold": "Threshold rule",
    "gru": "GRU",
    "combined": "Combined (GRU or autoencoder)",
}
METRICS = {"lost": "lost parts / h", "starved_s": "starved s / h", "blocked_s": "blocked s / h"}


def fmt(m: float, lo: float, hi: float) -> str:
    return f"{m:.1f} [{lo:.1f}, {hi:.1f}]"


def section(text: str, start: str, stop: str | None) -> str:
    i = text.index(start)
    j = text.index(stop, i) if stop else len(text)
    return text[i:j].strip() + "\n"


def compute() -> tuple[list[dict[str, Any]], int]:
    cfg = load_impact_config(CFG)
    ccfg = load_combined_config(ROOT / cfg.combined_config)
    b = load_eval_config(ROOT / ccfg.eval_config).bootstrap
    rows = readrows(ROWS)
    ref = {r["run"]: r["produced"] for r in rows if r["policy"] == "nofault"}
    runs = sorted(ref)
    bysim: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        if r["policy"] != "nofault" and r["setting"] != "check":
            bysim[r["simkey"]].append(r)
    out = []
    conds = [cfg.alarm_condition, *cfg.secondary_conditions]
    for name, value, a in cfg.settings():
        group = bysim[a.simkey()]
        for cond in conds:
            if cond != cfg.alarm_condition and name != "base":
                continue
            for p in cfg.policies:
                if p == "none":
                    prow = [r for r in group if r["policy"] == "none"]
                else:
                    prow = [r for r in group if r["policy"] == p and r["cond"] == cond]
                seeds = sorted({r["seed"] for r in prow}, key=lambda s: -1 if s is None else s)
                per = {s: {r["run"]: r for r in prow if r["seed"] == s} for s in seeds}
                vals = {
                    "lost": [
                        [
                            ref[r]
                            - per[s][r]["produced"]
                            + a.falsealarm_parts * per[s][r]["false_actions"]
                            for r in runs
                        ]
                        for s in seeds
                    ],
                    "starved_s": [[per[s][r]["starved_s"] for r in runs] for s in seeds],
                    "blocked_s": [[per[s][r]["blocked_s"] for r in runs] for s in seeds],
                }
                row: dict[str, Any] = {
                    "setting": name,
                    "value": json.dumps(value),
                    "condition": cond,
                    "policy": p,
                }
                for k, v in vals.items():
                    x = np.asarray(v, dtype=float).mean(axis=0)  # seeds averaged per run
                    m, lo, hi = bootmean(x, b.n_resamples, b.seed, b.ci)
                    row |= {k: m, f"{k}lo": lo, f"{k}hi": hi}
                out.append(row)
    return out, len(runs)


def table(res: list[dict[str, Any]], metric: str) -> str:
    pols = list(NAMES)
    lines = ["| assumption | value | " + " | ".join(NAMES[p] for p in pols) + " |"]
    lines.append("|---|---|" + "---|" * len(pols))
    keyed = {(r["setting"], r["value"], r["policy"]): r for r in res if r["condition"] == "clean"}
    order = list(dict.fromkeys((r["setting"], r["value"]) for r in res if r["setting"] != "base"))
    for s, v in order:
        cells = [
            fmt(
                keyed[(s, v, p)][metric],
                keyed[(s, v, p)][f"{metric}lo"],
                keyed[(s, v, p)][f"{metric}hi"],
            )
            for p in pols
        ]
        lines.append(f"| {s} | {json.loads(v)} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def main() -> None:
    res, nruns = compute()
    CSV.parent.mkdir(parents=True, exist_ok=True)
    with CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(res[0]))
        w.writeheader()
        w.writerows(res)

    report = REPORT.read_text(encoding="utf-8")
    repro = json.loads(REPRO.read_text(encoding="utf-8")) if REPRO.exists() else None
    base = [r for r in res if r["setting"] == "base"]

    parts = [
        "# Downstream impact on one simulated line\n",
        "> **A simulation under stated assumptions.** Every number is an estimate from the line "
        "simulator under the assumptions in `config/chapter/impact.yaml` (annotated in "
        "`chapter/impact-assumptions.yaml`; none of them has a published source). It is **not** "
        "a measurement of real supply chain impact: no shipments, inventory, orders or other "
        "sites are modelled. Assumptions, metrics and the decision rule were committed before "
        "the first run (227f468); the alarm times are post-hoc (feature 1).\n",
        "Generated by `chapter/scripts/impact.py`. Do not edit by hand.\n",
        f"- {nruns} E1 test runs of Line 1, one hour each; per run = per hour.",
        "- Cells: mean [95 % CI], bootstrap over runs (1000 resamples, seed 11); model seeds "
        "0-2 averaged per run.",
        "- Lost parts = parts of the no-fault reference run minus parts under the policy, plus "
        "the false-alarm cost. Starved and blocked seconds are summed over the four machines.",
    ]
    if repro:
        ok = repro["missing"] == 0 and repro["extra"] == 0 and repro["differing"] == 0
        parts.append(
            f"- Reproducibility: a re-run from the committed design into a separate folder gave "
            f"{repro['rerun']} of {repro['rows']} rows, {repro['differing']} differing "
            f"({'identical' if ok else 'NOT identical'}); `chapter/scripts/reprocheck.py`."
        )
    parts.append("\n## 1. Base case: lost output, starved and blocked time\n")
    for cond in dict.fromkeys(r["condition"] for r in base):
        parts.append(f"Alarms from `{cond}` data.\n")
        parts.append("| policy | lost parts / h | starved s / h | blocked s / h |")
        parts.append("|---|---|---|---|")
        for r in base:
            if r["condition"] == cond:
                cells = [fmt(r[k], r[f"{k}lo"], r[f"{k}hi"]) for k in METRICS]
                parts.append(f"| {NAMES[r['policy']]} | " + " | ".join(cells) + " |")
        parts.append("")
    parts.append(
        "## 2. Benefit over no early warning, base case\n\n"
        "Copied from `experiments/results/chapter_impact.md` (benefit = lost parts without "
        "warning minus lost parts with the policy, paired by run).\n"
    )
    for cond in ("clean", "noise_20", "mcar_20"):
        sec = section(report, f"## Base case, alarms from `{cond}` data", "\n## ")
        parts.append(sec.replace("## Base case", "### Base case"))
    parts.append("## 3. Every assumed value varied (one at a time, alarms from clean data)\n")
    parts.append("### 3a. Benefit and decision (copied from the report)\n")
    sens = section(report, "## Sensitivity", "## Where early warning")
    parts.append(sens.split("\n", 1)[1].strip() + "\n")
    for k, title in (
        ("lost", "3b. Lost parts / h"),
        ("starved_s", "3c. Starved s / h"),
        ("blocked_s", "3d. Blocked s / h"),
    ):
        parts.append(f"### {title} for every value\n")
        parts.append(table(res, k))
    parts.append("## 4. Where early warning gives no clear benefit or does harm\n")
    harm = section(report, "## Where early warning gives no clear benefit or does harm", None)
    parts.append(harm.split("\n", 1)[1].strip() + "\n")
    parts.append(
        "## 5. Limits (from the design, `chapter/impact-design.md` section 5)\n\n"
        "- One simulated line with four machines; costs in parts, not money; no supply chain "
        "quantities.\n"
        "- One action only (planned maintenance); belt jams cannot be prevented.\n"
        "- Open loop: alarms come from the no-action run.\n"
        "- After an action the simulator's random streams diverge, and planned maintenance can "
        "absorb a fault onset that was due during it.\n"
        "- The threshold rule is strong in this simulator (`chapter/risks.md`, risks 2 and 3).\n"
    )
    OUT.write_text("\n".join(parts), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} and {CSV.relative_to(ROOT)} ({len(res)} rows)")


if __name__ == "__main__":
    main()
