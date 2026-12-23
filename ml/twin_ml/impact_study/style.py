"""Plot style of the impact study figures: fixed categorical order, recessive axes."""

from __future__ import annotations

from typing import Any

# categorical slots 1-4 of the validated default palette (light surface), in fixed order;
# a policy keeps its colour in every figure
POLICYCOLORS = {
    "gru": "#257de0",
    "autoencoder": "#f47230",
    "combined": "#00b894",
    "threshold": "#f2a600",
    "none": "#666666",
}
TEXT = "#191919"
MUTED = "#666666"
GRID = "#e6e6e6"


def styleaxes(ax: Any) -> None:
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(MUTED)
    ax.tick_params(colors=MUTED, labelcolor=TEXT, labelsize=8)
    ax.yaxis.grid(True, color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.title.set_fontsize(9)
    ax.title.set_color(TEXT)
