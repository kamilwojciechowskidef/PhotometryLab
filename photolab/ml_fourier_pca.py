"""Offline PCA on rotation-invariant Fourier magnitudes of weighted shapes."""

from __future__ import annotations

import argparse
import csv
import json
import os
from pathlib import Path
import platform
import sys
from time import perf_counter

import numpy as np
import sklearn
from sklearn.decomposition import PCA
from sklearn.neighbors import NearestNeighbors

from .features import FEATURE_DIMENSIONS, FEATURE_VERSION
from .ml_candidate_policy import eligible_candidates, filter_candidate_order
from .ml_pipeline import load_index
from .ml_split import _digest
from .ml_test_sample import _scores


REPRESENTATION_VERSION = "fourier-magnitude-rfft-c36-g19-ortho-v1"
FOURIER_DIMENSIONS = 19 * 19


def fourier_magnitude(vectors: np.ndarray) -> np.ndarray:
    """Rotation-invariant FFT magnitudes of the existing weighted 36 x 19 grid."""
    x = np.asarray(vectors, dtype=np.float32)
    one = x.ndim == 1
    if one:
        x = x[None, :]
    if x.ndim != 2 or x.shape[1] != FEATURE_DIMENSIONS or not np.isfinite(x).all():
        raise ValueError("Invalid weighted shape vectors")
    result = np.abs(np.fft.rfft(x.reshape(-1, 36, 19), axis=1,
                                 norm="ortho")).reshape(len(x), FOURIER_DIMENSIONS)
    result = result.astype(np.float32)
    return result[0] if one else result


def fit_fourier_pca(base: dict, components: int, *, seed: int = 42) -> dict:
    """Fit only on frozen training IDs; preserve validation and test isolation."""
    ids = np.asarray(base["file_ids"])
    train = np.isin(ids, base["training_ids"])
    validation = np.isin(ids, base["validation_ids"])
    if not 1 <= components < int(train.sum()) or not validation.any():
        raise ValueError("Invalid PCA components or split")
    features = fourier_magnitude(base["vectors"])
    model = PCA(n_components=components, svd_solver="randomized", random_state=seed)
    model.fit(features[train])
    embedding = model.transform(features).astype(np.float32)
    reconstructed = model.inverse_transform(model.transform(features[validation]))
    rmse = float(np.sqrt(np.mean((features[validation] - reconstructed) ** 2)))
    return {"file_ids": ids, "embedding": embedding,
            "mean": model.mean_.astype(np.float32),
            "components": model.components_.astype(np.float32),
            "explained_variance_ratio": model.explained_variance_ratio_.astype(np.float32),
            "validation_reconstruction_rmse": np.asarray(rmse, dtype=np.float32),
            "training_ids": base["training_ids"],
            "validation_ids": base["validation_ids"], "test_ids": base["test_ids"]}


def compare_fourier(base: dict, models: dict[int, dict], *, query_count: int = 100,
                    top_k: int = 10, candidate_sizes=(25, 50, 100), candidate_metadata=None):
    ids = base["file_ids"]
    corpus = np.flatnonzero(np.isin(ids, np.r_[base["training_ids"], base["validation_ids"]]))
    validation = np.flatnonzero(np.isin(ids, base["validation_ids"]))
    validation = validation[np.argsort(ids[validation], kind="stable")]
    if (query_count < 1 or len(validation) < query_count or top_k < 1 or
            not candidate_sizes or any(m < top_k for m in candidate_sizes) or
            len(corpus) <= max(candidate_sizes)):
        raise ValueError("Invalid comparison sample")
    queries = validation[np.linspace(0, len(validation) - 1, query_count, dtype=int)]
    rows = [(int(ids[i]), str(base["digests"][i]), base["vectors"][i], None, None)
            for i in corpus]
    if candidate_metadata is not None:
        metadata_by_id = {int(row["file_id"]): row for row in candidate_metadata}
        if len(metadata_by_id) != len(candidate_metadata):
            raise ValueError("Duplicate metadata file ID")
        try:
            metadata = [metadata_by_id[int(ids[i])] for i in corpus]
        except KeyError as exc:
            raise ValueError("Missing candidate metadata") from exc
        if any(str(row["feature_digest"]) != str(base["digests"][i])
               for row, i in zip(metadata, corpus)):
            raise ValueError("Candidate metadata digest mismatch")
    exact = {}
    eligibility = {}
    for query in queries:
        own = int(np.flatnonzero(corpus == query)[0])
        if candidate_metadata is None:
            mask = np.ones(len(corpus), dtype=bool)
            mask[own] = False
        else:
            mask, _ = eligible_candidates(metadata, own)
        if int(mask.sum()) < top_k:
            raise ValueError("Too few eligible reference candidates")
        eligibility[int(query)] = mask
        rmse, cosine = _scores(base["vectors"][query], rows)
        rmse[~mask] = np.inf
        exact[int(query)] = set(np.lexsort((ids[corpus], -cosine, rmse))[:top_k].tolist())
    summaries, per_query = [], []
    for dimensions, arrays in sorted(models.items()):
        if not np.array_equal(arrays["file_ids"], ids):
            raise ValueError("Model ID order differs from frozen corpus")
        embedding = arrays["embedding"]
        start = perf_counter()
        nn = NearestNeighbors(metric="euclidean").fit(embedding[corpus])
        build_seconds = perf_counter() - start
        recalls = {size: [] for size in candidate_sizes}
        reranked_recalls = {size: [] for size in candidate_sizes}
        rerank_times = {size: [] for size in candidate_sizes}
        lookup_seconds = []
        for query in queries:
            start = perf_counter()
            _, neighbours = nn.kneighbors(embedding[query].reshape(1, -1),
                                          n_neighbors=len(corpus) if candidate_metadata is not None
                                          else max(candidate_sizes) + 1)
            positions = filter_candidate_order(neighbours[0], eligibility[int(query)], len(corpus))
            lookup_time = perf_counter() - start
            lookup_seconds.append(lookup_time)
            for size in candidate_sizes:
                selected = positions[:size]
                value = len(exact[int(query)].intersection(selected)) / top_k
                recalls[size].append(value)
                start = perf_counter()
                final = set()
                if selected:
                    rmse, cosine = _scores(base["vectors"][query], [rows[i] for i in selected])
                    order = np.lexsort((ids[corpus][selected], -cosine, rmse))
                    final = {selected[i] for i in order[:top_k]}
                rerank_time = perf_counter() - start
                rerank_value = len(exact[int(query)].intersection(final)) / top_k
                reranked_recalls[size].append(rerank_value)
                rerank_times[size].append(rerank_time)
                per_query.append({"components": dimensions, "query_file_id": int(ids[query]),
                                  "candidate_pool": size, "recall_top_k": value,
                                  "retrieved_candidates": len(selected),
                                  "reranked_recall_top_k": rerank_value,
                                  "lookup_seconds": lookup_time,
                                  "rerank_seconds": rerank_time})
        summaries.append({"components": dimensions,
                          "explained_variance_ratio": float(arrays["explained_variance_ratio"].sum()),
                          "validation_reconstruction_rmse": float(arrays["validation_reconstruction_rmse"]),
                          **{f"recall_top_{top_k}_pool_{size}": float(np.mean(recalls[size]))
                             for size in candidate_sizes},
                          **{f"reranked_recall_top_{top_k}_pool_{size}": float(np.mean(reranked_recalls[size]))
                             for size in candidate_sizes},
                          **{f"median_rerank_seconds_pool_{size}": float(np.median(rerank_times[size]))
                             for size in candidate_sizes},
                          "index_build_seconds": build_seconds,
                          "embedding_corpus_bytes": int(embedding[corpus].nbytes),
                          "median_lookup_seconds": float(np.median(lookup_seconds))})
    return summaries, per_query


