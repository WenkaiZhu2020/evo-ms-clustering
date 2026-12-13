#!/usr/bin/env python3
from pathlib import Path
import pandas as pd
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'results/journal_unified_analysis'
s=pd.read_csv(OUT/'C4_paired_statistics.csv');d=pd.read_csv(OUT/'all_descriptive_comparisons.csv');u=pd.read_csv(OUT/'all_conditions_comparable_metrics.csv');f=pd.read_csv(OUT/'pareto_per_seed.csv')
d[d.mean_median_sign_discordant].to_csv(OUT/'mean_median_direction_flags.csv',index=False)
N={'jpetstore':'JPetStore','daytrader':'DayTrader','xerces':'Xerces-J'}
text='''# Journal Experiment Comparison Report

## 1. Overall Findings

**The evidence supports retaining the paper's focus on how additional evidence passes through inputs, objectives, candidates and final selection, rather than ranking algorithms overall.** NSGA-III changes candidate composition and final partitions, but does not consistently improve selected semantic loss across the three subjects under the same four objectives, budget and complete BALANCE rule. All three C4 semantic tests have Holm-adjusted p=1. This analysis therefore finds no statistical evidence of stable improvement; **it does not establish algorithm equivalence or the absence of a semantic-objective effect**.

Two forms of sensitivity are distinguishable: the search algorithm affects the retained candidate region, while final selection determines which structural and semantic trade-offs become visible. Strong semantic-loss/coupling correlation persists for Xerces-J under NSGA-III, but weakens for JPetStore and DayTrader. Claims of objective overlap must therefore be specific to the subject, algorithm and retained front, rather than implying universal semantic redundancy.

This analysis reads existing seeds 0–29 only. BALANCE is the final dissertation's primary rule; MAX-Q is used only for sensitivity analysis. C4 contains 30 matched pairs per subject; the statistical unit is the run, not individual points within a front.

## 2. Controlled Experiment Comparisons

|Comparison|Original purpose and main change|Supported observation|Key boundary|
|---|---|---|---|
|C1: Leiden G_raw → G_ssa|Hold Leiden settings fixed and change input evidence to examine SSA|Mean 1−ARI across 30 matched seeds: JPetStore 0.123, DayTrader 0.109, Xerces-J 0.282; raw reseeding means: 0, 0.066, 0.216. Input changes affect partitions differently across subjects|The 435 raw reseeding pairs share partitions and are dependent. Overlapping distances do not establish equivalence. Native G_raw/G_ssa modularities use different graphs and do not provide a common-scale algorithm ranking|
|C2: Leiden G_raw → three-objective NSGA-II|Hold G_raw fixed and introduce Leiden-seeded multi-objective search to examine structural alternatives|Median BALANCE imbalance decreases from 0.204/0.893/1.315 to 0/0.676/1.210, while median coupling increases for all subjects. Search exposes trade-offs rather than improving every metric|Thirty searches are compared with a fixed seed42 Leiden reference. The original one-sample Wilcoxon tests differences from this fixed value, not 30 independent Leiden runs against 30 searches|
|C3: three-objective → four-objective NSGA-II|Retain structural objectives, G_raw and search design; add semantic loss from independent G_sem|In the final BALANCE family of six tests, only JPetStore projected HV decreases significantly (Holm p=5.53×10⁻⁵). Selected semantic loss does not improve significantly in any subject, although selected partitions often change|The objectives and use of evidence change, not the optimization algorithm. G_raw/G_sem are not fused; SSA does not enter this stage|
|C4: four-objective NSGA-II → NSGA-III|Same four objectives, BALANCE, population=100, 100 generations and 10,000 evaluations per run; change only the algorithm and its required mechanisms|All 90/90 BALANCE selected partitions differ. Semantic changes have no consistent improvement direction; structural and front metrics show identifiable changes|NSGA-III uses 100 fixed four-dimensional energy directions, seed=1. Initialization, crossover, mutation, repair and constraints are reused, without targeted tuning|

**Comparable primary results.** Each value below is a separate metric's median across runs, not a single “median partition.” Leiden uses fixed seed42; the other conditions use BALANCE over 30 seeds. Structural metrics use the same subject-specific G_raw, and semantic loss uses the same frozen G_sem. Semantic values for Leiden and three-objective search are post-hoc. Absolute cohesion values are not used to rank different subjects.

|Subject|Condition|Q|Imbalance|Semantic loss|k|
|---|---|---:|---:|---:|---:|
'''
labels={'Leiden_raw_fixed':'Leiden raw (fixed)','NSGA2_3obj_BALANCE':'NSGA-II 3D','NSGA2_4obj_BALANCE':'NSGA-II 4D','NSGA3_4obj_BALANCE':'NSGA-III 4D'}
for subject in N:
 for condition,label in labels.items():
  a=u[(u.subject==subject)&(u.condition==condition)].set_index('metric')['median']
  text+=f'|{N[subject]}|{label}|{a.modularity:.3f}|{a.imbalance:.3f}|{a.f_semantic:.3f}|{a.k:g}|\n'
