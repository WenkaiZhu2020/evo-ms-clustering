# NSGA-III Four-Objective 30-Seed Extension Analysis

Completed pairs: 90/90; 30 seeds per subject (0–29). These results are exploratory; no significance tests were performed.

Δ = NSGA-III − NSGA-II; std is the sample standard deviation (ddof=1). No preferred direction is assigned to k. Historical runtime is not a controlled performance benchmark.

|Subject|Metric|n|NSGA-II mean|NSGA-III mean|Δ mean|Better/Worse/Tie|
|---|---|---:|---:|---:|---:|---|
|jpetstore|coupling|30|0.261646|0.272593|+0.0109465|3/20/7|
|jpetstore|cohesion|30|5.0119|4.89278|-0.119127|9/17/4|
|jpetstore|imbalance|30|0.123978|0.0117851|-0.112193|24/1/5|
|jpetstore|f_semantic|30|0.515868|0.525903|+0.0100343|14/16/0|
|jpetstore|semantic_retention|30|0.484132|0.474097|-0.0100343|14/16/0|
|jpetstore|modularity|30|0.435131|0.430415|-0.00471666|6/24/0|
|jpetstore|k|30|4|4|+0|No preferred direction / tie=30|
|jpetstore|runtime_seconds|30|8.07327|8.6865|+0.613225|5/25/0|
|daytrader|coupling|30|0.458564|0.469004|+0.0104397|13/17/0|
|daytrader|cohesion|30|6.86762|12.7651|+5.89748|19/11/0|
|daytrader|imbalance|30|0.658889|0.596715|-0.0621737|17/13/0|
|daytrader|f_semantic|30|0.61984|0.611286|-0.00855377|12/18/0|
|daytrader|semantic_retention|30|0.38016|0.388714|+0.00855377|12/18/0|
|daytrader|modularity|30|0.274245|0.200462|-0.0737834|5/25/0|
|daytrader|k|30|9.06667|7.06667|-2|No preferred direction / tie=5|
|daytrader|runtime_seconds|30|10.4907|9.73247|-0.758251|27/3/0|
|xerces|coupling|30|0.235397|0.234962|-0.000435179|16/14/0|
|xerces|cohesion|30|3.78036|4.09467|+0.314313|17/13/0|
|xerces|imbalance|30|1.20558|1.18233|-0.0232483|20/10/0|
|xerces|f_semantic|30|0.414628|0.417719|+0.00309102|12/18/0|
|xerces|semantic_retention|30|0.585372|0.582281|-0.00309102|12/18/0|
|xerces|modularity|30|0.637306|0.637541|+0.00023544|15/15/0|
|xerces|k|30|28.4667|27.9333|-0.533333|No preferred direction / tie=8|
|xerces|runtime_seconds|30|75.1784|76.6137|+1.43532|20/10/0|

See selected_summary.csv and paired_deltas.csv for complete means, medians, standard deviations and per-seed differences. See pareto_per_seed.csv and pareto_summary.csv for Pareto objective ranges, HV and correlations.

4D HV uses the original theoretical 3D bounds plus semantic [0,1], with the common reference point (1.1,1.1,1.1,1.1). The existing HV implementation is reused; normalization does not use empirical ranges from individual fronts.

## Observations by Subject

### jpetstore
Completed 30 pairs; 0 have identical selected partitions. Mean semantic loss change: +0.0100343; better/worse/tie=14/16/0.
Among the 14 seeds with improved semantics, 11 have at least one worse structural objective; mean front partition Jaccard=0.046.
Selected mean Δ: coupling=+0.0109465, cohesion=-0.119127, imbalance=-0.112193, modularity=-0.00471666, k=+0.
Mean non-dominated solution count II/III=99.97/100.00; 4D HV=0.282432/0.282256; mean semantic–coupling Spearman=0.348/0.024.