def run_experiment(artifact: Path, output: Path, *, dimensions=(8, 16, 32, 64, 128),
                   query_count: int = 100, top_k: int = 10,
                   candidate_sizes=(25, 50, 100)):
    if output.exists():
        raise FileExistsError(output)
    if not dimensions or len(set(dimensions)) != len(dimensions):
        raise ValueError("PCA dimensions must be distinct")
    source_metadata, base = load_index(artifact)
    models, training_times = {}, {}
    for count in dimensions:
        start = perf_counter()
        models[count] = fit_fourier_pca(base, count)
        training_times[count] = perf_counter() - start
    summary, per_query = compare_fourier(base, models, query_count=query_count,
                                         top_k=top_k,
                                         candidate_sizes=candidate_sizes)
    output.mkdir(parents=True)
    for count, arrays in models.items():
        np.savez_compressed(output / f"pca-{count}.npz", **arrays)
    model_hashes = {str(count): _digest(output / f"pca-{count}.npz") for count in models}
    for row in summary:
        row["training_seconds"] = training_times[row["components"]]
    for name, records in (("summary.csv", summary), ("per_query.csv", per_query)):
        with (output / name).open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=records[0].keys())
            writer.writeheader()
            writer.writerows(records)
    report = {"representation_version": REPRESENTATION_VERSION,
              "source_feature_version": FEATURE_VERSION,
              "source_artifact": str(artifact),
              "source_metadata_sha256": _digest(artifact / "metadata.json"),
              "source_index_sha256": _digest(artifact / "index.npz"),
              "source_code_contract": source_metadata["contract_hashes"],
              "code_sha256": _digest(Path(__file__)),
              "model_sha256": model_hashes,
              "seed": 42, "dimensions": list(dimensions),
              "training_size": len(base["training_ids"]),
              "validation_size": len(base["validation_ids"]),
              "test_size_not_evaluated": len(base["test_ids"]),
              "query_count": query_count, "top_k": top_k,
              "candidate_sizes": list(candidate_sizes),
              "python_version": sys.version.split()[0], "numpy_version": np.__version__,
              "sklearn_version": sklearn.__version__, "platform": platform.platform(),
              "logical_cpus": os.cpu_count(),
              "reference": "rotation-aligned weighted RMSE top-10 in train+validation corpus",
              "reconstruction_units": "FFT magnitude of max-normalized, solid-angle-weighted cd shape",
              "summary": summary}
    (output / "run.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description="Train and compare PCA on rotation-invariant Fourier magnitudes")
    parser.add_argument("--artifact", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--dimensions", type=int, nargs="+", default=[8, 16, 32, 64, 128])
    parser.add_argument("--query-count", type=int, default=100)
    parser.add_argument("--candidate-sizes", type=int, nargs="+", default=[25, 50, 100])
    args = parser.parse_args()
    result = run_experiment(args.artifact, args.output, dimensions=tuple(args.dimensions),
                            query_count=args.query_count,
                            candidate_sizes=tuple(sorted(set(args.candidate_sizes))))
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
