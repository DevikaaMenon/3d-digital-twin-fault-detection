"""Exact (Clopper-Pearson) 95 % upper bound on the miss rate when no episode was missed.

A run bootstrap gives [0, 0] when every episode is detected, which says nothing about how large
the true miss rate could be. With k = 0 misses out of n episodes the exact two-sided 95 % bound
is 1 - 0.025 ** (1 / n). Episode counts are read from the generated reports.
Run:  uv run python chapter/scripts/missbound.py
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / "experiments" / "results"
SRC = {
    "E1 clean (E1_clean.md)": (
        RES / "E1_clean.md",
        r"Gradual-fault episodes in test runs \| (\d+)",
    ),
    "E4 e4_high (e5_explain.md data section)": (
        RES / "e5_explain.md",
        r"`e4_high`: \d+ runs, (\d+) gradual-fault episodes",
    ),
    "E5 lubrication loss (e5_explain.md)": (
        RES / "e5_explain.md",
        r"\*\*E5\*\*[^:]*: \d+ runs, (\d+) gradual-fault episodes",
    ),
}


def main() -> None:
    print("| Episodes from | n | 95 % upper bound on the miss rate if 0 missed |")
    print("|---|---|---|")
    for name, (path, pat) in SRC.items():
        n = int(re.search(pat, path.read_text(encoding="utf-8")).group(1))
        print(f"| {name} | {n} | {1 - 0.025 ** (1 / n):.3f} |")


if __name__ == "__main__":
    main()
