"""Fair candidate-retrieval comparison on one frozen validation corpus."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from time import perf_counter

import numpy as np
from sklearn.neighbors import NearestNeighbors

from .features import feature_bucket_matrix
from .ml_candidate_policy import eligible_candidates, filter_candidate_order
from .ml_pipeline import load_index
from .ml_test_sample import _scores


def _lsh_order(buckets: np.ndarray, query_position: int, ids: np.ndarray) -> list[int]:
    """Match the database ORDER BY matching bands DESC, file_id ASC."""
    matches = np.count_nonzero(buckets == buckets[query_position], axis=1)
    matches[query_position] = 0
    return [int(i) for i in np.lexsort((ids, -matches)) if matches[i] > 0]


def _rotation_pca_order(query_vector: np.ndarray, arrays: dict, corpus: np.ndarray,
                        *, chunk_size: int = 4096) -> list[int]:
    """Rank candidates by minimum PCA distance over 36 rotations of the query."""
    if chunk_size < 1:
        raise ValueError("Chunk size must be positive")
    matrix = np.asarray(query_vector, dtype=np.float32).reshape(36, 19)
    rotations = np.stack([np.roll(matrix, shift, axis=0).reshape(-1)
                          for shift in range(36)])
    query_embeddings = (rotations - arrays["mean"]) @ arrays["components"].T
    distances = np.empty(len(corpus), dtype=np.float32)
    for start in range(0, len(corpus), chunk_size):
        part = arrays["embedding"][corpus[start:start + chunk_size]]
        delta = query_embeddings[:, None, :] - part[None, :, :]
        distances[start:start + len(part)] = np.min(np.sum(delta * delta, axis=2), axis=0)
    return np.lexsort((arrays["file_ids"][corpus], distances)).tolist()


def compare_retrieval(arrays: dict, *, query_count: int = 100, top_k: int = 10,
                      candidate_sizes=(25, 50, 100), rotation_pca: bool = False,
                      candidate_metadata=None):
    """Use identical queries, candidate IDs, shape vectors and exact RMSE reference."""
    ids = arrays["file_ids"]
    if query_count < 1 or top_k < 1 or not candidate_sizes or any(m < top_k for m in candidate_sizes):
        raise ValueError("Invalid comparison parameters")
    corpus = np.flatnonzero(np.isin(ids, np.r_[arrays["training_ids"], arrays["validation_ids"]]))
    validation = np.flatnonzero(np.isin(ids, arrays["validation_ids"]))
    validation = validation[np.argsort(ids[validation], kind="stable")]
    if len(validation) < query_count or len(corpus) <= max(candidate_sizes):
        raise ValueError("Comparison corpus is too small")
    queries = validation[np.linspace(0, len(validation) - 1, query_count, dtype=int)]
    vectors = arrays["vectors"][corpus]
    embeddings = arrays["embedding"][corpus]
    buckets = feature_bucket_matrix(vectors)
    nn = NearestNeighbors(metric="euclidean").fit(embeddings)
    rows = [(int(ids[i]), str(arrays["digests"][i]), vectors[pos], None, None)
            for pos, i in enumerate(corpus)]
    if candidate_metadata is not None:
        metadata_by_id = {int(row["file_id"]): row for row in candidate_metadata}
        if len(metadata_by_id) != len(candidate_metadata):
            raise ValueError("Duplicate metadata file ID")
        try:
            metadata = [metadata_by_id[int(ids[i])] for i in corpus]
        except KeyError as exc:
            raise ValueError("Missing candidate metadata") from exc
        if any(str(row["feature_digest"]) != str(arrays["digests"][i])
               for row, i in zip(metadata, corpus)):
            raise ValueError("Candidate metadata digest mismatch")
    per_query = []
    for query in queries:
        own = int(np.flatnonzero(corpus == query)[0])
        if candidate_metadata is None:
            eligible = np.ones(len(corpus), dtype=bool)
            eligible[own] = False
            audit = {}
        else:
            eligible, audit = eligible_candidates(metadata, own)
        if int(eligible.sum()) < top_k:
            raise ValueError("Too few eligible reference candidates")
        start = perf_counter()
        exact_rmse, exact_cosine = _scores(arrays["vectors"][query], rows)
        exact_seconds = perf_counter() - start
        exact_rmse[~eligible] = np.inf
        exact_order = np.lexsort((ids[corpus], -exact_cosine, exact_rmse))
        exact_top = set(exact_order[:top_k].tolist())

        start = perf_counter()
        _, neighbours = nn.kneighbors(arrays["embedding"][query].reshape(1, -1),
                                      n_neighbors=len(corpus) if candidate_metadata is not None
                                      else max(candidate_sizes) + 1)
        pca_seconds = perf_counter() - start
        pca_order = filter_candidate_order(neighbours[0], eligible, len(corpus))

        if rotation_pca:
            start = perf_counter()
            rotated_order = filter_candidate_order(
                _rotation_pca_order(arrays["vectors"][query], arrays, corpus), eligible, len(corpus))
            rotated_seconds = perf_counter() - start

        start = perf_counter()
        lsh_order = filter_candidate_order(_lsh_order(buckets, own, ids[corpus]),
                                           eligible, len(corpus))
        lsh_seconds = perf_counter() - start
        methods = [("PCA", pca_order, pca_seconds), ("LSH", lsh_order, lsh_seconds)]
        if rotation_pca:
            methods.append(("PCA-rotation", rotated_order, rotated_seconds))
        for size in candidate_sizes:
            for method, order, lookup_seconds in methods:
                selected = order[:size]
                found = len(exact_top.intersection(selected)) / top_k
                start = perf_counter()
                final = set()
                if selected:
                    rerank_rows = [rows[i] for i in selected]
                    rerank_rmse, rerank_cosine = _scores(arrays["vectors"][query], rerank_rows)
                    rerank_order = np.lexsort((ids[corpus][selected], -rerank_cosine, rerank_rmse))
                    final = {selected[i] for i in rerank_order[:top_k]}
                rerank_seconds = perf_counter() - start
                per_query.append({
                    "query_file_id": int(ids[query]), "method": method, "candidate_pool": size,
                    "available_candidates": len(order), "retrieved_candidates": len(selected),
                    "candidate_recall_top_k": found,
                    "reranked_recall_top_k": len(exact_top.intersection(final)) / top_k,
                    "exact_seconds": exact_seconds, "lookup_seconds": lookup_seconds,
                    "rerank_seconds": rerank_seconds,
                    **{f"policy_{key}": value for key, value in audit.items()},
                })
    summary = []
    for method in (("PCA", "LSH", "PCA-rotation") if rotation_pca else ("PCA", "LSH")):
        for size in candidate_sizes:
            subset = [row for row in per_query if row["method"] == method and row["candidate_pool"] == size]
            summary.append({
                "method": method, "candidate_pool": size, "queries": len(subset),
                "candidate_recall_top_k": float(np.mean([r["candidate_recall_top_k"] for r in subset])),
                "reranked_recall_top_k": float(np.mean([r["reranked_recall_top_k"] for r in subset])),
                "median_retrieved_candidates": float(np.median([r["retrieved_candidates"] for r in subset])),
                "median_lookup_seconds": float(np.median([r["lookup_seconds"] for r in subset])),
                "median_rerank_seconds": float(np.median([r["rerank_seconds"] for r in subset])),
                "median_exact_seconds": float(np.median([r["exact_seconds"] for r in subset])),
            })
    return summary, per_query


def main():
    parser = argparse.ArgumentParser(description="Compare PCA, LSH and full exact ranking on one sample")
    parser.add_argument("--artifact", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--query-count", type=int, default=100)
    parser.add_argument("--candidate-sizes", type=int, nargs="+", default=[25, 50, 100])
    parser.add_argument("--rotation-pca", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    metadata, arrays = load_index(args.artifact)
    sizes = tuple(sorted(set(args.candidate_sizes)))
    summary, per_query = compare_retrieval(arrays, query_count=args.query_count,
                                           candidate_sizes=sizes, rotation_pca=args.rotation_pca)
    args.output.mkdir(parents=True)
    for name, records in (("summary.csv", summary), ("per_query.csv", per_query)):
        with (args.output / name).open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=records[0].keys())
            writer.writeheader()
            writer.writerows(records)
    report = {"feature_version": metadata["feature_version"],
              "artifact": str(args.artifact), "query_count": args.query_count,
              "candidate_sizes": list(sizes),
              "reference": "full rotation-aligned weighted RMSE in train+validation corpus",
              "methods": "PCA nearest neighbours; LSH matching-band count as in database lookup; optional minimum PCA distance over 36 query rotations",
              "scope": "offline fixed corpus; no PostgreSQL latency; test set untouched",
              "summary": summary}
    (args.output / "comparison.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
