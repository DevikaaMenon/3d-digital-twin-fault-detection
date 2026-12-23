"""Combined alarm evaluation: GRU alone, autoencoder alone and combined, on E1 to E5 (post-hoc).

For every group (dataset), seed and test condition this computes the sustained alarm of each
policy with the evaluated rule (``e5_eval.sustained_alarm``, the rule the live twin runs, see
``backend/twin_backend/inference/alarms.py``):

* ``gru``: argmax of the uncalibrated probabilities at the primary horizon is WARNING or FAULT;
* ``autoencoder``: score above the per-kind threshold at the configured percentile;
* ``combined``: ``gru`` OR ``autoencoder`` (both sustained first, as live);
* ``threshold``: the static threshold rule, the reference (and an input of feature 2).

Nothing is trained or tuned on test data. Supervised models are restored from their finished
training runs (and checked against their stored clean test predictions); the autoencoder is
refitted from its fixed seed exactly as in Phase 9, and its sustained alarms are compared with
the alarms Phase 9 stored, where those exist.

Output per (group, seed): ``<out_dir>/<group>_seed<seed>.npz`` with per-run sums of every
(condition, policy), the run ids, and the packed per-window alarms with the window identity
(end time, run, machine), which feature 2 reads. Run: ``uv run poe combined-alarm``.
"""

from __future__ import annotations

import argparse
import json
import tempfile
import time
from pathlib import Path
from typing import Any

import numpy as np

from twin_ml.impact_study.config import CombinedConfig, load_combined_config

DEFAULT_CONFIG = Path("config/impact_study/combined.yaml")


def outpath(cfg: CombinedConfig, root: Path, group: str, seed: int) -> Path:
    return root / cfg.out_dir / f"{group}_seed{seed}.npz"


class Splits:
    """The E5 study's test conditions plus the Phase 8 perturbation grid (noise, mcar, ...)."""

    def __init__(self, e5: Any, rcfg: Any, ds: Any, dscfg: Any, root: Path) -> None:
        from twin_ml.experiments.e5_worker import _Splits

        self.base = _Splits(e5, rcfg, ds, dscfg, root)
        self.rcfg, self.ds, self.dscfg, self.root = rcfg, ds, dscfg, root
        self.series: Any = None
        self.sigma: Any = None

    def get(self, name: str) -> Any:
        from twin_ml.data.perturb import parse_condition
        from twin_ml.data.test_sets import load_series, perturbed_split
        from twin_ml.experiments.e5_worker import E5_CONDITION, SPLIT_CONDITIONS
        from twin_ml.experiments.robust_worker import clean_sigma

        if name in SPLIT_CONDITIONS or name == E5_CONDITION or name in self.rcfg.sensor_fault_sets:
            return self.base.get(name)[0]
        cond = parse_condition(name, self.rcfg.perturbations)
        if self.series is None:
            self.series = load_series(
                self.root / self.dscfg.source_dir,
                self.ds.meta["splits"]["test"],
                self.root / self.dscfg.line_config,
            )
            self.sigma = clean_sigma(self.root, self.rcfg)
        return perturbed_split(
            self.ds,
            self.series,
            cond,
            self.rcfg.perturbations,
            self.sigma,
            self.rcfg.perturbation_seed,
        )


def storedalarms(tdir: Path, e5: Any, study: str, model: str, seed: int, tmp: Path) -> Any:
    """The newest finished Phase 9 run's ``alarms.npz`` of (study, model, seed), or None."""
    from twin_ml.experiments.e5_worker import load_alarms
    from twin_ml.train import tracking

    runs = tracking.finished_runs(
        tdir,
        e5.experiment,
        None,
        e5.phase_tag,
        f"tags.study = '{study}' and tags.model = '{model}' and tags.seed = '{seed}'",
    )
    return load_alarms(runs[0], tmp) if runs else None


