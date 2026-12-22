"""Check that chapter/impact-assumptions.yaml repeats the committed impact design exactly.

Compares every value with config/chapter/impact.yaml as committed in the design commit (read with
`git show`, so later edits of the working copy cannot hide a difference) and with the current
working copy. Also reads the bootstrap settings from config/models/eval.yaml.
Exit code 1 on any difference.  Run:  uv run python chapter/scripts/checkdesign.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
NOTE = ROOT / "chapter" / "impact-assumptions.yaml"


def committed(path: str, sha: str) -> dict[str, Any]:
    out = subprocess.run(
        ["git", "show", f"{sha}:{path}"], cwd=ROOT, capture_output=True, text=True, check=True
    )
    return dict(yaml.safe_load(out.stdout))


def main() -> int:
    note = yaml.safe_load(NOTE.read_text(encoding="utf-8"))
    sha, path = note["designcommit"], note["design"]
    cfgs = {
        f"{path} @ {sha}": committed(path, sha),
        f"{path} (working copy)": yaml.safe_load((ROOT / path).read_text(encoding="utf-8")),
    }
    evalcfg = yaml.safe_load((ROOT / "config/models/eval.yaml").read_text(encoding="utf-8"))
    bad = []
    for name, cfg in cfgs.items():
        for key, a in note["assumptions"].items():
            if a["base"] != cfg["base"][key]:
                bad.append(f"{name}: base.{key} {cfg['base'][key]} != {a['base']}")
            want = cfg["sweep"].get(key)
            if a["sweep"] != want:
                bad.append(f"{name}: sweep.{key} {want} != {a['sweep']}")
        if note["policies"] != cfg["policies"]:
            bad.append(f"{name}: policies differ")
        if note["alarms"]["primary"] != cfg["alarm_condition"]:
            bad.append(f"{name}: alarm_condition differs")
        if note["alarms"]["secondary"] != cfg["secondary_conditions"]:
            bad.append(f"{name}: secondary_conditions differ")
    boot = evalcfg.get("bootstrap", {})
    for key, want in (("resamples", "n_resamples"), ("seed", "seed")):
        if boot.get(want) != note["ci"][key]:
            bad.append(
                f"config/models/eval.yaml: bootstrap.{want} {boot.get(want)} != {note['ci'][key]}"
            )
    for b in bad:
        print("DIFFERS:", b)
    print("OK: every value matches the committed design" if not bad else f"{len(bad)} differences")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
