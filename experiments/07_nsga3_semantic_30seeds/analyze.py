#!/usr/bin/env python3
"""Reuse paired pilot analysis; report 30-seed results and seed-block sensitivity."""
import importlib.util
import sys
import pandas as pd
import numpy as np
from run import pilot,prepare,ROOT,OUT,CFG


def main():
    prepare()
    sys.modules['run']=pilot
    spec=importlib.util.spec_from_file_location('analysis30_core',ROOT/'experiments/06_nsga3_semantic_pilot/analyze.py')
    analysis=importlib.util.module_from_spec(spec);spec.loader.exec_module(analysis)
    analysis.analyze()
    report=OUT/'report.md'
    text=report.read_text().replace('Four-Objective Pilot Analysis','Four-Objective 30-Seed Extension Analysis').replace('/30; up to 10 seeds per subject (0–9)','/90; 30 seeds per subject (0–29)')
    text=text.replace('Historically, seed 0 is a validation run and the remaining seeds are formal runs','Historically, seed 0 is a validation run and the remaining seeds are formal runs')
    text=text.replace('Review effect sizes, directions and structural costs at the meeting before deciding whether to extend to 30 seeds per subject; this pilot does not extend automatically.','This extension completes 30 seeds per subject as authorized, without adding subjects, objectives or parameter tuning.')
    text=text.replace('Ten seeds cannot establish universal algorithm superiority or overturn the original conclusions. An extension decision should consider effect sizes and consistency within each subject, rather than HV alone.','The 30 seeds still cover only three fixed subjects and one parameter configuration; they cannot establish universal algorithm superiority or directly overturn the original conclusions.')
    text=text.replace('No significance tests or automatic seed extension are included. Any later extension should retain this configuration and account for differences in direction across subjects, preserving the exploratory status of the 10-seed pilot.','This 30-seed extension reports descriptive metrics without adding significance tests or changing the dissertation conclusions. The original pilot cohort is recorded in the completion manifest.')
    text=text.replace('this subset is not presented as a random sample','seeds 0–9 are from the original pilot and seeds 10–29 are newly added')
    selected=pd.read_csv(OUT/'selected_per_seed.csv')
    paired=pd.read_csv(OUT/'selected_pair_comparison.csv')
    metrics={'coupling':-1,'cohesion':1,'imbalance':-1,'f_semantic':-1,'modularity':1,'k':0}
    blocks=[]
    for subject in CFG['subjects']:
        for name,low,high in [('pilot_0_9',0,10),('extension_10_29',10,30),('all_0_29',0,30)]:
            group=selected[(selected.subject==subject)&(selected.seed>=low)&(selected.seed<high)]
            for metric,direction in metrics.items():
                old=group[group.algorithm=='NSGA2'].set_index('seed')[metric]
                new=group[group.algorithm=='NSGA3'].set_index('seed')[metric]
                delta=new-old
                if delta.empty:continue
                blocks.append({'subject':subject,'seed_block':name,'metric':metric,'n_pairs':len(delta),
                    'NSGA2_mean':old.mean(),'NSGA3_mean':new.mean(),'NSGA2_median':old.median(),'NSGA3_median':new.median(),
                    'delta_mean':delta.mean(),'delta_median':delta.median(),'delta_std':delta.std(),
                    'better':int((delta*direction>1e-12).sum()) if direction else None,
                    'worse':int((delta*direction< -1e-12).sum()) if direction else None,'tie':int((abs(delta)<=1e-12).sum())})
    blocks=pd.DataFrame(blocks);blocks.to_csv(OUT/'seed_block_sensitivity.csv',index=False)
    text+='\n## Direction Stability Across the Pilot and Additional Seeds\n\n|Subject|Seed block|n|semantic loss Δ mean|Δ median|Better/Worse/Tie|\n|---|---|---:|---:|---:|---|\n'
    for row in blocks[blocks.metric=='f_semantic'].to_dict('records'):
        text+=f'|{row["subject"]}|{row["seed_block"]}|{row["n_pairs"]}|{row["delta_mean"]:+.6g}|{row["delta_median"]:+.6g}|{int(row["better"])}/{int(row["worse"])}/{int(row["tie"])}|\n'
    text+='\nSeeds 0–9 are the original pilot runs and reside in the canonical results tree. The 60 additional runs used at most two concurrent processes, whereas the pilot ran serially, so runtime is descriptive only. Configuration, objectives, operators, budget and the reference-direction array match the pilot.\n'
    report.write_text(text)
if __name__=='__main__':main()
