# Brief Review of the 30-Seed Results

The extension adds 60 runs and reuses 30 pilot runs, giving 90 runs with 30 matched seeds per subject. Scientific settings and reference directions are unchanged. NSGA-II was not rerun.

The complete results still show no consistent improvement in selected semantic loss across subjects. The median paired difference is positive for all three subjects. DayTrader's mean improvement reflects some larger gains, rather than improvement in most seeds.

|Subject|Semantic loss II mean|III mean|Δ mean|Paired Δ median|B/W/T|
|---|---:|---:|---:|---:|---|
|jpetstore|0.515868|0.525903|+0.010034|+0.012228|14/16/0|
|daytrader|0.619840|0.611286|-0.008554|+0.014440|12/18/0|
|xerces|0.414628|0.417719|+0.003091|+0.002872|12/18/0|

All 90/90 selected partitions differ. DayTrader's mean 4D HV increases from 0.101702 to 0.109508, reversing the preliminary decrease observed with 10 seeds. JPetStore remains close, while Xerces-J decreases. Projected 3D HV decreases for JPetStore, increases slightly for DayTrader and decreases for Xerces-J.

Mean front Spearman correlations between semantic loss and coupling are JPetStore 0.348→0.024, DayTrader 0.762→0.517 and Xerces-J 0.927→0.900. Strong correlation persists for Xerces-J, but cannot be generalized to all subjects.

Changes in structural means: JPetStore improves imbalance but worsens coupling, cohesion and modularity; DayTrader improves cohesion and imbalance but worsens coupling and modularity; Xerces-J improves structural means slightly while semantic loss worsens slightly. See `selected_summary.csv` for direction counts and distributions.

No significance tests are added here, and no statistically significant algorithm superiority is claimed. Runtime mixes the original serial pilot with at most two concurrent processes for the extension, so it does not support controlled speed comparisons. All original run files, configurations, environments and hashes are retained.
