"""Offline clustering and anomaly exploration on a frozen PCA training split."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from sklearn.cluster import HDBSCAN, KMeans
from sklearn.ensemble import IsolationForest
from sklearn.metrics import silhouette_score
from sklearn.neighbors import LocalOutlierFactor

from .ml_pipeline import load_index


def explore(arrays: dict, *, seed: int = 42):
    ids = arrays["file_ids"]
    train_mask = np.isin(ids, arrays["training_ids"])
    x = arrays["embedding"][train_mask]
    selected_ids = ids[train_mask]
    if len(x) < 100:
        raise ValueError("Clustering sample is too small")
    scores = {}
    fits = {}
    for k in (2, 4, 8, 16):
        if k >= len(x):
            continue
        model = KMeans(n_clusters=k, n_init=10, random_state=seed).fit(x)
        quality = float(silhouette_score(x, model.labels_, sample_size=min(500, len(x)),
                                         random_state=seed))
        scores[k] = quality
        fits[k] = model
    best_k = max(scores, key=scores.get)
    kmeans = fits[best_k]
    density = HDBSCAN(min_cluster_size=30, min_samples=10, copy=False).fit(x)
    forest = IsolationForest(n_estimators=200, contamination="auto",
                             random_state=seed).fit(x)
    lof = LocalOutlierFactor(n_neighbors=20).fit(x)
    density_clusters = set(density.labels_) - {-1}
    report = {
        "sample_size": len(x), "random_state": seed,
        "kmeans_silhouette_by_k": {str(k): value for k, value in scores.items()},
        "kmeans_selected_k": best_k,
        "hdbscan_cluster_count": len(density_clusters),
        "hdbscan_noise_fraction": float(np.mean(density.labels_ == -1)),
        "isolation_score_convention": "higher means more unusual; -score_samples",
        "lof_score_convention": "higher means more unusual; -negative_outlier_factor_",
    }
    outputs = {
        "file_ids": selected_ids,
        "kmeans_labels": kmeans.labels_,
        "kmeans_centroids": kmeans.cluster_centers_.astype(np.float32),
        "hdbscan_labels": density.labels_,
        "isolation_scores": (-forest.score_samples(x)).astype(np.float32),
        "lof_scores": (-lof.negative_outlier_factor_).astype(np.float32),
    }
    return report, outputs


def main():
    parser = argparse.ArgumentParser(description="Explore clusters and anomalies offline")
    parser.add_argument("--artifact", type=Path, default=Path("experiments/runs/pca32-v1"))
    args = parser.parse_args()
    report_path = args.artifact / "exploration.json"
    arrays_path = args.artifact / "exploration.npz"
    if report_path.exists() or arrays_path.exists():
        raise FileExistsError("Exploration results already exist; refusing to overwrite")
    _, arrays = load_index(args.artifact)
    report, outputs = explore(arrays)
    np.savez_compressed(arrays_path, **outputs)
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
