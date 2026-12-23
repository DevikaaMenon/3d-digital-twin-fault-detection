"""Pydantic models of ``config/impact_study/*.yaml`` (no heavy imports)."""

from __future__ import annotations

from pathlib import Path

from pydantic import Field, model_validator

from twin_common.config.line import ConfigModel
from twin_common.config.loader import load_model

POLICIES = ("gru", "autoencoder", "combined", "threshold")


class GroupConfig(ConfigModel):
    study: str = Field(min_length=1)
    detector_study: str = Field(min_length=1)
    dataset_config: Path
    conditions: dict[str, str] = Field(min_length=1)  # experiment label -> test condition
    secondary: list[str] = Field(default_factory=list)

    @property
    def names(self) -> list[str]:
        """Every condition of the group, primary first, no duplicates."""
        out = list(self.conditions.values())
        return out + [c for c in self.secondary if c not in out]


class CombinedConfig(ConfigModel):
    label: str = Field(min_length=1)
    eval_config: Path
    e5_config: Path
    robustness_config: Path
    models_dir: Path
    supervised: str = Field(min_length=1)
    reference: str = Field(min_length=1)
    detector: str = Field(min_length=1)
    percentile: float = Field(gt=0, lt=100)
    horizon: int = Field(gt=0)
    seeds: list[int] = Field(min_length=1)
    groups: dict[str, GroupConfig] = Field(min_length=1)
    policies: list[str] = Field(min_length=1)
    metrics: list[str] = Field(min_length=1)
    out_dir: Path
    report_dir: Path
    report_name: str = Field(min_length=1)

    @model_validator(mode="after")
    def check(self) -> CombinedConfig:
        bad = [p for p in self.policies if p not in POLICIES]
        if bad:
            raise ValueError(f"unknown policies {bad}; known: {list(POLICIES)}")
        labels = [k for g in self.groups.values() for k in g.conditions]
        if len(labels) != len(set(labels)):
            raise ValueError("an experiment label appears in more than one group")
        return self

    def experiments(self) -> dict[str, tuple[str, str]]:
        """Experiment label -> (group, condition), sorted by label."""
        out = {k: (g, c) for g, gc in self.groups.items() for k, c in gc.conditions.items()}
        return dict(sorted(out.items()))


def load_combined_config(path: str | Path) -> CombinedConfig:
    return load_model(Path(path), CombinedConfig)