def p9alarm(stored: Any, key: str, cond: str, split: Any) -> np.ndarray | None:
    """The sustained alarm Phase 9 stored for the same windows, or None."""
    from twin_ml.experiments import e5_eval

    if stored is None or f"{cond}|{key}" not in stored:
        return None
    n = split.n_windows
    same = int(stored[f"n:{cond}"][0]) == n
    if not same or str(stored[f"digest:{cond}"][0]) != e5_eval.ends_digest(split):
        raise ValueError(f"{cond}: Phase 9 alarms were stored for different windows")
    out: np.ndarray = e5_eval.unpack_alarm(stored[f"{cond}|{key}"], n)
    return out


def compare(ref: np.ndarray | None, sus: np.ndarray) -> dict[str, int] | None:
    """Windows where the recomputed alarm differs from the Phase 9 alarm (None: not stored)."""
    if ref is None:
        return None
    return {"windows": int(sus.size), "differ": int((ref != sus).sum())}


def rungroup(cfg: CombinedConfig, root: Path, group: str, seed: int) -> dict[str, Any]:
    """Every condition of one group for one seed; writes the npz, returns a summary."""
    from twin_ml.config import (
        load_dataset_config,
        load_e5_config,
        load_eval_config,
        load_model_config,
        load_robustness_config,
    )
    from twin_ml.data.dataset import Dataset, resolve_dataset_dir
    from twin_ml.data.test_sets import extended_fault_types
    from twin_ml.evaluate import run_sums
    from twin_ml.experiments import e5_eval
    from twin_ml.experiments.e5_worker import (
        SPLIT_CONDITIONS,
        _AnomalyEval,
        model_config,
        supervised_source,
    )
    from twin_ml.experiments.robust_worker import check_predictions, load_from_run

    started = time.perf_counter()
    ecfg = load_eval_config(root / cfg.eval_config)
    e5 = load_e5_config(root / cfg.e5_config)
    rcfg = load_robustness_config(root / cfg.robustness_config)
    tdir = root / ecfg.tracking_dir
    g = cfg.groups[group]
    dscfg = load_dataset_config(root / g.dataset_config)
    ds = Dataset.open(resolve_dataset_dir(dscfg, root))
    key = ds.meta["dataset_key"]
    fts = extended_fault_types(ds, [e5.e5_data.fault_type])
    h, sustain = cfg.horizon, ecfg.early_warning.sustain_s
    splits = Splits(e5, rcfg, ds, dscfg, root)
    arrays: dict[str, np.ndarray] = {}
    sums: dict[str, run_sums.Sums] = {}
    checks: dict[str, Any] = {}

    with tempfile.TemporaryDirectory(prefix="twin_impact_study_") as tmps:
        tmp = Path(tmps)
        sup: dict[str, Any] = {}
        for name in (cfg.supervised, cfg.reference):
            mcfg = load_model_config(root / cfg.models_dir / f"{name}.yaml")
            run = supervised_source(e5, g.study, tdir, key, name, seed, mcfg)
            sup[name] = load_from_run(run, name, mcfg, seed, ds, ecfg, root, tmp / name)
            checks[f"source_run:{name}"] = str(run.info.run_id)
        det = _AnomalyEval(
            e5, ds, model_config(e5, root, root / cfg.models_dir, cfg.detector), seed, h, fts, ecfg
        )
        checks["detector_thresholds"] = det.thr.describe()
        old = {
            cfg.supervised: storedalarms(tdir, e5, g.study, cfg.supervised, seed, tmp / "p9s"),
            cfg.detector: storedalarms(tdir, e5, g.detector_study, cfg.detector, seed, tmp / "p9d"),
        }
        for cond in g.names:
            t0 = time.perf_counter()
            split = splits.get(cond)
            alarms: dict[str, np.ndarray] = {}
            for name, got in sup.items():
                preds = got.predictor.predict(split)
                if got.stored_preds is not None and SPLIT_CONDITIONS.get(cond) == "test":
                    checks[f"predictions:{name}:{cond}"] = check_predictions(
                        preds, got.stored_preds, ds.horizons
                    )
                pol = "gru" if name == cfg.supervised else "threshold"
                alarms[pol] = e5_eval.sustained_alarm(split, preds.label(h) >= 1, sustain)
            scores = det.det.score(split)
            flag = det.thr.alarm(scores, split.at_end("kind"), cfg.percentile)
            alarms["autoencoder"] = e5_eval.sustained_alarm(split, flag, sustain)
            alarms["combined"] = alarms["gru"] | alarms["autoencoder"]
            refgru = p9alarm(old[cfg.supervised], f"h{h}", cond, split)
            refae = p9alarm(old[cfg.detector], f"p{cfg.percentile:g}", cond, split)
            checks[f"p9_match:gru:{cond}"] = compare(refgru, alarms["gru"])
            checks[f"p9_match:autoencoder:{cond}"] = compare(refae, alarms["autoencoder"])
            if refgru is not None and refae is not None:
                # the same metrics from the alarms Phase 9 stored (refit drift check)
                for pol, al in (("autoencoder", refae), ("combined", refgru | refae)):
                    sums[f"{cond}|p9{pol}"] = e5_eval.alarm_run_sums(split, al, h, fts, ecfg)
            for pol in cfg.policies:
                sums[f"{cond}|{pol}"] = e5_eval.alarm_run_sums(split, alarms[pol], h, fts, ecfg)
                arrays[f"alarm:{cond}|{pol}"] = e5_eval.pack_alarm(alarms[pol])
            sid = split.at_end("series")
            arrays[f"runs:{cond}"] = np.array(split.run_ids, dtype=str)
            arrays[f"n:{cond}"] = np.array([split.n_windows])
            arrays[f"t:{cond}"] = split.at_end("t_s").astype(np.float64)
            arrays[f"series:{cond}"] = sid.astype(np.int32)
            arrays[f"srun:{cond}"] = np.asarray(split.arrays["series_run"], dtype=str)
            arrays[f"smachine:{cond}"] = np.asarray(split.arrays["series_machine"], dtype=str)
            print(f"  {group} seed {seed} {cond}: {time.perf_counter() - t0:.0f} s", flush=True)

    arrays |= run_sums.save_npz_dict(sums)
    arrays["meta"] = np.array(
        [
            json.dumps(
                {
                    "group": group,
                    "seed": seed,
                    "label": cfg.label,
                    "dataset_key": key,
                    "fault_types": fts,
                    "conditions": g.names,
                    "checks": checks,
                    "elapsed_s": round(time.perf_counter() - started, 1),
                },
                default=str,
            )
        ]
    )
    out = outpath(cfg, root, group, seed)
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out, **arrays)  # type: ignore[arg-type]
    return {"group": group, "seed": seed, "out": str(out), "checks": checks}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m twin_ml.impact_study.combined", description=__doc__)
    p.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    p.add_argument("--group", action="append", help="only these groups (repeatable)")
    p.add_argument("--seed", type=int, action="append", help="only these seeds (repeatable)")
    p.add_argument("--force", action="store_true", help="recompute existing outputs")
    args = p.parse_args(argv)
    root = Path()
    cfg = load_combined_config(args.config)
    groups = args.group or list(cfg.groups)
    seeds = args.seed or cfg.seeds
    for group in groups:
        for seed in seeds:
            if outpath(cfg, root, group, seed).is_file() and not args.force:
                print(f"{group} seed {seed}: exists, skipped (--force to recompute)")
                continue
            res = rungroup(cfg, root, group, seed)
            diff = {
                k[9:]: f"{v['differ']}/{v['windows']}"
                for k, v in res["checks"].items()
                if k.startswith("p9_match") and v
            }
            print(f"{group} seed {seed}: written {res['out']}; windows differing from P9: {diff}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
