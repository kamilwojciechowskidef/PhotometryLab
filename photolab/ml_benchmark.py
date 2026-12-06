"""Compare exact RMSE top-K with PCA candidate retrieval on a frozen sample."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np
from sklearn.neighbors import NearestNeighbors

from .ml_pipeline import load_index
from .ml_test_sample import _scores


def benchmark(arrays: dict, *, query_count: int = 20, top_k: int = 10,
              candidate_sizes=(25, 50, 100, 200)):
    ids = arrays["file_ids"]
    x = arrays["vectors"]
    embedding = arrays["embedding"]
    validation = np.flatnonzero(np.isin(ids, arrays["validation_ids"]))[:query_count]
    if len(validation) != query_count or top_k >= len(ids) or max(candidate_sizes) >= len(ids):
        raise ValueError("Invalid benchmark sample or candidate sizes")
    nn = NearestNeighbors(metric="euclidean").fit(embedding)
    rows = [(int(ids[i]), str(arrays["digests"][i]), x[i], None, None)
            for i in range(len(ids))]
    recall = {m: [] for m in candidate_sizes}
    exact_times = []
    retrieval_times = []
    for query_pos in validation:
        t0 = perf_counter()
        rmse, _ = _scores(x[query_pos], rows)
        rmse[query_pos] = np.inf
        exact_top = set(np.argsort(rmse)[:top_k])
        exact_times.append(perf_counter() - t0)
        t1 = perf_counter()
        _, neighbours = nn.kneighbors(embedding[query_pos].reshape(1, -1),
                                      n_neighbors=max(candidate_sizes) + 1)
        positions = [int(i) for i in neighbours[0] if i != query_pos]
        retrieval_times.append(perf_counter() - t1)
        for m in candidate_sizes:
            recall[m].append(len(exact_top.intersection(positions[:m])) / top_k)
    return {
        "scope": "2000-shape sampled index; exact weighted RMSE top-K, not human relevance",
        "queries": [int(ids[i]) for i in validation], "top_k": top_k,
        "candidate_recall": {str(m): float(np.mean(values)) for m, values in recall.items()},
        "exact_seconds_median": float(np.median(exact_times)),
        "exact_seconds_p95": float(np.quantile(exact_times, 0.95)),
        "pca_retrieval_seconds_median": float(np.median(retrieval_times)),
        "pca_retrieval_seconds_p95": float(np.quantile(retrieval_times, 0.95)),
        "timing_note": "PCA timings exclude feature extraction and exact reranking; benchmark is local only",
    }


def main():
    parser = argparse.ArgumentParser(description="Benchmark exact vs PCA retrieval on saved sample")
    parser.add_argument("--artifact", type=Path, default=Path("experiments/runs/pca32-v1"))
    args = parser.parse_args()
    output = args.artifact / "benchmark.json"
    if output.exists():
        raise FileExistsError("Benchmark output already exists; refusing to overwrite")
    _, arrays = load_index(args.artifact)
    report = benchmark(arrays)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
