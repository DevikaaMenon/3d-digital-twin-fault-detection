# Writing plan

Planning notes for the authors, not chapter text. Every bullet is evidence (a number, a file, a caution), so nothing here is meant to be pasted. Numbers are from saved results. Regenerate tables and figures with `uv run python chapter/scripts/results.py`. IDs M1–M8 and U1–U9 refer to `chapter/claims.md`; risks 1–8 refer to `chapter/risks.md`.

Labels to carry into the chapter wherever a result is used:
- **POST-HOC:** the combined alarm (feature 1).
- **SIMULATION UNDER ASSUMPTIONS:** the downstream impact (feature 2).
- **SYNTHETIC:** Azure PdM.
- **Lead:** always "before the simulator's WARNING" (risk 2).

## Word budget

| Section | Target | Notes |
|---|---|---|
| Abstract | 150 | 100–150 words, third person, no citations |
| 1 Introduction | 1,500 | |
| 2 Literature survey and research gap | 2,200 | |
| 3 Methodology | 2,200 | |
| 4 Implementation, testing and results | 2,000 | most tables and figures sit here |
| 5 Discussion and conclusion | 1,400 | |
| 6 Future work | 500 | |
| Key terms and definitions | 300 | at least 7 terms, placed after the references |
| References | about 1,200 | APA 7 |
| **Total** | **11,450** | body without abstract, key terms and references: 9,800 |

- **Minimum length.** The minimum is 10,000 words. Whether references and key terms count toward it is MISSING: check the IGI author guidelines. If they do not count, the body is about 200 words short of the minimum.
- **Page target.** About 25 pages.

## Abstract (150)

Evidence to choose from (pick 2–3 numbers at most):
- **E1 lead.** E1 clean, +30 s horizon, GRU: 61.2 s [47.0, 78.5] before the simulator's WARNING; threshold rule −5.1 s [−17.4, 8.7]. Source: `table_e1_early_warning.csv`. Fix M1: the report's "53 to 67 s" needs the reference point stated.
- **E5 unseen fault.** E5 miss rates:
  - GRU 0.53 [0.45, 0.62];
  - threshold rule 0.04 [0.01, 0.08];
  - autoencoder 0.00 (120 episodes; exact 95 % upper bound 0.030, `chapter/scripts/missbound.py`).
  - Source: `table_e5_unseen_fault.csv`.
- **Impact simulation.** Base-case benefit over no early warning, clean alarms: threshold 63.9 [37.1, 93.3], GRU 62.5 [35.0, 92.4], combined 21.9 [1.0, 46.1] parts/h. Source: `table_impact_benefit.csv`. Must carry the "simulation under assumptions" label.
- **Words to avoid without support:** "real", "rigorous", "pre-registered" (U1, U8, risk 4), and any supply chain outcome (risk 7).

## 1 Introduction (1,500)

Facts:
- **Plant studied.** One simulated line: infeed conveyor → CNC → inspection → outfeed conveyor (`config/line.yaml`). Five sensors per machine: speed, temp, vib, load, current.
- **What the alarm does.** Warning horizon +30 s (`config/inference.yaml:21`). Alarm after 3 s of sustained prediction (`config/models/eval.yaml:12`).
- **Scope of the supply chain link** (risk 7):
  - only lost output, starved time and blocked time on one line;
  - no shipments, orders or inventory;
  - see `chapter/impact-design.md` section 1.
- **Contributions.** Each must map to a result file:
  - E1–E5 (`experiments/results/`);
  - the combined alarm (post-hoc);
  - the impact simulation;
  - live latency.
- **Unsupported phrasing to replace.** "Reactive monitoring" (U3) and "supply chains spread" (U2) need citations or must go.

Industry and survey statistics needed (MISSING; no figures supplied, find and cite yourselves):
1. Cost or frequency of unplanned downtime in discrete manufacturing (per hour or per year).
2. Share of supply chain disruptions that start with supplier production or equipment failure.
3. Adoption rate of predictive maintenance or condition monitoring in manufacturing.
4. Adoption rate or market evidence for digital twins in manufacturing or supply chains.
5. Evidence that early warning lead time (minutes to hours) changes the response options open to a plant.
6. Any evidence on false-alarm fatigue or alarm burden for operators (for the false alarm trade-off).

