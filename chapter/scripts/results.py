"""Results tables (CSV) and data graphs (300 dpi TIFF) for the chapter, from saved results only.

Nothing is retrained or re-simulated. Inputs (read only):
  experiments/results/E1_clean.json, robustness.json, e5_explain.json, real_data.json,
  live_inference.json, chapter_combined_alarm.json, chapter_impact.json, and
  chapter/data/impact.csv (from chapter/scripts/impact.py).
Outputs: chapter/results/*.csv, chapter/results/*.tif and chapter/results/README.md.
No diagrams: every figure plots measured or simulated values.
Run from the repo root:  uv run python chapter/scripts/results.py
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from twin_ml.chapter.style import MUTED, POLICYCOLORS, TEXT, styleaxes

ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / "experiments" / "results"
OUT = ROOT / "chapter" / "results"
DPI = 300
INK = "#191919"
BASE = "#999999"  # baselines (threshold, persistence) in single-series dot plots
HORIZON = "30"
NAMES = {
    "persistence": "Persistence",
    "threshold": "Threshold rule",
    "rf": "Random Forest",
    "xgb": "XGBoost",
    "lstm": "LSTM",
    "gru": "GRU",
    "transformer": "Transformer",
}
CONDS = {
    "noise_20": "E2 noise 20 %",
    "mcar_20": "E3 missing 20 %",
    "sf_all": "E3 sensor faults",
    "e4_high": "E4 high load",
}
done: list[tuple[str, str]] = []


def load(name: str) -> Any:
    return json.loads((RES / name).read_text(encoding="utf-8"))


def writecsv(name: str, rows: list[dict[str, Any]], what: str) -> None:
    with (OUT / name).open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    done.append((name, what))


def savefig(fig: Any, name: str, what: str) -> None:
    fig.savefig(OUT / name, dpi=DPI, format="tiff", pil_kwargs={"compression": "tiff_lzw"})
    plt.close(fig)
    done.append((name, what))


def num(x: Any) -> float | None:
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else float(x)


# ---------------------------------------------------------------- tables


def e1() -> list[dict[str, Any]]:
    d = load("E1_clean.json")
    rows = []
    for m in d["models"]:
        ci = m["ci"][HORIZON]
        row: dict[str, Any] = {"model": NAMES.get(m["model"], m["model"]), "seeds": len(m["seeds"])}
        for k in ("miss_rate", "lead_mean_s", "rel_lead_mean_s", "false_alarms_per_h"):
            c = ci[k]
            row[k] = num(c["point"]["mean"])
            row[f"{k}_sd_seeds"] = num(c["point"]["std"])
            row[f"{k}_lo"] = num(c["lo"]["mean"])
            row[f"{k}_hi"] = num(c["hi"]["mean"])
        row["episodes"] = m["early_warning"][HORIZON]["episodes"]
        rows.append(row)
    writecsv(
        "table_e1_early_warning.csv",
        rows,
        "E1 clean, +30 s: miss rate, lead, lead vs simulator WARNING, false alarms/h; mean "
        "over seeds, seed SD, 95 % run CI",
    )
    return rows


def robustness() -> list[dict[str, Any]]:
    d = load("robustness.json")["primary"]
    rows = []
    for cond, v in d.items():
        for model, vals in v["values"].items():
            row: dict[str, Any] = {
                "condition": CONDS.get(cond, cond),
                "model": NAMES.get(model, model),
            }
            for k in (
                "miss_rate",
                "rel_lead_mean_s",
                "false_alarms_per_h",
                "ece_cal",
                "cov_mondrian_lac_FAULT",
            ):
                c = vals[k]
                row[k] = num(c["point"])
                row[f"{k}_lo"] = num(c["lo"])
                row[f"{k}_hi"] = num(c["hi"])
                row[f"{k}_sd_seeds"] = num(c.get("std"))
            rows.append(row)
    writecsv(
        "table_e2_e4_robustness.csv",
        rows,
        "E2-E4 primary outcomes per condition and model (+30 s): miss rate, lead vs simulator "
        "WARNING, false alarms/h, ECE, Mondrian FAULT coverage; 95 % run CI, seed SD",
    )
    return rows


def e5() -> list[dict[str, Any]]:
    d = load("e5_explain.json")["primary"]["early_warning"]
    rows = []
    for p in d:
        row: dict[str, Any] = {"policy": p["label"], "kind": p["kind"], "seeds": p["seeds"]}
        for k in ("miss_rate", "rel_lead_mean_s", "false_alarms_per_h"):
            c = p["values"][k]
            row[k] = num(c["point"])
            row[f"{k}_lo"] = num(c["lo"])
            row[f"{k}_hi"] = num(c["hi"])
            row[f"{k}_sd_seeds"] = num(c.get("std"))
        rows.append(row)
    writecsv(
        "table_e5_unseen_fault.csv",
        rows,
        "E5 unseen fault: miss rate and lead vs simulator WARNING on E5, false alarms/h on "
        "clean test runs; all Phase 9 policies; mean of per-seed values, 95 % run CI",
    )
    return rows


def combined() -> list[dict[str, Any]]:
    d = load("chapter_combined_alarm.json")
    rows = []
    for exp, v in d["experiments"].items():
        for pol, vals in v["policies"].items():
            row: dict[str, Any] = {
                "experiment": exp,
                "condition": v["condition"],
                "runs": v["n_runs"],
                "policy": pol,
            }
            for k in ("miss_rate", "lead_mean_s", "rel_lead_mean_s", "false_alarms_per_h"):
                c = vals[k]
                row[k] = num(c["pooled"])
                row[f"{k}_lo"] = num(c["lo"])
                row[f"{k}_hi"] = num(c["hi"])
                row[f"{k}_seedmin"] = num(c["spread"]["min"])
                row[f"{k}_seedmax"] = num(c["spread"]["max"])
            rows.append(row)
    writecsv(
        "table_combined_alarm.csv",
        rows,
        "POST-HOC combined alarm (GRU OR autoencoder, live rule) vs each alone and the "
        "threshold rule, E1-E5; seeds pooled, 95 % run CI, seed range",
    )
    return rows


def impact() -> list[dict[str, Any]]:
    d = load("chapter_impact.json")
    rows = []
    for e in d["settings"]:
        for cond, pols in e["conditions"].items():
            for pol, v in pols.items():
                rows.append(
                    {
                        "setting": e["setting"],
                        "value": json.dumps(e["value"]),
                        "alarms_from": cond,
                        "policy": pol,
                        "benefit_parts_per_h": v["benefit"]["mean"],
                        "benefit_lo": v["benefit"]["lo"],
                        "benefit_hi": v["benefit"]["hi"],
                        "decision": v["decision"],
                        "seed_min": v["seed_min"],
                        "seed_max": v["seed_max"],
                    }
                )
    writecsv(
        "table_impact_benefit.csv",
        rows,
        "SIMULATION UNDER ASSUMPTIONS: benefit over no early warning (lost parts/h saved) for "
        "the base case and every swept value; 95 % run CI; decision",
    )
    src = ROOT / "chapter" / "data" / "impact.csv"
    with src.open(encoding="utf-8") as f:
        absrows = list(csv.DictReader(f))
    writecsv(
        "table_impact_lost_starved_blocked.csv",
        absrows,
        "SIMULATION UNDER ASSUMPTIONS: lost parts/h, starved s/h, blocked s/h per policy, "
        "base case and every swept value; 95 % run CI",
    )
    return rows


def realdata() -> None:
    r = load("real_data.json")["results"]
    rows = []
    for grp, v in r["azure"]["primary"].items():
        m = v["mean"]
        rows.append(
            {
                "dataset": "Azure PdM (public benchmark, SYNTHETIC)",
                "method": grp,
                "detection_rate": num(m["detection_rate"]["point"]),
                "detection_rate_lo": num(m["detection_rate"]["lo"]),
                "detection_rate_hi": num(m["detection_rate"]["hi"]),
                "lead_mean_h": num(m["lead_mean_h"]["point"]),
                "false_alarms_per_day": num(m["false_alarms_per_day"]["point"]),
                "warned": num(m["warned_count"]["point"]),
                "evaluable": num(m["evaluable"]["point"]),
                "chance_expected": num(m["chance_expected"]["point"]),
            }
        )
    writecsv(
        "table_real_azure.csv",
        rows,
        "Azure PdM (synthetic benchmark, not real machines) primary outcomes; 95 % "
        "machine-bootstrap CI for detection rate",
    )
    rows = []
    for meth, v in r["metropt3"]["primary"].items():
        for seed, s in v["seeds"].items():
            ev = s["events"]
            rows.append(
                {
                    "dataset": "MetroPT-3 (metro train compressor, real)",
                    "method": meth,
                    "seed": seed,
                    "warned": sum(1 for x in ev if x["warned"] == "yes"),
                    "evaluable": sum(1 for x in ev if x["warned"] in ("yes", "no")),
                    "warned_saved": num(s["points"]["warned_count"]),
                    "evaluable_saved": num(s["points"]["evaluable"]),
                    "chance_expected": num(s["points"]["chance_expected"]),
                    "chance_p": num(s["points"]["chance_p"]),
                    "false_alarms_per_day": num(s["points"]["false_alarms_per_day"]),
                    "lead_mean_h": num(s["points"]["lead_mean_h"]),
                }
            )
    writecsv(
        "table_real_metropt3.csv",
        rows,
        "MetroPT-3 (four failures): warned / evaluable failures, chance expectation, false "
        "alarms/day per method and seed; no CIs (four events)",
    )


def latency() -> None:
    rows = []
    for x in load("live_inference.json")["latency"]:
        pm = x["per_machine_ms"]
        rows.append(
            {
                "model": x["model"],
                "n": pm["n"],
                "p50_ms": pm["p50"],
                "p95_ms": pm["p95"],
                "max_ms": pm["max"],
                "budget_ms": x["budget_ms"],
            }
        )
    writecsv(
        "table_live_latency.csv",
        rows,
        "Live prediction time per machine per tick (replay of one test run, CPU)",
    )


# ---------------------------------------------------------------- figures


def dotplot(
    ax: Any,
    labels: list[str],
    pts: list[float],
    lo: list[float],
    hi: list[float],
    colors: list[str],
) -> None:
    y = list(range(len(labels)))[::-1]
    for yi, p, a, b, c in zip(y, pts, lo, hi, colors, strict=True):
        ax.plot([a, b], [yi, yi], color=c, linewidth=2, solid_capstyle="round")
        ax.plot([p], [yi], "o", color=c, markersize=6, markeredgecolor="white", markeredgewidth=1)
    ax.set_yticks(y)
    ax.set_yticklabels(labels)
    ax.yaxis.grid(False)
    ax.xaxis.grid(True, color="#e7e7e7", linewidth=0.6)


def fige1(rows: list[dict[str, Any]]) -> None:
    order = [
        "Persistence",
        "Threshold rule",
        "Random Forest",
        "XGBoost",
        "LSTM",
        "GRU",
        "Transformer",
    ]
    by = {r["model"]: r for r in rows}
    fig, ax = plt.subplots(figsize=(6, 3.2))
    styleaxes(ax)
    dotplot(
        ax,
        order,
        [by[m]["rel_lead_mean_s"] for m in order],
        [by[m]["rel_lead_mean_s_lo"] for m in order],
        [by[m]["rel_lead_mean_s_hi"] for m in order],
        [BASE if m in ("Persistence", "Threshold rule") else POLICYCOLORS["gru"] for m in order],
    )
    ax.axvline(0, color=MUTED, linewidth=0.8)
    ax.set_xlabel(
        "Lead before the simulator's WARNING (s), mean and 95 % CI over test runs",
        fontsize=8,
        color=MUTED,
    )
    fig.tight_layout()
    savefig(
        fig,
        "fig_e1_lead.tif",
        "E1 clean, +30 s: lead before the simulator's WARNING per model (26 episodes; "
        "persistence always 2 s late, so no CI width); dot = mean over seeds, bar = 95 % run "
        "CI; grey = baselines",
    )


def fige5(rows: list[dict[str, Any]]) -> None:
    keep = [
        "Threshold rule",
        "RF",
        "XGBoost",
        "LSTM",
        "GRU",
        "Transformer",
        "Isolation Forest (p99.9)",
        "Autoencoder (p99.9)",
        "GRU OR Autoencoder",
    ]
    by = {r["policy"]: r for r in rows}
    col = {
        "Threshold rule": BASE,
        "Autoencoder (p99.9)": POLICYCOLORS["autoencoder"],
        "GRU OR Autoencoder": POLICYCOLORS["combined"],
        "GRU": POLICYCOLORS["gru"],
    }
    fig, ax = plt.subplots(figsize=(6, 3.4))
    styleaxes(ax)
    dotplot(
        ax,
        keep,
        [by[k]["miss_rate"] for k in keep],
        [by[k]["miss_rate_lo"] for k in keep],
        [by[k]["miss_rate_hi"] for k in keep],
        [col.get(k, INK) for k in keep],
    )
    ax.set_xlim(-0.02, 1.02)
    ax.set_xlabel(
        "E5 miss rate (unseen lubrication-loss fault, 120 episodes), mean and 95 % CI",
        fontsize=8,
        color=MUTED,
    )
    fig.tight_layout()
    savefig(
        fig,
        "fig_e5_miss.tif",
        "E5 unseen fault: miss rate per method, 95 % run CI (Phase 9, pre-specified outcomes)",
    )


def figcombined(rows: list[dict[str, Any]]) -> None:
    exps = ["E1", "E2", "E3", "E4", "E5"]
    pols = ["gru", "autoencoder", "combined"]
    names = {
        "gru": "GRU alone",
        "autoencoder": "Autoencoder alone",
        "combined": "Combined (live rule)",
    }
    by = {(r["experiment"], r["policy"]): r for r in rows}
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.0), sharey=False)
    for ax, k, title in (
        (axes[0], "miss_rate", "Miss rate"),
        (axes[1], "false_alarms_per_h", "False alarms per hour"),
    ):
        styleaxes(ax)
        for i, p in enumerate(pols):
            xs = [j + (i - 1) * 0.22 for j in range(len(exps))]
            pts = [by[(e, p)][k] for e in exps]
            lo = [by[(e, p)][f"{k}_lo"] for e in exps]
            hi = [by[(e, p)][f"{k}_hi"] for e in exps]
            for x, a, b in zip(xs, lo, hi, strict=True):
                ax.plot([x, x], [a, b], color=POLICYCOLORS[p], linewidth=2, solid_capstyle="round")
            ax.plot(
                xs,
                pts,
                ["o", "s", "D"][i],
                color=POLICYCOLORS[p],
                markersize=5,
                markeredgecolor="white",
                markeredgewidth=0.8,
                linestyle="none",
                label=names[p],
            )
        ax.set_xticks(range(len(exps)))
        ax.set_xticklabels(exps)
        ax.set_title(title, loc="left")
        ax.set_ylim(bottom=0)
    axes[0].legend(frameon=False, fontsize=7, loc="upper left", labelcolor=TEXT)
    fig.suptitle("POST-HOC", x=0.99, ha="right", fontsize=7, color=MUTED)
    fig.tight_layout()
    savefig(
        fig,
        "fig_combined_alarm.tif",
        "POST-HOC: miss rate and false alarms/h of the GRU, the autoencoder and the combined "
        "live rule on E1-E5; marker = seeds pooled, bar = 95 % run CI",
    )


def figrobust(rows: list[dict[str, Any]]) -> None:
    conds = ["E2 noise 20 %", "E3 missing 20 %", "E3 sensor faults", "E4 high load"]
    by = {(r["condition"], r["model"]): r for r in rows}
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 2.9))
    ax = axes[0]
    styleaxes(ax)
    for i, (m, c, mk) in enumerate(
        (("Threshold rule", BASE, "s"), ("GRU", POLICYCOLORS["gru"], "o"))
    ):
        xs = [j + (i - 0.5) * 0.25 for j in range(len(conds))]
        for x, cd in zip(xs, conds, strict=True):
            r = by[(cd, m)]
            ax.plot(
                [x, x], [r["rel_lead_mean_s_lo"], r["rel_lead_mean_s_hi"]], color=c, linewidth=2
            )
        ax.plot(
            xs,
            [by[(cd, m)]["rel_lead_mean_s"] for cd in conds],
            mk,
            color=c,
            markersize=5,
            markeredgecolor="white",
            linestyle="none",
            label=m,
        )
    ax.axhline(0, color=MUTED, linewidth=0.8)
    ax.set_title("Lead before simulator WARNING (s)", loc="left")
    ax.legend(frameon=False, fontsize=7, labelcolor=TEXT)
    ax = axes[1]
    styleaxes(ax)
    xs = list(range(len(conds)))
    for x, cd in zip(xs, conds, strict=True):
        r = by[(cd, "GRU")]
        ax.plot(
            [x, x],
            [r["cov_mondrian_lac_FAULT_lo"], r["cov_mondrian_lac_FAULT_hi"]],
            color=POLICYCOLORS["gru"],
            linewidth=2,
        )
    ax.plot(
        xs,
        [by[(cd, "GRU")]["cov_mondrian_lac_FAULT"] for cd in conds],
        "o",
        color=POLICYCOLORS["gru"],
        markersize=5,
        markeredgecolor="white",
        linestyle="none",
    )
    ax.axhline(0.9, color=MUTED, linewidth=0.8, linestyle="--")
    ax.text(
        len(conds) - 0.6, 0.905, "90 % target", fontsize=7, color=MUTED, ha="right", va="bottom"
    )
    ax.set_title("GRU: FAULT-class coverage (Mondrian LAC)", loc="left")
    for a in axes:
        a.set_xticks(range(len(conds)))
        a.set_xticklabels(conds, fontsize=7)
    fig.tight_layout()
    savefig(
        fig,
        "fig_e2_e4_robustness.tif",
        "E2-E4: lead of the GRU and the threshold rule, and the GRU's FAULT-class conformal "
        "coverage against the 90 % target; 95 % run CI",
    )


def figimpact(rows: list[dict[str, Any]]) -> None:
    sets = ["prep_s", "planned_s", "repair_delay_s", "repair_s", "falsealarm_parts", "rearm_s"]
    titles = {
        "prep_s": "Preparation time (s)",
        "planned_s": "Planned maintenance (s)",
        "repair_delay_s": "Wait before repair (s, range)",
        "repair_s": "Unplanned repair (s)",
        "falsealarm_parts": "False-alarm cost (parts)",
        "rearm_s": "Re-arm time (s)",
    }
    pols = [
        ("threshold", "Threshold rule", "s"),
        ("gru", "GRU", "o"),
        ("combined", "Combined", "D"),
    ]
    clean = [r for r in rows if r["alarms_from"] == "clean" and r["setting"] != "base"]
    fig, axes = plt.subplots(2, 3, figsize=(7.4, 4.6))
    for ax, s in zip(axes.flat, sets, strict=True):
        styleaxes(ax)
        vals = list(dict.fromkeys(r["value"] for r in clean if r["setting"] == s))
        for i, (p, name, mk) in enumerate(pols):
            sub = {r["value"]: r for r in clean if r["setting"] == s and r["policy"] == p}
            xs = [j + (i - 1) * 0.2 for j in range(len(vals))]
            for x, v in zip(xs, vals, strict=True):
                ax.plot(
                    [x, x],
                    [sub[v]["benefit_lo"], sub[v]["benefit_hi"]],
                    color=POLICYCOLORS[p],
                    linewidth=1.6,
                )
            ax.plot(
                xs,
                [sub[v]["benefit_parts_per_h"] for v in vals],
                mk,
                color=POLICYCOLORS[p],
                markersize=4,
                markeredgecolor="white",
                markeredgewidth=0.6,
                linestyle="none",
                label=name,
            )
        ax.axhline(0, color=MUTED, linewidth=0.8)
        ax.set_xticks(range(len(vals)))
        labels = [
            "-".join(f"{float(t):g}" for t in json.loads(v))
            if v.startswith("[")
            else f"{float(json.loads(v)):g}"
            for v in vals
        ]
        ax.set_xticklabels(labels, fontsize=6, rotation=0 if len(vals) < 6 else 45)
        ax.set_title(titles[s], loc="left", fontsize=8)
    axes[0, 0].set_ylabel("Parts/h saved vs no warning", fontsize=7, color=MUTED)
    axes[1, 0].set_ylabel("Parts/h saved vs no warning", fontsize=7, color=MUTED)
    hs, ls = axes[0, 0].get_legend_handles_labels()
    fig.legend(hs, ls, frameon=False, fontsize=7, labelcolor=TEXT, ncol=3, loc="upper left")
    fig.suptitle("SIMULATION UNDER ASSUMPTIONS", x=0.99, ha="right", fontsize=7, color=MUTED)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    savefig(
        fig,
        "fig_impact_sensitivity.tif",
        "SIMULATION UNDER ASSUMPTIONS: parts/h saved over no early warning when one "
        "assumption is varied at a time (others at base); marker = mean, bar = 95 % run CI; "
        "below 0 = harm",
    )


def readme() -> None:
    lines = [
        "# Chapter results: tables and data graphs",
        "",
        "Generated by `uv run python chapter/scripts/results.py` from saved results in "
        "`experiments/results/` and `chapter/data/impact.csv`. Do not edit by hand. Figures are "
        "300 dpi LZW-compressed TIFF; no diagrams. Each figure names its series on the axis or in "
        "a legend with distinct markers, so it stays readable in greyscale print.",
        "",
        "Before using a file, check its label: POST-HOC (combined alarm), SIMULATION UNDER "
        "ASSUMPTIONS (impact), SYNTHETIC (Azure PdM). Lead times are against the simulator's own "
        "WARNING (`chapter/risks.md`, risk 2).",
        "",
        "| File | Content |",
        "|---|---|",
    ]
    lines += [f"| `{n}` | {w} |" for n, w in done]
    (OUT / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.family": "sans-serif", "font.size": 8, "text.color": TEXT})
    r1 = e1()
    r2 = robustness()
    r5 = e5()
    rc = combined()
    ri = impact()
    realdata()
    latency()
    fige1(r1)
    figrobust(r2)
    fige5(r5)
    figcombined(rc)
    figimpact(ri)
    readme()
    for n, _ in done:
        print("wrote chapter/results/" + n)


if __name__ == "__main__":
    main()
