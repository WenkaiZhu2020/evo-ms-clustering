"""A/B/C ablation of Stage 2 empirical admissibility constraints.

This is an isolated hybrid Leiden->NSGA-II diagnostic.  It recreates the
structure-aware seed generation and all label operators locally so a removed
constraint cannot be reintroduced by formal repair during initialization,
crossover, mutation, or evaluation.  Objectives and selector are unchanged.
"""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from typing import Any

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from evo_ms.evaluation.partition_metrics import _weighted_modularity
from evo_ms.optimization import encoding
from evo_ms.optimization.objectives import evaluate_structural_objectives

SUBJECTS = ["daytrader", "xerces-j"]
ARMS = ["A_current", "B_no_singleton", "C_no_empirical_thresholds"]
SEEDS = list(range(10))
POPULATION_SIZE = 100
GENERATIONS = 100
RAW_WEIGHT_COLUMN = "raw_weight"
REFERENCE_POINT = np.asarray([1.1, 1.1, 1.1], dtype=float)
BOUNDS_PATH = ROOT / "configs/experiments/stage2_robustness_bounds.yml"
DEFAULT_OUTPUT = ROOT / "results/stage2_constraint_ablation"


def _module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"could not load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


stage2 = _module("stage2_constraint_ablation_stage2", ROOT / "experiments/02_stage2_nsga_structure_only/run.py")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _policy(arm: str) -> tuple[bool, bool]:
    """Return (enforce_max_cluster_ratio, enforce_singleton_ratio)."""
    if arm == "A_current":
        return True, True
    if arm == "B_no_singleton":
        return True, False
    if arm == "C_no_empirical_thresholds":
        return False, False
    raise ValueError(f"unknown arm: {arm}")


def _ensure_min_k(labels: np.ndarray) -> np.ndarray:
    repaired = labels.copy()
    while len(set(repaired.tolist())) < min(2, len(repaired)):
        counts = Counter(repaired.tolist())
        largest, _ = max(counts.items(), key=lambda item: (item[1], -item[0]))
        members = np.flatnonzero(repaired == largest)
        if len(members) <= 1:
            break
        repaired[members[-1]] = max(counts) + 1
        repaired = encoding.canonical_relabel(repaired)
    return repaired


def _ensure_max_k(labels: np.ndarray, class_count: int) -> np.ndarray:
    repaired = labels.copy()
    while len(set(repaired.tolist())) > class_count - 1:
        counts = Counter(repaired.tolist())
        source = max(counts)
        target = min(label for label in counts if label != source)
        repaired[repaired == source] = target
        repaired = encoding.canonical_relabel(repaired)
    return repaired


def _split_oversized(labels: np.ndarray, class_count: int) -> np.ndarray:
    repaired = labels.copy()
    max_size = max(1, int(np.floor(0.40 * class_count)))
    for _ in range(class_count):
        counts = Counter(repaired.tolist())
        largest, size = max(counts.items(), key=lambda item: item[1])
        if size <= max_size:
            break
        overflow = np.flatnonzero(repaired == largest)[max_size:]
        next_label = max(counts) + 1
        for start in range(0, len(overflow), max_size):
            repaired[overflow[start : start + max_size]] = next_label
            next_label += 1
        repaired = encoding.canonical_relabel(repaired)
    return repaired


def _merge_singletons(labels: np.ndarray, class_count: int) -> np.ndarray:
    repaired = labels.copy()
    max_singletons = max(0, int(np.floor(0.15 * class_count)))
    max_size = max(1, int(np.floor(0.40 * class_count)))
    for _ in range(class_count * 2):
        counts = Counter(repaired.tolist())
        singleton_labels = sorted(label for label, count in counts.items() if count == 1)
        if len(singleton_labels) <= max_singletons:
            break
        singleton = singleton_labels[0]
        index = int(np.flatnonzero(repaired == singleton)[0])
        targets = [label for label, count in sorted(counts.items(), key=lambda item: (item[1], item[0])) if label != singleton and count < max_size]
        if targets:
            repaired[index] = targets[0]
        elif len(singleton_labels) >= 2:
            repaired[index] = singleton_labels[1]
        else:
            break
        repaired = encoding.canonical_relabel(repaired)
    return repaired


