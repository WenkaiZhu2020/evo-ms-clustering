#!/usr/bin/env python3
"""Reproducible read-only synthesis; writes only journal_unified_analysis."""
from pathlib import Path
import sys,json,hashlib,subprocess,importlib.util,shutil
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
from evo_ms.analysis.stage3_reporting import paired_wilcoxon,rank_biserial,holm_adjust
from evo_ms.optimization.selection import select_solution
from evo_ms.optimization.stage3_problem import evaluate_four_objective_values
from evo_ms.evaluation.partition_ops import partition_metrics_row
from evo_ms.optimization import encoding
spec=importlib.util.spec_from_file_location('s3',ROOT/'experiments/05_stage3_declaration_method_body/run.py');base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
OUT=ROOT/'results/journal_unified_analysis';OUT.mkdir(exist_ok=True)
PLAN=Path(__file__).with_name('analysis_plan.json');plan=json.loads(PLAN.read_text());S=plan['C4_family']['subjects'];R=ROOT/'results/nsga3_semantic_30seeds';inventory={};expected={}

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def track(p):
 p=Path(p); key=str(p.relative_to(ROOT));digest=sha(p)
 if key in expected:assert digest==expected[key],key
 inventory[key]={'sha256':digest,'bytes':p.stat().st_size};return p

def read(p):return pd.read_csv(track(p),float_precision='round_trip')
def js(p):return json.loads(track(p).read_text())
def save(name,data):pd.DataFrame(data).to_csv(OUT/name,index=False,float_format='%.17g')
for rec in js(R/'pilot_manifest.json')['baseline_runs']:
 for name,digest in rec['files'].items():expected[str(Path(rec['directory'])/name)]=digest
for rec in js(R/'completion_manifest.json')['runs']:
 for name,digest in rec['files'].items():expected[str((R/rec['subject']/f'seed_{rec["seed"]:02d}'/name).relative_to(ROOT))]=digest
