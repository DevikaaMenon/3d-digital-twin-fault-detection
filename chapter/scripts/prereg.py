"""Pre-registration check: were the experiment configs in git before the test runs?

For each experiment it compares
  - when each protocol file (config + ADR) first entered git (commit time),
  - when the MLflow runs started (meta.yaml start_time),
  - which git commit each run recorded (mlflow.source.git.commit) and whether that commit
    still exists in the current history,
  - when the result report first entered git.

Reads only; writes chapter/data/prereg.json and prints a markdown table.
Run from the repo root:  uv run python chapter/scripts/prereg.py
"""

from __future__ import annotations

import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "chapter" / "data" / "prereg.json"

# experiment -> (MLflow experiment names, protocol files, result report)
GROUPS = {
    "E1": (
        ["E1_clean"],
        [
            "config/models/eval.yaml",
            "config/models/dataset.yaml",
            "docs/adr/0019-ml-dataset-labels-splits.md",
            "docs/adr/0020-ml-models-training-tracking.md",
        ],
        "experiments/results/E1_clean.md",
    ),
    "E2-E4": (
        ["P8_robustness", "P8_E4", "P8_aug"],
        [
            "config/models/robustness.yaml",
            "docs/adr/0021-robustness-protocol.md",
            "docs/adr/0022-calibration-conformal.md",
            "docs/adr/0023-condition-shift-e4.md",
        ],
        "experiments/results/robustness.md",
    ),
    "E5": (
        ["P9_e5"],
        [
            "config/models/e5.yaml",
            "docs/adr/0024-e5-unseen-fault-protocol.md",
            "docs/adr/0025-anomaly-detection.md",
        ],
        "experiments/results/e5_explain.md",
    ),
    "Real": (
        ["P10_real"],
        ["config/models/real.yaml", "docs/adr/0027-real-data-protocol.md"],
        "experiments/results/real_data.md",
    ),
}


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True, check=False
    ).stdout.strip()


def iso(ts: float | None) -> str | None:
    return None if ts is None else datetime.fromtimestamp(ts, UTC).strftime("%Y-%m-%d %H:%M UTC")


def added(path: str) -> tuple[str, float] | None:
    """First commit that added the file: (hash, unix time)."""
    out = git("log", "--diff-filter=A", "--format=%h %ct", "--", path).splitlines()
    if not out:
        return None
    h, t = out[-1].split()
    return h, float(t)


def runs(names: list[str]) -> list[dict[str, Any]]:
    rows = []
    for meta in (ROOT / "mlruns").glob("*/meta.yaml"):
        exp = yaml.safe_load(meta.read_text(encoding="utf-8"))
        if exp.get("name") not in names:
            continue
        for rm in meta.parent.glob("*/meta.yaml"):
            r = yaml.safe_load(rm.read_text(encoding="utf-8"))
            tag = rm.parent / "tags" / "mlflow.source.git.commit"
            rows.append(
                {
                    "exp": exp["name"],
                    "start": r["start_time"] / 1000,
                    "commit": tag.read_text(encoding="utf-8").strip() if tag.exists() else None,
                }
            )
    return rows


def exists(sha: str) -> bool:
    return (
        subprocess.run(
            ["git", "cat-file", "-e", f"{sha}^{{commit}}"],
            cwd=ROOT,
            capture_output=True,
            check=False,
        ).returncode
        == 0
    )


def main() -> None:
    res: dict[str, Any] = {}
    for key, (names, files, report) in GROUPS.items():
        rs = runs(names)
        starts = [r["start"] for r in rs]
        shas = sorted({r["commit"] for r in rs if r["commit"]})
        prot = {f: added(f) for f in files}
        rep = added(report)
        last = max((p[1] for p in prot.values() if p), default=None)
        first = min(starts) if starts else None
        cmts = {}
        for s in shas:
            info = git("log", "-1", "--format=%h|%ct|%s", s).split("|", 2)
            has = {
                f: subprocess.run(
                    ["git", "cat-file", "-e", f"{s}:{f}"],
                    cwd=ROOT,
                    capture_output=True,
                    check=False,
                ).returncode
                == 0
                for f in files
            }
            cmts[s[:7]] = {
                "time": iso(float(info[1])) if len(info) > 1 else None,
                "subject": info[2] if len(info) > 2 else None,
                "runs": sum(r["commit"] == s for r in rs),
                "hasprotocol": has,
            }
        res[key] = {
            "commitsofruns": cmts,
            "mlflow": names,
            "runs": len(rs),
            "firstrun": iso(first),
            "lastrun": iso(max(starts) if starts else None),
            "protocol": {
                f: (None if p is None else {"commit": p[0], "time": iso(p[1])})
                for f, p in prot.items()
            },
            "protocolincommitbeforefirstrun": None
            if (last is None or first is None)
            else last < first,
            "report": None if rep is None else {"commit": rep[0], "time": iso(rep[1])},
            "runcommits": len(shas),
            "runcommitsinhistory": sum(exists(s) for s in shas),
        }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=2), encoding="utf-8")

    cols = [
        "Experiment",
        "MLflow runs",
        "First run",
        "Protocol files first in git (latest)",
        "Protocol in git before first run?",
        "Report first in git",
        "Run commits found in history",
    ]
    print("| " + " | ".join(cols) + " |")
    print("|" + "---|" * len(cols))
    for key, v in res.items():
        times = [p["time"] for p in v["protocol"].values() if p]
        ptime = max(times) if times else "MISSING"
        rtime = v["report"]["time"] if v["report"] else "MISSING"
        before = v["protocolincommitbeforefirstrun"]
        found = f"{v['runcommitsinhistory']} of {v['runcommits']}"
        print(f"| {key} | {v['runs']} | {v['firstrun']} | {ptime} | {before} | {rtime} | {found} |")


if __name__ == "__main__":
    main()
