# Downstream impact simulation: design

Planning document for the authors. No chapter text.

**Question.** Under stated assumptions, how much lost output could an earlier warning avoid on one simulated production line?

## Read this first: the run already exists

- **When it was designed and run.** This design was built as chapter feature 2. Its assumptions, metrics, value ranges and decision rule were committed in `config/chapter/impact.yaml` (commit `227f468`) before the first run. The run then happened on 2026-12-22.
- **Where the results are.** `experiments/results/chapter_impact.md`, which you have already seen in summary.
- **The new file.** `chapter/impact-assumptions.yaml` repeats that design with each assumption marked SOURCED or ASSUMED. `uv run python chapter/scripts/checkdesign.py` confirms that every value equals the committed file.
- **Consequence.** Any change made now would be decided after seeing results. It would have to be labelled post-hoc. The original run stays the primary result.

## 1. What the simulator supports

| Action | In the simulator? | Fits inside the warning time? | Used |
|---|---|---|---|
| Planned maintenance (`SCHEDULE_MAINTENANCE`) | yes; clears a developing gradual fault | yes, if prepared within minutes (swept) | **yes** |
| Reduce load (`SET_LOAD`) or speed | yes; lower load slows degradation (`physics.py:33`) but does not remove it | yes | no (only delays the trip; not modelled) |
| STOP the machine | yes | yes | no (stops output immediately, removes nothing) |
| Replan shipments, orders, inventory, other sites | **no** (not in the simulator; ERP and multi-site out of scope) | no: minutes of warning are far too short | no |

**How much time an alarm gives.** These figures are mean alarm-to-trip times on E1 clean test runs, from `chapter/combined.md` (`lead_mean_s`) and `E1_clean.md`:

| Policy | Mean time from alarm to trip | 95 % CI | Seed range |
|---|---|---|---|
| Threshold rule | 226 s | [144, 303] | – |
| GRU | 292 s | [208, 373] | 291–293 s |
| Combined | 464 s | [308, 606] | 456–476 s |

- **The "about a minute".** The GRU gains about a minute over the threshold rule: 61 s [47, 79] before the simulator's WARNING, against −5 s for the threshold rule. The whole window before a trip is several minutes.
- **Per-episode feasibility.** The simulation uses each episode's actual alarm time. An action that would start after the machine has tripped is dropped and counted as `late`. So no action is ever assumed to fit when it does not.

## 2. Policies and data

- **Policies:**
  - no early warning (faults trip, then unplanned repair);
  - threshold rule;
  - GRU alone;
  - combined (GRU or autoencoder, the live rule).
- **Line and runs.** Line 1, the 30 E1 test runs, regenerated from their recorded seeds. Every regenerated run must reproduce its recorded `parts_produced`, or the job stops.
- **Alarm times.** From feature 1:
  - primary: alarms on clean data;
  - secondary: alarms on `noise_20` and `mcar_20` data.
- **Model seeds.** 0, 1 and 2, averaged per run.

## 3. Assumptions

Full list with sources: `chapter/impact-assumptions.yaml`.

| ID | Assumption | Base | Swept over | Status |
|---|---|---|---|---|
| A1 | The only action is planned maintenance of the alarmed machine | – | – | ASSUMED |
| A2 | Preparation time from alarm to start; dropped if the machine already tripped | 60 s | 0, 10, 30, 60, 120, 300, 600, 900 s | ASSUMED |
| A3 | Planned maintenance duration; removes the fault | 300 s | 60, 150, 300, 600, 900, 1200 s | ASSUMED |
| A4a | Wait before unplanned repair | U[120, 600] s | [0, 0], [30, 120], [120, 600], [600, 1200] s | ASSUMED (simulator default) |
| A4b | Unplanned repair duration | 600 s | 150, 300, 600, 1200 s | ASSUMED (simulator default) |
| A4c | Belt jam clearing | U[30, 120] s | not swept (same in every policy) | ASSUMED (simulator default) |
| A5 | Extra cost per false alarm, in parts | 0 | 0, 5, 20, 50 | ASSUMED |
| A6 | Open loop: alarms come from the no-action run; later alarms on the same machine ignored for a re-arm time | 60 s | 0, 60, 300, 900 s | ASSUMED (modelling choice) |

- **Sources.** **SOURCED: none.** Every plant parameter is MISSING a published source. The repair times are our simulator's defaults, which are themselves our own choices.
- **What the chapter can say.** "Under these assumptions, in simulation". Nothing about real plants.

## 4. Metrics, ranges, seeds, decision rule

These were fixed in the commit before the run.

- **Primary metric.** Lost parts per hour = parts of the no-fault reference run − parts under the policy, plus the A5 cost per false action.
  - Benefit = lost(none) − lost(policy), paired by run.
- **Secondary metrics:**
  - starved and blocked seconds, summed over the line's machines;
  - downtime seconds;
  - counts of actions, prevented faults, late actions, false actions, trips, and fault onsets skipped because the machine was in maintenance.
- **Intervals.** 95 % percentile bootstrap over runs, 1000 resamples, seed 11 (`config/models/eval.yaml`).
- **Seeds.** Simulator base seed 42 (recorded run seeds); model seeds 0, 1, 2; bootstrap seed 11.
- **Sensitivity.** One assumption at a time, the others at base. Every listed value is run.
- **Decision rule, per policy and value:**
  - *benefit* if the CI lower bound is > 0;
  - *harm* if the CI upper bound is < 0;
  - *no clear benefit* otherwise.
  The report lists every no-benefit and harm case.

## 5. Known limits of this design

These must be stated in the chapter:
- One line, four machines, simulated. No shipments, inventory or other sites: it is not a supply chain measurement.
- Costs are in parts, not money.
- Open loop: after an action, the replayed alarms no longer match what the model would have seen.
- After an action, the simulator's random streams diverge, so a run can gain or lose a fault onset by chance. Planned maintenance can also absorb a fault onset that was due during it.
- Belt jams cannot be prevented.
- The threshold rule is strong in this simulator (see `risks.md`, risks 2 and 3).

## 6. Effort

- Re-running the design: about 3 minutes, needing `data/chapter/combined` from feature 1. A re-run with the same seeds gives the same numbers.
- Writing `chapter/impact.md` from the saved results (task 2): a few minutes, by script.

## Your decision

1. **Approve as is.** Task 2 then writes `chapter/impact.md` by script from the existing run. I can also re-run once to confirm it reproduces.
2. **Change something** (an action, a value range, a cost). It becomes a second, post-hoc design, committed before its run and reported next to the original, never instead of it.
3. **Skip.** I go straight to task 3 (tables and graphs).
