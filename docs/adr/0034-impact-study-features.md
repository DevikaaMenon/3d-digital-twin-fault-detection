# ADR 0034: Impact study features: combined alarm evaluation, downstream impact simulation, impact view

- **Status:** Accepted (2026-12-22)
- **Date:** 2026-12-22
- **Scope:** new `ml/twin_ml/impact_study/` package, `config/impact_study/`, `config/impactview.yaml`; backend `GET /impact`; an additive field on the what-if simulator result; one dashboard card. No retraining, no new threshold, and no change to any existing result.

## Context

Studying early warning of supply chain disruptions needs three things the project did not have:

- the live alarm rule (GRU OR autoencoder) evaluated on E1 to E5;
- an estimate of what early warning is worth downstream (output lost, starved and blocked time);
- a dashboard view of that estimate when a warning is raised.

Constraints:

- The test sets of E1 to E5 were already used, so any new comparison on them is post-hoc.
- No model or threshold may be re-tuned on test data.
- Existing results may not be overwritten.
- Every number must come from a script.
- Minimal mode must keep working.

## Decision

1. **Feature 1 reuses the exact live rule and the existing evaluation code.**
   - The sustained alarm is formed by `e5_eval.sustained_alarm`.
   - Run sums come from `e5_eval.alarm_run_sums`.
   - The GRU is restored from its finished training run and checked against its stored predictions.
   - The autoencoder is refitted from its fixed seed, because Phase 9 did not store the fitted model and E2 and E3 need scores on new inputs.
   - Wherever Phase 9 stored alarms for the same windows, the recomputed alarms are compared with them. The report states how many windows differ and gives the metrics computed from the stored alarms side by side.
   - All results are labelled post-hoc and written to new files (`combined_alarm.*`).
2. **Feature 2 is pre-registered and simulated, open loop.**
   - `config/impact_study/impact.yaml` holds the assumptions, metrics, sweep and decision rule. It was committed (227f468, at its old path `config/chapter/impact.yaml`) before the first run.
   - The E1 test runs are regenerated from their seeds. Each regenerated run must reproduce the stored parts count, or the run aborts.
   - A policy's alarm onsets (feature 1) trigger planned maintenance `prep_s` later.
   - The action is dropped if the machine has already tripped, so no action starts after the measured lead time.
   - Alarms come from the original data (open loop). After an action, the machine's alarms are ignored until the original fault episode would have ended.
3. **Feature 3 forks the running simulation.**
   - `GET /impact` reuses the what-if fork (ADR 0031): one copy unchanged, one with the machine in maintenance for the assumed unplanned outage. The outage is the mean repair delay plus the repair time, read from the same pre-registered `base`.
   - `WhatIfSimResult` gains optional `baselineProduced` and `scenarioProduced`, so output at risk is counted in parts.
   - The response and the card always carry the label "Estimate from simulation assumptions" and the assumptions themselves.
   - A source that cannot fork (file replay, real equipment) answers 409, and the card says it is not available.

## Consequences

- Feature 1 numbers come from refitted autoencoders. They differ from Phase 9 in a few windows (floating-point differences between machines); the report shows by how much.
- Feature 2 results depend on the assumptions. The sweep shows where the conclusion changes sign.
- The impact view adds no dependency and no ML import to the backend. Minimal mode is unchanged: the view is simply not available for file sources.
- `Simulator` gains `output_count(machine_id)`; both simulators implement it.
