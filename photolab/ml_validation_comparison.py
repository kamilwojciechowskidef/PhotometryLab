"""Verified, bounded comparison on training and validation data only."""

from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import json
import platform
import sys
from pathlib import Path

import numpy as np
import sklearn

from .ml_candidate_policy import product_key
from .ml_compare_retrieval import compare_retrieval
from .ml_fourier_pca import REPRESENTATION_VERSION, compare_fourier
from .ml_pipeline import load_index
from .ml_split import _digest, load_export


def load_inputs(source: Path, split: Path, artifact: Path, fourier: Path):
    rows, vectors = load_export(source)
    split_manifest = json.loads((split / "manifest.json").read_text(encoding="utf-8"))
    assignments_file = split / "assignments.jsonl"
    source_hash = _digest(source / "manifest.json")
    if (split_manifest.get("schema_version") != 1 or
            split_manifest.get("source_manifest_sha256") != source_hash or
            split_manifest.get("assignments_sha256") != _digest(assignments_file)):
        raise ValueError("Split does not match export")
    assignments = [json.loads(line) for line in assignments_file.read_text(encoding="utf-8").splitlines()]
    if len(assignments) != len(rows):
        raise ValueError("Assignment count differs from export")
    training = json.loads((artifact / "run.json").read_text(encoding="utf-8"))
    if (training.get("source_manifest_sha256") != source_hash or
            training.get("split_manifest_sha256") != _digest(split / "manifest.json")):
        raise ValueError("PCA training provenance does not match export and split")
    _, base = load_index(artifact)
    selected = []
    groups = {name: set() for name in ("train", "validation", "test")}
    for i, (row, assignment) in enumerate(zip(rows, assignments)):
        label = assignment.get("split")
        if (row["file_id"] != assignment.get("file_id") or
                row["feature_digest"] != assignment.get("feature_digest") or
                label not in (*groups, "excluded")):
            raise ValueError("Assignment differs from export")
        if label != "excluded":
            selected.append(i)
            groups[label].add(assignment["group"])
    if (not all(groups.values()) or any(groups[a] & groups[b] for a, b in
            (("train", "validation"), ("train", "test"), ("validation", "test")))):
        raise ValueError("Invalid split groups")
    if (not np.array_equal(base["file_ids"], [rows[i]["file_id"] for i in selected]) or
            not np.array_equal(base["digests"], [rows[i]["feature_digest"] for i in selected]) or
            not np.array_equal(base["vectors"], vectors[selected])):
        raise ValueError("PCA index differs from export")
    for label, field in (("train", "training_ids"), ("validation", "validation_ids"), ("test", "test_ids")):
        expected = {rows[i]["file_id"] for i in selected if assignments[i]["split"] == label}
        if set(map(int, base[field])) != expected or len(base[field]) != len(expected):
            raise ValueError("PCA split differs from assignments")
    report = json.loads((fourier / "run.json").read_text(encoding="utf-8"))
    model_path = fourier / "pca-32.npz"
    if (report.get("representation_version") != REPRESENTATION_VERSION or
            report.get("source_metadata_sha256") != _digest(artifact / "metadata.json") or
            report.get("source_index_sha256") != _digest(artifact / "index.npz") or
            report.get("model_sha256", {}).get("32") != _digest(model_path)):
        raise ValueError("Fourier model provenance mismatch")
    with np.load(model_path, allow_pickle=False) as data:
        model = {key: data[key] for key in data.files}
    if (not np.array_equal(model["file_ids"], base["file_ids"]) or
            model["embedding"].shape != (len(base["file_ids"]), 32) or
            model["components"].shape != (32, 361) or model["mean"].shape != (361,) or
            not all(np.isfinite(model[name]).all() for name in ("embedding", "components", "mean")) or
            any(not np.array_equal(model[name], base[name]) for name in
                ("training_ids", "validation_ids", "test_ids"))):
        raise ValueError("Invalid Fourier model embedding")
    return rows, base, model


