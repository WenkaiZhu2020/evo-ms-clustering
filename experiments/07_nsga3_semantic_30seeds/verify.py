#!/usr/bin/env python3
"""Verify all 90 saved runs and keep explicit imported/new provenance."""
import json
from pathlib import Path
import subprocess
import numpy as np
import pandas as pd
from run import pilot,verify_pilot,ROOT,OUT,CFG


def main():
    verify_pilot()
    records=[]
    for subject in CFG['subjects']:
        for seed in CFG['seeds']:
            directory=OUT/subject/f'seed_{seed:02d}'
            meta=json.loads((directory/'run_metadata.json').read_text())
            assert meta['completion_status']=='completed' and meta['validation']['validation_pass']
            assert meta['subject']==subject and meta['seed']==seed and meta['evaluations']==10000
            assert meta['population_size']==100 and meta['generations']==100
            assert json.loads((directory/'status.json').read_text())['status']=='completed'
            assert meta['config_hash']==pilot.base.sha256_file(directory/'config_snapshot.yml')
            pop=np.load(directory/'final_population.npz')
            assert pop['F'].shape==(100,4) and np.isfinite(pop['F']).all() and np.all(pop['G']<=0)
            records.append({'subject':subject,'seed':seed,'source':'reused_pilot' if seed<10 else 'new_extension',
                'evaluations':meta['evaluations'],'implementation_commit':meta['implementation_commit'],
                'files':{p.name:pilot.base.sha256_file(p) for p in directory.iterdir() if p.is_file()}})
    expected={'selected_per_seed.csv':180,'selected_summary.csv':24,'paired_deltas.csv':720,'pareto_per_seed.csv':180,'selected_pair_comparison.csv':90,'pareto_pair_comparison.csv':90,'seed_block_sensitivity.csv':54}
    for name,count in expected.items():
        frame=pd.read_csv(OUT/name);assert len(frame)==count,(name,len(frame))
        if name=='selected_summary.csv':assert (frame.n_pairs==30).all()
    protected=['data','results/stage1','results/stage2','results/stage3','results/nsga3_semantic_pilot_10seeds','src','experiments/02_stage2_nsga_structure_only','experiments/05_stage3_declaration_method_body','experiments/06_nsga3_semantic_pilot','configs/experiments/06_nsga3_semantic_pilot.yml']
    changes=subprocess.check_output(['git','diff','--name-only','4157685','--',*protected],cwd=ROOT,text=True).splitlines()
    assert not changes,changes
    pilot.save(OUT/'completion_manifest.json',{'completed_runs':90,'imported_runs':30,'new_runs':60,'total_evaluations':900000,'new_evaluations':600000,
        'all_final_populations_feasible':True,'protected_paths_unchanged':True,'reference_commit':'4157685','runs':records,
        'summary_row_counts':expected,'summary_hashes':{name:pilot.base.sha256_file(OUT/name) for name in [*expected,'report.md','pareto_summary.csv']}})
    print('Verified 90/90 completed runs (30 imported + 60 new), 900000 total evaluations; original pilot and historical experiments unchanged.')
if __name__=='__main__':main()
