"""Offline stability checks for clustering on the frozen PCA training split."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from sklearn.cluster import HDBSCAN, KMeans
from sklearn.metrics import adjusted_rand_score

from .ml_pipeline import load_index


def _representatives(x: np.ndarray, ids: np.ndarray, labels: np.ndarray) -> dict[str, int]:
    result = {}
    for label in sorted(set(int(value) for value in labels) - {-1}):
        positions = np.flatnonzero(labels == label)
        centre = x[positions].mean(axis=0)
        closest = positions[np.argmin(np.sum((x[positions] - centre) ** 2, axis=1))]
        result[str(label)] = int(ids[closest])
    return result


def assess_stability(arrays: dict, *, k: int, seed: int = 42,
                     repetitions: int = 5, fraction: float = 0.8) -> dict:
    ids = arrays["file_ids"]
    mask = np.isin(ids, arrays["training_ids"])
    x = arrays["embedding"][mask]
    selected_ids = ids[mask]
    if not 2 <= k < len(x) or repetitions < 2 or not 0 < fraction < 1:
        raise ValueError("Invalid stability configuration")
    baseline_k = KMeans(n_clusters=k, n_init=10, random_state=seed).fit(x)
    baseline_h = HDBSCAN(min_cluster_size=30, min_samples=10, copy=False).fit(x)
    seed_ari = []
    subsample_k_ari = []
    subsample_h_ari = []
    noise_fractions = []
    for repetition in range(repetitions):
        alternative = KMeans(n_clusters=k, n_init=10, random_state=seed + repetition + 1).fit(x)
        seed_ari.append(float(adjusted_rand_score(baseline_k.labels_, alternative.labels_)))
        rng = np.random.default_rng(seed + repetition)
        positions = np.sort(rng.choice(len(x), size=int(len(x) * fraction), replace=False))
        subset_k = KMeans(n_clusters=k, n_init=10, random_state=seed).fit(x[positions])
        subset_h = HDBSCAN(min_cluster_size=30, min_samples=10, copy=False).fit(x[positions])
        subsample_k_ari.append(float(adjusted_rand_score(baseline_k.labels_[positions],
                                                        subset_k.labels_)))
        subsample_h_ari.append(float(adjusted_rand_score(baseline_h.labels_[positions],
                                                        subset_h.labels_)))
        noise_fractions.append(float(np.mean(subset_h.labels_ == -1)))
    return {
        "sample_size": len(x), "kmeans_k": k, "seed": seed,
        "repetitions": repetitions, "subsample_fraction": fraction,
        "metric": "adjusted Rand index; includes HDBSCAN noise label -1",
        "kmeans_seed_ari": seed_ari,
        "kmeans_subsample_ari": subsample_k_ari,
        "hdbscan_subsample_ari": subsample_h_ari,
        "hdbscan_subsample_noise_fraction": noise_fractions,
        "baseline_hdbscan_noise_fraction": float(np.mean(baseline_h.labels_ == -1)),
        "baseline_hdbscan_cluster_count": len(set(baseline_h.labels_) - {-1}),
        "kmeans_representative_file_ids": _representatives(x, selected_ids, baseline_k.labels_),
        "hdbscan_representative_file_ids": _representatives(x, selected_ids, baseline_h.labels_),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Assess clustering stability on a saved PCA sample")
    parser.add_argument("--artifact", type=Path, default=Path("experiments/runs/pca32-v5"))
    args = parser.parse_args()
    output = args.artifact / "stability.json"
    if output.exists():
        raise FileExistsError(f"Stability result already exists: {output}")
    _, arrays = load_index(args.artifact)
    selected_k = json.loads((args.artifact / "exploration.json").read_text(encoding="utf-8"))["kmeans_selected_k"]
    report = assess_stability(arrays, k=int(selected_k))
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
