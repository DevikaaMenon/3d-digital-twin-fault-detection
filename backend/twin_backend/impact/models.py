"""Response of ``GET /impact`` (camelCase JSON; chapter feature 3)."""

from __future__ import annotations

from datetime import datetime

from pydantic import Field

from twin_backend.engine.line_state import StateModel
from twin_common.enums import MachineState


class ImpactMachine(StateModel):
    machine_id: str
    effect: MachineState = Field(description="STARVED or BLOCKED, whichever grows more")
    extra_starved_s: int = Field(description="seconds STARVED beyond the unchanged copy")
    extra_blocked_s: int = Field(description="seconds BLOCKED beyond the unchanged copy")
    first_s: int | None = Field(default=None, description="seconds after now until it starts")


class ImpactEstimate(StateModel):
    machine_id: str
    as_of: datetime = Field(description="the fork point")
    applied: bool = Field(description="false: the simulator could not take the machine out")
    note: str | None = None
    outage_s: int = Field(description="assumed unplanned outage: mean repair delay + repair")
    horizon_s: int = Field(description="simulated seconds (outage + tail)")
    repair_delay_s: list[float]
    repair_s: float
    assumptions: str = Field(description="the file the outage assumptions come from")
    output_at_risk: int | None = Field(
        default=None, description="parts the line would not make within the horizon (estimate)"
    )
    baseline_produced: int | None = None
    scenario_produced: int | None = None
    machines: list[ImpactMachine] = Field(description="machines that would be starved / blocked")
    label: str = Field(description="always shown: this is an estimate from assumptions")
    elapsed_ms: int