def _repair(labels: np.ndarray, class_count: int, arm: str) -> np.ndarray:
    """Arm-local repair.  No formal repair function is called."""
    repaired = encoding.canonical_relabel(np.asarray(labels, dtype=int).reshape(-1))
    if class_count <= 1:
        return repaired
    enforce_max, enforce_singletons = _policy(arm)
    repaired = _ensure_min_k(repaired)
    if enforce_max:
        repaired = _split_oversized(repaired, class_count)
    if enforce_singletons:
        repaired = _merge_singletons(repaired, class_count)
    repaired = _ensure_min_k(repaired)
    repaired = _ensure_max_k(repaired, class_count)
    return encoding.canonical_relabel(repaired)


def _constraints(labels: np.ndarray, class_count: int, arm: str) -> np.ndarray:
    sizes = np.asarray(list(Counter(np.asarray(labels, dtype=int).tolist()).values()), dtype=float)
    k = len(sizes)
    max_ratio = 0.0 if not len(sizes) else float(sizes.max() / class_count)
    singleton_ratio = 0.0 if class_count == 0 else float(np.sum(sizes == 1) / class_count)
    values: list[float] = []
    enforce_max, enforce_singletons = _policy(arm)
    if enforce_max:
        values.append(max_ratio - 0.40)
    if enforce_singletons:
        values.append(singleton_ratio - 0.15)
    # Legal label-vector bounds are retained in every arm.
    values.extend([float(2 - k), float(k - (class_count - 1))])
    return np.asarray(values, dtype=float)


def _diagnostics(labels: np.ndarray, class_count: int) -> dict[str, Any]:
    sizes = np.asarray(list(Counter(np.asarray(labels, dtype=int).tolist()).values()), dtype=int)
    k = int(len(sizes))
    singleton_ratio = 0.0 if class_count == 0 else float(np.sum(sizes == 1) / class_count)
    max_ratio = 0.0 if len(sizes) == 0 else float(sizes.max() / class_count)
    return {
        "cluster_count": k,
        "singleton_ratio": singleton_ratio,
        "max_cluster_ratio": max_ratio,
        "pathological": bool(singleton_ratio > 0.5 or max_ratio > 0.5),
    }


class _FixedSampling:
    def __init__(self, rows: np.ndarray) -> None:
        from pymoo.core.sampling import Sampling
        initial = np.asarray(rows, dtype=int).copy()
        class Impl(Sampling):
            def _do(self, problem, n_samples, **kwargs):
                if n_samples != len(initial):
                    raise ValueError("fixed sampling requires the configured population size")
                return initial.copy()
        self.operator = Impl()


class _LocalRepair:
    def __init__(self, arm: str) -> None:
        from pymoo.core.repair import Repair
        class Impl(Repair):
            def _do(self, problem, X, **kwargs):
                return np.asarray([_repair(row, problem.n_var, arm) for row in np.asarray(X, dtype=int)], dtype=int)
        self.operator = Impl()


class _LocalCrossover:
    def __init__(self, arm: str) -> None:
        from pymoo.core.crossover import Crossover
        class Impl(Crossover):
            def __init__(self) -> None:
                super().__init__(2, 2, prob=0.9)
            def _do(self, problem, X, *args, random_state=None, **kwargs):
                rng = random_state if isinstance(random_state, np.random.Generator) else np.random.default_rng(random_state)
                _, matings, _ = X.shape
                mask = rng.random((matings, problem.n_var)) < 0.5
                offspring = np.empty_like(X, dtype=int)
                offspring[0] = np.where(mask, X[0], X[1])
                offspring[1] = np.where(mask, X[1], X[0])
                for child in range(2):
                    for mating in range(matings):
                        offspring[child, mating] = _repair(offspring[child, mating], problem.n_var, arm)
                return offspring
        self.operator = Impl()


