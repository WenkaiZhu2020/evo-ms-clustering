#!/usr/bin/env python3
"""Extend the frozen pilot to seeds 0..29 without rewriting or rerunning it."""
from __future__ import annotations
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import importlib.util
import json
import os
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
ORIGINAL=ROOT/CFG['reuse_pilot_root']
original_cfg=pilot.CFG
for key in ['baseline_config','search_config','subjects','algorithm','population_size','generations','expected_evaluations','reference_directions','selection_rule','baseline_balance_source']:
    if CFG[key]!=original_cfg[key]: raise ValueError(f'pilot scientific setting changed: {key}')
pilot.CONFIG=CONFIG
pilot.CFG=CFG
pilot.OUT=ROOT/CFG['output_root']
OUT=pilot.OUT


def verify_pilot():
    evidence=json.loads((ORIGINAL/'completion_manifest.json').read_text())
    if evidence['completed_runs']!=30: raise ValueError('pilot is incomplete')
    for record in evidence['runs']:
        for filename,digest in record['files'].items():
            path=ORIGINAL/record['subject']/f'seed_{record["seed"]:02d}'/filename
            if pilot.base.sha256_file(path)!=digest: raise ValueError(f'pilot changed: {path}')
    return evidence


def prepare():
    verify_pilot()
    manifest=pilot.prepare()
    limitations=[value.replace('1-9 formal','1-29 formal') for value in manifest['limitations']]
    if limitations!=manifest['limitations']:
        manifest['limitations']=limitations
        pilot.save(OUT/'pilot_manifest.json',manifest)
    refs=ORIGINAL/'reference_directions.npy'
    if pilot.base.sha256_file(refs)!=manifest['reference_directions_sha256']:
        raise ValueError('reference directions differ from frozen pilot')
    for subject in CFG['subjects']:
        context=pilot.base.load_context(subject)
        for seed in range(10):
            source=ORIGINAL/subject/f'seed_{seed:02d}'
            pilot.base.validate_run_output(source,context)
            target=OUT/subject/f'seed_{seed:02d}'
            target.parent.mkdir(parents=True,exist_ok=True)
            if target.is_symlink():
                if target.resolve()!=source.resolve(): raise ValueError(f'incorrect imported link: {target}')
            elif target.exists(): raise FileExistsError(f'refusing to replace imported target: {target}')
            else: target.symlink_to(os.path.relpath(source,target.parent),target_is_directory=True)
    info={'reuse_root':CFG['reuse_pilot_root'],'reused_seeds':list(range(10)),
          'new_seeds':CFG['new_seeds'],'concurrency':CFG['concurrency'],
          'reference_directions_identical':True,'scientific_parameters_identical':True,
          'pilot_completion_manifest_sha256':pilot.base.sha256_file(ORIGINAL/'completion_manifest.json'),
          'implementation_commit':pilot.base.git_head(),
          'runtime_limitation':'seeds 0-9 ran serially, new seeds use up to two independent processes; runtime is not a controlled benchmark'}
    target=OUT/'extension_manifest.json'
    if not target.exists(): pilot.save(target,info)
    return manifest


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
