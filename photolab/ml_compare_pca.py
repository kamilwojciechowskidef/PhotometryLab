"""Compare PCA dimensions on one frozen split without evaluating the test set."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from time import perf_counter

import numpy as np
from sklearn.neighbors import NearestNeighbors

from .ml_pipeline import load_index
from .ml_test_sample import _scores
from .ml_train_export import train_export


def compare_models(models: dict[int, dict], *, query_count: int = 20,
                   top_k: int = 10, candidate_sizes=(25, 50, 100)) -> tuple[list[dict], list[dict]]:
    """Recall of exact rotation-aligned RMSE top-K within train+validation corpus."""
    if not models or query_count < 1 or top_k < 1 or not candidate_sizes or any(m < top_k for m in candidate_sizes):
        raise ValueError("Invalid comparison configuration")
    first = next(iter(models.values()))
    ids = first["file_ids"]
    candidate_mask = np.isin(ids, np.r_[first["training_ids"], first["validation_ids"]])
    corpus = np.flatnonzero(candidate_mask)
    validation = np.flatnonzero(np.isin(ids, first["validation_ids"]))
    if len(validation) < query_count or len(corpus) <= max(candidate_sizes) or len(corpus) <= top_k:
        raise ValueError("Comparison sample is too small")
    queries = validation[np.linspace(0, len(validation) - 1, query_count, dtype=int)]
    rows = [(int(ids[i]), str(first["digests"][i]), first["vectors"][i], None, None)
            for i in corpus]
    exact = {}
    for query in queries:
        rmse, _ = _scores(first["vectors"][query], rows)
        rmse[corpus == query] = np.inf
        exact[int(query)] = set(np.lexsort((ids[corpus], rmse))[:top_k].tolist())
    summaries, per_query = [], []
    for dimensions, arrays in sorted(models.items()):
        if (not np.array_equal(arrays["file_ids"], ids) or
                not np.array_equal(arrays["training_ids"], first["training_ids"]) or
                not np.array_equal(arrays["validation_ids"], first["validation_ids"]) or
                not np.array_equal(arrays["test_ids"], first["test_ids"]) or
                not np.array_equal(arrays["vectors"], first["vectors"])):
            raise ValueError("Models do not share the same frozen data and split")
        embedding = arrays["embedding"][corpus]
        nn = NearestNeighbors(metric="euclidean").fit(embedding)
        recalls = {m: [] for m in candidate_sizes}
        times = []
        for query in queries:
            start = perf_counter()
            _, neighbours = nn.kneighbors(arrays["embedding"][query].reshape(1, -1),
                                          n_neighbors=max(candidate_sizes) + 1)
            times.append(perf_counter() - start)
            ranked = [int(i) for i in neighbours[0] if corpus[i] != query]
            for pool in candidate_sizes:
                value = len(exact[int(query)].intersection(ranked[:pool])) / top_k
                recalls[pool].append(value)
                per_query.append({"components": dimensions, "query_file_id": int(ids[query]),
                                  "candidate_pool": pool, "recall_at_k": value})
        summaries.append({
            "components": dimensions,
            "explained_variance_ratio": float(arrays["explained_variance_ratio"].sum()),
            "validation_reconstruction_rmse": float(arrays["validation_reconstruction_rmse"]),
            **{f"recall_top_{top_k}_pool_{m}": float(np.mean(recalls[m])) for m in candidate_sizes},
            "pca_lookup_seconds_median": float(np.median(times)),
        })
    return summaries, per_query


def run_comparison(source: Path, split: Path, output: Path, *, dimensions=(8, 16, 32, 64, 128),
                   query_count: int = 20, top_k: int = 10, candidate_sizes=(25, 50, 100)):
    if output.exists():
        raise FileExistsError(output)
    if len(set(dimensions)) != len(dimensions) or any(d < 1 for d in dimensions):
        raise ValueError("PCA dimensions must be distinct positive integers")
    output.mkdir(parents=True)
    models = {}
    run_metadata = {}
    for dimensions_count in dimensions:
        directory = output / f"pca-{dimensions_count}"
        train_export(source, split, directory, components=dimensions_count)
        _, models[dimensions_count] = load_index(directory)
        run_metadata[dimensions_count] = json.loads((directory / "run.json").read_text(encoding="utf-8"))
    summaries, per_query = compare_models(models, query_count=query_count, top_k=top_k,
                                          candidate_sizes=candidate_sizes)
    for row in summaries:
        row["training_seconds"] = run_metadata[row["components"]]["training_seconds"]
    with (output / "summary.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=summaries[0].keys())
        writer.writeheader()
        writer.writerows(summaries)
    with (output / "per_query.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=per_query[0].keys())
        writer.writeheader()
        writer.writerows(per_query)
    report = {"source": str(source), "split": str(split), "dimensions": list(dimensions),
              "source_manifest_sha256": next(iter(run_metadata.values()))["source_manifest_sha256"],
              "split_manifest_sha256": next(iter(run_metadata.values()))["split_manifest_sha256"],
              "query_count": query_count, "top_k": top_k, "candidate_sizes": list(candidate_sizes),
              "candidate_corpus": "train+validation only; test and excluded shapes omitted",
              "reference": "rotation-aligned weighted RMSE top-K; not human relevance",
              "timing_scope": "local PCA neighbour lookup only; excludes preparation and reranking; sensitive to system load",
              "summary": summaries}
    (output / "comparison.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description="Compare PCA dimensions on one frozen ML split")
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--split", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--dimensions", type=int, nargs="+", default=[8, 16, 32, 64, 128])
    parser.add_argument("--query-count", type=int, default=20)
    args = parser.parse_args()
    result = run_comparison(args.source, args.split, args.output, dimensions=args.dimensions,
                            query_count=args.query_count)
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