Sources for these must be peer-reviewed or come from a named survey with a stated method. Record the year and sample size for each.

## 2 Literature survey and research gap (2,200)

Facts and checks:
- **The report's 20 references all exist** (`chapter/refcheck.md`). Problems to fix before use:
  - [11] cites the wrong MetroPT paper (M2). The UCI page cites DOI 10.24432/C5VW3R and Davari et al. 2021 (DSAA).
  - [12] is incomplete.
  - Pages are missing for [4], [7], [13], [15], [16], [17], [18], [19].
  - IEEE → APA 7 conversion is needed. Author lists in full for [1] (13), [3] (10), [9] (14), [10] (23), [16] (10).
- **Methods used but not cited** (`refcheck.md`):
  - ISO 10816, IEC 60034-1, IEC 60947-4-1;
  - LAC and Mondrian conformal prediction;
  - PSI;
  - isotonic regression;
  - the model families (RF, XGBoost, LSTM, GRU, Transformer, isolation forest, autoencoder);
  - the MetroPT-3 dataset;
  - the Azure PdM dataset page.
- **Claims to check by hand against the papers:**
  - [2] and [4] for the research gap (M8);
  - [4] "clean data" (M7);
  - [3] for uncertainty;
  - Thelen part 1 (U9).
- **Gap, as supported by our evidence.** Evaluation under:
  - noise, missing data and sensor faults (E2, E3);
  - load shift (E4);
  - an unseen fault (E5);
  - with calibrated, conformal outputs and real-time latency.
  - Phrase it only as strongly as the checked citations allow.

Tables: none required. An optional comparison table of prior work is yours to build from the papers.

## 3 Methodology (2,200)

Facts (all VERIFIED in `claims.md` rows 21–33 unless marked):
- **Simulator.**
  - physics substep at most 1 s (`config/simulator.yaml:136`); test windows every 1 s (`config/models/dataset.yaml:14`);
  - limits varied ±10 % per run (`config/scenarios/default.yaml:10`);
  - parts every 6.5 s, CNC cycle 6 s;
  - STARVED/BLOCKED after 15 s (`config/simulator.yaml:130-131`).
- **Faults.** Five types; lubrication loss held out for E5.
- **Labels.** Labels are the simulator's own states, so lead is measured against its WARNING (risk 2: partly circular, but the model-vs-threshold comparison is fair).
- **Models** (`config/models/*.yaml`):
  - RF: 200 trees, depth 18;
  - XGBoost: 600 trees, depth 6, lr 0.08;
  - LSTM/GRU: 2 × 64, dropout 0.1, 22 epochs;
  - Transformer: 2 layers, 4 heads, size 64;
  - unsupervised: isolation forest, autoencoder (p99.9 threshold).
- **Uncertainty.** Calibration (ECE), conformal sets with a 90 % target (`robustness.yaml:34`), Mondrian per class.
- **Experiments:**
  - Split by run, 70/15/15, split seed 2026 (`config/models/dataset.yaml:16-18`).
  - E1 clean: 30 test runs, 26 fault episodes.
  - E2 noise and E3 missing data / sensor faults: the same 30 runs and 26 episodes, with corruption added.
  - E4 load shift: high load, 62 episodes.
  - E5 unseen fault: 120 episodes, 100 runs.
  - Seeds 0, 1, 2. 95 % CIs by bootstrap over runs.
- **Real data.**
  - Azure PdM is a SYNTHETIC public benchmark (risk 1; Kaggle and Microsoft both call it synthetic or simulated). Version, date and checksum of our copy: MISSING.
  - MetroPT-3 is a metro train air compressor with 4 failures (risk 6).
- **Pre-specification** (risk 4): E5 and real data were specified before running; E1–E4 were not. Use "pre-specified" and only for E5 and real data.
- **Combined alarm.** GRU OR autoencoder, the live rule; POST-HOC (`config/chapter/combined.yaml`).
- **Impact simulation.**
  - Design committed at `227f468` before the run.
  - Assumptions A1–A6 all ASSUMED (`chapter/impact-assumptions.yaml`).
  - One action: planned maintenance.
  - 30 E1 test runs, 1000-resample bootstrap.
  - Decision rule in `chapter/impact-design.md` section 4.
