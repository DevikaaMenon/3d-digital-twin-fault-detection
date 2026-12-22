"""Reproducibility check of the impact simulation, without touching the existing results.

Copies config/chapter/impact.yaml as committed in the design commit, changes only the output
folders to chapter/data/impactrepro, runs `python -m twin_ml.chapter.impact` with it, and
compares every row with data/chapter/impact/rows.jsonl (all fields except the wall-clock
`seconds`). Writes chapter/data/reprocheck.json.  About 3 minutes.
Run from the repo root:  uv run python chapter/scripts/reprocheck.py
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
SHA = "227f468"
DESIGN = "config/chapter/impact.yaml"
OUTDIR = ROOT / "chapter" / "data" / "impactrepro"
ORIG = ROOT / "data" / "chapter" / "impact" / "rows.jsonl"
RESULT = ROOT / "chapter" / "data" / "reprocheck.json"


def key(r: dict[str, Any]) -> tuple[Any, ...]:
    return (r["run"], r["policy"], r["cond"], r["seed"], r["setting"], json.dumps(r["value"]))


def rows(path: Path) -> dict[tuple[Any, ...], dict[str, Any]]:
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        r.pop("seconds", None)
        out[key(r)] = r
    return out


def main() -> int:
    text = subprocess.run(
        ["git", "show", f"{SHA}:{DESIGN}"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout
    cfg = yaml.safe_load(text)
    cfg["out_dir"] = str(OUTDIR.relative_to(ROOT))
    cfg["report_dir"] = str(OUTDIR.relative_to(ROOT))
    OUTDIR.mkdir(parents=True, exist_ok=True)
    tmp = OUTDIR / "impact.yaml"
    tmp.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")

    subprocess.run(
        [sys.executable, "-m", "twin_ml.chapter.impact", "--config", str(tmp)], cwd=ROOT, check=True
    )

    old, new = rows(ORIG), rows(OUTDIR / "rows.jsonl")
    missing = sorted(set(old) - set(new))
    extra = sorted(set(new) - set(old))
    diff = [k for k in set(old) & set(new) if old[k] != new[k]]
    res = {
        "design": f"{DESIGN} @ {SHA}",
        "rows": len(old),
        "rerun": len(new),
        "missing": len(missing),
        "extra": len(extra),
        "differing": len(diff),
        "examples": [list(k) for k in sorted(diff)[:5]],
    }
    RESULT.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps(res, indent=2))
    return 0 if not (missing or extra or diff) else 1


if __name__ == "__main__":
    sys.exit(main())
