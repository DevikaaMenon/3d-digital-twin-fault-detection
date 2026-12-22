# Claim audit of `chapter/report.docx`

Every number and factual claim in the report, checked against the code, configs and
`experiments/results/`. Where they disagree, the repository wins.

- **Source report:** `chapter/report.docx`, a copy of `Downloads/LineTwin-Minor-Project-Report.docx` (saved 2026-12-22).
- **Locations:** the report has no line numbers, so claims are located by section, table or figure.
- **Commands:** run from the repo root. Reproducing the results needs the teammate's `mlruns/` and `data/` (see `docs/chapter.md`). Report regeneration is fast; retraining is not needed for any row here.
- **Status:**
  - VERIFIED: supported by a script-generated result or a config.
  - MISMATCH: the repository says something different.
  - UNSUPPORTED: no script output or config supports it; only a hand-written note, or nothing.

Supporting evidence that is only a hand-written log (`docs/PROGRESS.md`, ADR text) is marked as such.

## Summary

65 claims checked. Most are VERIFIED. The problems are 8 mismatches (M1–M8) and 9 unsupported claims (U1–U9); several rows share an ID (M2 appears four times).

The MISMATCH and UNSUPPORTED rows are numbered M1–M8 and U1–U9 so `risks.md` and the plan can refer to them.

## Abstract

