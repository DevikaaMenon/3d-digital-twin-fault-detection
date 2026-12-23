"""Impact study: the impact simulation rules on a synthetic scenario (no stored data)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest

from twin_common.config.loader import read_yaml
from twin_ml.impact_study.impact import (
    Assumptions,
    Case,
    load_impact_config,
    risingedges,
    simulate,
)

ROOT = Path(__file__).resolve().parents[2]
CNC = "CNC-01"


def scenario(onset: float = 200.0, progression: float = 600.0) -> dict[str, Any]:
    s = read_yaml(ROOT / "config/scenarios/default.yaml")
    s["duration_s"] = 1800.0
    s["faults"] = {
        "random": {"rate_per_machine_per_hour": 0.0},
        "scheduled": [
            {
                "type": "bearing_wear",
                "machine": CNC,
                "onset_s": onset,
                "progression_s": progression,
            }
        ],
    }
    s["speed_changes"] = []
    return s


def case(**kw: float) -> Case:
    sim = read_yaml(ROOT / "config/simulator.yaml")
    return Case("t", 0, 42, 0, scenario(**kw), sim, ROOT / "config/line.yaml")


BASE = Assumptions(
    prep_s=30,
    planned_s=300,
    rearm_s=60,
    repair_delay_s=(120.0, 600.0),
    repair_s=600.0,
    jam_clear_s=(30.0, 120.0),
    falsealarm_parts=0.0,
)


@pytest.fixture(scope="module")
def none() -> object:
    return simulate(case(), None, BASE)


def test_repo_config_is_valid_and_sweeps_every_assumption() -> None:
    cfg = load_impact_config(ROOT / "config/impact_study/impact.yaml")
    assert set(cfg.sweep) == {
        "prep_s",
        "planned_s",
        "rearm_s",
        "repair_delay_s",
        "repair_s",
        "falsealarm_parts",
    }
    names = [n for n, _, _ in cfg.settings()]
    assert names[0] == "base"
    assert len(names) == 1 + sum(len(v) for v in cfg.sweep.values())
    assert "none" in cfg.policies


def test_risingedges_per_series() -> None:
    alarm = np.array([0, 1, 1, 0, 1, 1, 1, 0], dtype=bool)
    series = np.array([0, 0, 0, 0, 0, 1, 1, 1])
    t = np.arange(8, dtype=float)
    assert risingedges(alarm, series, t) == {0: [1.0, 4.0], 1: [5.0]}


def test_no_warning_trips_and_repairs(none: object) -> None:
    o = none
    assert o.trips == 1  # type: ignore[attr-defined]
    assert o.actions == 0  # type: ignore[attr-defined]
    (ep,) = o.episodes  # type: ignore[attr-defined]
    assert ep.machine == CNC
    assert ep.trip is not None
    # back in service after delay + repair, or still out at the end of the run
    assert ep.end >= min(ep.trip + BASE.repair_delay_s[0] + BASE.repair_s, 1800.0)


def test_early_action_prevents_the_trip(none: object) -> None:
    ep = none.episodes[0]  # type: ignore[attr-defined]
    early = ep.start + 60.0
    o = simulate(case(), {CNC: [early]}, BASE, original=none.episodes)  # type: ignore[attr-defined]
    assert o.actions == 1
    assert o.prevented == 1
    assert o.trips == 0
    assert o.late == 0
    assert o.produced > none.produced  # type: ignore[attr-defined]


def test_action_after_the_trip_is_dropped(none: object) -> None:
    ep = none.episodes[0]  # type: ignore[attr-defined]
    o = simulate(case(), {CNC: [ep.trip + 5.0]}, BASE, original=none.episodes)  # type: ignore[attr-defined]
    assert o.actions == 0
    assert o.late == 1
    assert o.trips == 1
    # a too-late warning never shortens the unplanned repair
    assert o.produced == none.produced  # type: ignore[attr-defined]


def test_prep_longer_than_lead_is_too_late(none: object) -> None:
    ep = none.episodes[0]  # type: ignore[attr-defined]
    alarm = ep.trip - 20.0
    slow = BASE.model_copy(update={"prep_s": 60.0})
    o = simulate(case(), {CNC: [alarm]}, slow, original=none.episodes)  # type: ignore[attr-defined]
    assert o.late == 1
    assert o.prevented == 0
    assert o.trips == 1


def test_alarm_without_developing_fault_is_a_false_action(none: object) -> None:
    o = simulate(case(), {"CNV-01": [100.0]}, BASE, original=none.episodes)  # type: ignore[attr-defined]
    assert o.false_actions == 1
    assert o.prevented == 0
    assert o.downtime_s >= BASE.planned_s


def test_alarms_ignored_until_the_original_episode_ends(none: object) -> None:
    ep = none.episodes[0]  # type: ignore[attr-defined]
    alarms = [ep.start + 60.0, ep.start + 400.0, ep.end - 10.0]
    o = simulate(case(), {CNC: alarms}, BASE, original=none.episodes)  # type: ignore[attr-defined]
    assert o.actions == 1  # the later alarms belong to the fault that was cleared


def test_same_inputs_same_outcome(none: object) -> None:
    again = simulate(case(), None, BASE)
    assert again.produced == none.produced  # type: ignore[attr-defined]
    assert again.starved_s == none.starved_s  # type: ignore[attr-defined]


def test_bad_assumptions_rejected() -> None:
    with pytest.raises(ValueError, match="repair_delay_s"):
        BASE.model_validate(BASE.model_dump() | {"repair_delay_s": (5.0, 1.0)})