text+='''
C2 retains the dissertation's Bonferroni families, and C3 retains its final six Wilcoxon/Holm results; neither is replaced with a new common family. C1 retains all 30 matched ARIs and 435 seed-noise pairs descriptively. Historical Mann–Whitney p-values are not reused as new independent-sample inference. The current C1 robustness directory lacks complete per-seed SSA partitions, so missing 30-seed SSA structural metrics cannot be reconstructed. Common-graph evaluation of the fixed SSA partition is saved separately for description only.

## 3. NSGA-II vs NSGA-III

### Selected solutions: no stable direction of semantic improvement

Δ denotes III−II; lower semantic loss is better. The paired Δ median is not the difference between the two marginal medians. r_rb is the matched-pairs signed rank-biserial effect size: positive values indicate higher values under III, which is unfavorable for loss.

|Subject|II/III mean|Δ mean|Paired Δ median|Better/Tie/Worse|r_rb|Holm p|
|---|---|---:|---:|---|---:|---:|
'''
for row in s[s.metric=='f_semantic'].to_dict('records'):
 text+=f'|{N[row["subject"]]}|{row["left_mean"]:.6f}/{row["right_mean"]:.6f}|{row["delta_mean"]:+.6f}|{row["delta_median"]:+.6f}|{int(row["better"])}/{int(row["tie"])}/{int(row["worse"])}|{row["rank_biserial"]:+.3f}|{row["holm_p"]:.3f}|\n'
text+='''
DayTrader's mean decreases, but 18/30 seeds worsen and the paired median difference is positive; this is not a stable advantage. JPetStore's III marginal median is slightly lower, while its paired median difference is positive: marginal and paired comparisons answer different questions. C3 JPetStore likewise has mean Δ=−.00853 and paired median Δ≈+.000075, retaining the interpretation of unstable improvement.

**Statistical convention.** Before calculating this round's C4 tests, one Holm family of 24 was fixed: 3 subjects × 8 metrics (selected semantic loss, coupling, cohesion, imbalance, Q, plus 4D HV, projected 3D HV and front Spearman). This is a post-hoc analysis plan made after observing experiment results, not a preregistration. Tests use the existing two-sided paired Wilcoxon implementation (wilcox zero handling, method=auto). Differences with |Δ|<10⁻¹², and selected-metric differences for equivalent partitions, are set to zero; selector ordering is unchanged. k, runtime, retention and front size/ranges are descriptive only. Full raw/adjusted p-values, effect sizes and distributions are retained separately.

### Structural changes: improved balance has different costs

|Subject|Coupling Δ mean|Cohesion Δ mean|Imbalance Δ mean|Q Δ mean|Main signals after correction|
|---|---:|---:|---:|---:|---|
'''
for subject in N:
 a=s[(s.subject==subject)].set_index('metric')
 notes={'jpetstore':'Coupling ↑ (p=.014), imbalance ↓ (p=.00047), Q ↓ (p=.025)','daytrader':'Q ↓ (p=.0011); other selected structural metrics do not pass the corrected threshold','xerces':'Selected structural differences do not pass the corrected threshold; this does not establish equality'}
 text+=f'|{N[subject]}|{a.loc["coupling","delta_mean"]:+.5f}|{a.loc["cohesion","delta_mean"]:+.3f}|{a.loc["imbalance","delta_mean"]:+.4f}|{a.loc["modularity","delta_mean"]:+.5f}|{notes[subject]}|\n'
