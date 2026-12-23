"""Impact study: downstream impact of early warning on one line (simulation).

Every assumption is in ``config/impact_study/impact.yaml`` (pre-registered; read its header).
In short: the E1 test runs of Line 1 are regenerated from their seeds. Under each alarm policy, the
policy's alarms on that run (feature 1) trigger planned maintenance of the alarmed machine,
``prep_s`` after the alarm, unless the machine has already tripped (then the warning came too
late and nothing is done). The run is compared with "none" (no early warning) and with a
no-fault reference run.

Two passes per assumption set: first "none" (it also gives each machine's original fault
episodes, which the open-loop alarm rule A6 needs), then every alarm policy. Runs are
independent and are simulated in a process pool. Output: ``<out_dir>/rows.jsonl``, one row
per simulated (run, policy, condition, seed, assumption set). Run: ``uv run poe impact-study``.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
from pydantic import Field, model_validator

from twin_common.config.line import ConfigModel
from twin_common.config.loader import load_model

DEFAULT_CONFIG = Path("config/impact_study/impact.yaml")
POLICIES = ("none", "threshold", "gru", "combined", "autoencoder")
SEEDLESS = ("none", "threshold")  # alarms do not depend on the model seed
PARAMS = ("prep_s", "planned_s", "rearm_s", "repair_delay_s", "repair_s", "jam_clear_s")
COSTONLY = ("falsealarm_parts",)  # changes the cost, not the simulation


# ----------------------------------------------------------------------------- config


class Assumptions(ConfigModel):
    prep_s: float = Field(ge=0)
    planned_s: float = Field(gt=0)
    rearm_s: float = Field(ge=0)
    repair_delay_s: tuple[float, float]
    repair_s: float = Field(gt=0)
    jam_clear_s: tuple[float, float]
    falsealarm_parts: float = Field(ge=0)

    @model_validator(mode="after")
    def check(self) -> Assumptions:
        for name in ("repair_delay_s", "jam_clear_s"):
            lo, hi = getattr(self, name)
            if not 0 <= lo <= hi:
                raise ValueError(f"{name} must be [lo, hi] with 0 <= lo <= hi")
        return self

    def simkey(self) -> str:
        """Identity of the simulation (the cost-only assumptions excluded)."""
        return json.dumps(self.model_dump(mode="json", include=set(PARAMS)), sort_keys=True)


class MetricsConfig(ConfigModel):
    primary: str
    secondary: list[str]
    benefit: str
    ci: str


class ImpactConfig(ConfigModel):
    label: str = Field(min_length=1)
    combined_config: Path
    sim_dir: Path
    line_config: Path
    group: str = Field(min_length=1)
    policies: list[str] = Field(min_length=2)
    alarm_condition: str = Field(min_length=1)
    secondary_conditions: list[str] = Field(default_factory=list)
    base: Assumptions
    sweep: dict[str, list[Any]]
    metrics: MetricsConfig
    decision: dict[str, str]
    workers: int = Field(ge=0)
    out_dir: Path
    report_dir: Path
    report_name: str = Field(min_length=1)

    @model_validator(mode="after")
    def check(self) -> ImpactConfig:
        bad = [p for p in self.policies if p not in POLICIES]
        if bad or "none" not in self.policies:
            raise ValueError(f"policies must include 'none' and come from {list(POLICIES)}")
        for name, values in self.sweep.items():
            if name not in PARAMS + COSTONLY:
                raise ValueError(f"cannot sweep {name!r}; known: {list(PARAMS + COSTONLY)}")
            for v in values:
                Assumptions.model_validate(self.base.model_dump() | {name: v})
        return self

    def settings(self) -> list[tuple[str, Any, Assumptions]]:
        """(assumption name, value, assumptions): the base first, then the one-at-a-time sweep."""
        out: list[tuple[str, Any, Assumptions]] = [("base", None, self.base)]
        for name, values in self.sweep.items():
            for v in values:
                a = Assumptions.model_validate(self.base.model_dump() | {name: v})
                out.append((name, v, a))
        return out


def load_impact_config(path: str | Path) -> ImpactConfig:
    return load_model(Path(path), ImpactConfig)


# ----------------------------------------------------------------------------- alarms


def risingedges(alarm: np.ndarray, series: np.ndarray, t: np.ndarray) -> dict[int, list[float]]:
    """Series index -> end times of the windows where the sustained alarm switches on."""
    out: dict[int, list[float]] = {}
    if not alarm.size:
        return out
    start = np.concatenate([[True], series[1:] != series[:-1]])
    prev = np.concatenate([[False], alarm[:-1]])
    on = alarm & (start | ~prev)
    for i in np.flatnonzero(on):
        out.setdefault(int(series[i]), []).append(float(t[i]))
    return out


def readedges(path: Path, cond: str, policy: str) -> dict[str, dict[str, list[float]]]:
    """run id -> machine id -> alarm onset times, from a feature 1 npz."""
    from twin_ml.experiments import e5_eval

    with np.load(path, allow_pickle=False) as npz:
        n = int(npz[f"n:{cond}"][0])
        alarm = e5_eval.unpack_alarm(npz[f"alarm:{cond}|{policy}"], n)
        series, t = npz[f"series:{cond}"], npz[f"t:{cond}"]
        srun, smach = npz[f"srun:{cond}"], npz[f"smachine:{cond}"]
    out: dict[str, dict[str, list[float]]] = {}
    for sid, times in risingedges(alarm, series, t).items():
        out.setdefault(str(srun[sid]), {})[str(smach[sid])] = times
    for sid in np.unique(series):
        out.setdefault(str(srun[int(sid)]), {}).setdefault(str(smach[int(sid)]), [])
    return out


# ----------------------------------------------------------------------------- simulation


@dataclass(frozen=True)
class Case:
    """Everything needed to regenerate one stored run (picklable)."""

    runid: str
    index: int
    seed: int
    produced: int
    scenario: dict[str, Any]
    sim: dict[str, Any]
    line: Path


@dataclass
class Episode:
    machine: str
    start: float  # degradation (or jam) start
    trip: float | None
    end: float  # machine back in service (or end of run)


@dataclass
class Outcome:
    produced: int = 0
    starved_s: float = 0.0
    blocked_s: float = 0.0
    downtime_s: float = 0.0
    actions: int = 0
    prevented: int = 0
    late: int = 0
    false_actions: int = 0
    trips: int = 0
    skipped_in_maintenance: int = 0
    episodes: list[Episode] = field(default_factory=list)


def cases(sim_dir: Path, line: Path, runids: Iterable[str]) -> list[Case]:
    from twin_ml.data.load import read_manifest

    man = read_manifest(sim_dir)
    byid = {e["run_id"]: e for e in man["run_entries"]}
    out = []
    for r in runids:
        e = byid[r]
        out.append(
            Case(
                runid=r,
                index=int(e["run_index"]),
                seed=int(man["base_seed"]),
                produced=int(e["parts_produced"]),
                scenario=man["scenario"],
                sim=man["sim_config"],
                line=line,
            )
        )
    return out


def maintenance(mid: str, duration: float, key: str, now: datetime) -> Any:
    from twin_common.contracts import Command
    from twin_common.enums import CommandType

    return Command(
        command_id=key,
        idempotency_key=key,
        machine_id=mid,
        type=CommandType.SCHEDULE_MAINTENANCE,
        params={"durationS": duration},
        issued_by="impact-sim",
        ts=now,
    )


def simulate(
    case: Case,
    edges: dict[str, list[float]] | None,
    a: Assumptions,
    faults: bool = True,
    original: list[Episode] | None = None,
) -> Outcome:
    """One run. ``edges`` = alarm onsets per machine (None: no early warning)."""
    from twin_common.config.loader import load_line_config
    from twin_common.enums import MachineState
    from twin_sim.config import RecoveryParams, ScenarioConfig, SimConfig
    from twin_sim.line import LineSimulator
    from twin_sim.scenario import make_run_plan

    line = load_line_config(case.line)
    simcfg = SimConfig.model_validate(case.sim)
    plan = make_run_plan(
        ScenarioConfig.model_validate(case.scenario), simcfg, line, case.seed, case.index
    )
    rec = RecoveryParams(
        auto=plan.recovery.auto,
        jam_clear_s=a.jam_clear_s,
        repair_delay_s=a.repair_delay_s,
        maintenance_duration_s=a.repair_s,
    )
    plan = plan.model_copy(update={"recovery": rec} | ({} if faults else {"fault_events": []}))
    sim = LineSimulator(line, simcfg, plan)
    out = Outcome()
    # pending actions: (due time, machine), each scheduled from an alarm onset
    queue: list[tuple[float, str]] = []
    nextedge = dict.fromkeys(sim.ids, 0)
    ignore = dict.fromkeys(sim.ids, -1.0)
    edges = edges or {}
    eps = original or []
    back: dict[int, float] = {}  # fault-log index -> time the machine was back in service

    def active(mid: str, t: float) -> Episode | None:
        for e in eps:
            if e.machine == mid and e.start <= t < e.end:
                return e
        return None

    steps = round(plan.duration_s)
    for _ in range(steps):
        t = sim.t
        # alarm onsets up to now become actions due prep_s later (one pending per machine)
        for mid in sim.ids:
            times = edges.get(mid, [])
            while nextedge[mid] < len(times) and times[nextedge[mid]] <= t:
                te = times[nextedge[mid]]
                nextedge[mid] += 1
                if te >= ignore[mid]:
                    due = te + a.prep_s
                    queue.append((due, mid))
                    ignore[mid] = float("inf")  # until the action resolves
        queue.sort()
        while queue and queue[0][0] <= t:
            _, mid = queue.pop(0)
            m = sim.machine(mid)
            ep = active(mid, t)
            epend = ep.end if ep is not None else -1.0
            if m.fault_latched or m.maintenance_until is not None:
                out.late += 1
                ignore[mid] = max(t + a.rearm_s, epend)
                continue
            developing = m.fault is not None and m.fault.value != "belt_jam"
            ack = sim.apply_command(
                maintenance(mid, a.planned_s, f"impact-{mid}-{t:.0f}", sim.timestamp(t))
            )
            if ack.status.value != "EXECUTED":
                out.late += 1
                ignore[mid] = max(t + a.rearm_s, epend)
                continue
            out.actions += 1
            if developing:
                out.prevented += 1
            else:
                out.false_actions += 1
            ignore[mid] = max(t + a.planned_s + a.rearm_s, epend)
        frame = sim.step(1.0)
        for s in frame.samples:
            if s.state is MachineState.STARVED:
                out.starved_s += 1.0
            elif s.state is MachineState.BLOCKED:
                out.blocked_s += 1.0
            elif s.state in (MachineState.FAULT, MachineState.MAINTENANCE):
                out.downtime_s += 1.0
        # episode bookkeeping (used when this is the "none" pass)
        for i, entry in enumerate(sim.fault_log):
            if entry.fault_s is None or i in back:
                continue
            m = sim.machine(entry.machine)
            if sim.t > entry.fault_s and not m.fault_latched and m.maintenance_until is None:
                back[i] = sim.t
    out.episodes = [
        Episode(
            e.machine,
            float(e.start_s),
            None if e.fault_s is None else float(e.fault_s),
            back.get(i, sim.t),
        )
        for i, e in enumerate(sim.fault_log)
        if e.start_s is not None
    ]
    out.produced = sim.produced
    out.trips = sum(1 for e in sim.fault_log if e.fault_s is not None)
    out.skipped_in_maintenance = sum(
        1 for e in sim.fault_log if e.skipped_reason == "machine in maintenance"
    )
    return out


# ----------------------------------------------------------------------------- tasks


@dataclass(frozen=True)
class Task:
    case: Case
    policy: str
    cond: str
    seed: int | None
    setting: str  # assumption name ("base" or the swept one)
    value: Any
    a: Assumptions
    edges: dict[str, list[float]] | None
    original: list[Episode] | None
    faults: bool = True


def runtask(task: Task) -> dict[str, Any]:
    t0 = time.perf_counter()
    o = simulate(task.case, task.edges, task.a, task.faults, task.original)
    row: dict[str, Any] = {
        "run": task.case.runid,
        "policy": task.policy if task.faults else "nofault",
        "cond": task.cond,
        "seed": task.seed,
        "setting": task.setting,
        "value": task.value,
        "simkey": task.a.simkey(),
        "produced": o.produced,
        "starved_s": o.starved_s,
        "blocked_s": o.blocked_s,
        "downtime_s": o.downtime_s,
        "actions": o.actions,
        "prevented": o.prevented,
        "late": o.late,
        "false_actions": o.false_actions,
        "trips": o.trips,
        "skipped_in_maintenance": o.skipped_in_maintenance,
        "seconds": round(time.perf_counter() - t0, 2),
    }
    if task.policy == "none" and task.faults:
        row["episodes"] = [e.__dict__ for e in o.episodes]
    return row


def pool(tasks: list[Task], workers: int) -> list[dict[str, Any]]:
    if workers == 1 or len(tasks) <= 1:
        return [runtask(t) for t in tasks]
    with ProcessPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(runtask, tasks, chunksize=4))


def run(cfg: ImpactConfig, root: Path, smoke: int | None = None) -> Path:
    """Simulate everything; returns the rows file."""
    from twin_ml.impact_study.combined import outpath
    from twin_ml.impact_study.config import load_combined_config

    started = time.perf_counter()
    ccfg = load_combined_config(root / cfg.combined_config)
    workers = cfg.workers or max(1, (os.cpu_count() or 2) - 1)
    conds = [cfg.alarm_condition, *cfg.secondary_conditions]
    seeds = ccfg.seeds
    edges: dict[tuple[str, str, int | None], dict[str, dict[str, list[float]]]] = {}
    for cond in conds:
        for p in cfg.policies:
            if p == "none":
                continue
            for s in [seeds[0]] if p in SEEDLESS else seeds:
                edges[(cond, p, None if p in SEEDLESS else s)] = readedges(
                    outpath(ccfg, root, cfg.group, s), cond, p
                )
    runids = sorted(next(iter(edges.values())).keys())
    if smoke:
        runids = runids[:smoke]
    allcases = cases(root / cfg.sim_dir, root / cfg.line_config, runids)

    # simulations that differ only in a cost assumption are run once
    sims: dict[str, tuple[str, Any, Assumptions]] = {}
    for name, value, a in cfg.settings():
        if name in COSTONLY:
            continue
        sims.setdefault(a.simkey(), (name, value, a))
    print(
        f"impact: {len(allcases)} runs, {len(sims)} distinct assumption sets, {workers} workers",
        flush=True,
    )
    rows: list[dict[str, Any]] = []
    # pass 0: no-fault reference (independent of every assumption) and the reproduction check
    ref = pool(
        [
            Task(c, "none", "-", None, "base", None, cfg.base, None, None, faults=False)
            for c in allcases
        ]
        + [Task(c, "none", "-", None, "check", None, cfg.base, None, None) for c in allcases],
        workers,
    )
    rows += ref
    for c, r in zip(allcases, [r for r in ref if r["setting"] == "check"], strict=True):
        if r["produced"] != c.produced:
            raise RuntimeError(
                f"{c.runid}: regenerated run produced {r['produced']} parts, the stored run "
                f"{c.produced}; the simulator no longer reproduces the stored data"
            )
    # pass 1: "none" per assumption set (gives the original episodes)
    nonerows = pool(
        [
            Task(c, "none", "-", None, n, v, a, None, None)
            for _, (n, v, a) in sims.items()
            for c in allcases
        ],
        workers,
    )
    rows += nonerows
    original = {(r["run"], r["simkey"]): [Episode(**e) for e in r["episodes"]] for r in nonerows}
    # pass 2: alarm policies (secondary conditions only at the base assumptions)
    tasks = []
    for key, (n, v, a) in sims.items():
        for (cond, p, sd), ed in edges.items():
            if cond != cfg.alarm_condition and key != cfg.base.simkey():
                continue
            for c in allcases:
                tasks.append(
                    Task(c, p, cond, sd, n, v, a, ed.get(c.runid, {}), original[(c.runid, key)])
                )
    print(f"impact: {len(tasks)} policy simulations", flush=True)
    rows += pool(tasks, workers)
    out = root / cfg.out_dir / ("rows_smoke.jsonl" if smoke else "rows.jsonl")
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        for r in rows:
            r.pop("episodes", None)
            f.write(json.dumps(r) + "\n")
    meta = {
        "config": cfg.model_dump(mode="json"),
        "runs": runids,
        "workers": workers,
        "elapsed_s": round(time.perf_counter() - started, 1),
        "created_at": datetime.now(UTC).isoformat(),
    }
    out.with_suffix(".meta.json").write_text(json.dumps(meta, indent=2), "utf-8")
    print(f"impact: {len(rows)} rows written to {out} in {meta['elapsed_s']} s")
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m twin_ml.impact_study.impact", description=__doc__)
    p.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    p.add_argument("--smoke", type=int, help="only the first N runs (pipeline check, not a result)")
    args = p.parse_args(argv)
    run(load_impact_config(args.config), Path(), args.smoke)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
