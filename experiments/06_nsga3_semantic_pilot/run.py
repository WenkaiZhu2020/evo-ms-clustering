#!/usr/bin/env python3
"""Isolated NSGA-III pilot; reuse frozen Stage 3 scientific and reporting seams."""
from __future__ import annotations
import argparse
import importlib.util
import importlib.metadata
import json
import platform
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
import numpy as np
import pandas as pd
import yaml
from pymoo.algorithms.moo.nsga3 import NSGA3
from pymoo.util.ref_dirs import get_reference_directions
from evo_ms.optimization.problem import (LabelVectorSampling, UniformLabelCrossover,
    LabelReassignmentMutation, CanonicalLabelRepair, admissibility_violation)
from evo_ms.optimization.initialization import build_structure_aware_seed_records
from evo_ms.optimization.stage3_problem import build_four_objective_problem
from evo_ms.optimization.search import run_nsga2
from evo_ms.evaluation.partition_ops import partition_metrics_row
from evo_ms.optimization import encoding

spec = importlib.util.spec_from_file_location('frozen_stage3', ROOT / 'experiments/05_stage3_declaration_method_body/run.py')
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
CONFIG = ROOT / 'configs/experiments/06_nsga3_semantic_pilot.yml'
CFG = yaml.safe_load(CONFIG.read_text())
OUT = ROOT / CFG['output_root']


