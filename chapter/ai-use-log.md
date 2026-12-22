# AI use log

A record of where an AI coding assistant was used for the chapter features, for our AI disclosure statement. One entry per working session. The authors reviewed every change before it was committed. All numbers in the results come from running scripts.

| Date | Tool | What it was used for | What the authors checked or decided |
|---|---|---|---|
| 2026-12-22 | Claude Code (Anthropic, Claude Opus 5.5), in VS Code | Read the repository and its decision records. Drafted the plan for features 1 to 3. Synced the fork, created the `chapter-features` branch, and set up the teammate's `mlruns/` and `data/` folders (with a directory junction so the stored MLflow paths resolve). Wrote the code, configs, tests and documentation of features 1 to 3: the combined alarm evaluation, the impact simulation with its pre-registered assumptions file, and the `GET /impact` endpoint with its dashboard card. Ran the scripts that produced the reports in `experiments/results/chapter_*`. | Approved the plan, the single action for feature 2 (planned maintenance only), and the pre-registration commit. Supplied the experiment data. Review of the code and reports still pending. |