track(PLAN);shutil.copyfile(PLAN,OUT/'analysis_plan.json')
profiles=read(ROOT/'results/stage3/cross_subject/operating_preference_analysis/04_selected_profiles_per_seed.csv')
quality=read(R/'pareto_per_seed.csv');hv_audit=[]
selected=[];label_records=[];sensitivity=[];c1=[];c1noise=[];c1summary=[];fixed=[]
METRICS={'coupling':-1,'cohesion':1,'imbalance':-1,'f_semantic':-1,'modularity':1,'k':0,'runtime_seconds':-1}
for subject in S:
 print('reselect',subject,flush=True);ctx=base.load_context(subject);storage=ctx['storage_subject']
 for p in [base.CONFIG_PATH,base.STAGE2_CONFIG_PATH,base.BOUNDS_PATH,base.COMPATIBILITY_CONTRACT_PATH,ctx['extracted_dir']/'class_nodes.csv',ctx['extracted_dir']/'structural_dependencies.csv',base.subject_paths(subject)['graph_edges']]:track(p)
 rb=ROOT/f'results/stage1/subjects/{storage}/seed_robustness'
 a=read(rb/'ssa_effect_ari.csv');assert set(a.seed)==set(range(30));a.insert(0,'subject',subject);c1.extend(a.to_dict('records'))
 n=read(rb/'seed_noise_ari.csv');assert len(n)==435;n.insert(0,'subject',subject);c1noise.extend(n.to_dict('records'))
 c1summary.extend(read(rb/'robustness_summary.csv').to_dict('records'));track(rb/'robustness_metadata.yml')
 for profile in ['raw_reference_leiden','ssa_selected_leiden']:
  d=ROOT/f'results/stage1/subjects/{storage}/leiden_baseline/{profile}';clusters=read(d/'clustering/stage1_clusters.csv')
  mapping=dict(zip(clusters.class_id.astype(str),clusters.cluster_id.astype(int)))
  values=evaluate_four_objective_values(ctx['raw_edges'],ctx['semantic_edges'],mapping,'raw_weight',ctx['semantic_graph_metadata']['total_edge_weight'])
  ph=partition_metrics_row(subject,42,'fixed',ctx['class_nodes'],clusters,ctx['raw_edges'],mapping)
  fixed.append({'subject':subject,'condition':profile,'seed':42,'n_independent_runs':1,**dict(zip(['coupling','cohesion','imbalance','f_semantic'],values)),'modularity':ph['weighted_modularity'],'k':ph['cluster_count'],'evaluation_graph':'G_raw; semantic posthoc on same frozen G_sem'})
  track(d/'metrics/stage1_metrics.csv')
 for algorithm in ['NSGA2','NSGA3']:
  for seed in range(30):
   d=base.output_dir(subject,seed=seed) if algorithm=='NSGA2' else R/subject/f'seed_{seed:02d}'
   front=read(d/'pareto_front_4d.csv');proj=read(d/'projected_front_3d.csv');post=read(d/'posthoc_metrics.csv');meta=js(d/'run_metadata.json')
   assert meta['completion_status']=='completed' and meta['evaluations']==10000
   matrix=front[['pymoo_f0_coupling','pymoo_f1_negative_cohesion','pymoo_f2_imbalance','pymoo_f3_f_semantic']].to_numpy(float)
   norm=np.column_stack([base._normalize_projected(matrix[:,:3],ctx['bounds']),matrix[:,3]])
   hv4=base.calculate_hypervolume(norm,np.full(4,1.1))
   matrix3=proj[['pymoo_f0_coupling','pymoo_f1_negative_cohesion','pymoo_f2_imbalance']].to_numpy(float)
   hv3=base.calculate_hypervolume(base._normalize_projected(matrix3,ctx['bounds']),base.REFERENCE_POINT)
   stored=quality[(quality.subject==subject)&(quality.seed==seed)&(quality.algorithm==algorithm)].iloc[0]
   assert np.isclose(hv4,stored.hv4d,atol=1e-12,rtol=0) and np.isclose(hv3,stored.projected_hv,atol=1e-12,rtol=0)
   hv_audit.append({'subject':subject,'seed':seed,'algorithm':algorithm,'hv4_recomputed':hv4,'hv4_stored':stored.hv4d,'hv3_recomputed':hv3,'hv3_stored':stored.projected_hv,'max_abs_difference':max(abs(hv4-stored.hv4d),abs(hv3-stored.projected_hv)),'bounds_source':'configs/experiments/stage2_robustness_bounds.yml','ref_3d':'1.1,1.1,1.1','ref_4d':'1.1,1.1,1.1,1.1','semantic_bounds':'0,1'})
   joined=proj.merge(post[['solution_id','weighted_modularity','cluster_count']],on='solution_id',validate='one_to_one')
   feasible=joined[joined.feasible.astype(bool)].to_dict('records');assert feasible
   balance=select_solution(post.to_dict('records'),proj.to_dict('records'))['solution_id']
   maxq=min(feasible,key=lambda x:(-x['weighted_modularity'],x['imbalance'],x['coupling'],-x['cohesion'],x['original_f_semantic'],x['solution_id']))['solution_id']
   if algorithm=='NSGA2':
    reference=profiles[(profiles.subject==subject)&(profiles.seed==seed)&(profiles.stage=='stage3')]
    assert balance==reference[reference.profile=='BALANCE'].iloc[0].selected_solution_id
    assert maxq==reference[reference.profile=='MODULARITY_ANCHOR'].iloc[0].selected_solution_id
    assert maxq==js(d/'selected_solution.json')['selected_solution_id']
   else:assert balance==js(d/'selected_solution.json')['selected_solution_id']
   for name,chosen in [('BALANCE',balance),('MAX-Q',maxq)]:
    obj=front[front.solution_id==chosen].iloc[0];ph=post[post.solution_id==chosen].iloc[0]
    qbest=max(x['weighted_modularity'] for x in feasible)
    selected.append({'subject':subject,'algorithm':algorithm,'seed':seed,'profile':name,'solution_id':chosen,**{key:obj[key] for key in ['coupling','cohesion','imbalance','f_semantic']},'semantic_retention':1-obj.f_semantic,'modularity':ph.weighted_modularity,'k':ph.cluster_count,'runtime_seconds':meta['runtime_seconds'],'Q_best':qbest,'relative_Q_loss':(qbest-ph.weighted_modularity)/abs(qbest),'partition':obj.label_vector,'source':str(d.relative_to(ROOT))})
    labels=json.loads(obj.label_vector)
    assert len(labels)==len(ctx['class_nodes'])
    label_records.extend({'subject':subject,'algorithm':algorithm,'seed':seed,'profile':name,'class_id':c,'cluster_id':int(l)} for c,l in zip(ctx['class_nodes'].class_id,labels))
 save('reselected_four_objective_profiles.csv',selected)