def json_safe(value):
    if isinstance(value, dict):
        return {key: json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not np.isfinite(value):
        return None
    return value


def save(path, value):
    path.write_text(json.dumps(json_safe(value), indent=2, allow_nan=False) + '\n')


def build_algorithm(refs, seed_labels, max_cluster_ratio):
    return NSGA3(ref_dirs=refs, pop_size=CFG['population_size'],
        sampling=LabelVectorSampling(seed_labels=seed_labels, max_cluster_ratio=max_cluster_ratio).operator,
        crossover=UniformLabelCrossover(max_cluster_ratio=max_cluster_ratio).operator,
        mutation=LabelReassignmentMutation(max_cluster_ratio=max_cluster_ratio).operator,
        repair=CanonicalLabelRepair(max_cluster_ratio=max_cluster_ratio).operator,
        eliminate_duplicates=True)


def baseline_dir(subject, seed):
    return base.output_dir(subject, seed=seed)


def audit_baseline(subject, seed, context):
    directory = baseline_dir(subject, seed)
    meta = json.loads((directory / 'run_metadata.json').read_text())
    assert meta['completion_status'] == 'completed'
    assert meta['seed'] == seed and meta['subject'] == subject
    assert meta['population_size'] == CFG['population_size']
    assert meta['generations'] == CFG['generations'] and meta['evaluations'] == CFG['expected_evaluations']
    assert meta['g_sem_graph_hash'] == context['semantic_graph_hash']
    snapshot = directory / 'config_snapshot.yml'
    snapshot_source = 'own_run'
    if not snapshot.exists():
        snapshot = baseline_dir(subject, 1) / 'config_snapshot.yml'
        snapshot_source = 'same_subject_seed01_matching_hash'
    assert meta['config_sha256'] == base.sha256_file(snapshot)
    validation = base.validate_run_output(directory, context)
    front = base._read_stage3_csv(directory / 'pareto_front_4d.csv')
    posthoc = []
    for row in front.to_dict('records'):
        labels = np.asarray(json.loads(row['label_vector']), dtype=int)
        assert np.all(admissibility_violation(labels, len(context['class_nodes']), context['max_cluster_ratio']) <= 0)
        clusters = encoding.to_clusters_frame(labels, context['class_nodes'])
        posthoc.append(partition_metrics_row(subject, seed, row['solution_id'], context['class_nodes'],
            clusters, context['raw_edges'], encoding.to_cluster_by_class(labels, context['class_nodes'])))
    _, selected = base._project_front(front.to_dict('records'), posthoc)
    historical = json.loads((directory / 'selected_solution.json').read_text())
    authority = pd.read_csv(ROOT / CFG['baseline_balance_source'], float_precision='round_trip')
    reference = authority[(authority.subject == subject) & (authority.seed == seed) & (authority.stage == 'stage3') & (authority.profile == 'BALANCE')].iloc[0]
    assert selected[0]['solution_id'] == reference['selected_solution_id']
    chosen = next(row for row in front.to_dict('records') if row['solution_id'] == selected[0]['solution_id'])
    for key in ['coupling', 'cohesion', 'imbalance', 'f_semantic']:
        assert np.isclose(float(chosen[key]), float(reference[key]), atol=1e-12, rtol=0)
    target = OUT / 'baseline_balance' / subject / f'seed_{seed:02d}'
    target.mkdir(parents=True, exist_ok=True)
    baseline_selected = {'selected_solution_id': chosen['solution_id'], 'selected_projected_row': selected[0],
        'selected_four_objective_row': chosen,
        'selected_posthoc_metrics': next(row for row in posthoc if row['solution_id'] == chosen['solution_id']),
        'source_front': base.relative(directory / 'pareto_front_4d.csv'),
        'source_authority': CFG['baseline_balance_source'], 'historical_maxq_unchanged': True}
    target_file = target / 'selected_solution.json'
    if target_file.exists():
        assert json.loads(target_file.read_text()) == json_safe(baseline_selected)
    else:
        save(target_file, baseline_selected)

    selection_match = selected[0]['solution_id'] == historical['selected_solution_id']
    return {'subject': subject, 'seed': seed, 'directory': base.relative(directory),
        'historical_commit': meta['implementation_commit'], 'validation': validation,
        'config_snapshot_source': snapshot_source, 'config_snapshot_path': base.relative(snapshot),
        'selection_match': selection_match, 'balance_authority_match': True,
        'balance_selected_path': base.relative(target_file), 'balance_selected_sha256': base.sha256_file(target_file), 'historical_selection': historical['selected_projected_row'],
        'current_selection': selected[0],
        'files': {p.name: base.sha256_file(p) for p in directory.iterdir() if p.is_file()}}


def prepare():
    OUT.mkdir(parents=True, exist_ok=True)
    manifest_path = OUT / 'pilot_manifest.json'
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
        for path, digest in manifest['input_hashes'].items():
            assert base.sha256_file(ROOT / path) == digest, path
        assert manifest['pilot_config_sha256'] == base.sha256_file(CONFIG)
        assert manifest['reference_directions_sha256'] == base.sha256_file(OUT / 'reference_directions.npy')
        for record in manifest['baseline_runs']:
            for filename, digest in record['files'].items():
                assert base.sha256_file(ROOT / record['directory'] / filename) == digest
        for record in manifest['baseline_runs']:
            assert base.sha256_file(ROOT / record['balance_selected_path']) == record['balance_selected_sha256']
        return manifest
    versions = {d.metadata['Name']: d.version for d in importlib.metadata.distributions()}
    (OUT / 'requirements-lock.txt').write_text(''.join(f'{k}=={v}\n' for k,v in sorted(versions.items())))
    refs = get_reference_directions(**{'name': CFG['reference_directions']['method'],
        'n_dim': 4, 'n_points': 100, 'seed': CFG['reference_directions']['seed']})
    assert refs.shape == (100, 4) and np.allclose(refs.sum(axis=1), 1)
    np.save(OUT / 'reference_directions.npy', refs)
    hashes, baselines = {}, []
    for subject in CFG['subjects']:
        context = base.load_context(subject)
        assert len(context['class_nodes']) == base.EXPECTED_COUNTS[subject]
        assert context['population_size'] == CFG['population_size'] and context['generations'] == CFG['generations']
        paths = [context['extracted_dir'] / name for name in ['class_nodes.csv','structural_dependencies.csv']]
        paths += list((ROOT / 'data/semantic_graphs/declaration_method_body' / subject).glob('*'))
        paths += list((ROOT / 'data/embeddings/declaration_method_body' / subject).glob('*'))
        paths += list((ROOT / 'data/semantic_text/declaration_method_body' / subject).glob('*'))
        paths += [ROOT / 'configs/subjects' / f'{context["storage_subject"]}.yml', base.subject_paths(subject)['stage1_clusters']]
        for path in paths:
            if path.is_file(): hashes[base.relative(path)] = base.sha256_file(path)
        for seed in CFG['seeds']:
            print(f'audit baseline {subject} {seed}', flush=True)
            baselines.append(audit_baseline(subject, seed, context))
    for path in [ROOT / CFG['baseline_balance_source'], ROOT / 'src/evo_ms/optimization/selection.py', CONFIG, base.CONFIG_PATH, base.STAGE2_CONFIG_PATH, base.BOUNDS_PATH, base.COMPATIBILITY_CONTRACT_PATH]:
        hashes[base.relative(path)] = base.sha256_file(path)
    manifest = {'experiment_id': CFG['experiment_id'], 'representation_id': base.REPRESENTATION_ID,
        'implementation_commit': base.git_head(), 'python': sys.version, 'platform': platform.platform(),
        'versions': versions, 'subjects': CFG['subjects'], 'seeds': CFG['seeds'], 'baseline_runs': baselines,
        'input_hashes': hashes, 'pilot_config_sha256': base.sha256_file(CONFIG),
        'reference_directions': CFG['reference_directions'], 'reference_directions_sha256': base.sha256_file(OUT / 'reference_directions.npy'),
        'limitations': ['seed 0 is historical validation; 1-9 formal', 'runtime is historical, not a controlled hardware benchmark',
            'current YAML reporting paths differ from generation snapshot; scientific graph contract and all saved objectives/selection checked',
            'full dissertation BALANCE tie-break used for both algorithms; historical MAX-Q kept only for sensitivity'],
        'created_utc': base.utc_now()}
    save(manifest_path, manifest)
    (OUT / 'pilot_config_snapshot.yml').write_bytes(CONFIG.read_bytes())
    pd.DataFrame([{'subject': s,'classes': base.EXPECTED_COUNTS[s], 'seed': k} for s in CFG['subjects'] for k in CFG['seeds']]).to_csv(OUT/'subject_seed_manifest.csv',index=False)
    return manifest


def run(subject, seed):
    assert subject in CFG['subjects'] and seed in CFG['seeds']
    manifest = prepare()
    if not all(r['balance_authority_match'] for r in manifest['baseline_runs']):
        raise RuntimeError('Baseline BALANCE authority mismatch')
    directory = OUT / subject / f'seed_{seed:02d}'
    if directory.exists():
        meta_path = directory / 'run_metadata.json'
        if meta_path.exists() and json.loads(meta_path.read_text()).get('completion_status') == 'completed':
            base.validate_run_output(directory, base.load_context(subject))
            print(f'validated existing {subject} {seed}', flush=True)
            return
        raise FileExistsError(f'refusing to overwrite incomplete run: {directory}')
    directory.mkdir(parents=True)
    started = time.perf_counter()
    save(directory/'status.json', {'status':'running','start_utc':base.utc_now()})
    try:
        context = base.load_context(subject)
        records = build_structure_aware_seed_records(context['class_nodes'], context['raw_edges'],
            context['stage1_raw_baseline'], seed=seed, config=context['initialization_config'], max_cluster_ratio=context['max_cluster_ratio'])
        problem = build_four_objective_problem(context['class_nodes'], context['raw_edges'], context['semantic_edges'],
            'raw_weight', seed=seed, max_cluster_ratio=context['max_cluster_ratio'])
        refs = np.load(OUT / 'reference_directions.npy')
        algorithm = build_algorithm(refs, [r['labels'] for r in records], context['max_cluster_ratio'])
        def progress(alg):
            if alg.n_gen == 1 or alg.n_gen % 10 == 0:
                with (directory / 'progress.log').open('a') as handle:
                    handle.write(f'{base.utc_now()} generation={alg.n_gen} evaluations={alg.evaluator.n_eval}\n')
        search_start = time.perf_counter()
        result = run_nsga2(problem, algorithm, seed=seed, generations=CFG['generations'], callback=progress)
        search_seconds = time.perf_counter() - search_start
        assert result.algorithm.evaluator.n_eval == CFG['expected_evaluations']
        x, f, g, diagnostic = base._front_arrays(result)
        assert np.all(g <= 0), 'infeasible front'
        rows, labels, posthoc = base._solution_rows(context, seed, x, f, g, records)
        projected, selected = base._project_front(rows, posthoc)
        selected = selected[0]
        selected_row = next(r for r in rows if r['solution_id'] == selected['solution_id'])
        selected_posthoc = next(r for r in posthoc if r['solution_id'] == selected['solution_id'])
        partition = pd.DataFrame([r for r in labels if r['solution_id'] == selected['solution_id']])[['class_id','class_name','cluster_id']]
        for name, frame in [('pareto_front_4d',rows),('partition_labels',labels),('projected_front_3d',projected),('posthoc_metrics',posthoc),('selected_partition',partition)]:
            base._write_stage3_csv(pd.DataFrame(frame), directory / f'{name}.csv')
        matrix = pd.DataFrame(projected)[['pymoo_f0_coupling','pymoo_f1_negative_cohesion','pymoo_f2_imbalance']].to_numpy(float)
        hv = base.calculate_hypervolume(base._normalize_projected(matrix,context['bounds']),base.REFERENCE_POINT)
        save(directory/'projected_hypervolume.json',{'stored_value':hv,'reference_point':base.REFERENCE_POINT.tolist()})
        save(directory/'selected_solution.json',{'selected_solution_id': selected['solution_id'],
            'selected_four_objective_row':selected_row,'selected_projected_row':selected,
            'selected_posthoc_metrics':selected_posthoc,'selected_partition':partition.to_dict('records'),
            'selection_input_schema':['solution_id','feasible','coupling','cohesion','imbalance','is_injected_seed','label_vector'],
            'semantic_objective_used_for_selection':False})
        save(directory/'objective_redundancy.json',base._redundancy(rows))
        elapsed = time.perf_counter()-started
        validation = base.validate_run_output(directory,context)
        saved_front = base._read_stage3_csv(directory / 'pareto_front_4d.csv')
        saved_posthoc = base._read_stage3_csv(directory / 'posthoc_metrics.csv')
        replay = base._project_front(saved_front.to_dict('records'), saved_posthoc.to_dict('records'))[1][0]
        assert replay['solution_id'] == selected['solution_id']
        np.savez_compressed(directory / 'final_population.npz', X=result.pop.get('X'), F=result.pop.get('F'), G=result.pop.get('G'))
        (directory / 'config_snapshot.yml').write_bytes(CONFIG.read_bytes())
        meta = {'experiment_id':CFG['experiment_id'],'representation_id':base.REPRESENTATION_ID,
            'subject':subject,'seed':seed,'algorithm':'NSGA3','completion_status':'completed',
            'implementation_commit':base.git_head(),'config_hash':base.sha256_file(CONFIG),
            'input_hash':context['semantic_graph_metadata']['input_aggregate_sha256'],
            'g_sem_graph_hash':context['semantic_graph_hash'],'g_raw_hash':base._frame_sha256(context['raw_edges']),
            'population_size':100,'generations':100,'evaluations':int(result.algorithm.evaluator.n_eval),
            'runtime_seconds':elapsed,'search_seconds':search_seconds,'validation':validation,
            'front_diagnostics':diagnostic,'end_utc':base.utc_now()}
        save(directory/'run_metadata.json',meta)
        save(directory/'status.json',{'status':'completed'})
        (directory/'run.log').write_text(f'{subject} seed={seed} completed runtime={elapsed:.3f}s search={search_seconds:.3f}s evaluations={meta["evaluations"]}\n')
        print((directory/'run.log').read_text(),flush=True)
    except Exception:
        (directory/'error.log').write_text(traceback.format_exc())
        save(directory/'status.json',{'status':'failed','elapsed_seconds':time.perf_counter()-started})
        raise


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--prepare',action='store_true')
    parser.add_argument('--all',action='store_true')
    parser.add_argument('--subject',choices=CFG['subjects'])
    parser.add_argument('--seed',type=int,choices=CFG['seeds'])
    args=parser.parse_args()
    if args.prepare: prepare()
    elif args.all:
        for s in CFG['subjects']:
            for k in CFG['seeds']: run(s,k)
    elif args.subject is not None and args.seed is not None: run(args.subject,args.seed)
    else: parser.error('use --prepare, --all, or --subject and --seed')
if __name__=='__main__': main()