class _LocalMutation:
    def __init__(self, arm: str) -> None:
        from pymoo.core.mutation import Mutation
        class Impl(Mutation):
            def __init__(self) -> None:
                super().__init__(prob=1.0, prob_var=None)
            def _do(self, problem, X, *args, random_state=None, **kwargs):
                rng = random_state if isinstance(random_state, np.random.Generator) else np.random.default_rng(random_state)
                mutated = np.asarray(X, dtype=int).copy()
                probabilities = self.get_prob_var(problem, size=(len(mutated), 1))
                mask = rng.random(mutated.shape) < probabilities
                for row_index in range(len(mutated)):
                    labels = encoding.canonical_relabel(mutated[row_index])
                    existing = sorted(set(labels.tolist()))
                    next_label = max(existing, default=-1) + 1
                    for variable in np.flatnonzero(mask[row_index]):
                        choices = existing + [next_label]
                        labels[variable] = int(rng.choice(choices))
                        if labels[variable] == next_label:
                            existing.append(next_label)
                            next_label += 1
                    mutated[row_index] = _repair(labels, problem.n_var, arm)
                return mutated
        self.operator = Impl()


def _problem(class_nodes: pd.DataFrame, raw_edges: pd.DataFrame, arm: str):
    from pymoo.core.problem import ElementwiseProblem
    class Impl(ElementwiseProblem):
        def __init__(self) -> None:
            self.class_nodes = class_nodes.reset_index(drop=True).copy()
            self.edges = raw_edges.reset_index(drop=True).copy()
            super().__init__(n_var=len(self.class_nodes), n_obj=3, n_ieq_constr=len(_constraints(np.zeros(len(self.class_nodes), dtype=int), len(self.class_nodes), arm)), xl=0, xu=len(self.class_nodes) - 1, vtype=int)
        def _evaluate(self, x, out, *args, **kwargs) -> None:
            labels = _repair(x, len(self.class_nodes), arm)
            coupling, cohesion, imbalance = evaluate_structural_objectives(self.edges, encoding.to_cluster_by_class(labels, self.class_nodes), RAW_WEIGHT_COLUMN)
            out["F"] = np.asarray([coupling, -cohesion, imbalance], dtype=float)
            out["G"] = _constraints(labels, len(self.class_nodes), arm)
    return Impl()


def _algorithm(initial: np.ndarray, arm: str):
    from pymoo.algorithms.moo.nsga2 import NSGA2
    return NSGA2(pop_size=POPULATION_SIZE, sampling=_FixedSampling(initial).operator,
                 crossover=_LocalCrossover(arm).operator, mutation=_LocalMutation(arm).operator,
                 repair=_LocalRepair(arm).operator, eliminate_duplicates=True)


def _adjacency(edges: pd.DataFrame) -> dict[str, tuple[str, ...]]:
    mapping: dict[str, set[str]] = {}
    for row in edges.to_dict("records"):
        left, right = str(row["source"]), str(row["target"])
        mapping.setdefault(left, set()).add(right)
        mapping.setdefault(right, set()).add(left)
    return {key: tuple(sorted(value)) for key, value in mapping.items()}


