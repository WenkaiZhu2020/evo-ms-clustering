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
    lines=['# NSGA-III 四目标 pilot 分析','',f'完成配对数：{len(data)//2}/30；每系统最多 10 seeds（0–9）。结果仅用于探索性验证，未进行显著性检验。','',
        'Δ = NSGA-III − NSGA-II；std 为样本标准差（ddof=1）。k 无预设优劣方向。历史 runtime 不构成受控性能比较。','',
        '|系统|指标|n|NSGA-II mean|NSGA-III mean|Δ mean|Better/Worse/Tie|','|---|---|---:|---:|---:|---:|---|']
    for r in summary:
        bwt=f'{r["better"]}/{r["worse"]}/{r["tie"]}' if r['direction'] else f'无方向 / tie={r["tie"]}'
        lines.append(f'|{r["subject"]}|{r["metric"]}|{r["n_pairs"]}|{r["NSGA2_mean"]:.6g}|{r["NSGA3_mean"]:.6g}|{r["delta_mean"]:+.6g}|{bwt}|')
    lines+=['','完整 mean/median/std、逐 seed 差值见 selected_summary.csv、paired_deltas.csv。Pareto objective ranges、HV 和相关性见 pareto_per_seed.csv 与 pareto_summary.csv。',
        '', '4D HV 使用原理论 3D bounds 加 semantic [0,1]，统一 reference point=(1.1,1.1,1.1,1.1)；复用现有 HV 实现，不使用每次 front 的经验范围归一化。', '', '## 各系统观察']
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
        lines += ['',f'### {subject}',f'完成 {int(s.n_pairs)} 对，selected partition 相同 {same} 对。semantic loss 均值变化 {s.delta_mean:+.6g}，改善/退化/持平={int(s.better)}/{int(s.worse)}/{int(s.tie)}。',
            f'改善语义的 {improved} 个 seeds 中，{trade} 个至少有一个结构目标退化；平均 front partition Jaccard={overlap:.3f}。',
            'selected 均值 Δ：'+', '.join(f'{key}={value:+.6g}' for key,value in structural.items())+'。',
            f'平均非支配解数 II/III={f.loc["NSGA2","nd_count"]:.2f}/{f.loc["NSGA3","nd_count"]:.2f}；4D HV={f.loc["NSGA2","hv4d"]:.6g}/{f.loc["NSGA3","hv4d"]:.6g}；semantic–coupling Spearman 均值={f.loc["NSGA2","spearman_semantic_coupling"]:.3f}/{f.loc["NSGA3","spearman_semantic_coupling"]:.3f}。']
    semantic_deltas=table[table.metric=='f_semantic'].set_index('subject').delta_mean
    lines+=['','## 初步解释与后续范围', f'三个系统 selected semantic loss 均值 Δ：{semantic_deltas.to_dict()}。'+('改善方向不一致。' if (semantic_deltas>0).any() and (semantic_deltas<0).any() else '方向需结合逐seed结果与结构成本解读。'), f'全部配对中 selected partition 改变 {int((~pairdata.same_partition).sum())}/{len(pairdata)}；front 的相同partition比例另见 Jaccard。', '当前证据支持继续讨论算法敏感性，不支持直接宣称NSGA-III更优。建议会议先审查效应大小、方向与结构代价，再决定是否有必要扩展到每系统30 seeds；本次不自动扩展。', '搜索候选分布的变化由 Pareto 重叠、objective ranges 和 HV 共同描述；selected solution 的语义改善及结构成本按同 seed 差值判断。目标相关性用各 front 的 Spearman 描述，不能据此推断因果或算法普遍优越。', '本次不报告显著性检验，也不自动扩展 seeds。若后续扩大，应固定此配置并结合系统间方向差异决定，保留 10-seed pilot 的探索性性质。', '', '## 限制与溯源','配对 baseline 已检查完成状态、10,000 evaluations、图 hash、历史 config snapshot hash、全部 Pareto 划分目标重算及选择器一致性。seed 0 的历史角色为 validation，其余为 formal；不将此子集伪称为随机抽样。',
        '当前配置与历史生成配置字节不同是已有的 reporting/layout migration；历史文件未修改。完整 BALANCE tie-break 对齐终稿；historical MAX-Q 仅作敏感性参考。详见 audit.md 与 pilot_manifest.json。',
        '保留原始函数的目标计算与选择规则。算法差异包括默认 mating tournament 与 reference-direction survival/normalization；这些属于 NSGA-III 算法机制。',
        '10 seeds 不能证明算法普遍优越或重写原结论；是否扩展应结合各系统效应大小和一致性，而非仅比较 HV。']
    (out/'report.md').write_text('\n'.join(lines)+'\n')
    print(table[['subject','metric','n_pairs','NSGA2_mean','NSGA3_mean','delta_mean','better','worse','tie']].to_string(index=False))
if __name__=='__main__': analyze()
