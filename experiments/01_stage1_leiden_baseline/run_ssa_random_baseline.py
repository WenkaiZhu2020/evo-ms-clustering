#!/usr/bin/env python3
"""Run the descriptive Stage 1 SSA-versus-raw random-graph baseline.

This runner reads frozen extracted evidence only.  It does not invoke Leiden,
modify a formal Stage 1 result, or write outside its dedicated validation
output root.  The SSA set is the union of return-value and argument-passing
evidence after conversion to distinct, non-self-loop, undirected class pairs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from itertools import combinations
from pathlib import Path
import sys
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from evo_ms.extraction.dependency_extractor import load_extracted_subject
from evo_ms.graph.raw_graph_builder import build_raw_edges
from evo_ms.utils.config_loader import load_yaml


CONFIG_PATH = ROOT / "configs" / "experiments" / "01_stage1_ssa_random_baseline.yml"
SUMMARY_COLUMNS = [
    "subject",
    "n_classes",
    "raw_edge_count",
    "ssa_pair_count",
    "overlap_count",
    "unique_ssa_pair_count",
    "observed_overlap",
    "observed_novelty",
    "random_samples",
    "master_seed",
    "subject_seed",
    "random_mean_overlap",
    "random_std_overlap",
    "random_min_overlap",
    "random_max_overlap",
    "random_p95_overlap",
    "random_ge_observed_count",
    "delta_random",
]
DISTRIBUTION_COLUMNS = [
    "subject",
    "sample_index",
    "master_seed",
    "subject_seed",
    "ssa_pair_count",
    "raw_edge_count",
    "random_overlap_count",
    "random_overlap",
]


def _pair(left: object, right: object) -> tuple[str, str] | None:
    """Return one canonical non-self-loop undirected class pair."""
    source, target = str(left), str(right)
    if source == target:
        return None
    return (source, target) if source < target else (target, source)


def _edge_set(rows: pd.DataFrame, valid_nodes: set[str]) -> set[tuple[str, str]]:
    pairs: set[tuple[str, str]] = set()
    for source, target in rows.loc[:, ["source", "target"]].itertuples(index=False):
        pair = _pair(source, target)
        if pair is None:
            continue
        if pair[0] not in valid_nodes or pair[1] not in valid_nodes:
            raise ValueError("edge endpoint is outside the retained class universe")
        pairs.add(pair)
    return pairs


def _sample_pairs(
    candidates: list[tuple[str, str]],
    edge_count: int,
    rng: np.random.Generator,
) -> set[tuple[str, str]]:
    if not 0 <= edge_count <= len(candidates):
        raise ValueError("sample edge count is outside the candidate-pair universe")
    indexes = rng.choice(len(candidates), size=edge_count, replace=False)
    sampled = {candidates[int(index)] for index in indexes}
    if len(sampled) != edge_count or any(left == right for left, right in sampled):
        raise AssertionError("random graph gate failed: graph is not simple")
    return sampled


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _subject_seed(master_seed: int, subject_position: int) -> int:
    return int(master_seed) + int(subject_position)


def _validate_expected(summary: dict[str, object], expected: dict[str, object]) -> None:
    expected_keys = {
        "n_classes": "expected_class_count",
        "raw_edge_count": "expected_raw_edge_count",
        "ssa_pair_count": "expected_ssa_pair_count",
        "overlap_count": "expected_overlap_count",
        "unique_ssa_pair_count": "expected_unique_ssa_pair_count",
    }
    for key, expected_key in expected_keys.items():
        if int(summary[key]) != int(expected[expected_key]):
            raise ValueError(
                f"{summary['subject']} input identity gate failed for {key}: "
                f"observed {summary[key]}, expected {expected[expected_key]}"
            )
    expected_overlap = int(expected["expected_overlap_count"]) / int(expected["expected_ssa_pair_count"])
    if not np.isclose(float(summary["observed_overlap"]), expected_overlap, rtol=0.0, atol=1e-15):
        raise ValueError(f"{summary['subject']} input identity gate failed for observed overlap")


def _subject_result(
    root: Path,
    expected: dict[str, object],
    master_seed: int,
    subject_position: int,
    samples: int,
) -> tuple[dict[str, object], list[dict[str, object]], dict[str, object]]:
    subject = str(expected["name"])
    extracted = load_extracted_subject(root / "data" / "extracted" / subject)
    class_nodes = extracted["class_nodes"]
    nodes = sorted(class_nodes["class_id"].astype(str))
    node_set = set(nodes)
    if len(nodes) != len(node_set):
        raise ValueError(f"{subject} class universe contains duplicate class identifiers")

    raw_edges = build_raw_edges(class_nodes, extracted["structural_dependencies"])
    raw_pairs = _edge_set(raw_edges, node_set)
    ssa_pairs = _edge_set(extracted["ssa_flow_edges"], node_set)
    overlap_count = len(ssa_pairs & raw_pairs)
    unique_count = len(ssa_pairs - raw_pairs)
    observed_overlap = overlap_count / len(ssa_pairs)
    observed_novelty = unique_count / len(ssa_pairs)
    deterministic = {
        "subject": subject,
        "n_classes": len(nodes),
        "raw_edge_count": len(raw_pairs),
        "ssa_pair_count": len(ssa_pairs),
        "overlap_count": overlap_count,
        "unique_ssa_pair_count": unique_count,
        "observed_overlap": observed_overlap,
        "observed_novelty": observed_novelty,
    }
    _validate_expected(deterministic, expected)
    if not np.isclose(observed_overlap + observed_novelty, 1.0, rtol=0.0, atol=1e-15):
        raise AssertionError(f"{subject} overlap and novelty do not sum to one")

    candidates = list(combinations(nodes, 2))
    subject_seed = _subject_seed(master_seed, subject_position)
    rng = np.random.default_rng(subject_seed)
    distribution: list[dict[str, object]] = []
    overlaps: list[float] = []
    for sample_index in range(samples):
        random_pairs = _sample_pairs(candidates, len(ssa_pairs), rng)
        if not random_pairs <= set(candidates):
            raise AssertionError(f"{subject} random graph gate failed: endpoint universe differs")
        overlap = len(random_pairs & raw_pairs) / len(random_pairs)
        overlaps.append(overlap)
        distribution.append(
            {
                "subject": subject,
                "sample_index": sample_index,
                "master_seed": master_seed,
                "subject_seed": subject_seed,
                "ssa_pair_count": len(ssa_pairs),
                "raw_edge_count": len(raw_pairs),
                "random_overlap_count": len(random_pairs & raw_pairs),
                "random_overlap": overlap,
            }
        )

    values = np.asarray(overlaps, dtype=float)
    summary = {
        **deterministic,
        "random_samples": samples,
        "master_seed": master_seed,
        "subject_seed": subject_seed,
        "random_mean_overlap": float(values.mean()),
        "random_std_overlap": float(values.std(ddof=0)),
        "random_min_overlap": float(values.min()),
        "random_max_overlap": float(values.max()),
        "random_p95_overlap": float(np.quantile(values, 0.95, method="higher")),
        "random_ge_observed_count": int(np.sum(values >= observed_overlap)),
        "delta_random": float(observed_overlap - values.mean()),
    }
    provenance = {
        "subject": subject,
        "class_nodes_sha256": _sha256(root / "data" / "extracted" / subject / "class_nodes.csv"),
        "structural_dependencies_sha256": _sha256(
            root / "data" / "extracted" / subject / "structural_dependencies.csv"
        ),
        "ssa_flow_edges_sha256": _sha256(root / "data" / "extracted" / subject / "ssa_flow_edges.csv"),
    }
    return summary, distribution, provenance


def _markdown_report(config: dict[str, object], summary: pd.DataFrame) -> str:
    random_config = config["random_baseline"]
    lines = [
        "# Stage 1 SSA Random-Graph Baseline",
        "",
        "## Scope",
        "",
        "This is a descriptive input-level validation. It reads the frozen extracted class,",
        "structural-dependency, and SSA-flow CSVs; it does not run Leiden and does not modify",
        "the Stage 1 calibration, formal profiles, partitions, or metrics.",
        "",
        "For each subject, `E_a` is the union of return-value-flow and argument-passing-flow",
        "evidence after converting rows to distinct undirected class pairs and dropping self-loops.",
        "`E_s` is the undirected edge set rebuilt from the frozen raw structural evidence.",
        "`O_a = |E_a intersection E_s| / |E_a|`; `N_a = |E_a minus E_s| / |E_a|`.",
        "",
        "## Random construction",
        "",
        f"A simple undirected G(n,m) control is sampled {int(random_config['samples_per_subject'])} times per subject.",
        "Each draw uses the retained class universe, has exactly `|E_a|` edges, and samples",
        "uniformly without replacement from all unordered distinct class pairs. It preserves",
        "the node set and SSA-pair count only; it does not preserve degree distribution,",
        "connectivity, edge weights, or SSA-channel composition.",
        "",
        f"Master seed: `{int(random_config['master_seed'])}`. Subject seeds follow `{random_config['subject_seed_policy']}`.",
        "The stored standard deviation is the population standard deviation (`ddof=0`).",
        "",
        "## Input and random-baseline results",
        "",
        "| Subject | Classes | Raw edges | SSA pairs | Overlap count | Unique SSA pairs | O_a | N_a | Random mean | Random SD | Delta_random | Random draws >= O_a |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in summary.to_dict(orient="records"):
        lines.append(
            "| {subject} | {n_classes} | {raw_edge_count} | {ssa_pair_count} | {overlap_count} | "
            "{unique_ssa_pair_count} | {observed_overlap:.9f} | {observed_novelty:.9f} | "
            "{random_mean_overlap:.9f} | {random_std_overlap:.9f} | {delta_random:.9f} | "
            "{random_ge_observed_count} |".format(**row)
        )
    lines.extend(
        [
            "",
            "## Interpretation limit",
            "",
            "A positive `Delta_random` indicates only that the observed SSA-supported pairs",
            "overlap with raw structural edges more than this size-matched uniform random control.",
            "This report is descriptive and does not create a new confirmatory hypothesis-test family.",
            "",
        ]
    )
    return "\n".join(lines)


def run(root: Path = ROOT, config_path: Path = CONFIG_PATH, check: bool = False) -> pd.DataFrame:
    config = load_yaml(config_path)
    baseline = config["random_baseline"]
    master_seed = int(baseline["master_seed"])
    samples = int(baseline["samples_per_subject"])
    summaries: list[dict[str, object]] = []
    distributions: list[dict[str, object]] = []
    provenance: list[dict[str, object]] = []
    for position, subject in enumerate(config["subjects"]):
        summary, rows, hashes = _subject_result(root, subject, master_seed, position, samples)
        summaries.append(summary)
        distributions.extend(rows)
        provenance.append(hashes)

    summary_frame = pd.DataFrame(summaries).loc[:, SUMMARY_COLUMNS].sort_values("subject").reset_index(drop=True)
    distribution_frame = (
        pd.DataFrame(distributions)
        .loc[:, DISTRIBUTION_COLUMNS]
        .sort_values(["subject", "sample_index"])
        .reset_index(drop=True)
    )
    output_root = root / str(config["output_root"])
    summary_path = output_root / "stage1_ssa_random_baseline_summary.csv"
    distribution_path = output_root / "stage1_ssa_random_baseline_distribution.csv"
    manifest_path = output_root / "stage1_ssa_random_baseline_manifest.json"
    report_path = output_root / "stage1_ssa_random_baseline_report.md"

    if check:
        regenerated_summary = summary_frame.to_csv(index=False)
        regenerated_distribution = distribution_frame.to_csv(index=False)
        if summary_path.read_text(encoding="utf-8") != regenerated_summary:
            raise RuntimeError("reproducibility check failed against retained summary CSV")
        if distribution_path.read_text(encoding="utf-8") != regenerated_distribution:
            raise RuntimeError("reproducibility check failed against retained distribution CSV")
        print("Reproducibility check passed: regenerated summary and distribution are byte-equivalent CSV text.")
        return summary_frame

    output_root.mkdir(parents=True, exist_ok=True)
    summary_frame.to_csv(summary_path, index=False)
    distribution_frame.to_csv(distribution_path, index=False)
    manifest = {
        "experiment_name": config["experiment_name"],
        "description": config["description"],
        "config_path": str(config_path.relative_to(root)),
        "config_sha256": _sha256(config_path),
        "input_definition": {
            "ssa_pairs": "all distinct non-self-loop undirected pairs from both SSA flow channels",
            "raw_pairs": "distinct non-self-loop undirected pairs rebuilt from structural dependencies",
            "overlap": "|E_a intersection E_s| / |E_a|",
            "novelty": "|E_a minus E_s| / |E_a|",
        },
        "random_baseline": baseline,
        "numpy_version": np.__version__,
        "subject_input_sha256": provenance,
        "validation": {
            "input_identity_gate": "passed",
            "random_simple_graph_gate": "passed for every retained draw",
            "reproducibility_check_required": "run this command again with --check",
            "does_not_run_leiden": True,
        },
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    report_path.write_text(_markdown_report(config, summary_frame), encoding="utf-8")
    print(f"Wrote Stage 1 SSA random-baseline outputs to {output_root}")
    return summary_frame


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="recompute and compare with retained outputs without writing")
    args = parser.parse_args()
    run(check=args.check)


if __name__ == "__main__":
    main()
