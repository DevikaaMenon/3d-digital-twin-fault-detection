"""Impact estimate of an unplanned stop of one machine (impact view, ``GET /impact``).

The backend forks the simulation behind the active source (the what-if fork, ADR 0031): one copy
runs unchanged, the other has the machine taken out of service now for the assumed unplanned
outage (``SCHEDULE_MAINTENANCE`` for ``outage_s``; the outage is the mean repair delay plus the
repair time of the pre-registered impact study assumptions,
``config/impact_study/impact.yaml``). Both run ``outage_s + tail_s`` seconds. The estimate is
the difference between the copies: parts that leave the machine's line, and the extra seconds
each other machine spends STARVED or BLOCKED.

It is an estimate from simulation assumptions, never a forecast: the response carries the
label and the assumptions. Nothing is sent to the machine, published or stored.
"""

from __future__ import annotations

import time
from collections import Counter

from twin_backend.adapters.base import WhatIfUnsupportedError
from twin_backend.adapters.manager import SourceManager
from twin_backend.impact.models import ImpactEstimate, ImpactMachine
from twin_common.config.impactview import ImpactViewConfig, OutageAssumptions
from twin_common.config.plant import PlantConfig
from twin_common.contracts import Reading
from twin_common.enums import AckStatus, Capability, CommandType, MachineState
from twin_common.whatif import WhatIfSimRequest

EFFECTS = (MachineState.STARVED, MachineState.BLOCKED)


class ImpactService:
    def __init__(
        self,
        cfg: ImpactViewConfig,
        outage: OutageAssumptions,
        plant: PlantConfig,
        manager: SourceManager,
    ) -> None:
        self.cfg = cfg
        self.outage = outage
        self.plant = plant
        self.manager = manager
        self.ids = [m.id for pl in plant.lines for m in pl.line.machines]

    @property
    def horizon_s(self) -> int:
        return self.outage.outage_s + self.cfg.tail_s

    async def estimate(self, machine_id: str) -> ImpactEstimate:
        """Raises ``WhatIfUnsupportedError`` (409) or ``WhatIfError`` (502)."""
        if not self.manager.supports(Capability.WHATIF):
            kind = self.manager.active_kind
            raise WhatIfUnsupportedError(kind.value if kind is not None else "no")
        started = time.perf_counter()
        sim = await self.manager.whatif(
            WhatIfSimRequest(
                machine_id=machine_id,
                type=CommandType.SCHEDULE_MAINTENANCE,
                params={"durationS": self.outage.outage_s},
                horizon_s=self.horizon_s,
                history_s=self.cfg.history_s,
            ),
            self.cfg.request_timeout_s,
        )
        applied = sim.action_status is not AckStatus.REJECTED
        base = seconds(sim.baseline)
        scen = seconds(sim.scenario)
        firsts = first(sim.scenario, sim.as_of)
        same = self.line_of(machine_id)
        machines = []
        for mid in self.ids:
            if mid == machine_id or mid not in same:
                continue
            extra = {s: scen[(mid, s)] - base[(mid, s)] for s in EFFECTS}
            worst = max(EFFECTS, key=lambda s: extra[s])
            if extra[worst] >= self.cfg.min_extra_s:
                machines.append(
                    ImpactMachine(
                        machine_id=mid,
                        effect=worst,
                        extra_starved_s=extra[MachineState.STARVED],
                        extra_blocked_s=extra[MachineState.BLOCKED],
                        first_s=firsts.get((mid, worst)),
                    )
                )
        lost = None
        if sim.baseline_produced is not None and sim.scenario_produced is not None:
            lost = sim.baseline_produced - sim.scenario_produced
        return ImpactEstimate(
            machine_id=machine_id,
            as_of=sim.as_of,
            applied=applied,
            note=None
            if applied
            else (sim.action_reason or "the simulator did not take the machine out of service"),
            outage_s=self.outage.outage_s,
            horizon_s=self.horizon_s,
            repair_delay_s=list(self.outage.repair_delay_s),
            repair_s=self.outage.repair_s,
            assumptions=str(self.cfg.assumptions).replace("\\", "/"),
            output_at_risk=lost if applied else None,
            baseline_produced=sim.baseline_produced,
            scenario_produced=sim.scenario_produced,
            machines=machines,
            label=self.cfg.label,
            elapsed_ms=round((time.perf_counter() - started) * 1000),
        )

    def line_of(self, machine_id: str) -> set[str]:
        """Machines on the production line of ``machine_id`` (ADR 0033)."""
        for pl in self.plant.lines:
            ids = {m.id for m in pl.line.machines}
            if machine_id in ids:
                return ids
        return set()


def seconds(readings: list[Reading]) -> Counter[tuple[str, MachineState]]:
    """Seconds per (machine, state) at 1 Hz."""
    return Counter((r.machine_id, r.state) for r in readings)


def first(readings: list[Reading], as_of: object) -> dict[tuple[str, MachineState], int]:
    out: dict[tuple[str, MachineState], int] = {}
    for r in readings:
        key = (r.machine_id, r.state)
        if r.state in EFFECTS and key not in out:
            out[key] = round((r.ts - as_of).total_seconds())  # type: ignore[operator]
    return out
