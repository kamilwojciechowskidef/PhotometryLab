"""Reproducible three-way split of a bounded exported shape sample."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

import numpy as np
from sklearn.model_selection import GroupShuffleSplit

from .features import FEATURE_DIMENSIONS, FEATURE_VERSION
from .ml_groups import NEAR_DUPLICATE_RADIUS, shape_groups
from .ml_train import review_exclusions


def _digest(path: Path) -> str:
    hasher = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def load_export(source: Path, *, max_shapes: int = 20000):
    """Verify a bounded export before returning ordered metadata and vectors."""
    manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    count = manifest["exported_shapes"]
    if (manifest.get("schema_version") != 2 or manifest.get("feature_version") != FEATURE_VERSION
            or manifest.get("dimensions") != FEATURE_DIMENSIONS or not 3 <= count <= max_shapes):
        raise ValueError("Unsupported export or sample too large for in-memory grouping")
    metadata_file = source / "metadata.jsonl"
    if _digest(metadata_file) != manifest["metadata_sha256"]:
        raise ValueError("Metadata checksum mismatch")
    vectors = []
    for chunk in manifest["chunks"]:
        if not re.fullmatch(r"vectors-[0-9]{6}\.npy", chunk["file"]):
            raise ValueError("Invalid vector chunk path")
        path = source / chunk["file"]
        if _digest(path) != chunk["sha256"]:
            raise ValueError("Vector checksum mismatch")
        array = np.load(path, mmap_mode="r", allow_pickle=False)
        if array.shape != (chunk["rows"], FEATURE_DIMENSIONS):
            raise ValueError("Vector chunk shape mismatch")
        vectors.append(array)
    rows = [json.loads(line) for line in metadata_file.read_text(encoding="utf-8").splitlines()]
    if len(rows) != count or sum(len(part) for part in vectors) != count:
        raise ValueError("Export metadata and vectors have different lengths")
    matrix = np.concatenate(vectors)
    if not np.isfinite(matrix).all():
        raise ValueError("Non-finite feature values")
    if len({row["sha256"] for row in rows}) != count or len({row["feature_digest"] for row in rows}) != count:
        raise ValueError("Export contains repeated SHA-256 or feature digest")
    return rows, matrix


def split_export(source: Path, output: Path, *, excluded_digests=(), seed: int = 42,
                 max_shapes: int = 20000) -> dict:
    """Assign complete near-shape/product groups; inspect hashes before loading data."""
    if output.exists():
        raise FileExistsError(output)
    rows, matrix = load_export(source, max_shapes=max_shapes)
    count = len(rows)
    keys = [(row.get("manufacturer"), row.get("catalogue_number")) for row in rows]
    groups = shape_groups(matrix, keys, radius=NEAR_DUPLICATE_RADIUS)
    excluded = set(excluded_digests)
    blocked_groups = {int(groups[i]) for i, row in enumerate(rows)
                      if row["feature_digest"] in excluded}
    eligible = np.asarray([i for i in range(count) if int(groups[i]) not in blocked_groups])
    if len(eligible) < 3 or len(set(groups[eligible])) < 3:
        raise ValueError("Too few independent groups after review exclusions")
    splitter = GroupShuffleSplit(n_splits=1, train_size=0.6, random_state=seed)
    train_pos, other_pos = next(splitter.split(eligible, groups=groups[eligible]))
    train, other = eligible[train_pos], eligible[other_pos]
    splitter = GroupShuffleSplit(n_splits=1, train_size=0.5, random_state=seed + 1)
    validation_pos, test_pos = next(splitter.split(other, groups=groups[other]))
    validation, test = other[validation_pos], other[test_pos]
    assignment = np.full(count, "excluded", dtype="U10")
    assignment[train] = "train"
    assignment[validation] = "validation"
    assignment[test] = "test"
    output.mkdir(parents=True)
    result_file = output / "assignments.jsonl"
    with result_file.open("w", encoding="utf-8") as handle:
        for i, row in enumerate(rows):
            handle.write(json.dumps({"file_id": row["file_id"],
                                     "feature_digest": row["feature_digest"],
                                     "group": int(groups[i]), "split": str(assignment[i])}) + "\n")
    result = {"schema_version": 1, "source_manifest_sha256": _digest(source / "manifest.json"),
              "assignments_sha256": _digest(result_file), "seed": seed,
              "near_duplicate_radius": NEAR_DUPLICATE_RADIUS,
              "counts": {name: int(np.sum(assignment == name)) for name in
                         ("train", "validation", "test", "excluded")},
              "groups": len(set(groups.tolist())), "review_excluded_groups": len(blocked_groups)}
    (output / "manifest.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def main():
    parser = argparse.ArgumentParser(description="Split bounded ML export by near-shape/product groups")
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--exclude-pairs", type=Path, nargs="*", default=[
        Path("benchmark/ml_candidate_pairs.csv"), Path("benchmark/ml_holdout_pairs.csv")])
    args = parser.parse_args()
    result = split_export(args.source, args.output,
                          excluded_digests=review_exclusions(args.exclude_pairs), seed=args.seed)
    print(result["counts"])


if __name__ == "__main__":
    main()
