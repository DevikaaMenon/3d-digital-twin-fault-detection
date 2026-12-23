"""Build the chapter Word file from chapter/draft/*.md, chapter/results/ and chapter/data/.

Tables are filled from the CSV results, figures from the 300 dpi TIFF graphs; diagrams and
screenshots are left as numbered placeholders for the authors. Callouts {t:key} / {f:key} become
"Table n" / "Figure n" in order of placement. [MISSING ...] and [Authors ...] notes are
highlighted. Prints word counts per section.
Run from the repo root:  uv run --with python-docx python chapter/scripts/builddoc.py
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
CH = ROOT / "chapter"
RES = CH / "results"
DRAFT = CH / "draft"
BUILD = DRAFT / "build"
OUT = CH / "chapter-draft.docx"
FONT = "Times New Roman"

FIGS: dict[str, dict[str, str]] = {
    "arch": {
        "kind": "diagram",
        "cap": "Layered architecture of the digital twin",
        "show": "Source adapters (file replay, mock server, MQTT, OPC UA); ingestion pipeline "
        "(normaliser, validator with quarantine, deduplicator, reorder buffer); event bus; "
        "event store; twin engine; inference service with the deployed GRU, XGBoost and "
        "autoencoder; alarm logic; API and 3D dashboard; command path back to the machines.",
    },
    "flow": {
        "kind": "diagram",
        "cap": "Data flow from sensor readings to alarms",
        "show": "Five sensors per machine at 1 Hz; 30 s window per machine; features (tree "
        "models) or raw window (sequence models); predicted class at +30 s; calibration and "
        "conformal set; anomaly score; 3 s sustain rule; alarm and explanation on the dashboard. "
        "Mark that training labels come from the simulator's machine states.",
    },
    "dash": {
        "kind": "screenshot",
        "cap": "Three-dimensional dashboard of the digital twin with a predicted warning",
        "show": "A screenshot taken by the authors, with no names, institution or repository "
        "visible.",
    },
    "design": {
        "kind": "diagram",
        "cap": "Experiment design",
        "show": "200 simulated runs split by run (140/30/30); seeds 0-2; E1 clean; E2 noise; "
        "E3 missing data and sensor faults (same 30 test runs); E4 retrained on low and "
        "medium load, tested on high load; E5 held-out lubrication loss (100 runs); external "
        "datasets (Azure, simulated; MetroPT-3); impact simulation fed by alarm times; which "
        "parts were pre-specified and which are post-hoc.",
    },
    "e1": {
        "kind": "tif",
        "file": "fig_e1_lead.tif",
        "cap": "E1, clean data: lead of the first alarm before the simulator's WARNING state, "
        "mean and 95 % confidence interval over test runs (26 episodes). Grey: baselines",
    },
    "rob": {
        "kind": "tif",
        "file": "fig_e2_e4_robustness.tif",
        "cap": "E2 to E4: lead before the simulator's WARNING for the GRU and the threshold "
        "rule (left) and Mondrian coverage of the FAULT class by the GRU's conformal sets "
        "against the 90 % target (right); 95 % confidence intervals",
    },
    "e5": {
        "kind": "tif",
        "file": "fig_e5_miss.tif",
        "cap": "E5, unseen lubrication loss fault: miss rate per method, mean and 95 % "
        "confidence interval (120 episodes)",
    },
    "comb": {
        "kind": "tif",
        "file": "fig_combined_alarm.tif",
        "cap": "Post-hoc evaluation of the combined alarm: miss rate and false alarms per "
        "hour of the GRU, the autoencoder and the combined policy in E1 to E5; 95 % "
        "confidence intervals",
    },
    "impact": {
        "kind": "tif",
        "file": "fig_impact_sensitivity.tif",
        "cap": "Simulation under assumptions: output saved over no early warning, in "
        "parts per hour, when one assumption is varied at a time; mean and 95 % "
        "confidence interval. Values below zero indicate harm",
    },
}

TABCAPS = {
    "models": "Predictors compared",
    "exps": "Experiments and test data",
    "assume": "Assumptions of the downstream impact simulation (all assumed by the authors)",
    "e1": "E1, clean data: early warning at the 30-second horizon (26 episodes, 30 test runs)",
    "rob": "E2 to E4: early warning and FAULT-class coverage under stress conditions",
    "e5": "E5, unseen lubrication loss fault: miss rate (120 episodes, 100 runs) and false "
    "alarms on clean test data",
    "comb": "Post-hoc evaluation of the combined alarm policy across E1 to E5 "
    "(seeds pooled; 95 % confidence intervals over runs)",
    "real": "External datasets: Azure predictive maintenance (simulated benchmark) and "
    "MetroPT-3 (real, four failures)",
    "lat": "Prediction time per machine and window (single thread, laptop CPU)",
    "impact": "Simulation under assumptions: lost output, starved and blocked time per hour "
    "of operation, base case, alarms from clean data",
}

NAMES = {
    "threshold": "Threshold rule",
    "gru": "GRU",
    "autoencoder": "Autoencoder",
    "combined": "Combined (GRU or autoencoder)",
    "none": "No early warning",
    "best_supervised": "Best supervised (LSTM)",
    "persistence": "Persistence",
    "zscore": "Rolling z-score",
    "iforest": "Isolation Forest",
    "xgb": "XGBoost",
}


def rows(name: str, base: Path = RES) -> list[dict[str, str]]:
    with (base / name).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def fx(x: str | float, d: int = 1) -> str:
    v = float(x)
    s = f"{v:.{d}f}"
    return s.replace("-", "\u2212")


def ci(r: dict[str, str], k: str, d: int = 1) -> str:
    return f"{fx(r[k], d)} [{fx(r[k + '_lo'], d)}, {fx(r[k + '_hi'], d)}]"


def tabmodels() -> list[list[str]]:
    return [
        ["Predictor", "Input", "Settings"],
        ["Persistence", "Current health class", "Baseline: the current class continues"],
        [
            "Threshold rule",
            "Last vibration, temperature, current",
            "Baseline: nominal warning and fault limits per machine kind",
        ],
        ["Random Forest", "50 summary features", "200 trees, maximum depth 18"],
        ["XGBoost", "50 summary features", "600 trees, depth 6, learning rate 0.08"],
        ["LSTM", "Raw 30 s window", "2 layers, 64 units, dropout 0.1, 22 epochs"],
        ["GRU", "Raw 30 s window", "2 layers, 64 units, dropout 0.1, 22 epochs"],
        ["Transformer", "Raw 30 s window", "2 layers, 4 heads, model size 64, 22 epochs"],
    ]


def tabexps() -> list[list[str]]:
    return [
        ["Experiment", "Condition", "Test data", "Fault episodes", "Pre-specified"],
        ["E1", "Clean data", "30 test runs", "26", "No"],
        ["E2", "Gaussian noise, 20 % of normal-operation SD", "Same 30 runs", "26", "No"],
        ["E3", "20 % values missing; simulated sensor faults", "Same 30 runs", "26", "No"],
        ["E4", "Trained on low and medium load, tested on high load", "62 runs", "62", "No"],
        ["E5", "Held-out lubrication loss fault", "100 runs", "120", "Yes"],
        [
            "External",
            "Azure (simulated benchmark); MetroPT-3 (real)",
            "Time-ordered test periods",
            "108 evaluable; 4",
            "Yes",
        ],
    ]


def tabassume() -> list[list[str]]:
    return [
        ["Assumption", "Base value", "Values tested"],
        ["Response to an alarm", "Planned maintenance of the alarmed machine", "Not varied"],
        [
            "Preparation time before maintenance starts",
            "60 s",
            "0, 10, 30, 60, 120, 300, 600, 900 s",
        ],
        ["Duration of planned maintenance", "300 s", "60, 150, 300, 600, 900, 1,200 s"],
        [
            "Wait before unplanned repair",
            "Uniform 120\u2013600 s",
            "0, 30\u2013120, 120\u2013600, 600\u20131,200 s",
        ],
        ["Duration of unplanned repair", "600 s", "150, 300, 600, 1,200 s"],
        ["Belt jam clearing time", "Uniform 30\u2013120 s", "Not varied (same for all policies)"],
        ["Cost of a false alarm", "0 parts", "0, 5, 20, 50 parts"],
        ["Time repeated alarms are ignored after an action", "60 s", "0, 60, 300, 900 s"],
    ]


def tabe1() -> list[list[str]]:
    out = [
        [
            "Predictor",
            "Miss rate",
            "Lead before simulator WARNING, s [95 % CI]",
            "Lead before trip, s",
            "False alarms per hour",
        ]
    ]
    for r in rows("table_e1_early_warning.csv"):
        out.append(
            [
                r["model"],
                fx(r["miss_rate"], 2),
                ci(r, "rel_lead_mean_s"),
                fx(r["lead_mean_s"], 0),
                fx(r["false_alarms_per_h"], 3),
            ]
        )
    return out


def tabrob() -> list[list[str]]:
    keep = ["Threshold rule", "Random Forest", "XGBoost", "LSTM", "GRU", "Transformer"]
    out = [
        [
            "Condition",
            "Predictor",
            "Miss rate",
            "Lead before WARNING, s [95 % CI]",
            "False alarms per hour",
            "ECE",
            "FAULT coverage [95 % CI]",
        ]
    ]
    for r in rows("table_e2_e4_robustness.csv"):
        if r["model"] not in keep:
            continue
        cov = "\u2013" if r["model"] == "Threshold rule" else ci(r, "cov_mondrian_lac_FAULT", 2)
        out.append(
            [
                r["condition"],
                r["model"],
                fx(r["miss_rate"], 3),
                ci(r, "rel_lead_mean_s"),
                fx(r["false_alarms_per_h"], 3),
                fx(r["ece_cal"], 3),
                cov,
            ]
        )
    return out


def tabe5() -> list[list[str]]:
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
        "XGBoost OR Autoencoder",
    ]
    seen: set[str] = set()
    out = [["Policy", "Miss rate [95 % CI]", "False alarms per hour (clean)"]]
    for r in rows("table_e5_unseen_fault.csv"):
        if r["policy"] in keep and r["policy"] not in seen:
            seen.add(r["policy"])
            lab = r["policy"].replace("RF", "Random Forest").replace(" OR ", " or ")
            out.append([lab, ci(r, "miss_rate", 2), fx(r["false_alarms_per_h"], 3)])
    return out


def tabcomb() -> list[list[str]]:
    out = [
        [
            "Experiment",
            "Policy",
            "Miss rate [95 % CI]",
            "Lead before WARNING, s",
            "False alarms per hour [95 % CI]",
        ]
    ]
    for r in rows("table_combined_alarm.csv"):
        if r["policy"] == "threshold":
            continue
        out.append(
            [
                r["experiment"],
                NAMES[r["policy"]],
                ci(r, "miss_rate", 2),
                fx(r["rel_lead_mean_s"], 0),
                ci(r, "false_alarms_per_h", 2),
            ]
        )
    return out


def tabreal() -> list[list[str]]:
    out = [
        [
            "Dataset",
            "Method",
            "Failures warned / evaluable",
            "Detection rate [95 % CI]",
            "False alarms per day",
            "Expected by chance",
        ]
    ]
    for r in rows("table_real_azure.csv"):
        out.append(
            [
                "Azure (simulated)",
                NAMES[r["method"]],
                f"{fx(r['warned'], 0)} / {fx(r['evaluable'], 0)}",
                ci(r, "detection_rate", 2),
                fx(r["false_alarms_per_day"], 3),
                fx(r["chance_expected"], 1),
            ]
        )
    by: dict[str, list[dict[str, str]]] = {}
    for r in rows("table_real_metropt3.csv"):
        by.setdefault(r["method"], []).append(r)
    for m, rs in by.items():
        out.append(
            [
                "MetroPT-3 (real)",
                NAMES.get(m, m.title()),
                ", ".join(f"{r['warned']} / {r['evaluable']}" for r in rs),
                "\u2013",
                ", ".join(fx(r["false_alarms_per_day"], 2) for r in rs),
                ", ".join(fx(r["chance_expected"], 2) for r in rs),
            ]
        )
    return out


def tablat() -> list[list[str]]:
    out = [["Model", "Median, ms", "95th percentile, ms", "Maximum, ms", "Budget, ms"]]
    for r in rows("table_live_latency.csv"):
        out.append(
            [
                NAMES.get(r["model"], r["model"]),
                fx(r["p50_ms"], 2),
                fx(r["p95_ms"], 2),
                fx(r["max_ms"], 2),
                fx(r["budget_ms"], 0),
            ]
        )
    return out


def tabimpact() -> list[list[str]]:
    ben = {
        r["policy"]: r
        for r in rows("table_impact_benefit.csv")
        if r["setting"] == "base" and r["alarms_from"] == "clean"
    }
    out = [
        [
            "Policy",
            "Lost parts per hour [95 % CI]",
            "Starved s per hour",
            "Blocked s per hour",
            "Benefit, parts per hour [95 % CI]",
            "Decision",
        ]
    ]
    for r in rows("impact.csv", CH / "data"):
        if r["setting"] != "base" or r["condition"] != "clean":
            continue
        p = r["policy"]
        b = ben.get(p)
        bt = (
            f"{fx(b['benefit_parts_per_h'])} [{fx(b['benefit_lo'])}, {fx(b['benefit_hi'])}]"
            if b
            else "\u2013"
        )
        out.append(
            [
                NAMES[p],
                f"{fx(r['lost'])} [{fx(r['lostlo'])}, {fx(r['losthi'])}]",
                fx(r["starved_s"], 0),
                fx(r["blocked_s"], 0),
                bt,
                b["decision"] if b else "Reference",
            ]
        )
    return out


TABLES = {
    "models": tabmodels,
    "exps": tabexps,
    "assume": tabassume,
    "e1": tabe1,
    "rob": tabrob,
    "e5": tabe5,
    "comb": tabcomb,
    "real": tabreal,
    "lat": tablat,
    "impact": tabimpact,
}


def order(text: str) -> tuple[dict[str, int], dict[str, int]]:
    t: dict[str, int] = {}
    f: dict[str, int] = {}
    for kind, key in re.findall(r"\{\{(table|figure):(\w+)\}\}", text):
        d = t if kind == "table" else f
        d.setdefault(key, len(d) + 1)
    return t, f


def callouts(text: str, t: dict[str, int], f: dict[str, int]) -> str:
    def sub(m: re.Match[str]) -> str:
        d, lab = (t, "Table") if m.group(1) == "t" else (f, "Figure")
        if m.group(2) not in d:
            raise SystemExit(f"callout to unplaced {lab.lower()} {m.group(2)}")
        return f"{lab} {d[m.group(2)]}"

    return re.sub(r"\{(t|f):(\w+)\}", sub, text)


def runs(p: Any, text: str, size: int = 12, bold: bool = False, italic: bool = False) -> None:
    for part in re.split(
        r"(\*\*[^*]+\*\*|\*[^*]+\*|\[(?:MISSING|Authors)[^\]]*\]|"
        r"\[Author names[^\]]*\])",
        text,
    ):
        if not part:
            continue
        b, i, hl = bold, italic, False
        if part.startswith("**"):
            part, b = part[2:-2], True
        elif part.startswith("*"):
            part, i = part[1:-1], True
        elif part.startswith("["):
            hl = True
        r = p.add_run(part)
        r.font.name = FONT
        r.font.size = Pt(size)
        r.bold, r.italic = b, i
        if hl:
            r.font.highlight_color = WD_COLOR_INDEX.YELLOW


def border(cell: Any) -> None:
    tcpr = cell._tc.get_or_add_tcPr()
    b = OxmlElement("w:tcBorders")
    for side in ("top", "left", "bottom", "right"):
        e = OxmlElement(f"w:{side}")
        e.set(qn("w:val"), "single")
        e.set(qn("w:sz"), "4")
        e.set(qn("w:color"), "000000")
        b.append(e)
    tcpr.append(b)


def caption(doc: Any, lab: str, n: int, text: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = lab == "Table"
    runs(p, f"{lab} {n}. ", 11, bold=True)
    runs(p, text, 11)


def addtable(doc: Any, n: int, key: str) -> None:
    caption(doc, "Table", n, TABCAPS[key])
    data = TABLES[key]()
    tb = doc.add_table(rows=len(data), cols=len(data[0]))
    tb.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, row in enumerate(data):
        for j, val in enumerate(row):
            c = tb.cell(i, j)
            c.text = ""
            runs(c.paragraphs[0], str(val), 9, bold=i == 0)
            border(c)
    doc.add_paragraph()


def addfigure(doc: Any, n: int, key: str) -> None:
    fg = FIGS[key]
    if fg["kind"] == "tif":
        BUILD.mkdir(parents=True, exist_ok=True)
        png = BUILD / (Path(fg["file"]).stem + ".png")
        Image.open(RES / fg["file"]).convert("RGB").save(png, dpi=(300, 300))
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.keep_with_next = True
        p.add_run().add_picture(str(png), width=Inches(6.0))
    else:
        tb = doc.add_table(rows=1, cols=1)
        c = tb.cell(0, 0)
        border(c)
        c.text = ""
        what = (
            "Diagram to be drawn by the authors"
            if fg["kind"] == "diagram"
            else "Screenshot to be taken by the authors"
        )
        runs(c.paragraphs[0], f"[Authors: {what}. It must show: {fg['show']}]", 10)
    caption(doc, "Figure", n, fg["cap"])


def words(s: str) -> int:
    s = re.sub(r"\{\{[^}]+\}\}", "", s)
    s = re.sub(r"\[(MISSING|Authors)[^\]]*\]", "", s)
    return len(re.findall(r"[A-Za-z0-9\u00C0-\u024F][\w\u2019'.,%\u2013-]*", s))


def build() -> None:
    text = "\n\n".join(p.read_text(encoding="utf-8") for p in sorted(DRAFT.glob("*.md")))
    t, f = order(text)
    text = callouts(text, t, f)
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = FONT
    st.font.size = Pt(12)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    for sec in doc.sections:
        sec.left_margin = sec.right_margin = sec.top_margin = sec.bottom_margin = Inches(1)
    counts: dict[str, int] = {}
    cur = "Front"
    for blk in re.split(r"\n\s*\n", text):
        blk = blk.strip()
        if not blk:
            continue
        if blk.startswith("%% "):
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            runs(p, blk[3:], 14, italic=True)
        elif blk.startswith("% "):
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            runs(p, blk[2:], 16, bold=True)
        elif blk.startswith("!authors "):
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            runs(p, blk[9:], 12)
        elif blk.startswith("{{"):
            kind, key = re.match(r"\{\{(table|figure):(\w+)\}\}", blk).groups()  # type: ignore[union-attr]
            (addtable if kind == "table" else addfigure)(
                doc, (t if kind == "table" else f)[key], key
            )
        elif blk.startswith("#"):
            lvl = len(blk) - len(blk.lstrip("#"))
            head = blk[lvl:].strip()
            if lvl == 1:
                cur = head
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(12)
            p.paragraph_format.space_after = Pt(6)
            p.paragraph_format.keep_with_next = True
            runs(p, head, 12, bold=lvl < 3, italic=lvl == 3)
        elif blk.startswith("- "):
            for item in blk.split("\n- "):
                p = doc.add_paragraph(style="List Bullet")
                runs(p, item.removeprefix("- ").strip())
                counts[cur] = counts.get(cur, 0) + words(item)
        else:
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(6)
            if cur == "REFERENCES":
                p.paragraph_format.left_indent = Inches(0.5)
                p.paragraph_format.first_line_indent = Inches(-0.5)
            runs(p, " ".join(blk.split("\n")))
            counts[cur] = counts.get(cur, 0) + words(blk)
    doc.save(OUT)
    body = sum(
        v
        for k, v in counts.items()
        if k
        not in (
            "Front",
            "ABSTRACT",
            "REFERENCES",
            "KEY TERMS AND DEFINITIONS",
            "DECLARATION OF AI USE",
        )
    )
    for k, v in counts.items():
        print(f"{v:6d}  {k}")
    print(f"{body:6d}  body (introduction to future research)")
    print(f"{sum(counts.values()):6d}  all text (without tables and captions)")
    print(f"tables {len(t)}, figures {len(f)}; wrote {OUT.relative_to(ROOT)}")
    title = re.search(r"^% (.+)$", text, re.M)
    sub = re.search(r"^%% (.+)$", text, re.M)
    print(
        "title chars",
        len(title.group(1)) if title else None,
        "subtitle chars",
        len(sub.group(1)) if sub else None,
    )
    (BUILD / "numbers.json").write_text(json.dumps({"tables": t, "figures": f}, indent=1))


if __name__ == "__main__":
    build()
