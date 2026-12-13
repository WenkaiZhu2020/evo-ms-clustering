# Stage 1 SSA Random-Graph Baseline

## Scope

This is a descriptive input-level validation. It reads the frozen extracted class,
structural-dependency, and SSA-flow CSVs; it does not run Leiden and does not modify
the Stage 1 calibration, formal profiles, partitions, or metrics.

For each subject, `E_a` is the union of return-value-flow and argument-passing-flow
evidence after converting rows to distinct undirected class pairs and dropping self-loops.
`E_s` is the undirected edge set rebuilt from the frozen raw structural evidence.
`O_a = |E_a intersection E_s| / |E_a|`; `N_a = |E_a minus E_s| / |E_a|`.

## Random construction

A simple undirected G(n,m) control is sampled 1000 times per subject.
Each draw uses the retained class universe, has exactly `|E_a|` edges, and samples
uniformly without replacement from all unordered distinct class pairs. It preserves
the node set and SSA-pair count only; it does not preserve degree distribution,
connectivity, edge weights, or SSA-channel composition.

Master seed: `20260811`. Subject seeds follow `master_seed_plus_subject_position_in_subjects_list`.
The stored standard deviation is the population standard deviation (`ddof=0`).

## Input and random-baseline results

| Subject | Classes | Raw edges | SSA pairs | Overlap count | Unique SSA pairs | O_a | N_a | Random mean | Random SD | Delta_random | Random draws >= O_a |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| daytrader | 53 | 161 | 61 | 53 | 8 | 0.868852459 | 0.131147541 | 0.119163934 | 0.040391257 | 0.749688525 | 0 |
| jpetstore | 24 | 53 | 20 | 13 | 7 | 0.650000000 | 0.350000000 | 0.190200000 | 0.082486120 | 0.459800000 | 0 |
| xerces-j | 814 | 3780 | 1456 | 1088 | 368 | 0.747252747 | 0.252747253 | 0.011652473 | 0.002847820 | 0.735600275 | 0 |

## Interpretation limit

A positive `Delta_random` indicates only that the observed SSA-supported pairs
overlap with raw structural edges more than this size-matched uniform random control.
This report is descriptive and does not create a new confirmatory hypothesis-test family.
