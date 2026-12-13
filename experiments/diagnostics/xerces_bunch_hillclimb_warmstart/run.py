"""Isolated Bunch-style local-search warm-start diagnostic for Xerces-J.

The local search starts exclusively from independent uniform random labels and
uses only the three Stage 2 structural objectives.  A proposal is accepted
only when it strictly Pareto-dominates the current partition.  No Leiden data,
community-detection routine, or Leiden-derived cluster count is read by any
preheated arm.  The same local minimal repair and k-only constraint are used
throughout its NSGA-II evolution.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from collections import Counter
from pathlib import Path
import sys
from typing import Any

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from evo_ms.evaluation.partition_metrics import _weighted_modularity
from evo_ms.extraction.dependency_extractor import load_raw_extracted_subject
from evo_ms.graph.raw_graph_builder import build_raw_edges
from evo_ms.optimization import encoding
from evo_ms.optimization.objectives import evaluate_structural_objectives

SUBJECT = "xerces-j"
SEEDS = list(range(10))
POPULATION_SIZE = 100
GENERATIONS = 100
STEPS = [50, 100, 200]
RAW_WEIGHT_COLUMN = "raw_weight"
OUTPUT = ROOT / "results/xerces-j/03_stage2_nsga/diagnostics/bunch_hillclimb_warmstart"
RANDOM_LOWER_PATH = ROOT / "results/xerces-j/03_stage2_nsga/diagnostics/random_budget_chase/hypervolume_budget_comparison.csv"


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"could not load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


control = _load_module("random_repair_control_for_bunch", ROOT / "experiments/diagnostics/xerces_random_repair_control/run.py")
stage2 = _load_module("stage2_runner_for_bunch", ROOT / "experiments/02_stage2_nsga_structure_only/run.py")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _minimal_repair(labels: np.ndarray, class_count: int) -> np.ndarray:
    """Local-search-only repair: canonicalization plus 2 <= k <= N - 1."""
    repaired = encoding.canonical_relabel(np.asarray(labels, dtype=int).reshape(-1))
    if class_count <= 1:
        return repaired
    while len(set(repaired.tolist())) < 2:
        counts = Counter(repaired.tolist())
        largest, _ = max(counts.items(), key=lambda item: (item[1], -item[0]))
        members = np.flatnonzero(repaired == largest)
        if len(members) <= 1:
            break
        repaired[members[-1]] = max(counts) + 1
        repaired = encoding.canonical_relabel(repaired)
    while len(set(repaired.tolist())) > class_count - 1:
        counts = Counter(repaired.tolist())
        source = max(counts)
        target = min(label for label in counts if label != source)
        repaired[repaired == source] = target
        repaired = encoding.canonical_relabel(repaired)
    return encoding.canonical_relabel(repaired)


def _objectives(labels: np.ndarray, class_nodes: pd.DataFrame, raw_edges: pd.DataFrame) -> np.ndarray:
    cluster_by_class = encoding.to_cluster_by_class(labels, class_nodes)
    coupling, cohesion, imbalance = evaluate_structural_objectives(raw_edges, cluster_by_class, RAW_WEIGHT_COLUMN)
    return np.asarray([coupling, -cohesion, imbalance], dtype=float)


def _strictly_dominates(candidate: np.ndarray, current: np.ndarray) -> bool:
    """Pymoo minimization convention: all three objectives no worse, one better."""
    return bool(np.all(candidate <= current) and np.any(candidate < current))


def _diagnostics(labels: np.ndarray, class_count: int) -> dict[str, Any]:
    sizes = np.asarray(list(Counter(np.asarray(labels, dtype=int).tolist()).values()), dtype=int)
    return {
        "cluster_count": int(len(sizes)),
        "singleton_ratio": float(np.sum(sizes == 1) / class_count),
        "max_cluster_ratio": float(sizes.max() / class_count),
    }


def _preheat_one(labels: np.ndarray, steps: int, rng: np.random.Generator, class_nodes: pd.DataFrame, raw_edges: pd.DataFrame) -> tuple[np.ndarray, dict[str, Any]]:
    current = _minimal_repair(labels, len(class_nodes))
    before = _objectives(current, class_nodes, raw_edges)
    current_f = before.copy()
    accepted = 0
    proposals_with_target = 0
    for _ in range(steps):
        source_index = int(rng.integers(0, len(current)))
        source = int(current[source_index])
        targets = [label for label in sorted(set(current.tolist())) if label != source]
        if not targets:
            continue
        proposals_with_target += 1
        candidate = current.copy()
        candidate[source_index] = int(rng.choice(targets))
        candidate = _minimal_repair(candidate, len(class_nodes))
        candidate_f = _objectives(candidate, class_nodes, raw_edges)
        if _strictly_dominates(candidate_f, current_f):
            current, current_f = candidate, candidate_f
            accepted += 1
    return current, {
        "preheat_steps": int(steps),
        "proposal_count_with_target": int(proposals_with_target),
        "accepted_move_count": int(accepted),
        "acceptance_rate": 0.0 if proposals_with_target == 0 else float(accepted / proposals_with_target),
        "before_coupling": float(before[0]), "before_cohesion": float(-before[1]), "before_imbalance": float(before[2]),
        "after_coupling": float(current_f[0]), "after_cohesion": float(-current_f[1]), "after_imbalance": float(current_f[2]),
        "delta_coupling": float(current_f[0] - before[0]), "delta_cohesion": float((-current_f[1]) - (-before[1])), "delta_imbalance": float(current_f[2] - before[2]),
        **{f"before_{key}": value for key, value in _diagnostics(_minimal_repair(labels, len(class_nodes)), len(class_nodes)).items()},
        **{f"after_{key}": value for key, value in _diagnostics(current, len(class_nodes)).items()},
    }


class _FixedSampling:
    def __init__(self, labels: np.ndarray) -> None:
        from pymoo.core.sampling import Sampling
        initial = np.asarray(labels, dtype=int).copy()
        class Impl(Sampling):
            def _do(self, problem, n_samples, **kwargs):
                if n_samples != len(initial):
                    raise ValueError("expected fixed population size")
                return initial.copy()
        self.operator = Impl()


class _MinimalRepair:
    """Pymoo repair used only by the temporary hill-climb arms."""

    def __init__(self) -> None:
        from pymoo.core.repair import Repair

        class Impl(Repair):
            def _do(self, problem, X, **kwargs):
                return np.asarray(
                    [_minimal_repair(row, problem.n_var) for row in np.asarray(X, dtype=int)],
                    dtype=int,
                )

        self.operator = Impl()


class _MinimalCrossover:
    def __init__(self) -> None:
        from pymoo.core.crossover import Crossover

        class Impl(Crossover):
            def __init__(self) -> None:
                super().__init__(2, 2, prob=0.9)

            def _do(self, problem, X, *args, random_state=None, **kwargs):
                rng = random_state if isinstance(random_state, np.random.Generator) else np.random.default_rng(random_state)
                _, n_matings, _ = X.shape
                mask = rng.random((n_matings, problem.n_var)) < 0.5
                offspring = np.empty_like(X, dtype=int)
                offspring[0] = np.where(mask, X[0], X[1])
                offspring[1] = np.where(mask, X[1], X[0])
                for child in range(2):
                    for mating in range(n_matings):
                        offspring[child, mating] = _minimal_repair(offspring[child, mating], problem.n_var)
                return offspring

        self.operator = Impl()


class _MinimalMutation:
    def __init__(self) -> None:
        from pymoo.core.mutation import Mutation

        class Impl(Mutation):
            def __init__(self) -> None:
                super().__init__(prob=1.0, prob_var=None)

            def _do(self, problem, X, *args, random_state=None, **kwargs):
                rng = random_state if isinstance(random_state, np.random.Generator) else np.random.default_rng(random_state)
                mutated = np.asarray(X, dtype=int).copy()
                probabilities = self.get_prob_var(problem, size=(len(mutated), 1))
                mutation_mask = rng.random(mutated.shape) < probabilities
                for row_index in range(len(mutated)):
                    labels = encoding.canonical_relabel(mutated[row_index])
                    existing = sorted(set(labels.tolist()))
                    next_label = max(existing, default=-1) + 1
                    for variable in np.flatnonzero(mutation_mask[row_index]):
                        choices = existing + [next_label]
                        labels[variable] = int(rng.choice(choices))
                        if labels[variable] == next_label:
                            existing.append(next_label)
                            next_label += 1
                    mutated[row_index] = _minimal_repair(labels, problem.n_var)
                return mutated

        self.operator = Impl()


def _minimal_problem(class_nodes: pd.DataFrame, raw_edges: pd.DataFrame):
    """Temporary problem: objectives unchanged; only k >= 2 is a constraint."""
    from pymoo.core.problem import ElementwiseProblem

    class Impl(ElementwiseProblem):
        def __init__(self) -> None:
            self.class_nodes = class_nodes.reset_index(drop=True).copy()
            self.edges = raw_edges.reset_index(drop=True).copy()
            super().__init__(
                n_var=len(self.class_nodes), n_obj=3, n_ieq_constr=1,
                xl=0, xu=len(self.class_nodes) - 1, vtype=int,
            )

        def _evaluate(self, x, out, *args, **kwargs) -> None:
            labels = _minimal_repair(x, len(self.class_nodes))
            coupling, cohesion, imbalance = evaluate_structural_objectives(
                self.edges,
                encoding.to_cluster_by_class(labels, self.class_nodes),
                RAW_WEIGHT_COLUMN,
            )
            out["F"] = np.asarray([coupling, -cohesion, imbalance], dtype=float)
            out["G"] = np.asarray([float(2 - len(set(labels.tolist())))], dtype=float)

    return Impl()


def _minimal_algorithm(initial: np.ndarray):
    from pymoo.algorithms.moo.nsga2 import NSGA2
    return NSGA2(pop_size=POPULATION_SIZE, sampling=_FixedSampling(initial).operator,
                 crossover=_MinimalCrossover().operator, mutation=_MinimalMutation().operator,
                 repair=_MinimalRepair().operator, eliminate_duplicates=True)


class _Trajectory:
    def __init__(self, arm: str, seed: int, bounds: dict[str, Any]) -> None:
        from pymoo.core.callback import Callback
        outer = self
        class Impl(Callback):
            def notify(self, algorithm) -> None:
                _, objective_values, _, diagnostics = stage2._front_arrays(algorithm)
                if diagnostics["used_infeasible_fallback"]:
                    raise RuntimeError("temporary k-only population has no feasible solutions")
                outer.rows.append({"arm": arm, "seed": seed, "generation": int(algorithm.n_gen),
                                   "feasible_individual_count": int(diagnostics["feasible_population_size"]),
                                   "nondominated_front_size": int(len(objective_values)),
                                   "hypervolume": control._hypervolume(objective_values, bounds)})
        self.rows: list[dict[str, Any]] = []
        self.callback = Impl()


def _selected_from_solutions(solutions: list[dict[str, Any]], class_nodes: pd.DataFrame, raw_edges: pd.DataFrame) -> dict[str, Any]:
    scored = []
    for solution in solutions:
        labels = encoding.canonical_relabel(np.asarray(solution["labels"], dtype=int))
        weighted = float(_weighted_modularity(raw_edges, encoding.to_cluster_by_class(labels, class_nodes), RAW_WEIGHT_COLUMN))
        values = np.asarray(solution["F"], dtype=float)
        scored.append((weighted, float(values[0]), -float(values[1]), float(values[2]), tuple(labels.tolist()), labels))
    weighted, coupling, cohesion, imbalance, _, labels = min(scored, key=lambda row: (-row[0], row[1], -row[2], row[3], row[4]))
    return {"weighted_modularity": weighted, "modularity": weighted, "coupling": coupling, "cohesion": cohesion, "imbalance": imbalance, **_diagnostics(labels, len(class_nodes))}


def _solutions_from_result(result, class_nodes: pd.DataFrame, raw_edges: pd.DataFrame) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    labels, objectives, constraints, diagnostics = stage2._front_arrays(result)
    seen: set[tuple[int, ...]] = set()
    solutions = []
    for vector, values, constraint in zip(labels, objectives, constraints, strict=True):
        canonical = encoding.canonical_relabel(vector)
        key = tuple(canonical.tolist())
        if key in seen:
            continue
        seen.add(key)
        solutions.append({"labels": canonical, "F": np.asarray(values, dtype=float), "G": np.asarray(constraint, dtype=float), "feasible": bool(np.all(constraint <= 0.0))})
    if not solutions:
        raise RuntimeError("no final Pareto solution")
    return solutions, diagnostics


def _context() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any], dict[str, Any]]:
    subject_config = stage2._load_subject_config(ROOT, SUBJECT)
    _, extracted, raw_edges = stage2._raw_graph_inputs(ROOT, SUBJECT, subject_config)
    class_nodes = extracted["class_nodes"]
    raw_leiden = stage2._frozen_raw_leiden_baseline(ROOT, SUBJECT, class_nodes)
    config = stage2.load_yaml(stage2.CONFIG_PATH)
    return class_nodes, raw_edges, raw_leiden, dict(config["initialization"]), control._bounds()


def _run_preheated(seed: int, steps: int, output: Path) -> None:
    from pymoo.optimize import minimize
    class_nodes, raw_edges, _, _, bounds = _context()
    raw = control._uniform_initial_population(seed, len(class_nodes))
    rng = np.random.default_rng(900_000 + 1_000 * steps + seed)
    preheated, rows = [], []
    for individual, labels in enumerate(raw):
        warmed, metrics = _preheat_one(labels, steps, rng, class_nodes, raw_edges)
        preheated.append(warmed)
        rows.append({"arm": f"hillclimb_k{steps}", "seed": seed, "individual": individual, **metrics})
    # Keep the preheat and evolution policies identical: no empirical ratio repair.
    minimal_initial = np.asarray(preheated, dtype=int)
    trajectory = _Trajectory(f"hillclimb_k{steps}", seed, bounds)
    problem = _minimal_problem(class_nodes, raw_edges)
    result = minimize(problem, _minimal_algorithm(minimal_initial), termination=("n_gen", GENERATIONS), seed=seed, verbose=False, callback=trajectory.callback)
    if len(trajectory.rows) != GENERATIONS:
        raise RuntimeError(f"K={steps} seed={seed}: expected {GENERATIONS} generations")
    solutions, diagnostics = _solutions_from_result(result, class_nodes, raw_edges)
    selected = _selected_from_solutions(solutions, class_nodes, raw_edges)
    seed_dir = output / f"hillclimb_k{steps}" / f"seed_{seed:02d}"
    seed_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(seed_dir / "preheat_individual_diagnostics.csv", index=False)
    pd.DataFrame(trajectory.rows).to_csv(seed_dir / "trajectory_by_generation.csv", index=False)
    pd.DataFrame([{ "arm": f"hillclimb_k{steps}", "seed": seed, "final_hypervolume": float(trajectory.rows[-1]["hypervolume"]), "final_pareto_front_size": len(solutions), "final_feasible_individual_count": int(diagnostics["feasible_population_size"])}]).to_csv(seed_dir / "summary.csv", index=False)
    pd.DataFrame([{ "arm": f"hillclimb_k{steps}", "seed": seed, **selected }]).to_csv(seed_dir / "selected_solution_metrics.csv", index=False)


def _run_seeded(seed: int, output: Path) -> None:
    from pymoo.core.callback import Callback
    class Noop(Callback):
        def notify(self, algorithm) -> None:
            pass
    class_nodes, raw_edges, raw_leiden, initialization, bounds = _context()
    result = stage2._run_seed(class_nodes, raw_edges, raw_leiden, initialization, seed, POPULATION_SIZE, GENERATIONS, callback=Noop())
    solutions = result["solutions"]
    selected = _selected_from_solutions(solutions, class_nodes, raw_edges)
    final_hv = control._hypervolume(np.asarray([item["F"] for item in solutions], dtype=float), bounds)
    seed_dir = output / "leiden_seeded" / f"seed_{seed:02d}"
    seed_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([{ "arm": "leiden_seeded", "seed": seed, "final_hypervolume": final_hv, "final_pareto_front_size": len(solutions), "final_feasible_individual_count": int(result["front_diagnostics"]["feasible_population_size"])}]).to_csv(seed_dir / "summary.csv", index=False)
    pd.DataFrame([{ "arm": "leiden_seeded", "seed": seed, **selected }]).to_csv(seed_dir / "selected_solution_metrics.csv", index=False)


def _summarize(output: Path) -> None:
    summaries = pd.concat([pd.read_csv(path) for path in sorted(output.glob("*/seed_*/summary.csv"))], ignore_index=True)
    selected = pd.concat([pd.read_csv(path) for path in sorted(output.glob("*/seed_*/selected_solution_metrics.csv"))], ignore_index=True)
    preheat = pd.concat([pd.read_csv(path) for path in sorted(output.glob("hillclimb_k*/seed_*/preheat_individual_diagnostics.csv"))], ignore_index=True)
    lower = pd.read_csv(RANDOM_LOWER_PATH)
    lower = lower.loc[(lower.arm == "random_with_repair") & (lower.generations == 100)].iloc[0]
    seeded_mean = float(summaries.loc[summaries.arm == "leiden_seeded", "final_hypervolume"].mean())
    rows = [{"arm": "random_with_repair_existing", "preheat_steps": 0, "seed_count": int(lower.seed_count), "hypervolume_mean": float(lower.hypervolume_mean), "hypervolume_std": float(lower.hypervolume_std), "relative_to_random_lift": 1.0, "seeded_over_arm_ratio": seeded_mean / float(lower.hypervolume_mean)}]
    for arm, group in summaries.groupby("arm", sort=True):
        values = group.final_hypervolume.astype(float)
        mean = float(values.mean())
        rows.append({"arm": arm, "preheat_steps": int(arm.removeprefix("hillclimb_k")) if arm.startswith("hillclimb_k") else 0, "seed_count": int(len(values)), "hypervolume_mean": mean, "hypervolume_std": float(values.std(ddof=1)), "relative_to_random_lift": mean / float(lower.hypervolume_mean), "seeded_over_arm_ratio": seeded_mean / mean})
    hv = pd.DataFrame(rows).sort_values(["preheat_steps", "arm"]).reset_index(drop=True)
    hv.to_csv(output / "hypervolume_comparison.csv", index=False)
    diagnostics = preheat.groupby("arm", as_index=False).agg(individual_count=("individual", "count"), accepted_move_mean=("accepted_move_count", "mean"), accepted_move_std=("accepted_move_count", "std"), acceptance_rate_mean=("acceptance_rate", "mean"), before_coupling_mean=("before_coupling", "mean"), after_coupling_mean=("after_coupling", "mean"), delta_coupling_mean=("delta_coupling", "mean"), before_cohesion_mean=("before_cohesion", "mean"), after_cohesion_mean=("after_cohesion", "mean"), delta_cohesion_mean=("delta_cohesion", "mean"), before_imbalance_mean=("before_imbalance", "mean"), after_imbalance_mean=("after_imbalance", "mean"), delta_imbalance_mean=("delta_imbalance", "mean"))
    diagnostics.to_csv(output / "preheat_effect_summary.csv", index=False)
    best = hv.loc[hv.arm.str.startswith("hillclimb_k")].sort_values("hypervolume_mean", ascending=False).iloc[0]
    best_arm = str(best.arm)
    selected_rows = []
    for arm in [best_arm, "leiden_seeded"]:
        group = selected.loc[selected.arm == arm]
        for metric in ["weighted_modularity", "modularity", "coupling", "cohesion", "imbalance", "cluster_count", "singleton_ratio", "max_cluster_ratio"]:
            values = group[metric].astype(float)
            selected_rows.append({"arm": arm, "metric": metric, "mean": float(values.mean()), "std": float(values.std(ddof=1)), "min": float(values.min()), "max": float(values.max())})
    pd.DataFrame(selected_rows).to_csv(output / "selected_solution_comparison_best_hillclimb_vs_seeded.csv", index=False)
    best_selected = selected.loc[selected.arm == best_arm]
    seeded_selected = selected.loc[selected.arm == "leiden_seeded"]
    mod_delta = float(best_selected.weighted_modularity.mean() - seeded_selected.weighted_modularity.mean())
    imbalance_delta = float(best_selected.imbalance.mean() - seeded_selected.imbalance.mean())
    pd.DataFrame([{ "question": "1_best_hillclimb_hv_vs_seeded", "answer": "near" if float(best.hypervolume_mean) >= .95 * seeded_mean else "not_near", "evidence": f"best={best_arm}; hillclimb_mean={float(best.hypervolume_mean):.9f}; seeded_mean={seeded_mean:.9f}; seeded/hillclimb={seeded_mean / float(best.hypervolume_mean):.6f}" }, { "question": "2_preheat_effectiveness", "answer": "accepted_pareto_moves_reported", "evidence": "see preheat_effect_summary.csv; all accepted moves strictly Pareto-dominate their preceding partition" }, { "question": "3_selected_tradeoff", "answer": "imbalance_lower_and_modularity_lower" if imbalance_delta < 0 and mod_delta < 0 else "different_pattern", "evidence": f"best={best_arm}; selected weighted_modularity delta hillclimb-seeded={mod_delta:.9f}; imbalance delta hillclimb-seeded={imbalance_delta:.9f}" }]).to_csv(output / "answers.csv", index=False)
    summaries.to_csv(output / "all_seed_summaries.csv", index=False)
    selected.to_csv(output / "selected_solution_metrics_by_seed.csv", index=False)
    preheat.to_csv(output / "preheat_individual_diagnostics_all.csv", index=False)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT)
    parser.add_argument("--arm", choices=["seeded", "50", "100", "200"])
    parser.add_argument("--seed", type=int, choices=SEEDS)
    parser.add_argument("--summarize-only", action="store_true")
    args = parser.parse_args()
    output = args.output_dir
    output.mkdir(parents=True, exist_ok=True)
    if not args.summarize_only:
        arms = [args.arm] if args.arm else ["50", "100", "200", "seeded"]
        seeds = [args.seed] if args.seed is not None else SEEDS
        for arm in arms:
            for seed in seeds:
                print(f"running arm={arm} seed={seed}", flush=True)
                if arm == "seeded":
                    _run_seeded(seed, output)
                else:
                    _run_preheated(seed, int(arm), output)
    if len(list(output.glob("*/seed_*/summary.csv"))) == 40:
        _summarize(output)
    manifest = {"subject": SUBJECT, "class_count": 814, "population_size": POPULATION_SIZE, "generations": GENERATIONS, "seeds": SEEDS, "preheat_steps": STEPS, "acceptance_rule": "strict Pareto dominance on [coupling, -cohesion, imbalance] only", "hillclimb_repair_and_evolution_repair": "local canonicalization and 2 <= k <= N-1 only; no ratio repair", "hillclimb_constraints": "only 2 - cluster_count <= 0", "diagnostic_only": "singleton_ratio and max_cluster_ratio are calculated but neither repaired nor constrained", "forbidden_information": "no Leiden, external clustering, or Leiden-derived labels/perturbations/k are used in hillclimb arms", "random_lower_reference": str(RANDOM_LOWER_PATH.relative_to(ROOT)), "random_lower_reference_sha256": _sha256(RANDOM_LOWER_PATH)}
    (output / "metadata.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