text+='''
DayTrader's mean Q loss is substantial; increased cohesion does not imply overall structural improvement. The 5% band only limits loss relative to each algorithm's own front-best Q. It guarantees neither equal Q_best across algorithms nor a loss below 5% relative to Leiden. Xerces-J Q has Δ mean=+0.000235 but paired median=−0.000164: opposite directions with small magnitudes, warranting a description of close values rather than a definite gain.

### Pareto quality and objective correlation: separate from selected solutions

Structural 3D HV uses frozen theoretical bounds for each subject and reference point (1.1,1.1,1.1); Stage 3 first projects, filters for 3D non-dominance and deduplicates exact vectors. C4 4D HV adds semantic [0,1] to the same structural bounds, with reference point (1.1,1.1,1.1,1.1). **HV is comparable between algorithms within the same subject and dimension; 3D and 4D values cannot be directly subtracted, and HV is not used to rank subjects.** No per-front empirical-extrema normalization is applied.

|Subject|4D HV mean: II→III|Projected 3D HV mean: II→III|Spearman mean: II→III|
|---|---|---|---|
'''
for subject in N:
 a=f[f.subject==subject].groupby('algorithm').mean(numeric_only=True)
 text+=f'|{N[subject]}|{a.loc["NSGA2","hv4d"]:.5f}→{a.loc["NSGA3","hv4d"]:.5f}|{a.loc["NSGA2","projected_hv"]:.5f}→{a.loc["NSGA3","projected_hv"]:.5f}|{a.loc["NSGA2","spearman_semantic_coupling"]:.3f}→{a.loc["NSGA3","spearman_semantic_coupling"]:.3f}|\n'
text+='''
Xerces-J's 4D/3D HV decreases remain significant after correction (p=.0026/.00023, r_rb=−.751/−.841). JPetStore's projected HV decreases (p=.0228); its 4D HV has negative mean Δ but positive median Δ and p=1, indicating close values with mixed directions. DayTrader's mean HV increases in both dimensions without passing the corrected threshold. Its 4D HV direction reverses the original 10-seed pilot, illustrating the instability of small-sample observations. Non-dominated counts are all close to the population cap of 100; similar counts do not imply similar coverage or diversity. Mean front partition Jaccard is approximately .046, .00034 and .00034: candidate composition differs, but low overlap alone identifies no winner.

Spearman correlation is calculated separately for each 4D front, then compared across 30 run-level ρ values, without pooling all front points for testing. The decreases for JPetStore and DayTrader remain significant within this family (p=4.58×10⁻⁵ / 2.24×10⁻⁷). Xerces-J remains near .900, with p=.065 for the change. Correlation depends on front range and survival; it cannot establish objective redundancy across the whole feasible space or a causal mechanism.

## 4. Final Selection Sensitivity

Both algorithms are reselected from their respective projected structural pools using the same rules. BALANCE permits at most 5% relative loss from current feasible front-best Q, then orders by minimum imbalance, maximum Q, minimum coupling, maximum cohesion and solution ID. MAX-Q uses the final dissertation's MODULARITY_ANCHOR ordering (−Q, imbalance, coupling, −cohesion, f_semantic, solution ID), without mixing in other historical runtime tie-breaks. All 90/90 historical MAX-Q IDs are reproduced. BALANCE matches the existing authority and saved NSGA-III selections. No historical selected files are rewritten.

|Subject|Within-algorithm MAX-Q=BALANCE counts: II/III|C4 semantic Δ mean: BALANCE/MAX-Q|III Better/Tie/Worse under MAX-Q|
|---|---|---|---|
'''
ss=pd.read_csv(OUT/'selection_partition_sensitivity.csv')
for subject in N:
 a=d[(d.subject==subject)&(d.comparison=='C4_selected')&(d.metric=='f_semantic')].set_index('profile');b=ss[ss.subject==subject].set_index('algorithm')
 text+=f'|{N[subject]}|{b.loc["NSGA2","same_partitions"]}/30; {b.loc["NSGA3","same_partitions"]}/30|{a.loc["BALANCE","delta_mean"]:+.6f} / {a.loc["MAX-Q","delta_mean"]:+.6f}|{int(a.loc["MAX-Q","better"])}/{int(a.loc["MAX-Q","tie"])}/{int(a.loc["MAX-Q","worse"])}|\n'
