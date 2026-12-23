# Impact study features: how they work and how to reproduce them

This is the technical record of the combined alarm evaluation, the downstream impact study and the dashboard impact view. It describes method, inputs and commands. It contains no results: every number lives in a generated file under `experiments/results/`.

## Inputs

All results are computed from the existing experiment data and runs. Nothing is retrained or re-tuned.

- `data/sim`, `data/sim_e5`, `data/ml`: the simulated runs and built datasets of Phases 7 to 9.
- `mlruns/`: the MLflow store with the finished E1 (`E1_clean`), E4 (`P8_E4`) and Phase 9 (`P9_e5`) runs.

Both folders are gitignored. If they are copied from another machine, their MLflow metadata may hold absolute paths (`file:///C:/dev/linetwin/mlruns/...`). On Windows, a directory junction from that path to the repository root makes them resolve without editing any file:

```
mklink /J C:\dev\linetwin <repository root>
```

## Feature 1: combined alarm evaluation (post-hoc)

**Label.** Post-hoc. The test sets of E1 to E5 were used in earlier phases, so these comparisons are exploratory and were not pre-registered.

**Rule.** It is exactly the live rule in `backend/twin_backend/inference/alarms.py` (ADR 0030):

- **GRU alarm:** the uncalibrated argmax at +30 s is WARNING or FAULT for `sustain_s` (3 s, `config/models/eval.yaml`) of consecutive windows.
- **Autoencoder alarm:** the reconstruction score is above its per-kind threshold at p99.9 of the clean validation normal windows, sustained in the same way.
- **Combined:** the GRU alarm OR the autoencoder alarm.
- **Threshold:** the static threshold rule, kept as a reference. It is also an input to feature 2.

**Conditions** (`config/impact_study/combined.yaml`):

| Experiment | Condition | Models |
|---|---|---|
| E1 clean | `clean` | E1 models (all load bands) |
| E2 noise | `noise_20` (other levels secondary) | E1 models |
| E3 missing data | `mcar_20` (other levels secondary) | E1 models |
| E4 load shift | `e4_high` (`e4_in` secondary) | P8_E4 models (low and medium load) |
| E5 unseen fault | `e5` | E1 models |

**Models.**

- **Supervised models:** restored from their finished training runs. They are checked against their stored clean test predictions.
- **Autoencoder:** refitted from its fixed seed exactly as in Phase 9. Wherever Phase 9 stored alarms for the same windows (clean, E5, E4), the recomputed alarms are compared bit for bit with them. The report lists the result.
- **Seed pairing:** seeds 0, 1 and 2; GRU seed *s* is paired with autoencoder seed *s*, as in Phase 9.

**Statistics.**

- **Pooled value:** per-run sums are added over the seeds. The 95 % CI comes from 1000 bootstrap resamples of the test runs, using the `eval.yaml` seed.
- **Spread:** per-seed values with their min, max and standard deviation.
- **Paired differences:** combined minus GRU, combined minus autoencoder, and GRU minus threshold, computed on the same resampled runs.

**Reproduce.**

```
uv run poe combined-alarm           # data/impact_study/combined/<group>_seed<s>.npz
uv run poe combined-alarm-report    # experiments/results/combined_alarm.{md,json,png}
```

## Feature 2: downstream impact simulation

**Pre-registration.** `config/impact_study/impact.yaml` holds the assumptions A1 to A6, the metrics, the sweep ranges and the benefit/harm rule. It was committed in 227f468 before the first impact run, at its old path `config/chapter/impact.yaml`. Any later change to it is listed under *Deviations* below.

**Method.**

- The E1 test runs of Line 1 are regenerated from their seeds. Each regenerated "none" run must reproduce the stored `parts_produced`, or the run aborts.
- A policy's alarm onsets on that run (feature 1 output) trigger planned maintenance of the alarmed machine, `prep_s` after the alarm.
- If the machine has already tripped, the warning came too late and nothing is done. So an action never starts after the measured lead time.
- Each run is compared with:
  - "none": faults trip and are repaired as unplanned work;
  - a no-fault reference: the same plan with every fault removed.

