#!/usr/bin/env python3
"""Extend the frozen pilot to seeds 0..29 without rewriting or rerunning it."""
from __future__ import annotations
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import yaml

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('pilot30_core',ROOT/'experiments/06_nsga3_semantic_pilot/run.py')
pilot=importlib.util.module_from_spec(spec)
spec.loader.exec_module(pilot)
CONFIG=ROOT/'configs/experiments/07_nsga3_semantic_30seeds.yml'
CFG=yaml.safe_load(CONFIG.read_text())
original_cfg=pilot.CFG
for key in ['baseline_config','search_config','subjects','algorithm','population_size','generations','expected_evaluations','reference_directions','selection_rule','baseline_balance_source']:
    if CFG[key]!=original_cfg[key]: raise ValueError(f'pilot scientific setting changed: {key}')
pilot.CONFIG=CONFIG
pilot.CFG=CFG
pilot.OUT=ROOT/CFG['output_root']
OUT=pilot.OUT


def verify_pilot():
    source = OUT / 'pilot_completion_manifest.json'
    extension = json.loads((OUT / 'extension_manifest.json').read_text())
    if pilot.base.sha256_file(source) != extension['pilot_completion_manifest_sha256']:
        raise ValueError('pilot completion manifest changed')
    evidence = json.loads(source.read_text())
    expected = {(subject, seed) for subject in CFG['subjects'] for seed in range(10)}
    keys = [(record['subject'], record['seed']) for record in evidence['runs']]
    if len(keys) != evidence['completed_runs'] or len(keys) != len(expected) or set(keys) != expected:
        raise ValueError('pilot is incomplete')
    for record in evidence['runs']:
        directory = OUT / record['subject'] / f"seed_{record['seed']:02d}"
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError(f'not a canonical seed directory: {directory}')
        for filename, digest in record['files'].items():
            if pilot.base.sha256_file(directory / filename) != digest:
                raise ValueError(f'pilot changed: {directory / filename}')
    return evidence


def prepare():
    verify_pilot()
    return pilot.prepare()


def run_all():
    prepare()
    tasks=[]
    for subject in CFG['subjects']:
        for seed in CFG['new_seeds']:
            directory=OUT/subject/f'seed_{seed:02d}'
            meta=directory/'run_metadata.json'
            if meta.exists() and json.loads(meta.read_text()).get('completion_status')=='completed':
                pilot.base.validate_run_output(directory,pilot.base.load_context(subject))
                print(f'validated existing {subject} {seed}',flush=True)
            else: tasks.append((subject,seed))
    def worker(subject,seed):
        logs=OUT/'driver_logs';logs.mkdir(exist_ok=True)
        log=logs/f'{subject}_seed_{seed:02d}.log'
        with log.open('a') as handle:
            result=subprocess.run([sys.executable,'-u',str(Path(__file__).resolve()),'--subject',subject,'--seed',str(seed)],cwd=ROOT,stdout=handle,stderr=subprocess.STDOUT)
        return subject,seed,result.returncode,str(log.relative_to(ROOT))
    failed=[]
    with ThreadPoolExecutor(max_workers=CFG['concurrency']) as pool:
        futures=[pool.submit(worker,*task) for task in tasks]
        for future in as_completed(futures):
            subject,seed,code,log=future.result()
            print(f'{subject} seed={seed} status={"completed" if code==0 else "failed"} log={log}',flush=True)
            if code: failed.append((subject,seed,log))
    verify_pilot()
    if failed: raise RuntimeError(f'failed extension runs: {failed}')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--prepare',action='store_true')
    parser.add_argument('--all',action='store_true')
    parser.add_argument('--subject',choices=CFG['subjects'])
    parser.add_argument('--seed',type=int,choices=CFG['new_seeds'])
    args=parser.parse_args()
    if args.prepare: prepare()
    elif args.all: run_all()
    elif args.subject is not None and args.seed is not None: pilot.run(args.subject,args.seed)
    else: parser.error('use --prepare, --all, or --subject and --seed (10-29)')
if __name__=='__main__':main()