sel=pd.DataFrame(selected);save('reselected_partition_labels.csv',label_records);save('HV_independent_audit.csv',hv_audit)
front=read(R/'pareto_per_seed.csv');assert len(front)==180
pair=[];desc=[];tests=[]
def compare(left,right,comparison,profile,metrics,infer=False):
 assert left.index.equals(right.index) and len(left)==30
 subject=left.iloc[0]['subject']
 for metric,direction in metrics.items():
  l=left[metric].to_numpy(float);r=right[metric].to_numpy(float);delta=r-l;delta[np.abs(delta)<1e-12]=0
  if 'partition' in left and metric not in ['runtime_seconds']:
   same=[json.loads(a)==json.loads(b) for a,b in zip(left['partition'],right['partition'])]
   for i,v in enumerate(same):
    if v:assert abs(delta[i])<1e-10;delta[i]=0
  pair.extend({'comparison':comparison,'subject':subject,'profile':profile,'seed':int(seed),'metric':metric,'left':float(a),'right':float(b),'delta':float(c)} for seed,a,b,c in zip(left.index,l,r,delta))
  row={'comparison':comparison,'subject':subject,'profile':profile,'metric':metric,'n_pairs':30,'direction':direction,'left_mean':l.mean(),'right_mean':r.mean(),'left_median':np.median(l),'right_median':np.median(r),'left_std':l.std(ddof=1),'right_std':r.std(ddof=1),'delta_mean':delta.mean(),'delta_median':np.median(delta),'delta_std':delta.std(ddof=1),'better':int((delta*direction>0).sum()) if direction else None,'worse':int((delta*direction<0).sum()) if direction else None,'tie':int((delta==0).sum()),'mean_median_sign_discordant':bool(delta.mean()*np.median(delta)<0)}
  desc.append(row)
  if infer:
   w,p=paired_wilcoxon(delta);tests.append({**row,'wilcoxon_statistic':w,'raw_p':p,'rank_biserial':rank_biserial(delta),'family':'C4_Holm_24','effect_sign':'right minus left; positive higher, not automatically better'})
for subject in S:
 for profile in ['BALANCE','MAX-Q']:
  part=sel[(sel.subject==subject)&(sel.profile==profile)]
  left=part[part.algorithm=='NSGA2'].set_index('seed').sort_index();right=part[part.algorithm=='NSGA3'].set_index('seed').sort_index()
  compare(left,right,'C4_selected',profile,METRICS)
  if profile=='BALANCE':compare(left,right,'C4_infer_selected',profile,{k:METRICS[k] for k in ['f_semantic','coupling','cohesion','imbalance','modularity']},True)
 for alg in ['NSGA2','NSGA3']:
  part=sel[(sel.subject==subject)&(sel.algorithm==alg)]
  b=part[part.profile=='BALANCE'].set_index('seed').sort_index();m=part[part.profile=='MAX-Q'].set_index('seed').sort_index()
  compare(m,b,'selection_sensitivity',alg,METRICS)
  sensitivity.append({'subject':subject,'algorithm':alg,'n':30,'same_partitions':sum(json.loads(a)==json.loads(z) for a,z in zip(m.partition,b.partition))})
 part=front[front.subject==subject]
 compare(part[part.algorithm=='NSGA2'].set_index('seed').sort_index(),part[part.algorithm=='NSGA3'].set_index('seed').sort_index(),'C4_front','none',{'hv4d':1,'projected_hv':1,'spearman_semantic_coupling':0},True)