def run(source: Path, split: Path, artifact: Path, fourier: Path, output: Path,
        *, query_count: int = 100, pool: int = 100, top_k: int = 10,
        partition: str = "validation"):
    if output.exists():
        raise FileExistsError(output)
    rows, base, model = load_inputs(source, split, artifact, fourier)
    if partition not in ("validation", "test"):
        raise ValueError("Invalid query partition")
    if partition == "test":
        if (query_count, pool, top_k) != (100, 100, 10):
            raise ValueError("Frozen test protocol requires 100 queries, pool 100 and top-10")
        # Reuse the validation-only evaluators without refitting either model.
        base = dict(base)
        base["training_ids"] = np.r_[base["training_ids"], base["validation_ids"]]
        base["validation_ids"] = base["test_ids"]
    summary, comparisons = compare_retrieval(base, query_count=query_count, top_k=top_k,
                                              candidate_sizes=(pool,), candidate_metadata=rows)
    fsummary, fqueries = compare_fourier(base, {32: model}, query_count=query_count, top_k=top_k,
                                          candidate_sizes=(pool,), candidate_metadata=rows)
    by_id = {r["query_file_id"]: r for r in comparisons if r["method"] == "PCA"}
    if set(by_id) != {r["query_file_id"] for r in fqueries}:
        raise ValueError("Comparison query sets differ")
    combined = []
    for item in comparisons:
        combined.append({"query_file_id": item["query_file_id"], "method": item["method"],
                         "recall_top_k": item["candidate_recall_top_k"],
                         "reranked_recall_top_k": item["reranked_recall_top_k"],
                         "retrieved_candidates": item["retrieved_candidates"],
                         "lookup_seconds": item["lookup_seconds"],
                         "rerank_seconds": item["rerank_seconds"],
                         "query_missing_product_metadata": item["policy_query_missing_product_metadata"],
                         "excluded_same_product": item["policy_same_product"]})
    for item in fqueries:
        audit = by_id[item["query_file_id"]]
        combined.append({"query_file_id": item["query_file_id"], "method": "Fourier-PCA-32",
                         "recall_top_k": item["recall_top_k"],
                         "reranked_recall_top_k": item["reranked_recall_top_k"],
                         "retrieved_candidates": item["retrieved_candidates"],
                         "lookup_seconds": item["lookup_seconds"],
                         "rerank_seconds": item["rerank_seconds"],
                         "query_missing_product_metadata": audit["policy_query_missing_product_metadata"],
                         "excluded_same_product": audit["policy_same_product"]})
    corpus_ids = set(map(int, np.r_[base["training_ids"], base["validation_ids"]]))
    corpus_rows = [row for row in rows if int(row["file_id"]) in corpus_ids]
    report = {"scope": ("test queries; train+validation+test corpus; no model refit" if partition == "test"
                        else "validation only; train+validation corpus; test not evaluated"),
              "partition": partition,
              "query_count": query_count, "top_k": top_k, "candidate_pool": pool,
              "query_ids_sha256": sha256("\n".join(map(str, sorted(by_id))).encode("ascii")).hexdigest(),
              "corpus_size": len(corpus_rows),
              "corpus_missing_product_key": sum(product_key(row) is None for row in corpus_rows),
              "source_manifest_sha256": _digest(source / "manifest.json"),
              "split_manifest_sha256": _digest(split / "manifest.json"),
              "artifact_index_sha256": _digest(artifact / "index.npz"),
              "fourier_model_sha256": _digest(fourier / "pca-32.npz"),
              "code_sha256": {name: _digest(Path(__file__).parent / name) for name in
                              ("ml_validation_comparison.py", "ml_candidate_policy.py",
                               "ml_compare_retrieval.py", "ml_fourier_pca.py", "ml_test_sample.py")},
              "python": sys.version.split()[0], "numpy": np.__version__,
              "sklearn": sklearn.__version__, "platform": platform.platform(),
              "recall": {method: float(np.mean([r["recall_top_k"] for r in combined if r["method"] == method]))
                         for method in ("PCA", "LSH", "Fourier-PCA-32")},
              "timing_scope": "diagnostic only; Fourier and PCA sort full corpus; no PostgreSQL or extraction; lookup timings include eligibility filtering only for Fourier",
              "memory_scope": "Fourier embedding array bytes only; excludes model, index overhead, temporaries and process memory",
              "pca_lsh_summary": summary, "fourier_summary": fsummary}
    output.mkdir(parents=True)
    with (output / "per_query.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=combined[0].keys())
        writer.writeheader()
        writer.writerows(combined)
    (output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "split", "artifact", "fourier", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--query-count", type=int, default=100)
    parser.add_argument("--partition", choices=("validation", "test"), default="validation")
    args = parser.parse_args()
    report = run(args.source, args.split, args.artifact, args.fourier, args.output,
                 query_count=args.query_count, partition=args.partition)
    print(json.dumps(report["recall"], indent=2))


if __name__ == "__main__":
    main()
