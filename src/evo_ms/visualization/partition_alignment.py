"""Stable display labels and overlap matching for partition figures."""

import math


def cluster_signatures(cluster_by_class: dict[str, str]) -> dict[str, tuple[str, ...]]:
    members_by_raw_cluster: dict[str, list[str]] = {}
    for class_name, raw_cluster_id in cluster_by_class.items():
        members_by_raw_cluster.setdefault(raw_cluster_id, []).append(class_name)
    return {raw_cluster_id: tuple(sorted(members)) for raw_cluster_id, members in members_by_raw_cluster.items()}


def canonical_clusters(cluster_by_class: dict[str, str], prefix: str = "C") -> dict[str, str]:
    """Return stable labels based only on each cluster's class membership."""
    signatures_by_raw_cluster = cluster_signatures(cluster_by_class)
    canonical_by_signature = {
        signature: f"{prefix}{index}"
        for index, signature in enumerate(sorted(signatures_by_raw_cluster.values()), start=1)
    }
    return {
        class_name: canonical_by_signature[signatures_by_raw_cluster[raw_cluster_id]]
        for class_name, raw_cluster_id in cluster_by_class.items()
    }


def hungarian_min_cost(cost: list[list[int]]) -> list[int]:
    """Return a deterministic minimum-cost assignment for a square matrix."""
    size = len(cost)
    potentials_u = [0] * (size + 1)
    potentials_v = [0] * (size + 1)
    matching = [0] * (size + 1)
    predecessor = [0] * (size + 1)
    for row in range(1, size + 1):
        matching[0] = row
        column = 0
        minimum = [math.inf] * (size + 1)
        used = [False] * (size + 1)
        while True:
            used[column] = True
            current_row = matching[column]
            delta = math.inf
            next_column = 0
            for candidate in range(1, size + 1):
                if used[candidate]:
                    continue
                reduced_cost = cost[current_row - 1][candidate - 1] - potentials_u[current_row] - potentials_v[candidate]
                if reduced_cost < minimum[candidate]:
                    minimum[candidate] = reduced_cost
                    predecessor[candidate] = column
                if minimum[candidate] < delta:
                    delta = minimum[candidate]
                    next_column = candidate
            for candidate in range(size + 1):
                if used[candidate]:
                    potentials_u[matching[candidate]] += delta
                    potentials_v[candidate] -= delta
                else:
                    minimum[candidate] -= delta
            column = next_column
            if matching[column] == 0:
                break
        while True:
            previous_column = predecessor[column]
            matching[column] = matching[previous_column]
            column = previous_column
            if column == 0:
                break
    assignment = [-1] * size
    for column in range(1, size + 1):
        assignment[matching[column] - 1] = column - 1
    return assignment


def maximum_overlap_matching(
    target_by_class: dict[str, str], reference_by_class: dict[str, str]
) -> dict[str, str | None]:
    """Match target raw clusters to reference raw clusters by maximum member overlap."""
    reference_signatures = cluster_signatures(reference_by_class)
    target_signatures = cluster_signatures(target_by_class)
    reference_raw = sorted(reference_signatures, key=lambda raw: reference_signatures[raw])
    target_raw = sorted(target_signatures, key=lambda raw: target_signatures[raw])
    size = max(len(reference_raw), len(target_raw))
    overlap = [[0] * size for _ in range(size)]
    for reference_index, reference_cluster in enumerate(reference_raw):
        reference_members = set(reference_signatures[reference_cluster])
        for target_index, target_cluster in enumerate(target_raw):
            overlap[reference_index][target_index] = len(reference_members & set(target_signatures[target_cluster]))
    maximum = max((value for row in overlap for value in row), default=0)
    assignment = hungarian_min_cost([[maximum - value for value in row] for row in overlap])
    matched_reference_by_target_raw: dict[str, str | None] = {raw: None for raw in target_raw}
    for reference_index, target_index in enumerate(assignment):
        if reference_index < len(reference_raw) and target_index < len(target_raw) and overlap[reference_index][target_index] > 0:
            matched_reference_by_target_raw[target_raw[target_index]] = reference_raw[reference_index]
    return matched_reference_by_target_raw