# Keep full descriptive front distributions separate from inferential endpoints.
save('pareto_per_seed.csv',front);front.groupby(['subject','algorithm']).agg({c:['mean','median','std','min','max'] for c in front.select_dtypes('number').columns if c!='seed'}).to_csv(OUT/'pareto_descriptive.csv')
assert len(tests)==24
adj=holm_adjust([t['raw_p'] for t in tests])
for row,p in zip(tests,adj):row.update(holm_p=p,significant=p<=.05)
save('C4_paired_statistics.csv',tests);save('all_paired_differences.csv',pair);save('all_descriptive_comparisons.csv',desc);save('selection_partition_sensitivity.csv',sensitivity)
save('C1_paired_ARI.csv',c1);save('C1_dependent_seed_noise_pairs.csv',c1noise);save('C1_retained_robustness_summary.csv',c1summary);save('fixed_Leiden_shared_graph_evaluation.csv',fixed)
# Preserve actual per-seed common-space front comparisons for C2/C3.
hv=read(ROOT/'results/stage3/cross_subject/stage2_comparison/paired_per_seed.csv')[['subject','seed','stage2_hv','stage3_projected_hv']]
assert len(hv)==90
hvrows=[]
for subject in S:
    ctx=base.load_context(subject)
    v=next(row for row in fixed if row['subject']==subject and row['condition']=='raw_reference_leiden')
    matrix=np.asarray([[v['coupling'],-v['cohesion'],v['imbalance']]],dtype=float)
    singleton=base.calculate_hypervolume(base._normalize_projected(matrix,ctx['bounds']),base.REFERENCE_POINT)
    for row in hv[hv.subject==subject].to_dict('records'):
        current=front[(front.subject==subject)&(front.seed==row['seed'])&(front.algorithm=='NSGA2')].iloc[0].projected_hv
        assert np.isclose(current,row['stage3_projected_hv'],atol=1e-12,rtol=0)
        hvrows.append({**row,'leiden_raw_singleton_3d_hv':singleton,'C2_delta_front_minus_fixed':row['stage2_hv']-singleton,'C3_delta_stage3_minus_stage2':row['stage3_projected_hv']-row['stage2_hv']})
save('C2_C3_common_3d_front_per_seed.csv',hvrows)
# Retain dissertation inference rather than redefining its families.
c2=read(ROOT/'results/stage2/cross_subject/formal_statistics/paired_selected_vs_leiden_wilcoxon.csv');save('C2_retained_dissertation_statistics.csv',c2)
c3=read(ROOT/'results/stage3/cross_subject/operating_preference_analysis/09_balance_primary_statistics.csv');save('C3_retained_dissertation_statistics.csv',c3)
st2=profiles[(profiles.stage=='stage2')&(profiles.profile=='BALANCE')].copy();st2['algorithm']='NSGA2_3obj';st2=st2.rename(columns={'weighted_modularity':'modularity','cluster_count':'k'})
# Actual matched C2/C3 values saved without recomputing or changing historical p-values.
for subject in S:
 left=st2[st2.subject==subject].set_index('seed').sort_index()
 right=sel[(sel.subject==subject)&(sel.algorithm=='NSGA2')&(sel.profile=='BALANCE')].set_index('seed').sort_index()
 compare(left,right,'C3_selected','BALANCE',{k:METRICS[k] for k in ['coupling','cohesion','imbalance','f_semantic','modularity','k']})
 fixedrow=next(x for x in fixed if x['subject']==subject and x['condition']=='raw_reference_leiden')
 baseline=pd.DataFrame([{**fixedrow,'seed':seed} for seed in range(30)]).set_index('seed')
 compare(baseline,left,'C2_vs_fixed_Leiden','BALANCE',{k:METRICS[k] for k in ['coupling','cohesion','imbalance','f_semantic','modularity','k']})