text+='''
Under MAX-Q, the algorithms select the same JPetStore partition in 17/30 pairs, compared with 0/30 under BALANCE. Thus, “the algorithm changes every final solution” is specific to BALANCE. For Xerces-J, switching from MAX-Q to BALANCE increases paired median semantic loss by approximately +.0260 / +.0254 for II/III, while improving median imbalance by approximately .095 / .100. This selection-rule effect exceeds the C4 BALANCE semantic difference of .00287. III has no descriptive semantic advantage for Xerces-J under either rule, but deterioration counts differ.

Another direction conflict occurs for JPetStore NSGA-III: BALANCE−MAX-Q semantic Δ mean=+.0140, but paired median=−.00459. DayTrader's C4 semantic mean/median disagreement also persists under MAX-Q (−.00540 / +.00523). Changing selectors or emphasizing means cannot justify a claim of semantic improvement. MAX-Q sensitivity introduces no new significance claims. Other disagreements, including small Q/cohesion changes and runtime under mixed execution conditions, are flagged separately in the underlying direction-audit table.

## 5. Implications for the Journal Paper

**Supported by existing evidence:** Novel input evidence, optimization preferences, candidate coverage and final selection operate at different levels. Three-objective search supplies structural alternatives; the semantic objective and final preference need not produce gains in the same direction. C1 seed controls show differences between subjects, without proving SSA ineffectiveness or equivalence. The paper does not need an algorithm winner as its central claim.

**Further supported or revised by the new experiment:** Under the fixed configuration, switching to NSGA-III changes candidates and BALANCE final partitions, but yields no stable selected semantic improvement. Structural costs, HV and correlations vary by subject. DayTrader's 30-seed HV direction revises the pilot's decrease. Strong objective alignment persists for Xerces-J but weakens for JPetStore/DayTrader; correlation on the original NSGA-II fronts is not an algorithm-independent property of the objectives.

**Not yet established:** The separate contributions of reference-direction survival, normalization and mating selection; whether equal convergence is reached under the finite budget; or generalization to other representations, subjects and budgets. Limited semantic gains cannot be attributed solely to NSGA-II. Runtime mixes the original serial 10 seeds with at most two concurrent processes for the extension and is not tested as a controlled speed advantage. Unverified mechanism explanations should not be added.

**Recommended next step:** Discuss evidence transmission and selection sensitivity with Mr Collins and Ramen as the journal paper's focus, positioning NSGA-III as an algorithm-robustness check for the four-objective findings. There is no present need to add algorithms or expand optimization merely to seek a winner. If reviewers focus on convergence, first inspect existing traces; report insufficient coverage as a limitation before deciding on a separate experiment. C1 30-seed SSA structural evaluation requires locating the saved partitions; this analysis does not fabricate replacements.

### Reproduction and Review Audit

Complete underlying data are retained in `results/journal_unified_analysis/`: per-seed paired values and differences, 360 reselections and labels, complete statistics and direction disagreements, front quality/ranges, common metrics across conditions, original C2/C3 tests, C1 matched/noise data, source hashes, configurations and issues. The report excludes obsolete MAX-Q selected fields from historical `stage2_comparison` outputs.

From the experiment worktree root:

```sh
.venv/bin/python experiments/08_journal_unified_analysis/analyze.py
.venv/bin/python experiments/08_journal_unified_analysis/write_report.py
.venv/bin/python experiments/08_journal_unified_analysis/verify.py
```

These commands analyze saved data without invoking optimization. Dissertation C2/C3 conventions remain unchanged; C4 uses a separate post-hoc test family. Interpret effect sizes and uncertainty alongside p-values: statistical non-significance does not establish the absence of an effect.
'''
# Keep the discussion report compact; detailed methods remain in analysis_plan.json.
(OUT/'journal_experiment_comparison_report.md').write_text(text)
print('Report written:',len(text),'characters')
