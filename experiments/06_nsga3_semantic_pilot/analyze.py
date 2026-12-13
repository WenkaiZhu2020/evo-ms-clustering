#!/usr/bin/env python3
"""Regenerate paired pilot tables only from validated completed run files."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import run as pilot


def analyze():
    out=pilot.OUT
    manifest=pilot.prepare()
    if not all(r['balance_authority_match'] for r in manifest['baseline_runs']):
        raise RuntimeError('Baseline selection mismatch requires an explicit comparison policy; historical results are unchanged')
    rows=[]
    fronts=[]
    front_pairs=[]
    for subject in pilot.CFG['subjects']:
        context=pilot.base.load_context(subject)
        for seed in pilot.CFG['seeds']:
            new=out/subject/f'seed_{seed:02d}'
            meta_path=new/'run_metadata.json'
            if not meta_path.exists() or json.loads(meta_path.read_text()).get('completion_status')!='completed':
                continue
            old_front=pilot.base._read_stage3_csv(pilot.baseline_dir(subject,seed)/'pareto_front_4d.csv')
            new_front=pilot.base._read_stage3_csv(new/'pareto_front_4d.csv')
            def partitions(frame):
                return {tuple(pilot.encoding.canonical_relabel(np.asarray(json.loads(v),dtype=int))) for v in frame.label_vector}
            old_set,new_set=partitions(old_front),partitions(new_front)
            front_pairs.append({'subject':subject,'seed':seed,'shared_partitions':len(old_set & new_set),
                'union_partitions':len(old_set | new_set),'partition_jaccard':len(old_set & new_set)/len(old_set | new_set),
                'NSGA2_unique_partitions':len(old_set),'NSGA3_unique_partitions':len(new_set)})
            for algorithm,directory in [('NSGA2',pilot.baseline_dir(subject,seed)),('NSGA3',new)]:
                pilot.base.validate_run_output(directory,context)
                selected_path = out/'baseline_balance'/subject/f'seed_{seed:02d}'/'selected_solution.json' if algorithm=='NSGA2' else directory/'selected_solution.json'
                selected=json.loads(selected_path.read_text())
                meta=json.loads((directory/'run_metadata.json').read_text())
                obj=selected['selected_four_objective_row']
                post=selected['selected_posthoc_metrics']
                rows.append({'subject':subject,'seed':seed,'algorithm':algorithm,
                    **{k:float(obj[k]) for k in ['coupling','cohesion','imbalance','f_semantic']},
                    'semantic_retention':1-float(obj['f_semantic']),
                    'modularity':float(post['weighted_modularity']),'k':int(post['cluster_count']),
                    'runtime_seconds':meta['runtime_seconds'],
                    'partition':obj['label_vector']})
                front=pilot.base._read_stage3_csv(directory/'pareto_front_4d.csv')
                matrix=front[['pymoo_f0_coupling','pymoo_f1_negative_cohesion','pymoo_f2_imbalance','pymoo_f3_f_semantic']].to_numpy(float)
                normalized=np.column_stack([pilot.base._normalize_projected(matrix[:,:3],context['bounds']),matrix[:,3]])
                frow={'subject':subject,'seed':seed,'algorithm':algorithm,'nd_count':len(front),
                    'unique_partitions':front['label_vector'].nunique(),
                    'unique_objective_vectors':int(np.unique(matrix,axis=0).shape[0]),
                    'hv4d':pilot.base.calculate_hypervolume(normalized,np.full(4,1.1)),
                    'projected_hv':json.loads((directory/'projected_hypervolume.json').read_text())['stored_value'],
                    'spearman_semantic_coupling':pilot.base._redundancy(front.to_dict('records'))['rho']}
                for key in ['coupling','cohesion','imbalance','f_semantic']:
                    for stat in ['min','max','mean']: frow[f'{key}_{stat}']=float(getattr(front[key],stat)())
                    # Positive rho for coupling/imbalance means co-improvement; negative for cohesion.
                    from scipy.stats import spearmanr
                    if front[key].nunique()>1 and front['f_semantic'].nunique()>1:
                        frow[f'rho_semantic_{key}']=float(spearmanr(front[key],front['f_semantic']).statistic)
                    else: frow[f'rho_semantic_{key}']=None
                fronts.append(frow)
    if not rows: raise ValueError('no completed paired runs')
    data=pd.DataFrame(rows); frontdata=pd.DataFrame(fronts)
    pd.DataFrame(front_pairs).to_csv(out/'pareto_pair_comparison.csv',index=False)
    from sklearn.metrics import adjusted_rand_score, normalized_mutual_info_score
    paired=[]
    for (subject,seed),group in data.groupby(['subject','seed']):
        old=group[group.algorithm=='NSGA2'].iloc[0]; new=group[group.algorithm=='NSGA3'].iloc[0]
        old_labels=pilot.encoding.canonical_relabel(np.asarray(json.loads(old['partition']),dtype=int))
        new_labels=pilot.encoding.canonical_relabel(np.asarray(json.loads(new['partition']),dtype=int))
        record={'subject':subject,'seed':int(seed),'same_partition':bool(np.array_equal(old_labels,new_labels)),
            'ari':float(adjusted_rand_score(old_labels,new_labels)),
            'nmi':float(normalized_mutual_info_score(old_labels,new_labels))}
        for key in ['coupling','cohesion','imbalance','f_semantic','modularity','k','runtime_seconds']:
            delta=float(new[key]-old[key])
            record['delta_'+key]=0. if abs(delta)<1e-12 else delta
        record['semantic_improved']=record['delta_f_semantic']<0
        record['any_structural_objective_worse']=(record['delta_coupling']>0 or record['delta_cohesion']<0 or record['delta_imbalance']>0)
        paired.append(record)
    pairdata=pd.DataFrame(paired)
    pairdata.to_csv(out/'selected_pair_comparison.csv',index=False)
    data.to_csv(out/'selected_per_seed.csv',index=False)
    frontdata.to_csv(out/'pareto_per_seed.csv',index=False)
    summary=[]; pairs=[]
    metrics={'coupling':-1,'cohesion':1,'imbalance':-1,'f_semantic':-1,'semantic_retention':1,'modularity':1,'k':0,'runtime_seconds':-1}
    for subject in pilot.CFG['subjects']:
        part=data[data.subject==subject]
        if part.empty: continue
        for metric,direction in metrics.items():
            old=part[part.algorithm=='NSGA2'].set_index('seed')[metric]
            new=part[part.algorithm=='NSGA3'].set_index('seed')[metric]
            delta=new-old; tol=1e-12
            record={'subject':subject,'metric':metric,'n_pairs':len(delta),'direction':direction,
                'delta_mean':float(delta.mean()),'delta_median':float(delta.median()),'delta_std':float(delta.std(ddof=1)),
                'better':int((delta*direction>tol).sum()) if direction else None,
                'worse':int((delta*direction < -tol).sum()) if direction else None,'tie':int((abs(delta)<=tol).sum())}
            for alg,values in [('NSGA2',old),('NSGA3',new)]:
                for stat in ['mean','median','std']: record[f'{alg}_{stat}']=float(getattr(values,stat)())
            summary.append(record)
            pairs.extend({'subject':subject,'seed':int(seed),'metric':metric,'delta':float(value)} for seed,value in delta.items())
    table=pd.DataFrame(summary)
    table.to_csv(out/'selected_summary.csv',index=False)
    pd.DataFrame(pairs).to_csv(out/'paired_deltas.csv',index=False)
    frontdata.drop(columns='seed').groupby(['subject','algorithm']).agg(['mean','median','std']).to_csv(out/'pareto_summary.csv')
    lines=['# NSGA-III Four-Objective Pilot Analysis','',f'Completed pairs: {len(data)//2}/30; up to 10 seeds per subject (0–9). These results are exploratory; no significance tests were performed.','',
        'Δ = NSGA-III − NSGA-II; std is the sample standard deviation (ddof=1). No preferred direction is assigned to k. Historical runtime is not a controlled performance benchmark.','',
        '|Subject|Metric|n|NSGA-II mean|NSGA-III mean|Δ mean|Better/Worse/Tie|','|---|---|---:|---:|---:|---:|---|']
    for r in summary:
        bwt=f'{r["better"]}/{r["worse"]}/{r["tie"]}' if r['direction'] else f'No preferred direction / tie={r["tie"]}'
        lines.append(f'|{r["subject"]}|{r["metric"]}|{r["n_pairs"]}|{r["NSGA2_mean"]:.6g}|{r["NSGA3_mean"]:.6g}|{r["delta_mean"]:+.6g}|{bwt}|')
    lines+=['','See selected_summary.csv and paired_deltas.csv for complete means, medians, standard deviations and per-seed differences. See pareto_per_seed.csv and pareto_summary.csv for Pareto objective ranges, HV and correlations.',
        '', '4D HV uses the original theoretical 3D bounds plus semantic [0,1], with the common reference point (1.1,1.1,1.1,1.1). The existing HV implementation is reused; normalization does not use empirical ranges from individual fronts.', '', '## Observations by Subject']
    for subject in pilot.CFG['subjects']:
        part=data[data.subject==subject]
        if part.empty: continue
        s=table[(table.subject==subject)&(table.metric=='f_semantic')].iloc[0]
        f=frontdata[frontdata.subject==subject].groupby('algorithm').mean(numeric_only=True)
        pairpart=pairdata[pairdata.subject==subject]
        same=int(pairpart.same_partition.sum())
        trade=int((pairpart.semantic_improved & pairpart.any_structural_objective_worse).sum())
        improved=int(pairpart.semantic_improved.sum())
        overlap=pd.DataFrame(front_pairs).query('subject == @subject').partition_jaccard.mean()
        structural=table[(table.subject==subject)&table.metric.isin(['coupling','cohesion','imbalance','modularity','k'])].set_index('metric')['delta_mean']
        lines += ['',f'### {subject}',f'Completed {int(s.n_pairs)} pairs; {same} have identical selected partitions. Mean semantic loss change: {s.delta_mean:+.6g}; better/worse/tie={int(s.better)}/{int(s.worse)}/{int(s.tie)}.',
            f'Among the {improved} seeds with improved semantics, {trade} have at least one worse structural objective; mean front partition Jaccard={overlap:.3f}.',
            'Selected mean Δ: '+', '.join(f'{key}={value:+.6g}' for key,value in structural.items())+'.',
            f'Mean non-dominated solution count II/III={f.loc["NSGA2","nd_count"]:.2f}/{f.loc["NSGA3","nd_count"]:.2f}; 4D HV={f.loc["NSGA2","hv4d"]:.6g}/{f.loc["NSGA3","hv4d"]:.6g}; mean semantic–coupling Spearman={f.loc["NSGA2","spearman_semantic_coupling"]:.3f}/{f.loc["NSGA3","spearman_semantic_coupling"]:.3f}.']
    semantic_deltas=table[table.metric=='f_semantic'].set_index('subject').delta_mean
    lines+=['','## Preliminary Interpretation and Next Steps', f'Mean selected semantic loss Δ by subject: {semantic_deltas.to_dict()}. '+('The direction of improvement differs across subjects.' if (semantic_deltas>0).any() and (semantic_deltas<0).any() else 'Interpret the direction together with per-seed results and structural costs.'), f'Selected partitions differ in {int((~pairdata.same_partition).sum())}/{len(pairdata)} pairs; see Jaccard for partition overlap between fronts.', 'The evidence supports discussing algorithm sensitivity, but does not establish NSGA-III superiority. Review effect sizes, directions and structural costs at the meeting before deciding whether to extend to 30 seeds per subject; this pilot does not extend automatically.', 'Changes in candidate distributions are described jointly by Pareto overlap, objective ranges and HV. Semantic gains and structural costs of selected solutions use matched-seed differences. Per-front Spearman correlations describe objective association; they do not establish causality or universal algorithm superiority.', 'No significance tests or automatic seed extension are included. Any later extension should retain this configuration and account for differences in direction across subjects, preserving the exploratory status of the 10-seed pilot.', '', '## Limitations and Provenance','The paired baseline was checked for completion, 10,000 evaluations, graph hashes, historical configuration snapshot hashes, recalculated objectives for every Pareto partition and selector consistency. Historically, seed 0 is a validation run and the remaining seeds are formal runs; this subset is not presented as a random sample.',
        'Byte differences between current and historical generation configurations reflect the existing reporting/layout migration; historical files were not modified. The complete BALANCE tie-break matches the final dissertation; historical MAX-Q is a sensitivity reference only. See audit.md and pilot_manifest.json.',
        'Original objective calculations and the agreed selection rule are retained. Algorithm differences include the default mating tournament and reference-direction survival/normalization, which are mechanisms of NSGA-III.',
        'Ten seeds cannot establish universal algorithm superiority or overturn the original conclusions. An extension decision should consider effect sizes and consistency within each subject, rather than HV alone.']
    (out/'report.md').write_text('\n'.join(lines)+'\n')
    print(table[['subject','metric','n_pairs','NSGA2_mean','NSGA3_mean','delta_mean','better','worse','tie']].to_string(index=False))
if __name__=='__main__': analyze()
