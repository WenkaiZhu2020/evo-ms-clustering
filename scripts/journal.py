#!/usr/bin/env python3
"""Run staged Journal experiments and verify or replay frozen evidence."""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import yaml


ROOT = Path(__file__).resolve().parents[1]
JOURNAL = ROOT / ".journal"
PREFERENCES = "cd6e00c62ac84f3656f654fcc27986f41bcce965"
S1 = "experiments/01_stage1_leiden_baseline"
S2 = "experiments/02_stage2_nsga_structure_only"
S3 = "experiments/05_stage3_declaration_method_body"
UNIFIED = "experiments/08_journal_unified_analysis"
JOURNAL_RESULTS = "results/journal_unified_analysis"
C4_RESULTS = "results/nsga3_semantic_30seeds"
REFERENCES = ROOT / C4_RESULTS / "reference_directions.npy"
sys.path.insert(0, str(ROOT / "src"))


def load_module(relative):
    spec = importlib.util.spec_from_file_location(Path(relative).stem, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_yaml(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def json_file(path):
    return json.loads(path.read_text(encoding="utf-8"))


def csv_rows(path):
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def seeds_from(spec):
    seeds = []
    for value in filter(None, spec.split(",")):
        first, sep, last = value.partition("-")
        start = int(first)
        stop = int(last) if sep else start
        if start < 0 or stop < start:
            raise ValueError(f"invalid seed range: {value}")
        seeds.extend(range(start, stop + 1))
    if len(seeds) != len(set(seeds)):
        raise ValueError("duplicate seed")
    return seeds


def cohort_for(registry, subject):
    record = registry["subjects"][subject]
    return record, registry["cohorts"][record["cohort"]]


def stage2_dir(subject, cohort):
    return ROOT / "results/stage2/subjects" / subject / "nsga" / cohort["stage2_group"]


def stage3_dir(subject):
    return ROOT / "results/stage3/subjects" / subject / "declaration_method_body"


def fresh_dir(group, name):
    parent = JOURNAL / group
    parent.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=name + "-", dir=parent))


def exact_stage2_hv(subject, cohort, seed):
    directory = stage2_dir(subject, cohort)
    path = directory / f"seed_{seed:02}" / "run_metrics.json"
    if not path.is_file():
        return {"value": None, "source_path": None, "seed": seed}
    metrics = json_file(path)
    require(metrics["seed"] == seed, f"{path}: seed mismatch")
    return {
        "value": metrics["hypervolume"],
        "source_path": path.relative_to(ROOT).as_posix(),
        "seed": seed,
    }


