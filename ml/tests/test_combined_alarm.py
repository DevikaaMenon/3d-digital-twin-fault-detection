"""Combined alarm evaluation: config, seed pooling, npz reading, report formatting (no data)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from twin_common.config.loader import ConfigError
from twin_ml.evaluate import run_sums
from twin_ml.impact_study import combinedreport as rep
from twin_ml.impact_study.config import CombinedConfig, load_combined_config

ROOT = Path(__file__).resolve().parents[2]


def test_repo_config_loads_and_maps_e1_to_e5() -> None:
    cfg = load_combined_config(ROOT / "config/impact_study/combined.yaml")
    exps = cfg.experiments()
    assert list(exps) == ["E1", "E2", "E3", "E4", "E5"]
    assert exps["E4"][0] == "e4"
    assert cfg.label == "post-hoc"
    assert "combined" in cfg.policies
    assert "gru" in cfg.policies
    assert "autoencoder" in cfg.policies


def test_live_rule_settings_match_deployment() -> None:
    """The evaluated percentile and horizon are the ones the live twin runs."""
    import yaml

    cfg = load_combined_config(ROOT / "config/impact_study/combined.yaml")
    e5 = yaml.safe_load((ROOT / "config/models/e5.yaml").read_text("utf-8"))
    inf = yaml.safe_load((ROOT / "config/inference.yaml").read_text("utf-8"))
    assert cfg.percentile == e5["anomaly"]["primary_percentile"]
    assert cfg.horizon == e5["primary"]["horizon"]
    assert cfg.supervised in json.dumps(inf)


def test_unknown_policy_rejected(tmp_path: Path) -> None:
    raw = (ROOT / "config/impact_study/combined.yaml").read_text("utf-8")
    bad = tmp_path / "c.yaml"
    bad.write_text(raw.replace("policies: [gru,", "policies: [magic, gru,"), "utf-8")
    with pytest.raises(ConfigError):
        load_combined_config(bad)


def test_duplicate_experiment_label_rejected() -> None:
    g = {
        "study": "s",
        "detector_study": "s",
        "dataset_config": "d.yaml",
        "conditions": {"E1": "clean"},
    }
    with pytest.raises(ValueError, match="more than one group"):
        CombinedConfig.model_validate(
            {
                "label": "post-hoc",
                "eval_config": "e",
                "e5_config": "e",
                "robustness_config": "r",
                "models_dir": "m",
                "supervised": "gru",
                "reference": "threshold",
                "detector": "autoencoder",
                "percentile": 99.9,
                "horizon": 30,
                "seeds": [0],
                "groups": {"a": g, "b": g},
                "policies": ["gru"],
                "metrics": ["miss_rate"],
                "out_dir": "o",
                "report_dir": "r",
                "report_name": "n",
            }
        )


def sums(det: list[float], eps: list[float]) -> run_sums.Sums:
    n = len(det)
    return {
        "confusion": np.zeros((n, 3, 3)),
        "episodes": np.array(eps, dtype=float),
        "detected": np.array(det, dtype=float),
        "lead_sum": np.array(det, dtype=float) * 20.0,
        "rel_sum": np.zeros(n),
        "rel_n": np.zeros(n),
        "false_alarms": np.ones(n),
        "negative_s": np.full(n, 3600.0),
    }


def test_pool_adds_runs_over_seeds() -> None:
    a, b = sums([1, 0], [1, 1]), sums([1, 1], [1, 1])
    p = rep.pool([a, b])
    assert p["detected"].tolist() == [2, 1]
    pt = run_sums.point(p)
    assert pt["miss_rate"] == pytest.approx(0.25)
    assert pt["false_alarms_per_h"] == pytest.approx(1.0)
    assert pt["lead_mean_s"] == pytest.approx(20.0)


def test_spread_ignores_nan() -> None:
    s = rep.spread([1.0, float("nan"), 3.0])
    assert (s["min"], s["max"]) == (1.0, 3.0)
    assert s["sd"] == pytest.approx(np.std([1.0, 3.0], ddof=1))
    assert np.isnan(rep.spread([float("nan")])["min"])


def test_readsums_skips_alarm_and_window_arrays(tmp_path: Path) -> None:
    s = sums([1], [1])
    arrays = run_sums.save_npz_dict({"clean|gru": s})
    arrays["alarm:clean|gru"] = np.packbits(np.array([True, False]))
    arrays["runs:clean"] = np.array(["r0"])
    arrays["t:clean"] = np.array([1.0, 2.0])
    arrays["meta"] = np.array([json.dumps({"group": "e1", "seed": 0, "checks": {}})])
    path = tmp_path / "x.npz"
    np.savez(path, **arrays)  # type: ignore[arg-type]
    got, meta = rep.readsums(path)
    assert list(got) == ["clean|gru"]
    assert meta["runs"] == {"clean": ["r0"]}


def test_fmt_handles_nan() -> None:
    assert rep.fmt(float("nan"), "miss_rate") == "n/a"
    assert rep.fmt(0.12345, "miss_rate") == "0.123"
    assert rep.fmt(12.34, "lead_mean_s") == "12.3"