def _grouping_labels(class_count: int, raw_edges: pd.DataFrame, index_by_id: dict[str, int], target: int, arm: str) -> np.ndarray:
    parent = np.arange(class_count, dtype=int)
    sizes = np.ones(class_count, dtype=int)
    cluster_count = class_count
    limit = max(1, int(np.floor(.40 * class_count))) if _policy(arm)[0] else class_count
    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return int(index)
    for row in raw_edges.sort_values([RAW_WEIGHT_COLUMN, "source", "target"], ascending=[False, True, True]).to_dict("records"):
        if cluster_count <= target:
            break
        left, right = index_by_id.get(str(row["source"])), index_by_id.get(str(row["target"]))
        if left is None or right is None:
            continue
        left, right = find(left), find(right)
        if left == right or sizes[left] + sizes[right] > limit:
            continue
        if sizes[left] < sizes[right]:
            left, right = right, left
        parent[right] = left
        sizes[left] += sizes[right]
        cluster_count -= 1
    return _repair(np.asarray([find(index) for index in range(class_count)], dtype=int), class_count, arm)


def _seed_records(class_nodes: pd.DataFrame, raw_edges: pd.DataFrame, leiden: pd.DataFrame, seed: int, config: dict[str, Any], arm: str) -> list[np.ndarray]:
    ids = class_nodes.class_id.astype(str).tolist()
    index_by_id = {class_id: index for index, class_id in enumerate(ids)}
    lookup = dict(zip(leiden.class_id.astype(str), leiden.cluster_id.astype(int), strict=True))
    raw_leiden = encoding.canonical_relabel(np.asarray([lookup[class_id] for class_id in ids], dtype=int))
    rng = np.random.default_rng(10_000 + seed)
    records = [_repair(raw_leiden, len(ids), arm)]
    adjacency = _adjacency(raw_edges)
    perturb = config.get("perturbations", {})
    if bool(perturb.get("enabled", True)):
        for fraction in [float(value) for value in perturb.get("fractions", [])]:
            for _ in range(int(perturb.get("per_fraction", 0))):
                labels = raw_leiden.copy()
                for index in rng.choice(len(labels), size=max(1, int(round(fraction * len(labels)))), replace=False):
                    neighbours = [labels[index_by_id[item]] for item in adjacency.get(ids[index], ()) if item in index_by_id]
                    labels[index] = int(rng.choice(neighbours if neighbours else labels))
                records.append(_repair(labels, len(ids), arm))
    grouping = config.get("graph_groupings", {})
    if bool(grouping.get("enabled", True)):
        targets = {max(2, min(len(ids), len(set(raw_leiden.tolist())) + int(offset))) for offset in grouping.get("target_offsets_from_raw_leiden", [])}
        if bool(grouping.get("include_sqrt_target", True)):
            targets.add(int(np.ceil(np.sqrt(len(ids)) * 2.0)))
        records.extend(_grouping_labels(len(ids), raw_edges, index_by_id, target, arm) for target in sorted(targets))
    unique, seen = [], set()
    for labels in records:
        key = tuple(_repair(labels, len(ids), arm).tolist())
        if key not in seen:
            seen.add(key)
            unique.append(np.asarray(key, dtype=int))
    return unique


def _initial_population(class_count: int, seed_records: list[np.ndarray], seed: int, arm: str) -> np.ndarray:
    rng = np.random.default_rng(50_000 + seed)
    rows = [np.asarray(row, dtype=int) for row in seed_records[:POPULATION_SIZE]]
    while len(rows) < POPULATION_SIZE:
        raw = rng.integers(0, class_count, size=class_count, dtype=int)
        rows.append(_repair(raw, class_count, arm))
    return np.asarray(rows, dtype=int)


def _front(population) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    from pymoo.util.nds.non_dominated_sorting import NonDominatedSorting
    labels = np.asarray(population.get("X"), dtype=int)
    objectives = np.asarray(population.get("F"), dtype=float)
    constraints = np.atleast_2d(np.asarray(population.get("G"), dtype=float))
    feasible = np.all(constraints <= 0.0, axis=1)
    labels, objectives, constraints = labels[feasible], objectives[feasible], constraints[feasible]
    if not len(labels):
        raise RuntimeError("no feasible population")
    indices = np.asarray(NonDominatedSorting().do(objectives, only_non_dominated_front=True), dtype=int)
    return labels[indices], objectives[indices], constraints[indices]


