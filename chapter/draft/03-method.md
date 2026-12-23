# METHODOLOGY

This section describes the digital twin and its prediction layer, the simulated production line, the prediction task and models, the alarm logic and metrics, the five experiments, the external datasets and the simulation of downstream impact.

## System Overview

The digital twin follows a layered, event-driven architecture ({f:arch}). Machine data enters through interchangeable source adapters: replay of recorded files, a mock server, an MQTT broker and an OPC UA server. Every adapter delivers readings to a common ingestion pipeline that normalises field names and units, validates the schema and the value ranges, removes duplicate readings and restores the order of late ones. Readings that fail validation are quarantined with the reason, and readings with some missing values are kept and marked as suspect. The cleaned readings are published on an internal event bus. Its consumers are an append-only event store, which makes it possible to replay the line at any past moment; a twin engine, which maintains the state of each machine and traces the root cause of starved and blocked machines; an inference service, which runs the prediction models; and a gateway that feeds a three-dimensional dashboard ({f:dash}).

{{figure:arch}}

The inference service keeps a buffer of recent readings for each machine. Every second, it forms a 30-second window per machine, passes it to worker processes that run the deployed models, and publishes the predicted health class, the calibrated probabilities, the conformal prediction set, an anomaly score and an explanation. Running the models in separate processes keeps the ingestion path free of model latency. The data flow from sensor readings to alarms is shown in {f:flow}.

{{figure:flow}}

{{figure:dash}}

## Simulated Production Line

The production line consists of four machines in series: an infeed conveyor, a CNC machining station, an inspection station and an outfeed conveyor, linked by buffers. Parts arrive at the line every 6.5 seconds on average, and the CNC station, with a cycle of 6 seconds, is the slowest machine, so that buffers fill and empty during normal operation. Each machine reports five sensors: speed, temperature, vibration, load and motor current. The full plant in the twin contains three such lines; all experiments in this chapter use the first line.

Each machine is driven by a state machine. A running machine becomes STARVED when no part has arrived for 15 seconds and BLOCKED when its output buffer has been full for 15 seconds. It enters WARNING when a monitored sensor crosses its warning limit and FAULT when it crosses its fault limit, at which point the machine trips and requires repair. The limits were set by the authors for each machine kind, and every limit is perturbed by up to ±10 % in each simulated run, so that a model cannot learn a single fixed value.

The simulator injects five gradual fault types: bearing wear, overheating, spindle imbalance, belt jam and lubrication loss. Each fault degrades a component of the machine over time through simple physical models of wear and heating, so that the sensor signals drift slowly before the warning and fault limits are crossed. Four fault types are used for training. Lubrication loss is held out entirely and is used only to test the response to an unseen fault type.

The main dataset consists of 200 simulated runs of one hour each, sampled once per second. The runs are split by run into training, validation and test sets of 140, 30 and 30 runs, with a fixed split seed, so that windows from the same run never appear in more than one set.

## Prediction Task and Models

For each machine and each second t, a model receives the window of the last 30 seconds of sensor values and predicts the health class of the machine at t + 30 seconds: NORMAL, WARNING or FAULT. A secondary horizon of 10 seconds was also trained but is not reported here. The labels are derived from the simulator's machine states; states other than WARNING and FAULT, such as RUNNING, STARVED or BLOCKED, are mapped to NORMAL. The models receive only the five sensor values, a derived vibration value normalised by speed, missing-value masks and the machine kind. The machine state and all label columns are excluded from the inputs, and an automated test confirms that they cannot leak into them. Missing values are forward-filled within a series, and every input channel is normalised with means and standard deviations from the training data.

Seven predictors are compared ({t:models}). Two are baselines. The persistence baseline predicts that the current health class will continue. The threshold rule applies the nominal, unperturbed warning and fault limits of each machine kind to the last observed vibration, temperature and current, and represents the conventional practice of fixed alarm limits. The five learned models are two tree ensembles, which receive 50 summary features of each window (per channel the mean, standard deviation, minimum, maximum, least-squares slope, last value and change over the window, plus missing fractions and the machine kind), and three sequence models, which receive the raw window of 30 time steps. Normal windows far from any fault were subsampled for training and reweighted so that the original class proportions were preserved, and class weights were applied to compensate for the rarity of warning and fault windows. Each learned model was trained with three random seeds (0, 1 and 2); the baselines are deterministic.

{{table:models}}

Two unsupervised anomaly detectors were trained on normal windows only: an Isolation Forest (Liu et al., 2008) on the summary features and an autoencoder (Sakurada & Yairi, 2014) on the raw windows. Each raises an alarm when its anomaly score exceeds the 99.9th percentile of the scores on normal validation windows.

## Calibration and Conformal Prediction

The probabilities of the neural models were calibrated by temperature scaling (Guo et al., 2017), and those of the tree models by isotonic regression (Zadrozny & Elkan, 2002) or Platt scaling, chosen per model by cross-validated log-loss on the validation runs. Calibration quality is measured by the expected calibration error (ECE) with 15 bins. Conformal prediction sets were formed with three scores, LAC (Sadinle et al., 2019), APS (Romano et al., 2020) and a Mondrian, class-conditional variant of LAC (Vovk et al., 2005), each with a target coverage of 90 %. Calibration and conformal thresholds were fitted on clean validation data only, so the stress tests measure how well they transfer to conditions that they were not fitted on. The chapter reports the Mondrian coverage of the FAULT class, the coverage that matters most for safety.

