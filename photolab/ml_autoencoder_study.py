"""Bounded, leakage-aware 32D autoencoder comparison for photometric shapes.

The model is deliberately an offline research artifact. It is not imported by
the application or the catalogue-search path.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import platform
import sys
from copy import deepcopy
from pathlib import Path
from time import perf_counter

import joblib
import numpy as np
import sklearn
from scipy.stats import spearmanr
from sklearn.decomposition import PCA
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupShuffleSplit
from sklearn.neighbors import NearestNeighbors
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from .ml_candidate_policy import product_key
from .ml_fourier_pca import FOURIER_DIMENSIONS, fourier_magnitude
from .ml_validation_comparison import load_inputs
from .ml_split import _digest, load_export

SEED = 20261218
HIDDEN_LAYERS = (128, 32, 128)
MAX_EPOCHS = 100
PATIENCE = 10
MAX_TRAIN_SECONDS = 120.0
POOL_SIZE = 2000


def _fit_autoencoder(x: np.ndarray, groups: np.ndarray, *, seed: int = SEED,
                     max_epochs: int = MAX_EPOCHS, patience: int = PATIENCE,
                     max_seconds: float = MAX_TRAIN_SECONDS, checkpoint: Path | None = None):
    """Fit a dense reconstruction MLP with a group-held-out early-stop set."""
    x = np.asarray(x, dtype=np.float32)
    groups = np.asarray(groups)
    if x.ndim != 2 or x.shape[0] != len(groups) or len(np.unique(groups)) < 4:
        raise ValueError("Invalid training matrix or groups")
    train_pos, stop_pos = next(GroupShuffleSplit(n_splits=1, train_size=.9,
                                                 random_state=seed).split(x, groups=groups))
    scaler = StandardScaler().fit(x[train_pos])
    train = scaler.transform(x[train_pos]).astype(np.float32)
    stop = scaler.transform(x[stop_pos]).astype(np.float32)
    model = MLPRegressor(hidden_layer_sizes=HIDDEN_LAYERS, activation="relu", solver="adam",
                         alpha=1e-4, batch_size=min(256, len(train)), learning_rate_init=1e-3,
                         max_iter=1, tol=0.0, shuffle=True, random_state=seed)
    best_loss, best_epoch, stale = float("inf"), 0, 0
    best_model = None
    curve = []
    started = perf_counter()
    with threadpool_limits(limits=1):
        for epoch in range(1, max_epochs + 1):
            model.partial_fit(train, train)
            validation_loss = float(np.mean((model.predict(stop) - stop) ** 2))
            curve.append({"epoch": epoch, "train_mse": float(model.loss_),
                          "early_stop_group_mse": validation_loss,
                          "elapsed_seconds": perf_counter() - started})
            if validation_loss < best_loss - 1e-7:
                best_loss, best_epoch, stale = validation_loss, epoch, 0
                best_model = deepcopy(model)
                if checkpoint is not None:
                    joblib.dump({"model": best_model, "scaler": scaler, "epoch": epoch}, checkpoint)
            else:
                stale += 1
            if stale >= patience or perf_counter() - started >= max_seconds:
                break
    if best_model is None:
        raise RuntimeError("Autoencoder did not produce a valid checkpoint")
    # Refit on every outer-training group for the selected epoch count. The
    # untouched outer validation and frozen test have no role in this fit.
    final_scaler = StandardScaler().fit(x)
    all_train = final_scaler.transform(x).astype(np.float32)
    final_model = MLPRegressor(hidden_layer_sizes=HIDDEN_LAYERS, activation="relu", solver="adam",
                               alpha=1e-4, batch_size=min(256, len(all_train)), learning_rate_init=1e-3,
                               max_iter=1, tol=0.0, shuffle=True, random_state=seed)
    refit_started = perf_counter()
    with threadpool_limits(limits=1):
        for _ in range(best_epoch):
            final_model.partial_fit(all_train, all_train)
    return final_model, final_scaler, curve, {
        "best_epoch": best_epoch, "early_stop_groups": int(len(stop_pos)),
        "early_stop_mse_scaled": best_loss,
        "early_stop_training_seconds": float(curve[-1]["elapsed_seconds"]),
        "full_training_refit_seconds": perf_counter() - refit_started,
        "stopped_by": "patience" if stale >= patience else "epoch_or_time_budget",
    }


def _encode(model, scaler, x):
    value = scaler.transform(np.asarray(x, dtype=np.float32)).astype(np.float32)
    for layer in range(2):
        value = value @ model.coefs_[layer] + model.intercepts_[layer]
        value = np.maximum(value, 0)
    return value.astype(np.float32)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_learning_svg(curve, path: Path) -> None:
    values = np.asarray([[row["epoch"], row["train_mse"], row["early_stop_group_mse"]]
                         for row in curve], dtype=float)
    width, height, margin = 900, 520, 60
    lo = max(0.0, float(values[:, 1:].min()) * .9)
    hi = float(values[:, 1:].max()) * 1.05
    hi = max(hi, lo + 1e-9)
    def point(epoch, loss):
        x = margin + (epoch - 1) / max(1, len(values) - 1) * (width - 2 * margin)
        y = height - margin - (loss - lo) / (hi - lo) * (height - 2 * margin)
        return f"{x:.1f},{y:.1f}"
    train_line = " ".join(point(row[0], row[1]) for row in values)
    stop_line = " ".join(point(row[0], row[2]) for row in values)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">'
           '<rect width="100%" height="100%" fill="white"/><text x="450" y="28" text-anchor="middle" font-size="18">Autoencoder learning curve</text>'
           f'<text x="12" y="48" font-size="12">MSE: {lo:.5g}–{hi:.5g}</text>'
           f'<polyline fill="none" stroke="#2166ac" stroke-width="2" points="{train_line}"/>'
           f'<polyline fill="none" stroke="#b2182b" stroke-width="2" points="{stop_line}"/>'
           f'<text x="{margin}" y="{height-18}" font-size="13">Epoch</text>'
           f'<line x1="{width-220}" y1="35" x2="{width-190}" y2="35" stroke="#2166ac" stroke-width="2"/><text x="{width-184}" y="40" font-size="13">Train</text>'
           f'<line x1="{width-125}" y1="35" x2="{width-95}" y2="35" stroke="#b2182b" stroke-width="2"/><text x="{width-89}" y="40" font-size="13">Early stop groups</text></svg>')
    path.write_text(svg, encoding="utf-8")


def _read_catalogue_manifest(source: Path):
    manifest_path = source / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema_version") != 2 or manifest.get("dimensions") != 684:
        raise ValueError("Unsupported full catalogue export")
    if _sha(source / "metadata.jsonl") != manifest["metadata_sha256"]:
        raise ValueError("Catalogue metadata checksum mismatch")
    rows = [json.loads(row) for row in (source / "metadata.jsonl").read_text(encoding="utf-8").splitlines()]
    if len(rows) != manifest["exported_shapes"]:
        raise ValueError("Catalogue metadata count mismatch")
    return manifest, rows


def _catalogue_features(source: Path, manifest: dict):
    """Yield verified mmap chunks; avoids materializing the full 441k x 684 array."""
    for chunk in manifest["chunks"]:
        path = source / chunk["file"]
        if _sha(path) != chunk["sha256"]:
            raise ValueError(f"Catalogue chunk checksum mismatch: {path.name}")
        value = np.load(path, mmap_mode="r", allow_pickle=False)
        if value.shape != (chunk["rows"], 684):
            raise ValueError("Invalid catalogue feature chunk")
        yield value


def _top_indices(distances: np.ndarray, ids: np.ndarray, count: int):
    if len(distances) <= count:
        chosen = np.arange(len(distances))
    else:
        chosen = np.argpartition(distances, count)[:count]
    return chosen[np.lexsort((ids[chosen], distances[chosen]))]


def run(*, source: Path, split: Path, pca_artifact: Path, fourier_artifact: Path,
        full_catalogue: Path, expert_dir: Path, output: Path, query_count: int = 50):
    if output.exists():
        raise FileExistsError(output)
    rows, base, fourier_model = load_inputs(source, split, pca_artifact, fourier_artifact)
    assignments_file = split / "assignments.jsonl"
    split_manifest = json.loads((split / "manifest.json").read_text(encoding="utf-8"))
    if split_manifest.get("source_manifest_sha256") != _digest(source / "manifest.json") or \
            split_manifest.get("assignments_sha256") != _digest(assignments_file):
        raise ValueError("Grouped split does not match the source export")
    assignments = [json.loads(line) for line in assignments_file.read_text(encoding="utf-8").splitlines()]
    if len(assignments) != len(rows):
        raise ValueError("Grouped split row count differs from export")
    assignment_by_id = {int(a["file_id"]): a for a in assignments}
    selected_rows = {int(r["file_id"]): r for r in rows}
    ids = np.asarray(base["file_ids"], dtype=np.int64)
    selected_assignments = [assignment_by_id[int(fid)] for fid in ids]
    selected_metadata = [selected_rows[int(fid)] for fid in ids]
    labels = np.asarray([a["split"] for a in selected_assignments])
    groups = np.asarray([a["group"] for a in selected_assignments])
    if any(set(groups[labels == a]) & set(groups[labels == b])
           for a, b in (("train", "validation"), ("train", "test"), ("validation", "test"))):
        raise ValueError("Shape/product groups overlap between partitions")
    train = labels == "train"
    validation = labels == "validation"
    train_ids = set(map(int, ids[train]))
    validation_ids = set(map(int, ids[validation]))
    if not train_ids or not validation_ids:
        raise ValueError("Empty training or validation partition")

    weighted = np.asarray(base["vectors"], dtype=np.float32)
    fourier = fourier_magnitude(weighted)
    fmean, fcomponents = fourier_model["mean"], fourier_model["components"]
    pca32 = PCA(n_components=32, svd_solver="randomized", random_state=split_manifest["seed"])
    pca32.fit(weighted[train])
    ae_input = fourier
    output.mkdir(parents=True)
    pca_path = output / "pca32-comparison.joblib"
    joblib.dump(pca32, pca_path)
    checkpoint = output / "autoencoder-checkpoint.joblib"
    started = perf_counter()
    ae_model, ae_scaler, curve, ae_training = _fit_autoencoder(
        ae_input[train], groups[train], checkpoint=checkpoint)
    ae_training["total_seconds"] = perf_counter() - started
    joblib.dump({"model": ae_model, "scaler": ae_scaler, "input_dimensions": FOURIER_DIMENSIONS,
                 "latent_dimensions": 32, "seed": SEED, "architecture": HIDDEN_LAYERS},
                output / "autoencoder-final.joblib")
    with (output / "learning_curve.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=curve[0].keys()); writer.writeheader(); writer.writerows(curve)
    _write_learning_svg(curve, output / "learning_curve.svg")

    # Reconstruction scores use the fixed outer validation, never frozen test.
    ae_val_recon = ae_model.predict(ae_scaler.transform(ae_input[validation]))
    ae_rmse = float(np.sqrt(np.mean((ae_val_recon - ae_scaler.transform(ae_input[validation])) ** 2)))
    pca_val = pca32.transform(weighted[validation])
    pca_recon = pca32.inverse_transform(pca_val)
    pca_rmse = float(np.sqrt(np.mean((pca_recon - weighted[validation]) ** 2)))
    f_val = (fourier[validation] - fmean) @ fcomponents.T
    f_recon = f_val @ fcomponents + fmean
    f_rmse = float(np.sqrt(np.mean((f_recon - fourier[validation]) ** 2)))

    catalogue_manifest, catalogue_rows = _read_catalogue_manifest(full_catalogue)
    catalogue_ids = np.asarray([r["file_id"] for r in catalogue_rows], dtype=np.int64)
    if len(np.unique(catalogue_ids)) != len(catalogue_ids):
        raise ValueError("Full catalogue export contains duplicate IDs")
    # Fixed validation query list is chosen before distance scoring.
    val_order = np.flatnonzero(validation)[np.argsort(ids[validation], kind="stable")]
    query_positions = val_order[np.linspace(0, len(val_order) - 1, min(query_count, len(val_order)), dtype=int)]
    query_ids = ids[query_positions]
    cat_lookup = {int(fid): i for i, fid in enumerate(catalogue_ids)}
    digest_lookup = {str(row["feature_digest"]): i for i, row in enumerate(catalogue_rows)}
    query_metadata = [selected_metadata[int(pos)] for pos in query_positions]
    try:
        cat_query_pos = np.asarray([digest_lookup[str(row["feature_digest"])] for row in query_metadata])
    except KeyError as exc:
        raise ValueError("A grouped validation shape is absent from the full catalogue by feature digest") from exc
    query_catalog_ids = catalogue_ids[cat_query_pos]
    query_started = perf_counter(); pca_query_embedding = pca32.transform(weighted[query_positions])
    pca_query_seconds = perf_counter() - query_started
    query_started = perf_counter(); fourier_query_input = fourier_magnitude(weighted[query_positions])
    fourier_query_embedding = (fourier_query_input - fmean) @ fcomponents.T
    fourier_query_seconds = perf_counter() - query_started
    query_started = perf_counter(); ae_query_embedding = _encode(ae_model, ae_scaler, fourier_query_input)
    ae_query_seconds = perf_counter() - query_started

    # Save compact full-catalogue embeddings privately and time every transform.
    embeddings = {}
    transform_times = {}
    for name in ("pca32", "fourier_pca32", "autoencoder32"):
        path = output / f"catalogue-{name}.npy"
        target = np.lib.format.open_memmap(path, mode="w+", dtype=np.float32,
                                           shape=(len(catalogue_rows), 32))
        start = perf_counter(); offset = 0
        for chunk in _catalogue_features(full_catalogue, catalogue_manifest):
            stop = offset + len(chunk)
            if name == "pca32":
                embedded = pca32.transform(chunk)
            elif name == "fourier_pca32":
                fx = fourier_magnitude(chunk)
                embedded = (fx - fmean) @ fcomponents.T
            else:
                fx = fourier_magnitude(chunk)
                embedded = _encode(ae_model, ae_scaler, fx)
            target[offset:stop] = embedded
            offset = stop
        target.flush(); transform_times[name] = perf_counter() - start
        embeddings[name] = np.load(path, mmap_mode="r", allow_pickle=False)

    # Retrieval quality is compared on the untouched grouped validation queries
    # against the outer training corpus. Full-catalogue transforms above
    # measure index inference only; exhaustive scoring over 441k records is not
    # necessary for this bounded representation comparison.
    id_to_meta = {int(r["file_id"]): r for r in catalogue_rows}
    corpus_pos = np.flatnonzero(train)
    corpus_ids = ids[corpus_pos]
    corpus_rows = [selected_metadata[int(pos)] for pos in corpus_pos]
    corpus_vectors = weighted[corpus_pos]
    corpus_representations = {
        "pca32": pca32.transform(corpus_vectors),
        "fourier_pca32": (fourier_magnitude(corpus_vectors) - fmean) @ fcomponents.T,
        "autoencoder32": _encode(ae_model, ae_scaler, fourier_magnitude(corpus_vectors)),
    }
    query_representations = {
        "pca32": pca32.transform(weighted[query_positions]),
        "fourier_pca32": (fourier_magnitude(weighted[query_positions]) - fmean) @ fcomponents.T,
        "autoencoder32": _encode(ae_model, ae_scaler, fourier_magnitude(weighted[query_positions])),
    }
    exact = []
    for qi, query_pos in enumerate(query_positions):
        qkey = product_key(selected_metadata[int(query_pos)])
        eligible = corpus_ids != ids[query_pos]
        if qkey is not None:
            eligible &= np.asarray([product_key(row) != qkey for row in corpus_rows])
        candidates = np.flatnonzero(eligible)
        distances = np.sqrt(np.mean((corpus_vectors[candidates] - weighted[query_pos]) ** 2, axis=1))
        exact.append(set(candidates[_top_indices(distances, corpus_ids[candidates], 10)].tolist()))
    retrieval = []
    retrieval_seconds = {}
    for name, matrix in corpus_representations.items():
        start = perf_counter()
        with threadpool_limits(limits=1):
            nn = NearestNeighbors(n_neighbors=min(POOL_SIZE + 20, len(matrix)), algorithm="brute", metric="euclidean").fit(matrix)
            _, positions = nn.kneighbors(query_representations[name], return_distance=True)
        retrieval_seconds[name] = perf_counter() - start
        recalls = []
        for qi, qid in enumerate(query_ids):
            qrow = selected_metadata[int(query_positions[qi])]; qkey = product_key(qrow)
            ordered = []
            for pos in positions[qi]:
                cid = int(corpus_ids[pos])
                if cid == int(qid) or (qkey is not None and product_key(corpus_rows[pos]) == qkey):
                    continue
                ordered.append(int(pos))
                if len(ordered) == POOL_SIZE:
                    break
            recalls.append(len(set(ordered) & exact[qi]) / 10)
            retrieval.append({"query_file_id": int(qid), "method": name,
                              "candidate_pool": len(ordered), "canonical_recall_at_10": recalls[-1]})
    # The candidate pool metric is deliberately recall before exact reranking;
    # production reranking by 36-orientation photometry is outside this study.

    # Expert ratings: descriptive, blinded pairs only; never used for fit/tuning.
    ratings_path = expert_dir / "ratings_1" / "v000500.csv"
    pairs_path = expert_dir / "pairs.csv"
    membership_path = expert_dir / "membership_private_v2.json"
    membership = json.loads(membership_path.read_text(encoding="utf-8"))
    if membership.get("pairs_sha256") != _sha(pairs_path):
        raise ValueError("Expert membership does not match the frozen pairs")
    pair_rows = list(csv.DictReader(pairs_path.open(encoding="utf-8-sig", newline="")))
    rating_rows = list(csv.DictReader(ratings_path.open(encoding="utf-8-sig", newline="")))
    if len(pair_rows) != 500 or len(rating_rows) != 500:
        raise ValueError("Expected the existing complete set of 500 expert ratings")
    ratings = {(r["query_file_id"], r["candidate_file_id"]): int(r["human_shape_rating"]) for r in rating_rows}
    pair_similarity = {name: [] for name in embeddings}
    covered_pair_rows = []
    expert_query = []
    expert_candidate = []
    expert_labels = []
    for row in pair_rows:
        qid, cid = int(row["query_file_id"]), int(row["candidate_file_id"])
        try:
            qi = cat_lookup[qid] if qid in cat_lookup else digest_lookup[str(row["query_feature_digest"])]
            ci = cat_lookup[cid] if cid in cat_lookup else digest_lookup[str(row["candidate_feature_digest"])]
        except KeyError:
            continue
        rating = ratings[(str(qid), str(cid))]
        covered_pair_rows.append({**row, "human_shape_rating": str(rating)})
        expert_query.append(qi); expert_candidate.append(ci); expert_labels.append(rating)
        for name, matrix in embeddings.items():
            pair_similarity[name].append(float(np.linalg.norm(matrix[qi] - matrix[ci])))
    expert_metrics = []
    for name, distances in pair_similarity.items():
        by_query = {}
        for row, dist in zip(covered_pair_rows, distances):
            by_query.setdefault(row["query_file_id"], []).append((int(row["human_shape_rating"]), -dist))
        rho = [spearmanr([v[0] for v in group], [v[1] for v in group]).statistic
               for group in by_query.values() if len(group) >= 3 and len(set(v[0] for v in group)) > 1]
        labels = np.asarray(expert_labels) >= 2
        auc = float(roc_auc_score(labels, -np.asarray(distances))) if len(set(labels)) == 2 else None
        expert_metrics.append({"method": name, "rated_pairs_covered": len(distances),
                               "mean_within_query_spearman": float(np.nanmean(rho)) if rho else None,
                               "queries_with_defined_spearman": len(rho),
                               "pairwise_auc_rating_ge_2": auc})

    # Rotation robustness on 10 fixed validation queries: measure embedding
    # drift from all 36 C rotations. Fourier magnitude is the invariant input.
    rotation_rows = []
    rotation_query_positions = query_positions[:min(10, len(query_positions))]
    for qi in rotation_query_positions:
        original = weighted[qi].reshape(36, 19)
        rotated = np.stack([np.roll(original, shift, axis=0).reshape(-1) for shift in range(36)])
        frot = fourier_magnitude(rotated)
        p_rot = pca32.transform(rotated)
        f_rot = (frot - fmean) @ fcomponents.T
        ae_rot = _encode(ae_model, ae_scaler, frot)
        baseline_fourier = ((fourier_magnitude(weighted[qi:qi+1]) - fmean) @ fcomponents.T)[0]
        for name, values, baseline in (
            ("pca32", p_rot, pca32.transform(weighted[qi:qi+1])[0]),
            ("fourier_pca32", f_rot, baseline_fourier),
            ("autoencoder32", ae_rot, _encode(ae_model, ae_scaler, fourier_magnitude(weighted[qi:qi+1]))[0]),
        ):
            drift = np.linalg.norm(values - baseline[None, :], axis=1)
            rotation_rows.append({"file_id": int(ids[qi]), "method": name,
                                  "max_latent_drift": float(drift.max()), "mean_latent_drift": float(drift.mean())})

    result = {
        "scope": "limited validation comparison; frozen test partition not read for scoring or tuning",
        "seed": SEED, "python_version": sys.version.split()[0], "numpy_version": np.__version__,
        "sklearn_version": sklearn.__version__, "platform": platform.platform(),
        "input_representation": "361 Fourier magnitudes (rFFT over 36 C planes of existing weighted 684D shape)",
        "architecture": {"input": 361, "hidden": list(HIDDEN_LAYERS), "latent": 32,
                         "output": 361, "activation": "ReLU hidden; linear reconstruction output",
                         "optimizer": "Adam", "batch_size": 256, "learning_rate": 0.001,
                         "alpha": 0.0001, "max_epochs": MAX_EPOCHS, "patience": PATIENCE,
                         "thread_limit": 1, "max_training_seconds": MAX_TRAIN_SECONDS},
        "grouped_counts": split_manifest["counts"], "train_only_preprocessing": True,
        "validation_queries": len(query_ids), "full_catalogue_shapes": len(catalogue_rows),
        "pool_size": POOL_SIZE,
        "training": ae_training,
        "methods": [
            {"method": "PCA-32", "fit_partition": "outer train", "validation_reconstruction_rmse_684d": pca_rmse,
             "full_catalogue_transform_seconds": transform_times["pca32"], "query_embedding_inference_seconds": pca_query_seconds,
             "index_build_and_retrieval_50_queries_seconds": retrieval_seconds["pca32"]},
            {"method": "Fourier-PCA-32", "fit_partition": "existing outer train model", "validation_reconstruction_rmse_361d": f_rmse,
             "full_catalogue_transform_seconds": transform_times["fourier_pca32"], "query_embedding_inference_seconds": fourier_query_seconds,
             "index_build_and_retrieval_50_queries_seconds": retrieval_seconds["fourier_pca32"]},
            {"method": "Autoencoder-32", "fit_partition": "outer train; internal group holdout for early stopping", "validation_reconstruction_rmse_scaled_361d": ae_rmse,
             "full_catalogue_transform_seconds": transform_times["autoencoder32"], "query_embedding_inference_seconds": ae_query_seconds,
             "index_build_and_retrieval_50_queries_seconds": retrieval_seconds["autoencoder32"]},
        ],
        "retrieval": {"reference": "top-10 weighted canonical RMSE over grouped outer-training corpus; same-product and self IDs excluded",
                      "metrics": "candidate-pool recall@10 at fixed pool 2000; validation queries are disjoint by group; no post-retrieval 36-orientation reranking",
                      "by_method": {name: float(np.mean([r["canonical_recall_at_10"] for r in retrieval if r["method"] == name]))
                                    for name in embeddings}},
        "expert_ratings": {"ratings_sha256": _sha(ratings_path), "rated_pair_count": 500,
                            "interpretation": "descriptive correlation/AUC on the existing selected 10 candidates per query; no tuning",
                            "metrics": expert_metrics},
        "rotation": {"query_count": len(rotation_query_positions), "shifts": 36, "metrics": rotation_rows},
        "limitations": ["Validation is a grouped but finite subset from one catalogue; frozen test was not evaluated.",
                        "Retrieval reference uses canonical weighted RMSE; it does not reproduce the production 36-C-rotation rerank.",
                        "Expert-rated candidates were selected by earlier methods and are not an unbiased full-catalogue sample.",
                        "Single-reviewer 0–3 ratings are descriptive and cannot establish inter-rater agreement.",
                        "Autoencoder and PCA reconstruction errors use different input spaces and are not directly comparable.",
                        "No model or interface integration is performed by this research module."],
        "provenance": {"source_manifest_sha256": _digest(source / "manifest.json"),
                       "split_manifest_sha256": _digest(split / "manifest.json"),
                       "full_catalogue_manifest_sha256": _digest(full_catalogue / "manifest.json"),
                       "fourier_model_sha256": _digest(fourier_artifact / "pca-32.npz"),
                       "expert_pairs_sha256": _sha(pairs_path), "expert_ratings_sha256": _sha(ratings_path),
                       "study_code_sha256": _sha(Path(__file__)),
                       "autoencoder_sha256": _sha(output / "autoencoder-final.joblib"),
                       "pca32_sha256": _sha(pca_path),
                       "checkpoint_sha256": _sha(checkpoint)},
    }
    with (output / "retrieval_per_query.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=retrieval[0].keys()); writer.writeheader(); writer.writerows(retrieval)
    with (output / "expert_metrics.json").open("w", encoding="utf-8") as handle:
        json.dump(expert_metrics, handle, indent=2, ensure_ascii=False)
    with (output / "rotation.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rotation_rows[0].keys()); writer.writeheader(); writer.writerows(rotation_rows)
    (output / "report.json").write_text(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "split", "pca-artifact", "fourier-artifact", "full-catalogue", "expert-dir", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--query-count", type=int, default=50)
    args = parser.parse_args()
    result = run(source=args.source, split=args.split, pca_artifact=args.pca_artifact,
                 fourier_artifact=args.fourier_artifact, full_catalogue=args.full_catalogue,
                 expert_dir=args.expert_dir, output=args.output, query_count=args.query_count)
    print(json.dumps({"training": result["training"], "methods": result["methods"],
                      "retrieval": result["retrieval"], "expert_ratings": result["expert_ratings"]}, indent=2))


if __name__ == "__main__":
    main()