def _hypervolume(objectives: np.ndarray, bounds: dict[str, Any]) -> float:
    from pymoo.indicators.hv import HV
    lower, upper = np.asarray(bounds["lower_bounds"], float), np.asarray(bounds["upper_bounds"], float)
    return float(HV(ref_point=REFERENCE_POINT)((np.asarray(objectives, float) - lower) / (upper - lower)))


def _selected(front_rows: list[dict[str, Any]]) -> dict[str, Any]:
    return min(front_rows, key=lambda row: (-float(row["weighted_modularity"]), float(row["coupling"]), -float(row["cohesion"]), float(row["imbalance"]), tuple(row["labels"])))


def _context(subject: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any], dict[str, Any]]:
    subject_config = stage2._load_subject_config(ROOT, subject)
    _, extracted, raw_edges = stage2._raw_graph_inputs(ROOT, subject, subject_config)
    class_nodes = extracted["class_nodes"]
    leiden = stage2._frozen_raw_leiden_baseline(ROOT, subject, class_nodes)
    config = stage2.load_yaml(stage2.CONFIG_PATH)
    bounds = yaml.safe_load(BOUNDS_PATH.read_text(encoding="utf-8"))["subjects"][subject]
    return class_nodes, raw_edges, leiden, dict(config["initialization"]), bounds


def _run_one(subject: str, arm: str, seed: int, output: Path) -> None:
    from pymoo.optimize import minimize
    class_nodes, raw_edges, leiden, initialization, bounds = _context(subject)
    records = _seed_records(class_nodes, raw_edges, leiden, seed, initialization, arm)
    initial = _initial_population(len(class_nodes), records, seed, arm)
    result = minimize(_problem(class_nodes, raw_edges, arm), _algorithm(initial, arm), termination=("n_gen", GENERATIONS), seed=seed, verbose=False)
    labels, objectives, constraints = _front(result.pop)
    front_rows = []
    seen: set[tuple[int, ...]] = set()
    for vector, values, constraint in zip(labels, objectives, constraints, strict=True):
        canonical = encoding.canonical_relabel(vector)
        key = tuple(canonical.tolist())
        if key in seen:
            continue
        seen.add(key)
        weighted = float(_weighted_modularity(raw_edges, encoding.to_cluster_by_class(canonical, class_nodes), RAW_WEIGHT_COLUMN))
        front_rows.append({"subject": subject, "arm": arm, "seed": seed, "labels": canonical.tolist(), "coupling": float(values[0]), "cohesion": -float(values[1]), "imbalance": float(values[2]), "weighted_modularity": weighted, "modularity": weighted, "feasible": bool(np.all(constraint <= 0.0)), **_diagnostics(canonical, len(class_nodes))})
    selected = _selected(front_rows)
    seed_dir = output / subject / arm / f"seed_{seed:02d}"
    seed_dir.mkdir(parents=True, exist_ok=True)
    export_front = [{key: value for key, value in row.items() if key != "labels"} for row in front_rows]
    pd.DataFrame(export_front).to_csv(seed_dir / "final_front_diagnostics.csv", index=False)
    pd.DataFrame([{key: value for key, value in selected.items() if key != "labels"}]).to_csv(seed_dir / "selected_solution_metrics.csv", index=False)
    pd.DataFrame([{"subject": subject, "arm": arm, "seed": seed, "seed_record_count": len(records), "final_feasible_individual_count": int(np.sum(np.all(np.asarray(result.pop.get("G"), float) <= 0.0, axis=1))), "final_pareto_front_size": len(front_rows), "final_hypervolume": _hypervolume(np.asarray([[row["coupling"], -row["cohesion"], row["imbalance"]] for row in front_rows]), bounds)}]).to_csv(seed_dir / "summary.csv", index=False)