## Alarm Logic and Early Warning Metrics

A model's predictions become alarms through a sustain rule: an alarm is raised when WARNING or FAULT has been predicted for three consecutive seconds. This rule suppresses single-second flickers of the prediction. The evaluation is episode-based. An episode is the period from the start of a gradual fault, as recorded by the simulator, to the moment the machine reaches FAULT. The following metrics are computed on the test runs:

- Miss rate: the share of episodes with no sustained alarm between the start of the degradation and the fault onset.
- Lead time: the time from the first sustained alarm to the fault onset.
- Lead before the simulator's warning: the time by which the first alarm precedes the simulator's own WARNING state, which is reached when a sensor crosses its warning limit. Positive values mean that the model warned earlier than the limit-based warning.
- False alarms per hour: the number of alarms raised in windows in which the machine was operating with no developing fault and a NORMAL target, divided by the hours of such windows.

All metrics are computed at the 30-second horizon. Uncertainty over the test data is expressed as 95 % percentile bootstrap confidence intervals from 1,000 resamples of whole test runs (Efron, 1979), so that windows and episodes of the same run stay together. For the learned models, the point estimates and interval bounds are averaged over the three seeds. When a policy misses no episode, the bootstrap interval collapses to zero; for such cases, the chapter also gives the exact one-sided 95 % upper bound on the miss rate (Clopper & Pearson, 1934).

## Experiments

Five experiments test the models under increasingly difficult conditions ({t:exps}, {f:design}). E1 uses the clean test runs. E2 adds Gaussian noise to every sensor, with a standard deviation of 20 % of the sensor's standard deviation during normal operation. E3 removes 20 % of the values completely at random and, in a separate condition, applies simulated sensor faults (stuck values, drift and dropouts) generated by the simulator. E2 and E3 use the same 30 test runs as E1 and the models trained in E1, without retraining. E4 tests a shift in operating conditions: the models were retrained on runs with low and medium load and tested on runs with high load. E5 tests the held-out lubrication loss fault on 100 runs. The perturbations are applied to the raw sensor series before windowing, so that forward filling and missing-value masks behave as they would in live use.

{{table:exps}}

{{figure:design}}

The settings of the experiments were written into configuration files in a version control system. For E5 and for the external datasets, the protocol and primary outcomes were committed before the corresponding runs, which can be verified from the commit and run times; these analyses are described as pre-specified. For E1 to E4, the configuration files exist but it cannot be shown that they preceded all test runs; in E1, the training schedule was changed after test results had been seen. These experiments are therefore not described as pre-specified.

## Combined Alarm Policy

Because supervised models and anomaly detectors fail in different ways, a combined policy was also evaluated: an alarm is raised when either the GRU or the autoencoder raises one. This combined policy was part of the pre-specified E5 analysis. Its evaluation on E1 to E4 was added after the results of the individual models were known and is reported as a post-hoc analysis.

## External Datasets

Two public datasets were used to check whether the methods behave sensibly outside the simulator. The Azure predictive maintenance dataset contains hourly telemetry (voltage, rotation, pressure and vibration), error logs, maintenance records and component failures for 100 machines over one year (Microsoft, n.d.; arnabbiswas1, 2020). Its documentation describes the data as simulated, and it is used here as a public benchmark, not as evidence from real machines. The models were trained on January to August, validated on September and October, and tested on November and December, with a prediction horizon of 24 hours. MetroPT-3 contains readings from the air production unit of a metro train compressor in 2020, with four air-leak failures documented by the operator (Davari, Veloso, Ribeiro, & Gama, 2021; Davari, Veloso, Ribeiro, Pereira, & Gama, 2021). All four failures fall in the test period of a time-ordered split, so no supervised model could be trained; only the anomaly detectors, the threshold rule and a rolling z-score were evaluated, with a lookback of six hours. For each detection count, the number of detections expected by chance at the measured alarm rate is reported.

## Downstream Impact Simulation

The impact simulation estimates how much lost output early warning could avoid on the first line, under stated assumptions. It reuses the 30 E1 test runs, regenerated from their recorded seeds, and the alarm times of each policy. The only response to an alarm is planned maintenance of the alarmed machine. After a preparation time, the machine is stopped for planned maintenance, which removes the developing fault. If the machine trips before the maintenance starts, the action is dropped and the fault leads to an unplanned repair. Without early warning, every fault trips the machine and is followed by a waiting time and an unplanned repair. Four policies are compared: no early warning, the threshold rule, the GRU and the combined policy.

All assumptions are listed in {t:assume}. None of their values was taken from a published source or plant data; they are assumptions of the authors. The assumptions, metrics, value ranges and decision rule were committed to version control before the first simulation run. The primary metric is lost output, the number of parts that the line produces less than in a reference run without faults, in parts per hour. The benefit of a policy is the lost output without early warning minus the lost output with the policy, paired by run. Starved and blocked time, summed over the machines of the line, are secondary metrics. Each assumption is varied one at a time over the values in {t:assume}, with the others at their base values. For each policy and value, the result is classified as a benefit if the lower bound of the 95 % confidence interval of the benefit is above zero, as harm if the upper bound is below zero, and as no clear benefit otherwise.

{{table:assume}}