**Sensitivity.** One assumption at a time, the others at base. Every listed value is run.

**Reproduce.**

```
uv run poe impact-study             # data/impact_study/impact/rows.jsonl (+ .meta.json)
uv run poe impact-study-report      # experiments/results/impact_study.{md,json,png}
```

## Feature 3: impact view in the dashboard

When the model warns about a machine (an active `predicted_warning`, `predicted_fault` or `unusual_behaviour` alert), the machine's page shows a card titled "If <machine> stops". The card holds:

- the label "Estimate from simulation assumptions";
- the parts of line output at risk within the simulated window;
- the machines that would be starved or blocked, with how much longer and from when;
- the assumptions the estimate rests on.

**How it is computed.** The dashboard calls `GET /impact?machineId=...`, which forks the running simulation (the what-if fork, ADR 0031):

- One copy runs unchanged.
- The other has the machine taken out of service for the assumed unplanned outage: the mean of `repair_delay_s` plus `repair_s` from the `base` of `config/impact_study/impact.yaml`.
- Both run `outage + tail_s` seconds (`config/impactview.yaml`).
- Output at risk is the difference in parts made by the line. A machine is listed when it is starved or blocked at least `min_extra_s` longer than in the unchanged copy.
- Nothing is sent to the machine.

**Where it is available.** Only for sources that can fork a simulation (mock server, MQTT simulator). File replay (minimal mode) answers 409, and the card says it is not available for this source. Replay mode shows no estimate.

**Reproduce.** Run `uv run poe demo` (or `dev` with the mock source), wait for a model warning, and open the warned machine's page. Tests: `tests/test_impact_view.py` and `frontend/src/dashboard/impact.test.tsx`.

## Run log

| Date | What | Notes |
|---|---|---|
| 2026-12-22 | Pre-registration commit of `config/chapter/impact.yaml` (227f468; now `config/impact_study/impact.yaml`) | before any impact run |
| 2026-12-22 | `combined-alarm`, all groups and seeds | agreement with the stored Phase 9 alarms: section *Checks* of `experiments/results/combined_alarm.md` |
| 2026-12-22 | `impact-study` (run counts and time: `data/impact_study/impact/rows.meta.json`) | the run aborts unless every regenerated run reproduces its stored parts count |

## Deviations from the plan or the pre-registration

- **`config/impact_study/impact.yaml`: no assumption, metric, sweep range or decision rule has changed since its pre-registration commit (227f468).** On 2026-12-23 the file was moved from `config/chapter/impact.yaml` and renamed neutrally: its header comments and three path values (`combined_config`, `out_dir`, `report_name`) changed. Compare with `git diff 227f468:config/chapter/impact.yaml config/impact_study/impact.yaml`.
- **Feature 1 was planned to reuse the stored Phase 9 alarms.** It recomputes them instead, because E2 and E3 have no stored alarms and the fitted autoencoders were not stored. The recomputation is checked against the stored alarms wherever they exist.
- **`detector_study` was added to `config/impact_study/combined.yaml` after the first smoke run.** It names where Phase 9 stored the autoencoder alarms of each group. It only changes the drift check, not any metric.

## Limits (what the results do not show)

- **Feature 1 is post-hoc** and uses test sets that were already used. It cannot be presented as a confirmatory test.
- **Feature 2 is a simulation of one line under stated assumptions.** It is not a measurement of a real plant, and its costs are counted in parts, not money.
- **The impact model is open loop.** Alarms come from the model running on the original, no-action data. Effects of an action on other machines' alarms are not modelled.
- **Planned maintenance is the only action.** Speed reduction and other actions were not evaluated.
- **A belt jam has no precursor,** so no early warning can prevent it.
- **Random streams diverge after an action.** In the simulator, part arrivals and repair delays share one random stream. Once an action changes the course of a run, later draws differ from the "none" run, which adds some noise to the paired difference.
- **Planned maintenance can absorb a fault onset.** A fault planned to start while a machine is in maintenance is skipped by the simulator. The report counts these (`skipped_in_maintenance`).