| # | Claim (report wording, shortened) | Evidence | Reproduce | Status |
|---|---|---|---|---|
| 1 | Plant of three lines with four machines each; five sensors once per second | `config/plant.yaml:11-19`, `config/line.yaml`; Reading contract `common/twin_common` (schema v2) | read the configs | VERIFIED |
| 2 | Five models (RF, XGBoost, LSTM, GRU, Transformer) predict 10 s and 30 s ahead from a 30 s window | `experiments/results/E1_clean.md:16` (window, horizons) | `uv run poe report-e1` | VERIFIED |
| 3 | "five **pre-registered** experiments (E1 to E5)" | git and MLflow timing, see `risks.md` risk 4 and `chapter/data/prereg.json` | `uv run python chapter/scripts/prereg.py` | **U1 UNSUPPORTED** for E1 and E2–E4; supported for E5 |
| 4 | "two public datasets" | `experiments/results/real_data.md` | `uv run poe report-real` | VERIFIED (but see #37) |
| 5 | Every model detected all 26 gradual-fault test episodes | `E1_clean.md:19`, `:45-55` (+30 s table, miss rate 0.000 for every model) | `uv run poe report-e1` | VERIFIED |
| 6 | At +30 s the GRU warned on average 61 s before the simulator's threshold WARNING, with no false alarms | `E1_clean.md:54` (gru: 61 ± 1 [47, 79]; false alarms 0.00) | `uv run poe report-e1` | VERIFIED |
| 7 | "With 20 % noise, 20 % missing values or faulty sensors the learned models still kept a lead of 53 to 67 s" | `robustness.md:23-110`. **53–67 s is the gain over the threshold rule** (Δ rel_lead vs threshold). The lead before the simulator's WARNING itself is 45–64 s. | `uv run poe report-robustness` | **M1 MISMATCH** (wording: say "53 to 67 s more than the threshold rule") |
| 8 | Expected calibration error stayed between 0.001 and 0.021 | `robustness.md` noise_20/mcar_20/sf_all calibration tables (learned models 0.0008–0.0026; RF under noise 0.0213) | `uv run poe report-robustness` | VERIFIED |
| 9 | Under a load shift the models still warned, but conformal coverage fell below its 90 % target | `robustness.md:113-140` (e4_high: miss 0.000; Mondrian FAULT coverage 0.777–0.887) | `uv run poe report-robustness` | VERIFIED |
| 10 | A never-seen fault was missed in 25 % to 88 % of episodes by the supervised models | `e5_explain.md:25-29` (XGBoost 0.250 … Transformer 0.883) | `python -m twin_ml.experiments.report_e5` | VERIFIED |
| 11 | The autoencoder caught every episode at about 0.6 false alarms per hour | `e5_explain.md:36` (E5 miss 0.000; clean FA/h 0.57) | as #10 | VERIFIED |
| 12 | Azure PdM: an LSTM detected 95.4 % of 108 failures about 41 h ahead | `real_data.md:187` (0.954, 103/108, 41.2 h) | `uv run poe report-real` | VERIFIED (numbers); see #37 for "real" |
| 13 | On MetroPT-3 no method did better than chance | `docs/adr/0027-real-data-protocol.md:132` (results section of the ADR, hand-written from `real_data.md:99-110`) | `uv run poe report-real` | VERIFIED |

## Chapter 1

| # | Claim | Evidence | Reproduce | Status |
|---|---|---|---|---|
| 14 | §1.1 Each line: CNV-01, CNC-01, INSP-01, CNV-02 connected by buffers; twelve machines in the plant | `config/line.yaml`, `config/plant.yaml` | read configs | VERIFIED |
| 15 | §1.1 "tested on two public datasets **of real machines**, MetroPT-3 [11] and Azure PdM [12]" | `real_data.md:58` ("public benchmark, likely synthetic"); `config/datasets/azure_pdm.yaml` (`origin: public benchmark, likely synthetic`); ADR 0027:12, :113 | – | **M2 MISMATCH**: Azure PdM is synthetic (see `risks.md` risk 1). Also [11] is not the MetroPT-3 paper (`refcheck.md`). |
| 16 | §1.2 A stoppage "spreads outside the plant as late shipments and stock shortages for supply chain partners" | no citation, nothing measured; ERP, inventory and multi-site out of scope (§1.4) | – | **U2 UNSUPPORTED** (see `risks.md` risk 7) |
| 17 | §1.2 Monitoring on most lines is still reactive | no citation | – | **U3 UNSUPPORTED** (needs a source) |
| 18 | §1.5 "the experiments were pre-registered … written into configuration files before the test data was looked at" | E1: config entered git after the runs, and the sequence-model schedule was changed after the E1 test results had been seen (ADR 0020:77). E2–E4: primary runs ran at a commit without the protocol. E5 and real data: protocol committed before the runs. | `uv run python chapter/scripts/prereg.py` | **U1** (as #3) |
| 19 | §1.5 "All reported numbers were produced by scripts from these runs" | see M3 (training times), U4 (test counts), U5 (TC13), U6 (fps), U7 (600 s replay) | – | **M3 MISMATCH** for several numbers |
| 20 | §1.5 Minimal mode checked automatically on every change | CI workflow and `tests/` minimal-mode tests | `uv run poe test` | VERIFIED (not re-checked in CI history) |

## Chapters 2 to 6 (design facts)

| # | Claim | Evidence | Reproduce | Status |
|---|---|---|---|---|
| 21 | §2.4 / Table 2.4 Developed and measured on an Intel Core Ultra 5 125H, 16 GB | `docs/PROGRESS.md:1118` (hand-written) | – | VERIFIED (hand-written log only) |
| 22 | §2.4 All models trained on a laptop CPU | ADR 0020; `config/models/*.yaml` (no GPU settings) | – | VERIFIED |
| 23 | Table 3.3 Prediction within 100 ms per machine per tick; 1.91 ms p95 for the GRU | `live_inference.md:17`, `:24` | `uv run poe live-latency` | VERIFIED |
| 24 | §3.6 No magic constants: settings in YAML | `config/` | – | VERIFIED (design rule; not audited line by line) |
| 25 | §5.2.1 STARVED after 15 s without a part, BLOCKED after 15 s with a full buffer | `config/simulator.yaml:130-131` | – | VERIFIED |
| 26 | §5.2.1 Limits inspired by ISO 10816 and IEC 60034-1 / IEC 60947-4-1 | `config/simulator.yaml:25-26`, `:50` (comments) | – | VERIFIED (but none of these standards is in the bibliography: `refcheck.md`) |
| 27 | §5.2.1 Each limit varied by ±10 % per run | `config/scenarios/default.yaml:10` (`threshold_perturbation_pct: 10`) | – | VERIFIED |
| 28 | §5.2.2 Five fault types; lubrication loss held out | `E1_clean.md:13` (held-out row); `config/models/dataset.yaml` | – | VERIFIED |
| 29 | §5.2.4 / Table 5.3 RF 200 trees depth 18; XGBoost 600 trees depth 6 lr 0.08; LSTM/GRU 2 layers 64 units dropout 0.1, 22 epochs; Transformer 2 layers 4 heads size 64 | `config/models/rf.yaml:5-6`, `xgb.yaml:5-7`, `gru.yaml:6-11`, `lstm.yaml:6-11`, `transformer.yaml:6-13` | – | VERIFIED (`rf.yaml:10` has a second block with 150 trees; check which one E1 used before quoting) |
| 30 | §5.2.4 Conformal sets with a 90 % coverage target | `config/models/robustness.yaml:34` (`alpha: 0.1`) | – | VERIFIED |
| 31 | §6.1.5 Alarm after k = 3 consecutive predictions (3 s) | `config/models/eval.yaml:12` (`sustain_s: 3`); `backend/twin_backend/inference/alarms.py` | – | VERIFIED |
| 32 | §6.2.1 Parts arrive every 6.5 s; the CNC has a 6 s cycle | `config/scenarios/default.yaml:11`; `config/simulator.yaml:48` (CNC block) | – | VERIFIED |
| 33 | §6.2.4 Deployed bundles: GRU (main), XGBoost and the autoencoder | `config/models/deploy.yaml`; `config/inference.yaml:15` | – | VERIFIED |

## Chapter 7 (testing and results)

| # | Claim | Evidence | Reproduce | Status |
|---|---|---|---|---|
| 34 | §7.1 1,022 backend tests passed (5 skipped), 309 frontend tests passed | `docs/PROGRESS.md:86` (hand-written, 2026-12-09, Docker up). No saved test log. On branch `chapter-features` (2026-12-22, Docker down) the suite gave 993 passed, 59 skipped, and 315 frontend tests. | `uv run poe test`; `npm --prefix frontend test` | **U4 UNSUPPORTED** (counts depend on branch and environment; re-run and save the log, or do not give exact counts) |
| 35 | §7.2 200 one-hour runs, seed 42, split 140/30/30 by run | `E1_clean.md:12-14` | `uv run poe report-e1` | VERIFIED |
| 36 | §7.2.1 / Table 7.3 every row (threshold −5, persistence −2, RF 52, XGB 58, LSTM 53, GRU 61, Transformer 56; FA/h 0.00, Transformer 0.01) | `E1_clean.md:47-55` | `uv run poe report-e1` | VERIFIED. The table omits the CIs and seed spread that the file has (see `risks.md` risk 5) |
| 37 | §7.2.4 and Ch. 8 call Azure PdM "real data"; "on real data the methods worked well on Azure PdM" | `real_data.md:58`, `:62` (measured signs of synthetic origin); Kaggle dataset description (see `risks.md` risk 1) | – | **M2 MISMATCH** |
| 38 | §7.2.1 Training times: XGBoost 19 s, RF 123 s, LSTM 228 s, GRU 328 s, Transformer 674 s | `E1_clean.md:197-205` and `:212-216`: XGBoost 18.9 s, RF 123.1 s, **LSTM 478 s, GRU 720 s, Transformer 1669 s** | `uv run poe report-e1` | **M4 MISMATCH** (the three sequence-model times) |
| 39 | §7.2.2 Every learned model kept a lead of 53 to 67 s over the threshold rule (noise, missing values, sensor faults) | `robustness.md` Δ rel_lead vs threshold: noise_20 +54…+66, mcar_20 +54…+67, sf_all +53…+61 | `uv run poe report-robustness` | VERIFIED |
| 40 | §7.2.2 ECE between 0.001 and 0.003, and 0.021 for RF under noise | same tables (0.0008–0.0026; RF noise 0.0213) | as #39 | VERIFIED |
| 41 | §7.2.2 Per-class conformal sets covered FAULT 81 % to 93 % of the time | Mondrian FAULT coverage of learned models: 0.811–0.927, **except RF under noise_20: 1.000** | as #39 | **M5 MISMATCH** (range excludes one model; RF's 1.000 comes with large sets) |
| 42 | §7.2.2 E4: no missed episode; FAULT coverage 78 % to 89 % | `robustness.md:117-125`, `:129-137` (0.777–0.887) | as #39 | VERIFIED |
| 43 | §7.2.3 / Table 7.4 E5 miss rates: threshold 0.042, RF 0.547, XGB 0.250, LSTM 0.706, GRU 0.528, Transformer 0.883, autoencoder 0.000, Isolation Forest 0.992 | `e5_explain.md:24-36` | as #10 | VERIFIED. The table omits the CIs (e.g. threshold 0.042 [0.010, 0.075]) |
| 44 | §7.2.3 Autoencoder: mean lead 656 s, about 0.57 false alarms per hour | `e5_explain.md:36` (656 [617, 693]; clean FA/h 0.57 [0.31, 0.89]) | as #10 | VERIFIED. 656 s is measured against the simulator's WARNING (`risks.md` risk 2) |
| 45 | §7.2.3 "For this reason the live alarm combines the supervised model with the autoencoder" | `config/inference.yaml:15`; `backend/twin_backend/inference/alarms.py`; ADR 0030 | – | VERIFIED. The report gives no result for this combination; Phase 9 has one (`e5_explain.md:45`, "GRU OR Autoencoder") and `chapter/combined.md` covers E1–E5 |
| 46 | §7.2.3 The (aug) variants "did not catch the unseen fault any better" | `e5_explain.md:30-34`: RF(aug), XGB(aug) and LSTM(aug) are worse; GRU(aug) 0.514 vs 0.528 and Transformer(aug) 0.864 vs 0.883 are slightly lower, with overlapping CIs | as #10 | VERIFIED with a qualifier: say "no clear improvement", not "no better" |
| 47 | §7.2.4 Azure: 95.4 % of 108 failure events, 41.2 h ahead, 0.059 false alarms per day | `real_data.md:187` (108 evaluable of 114 test events; FA/day 0.0585) | as #12 | VERIFIED (say "108 evaluable failure events") |
| 48 | §7.2.4 MetroPT-3 has only four recorded failures | `real_data.md:42-45`; UCI page lists four "Air leak" reports | – | VERIFIED |
| 49 | §7.2.4 "this limit is stated on the dashboard" | frontend model-card text | `npm --prefix frontend test` | VERIFIED (not re-checked visually) |
| 50 | Table 7.5 GRU 1.20 / 1.91 ms, XGBoost 1.53 / 3.13 ms, budget 100 ms | `live_inference.md:17`, `:45`, `:24` | `uv run poe live-latency` | VERIFIED |
| 51 | §7.2.5 "In a real-time demo run the predicted WARNING appeared 57 s before the machine's own WARNING" | `experiments/results/demo_scenarios/demo_c_known_fault.json:7` (one run) | `tests/test_phase11_demo.py` (opt-in) | VERIFIED. Single run; say so |
| 52 | §7.2.5 "in a 600 s fault-free replay of the three-line plant there were no false alarms" | `docs/PROGRESS.md:97` (hand-written); no result file | – | **U7 UNSUPPORTED** by a saved result. At the combined rule's clean false-alarm rate (`combined.md`), 600 s × 12 machines is too short to show anything |
| 53 | §7.2.5 Overview page rose from 8–26 fps to about 50 | `docs/PROGRESS.md:62`, ADR 0033:68 (manual measurement, one laptop) | – | **U6 UNSUPPORTED** by a saved result (hand measurement) |
| 54 | Table 7.2 TC13: "WARNING 0.79; vibration, spindle bearing" | no saved output found | – | **U5 UNSUPPORTED** |
| 55 | Tables 7.1, 7.2 (TC01–TC12, TC14, TC15) "All of them passed" | test files in `tests/`, `frontend/src/**.test.tsx`, Playwright e2e | `uv run poe test` | VERIFIED for the unit and integration tests run on 2026-12-22. TC11, TC12 and TC15 are manual or opt-in, with no saved output: treat as U4 |

## Chapter 8 (conclusion)

| # | Claim | Evidence | Status |
|---|---|---|---|
| 56 | "Under moderate noise, missing values and sensor faults the warnings stayed early and the confidence stayed well calibrated" | #39, #40; FAULT coverage 0.811–0.927 includes values below the 0.90 target (#41) | **M6 MISMATCH** (partly): calibration (ECE) held, but per-class coverage fell below target for some models |
| 57 | "On real data the methods worked well on Azure PdM" | #37 | **M2** |
| 58 | "All objectives … were met: … a rigorous test of reliability" | judgement; see `risks.md` risks 2, 4 and 5 | **U8 UNSUPPORTED** as worded ("rigorous") |
| 59 | Main limits: models trained on simulated data; Lines 2 and 3 reuse Line 1's models; OPC UA serves only Line 1 | `config/plant.yaml:6-19`; ADR 0033:35; Table 7.1 TC08 | VERIFIED |
| 60 | Ch. 9: lead time drops "when the simulation runs faster than real time" (implied) | `docs/PROGRESS.md` demo notes (hand-written) | VERIFIED (hand-written only) |

## Literature claims that rest on our citations

Checked in `refcheck.md`.

| # | Claim | Status |
|---|---|---|
| 61 | §1.2 "ML models … are usually evaluated on clean data [4]" | **M7 MISMATCH** (likely): see `refcheck.md` [4]. Check the page in the survey that says this |
| 62 | §2.1 Research gap: surveys [2], [4] "note that most predictive maintenance studies report accuracy on clean data and rarely check whether the confidence stays correct when the data is noisy, incomplete or comes from new conditions [8], [10]" | **M8 MISMATCH** (likely): [8] and [10] are not about predictive maintenance. Check the exact sentences in [2] and [4] |
| 63 | §2.1 Table 2.1 row 3: Thelen et al. part 1 covers "uncertainty-aware twinning" | **U9 UNSUPPORTED**: not checked (the publisher page needs a login); see `refcheck.md` [3] |
| 64 | §1.1 MetroPT-3 cited as [11] | **M2**: [11] describes a different MetroPT data set (2022, with GPS) |
| 65 | §2.1 the report says ten papers were studied, but the bibliography has 20 entries | consistent (10 surveyed in Table 2.1 + 10 method references) | VERIFIED |
