"""Impact estimate of an unplanned stop (GET /impact).

* unit: the outage comes from the impact study assumptions; machines are listed by extra starved /
  blocked time; parts at risk = unchanged minus changed copy; a source without forks is refused;
* end to end: a simulated line behind the mock machine server, ``GET /impact`` forks it and
  reports the machines that starve / block and the parts at risk, labelled as an estimate;
  nothing is sent to the machine; file replay (minimal mode) answers 409.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest

from twin_backend.adapters.base import WhatIfUnsupportedError
from twin_backend.api.app import create_app
from twin_backend.api.server import ServerHandle
from twin_backend.impact.service import ImpactService
from twin_backend.testing import REPO_ROOT, SimExport, file_runtime, settings_for
from twin_common.config import load_line_config
from twin_common.config.impactview import load_impactview_config, load_outage
from twin_common.config.plant import PlantConfig
from twin_common.config.sources import SourcesConfig
from twin_common.contracts import Reading
from twin_common.enums import AckStatus, Capability, MachineState
from twin_common.whatif import WhatIfSimRequest, WhatIfSimResult

CONFIG = REPO_ROOT / "config"


def _whatif_helpers() -> Any:
    """The mock-stack helpers of the what-if tests (test modules are not importable)."""
    import importlib.util
    import sys

    path = Path(__file__).with_name("test_phase11_whatif.py")
    spec = importlib.util.spec_from_file_location("_whatif_helpers", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


HELPERS = _whatif_helpers()
mock_stack, warm = HELPERS.mock_stack, HELPERS.warm
T0 = datetime(2026, 1, 1, tzinfo=UTC)


def reading(mid: str, t: int, state: MachineState) -> Reading:
    return Reading(
        machine_id=mid,
        seq=t,
        ts=T0 + timedelta(seconds=t),
        state=state,
        speed=1.0,
        temp=1.0,
        vib=1.0,
        load=1.0,
        current=1.0,
        run_time=float(t),
    )


class FakeManager:
    def __init__(self, result: WhatIfSimResult | None, whatif: bool = True) -> None:
        self.result = result
        self.whatif_ok = whatif
        self.requests: list[WhatIfSimRequest] = []
        self.active_kind = None

    def supports(self, cap: Capability) -> bool:
        return self.whatif_ok and cap is Capability.WHATIF

    async def whatif(self, req: WhatIfSimRequest, timeout_s: float) -> WhatIfSimResult:
        self.requests.append(req)
        assert self.result is not None
        return self.result


def service(manager: Any) -> ImpactService:
    cfg = load_impactview_config(CONFIG / "impactview.yaml")
    outage = load_outage(CONFIG / "impact_study" / "impact.yaml")
    plant = PlantConfig.single(load_line_config(CONFIG / "line.yaml"))
    return ImpactService(cfg, outage, plant, manager)


def result(n: int = 100, starve_from: int = 30) -> WhatIfSimResult:
    base, scen = [], []
    for t in range(1, n + 1):
        for mid in ("CNV-01", "CNC-01", "INSP-01", "CNV-02"):
            base.append(reading(mid, t, MachineState.RUNNING))
            if mid == "CNC-01":
                s = MachineState.MAINTENANCE
            elif mid in ("INSP-01", "CNV-02") and t >= starve_from:
                s = MachineState.STARVED
            elif mid == "CNV-01" and t >= 60:
                s = MachineState.BLOCKED
            else:
                s = MachineState.RUNNING
            scen.append(reading(mid, t, s))
    return WhatIfSimResult(
        as_of=T0,
        action_status=AckStatus.EXECUTED,
        history=[],
        baseline=base,
        scenario=scen,
        baseline_produced=15,
        scenario_produced=6,
    )


def test_outage_is_mean_repair_delay_plus_repair() -> None:
    o = load_outage(CONFIG / "impact_study" / "impact.yaml")
    lo, hi = o.repair_delay_s
    assert o.outage_s == round((lo + hi) / 2 + o.repair_s)


async def test_estimate_lists_starved_and_blocked_machines() -> None:
    mgr = FakeManager(result())
    svc = service(mgr)
    est = await svc.estimate("CNC-01")
    (req,) = mgr.requests
    assert req.type.value == "SCHEDULE_MAINTENANCE"
    assert req.params["durationS"] == svc.outage.outage_s
    assert req.horizon_s == svc.outage.outage_s + svc.cfg.tail_s
    assert est.applied
    assert est.output_at_risk == 9
    got = {m.machine_id: m for m in est.machines}
    assert set(got) == {"INSP-01", "CNV-02", "CNV-01"}
    assert got["INSP-01"].effect is MachineState.STARVED
    assert got["INSP-01"].extra_starved_s == 71
    assert got["INSP-01"].first_s == 30
    assert got["CNV-01"].effect is MachineState.BLOCKED
    assert "Estimate" in est.label


async def test_short_effects_are_not_listed() -> None:
    svc = service(FakeManager(result(starve_from=95)))
    est = await svc.estimate("CNC-01")
    assert {m.machine_id for m in est.machines} == {"CNV-01"}  # 6 s starved < min_extra_s


async def test_rejected_outage_gives_no_number() -> None:
    r = result().model_copy(
        update={"action_status": AckStatus.REJECTED, "action_reason": "maintenance already"}
    )
    est = await service(FakeManager(r)).estimate("CNC-01")
    assert not est.applied
    assert est.output_at_risk is None
    assert est.note == "maintenance already"


async def test_source_without_forks_is_refused() -> None:
    with pytest.raises(WhatIfUnsupportedError):
        await service(FakeManager(None, whatif=False)).estimate("CNC-01")


async def test_impact_end_to_end(sources_cfg: SourcesConfig, tmp_path: Path) -> None:
    async with mock_stack(sources_cfg, tmp_path) as s:
        assert s.rt.impact is not None
        await warm(s)
        before = (await s.http.get("/commands")).json()["commands"]
        r = await s.http.get("/impact", params={"machineId": "CNC-01"})
        assert r.status_code == 200, r.text
        est = r.json()
        assert est["applied"] is True
        assert est["outageS"] == s.rt.impact.outage.outage_s
        assert est["outputAtRisk"] > 0
        assert est["baselineProduced"] > est["scenarioProduced"]
        effects = {m["machineId"]: m["effect"] for m in est["machines"]}
        # the CNC is in the middle of the line: downstream starves, upstream blocks
        assert effects.get("INSP-01") == "STARVED"
        assert effects.get("CNV-01") == "BLOCKED"
        assert "CNC-01" not in effects
        assert "Estimate" in est["label"]
        assert est["assumptions"] == "config/impact_study/impact.yaml"
        # an estimate only: nothing sent, the machine still runs
        assert (await s.http.get("/commands")).json()["commands"] == before
        ms = {m["machineId"]: m for m in (await s.http.get("/machines")).json()["machines"]}
        assert ms["CNC-01"]["state"] == "RUNNING"
        assert (await s.http.get("/impact", params={"machineId": "NOPE"})).status_code == 404


async def test_file_source_has_no_impact(sim_export: SimExport, tmp_path: Path) -> None:
    rt = file_runtime(sim_export, tmp_path, settings=settings_for())
    api = ServerHandle(create_app(rt))
    await api.start()
    try:
        await rt.manager.wait_idle()
        async with httpx.AsyncClient(base_url=api.base_url) as c:
            r = await c.get("/impact", params={"machineId": "CNC-01"})
            assert r.status_code == 409
    finally:
        await api.stop()
