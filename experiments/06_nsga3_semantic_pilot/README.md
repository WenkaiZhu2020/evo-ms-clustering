# NSGA-III Four-Objective 10-Seed Pilot

The experiment runs in the independent `experiment/nsga3-semantic-10seeds` branch/worktree. All new outputs are under `results/nsga3_semantic_pilot_10seeds/`. Historical MAX-Q and dissertation BALANCE results, and frozen Stage 2/3 fronts, are preserved.

The common selection rule follows dissertation §3.9.2: use the feasible 3D projected front, restrict relative loss from the current front-best Q to ≤.05+1e-12, then rank by minimum imbalance, maximum Q, minimum coupling, maximum cohesion and solution_id. The shared selector only adds the missing cohesion tie-break; all 90/90 historical Stage 3 BALANCE selections remain unchanged. Both algorithms use this rule; semantics do not enter BALANCE selection.

NSGA3 reuses the Stage 3 problem, objectives, initialization, label encoding, crossover, mutation, repair, constraints, front projection and output validation. Population=100, generations=100, actual evaluations=10000. The 100×4 energy reference directions use fixed direction seed=1; the array and hash are retained without tuning. Default NSGA3 mating and reference-direction survival are algorithm differences.

Python 3.13.7 is used. Key numerical dependencies match the historical environment; see `requirements-lock.txt` for the environment lock. No model inference or graph reconstruction is required.

Run from the repository root of this worktree:

```sh
.venv/bin/python experiments/06_nsga3_semantic_pilot/run.py --prepare
.venv/bin/python experiments/06_nsga3_semantic_pilot/run.py --subject jpetstore --seed 0
.venv/bin/python experiments/06_nsga3_semantic_pilot/run.py --all
.venv/bin/python experiments/06_nsga3_semantic_pilot/analyze.py
```

The first command validates and records provenance. The second is the validated smoke-test entry point; it uses the full configuration and counts toward JPetStore's 10 runs. The third runs seeds 0–9 serially by subject/seed, independently validates and skips completed runs, and refuses to overwrite incomplete directories. The fourth regenerates summary CSVs and `report.md`; only validated, completed pairs enter the analysis.

```sh
.venv/bin/python -m pytest tests/test_nsga3_pilot.py tests/test_stage2_robustness.py tests/test_stage3_objective.py tests/test_stage3_semantic_objective.py tests/test_stage3_reproducibility.py -q
```

Experiment artifacts:

- `pilot_manifest.json`, `pilot_config_snapshot.yml`, `subject_seed_manifest.csv`: the current common BALANCE contract. `manifest.json`/`config_snapshot.yml` retain the earlier read-only audit contract as historical evidence, not current experiment parameters.
- `baseline_balance/{subject}/seed_XX/selected_solution.json`: independent selections recalculated from historical 4D fronts/partitions and checked field by field against the final dissertation BALANCE authority; no optimization is rerun.
- `{subject}/seed_XX/`: complete 4D front, partition labels, projected 3D front, post-hoc metrics, selection, final population, configuration, metadata, Spearman correlations, status, progress/run/error logs.
- `selected_per_seed.csv` / `selected_summary.csv` / `paired_deltas.csv`: means, medians, sample standard deviations, III−II differences and direction-aware Better/Worse/Tie counts (k has no preferred direction).
- `selected_pair_comparison.csv`: partition equality, ARI/NMI and structural deterioration accompanying semantic improvement.
- `pareto_per_seed.csv` / `pareto_summary.csv` / `pareto_pair_comparison.csv`: non-dominated counts, unique objective counts, ranges, HV, Spearman correlations and partition Jaccard.
- `smoke_validation.json`, `tests_balance.xml`, `tests_balance.log`: smoke-test evidence and 42 test results.

HV reuses existing tools. The 4D calculation combines the original theoretical 3D bounds with semantic [0,1] and the common reference point (1.1,1.1,1.1,1.1); it does not normalize by individual runs' empirical ranges. Runtime includes initialization, search and export, but excludes the final independent validation; `search_seconds` is also retained. Historical runtime is not a controlled speed benchmark from the same environment.

Historically, seed 0 is a validation run and seeds 1–9 are formal runs. Seed 0 lacks a per-run configuration snapshot; the same subject's historical seed 1 snapshot is used only when its SHA256 exactly matches the hash recorded for seed 0. The final dissertation's 5% BALANCE rule already existed; original MAX-Q results serve only as selection-sensitivity references. These selection profiles must not be mixed.

During initial preparation, unavailable post-hoc reference metrics were NaN; they are now exported as JSON null. All four objectives still require finite values. The preflight error remains in `smoke.log`; no failed search is counted as successful. This is an exploratory 10-seed analysis without significance claims or automatic extension to 30 seeds.