- **Hardware.** Intel Core Ultra 5 125H, 16 GB, CPU only (hand-written log only, row 21).
- **Training times.** Use the values in the results, not the report (M4): LSTM 478 s, GRU 720 s, Transformer 1669 s.

Tables:
- Assumptions of the impact simulation: build from `chapter/impact-assumptions.yaml` (yours to typeset).

Figures: the experiment design diagram (see "Diagrams to draw" below).

## 4 Implementation, testing and results (2,000)

Facts:
- **E1 clean** (`table_e1_early_warning.csv`, Figure `fig_e1_lead.tif`):
  - every model has miss rate 0.00 on 26 episodes (exact upper bound 0.132);
  - lead before the simulator's WARNING: RF 51.9, XGBoost 58.3, LSTM 53.3, GRU 61.2, Transformer 55.5 s; threshold rule −5.1 s; persistence −2 s;
  - false alarms/h: 0 for all except the Transformer (0.007).
- **E2–E4** (`table_e2_e4_robustness.csv`, Figure `fig_e2_e4_robustness.tif`):
  - GRU lead 60.2 (noise 20 %), 60.9 (missing 20 %), 52.9 (sensor faults), 44.8 s (high load);
  - E4 high load: XGBoost lead drops to 10.0 s and RF to 20.2 s;
  - sensor faults: every model and the threshold misses 0.038 (1 of 26 episodes);
  - GRU FAULT coverage (Mondrian) 0.87, 0.91, 0.84, 0.82 against the 0.90 target;
  - ECE ≤ 0.03 for every model and condition.
  - Fix M5 (the "81–93 %" range omits RF 1.000 under noise) and M6 ("well calibrated" does not cover coverage).
- **E5 unseen fault** (`table_e5_unseen_fault.csv`, Figure `fig_e5_miss.tif`):
  - miss rates: threshold 0.04, XGBoost 0.25, GRU 0.53, RF 0.55, LSTM 0.71, Transformer 0.88, isolation forest 0.99, autoencoder 0.00;
  - autoencoder false alarms 0.57/h vs 0.00 for GRU (risk 3: the threshold rule beats every supervised model here).
- **Combined alarm, POST-HOC** (`table_combined_alarm.csv`, Figure `fig_combined_alarm.tif`):
  - combined miss rate 0.00 on E1–E5;
  - false alarms/h rise to the autoencoder's level (about 0.4–1.1).
  - GRU E5 lead: report the aggregation used (pooled 65.1 vs mean of per-seed 32 s; `chapter/combined.md`).
- **Real data:**
  - Azure, SYNTHETIC (`table_real_azure.csv`): LSTM detection 0.95 [0.91, 0.99]; threshold 0.28; autoencoder 0.00.
  - MetroPT-3 (`table_real_metropt3.csv`): autoencoder warned 3, 1, 3 of 4 failures across seeds; threshold 2 of 4; isolation forest 0 of 4. Four events, so no CIs; do not generalise.
- **Live latency** (`table_live_latency.csv`): GRU p50 1.20 ms, p95 1.91 ms; XGBoost p95 3.13 ms; budget 100 ms.
- **Impact simulation, SIMULATION UNDER ASSUMPTIONS** (`table_impact_benefit.csv`, `table_impact_lost_starved_blocked.csv`, Figure `fig_impact_sensitivity.tif`, `chapter/impact.md`):
  - base lost parts/h: none 104.2 [68.9, 143.5], threshold 40.3, GRU 41.7, combined 82.3;
  - benefit and decision per value in `impact.md` section 3a; no-benefit and harm cases in section 4;
  - harm for all three policies when planned maintenance takes 1200 s; for the combined alarm from 600 s, with false-alarm cost 50 parts, with zero repair wait, and with a 150 s repair;
  - no clear benefit for any policy once preparation takes ≥ 300 s.
- **Not to use:**
  - the report's test counts 1,022/309 (U4, hand-written only);
  - TC13 0.79 (U5);
  - fps (U6);
  - 600 s replay (U7).

