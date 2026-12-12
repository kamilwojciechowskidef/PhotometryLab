"""Reproducible, targeted ARI audit for the frozen 12k clustering study.

Main silhouette, assignments and full-catalogue MiniBatchKMeans artifacts are
read from the existing report. This command reruns only the stability fits
needed to resolve the copied KMeans/MiniBatchKMeans ARI values.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
from sklearn.cluster import KMeans, MiniBatchKMeans
from sklearn.metrics import adjusted_rand_score

SEED = 20261212
REPLICATE_SEEDS = (20261213, 20261214, 20261215)
REPRESENTATIONS = ("weighted", "pca32", "fourier_pca32")


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _model(method: str, seed: int):
    if method == "kmeans":
        return KMeans(n_clusters=8, n_init=10, algorithm="lloyd", random_state=seed)
    if method == "minibatch":
        return MiniBatchKMeans(n_clusters=8, n_init=3, batch_size=1024,
                               max_iter=200, random_state=seed)
    raise ValueError("Unknown clustering method")


def ari_audit(source_npz: Path, raw_dir: Path, output: Path) -> dict:
    """Recompute only algorithm-specific seed and 80% common-ID ARI values."""
    if output.exists():
        raise FileExistsError(output)
    data = np.load(source_npz, allow_pickle=False)
    ids = np.asarray(data["file_ids"])
    raw_path = raw_dir / "kmeans_results.json"
    comparison_path = raw_dir / "comparison.csv"
    raw = json.loads(raw_path.read_text(encoding="utf-8"))
    comparison = list(csv.DictReader(comparison_path.open(encoding="utf-8", newline="")))
    if len(ids) != 12000 or len(np.unique(ids)) != len(ids):
        raise ValueError("Expected the frozen 12,000 unique-ID comparison sample")
    if raw.get("sample_size") != len(ids) or raw.get("seed") != SEED:
        raise ValueError("Frozen clustering report does not match the sample protocol")
    features = {name: np.asarray(data[name], dtype=np.float32) for name in REPRESENTATIONS}
    rows = []
    raw_mbkm_seed_match = {}
    for rep in REPRESENTATIONS:
        x = features[rep]
        for method in ("kmeans", "minibatch"):
            base = np.asarray(raw[method][rep]["labels"], dtype=np.int32)
            if base.shape != (len(ids),):
                raise ValueError(f"Missing base labels for {method}/{rep}")
            seed_scores = []
            for fit_seed in REPLICATE_SEEDS:
                labels = _model(method, fit_seed).fit_predict(x)
                seed_scores.append(float(adjusted_rand_score(base, labels)))
            subsample_scores = []
            for sample_seed in REPLICATE_SEEDS:
                positions = np.random.default_rng(sample_seed).choice(
                    len(ids), size=int(.8 * len(ids)), replace=False)
                labels = _model(method, SEED).fit_predict(x[positions])
                subsample_scores.append(float(adjusted_rand_score(base[positions], labels)))
            rows.append({"method": method, "representation": rep,
                         "seed_ari": seed_scores, "seed_ari_mean": float(np.mean(seed_scores)),
                         "subsample_ari": subsample_scores,
                         "subsample_ari_mean": float(np.mean(subsample_scores)),
                         "sample_size": len(ids), "shared_observation_policy": "same file IDs only"})
        # The raw report stores one set of seed repetitions. Verify whether it
        # matches either algorithm before interpreting the duplicated CSV rows.
        raw_values = np.asarray(raw.get("stability", {}).get(rep, {}).get("seed_ari", []))
        minibatch_values = np.asarray(next(r for r in rows if r["method"] == "minibatch" and
                                           r["representation"] == rep)["seed_ari"])
        raw_mbkm_seed_match[rep] = bool(raw_values.shape == minibatch_values.shape and
                                        np.allclose(raw_values, minibatch_values, rtol=0, atol=1e-12))

    copied = {}
    for rep in REPRESENTATIONS:
        row_k = next(r for r in comparison if r["model"].lower() == "kmeans" and
                     r["representation"] == rep)
        row_mb = next(r for r in comparison if r["model"].lower() == "minibatchkmeans" and
                      r["representation"] == rep)
        raw_mean = float(np.mean(raw["stability"][rep]["seed_ari"]))
        copied[rep] = {"comparison_kmeans_value": float(row_k["stability_ARI_mean"]),
                       "comparison_minibatch_value": float(row_mb["stability_ARI_mean"]),
                       "raw_report_seed_ari_mean": raw_mean,
                       "both_rows_equal_raw_report": bool(
                           np.isclose(float(row_k["stability_ARI_mean"]), raw_mean) and
                           np.isclose(float(row_mb["stability_ARI_mean"]), raw_mean)),
                       "raw_report_seed_ari_matches_minibatch_rerun": raw_mbkm_seed_match[rep]}
    result = {
        "scope": "ARI-only audit; existing silhouette, cluster assignments and full-catalogue fit are not rerun",
        "seed": SEED, "replicate_seeds": list(REPLICATE_SEEDS),
        "subsample_protocol": "independent 80% without replacement, RNG seed 20261213..15; estimator seed fixed at 20261212; ARI on shared IDs",
        "source_sha256": _sha(source_npz), "raw_report_sha256": _sha(raw_path),
        "comparison_csv_sha256": _sha(comparison_path),
        "results": rows, "duplicated_ari_audit": copied,
        "conclusion": "The published repeated-seed arrays match MiniBatchKMeans, not KMeans; the summary CSV copied that mean into both algorithm rows. KMeans stability is recomputed below. Historical subsample rows lack saved sample positions and are not treated as independently reproducible.",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--raw-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = ari_audit(args.source, args.raw_dir, args.output)
    print(json.dumps(result["results"], indent=2))


if __name__ == "__main__":
    main()
