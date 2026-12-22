# Reviewer risks

Eight risks a reviewer is likely to raise, each checked against the repository. Plain findings only, no chapter text. Claim IDs (M1, U1 …) refer to `chapter/claims.md`.

---

## 1. Azure PdM: real machines or simulated?

**Finding: it is synthetic. The report is wrong to call it data "of real machines" (M2).**

- **Our copy's source.** `config/datasets/azure_pdm.yaml` says it is the Kaggle dataset "Microsoft Azure Predictive Maintenance" (`PdM_telemetry.csv`, `PdM_errors.csv`, `PdM_failures.csv`, `PdM_machines.csv`, `PdM_maint.csv`). The same file records `origin: public benchmark, likely synthetic`.
- **What the Kaggle page says.** Its description, read on 2026-12-22 through the Kaggle metadata API for `arnabbiswas1/microsoft-azure-predictive-maintenance`, says:
  - "This synthetic predictive maintenance dataset was originally published by Microsoft as part of its Predictive Maintenance Modelling Guide (2016)."
  - "The dataset is synthetic and should not be interpreted as actual industrial equipment telemetry."
  - The uploader republished it on Kaggle in October 2020. The licence is listed as "Unknown".
- **What Microsoft says.** Its archived sample `Azure-Samples/MachineLearningSamples-PredictiveMaintenance` uses five input data sets and says "The business problem for this simulated data is to predict issues caused by component failures."
- **What the data shows.** `experiments/results/real_data.md:62` records measured signs of synthetic origin:
  - every failure is stamped at 03:00 or 06:00;
  - 743 of 761 failure rows have a maintenance row at the same machine, hour and component;
  - the telemetry has no gaps and no missing values.
- **Our own docs already agree.** ADR 0027:12 and :113 say "real data" holds for MetroPT-3 only.
- **MISSING.** The download date, the Kaggle dataset version and a checksum of our copy. The files are not on this machine (`data/external/azure_pdm/` is absent), so we cannot prove which version was used. Ask whoever ran Phase 10 for the files, or record a checksum when re-downloading.
- **Affected text in the report:** §1.1 ("two public datasets of real machines"), §7.2.4 ("Real Data"), Ch. 8 ("On real data the methods worked well on Azure PdM"), and the reference entry [12].

---

## 2. Train and test on our own simulator; lead time against the simulator's own threshold. How circular is it?

**Finding: partly circular. The comparison between methods is fair, but the absolute lead times are not evidence of real-world early warning.**

**What is circular**

1. **The target is the simulator's threshold.**
   - The models are trained to predict `health@+h`, the simulator's own state (NORMAL/WARNING/FAULT) 10 s or 30 s ahead (ADR 0019:23).
   - That state is set by the simulator crossing its warning and fault limits.
   - "Lead before the simulator's WARNING" therefore measures how early a model anticipates the event it was trained to anticipate. A 30 s horizon builds in part of the lead by design.
2. **Same generator for training and test.** Train, validation and test runs come from the same simulator, physics and fault models (seed 42, split by run; `E1_clean.md:12-14`). Splitting by run prevents leakage between windows, not between data-generating processes.
3. **The degradation curves are our own design.** The simulator makes faults "develop gradually" (§1.1), so gradual precursors exist because we wrote them in. Belt jams have no precursors and no model anticipates them (`E1_clean.md:29`).

**What is not circular**

