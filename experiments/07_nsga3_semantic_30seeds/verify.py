#!/usr/bin/env python3
"""Read-only integrity check of the canonical C4 results."""
import json

from run import CFG, OUT, pilot, verify_pilot


def main():
    verify_pilot()
    manifest = json.loads((OUT / "completion_manifest.json").read_text())
    keys = [(run["subject"], run["seed"]) for run in manifest["runs"]]
    expected = {(subject, seed) for subject in CFG["subjects"] for seed in CFG["seeds"]}
    if len(keys) != manifest["completed_runs"] or len(keys) != len(expected) or set(keys) != expected:
        raise ValueError("the C4 completion manifest has an incomplete or duplicate seed set")
    for run in manifest["runs"]:
        seed = run["seed"]
        directory = OUT / run["subject"] / f"seed_{seed:02d}"
        source = "reused_pilot" if seed < 10 else "new_extension"
        if directory.is_symlink() or not directory.is_dir() or run["source"] != source:
            raise ValueError(f"invalid seed directory or batch: {directory}")
        if run["evaluations"] != CFG["expected_evaluations"]:
            raise ValueError(f"unexpected evaluation count: {directory}")
        for filename, digest in run["files"].items():
            if pilot.base.sha256_file(directory / filename) != digest:
                raise ValueError(f"run file changed: {directory / filename}")
    print(f"Verified {len(keys)} canonical C4 runs against the original completion manifests.")


if __name__ == "__main__":
    main()
