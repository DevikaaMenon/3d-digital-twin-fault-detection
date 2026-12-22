"""Schema for ``config/impactview.yaml``: the dashboard impact view (chapter feature 3)."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

from twin_common.config.line import ConfigModel
from twin_common.config.loader import load_model, read_yaml


class ImpactViewConfig(ConfigModel):
    assumptions: Path = Field(description="the chapter impact config whose `base` gives the outage")
    tail_s: int = Field(ge=0, description="simulated after the outage ends")
    min_extra_s: int = Field(ge=1, description="extra starved / blocked seconds to list a machine")
    history_s: int = Field(ge=1)
    request_timeout_s: float = Field(gt=0)
    label: str = Field(min_length=1)


class OutageAssumptions(BaseModel):
    """The ``base`` keys of ``config/chapter/impact.yaml`` the view uses (others ignored)."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    repair_delay_s: tuple[float, float]
    repair_s: float = Field(gt=0)

    @model_validator(mode="after")
    def _range(self) -> OutageAssumptions:
        lo, hi = self.repair_delay_s
        if not 0 <= lo <= hi:
            raise ValueError("repair_delay_s must be [lo, hi] with 0 <= lo <= hi")
        return self

    @property
    def outage_s(self) -> int:
        """Mean unplanned outage: mean repair delay plus the repair itself."""
        lo, hi = self.repair_delay_s
        return round((lo + hi) / 2 + self.repair_s)


def load_impactview_config(path: str | Path) -> ImpactViewConfig:
    return load_model(path, ImpactViewConfig)


def load_outage(path: str | Path) -> OutageAssumptions:
    data = read_yaml(Path(path))
    base = data.get("base") if isinstance(data, dict) else None
    if not isinstance(base, dict):
        raise ValueError(f"{path}: no `base` section")
    return OutageAssumptions.model_validate(base)
