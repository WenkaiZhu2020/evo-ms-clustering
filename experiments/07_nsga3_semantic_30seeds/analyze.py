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
    text=report.read_text().replace('四目标 pilot 分析','四目标 30-seed 扩展分析').replace('/30；每系统最多 10 seeds（0–9）','/90；每系统 30 seeds（0–29）')
    text=text.replace('seed 0 的历史角色为 validation，其余为 formal','seed 0 的历史角色为 validation，其余为 formal')
    text=text.replace('建议会议先审查效应大小、方向与结构代价，再决定是否有必要扩展到每系统30 seeds；本次不自动扩展。','本次按用户授权补齐至每系统30 seeds，没有扩大subject、目标或调参。')
    text=text.replace('10 seeds 不能证明算法普遍优越或重写原结论；是否扩展应结合各系统效应大小和一致性，而非仅比较 HV。','30 seeds 仍限于三个固定系统与同一组参数，不能证明算法普遍优越或直接重写原结论。')
    text=text.replace('本次不报告显著性检验，也不自动扩展 seeds。若后续扩大，应固定此配置并结合系统间方向差异决定，保留 10-seed pilot 的探索性性质。','本次30-seed扩展报告描述性指标，不新增统计检验，也不改变原论文结论。原10-seed作为先导结果单独保留。')
    text=text.replace('不将此子集伪称为随机抽样','seeds 0–9为原pilot，10–29为本次新增')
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
    text+='\n## 原pilot与新增seeds的方向稳定性\n\n|系统|seed block|n|semantic loss Δ mean|Δ median|Better/Worse/Tie|\n|---|---|---:|---:|---:|---|\n'
    for row in blocks[blocks.metric=='f_semantic'].to_dict('records'):
        text+=f'|{row["subject"]}|{row["seed_block"]}|{row["n_pairs"]}|{row["delta_mean"]:+.6g}|{row["delta_median"]:+.6g}|{int(row["better"])}/{int(row["worse"])}/{int(row["tie"])}|\n'
    text+='\n原10-seed pilot目录保持不变；本目录seeds 0–9为相对符号链接，只复用而未重跑。新增60 runs最多2进程并发，原pilot串行，因此runtime只作描述。配置、目标、算子、预算及reference direction数组均与pilot一致。\n'
    report.write_text(text)
if __name__=='__main__':main()
