"""Bounded offline benchmark of a frozen Fourier model on a larger real export."""

from __future__ import annotations

import argparse
import csv
import json
import platform
import sys
from pathlib import Path
from time import perf_counter

import numpy as np
import sklearn
from sklearn.neighbors import NearestNeighbors

from .ml_candidate_policy import eligible_candidates, filter_candidate_order, product_key
from .ml_fourier_pca import fourier_magnitude
from .ml_split import _digest, load_export
from .ml_test_sample import _scores
from .ml_validation_comparison import load_inputs


def benchmark(source: Path, split: Path, artifact: Path, fourier: Path, large_export: Path,
              output: Path, *, size: int = 50000, query_count: int = 20, pool: int = 100):
    if output.exists():
        raise FileExistsError(output)
    if size < 101 or query_count < 1 or pool < 10 or pool >= size:
        raise ValueError("Invalid benchmark limits")
    old_rows, base, model = load_inputs(source, split, artifact, fourier)
    rows, vectors = load_export(large_export, max_shapes=150000)
    if len(rows) < size:
        raise ValueError("Export has fewer unique shapes than requested")
    positions = np.linspace(0, len(rows) - 1, size, dtype=int)
    rows = [rows[i] for i in positions]
    vectors = vectors[positions]
    ids = np.asarray([r["file_id"] for r in rows])
    validation = np.flatnonzero(np.isin(base["file_ids"], base["validation_ids"]))
    validation = validation[np.argsort(base["file_ids"][validation])]
    if query_count > len(validation):
        raise ValueError("Too many validation queries")
    queries = validation[np.linspace(0, len(validation) - 1, query_count, dtype=int)]
    old_by_id = {r["file_id"]: r for r in old_rows}
    start = perf_counter()
    embedding = (fourier_magnitude(vectors) - model["mean"]) @ model["components"].T
    nn = NearestNeighbors(metric="euclidean").fit(embedding)
    build_time = perf_counter() - start
    records = []
    for query in queries:
        qid = int(base["file_ids"][query])
        qrow = old_by_id[qid]
        eligible, audit = eligible_candidates([qrow] + rows, 0)
        eligible = eligible[1:]
        if int(eligible.sum()) < 10:
            raise ValueError("Too few eligible candidates")
        query_embedding = (fourier_magnitude(base["vectors"][query]) - model["mean"]) @ model["components"].T
        start = perf_counter()
        _, neighbours = nn.kneighbors(query_embedding.reshape(1, -1), n_neighbors=size)
        selected = filter_candidate_order(neighbours[0], eligible, pool)
        lookup_seconds = perf_counter() - start
        start = perf_counter()
        all_rmse = np.empty(size, dtype=np.float64)
        all_cosine = np.empty(size, dtype=np.float64)
        for offset in range(0, size, 2048):
            end = min(offset + 2048, size)
            chunk = [(int(ids[i]), rows[i]["feature_digest"], vectors[i], None, None)
                     for i in range(offset, end)]
            all_rmse[offset:end], all_cosine[offset:end] = _scores(base["vectors"][query], chunk)
        all_rmse[~eligible] = np.inf
        exact = set(np.lexsort((ids, -all_cosine, all_rmse))[:10].tolist())
        reference_seconds = perf_counter() - start
        start = perf_counter()
        ranked = np.lexsort((ids[selected], -all_cosine[selected], all_rmse[selected]))
        final = {selected[i] for i in ranked[:10]}
        # Ordering here reuses exact scores; measure full independent reranking below.
        selected_rows = [(int(ids[i]), rows[i]["feature_digest"], vectors[i], None, None) for i in selected]
        rmse, cosine = _scores(base["vectors"][query], selected_rows)
        reranked = np.lexsort((ids[selected], -cosine, rmse))
        final_actual = {selected[i] for i in reranked[:10]}
        rerank_seconds = perf_counter() - start
        if final != final_actual:
            raise ValueError("Exact and candidate ranking disagree")
        records.append({"query_file_id": qid, "recall_top10": len(final_actual & exact) / 10,
                        "retrieved": len(selected), "lookup_seconds": lookup_seconds,
                        "reference_seconds": reference_seconds, "rerank_seconds": rerank_seconds,
                        "query_missing_product_key": audit["query_missing_product_metadata"]})
    report = {"scope": "exploratory validation queries against larger real export; no test evaluation",
              "query_count": query_count, "index_size": size, "candidate_pool": pool,
              "source_export_sha256": _digest(large_export / "manifest.json"),
              "source_model_sha256": _digest(fourier / "pca-32.npz"),
              "split_sha256": _digest(split / "manifest.json"),
              "code_sha256": _digest(Path(__file__)), "numpy": np.__version__,
              "sklearn": sklearn.__version__, "python": sys.version.split()[0],
              "platform": platform.platform(), "index_build_seconds": build_time,
              "embedding_bytes": embedding.nbytes, "vectors_bytes": vectors.nbytes,
              "missing_product_keys": sum(product_key(row) is None for row in rows),
              "recall_mean": float(np.mean([r["recall_top10"] for r in records])),
              "queries_incomplete": sum(r["recall_top10"] < 1 for r in records),
              "lookup_median_seconds": float(np.median([r["lookup_seconds"] for r in records])),
              "rerank_median_seconds": float(np.median([r["rerank_seconds"] for r in records])),
              "memory_scope": "array bytes only; not peak process memory",
              "selection": "evenly spaced file IDs from deduplicated stratified export"}
    output.mkdir(parents=True)
    index_path = output / "index.npz"
    np.savez_compressed(index_path, file_ids=ids, embedding=embedding.astype(np.float32))
    report["index_sha256"] = _digest(index_path)
    with (output / "per_query.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=records[0].keys())
        writer.writeheader()
        writer.writerows(records)
    (output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "split", "artifact", "fourier", "large-export", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--size", type=int, default=50000)
    parser.add_argument("--query-count", type=int, default=20)
    args = parser.parse_args()
    result = benchmark(args.source, args.split, args.artifact, args.fourier,
                       args.large_export, args.output, size=args.size, query_count=args.query_count)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
