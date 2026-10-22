"""Verify algorithm-only substitution retains the same initial evaluation pool."""
import importlib.util
from pathlib import Path
import numpy as np
from pymoo.optimize import minimize
from pymoo.util.ref_dirs import get_reference_directions
from evo_ms.optimization.problem import build_nsga2_algorithm

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('pilot',ROOT/'experiments/06_nsga3_semantic_pilot/run.py')
pilot=importlib.util.module_from_spec(spec)
spec.loader.exec_module(pilot)


def test_initial_evaluations_identical_for_both_algorithms():
    ctx=pilot.base.load_context('jpetstore')
    records=pilot.build_structure_aware_seed_records(ctx['class_nodes'],ctx['raw_edges'],ctx['stage1_raw_baseline'],
        seed=0,config=ctx['initialization_config'],max_cluster_ratio=ctx['max_cluster_ratio'])
    labels=[r['labels'] for r in records]
    refs=get_reference_directions('energy',4,100,seed=1)
    assert refs.shape==(100,4)
    assert np.allclose(refs.sum(axis=1),1)
    problem=pilot.build_four_objective_problem(ctx['class_nodes'],ctx['raw_edges'],ctx['semantic_edges'],
        'raw_weight',seed=0,max_cluster_ratio=ctx['max_cluster_ratio'])
    old=build_nsga2_algorithm(100,seed_labels=labels,max_cluster_ratio=ctx['max_cluster_ratio'])
    new=pilot.build_algorithm(refs,labels,ctx['max_cluster_ratio'])
    a=minimize(problem,old,('n_gen',1),seed=0)
    b=minimize(problem,new,('n_gen',1),seed=0)
    def pool(result):
        return sorted((tuple(x),tuple(f),tuple(g)) for x,f,g in zip(result.pop.get('X'),result.pop.get('F'),result.pop.get('G')))
    assert pool(a)==pool(b)
    assert a.algorithm.evaluator.n_eval==b.algorithm.evaluator.n_eval==100
    assert np.all(b.pop.get('G')<=0)


def test_balance_cohesion_tie_break_precedes_solution_id():
    from evo_ms.optimization.selection import select_solution
    rows=[dict(solution_id='a', feasible=True, coupling=.2,cohesion=1.,imbalance=.3,label_vector='[0,1]'),
          dict(solution_id='z', feasible=True, coupling=.2,cohesion=2.,imbalance=.3,label_vector='[0,1]'),
          dict(solution_id='outside', feasible=True, coupling=.1,cohesion=3.,imbalance=0.,label_vector='[0,1]')]
    post=[dict(solution_id=r['solution_id'],weighted_modularity=.9 if r['solution_id']=='outside' else 1.,
               cluster_count=2,max_cluster_ratio=.5,singleton_ratio=1.) for r in rows]
    assert select_solution(post,rows)['solution_id']=='z'


def test_all_90_historical_balance_selections_unchanged():
    import pandas as pd
    authority=pd.read_csv(ROOT/'results/stage3/cross_subject/operating_preference_analysis/04_selected_profiles_per_seed.csv')
    from evo_ms.optimization.selection import select_solution
    count=0
    for row in authority[(authority.stage=='stage3')&(authority.profile=='BALANCE')].to_dict('records'):
        directory=pilot.baseline_dir(row['subject'],int(row['seed']))
        front=pilot.base._read_stage3_csv(directory/'projected_front_3d.csv')
        post=pilot.base._read_stage3_csv(directory/'posthoc_metrics.csv')
        result=select_solution(post.to_dict('records'),front.to_dict('records'))
        assert result['solution_id']==row['selected_solution_id']
        count+=1
    assert count==90