def run_experiment(args, registry):
    record, cohort = cohort_for(registry, args.subject)
    seeds = seeds_from(args.seeds)
    if not seeds:
        raise ValueError("specify at least one seed")
    destination = fresh_dir("runs", f"{args.condition}-{args.subject}")
    declaration = {
        "condition": args.condition, "subject": args.subject, "seeds": seeds,
        "artifact_status": "staged, outside frozen results",
        "git_dirty": bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT, text=True)),
        "git_head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
    }
    if args.condition == "nsga3-4d":
        declaration["reference_directions_sha256"] = hashlib.sha256(REFERENCES.read_bytes()).hexdigest()
    (destination / "request.json").write_text(json.dumps(declaration, indent=2) + "\n")
    print(destination, flush=True)

    if args.condition == "leiden-robustness":
        runner = load_module(f"{S1}/run_seed_robustness.py")
        runner.run_seed_robustness(ROOT, [args.subject], seeds, output_root=destination)
        return

    if args.condition == "leiden":
        stage1 = load_module(f"{S1}/run.py")
        config = load_yaml(ROOT / "configs/experiments/01_stage1_leiden.yml")
        weights = stage1.expected_extracted_evidence_weights(config)
        for seed in seeds:
            profiles = [{**profile, "seed": seed} for profile in stage1._profiles(config)]
            stage1.run_subject(ROOT, args.subject, destination / f"seed_{seed:02}", profiles, weights)
        return

    if args.condition == "nsga2-3d":
        stage2 = load_module(f"{S2}/run_robustness.py")
        bounds_path = destination / "bounds.yml"
        stage2.generate_theoretical_bounds(args.subject, bounds_path, stage2.stage2.CONFIG_PATH)
        frozen = load_yaml(ROOT / cohort["stage2_bounds"])["subjects"].get(args.subject)
        if frozen is not None:
            current = load_yaml(bounds_path)["subjects"][args.subject]
            for key in ("lower_bounds", "upper_bounds", "input_graph_hashes"):
                require(current[key] == frozen[key], f"{args.subject}: prepared bounds differ at {key}")
        stage2.run_robustness(args.subject, seeds, destination / "runs", bounds_path,
                              stage2.stage2.CONFIG_PATH, "formal", False)
        return

    stage3 = load_module(f"{S3}/run.py")
    sem = record["semantic_id"]
    factory = None
    if args.condition == "nsga3-4d":
        import numpy as np
        pilot = load_module("experiments/06_nsga3_semantic_pilot/run.py")
        ref_dirs = np.load(REFERENCES, allow_pickle=False)

        def factory(population_size, seed_labels, max_cluster_ratio):
            require(population_size == len(ref_dirs), "population does not match frozen directions")
            return pilot.build_algorithm(ref_dirs, seed_labels, max_cluster_ratio)

    context = stage3.load_context(sem, contract_path=ROOT / cohort["graph_contract"],
                                  bounds_path=ROOT / cohort["stage2_bounds"], stage2_hv={})
    require(len(context["class_nodes"]) == record["classes"], "registered class count differs")
    for seed in seeds:
        context["stage2_hv"] = exact_stage2_hv(args.subject, cohort, seed)
        stage3.run_seed(sem, seed, destination / f"seed_{seed:02}", context=context,
                        algorithm_factory=factory, retain_population=True)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify(registry):
    files = csv_rows(ROOT / "provenance/journal/assets.csv")
    for row in files:
        path = ROOT / row["path"]
        if row["classification"] == "git_archive":
            data = subprocess.check_output(
                ["git", "show", f"{row['source_ref']}:{row['source_path']}"], cwd=ROOT,
            )
        elif row["git_mode"] == "120000":
            require(path.is_symlink() and path.exists(), f"broken alias: {path}")
            data = os.readlink(path).encode()
        else:
            require(path.is_file() and not path.is_symlink(), f"missing regular file: {path}")
            data = path.read_bytes()
        require(hashlib.sha256(data).hexdigest() == row["sha256"], f"hash mismatch: {path}")
    require(len({row["path"] for row in files}) == len(files), "duplicate inventory paths")
    manifest = json_file(ROOT / C4_RESULTS / "completion_manifest.json")
    keys = {(run["subject"], run["seed"]) for run in manifest["runs"]}
    require(len(keys) == len(manifest["runs"]) == 90, "unexpected C4 seed census")
    for run in manifest["runs"]:
        path = ROOT / C4_RESULTS / run["subject"] / f"seed_{run['seed']:02}"
        require(path.is_dir() and not path.is_symlink(), f"expected a canonical C4 seed directory: {path}")
        metadata = json_file(path / "run_metadata.json")
        require(metadata["evaluations"] == 10_000, f"invalid C4 budget: {path}")
        for name, digest in run["files"].items():
            require(hashlib.sha256((path / name).read_bytes()).hexdigest() == digest,
                    f"C4 original manifest hash mismatch: {path / name}")

    source_hv = csv_rows(ROOT / JOURNAL_RESULTS / "C2_C3_common_3d_front_per_seed.csv")
    for subject in registry["subjects"]:
        record, cohort = cohort_for(registry, subject)
        retained = cohort["retained"]
        sem = record["semantic_id"]
        leiden = ROOT / "results/stage1/subjects" / subject / "leiden_baseline"
        for profile in ("raw_reference_leiden", "ssa_selected_leiden"):
            require(len(csv_rows(leiden / profile / "clustering/stage1_clusters.csv")) == record["classes"],
                    f"{subject}: Stage 1 class count differs")
        if retained["c1_pairs"]:
            scores = csv_rows(leiden.parent / "seed_robustness/ssa_effect_ari.csv")
            require(sorted(int(r["seed"]) for r in scores) == seeds_from(retained["c1_pairs"]),
                    f"{subject}: C1 paired ARI seeds")
        stage2 = seeds_from(retained["nsga2_3d"])
        stage3 = seeds_from(retained["nsga2_4d"])
        found2 = sorted(int(p.parent.name[5:]) for p in stage2_dir(subject, cohort).glob("seed_*/pareto_front.csv"))
        found3 = sorted(int(p.parent.name[5:]) for p in stage3_dir(subject).glob("*/seed_*/pareto_front_4d.csv"))
        require(found2 == stage2 and found3 == stage3, f"{subject}: NSGA-II retained seed ranges changed")
        for seed in stage3:
            layer = "validation" if seed == 0 else "formal"
            meta = json_file(stage3_dir(subject) / layer / f"seed_{seed:02}" / "run_metadata.json")
            require(meta["seed"] == seed and meta["completion_status"] == "completed", f"{subject} seed {seed}: invalid Stage 3")
        found4 = sorted(seed for alg_subject, seed in keys if alg_subject == sem)
        require(found4 == seeds_from(retained["nsga3_4d"]), f"{subject}: invalid C4 seed census")
        for row in (r for r in source_hv if r["subject"] == sem):
            hv = exact_stage2_hv(subject, cohort, int(row["seed"]))["value"]
            require(abs(hv - float(row["stage2_hv"])) < 1e-12, f"{subject}: C3 authority HV differs")
        print(f"{subject}: Leiden 2, C1 pairs {len(seeds_from(retained['c1_pairs']))}, "
              f"II 3D {len(stage2)}, II 4D {len(stage3)}, C3 pairs {len(set(stage2)&set(stage3))}, III 4D {len(found4)}")
    print(f"Verified {len(files)} frozen paths and all 90 original C4 manifest records.")