### daytrader
Completed 30 pairs; 0 have identical selected partitions. Mean semantic loss change: -0.00855377; better/worse/tie=12/18/0.
Among the 12 seeds with improved semantics, 10 have at least one worse structural objective; mean front partition Jaccard=0.000.
Selected mean Δ: coupling=+0.0104397, cohesion=+5.89748, imbalance=-0.0621737, modularity=-0.0737834, k=-2.
Mean non-dominated solution count II/III=99.97/99.70; 4D HV=0.101702/0.109508; mean semantic–coupling Spearman=0.762/0.517.

### xerces
Completed 30 pairs; 0 have identical selected partitions. Mean semantic loss change: +0.00309102; better/worse/tie=12/18/0.
Among the 12 seeds with improved semantics, 10 have at least one worse structural objective; mean front partition Jaccard=0.000.
Selected mean Δ: coupling=-0.000435179, cohesion=+0.314313, imbalance=-0.0232483, modularity=+0.00023544, k=-0.533333.
Mean non-dominated solution count II/III=100.00/100.00; 4D HV=0.0894104/0.0846925; mean semantic–coupling Spearman=0.927/0.900.

## Preliminary Interpretation and Next Steps
Mean selected semantic loss Δ by subject: {'jpetstore': 0.01003427633989441, 'daytrader': -0.008553771237377616, 'xerces': 0.0030910210061914226}. The direction of improvement differs across subjects.
Selected partitions differ in 90/90 pairs; see Jaccard for partition overlap between fronts.
The evidence supports discussing algorithm sensitivity, but does not establish NSGA-III superiority. This extension completes 30 seeds per subject as authorized, without adding subjects, objectives or parameter tuning.
Changes in candidate distributions are described jointly by Pareto overlap, objective ranges and HV. Semantic gains and structural costs of selected solutions use matched-seed differences. Per-front Spearman correlations describe objective association; they do not establish causality or universal algorithm superiority.
This 30-seed extension reports descriptive metrics without adding significance tests or changing the dissertation conclusions. The original 10-seed pilot is retained separately.

## Limitations and Provenance
The paired baseline was checked for completion, 10,000 evaluations, graph hashes, historical configuration snapshot hashes, recalculated objectives for every Pareto partition and selector consistency. Historically, seed 0 is a validation run and the remaining seeds are formal runs; seeds 0–9 are from the original pilot and seeds 10–29 are newly added.
Byte differences between current and historical generation configurations reflect the existing reporting/layout migration; historical files were not modified. The complete BALANCE tie-break matches the final dissertation; historical MAX-Q is a sensitivity reference only. See audit.md and pilot_manifest.json.
Original objective calculations and the agreed selection rule are retained. Algorithm differences include the default mating tournament and reference-direction survival/normalization, which are mechanisms of NSGA-III.
The 30 seeds still cover only three fixed subjects and one parameter configuration; they cannot establish universal algorithm superiority or directly overturn the original conclusions.

## Direction Stability Across the Pilot and Additional Seeds

|Subject|Seed block|n|semantic loss Δ mean|Δ median|Better/Worse/Tie|
|---|---|---:|---:|---:|---|
|jpetstore|pilot_0_9|10|+0.00206787|-0.0038518|6/4/0|
|jpetstore|extension_10_29|20|+0.0140175|+0.0225286|8/12/0|
|jpetstore|all_0_29|30|+0.0100343|+0.0122284|14/16/0|
|daytrader|pilot_0_9|10|-0.00723295|+0.0148458|4/6/0|
|daytrader|extension_10_29|20|-0.00921418|+0.0144398|8/12/0|
|daytrader|all_0_29|30|-0.00855377|+0.0144398|12/18/0|
|xerces|pilot_0_9|10|+0.00363339|+0.00903653|3/7/0|
|xerces|extension_10_29|20|+0.00281984|+0.00114756|9/11/0|
|xerces|all_0_29|30|+0.00309102|+0.00287174|12/18/0|

The original 10-seed pilot directory was preserved during the extension; seeds 0–9 here are relative symlinks and were reused, not rerun. The 60 additional runs used at most two concurrent processes, whereas the pilot ran serially, so runtime is descriptive only. Configuration, objectives, operators, budget and the reference-direction array match the pilot.