def _mean_std(frame: pd.DataFrame, group: list[str], metrics: list[str]) -> pd.DataFrame:
    rows = []
    for key, values_frame in frame.groupby(group, sort=True):
        key_values = key if isinstance(key, tuple) else (key,)
        base = dict(zip(group, key_values, strict=True))
        for metric in metrics:
            values = values_frame[metric].astype(float)
            rows.append({**base, "metric": metric, "mean": float(values.mean()), "std": float(values.std(ddof=1)), "median": float(values.median()), "min": float(values.min()), "max": float(values.max()), "count": int(len(values))})
    return pd.DataFrame(rows)


def _leiden_metrics(subject: str) -> dict[str, Any]:
    class_nodes, raw_edges, leiden, _, _ = _context(subject)
    labels = encoding.canonical_relabel(leiden.cluster_id.to_numpy(int))
    coupling, cohesion, imbalance = evaluate_structural_objectives(raw_edges, encoding.to_cluster_by_class(labels, class_nodes), RAW_WEIGHT_COLUMN)
    weighted = float(_weighted_modularity(raw_edges, encoding.to_cluster_by_class(labels, class_nodes), RAW_WEIGHT_COLUMN))
    return {"subject": subject, "arm": "Leiden_baseline", "seed": -1, "weighted_modularity": weighted, "modularity": weighted, "coupling": coupling, "cohesion": cohesion, "imbalance": imbalance, **_diagnostics(labels, len(class_nodes))}