Tables: E1, E2–E4 (shortened to the GRU, XGBoost and threshold if space is short), E5, combined, real data, latency, impact base case.

Figures: the five `.tif` files in `chapter/results/`. Each needs a number, a caption and a callout in the text.

## 5 Discussion and conclusion (1,400)

Evidence for the points to weigh:
- **Supervised models vs the threshold rule.** The models warn about a minute earlier on known faults (E1–E4) but miss an unseen fault far more often (E5).
- **Combined alarm.** No misses on E1–E5, paid for in false alarms. POST-HOC, so treat it as a hypothesis for future testing.
- **Impact.** The benefit depends on the assumptions. Preparation time, maintenance duration and false-alarm cost each flip the sign (`impact.md` section 4). All values are ASSUMED; sources MISSING.
- **Coverage.** Mondrian FAULT coverage under shift falls below the 90 % target (E4 GRU 0.82).
- **Threats to validity.** Risks 1–8:
  - synthetic and simulated data;
  - circular labels;
  - partial pre-specification;
  - 4 MetroPT-3 failures;
  - one simulated line;
  - lines 2 and 3 not evaluated (risk 8).
- **Hand-written claims.** Fix M3: "all numbers by scripts" is not true for the hand-written log claims.

## 6 Future work (500)

Evidence of what is not done:
- **Partly done.** Lines 2 and 3 exist in config (`config/line2.yaml`, `line3.yaml`) but have no evaluation (risk 8).
- **Not tested on real equipment.** No real plant data with a lead-time ground truth.
- **Untested actions.** Load reduction and STOP are in the simulator but not modelled in the impact study (`impact-design.md` section 1).
- **Combined alarm.** Needs a pre-specified test on new data.
- **Impact assumptions.** Each needs a sourced value.

## Key terms (300; at least 7)

Candidates: digital twin; early warning lead time; predictive maintenance; conformal prediction; calibration (ECE); distribution shift; anomaly detection (autoencoder); downtime (starved / blocked); false alarm rate. Definitions are yours to write and cite.

## Diagrams to draw (by the authors; not generated here)

1. **System architecture.** Must show:
   - the simulator (three-line plant; line 1 used in experiments);
   - data sources: file replay (the default, `config/sources.yaml:3`), mock, MQTT, OPC UA;
   - ingest validation and quarantine;
   - the inference service with the deployed bundles (GRU main, XGBoost, autoencoder) from the MLflow registry;
   - alarm logic (sustained 3 s; combined rule);
   - backend API;
   - the 3D dashboard and its impact view;
   - the 100 ms per-tick budget.
2. **Data flow.** Must show:
   - the five sensors per machine;
   - 1 s sampling;
   - window/buffer (600 rows per machine);
   - features;
   - the model output (class probabilities, +30 s);
   - calibration and conformal set;
   - alarm decision;
   - explanation;
   - the dashboard;
   - where labels come from (the simulator's states, risk 2).
3. **Experiment design.** Must show:
   - training/validation/test split by run (70/15/15);
   - seeds 0–2;
   - E1–E5 conditions with episode counts (26, E2/E3 on the same runs, 62, 120);
   - held-out lubrication loss;
   - real data branch (Azure SYNTHETIC, MetroPT-3);
   - which parts were pre-specified (E5, real data) and which are post-hoc (combined alarm);
   - the impact simulation fed by alarm times.
4. **Optional: impact simulation flow.** Must show:
   - alarm time → preparation (A2) → planned maintenance (A3), or trip → wait (A4a) → repair (A4b);
   - the re-arm rule (A6);
   - lost / starved / blocked outputs;
   - every assumption labelled ASSUMED.

Screenshots of the dashboard must be taken by you. Remove any names or the college from them for double-anonymised review.

## Before submission

- **Anonymity.** Strip author names, USNs, the college, the guide names, GitHub user names and repo URLs from the manuscript (double-anonymised review). `chapter/report.docx` contains all of these.
- **AI disclosure.** Write the statement from `chapter/ai-use-log.md`; it goes above the references.
- **Figures.** Each figure also goes in as a separate `.tif`. The five data graphs are already 300 dpi; the diagrams you draw need the same.