save('all_paired_differences.csv',pair);save('all_descriptive_comparisons.csv',desc)
unified=[]
for subject in S:
 for condition,frame in [('Leiden_raw_fixed',pd.DataFrame([x for x in fixed if x['subject']==subject and x['condition']=='raw_reference_leiden'])),('Leiden_SSA_fixed',pd.DataFrame([x for x in fixed if x['subject']==subject and x['condition']=='ssa_selected_leiden'])),('NSGA2_3obj_BALANCE',st2[st2.subject==subject]),('NSGA2_4obj_BALANCE',sel[(sel.subject==subject)&(sel.algorithm=='NSGA2')&(sel.profile=='BALANCE')]),('NSGA3_4obj_BALANCE',sel[(sel.subject==subject)&(sel.algorithm=='NSGA3')&(sel.profile=='BALANCE')])]:
  for metric in ['coupling','cohesion','imbalance','f_semantic','modularity','k']:
   v=frame[metric].to_numpy(float);unified.append({'subject':subject,'condition':condition,'metric':metric,'n':len(v),'mean':v.mean(),'median':np.median(v),'std':v.std(ddof=1) if len(v)>1 else None})
save('all_conditions_comparable_metrics.csv',unified)
track(ROOT/'experiments/06_nsga3_semantic_pilot/analyze.py');track(ROOT/'configs/experiments/07_nsga3_semantic_30seeds.yml');track(ROOT/'results/stage3/cross_subject/operating_preference_analysis/01_selector_definitions.json')
issues=[{'id':'C1_noise_nonindependence','detail':'435 raw-seed pairs share partitions; historical Mann-Whitney p-values not reused as independent confirmatory evidence. Overlapping distances do not prove equivalence.'},{'id':'C1_scope','detail':'Retained 30-seed artifacts provide matched ARI and raw labels; no full SSA per-seed labels found in this robustness directory. Fixed seed42 raw/SSA metrics cannot stand in for 30 paired structural runs. Native raw/SSA modularities use different graphs.'},{'id':'C2_unit','detail':'Fixed Leiden seed42 reference is repeated for one-sample differences, not 30 independent Leiden runs; retain dissertation Bonferroni families.'},{'id':'selection_lineage','detail':'Runtime MAX-Q is not final BALANCE authority. Dissertation MODULARITY_ANCHOR tie-break differs from historical runtime prose; all90 historical chosen IDs crosschecked.'},{'id':'reporting_legacy','detail':'Stage3 stage2_comparison paired_per_seed retains old MAX-Q selected fields; use only its selector-independent HV provenance, not its selected metrics.'},{'id':'runtime','detail':'NSGA3 seeds0-9 serial,10-29 max2 processes; runtime is descriptive, not controlled algorithm speed inference.'}]
(OUT/'issues.json').write_text(json.dumps(issues,ensure_ascii=False,indent=2)+'\n')
(OUT/'provenance.json').write_text(json.dumps({'source_commit':base.git_head(),'input_evidence_commit':'5b2bd72b9657743ed5da45bd74302491ecd897a8','analysis_implementation_commit':base.git_head(),'git_dirty_at_analysis':bool(subprocess.check_output(['git','status','--porcelain'],cwd=ROOT,text=True).strip()),'python':sys.version,'inputs':inventory,'analysis_script_sha256':sha(Path(__file__)),'analysis_plan_sha256':sha(PLAN),'C4_family_size':24,'no_optimization':True,'historical_data_modified':False},indent=2)+'\n')
print(pd.DataFrame(tests)[['subject','metric','delta_mean','delta_median','raw_p','holm_p','rank_biserial','significant']].to_string(index=False))
