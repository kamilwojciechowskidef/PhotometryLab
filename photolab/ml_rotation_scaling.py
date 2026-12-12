"""Bounded compute-cost proxy for rotation-aware PCA scans.

Repeated real embeddings are used only to measure scan cost, never model quality.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from .ml_compare_retrieval import _rotation_pca_order
from .ml_pipeline import load_index


MAX_EMBEDDING_BYTES = 128 * 1024 * 1024


def benchmark_scaling(arrays: dict, sizes, *, query_count: int = 3):
    ids = arrays["file_ids"]
    corpus = np.flatnonzero(np.isin(ids, np.r_[arrays["training_ids"], arrays["validation_ids"]]))
    validation = np.flatnonzero(np.isin(ids, arrays["validation_ids"]))
    if query_count < 1 or len(validation) < query_count or not sizes or any(n < 1 for n in sizes):
        raise ValueError("Invalid query count or corpus sizes")
    queries = validation[np.linspace(0, len(validation) - 1, query_count, dtype=int)]
    base = arrays["embedding"][corpus]
    rows = []
    for size in sizes:
        if size * base.shape[1] * base.dtype.itemsize > MAX_EMBEDDING_BYTES:
            raise ValueError("Requested embedding array exceeds 128 MiB safety limit")
        embedding = np.tile(base, (int(np.ceil(size / len(base))), 1))[:size].copy()
        proxy = {"mean": arrays["mean"], "components": arrays["components"],
                 "embedding": embedding, "file_ids": np.arange(size, dtype=np.int64)}
        positions = np.arange(size)
        seconds = []
        for query in queries:
            start = perf_counter()
            _rotation_pca_order(arrays["vectors"][query], proxy, positions)
            seconds.append(perf_counter() - start)
        rows.append({"rows": size, "embedding_mib": embedding.nbytes / 2**20,
                     "queries": query_count, "median_seconds": float(np.median(seconds)),
                     "min_seconds": min(seconds), "max_seconds": max(seconds)})
    return rows


def main():
    parser = argparse.ArgumentParser(description="Benchmark rotation-aware PCA scan cost on repeated embeddings")
    parser.add_argument("--artifact", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--query-count", type=int, default=3)
    parser.add_argument("--sizes", type=int, nargs="+", default=[8840, 35360, 141440, 565760, 1486853])
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    metadata, arrays = load_index(args.artifact)
    rows = benchmark_scaling(arrays, args.sizes, query_count=args.query_count)
    args.output.mkdir(parents=True)
    with (args.output / "summary.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    report = {"feature_version": metadata["feature_version"],
              "artifact": str(args.artifact), "query_count": args.query_count,
              "scope": "repeated real embeddings; scan and sort only; no PostgreSQL, feature extraction or accuracy measurement",
              "rows": rows}
    (args.output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()