def _summarize(output: Path) -> None:
    summaries = pd.concat([pd.read_csv(path) for path in sorted(output.glob("*/*/seed_*/summary.csv"))], ignore_index=True)
    fronts = pd.concat([pd.read_csv(path) for path in sorted(output.glob("*/*/seed_*/final_front_diagnostics.csv"))], ignore_index=True)
    selected = pd.concat([pd.read_csv(path) for path in sorted(output.glob("*/*/seed_*/selected_solution_metrics.csv"))], ignore_index=True)
    summaries.to_csv(output / "all_seed_summaries.csv", index=False)
    fronts.to_csv(output / "all_final_front_diagnostics.csv", index=False)
    selected.to_csv(output / "selected_solution_metrics_by_seed.csv", index=False)
    _mean_std(summaries, ["subject", "arm"], ["final_hypervolume", "final_pareto_front_size", "final_feasible_individual_count"]).to_csv(output / "hypervolume_and_run_summary.csv", index=False)
    pathology = fronts.groupby(["subject", "arm"], as_index=False).agg(front_solution_count=("seed", "size"), seed_count=("seed", "nunique"), pathological_fraction=("pathological", "mean"), pathological_count=("pathological", "sum"), singleton_gt_0_5_fraction=("singleton_ratio", lambda x: float((x > .5).mean())), max_cluster_gt_0_5_fraction=("max_cluster_ratio", lambda x: float((x > .5).mean())))
    pathology.to_csv(output / "front_pathology_summary.csv", index=False)
    _mean_std(fronts, ["subject", "arm"], ["cluster_count", "singleton_ratio", "max_cluster_ratio", "weighted_modularity", "coupling", "cohesion", "imbalance"]).to_csv(output / "front_distribution_summary.csv", index=False)
    selected_summary = _mean_std(selected, ["subject", "arm"], ["weighted_modularity", "modularity", "coupling", "cohesion", "imbalance", "cluster_count", "singleton_ratio", "max_cluster_ratio"])
    selected_summary.to_csv(output / "selected_solution_comparison.csv", index=False)
    leiden = pd.DataFrame([_leiden_metrics(subject) for subject in SUBJECTS])
    leiden.to_csv(output / "leiden_baseline_metrics.csv", index=False)
    answers = []
    for subject in SUBJECTS:
        hv = summaries.loc[summaries.subject == subject].groupby("arm").final_hypervolume.mean()
        path = pathology.loc[pathology.subject == subject].set_index("arm")
        sel = selected.loc[selected.subject == subject].groupby("arm").mean(numeric_only=True)
        answers.extend([
            {"subject": subject, "question": "a_B_vs_A_singleton_constraint_redundancy", "answer": "reported", "evidence": f"HV B-A={hv['B_no_singleton'] - hv['A_current']:.9f}; selected weighted_modularity B-A={sel.loc['B_no_singleton','weighted_modularity'] - sel.loc['A_current','weighted_modularity']:.9f}; pathology B={path.loc['B_no_singleton','pathological_fraction']:.6f}, A={path.loc['A_current','pathological_fraction']:.6f}"},
            {"subject": subject, "question": "b_C_vs_B_max_cluster_net_effect", "answer": "reported", "evidence": f"HV C-B={hv['C_no_empirical_thresholds'] - hv['B_no_singleton']:.9f}; pathology C={path.loc['C_no_empirical_thresholds','pathological_fraction']:.6f}, B={path.loc['B_no_singleton','pathological_fraction']:.6f}; selected weighted_modularity C-B={sel.loc['C_no_empirical_thresholds','weighted_modularity'] - sel.loc['B_no_singleton','weighted_modularity']:.9f}"},
        ])
    day_c = selected.loc[(selected.subject == "daytrader") & (selected.arm == "C_no_empirical_thresholds")].mean(numeric_only=True)
    day_leiden = leiden.loc[leiden.subject == "daytrader"].iloc[0]
    answers.append({"subject": "daytrader", "question": "c_C_tradeoff_vs_Leiden", "answer": "imbalance_lower_modularity_lower" if day_c.imbalance < day_leiden.imbalance and day_c.weighted_modularity < day_leiden.weighted_modularity else "different_pattern", "evidence": f"C selected mean imbalance={day_c.imbalance:.9f}, Leiden={day_leiden.imbalance:.9f}; C selected mean weighted_modularity={day_c.weighted_modularity:.9f}, Leiden={day_leiden.weighted_modularity:.9f}"})
    pd.DataFrame(answers).to_csv(output / "answers.csv", index=False)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--subject", choices=SUBJECTS)
    parser.add_argument("--arm", choices=ARMS)
    parser.add_argument("--seed", type=int, choices=SEEDS)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--summarize-only", action="store_true")
    args = parser.parse_args()
    output = args.output_dir
    output.mkdir(parents=True, exist_ok=True)
    if not args.summarize_only:
        for subject in ([args.subject] if args.subject else SUBJECTS):
            for arm in ([args.arm] if args.arm else ARMS):
                for seed in ([args.seed] if args.seed is not None else SEEDS):
                    print(f"running subject={subject} arm={arm} seed={seed}", flush=True)
                    _run_one(subject, arm, seed, output)
    if len(list(output.glob("*/*/seed_*/summary.csv"))) == len(SUBJECTS) * len(ARMS) * len(SEEDS):
        _summarize(output)
    manifest = {"subjects": SUBJECTS, "arms": {"A_current": "max<=0.40 and singleton<=0.15 in local repair and G", "B_no_singleton": "max<=0.40 retained; singleton repair and G removed", "C_no_empirical_thresholds": "both empirical repairs and G constraints removed"}, "legal_constraints_all_arms": "2 <= k <= n-1", "objectives": ["coupling min", "cohesion max", "imbalance min"], "initialization": "Leiden, Leiden perturbations, graph grouping, and random fill recreated locally under each arm's repair", "selection_rule": "existing weighted-modularity ordering", "population_size": POPULATION_SIZE, "generations": GENERATIONS, "seeds": SEEDS, "bounds_path": str(BOUNDS_PATH.relative_to(ROOT)), "bounds_sha256": _sha256(BOUNDS_PATH), "hv_reference_point": REFERENCE_POINT.tolist()}
    (output / "metadata.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