def replay(args):
    parent = JOURNAL / "replays"
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=args.target + "-", dir=parent) as workspace:
        checkout = Path(workspace) / "checkout"
        ref = PREFERENCES
        if args.target != "supplementary":
            ref = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        subprocess.run(["git", "clone", "--shared", "--quiet", "--no-checkout", str(ROOT), str(checkout)], check=True)
        subprocess.run(["git", "checkout", "--quiet", "--detach", ref], cwd=checkout, check=True)
        print(checkout, flush=True)
        if args.target == "figures":
            command = ["--figure", args.figure] if args.figure else ["--validate-config"]
            subprocess.run([sys.executable, "-B", "scripts/visualization/build_figures.py", *command], cwd=checkout, check=True)
            return
        if args.target == "supplementary":
            tool = f"{S3}/build_supplementary_operating_preference_analysis.py"
            for mode in ("--check", "--write"):
                subprocess.run([sys.executable, "-B", tool, mode], cwd=checkout, check=True)
            return

        sep = checkout / JOURNAL_RESULTS
        for name in ("analyze.py", "write_report.py", "verify.py"):
            subprocess.run([sys.executable, "-B", f"{UNIFIED}/{name}"], cwd=checkout, check=True)
        for name in ("C1_paired_ARI.csv", "C2_retained_dissertation_statistics.csv",
                     "C3_retained_dissertation_statistics.csv", "C4_paired_statistics.csv",
                     "reselected_four_objective_profiles.csv", "reselected_partition_labels.csv"):
            before, after = ROOT / JOURNAL_RESULTS / name, sep / name
            require(before.read_bytes() == after.read_bytes(), f"replayed scientific output differs: {name}")
        print("C1–C4 statistics and BALANCE/MAX-Q reselections are byte-identical.")

def main():
    registry = load_yaml(ROOT / "configs/journal/subjects.yml")
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("verify")
    commands.add_parser("coverage")
    run = commands.add_parser("run")
    run.add_argument("condition", choices=["leiden", "leiden-robustness", "nsga2-3d", "nsga2-4d", "nsga3-4d"])
    run.add_argument("--subject", choices=registry["subjects"], required=True)
    run.add_argument("--seeds", required=True, help="comma-separated seed numbers or inclusive ranges")
    review = commands.add_parser("replay")
    review.add_argument("target", choices=["unified", "supplementary", "figures"])
    review.add_argument("--figure", help="registered figure ID")
    args = parser.parse_args()
    if getattr(args, "figure", None) and args.target != "figures":
        parser.error("--figure requires replay figures")
    if args.command == "coverage":
        for subject in registry["subjects"]:
            item, cohort = cohort_for(registry, subject)
            print(subject, item["cohort"], json.dumps(cohort["retained"]))
    elif args.command == "verify":
        verify(registry)
    elif args.command == "run":
        run_experiment(args, registry)
    else:
        replay(args)


if __name__ == "__main__":
    main()
