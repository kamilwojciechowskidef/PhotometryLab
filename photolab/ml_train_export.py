"""Train PCA from a verified export and frozen three-way split."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import sys
from time import perf_counter

import numpy as np
import sklearn

from .ml_pipeline import fit_index, save_index
from .ml_split import _digest, load_export


def train_export(source: Path, split: Path, output: Path, *, components: int = 32):
    if output.exists():
        raise FileExistsError(output)
    rows, vectors = load_export(source)
    split_manifest = json.loads((split / "manifest.json").read_text(encoding="utf-8"))
    assignments_file = split / "assignments.jsonl"
    if (split_manifest.get("schema_version") != 1 or
            split_manifest.get("source_manifest_sha256") != _digest(source / "manifest.json") or
            split_manifest.get("assignments_sha256") != _digest(assignments_file)):
        raise ValueError("Split does not match verified source export")
    assignments = [json.loads(line) for line in assignments_file.read_text(encoding="utf-8").splitlines()]
    if len(assignments) != len(rows):
        raise ValueError("Assignment count differs from export")
    groups = {"train": set(), "validation": set(), "test": set()}
    selected = []
    for i, (row, assignment) in enumerate(zip(rows, assignments)):
        label = assignment["split"]
        if (row["file_id"] != assignment["file_id"] or
                row["feature_digest"] != assignment["feature_digest"] or
                label not in (*groups, "excluded")):
            raise ValueError("Assignment rows do not match export")
        if label != "excluded":
            selected.append(i)
            groups[label].add(assignment["group"])
    if (not all(groups.values()) or any(groups[a] & groups[b]
                                        for a, b in (("train", "validation"),
                                                     ("train", "test"),
                                                     ("validation", "test")))):
        raise ValueError("Split groups overlap or a partition is empty")
    ids = np.asarray([rows[i]["file_id"] for i in selected], dtype=np.int64)
    digests = [rows[i]["feature_digest"] for i in selected]
    labels = np.asarray([assignments[i]["split"] for i in selected])
    started = perf_counter()
    arrays = fit_index(ids, digests, vectors[selected], components=components,
                       seed=split_manifest["seed"], split_labels=labels)
    training_seconds = perf_counter() - started
    save_index(output, arrays, source=(f"verified export {source.name}; split {split.name}; "
                                       f"manifest SHA-256 {split_manifest['assignments_sha256']}"),
               seed=split_manifest["seed"])
    code = Path(__file__).parent
    run = {
        "source_manifest_sha256": _digest(source / "manifest.json"),
        "split_manifest_sha256": _digest(split / "manifest.json"),
        "code_sha256": {name: _digest(code / name) for name in
                        ("ml_train_export.py", "ml_pipeline.py", "ml_split.py", "ml_groups.py")},
        "python_version": sys.version.split()[0], "numpy_version": np.__version__,
        "sklearn_version": sklearn.__version__, "platform": platform.platform(),
        "logical_cpus": os.cpu_count(), "seed": split_manifest["seed"],
        "components": components, "training_seconds": training_seconds,
        "explained_variance_ratio_sum": float(arrays["explained_variance_ratio"].sum()),
        "validation_reconstruction_rmse": float(arrays["validation_reconstruction_rmse"]),
        "test_metrics": None,
    }
    (output / "run.json").write_text(json.dumps(run, indent=2), encoding="utf-8")
    return arrays


def main():
    parser = argparse.ArgumentParser(description="Train PCA from a verified three-way ML split")
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--split", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--components", type=int, default=32)
    args = parser.parse_args()
    arrays = train_export(args.source, args.split, args.output, components=args.components)
    print(f"PCA-{args.components}: train {len(arrays['training_ids'])}, "
          f"validation {len(arrays['validation_ids'])}, test {len(arrays['test_ids'])}; "
          f"validation RMSE {float(arrays['validation_reconstruction_rmse']):.6g}")


if __name__ == "__main__":
    main()
