#!/usr/bin/env python3
from pathlib import Path
import sys,json,hashlib
import pandas as pd
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
from evo_ms.analysis.stage3_reporting import holm_adjust,rank_biserial,paired_wilcoxon
R=ROOT/'results/journal_unified_analysis'
assert np.allclose(holm_adjust([.01,.04,.03]),[.03,.06,.06])
assert paired_wilcoxon([0.]*30)==(0.,1.) and rank_biserial([-1,-2,3])==0
counts={'HV_independent_audit.csv':180,'reselected_four_objective_profiles.csv':360,'reselected_partition_labels.csv':106920,'C4_paired_statistics.csv':24,'C1_paired_ARI.csv':90,'C1_dependent_seed_noise_pairs.csv':1305,'C2_C3_common_3d_front_per_seed.csv':90,'all_conditions_comparable_metrics.csv':90}
for name,n in counts.items():assert len(pd.read_csv(R/name))==n,(name,n)
assert (pd.read_csv(R/'HV_independent_audit.csv').max_abs_difference<=1e-12).all()
s=pd.read_csv(R/'C4_paired_statistics.csv',float_precision='round_trip');assert (s.n_pairs==30).all() and np.allclose(holm_adjust(s.raw_p.tolist()),s.holm_p)
assert ((s.holm_p>=s.raw_p-1e-15)&(s.holm_p<=1)).all()
pairs=pd.read_csv(R/'all_paired_differences.csv',float_precision='round_trip')
for row in s.to_dict('records'):
 subset=pairs[(pairs.subject==row['subject'])&(pairs.metric==row['metric'])&(pairs.comparison==row['comparison'])&(pairs.profile==row['profile'])].sort_values('seed')
 assert len(subset)==30 and set(subset.seed)==set(range(30))
 w,p=paired_wilcoxon(subset.delta);assert np.isclose(p,row['raw_p'],atol=1e-12,rtol=0)
 assert np.isclose(rank_biserial(subset.delta),row['rank_biserial'],atol=1e-12,rtol=0)
translation_manifest = json.loads((ROOT / "results/english_translation_manifest.json").read_text())
translations = translation_manifest["files"]
provenance=json.loads((R/'provenance.json').read_text())
for relative, record in provenance["inputs"].items():
    digest = hashlib.sha256((ROOT / relative).read_bytes()).hexdigest()
    if digest == record["sha256"]:
        continue
    translation = translations[relative]
    assert digest == translation["english_sha256"], relative
    assert record["sha256"] == translation["original_sha256"], relative
report=(R/'journal_experiment_comparison_report.md').read_text()
for heading in ['1. Overall Findings','2. Controlled Experiment Comparisons','3. NSGA-II vs NSGA-III','4. Final Selection Sensitivity','5. Implications for the Journal Paper']:assert heading in report
print("Verified retained C1–C4 inputs, report tables, selection counts and paired statistics.")