- The threshold baseline sees the same inputs and uses the **nominal** limits (`config/models/threshold.yaml:1`), while the simulator draws each run's limits at ±10 % (`default.yaml:10`). So the model-vs-threshold comparison (E1 +30 s: GRU 61 s vs threshold −5 s, `E1_clean.md:50,54`) is a like-for-like contest inside the simulator. That is the defensible claim.
- E5 uses a fault type that was never in training, so its miss rates test generalisation beyond the training faults. It is still the same simulator.
- Only one test is outside the simulator on real data: MetroPT-3, which has four failures, and no method beat chance (claims #13).

**Recommendation.** State lead times as "relative to the simulator's warning threshold, in simulation". Make the model-vs-threshold difference the main result, not the absolute seconds. Do not call MetroPT-3 a validation of the lead times.

---

## 3. E5: the threshold rule beats every supervised model

**Finding: confirmed. The chapter must say so.**

| Policy | E5 miss rate [95 % CI] | Source |
|---|---|---|
| Threshold rule | 0.042 [0.010, 0.075] | `e5_explain.md:24` |
| Supervised models (RF, XGB, LSTM, GRU, Transformer) | 0.250 to 0.883 | `e5_explain.md:25-29` |
| Paired difference, each supervised model minus threshold | all positive, CI excludes 0 in 3/3 seeds | `e5_explain.md:25-29`, "Δ vs threshold" column |
| Autoencoder | 0.000 [0.000, 0.000] | `e5_explain.md:36` |

**Caveat to state with it.** ADR 0024 notes, fixed before the results, that lubrication loss trips on the overcurrent channel, which the threshold rule watches directly (`e5_explain.md:16`). This helps explain the result, but it does not excuse it.

**Lead times.** The threshold rule's E5 lead is 23 s [2, 47] against the simulator's WARNING. XGBoost's is longer, at 620 s, but XGBoost misses 25 % of episodes.

**Combined rule.** In `combined.md`, the combined (live) rule also has miss 0.000 on E5. This comes entirely from the autoencoder.

---

## 4. Is "pre-registered" supported by git history?

**Finding: not for E1 or E2–E4. Use "pre-specified" throughout, or drop the word.**

Evidence comes from `uv run python chapter/scripts/prereg.py`, which compares:
- when each protocol file first entered git;
- the MLflow run start times;
- the git commit each MLflow run recorded.

The results are in `chapter/data/prereg.json`.

| Experiment | Runs | Protocol in git before the runs? | Detail |
|---|---|---|---|
| E1 (`E1_clean`) | 35 | **No** | 26 runs were made at commit `d540f26`, which contains no `eval.yaml`, no `dataset.yaml` and no ADR 0019/0020. The config, ADRs and results entered git together in `592aca2` / `dc59e68`. ADR 0020:77 also states that the sequence models' training schedule was changed **after the previous E1 test results had been seen** (chosen from validation curves only). The reported E1 sequence-model numbers come from that second configuration. |
| E2–E4 (`P8_robustness`, `P8_E4`, `P8_aug`) | 159 | **No** for the primary studies | The primary studies (`e1models`, `e4`) ran at commit `39dfd09`, which does not contain `robustness.yaml` or ADR 0021–0023. Protocol and results entered git together (`e60d316`). The ADR says the outcomes were "fixed before any study run", but git cannot confirm it. |
| E5 (`P9_e5`) | 183 | **Yes** | 177 runs were made at `10f1995` "Phase 9 A1: E5 protocol and pre-registration (ADR 0024)", which contains `e5.yaml` and ADR 0024. The results came later (`2d8bff2`, `8800fca`). |
| Real data (`P10_real`) | 115 | **Yes** for the primary runs | 109 runs were made at `a9d08d1`, which contains `real.yaml` and ADR 0027. Six earlier `audit` runs are data audits, not model results. |

**Caveats**
- These commits are in the original history on your fork's `main` (`origin/main`). k-vruttika's rewritten upstream history has different hashes, and there every protocol entered git together with its results (`prereg.py`, "first in git" columns).
- A commit in your own repository is not a registry. Even for E5 and the real data, a reviewer may prefer "pre-specified in a version-controlled protocol" to "pre-registered".

---

## 5. E1 has only 26 episodes: confidence intervals and seed variation

**Finding: already computed by the E1 report. The report's Table 7.3 drops the intervals; the chapter should include them.**

- **Method.** `experiments/results/E1_clean.md` reports:
  - a 95 % bootstrap CI over **test runs** (1000 resamples, seed 11);
  - the mean ± SD over **three seeds** for each learned model (`E1_clean.md:20-22`).
- **Sample.** 26 episodes in 30 test runs: CNC 12, conveyor 9, inspection 5 (`E1_clean.md:19`, `:45`).
- **Examples at +30 s** (`E1_clean.md:47-55`, "vs threshold WARNING" column):

| Model | Lead vs simulator WARNING, s: mean ± SD over seeds [95 % run CI] | FA/h [CI] |
|---|---|---|
| Threshold | −5 [−17, 9] | 0.00 [0.00, 0.00] |
| GRU | 61 ± 1 [47, 79] | 0.00 [0.00, 0.00] |
| XGBoost | 58 ± 2 [38, 81] | 0.00 [0.00, 0.00] |
| Transformer | 56 ± 3 [39, 75] | 0.01 ± 0.01 [0.00, 0.02] |

- **Paired differences.** Model minus threshold, on the same resampled runs: every learned model is earlier, with the CI excluding zero in 3/3 seeds (`E1_clean.md`, "Paired comparisons").
- **Seed spread vs run spread.** The seed SD (1–3 s) is small next to the run CI width (about 30–45 s). With 26 episodes, the run-to-run variation dominates.
- **Miss rate.** "Miss rate 0.000 [0.000, 0.000]" is degenerate: a bootstrap cannot produce a miss when none occurred. The exact 95 % upper bound with 0 misses (`uv run python chapter/scripts/missbound.py`) is:

| Episodes | n | 95 % upper bound |
|---|---|---|
| E1 | 26 | 0.132 |
| E4 | 62 | 0.058 |
| E5 | 120 | 0.030 |

  Report "0 of 26 missed (95 % upper bound 0.13)", not "miss rate 0".
- **The combined rule.** The same CIs and seed ranges are in `chapter/combined.md`.

---

## 6. MetroPT-3: four failures, a metro train compressor

**Finding: confirmed on both counts.**

- **Equipment.** MetroPT-3 is "a compressor's Air Production Unit (APU)" on a metro train (UCI page). That is a railway vehicle, not a production line (ADR 0027:11).
- **Our copy.** `MetroPT3(AirCompressor).csv`: 1,516,948 rows from 2020-02-01 to 2020-09-01 (`real_data.md:12`). Four failures, all air leaks (`real_data.md:42-45`).
- **Result.** No method gave evidence beyond chance, and four events allow no statistical claim (ADR 0027:132, `real_data.md:110`). There is no supervised result, because no failure lies in the training period (`real_data.md:97`).
- **Report problems:**
  - It cites the wrong paper. Reference [11] (Scientific Data, 2022) describes a different MetroPT data set "collected in 2022", with GPS. UCI's citation for MetroPT-3 is the dataset DOI 10.24432/C5VW3R, with Davari et al. (2021, IEEE DSAA) as the introductory paper (see `refcheck.md`).
  - Our audit's dates (to 1 September 2020) differ slightly from UCI's text ("February to August 2020"). That is harmless, but give our own measured range.

---

## 7. Supply chain impact was not measured

**Finding: no supply chain quantity was measured. ERP, inventory and multi-site networks are out of scope (§1.4). The report has these sentences that imply or assume an effect beyond the line:**

| Where | Sentence (verbatim) | Problem |
|---|---|---|
| Title page | "… An Early Warning Approach to Operational Disruptions in Supply Chains" | The title promises supply chain results |
| Abstract | "the delay soon reaches supply chain partners as late shipments." | Asserted, no source, not measured |
| §1.2 | "The effect then spreads outside the plant as late shipments and stock shortages for supply chain partners." | Asserted, no source |
| §1.3 | "so that disruptions can be handled before they reach the supply chain." | An aim, not a result; fine if it stays an aim |
| Ch. 9 | "Business integration. Send predicted stoppages to ERP and inventory systems so that orders can be planned around them." | Fine as future work |

- **What we do have.** The downstream impact simulation (`experiments/results/chapter_impact.md`, chapter feature 2) estimates output lost on **one simulated line** under stated assumptions. It is still not a supply chain measurement. It covers no shipments, inventory, orders or multi-site effects.
- **Needed for the introduction.** Sourced industry or survey figures linking downtime to supply chain disruption are MISSING.

---

## 8. Lines 2 and 3 reuse Line 1's models

**Finding: confirmed. The report says so (Ch. 8, Ch. 9), but no evaluation on Lines 2 and 3 exists beyond one short fault-free replay.**

- **Same models and physics.** Lines 2 and 3 use the same machine kinds and the shared per-kind physics (`config/simulator.yaml`). The live twin applies the Line 1 bundles to them (ADR 0033:35).
- **What differs.**
  - Seeds: offsets 1000 and 2000.
  - Buffer capacities, set in their own line files.
  - Load bands: Line 2 medium–high, Line 3 low–medium (`config/plant.yaml:16,19`). Both are within Line 1's training bands (low, medium, high: `config/scenarios/default.yaml`), so this is **not** the E4 shift.
- **Evidence on Lines 2 and 3.** There is no test set and no experiment. The only evidence is the hand-written note of one 600 s fault-free replay of the whole plant (claims U7). At the combined rule's clean false-alarm rate (`combined.md`), 600 s is too short to show anything.
- **Wording.** Give no performance figure for Lines 2 or 3. Describe them as a display and scaling demonstration.
