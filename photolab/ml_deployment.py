"""Versioned local inference bundle for the validated clustering and IF models."""
from __future__ import annotations

import argparse
import hashlib
from functools import lru_cache
import json
import os
from pathlib import Path
import platform
import time

import joblib
import numpy as np
import sklearn
from sklearn.cluster import MiniBatchKMeans
from sklearn.decomposition import PCA
from sklearn.ensemble import IsolationForest

from .features import FEATURE_DIMENSIONS, FEATURE_VERSION, build_feature
from .ml_anomaly_study import SEED as ANOMALY_SEED, normalize_weighted
from .ml_anomaly_study import anomaly_scores, fit_detector
from .ml_fourier_pca import REPRESENTATION_VERSION, fourier_magnitude
from .ml_split import _digest

SCHEMA_VERSION = 1
CLUSTER_MANIFEST = "clustering.json"
ANOMALY_MANIFEST = "anomaly.json"
DEFAULT_BUNDLE = Path("benchmark/ml-model-bundle-final-20261212")


class ModelBundleError(ValueError):
    """An absent, incompatible, or damaged model bundle."""


def _write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def _joblib_hash(path: Path) -> str:
    return _digest(path)


def _assert_model_file(root: Path, manifest: dict, key: str) -> Path:
    record = manifest.get("artifacts", {}).get(key)
    if not isinstance(record, dict) or set(record) != {"file", "sha256"}:
        raise ModelBundleError(f"Manifest does not contain a valid artifact: {key}.")
    if not isinstance(record.get("file"), str) or not isinstance(record.get("sha256"), str):
        raise ModelBundleError(f"Manifest contains an invalid path or hash: {key}.")
    relative = Path(record["file"])
    if relative.is_absolute() or ".." in relative.parts:
        raise ModelBundleError(f"Invalid artifact path: {key}.")
    resolved_root = root.resolve()
    path = (root / relative).resolve()
    if resolved_root not in path.parents:
        raise ModelBundleError(f"Artifact {key} points outside the model bundle directory.")
    if not path.is_file():
        raise ModelBundleError(f"Model artifact is missing: {path}.")
    if _joblib_hash(path) != record["sha256"]:
        raise ModelBundleError(f"Model artifact SHA-256 mismatch: {path}.")
    return path


def _read_manifest(root: Path, name: str) -> dict:
    path = root / name
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ModelBundleError(f"Could not read manifest {path}: {exc}.") from None
    if (manifest.get("schema_version") != SCHEMA_VERSION or
            manifest.get("feature_version") != FEATURE_VERSION or
            manifest.get("representation_version") != REPRESENTATION_VERSION):
        raise ModelBundleError(f"Manifest {path} uses an incompatible feature or representation version.")
    if manifest.get("versions", {}).get("scikit_learn") != sklearn.__version__:
        raise ModelBundleError(
            f"Model requires scikit-learn {manifest.get('versions', {}).get('scikit_learn')}; "
            f"found {sklearn.__version__}."
        )
    recorded_python = manifest.get("versions", {}).get("python", "")
    if ".".join(recorded_python.split(".")[:2]) != ".".join(platform.python_version().split(".")[:2]):
        raise ModelBundleError(f"Model requires Python {recorded_python}; found {platform.python_version()}.")
    if manifest.get("versions", {}).get("numpy") != np.__version__:
        raise ModelBundleError(f"Model requires NumPy {manifest.get('versions', {}).get('numpy')}; found {np.__version__}.")
    return manifest


def _load_verified(root: Path, manifest: dict, key: str):
    path = _assert_model_file(root, manifest, key)
    try:
        return joblib.load(path)
    except Exception as exc:
        raise ModelBundleError(f"Could not safely load artifact {path}: {exc}.") from None


def load_bundle(root: Path = DEFAULT_BUNDLE, manifest_dir: Path | None = None) -> dict:
    """Verify hashes and feature/model contracts before loading any estimator."""
    root = Path(root)
    manifest_dir = Path(manifest_dir) if manifest_dir is not None else Path(__file__).parent / "model_manifests"
    for name in (CLUSTER_MANIFEST, ANOMALY_MANIFEST):
        try:
            tracked_bytes = (manifest_dir / name).read_bytes()
            bundle_bytes = (root / name).read_bytes()
        except OSError as exc:
            raise ModelBundleError(f"Model manifest {name} is missing: {exc}.") from None
        if tracked_bytes.replace(b'\r\n', b'\n') != bundle_bytes.replace(b'\r\n', b'\n'):
            raise ModelBundleError(f"Manifest {name} differs from the version recorded in the application.")
    cluster_manifest = _read_manifest(root, CLUSTER_MANIFEST)
    anomaly_manifest = _read_manifest(root, ANOMALY_MANIFEST)
    if (cluster_manifest.get("task") != "clustering" or
            anomaly_manifest.get("task") != "synthetic-anomaly-screening"):
        raise ModelBundleError("Model bundle contains a manifest for a different ML task.")
    cluster_pca = _load_verified(root, cluster_manifest, "pca")
    cluster_model = _load_verified(root, cluster_manifest, "estimator")
    anomaly_pca = _load_verified(root, anomaly_manifest, "pca")
    anomaly_model = _load_verified(root, anomaly_manifest, "estimator")
    if not isinstance(cluster_pca, PCA) or not isinstance(cluster_model, MiniBatchKMeans):
        raise ModelBundleError("Clustering artifacts have an unexpected model type.")
    if not isinstance(anomaly_pca, PCA) or not isinstance(anomaly_model, IsolationForest):
        raise ModelBundleError("Anomaly artifacts have an unexpected model type.")
    if (cluster_pca.n_features_in_ != 361 or cluster_pca.n_components_ != 32 or
            cluster_model.n_features_in_ != 32 or cluster_model.n_clusters != 8):
        raise ModelBundleError("Clustering model dimensions are invalid.")
    if (anomaly_pca.n_features_in_ != 361 or anomaly_pca.n_components_ != 32 or
            anomaly_model.n_features_in_ != 32):
        raise ModelBundleError("Anomaly model dimensions are invalid.")
    if (cluster_manifest.get("pca_fit_scope") != "clustering comparison sample only" or
            anomaly_manifest.get("pca_fit_scope") != "normal training roots only"):
        raise ModelBundleError("Manifest does not keep the PCA bases for the two tasks separate.")
    return {"root": root, "cluster_manifest": cluster_manifest,
            "anomaly_manifest": anomaly_manifest, "cluster_pca": cluster_pca,
            "cluster_model": cluster_model, "anomaly_pca": anomaly_pca,
            "anomaly_model": anomaly_model,
            "bundle_pair_sha256": hashlib.sha256((root / CLUSTER_MANIFEST).read_bytes() +
                                                  (root / ANOMALY_MANIFEST).read_bytes()).hexdigest()}


@lru_cache(maxsize=2)
def load_bundle_cached(root: str) -> dict:
    """Load immutable local estimators once per application process."""
    return load_bundle(Path(root))


def bundle_artifact_state_signature(root: Path) -> tuple:
    """Cheaply track model file identity, failing closed when it is unstable."""
    from time import time_ns

    from .ml_catalogue_search import path_state_signature

    root = Path(root).resolve()
    manifest_paths = (root / CLUSTER_MANIFEST, root / ANOMALY_MANIFEST)
    try:
        before = tuple(path.read_bytes() for path in manifest_paths)
        manifests = [json.loads(value.decode('utf-8')) for value in before]
        paths = list(manifest_paths)
        for manifest in manifests:
            artifacts = manifest.get('artifacts', {})
            for record in artifacts.values():
                relative = Path(record['file'])
                if relative.is_absolute() or '..' in relative.parts:
                    return ('unreadable', time_ns())
                target = (root / relative).resolve(strict=True)
                if root not in target.parents:
                    return ('unreadable', time_ns())
                paths.append(target)
        root_state = root.stat().st_mtime_ns
        signature = path_state_signature(paths)
        after = tuple(path.read_bytes() for path in manifest_paths)
        if (signature and signature[0] == 'unstable') or before != after or root.stat().st_mtime_ns != root_state:
            return ('unstable', time_ns())
        return (hashlib.sha256(b''.join(before)).hexdigest(), *signature)
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError):
        return ('unreadable', time_ns())


def predict_vectors(weighted_vectors: np.ndarray, bundle: dict) -> dict:
    """Run the application's single, shared vector-to-prediction code path."""
    vectors = np.asarray(weighted_vectors, dtype=np.float32)
    if vectors.ndim == 1:
        vectors = vectors[None, :]
    if vectors.ndim != 2 or vectors.shape[1] != FEATURE_DIMENSIONS or not np.isfinite(vectors).all():
        raise ValueError(f"Oczekiwano skończonych wektorów cechy {FEATURE_VERSION} (N × 684).")
    cluster_fourier = fourier_magnitude(vectors)
    cluster_embedding = bundle["cluster_pca"].transform(cluster_fourier)
    cluster_labels = bundle["cluster_model"].predict(cluster_embedding).astype(np.int16)
    anomaly_input = normalize_weighted(vectors)
    anomaly_fourier = fourier_magnitude(anomaly_input)
    anomaly_embedding = bundle["anomaly_pca"].transform(anomaly_fourier)
    anomaly_scores_value = anomaly_scores(bundle["anomaly_model"], "isolation_forest", anomaly_embedding)
    return {"cluster_labels": cluster_labels,
            "cluster_embedding": np.asarray(cluster_embedding, dtype=np.float32),
            "anomaly_scores": np.asarray(anomaly_scores_value, dtype=np.float64)}


def predict_items(items, bundle: dict) -> dict:
    vectors = np.stack([build_feature(item).vector for item in items])
    return predict_vectors(vectors, bundle)


def verify_representative_records(records, items: dict, bundle: dict) -> None:
    """Reject representative photometry that is stale or no longer fits its saved cluster."""
    for row in records:
        try:
            file_id = int(row["file_id"])
            cluster_id = int(row["cluster"])
            expected_digest = str(row["feature_digest"])
        except (KeyError, TypeError, ValueError):
            raise ModelBundleError("Representative record is missing its ID, cluster, or feature digest.") from None
        item = items.get(file_id)
        if item is None:
            raise ModelBundleError(f"Photometry for representative ID {file_id} is missing.")
        if build_feature(item).digest != expected_digest:
            raise ModelBundleError(f"Features for representative ID {file_id} are stale relative to the export.")
        predicted_cluster = int(predict_items([item], bundle)["cluster_labels"][0])
        if predicted_cluster != cluster_id:
            raise ModelBundleError(f"Representative ID {file_id} no longer belongs to saved cluster {cluster_id}.")


def _runtime_versions() -> dict:
    return {"python": platform.python_version(), "numpy": np.__version__,
            "scikit_learn": sklearn.__version__}


def package_models(cluster_sample: Path, anomaly_roots: Path, anomaly_protocol: Path,
                   anomaly_results: Path, cluster_raw_results: Path, output: Path,
                   manifest_dir: Path) -> dict:
    """Rebuild only the two selected estimators from frozen local study artifacts."""
    output, manifest_dir = Path(output), Path(manifest_dir)
    if output.exists() and any(output.iterdir()):
        raise FileExistsError(f"Katalog artefaktów nie jest pusty: {output}")
    output.mkdir(parents=True, exist_ok=True)
    cluster_dir, anomaly_dir = output / "clustering", output / "anomaly"
    cluster_dir.mkdir(exist_ok=True); anomaly_dir.mkdir(exist_ok=True)

    sample = np.load(cluster_sample, allow_pickle=False)
    raw_cluster = json.loads(Path(cluster_raw_results).read_text(encoding="utf-8"))
    cluster_vectors = np.asarray(sample["weighted"], dtype=np.float32)
    if len(cluster_vectors) != 12000 or not np.array_equal(sample["file_ids"], np.unique(sample["file_ids"])):
        raise ValueError("Nieoczekiwany, nieuporządkowany eksport próby grupowania 12 000.")
    cluster_fourier = fourier_magnitude(cluster_vectors)
    cluster_pca = PCA(n_components=32, svd_solver="randomized", random_state=20261212).fit(cluster_fourier)
    expected_projection = np.asarray(sample["fourier_pca32"], dtype=np.float32)
    reproduced_projection = cluster_pca.fit_transform(cluster_fourier).astype(np.float32)
    if not np.array_equal(reproduced_projection, expected_projection):
        raise ValueError("Odtworzona PCA grupowania nie zgadza się z zapisaną reprezentacją 12k.")
    cluster_model = MiniBatchKMeans(n_clusters=8, n_init=3, batch_size=1024, max_iter=200,
                                    random_state=20261212).fit(expected_projection)
    frozen_sample_labels = np.asarray(raw_cluster["minibatch"]["fourier_pca32"]["labels"], dtype=np.int32)
    cluster_sample_agreement = float(np.mean(cluster_model.labels_ == frozen_sample_labels))
    if cluster_sample_agreement != 1.0:
        raise ValueError(f"Model MiniBatchKMeans nie odtwarza etykiet badania 12k ({cluster_sample_agreement:.6f}).")
    cluster_pca_path = cluster_dir / "fourier-pca32.joblib"
    cluster_model_path = cluster_dir / "minibatch-kmeans.joblib"
    joblib.dump(cluster_pca, cluster_pca_path, compress=3)
    joblib.dump(cluster_model, cluster_model_path, compress=3)
    cluster_manifest = {
        "schema_version": SCHEMA_VERSION, "model_version": "minibatch-fourier-pca32-v1",
        "task": "clustering", "feature_version": FEATURE_VERSION,
        "representation_version": REPRESENTATION_VERSION, "dimensions": {"input":684,"fourier":361,"pca":32},
        "preprocessing": {"canonical_weighted_shape": True,"fourier": "RFFT magnitude over 36 C planes, orthonormal; gamma samples preserved", "pca_centering":"sklearn PCA mean_"},
        "configuration": {"algorithm":"MiniBatchKMeans","n_clusters":8,"n_init":3,"batch_size":1024,"max_iter":200,"random_state":20261212},
        "pca_fit_scope":"clustering comparison sample only", "sample_count":12000,
        "sample_sha256":_digest(cluster_sample), "sample_label_agreement":cluster_sample_agreement,
        "versions":_runtime_versions(),
        "artifacts": {"pca":{"file":"clustering/fourier-pca32.joblib","sha256":_digest(cluster_pca_path)},
                      "estimator":{"file":"clustering/minibatch-kmeans.joblib","sha256":_digest(cluster_model_path)}}
    }
    _write_json(output / CLUSTER_MANIFEST, cluster_manifest)

    protocol = json.loads(Path(anomaly_protocol).read_text(encoding="utf-8"))
    protocol_sha = Path(anomaly_protocol).with_name("protocol.sha256").read_text(encoding="ascii").strip()
    if _digest(anomaly_protocol) != protocol_sha or not protocol.get("no_parameter_selection_from_test"):
        raise ValueError("Protokół anomalii nie przechodzi weryfikacji zamrożonego SHA-256.")
    roots_path = Path(anomaly_roots)
    roots = np.load(roots_path, allow_pickle=False)
    train_positions = roots["train_positions"]
    # The frozen protocol has already applied the common normalization to both
    # clean and corrupted rows. Do not normalize its training rows a second time.
    train_weighted = np.asarray(roots["weighted"][train_positions], dtype=np.float32)
    tuning = np.load(roots_path.parent / "tune_data.npz", allow_pickle=False)
    test_data = np.load(roots_path.parent / "test_data.npz", allow_pickle=False)
    # Keep the frozen benchmark's transform batching: sklearn/BLAS float32
    # matrix multiplication can differ by a few ULP between batch shapes.
    all_weighted = np.concatenate((train_weighted, tuning["normal"], tuning["corrupted"],
                                   test_data["normal"], test_data["corrupted"]))
    all_fourier = fourier_magnitude(all_weighted)
    anomaly_pca = PCA(n_components=32, svd_solver="randomized", random_state=ANOMALY_SEED).fit(
        fourier_magnitude(train_weighted))
    all_anomaly_embeddings = anomaly_pca.transform(all_fourier)
    anomaly_train_embedding = all_anomaly_embeddings[:len(train_weighted)]
    anomaly_model = fit_detector("isolation_forest", anomaly_train_embedding, seed=ANOMALY_SEED)
    anomaly_pca_path = anomaly_dir / "fourier-pca32.joblib"
    anomaly_model_path = anomaly_dir / "isolation-forest.joblib"
    joblib.dump(anomaly_pca, anomaly_pca_path, compress=3)
    joblib.dump(anomaly_model, anomaly_model_path, compress=3)
    result = json.loads(Path(anomaly_results).read_text(encoding="utf-8"))
    stored = result["methods"]["fourier_pca32"]["isolation_forest"]
    expected_test_scores_path = Path(anomaly_results).parent / "fourier_pca32_isolation_forest_test_scores.npy"
    expected_test_scores = np.load(expected_test_scores_path, mmap_mode="r", allow_pickle=False)
    test_start = len(train_weighted) + 2 * len(tuning["normal"])
    test_scores = anomaly_scores(anomaly_model, "isolation_forest", all_anomaly_embeddings[test_start:])
    if not np.allclose(test_scores, expected_test_scores, rtol=2e-5, atol=2e-6):
        raise ValueError(f"Zapisany IF/PCA nie odtwarza punktacji testu zamrożonego badania; "
                         f"maksymalna różnica={np.max(np.abs(test_scores-expected_test_scores)):.6g}.")
    anomaly_manifest = {
        "schema_version": SCHEMA_VERSION, "model_version":"isolation-forest-fourier-pca32-v1",
        "task":"synthetic-anomaly-screening", "feature_version":FEATURE_VERSION,
        "representation_version":REPRESENTATION_VERSION, "dimensions":{"input":684,"fourier":361,"pca":32},
        "preprocessing":{"weights":"sqrt(analysis._angular_weights())","zero_weight_gamma":"zero; original value unrecoverable",
                         "intensity":"recover, per-row max-normalize, reapply weights","fourier":"RFFT magnitude over 36 C planes"},
        "configuration":{"detector":"IsolationForest","n_estimators":200,"contamination":"auto","n_jobs":1,
                         "random_state":ANOMALY_SEED,"fit_rows":len(train_weighted),"selected_tune_threshold":stored["threshold_tuned_only"]},
        "pca_fit_scope":"normal training roots only", "training_protocol_sha256":protocol_sha,
        "training_roots_sha256":_digest(roots_path),"test_replay_max_absolute_error":float(np.max(np.abs(test_scores-expected_test_scores))),
        "interpretation":"Scores are statistical unusualness. The threshold was selected on synthetic tune perturbations and is not a real-data error criterion.",
        "versions":_runtime_versions(),
        "artifacts":{"pca":{"file":"anomaly/fourier-pca32.joblib","sha256":_digest(anomaly_pca_path)},
                     "estimator":{"file":"anomaly/isolation-forest.joblib","sha256":_digest(anomaly_model_path)}}
    }
    _write_json(output / ANOMALY_MANIFEST, anomaly_manifest)
    manifest_dir.mkdir(parents=True, exist_ok=True)
    _write_json(manifest_dir / CLUSTER_MANIFEST, cluster_manifest)
    _write_json(manifest_dir / ANOMALY_MANIFEST, anomaly_manifest)
    # Copy manifests into the model directory as well; runtime loads these exact copies.
    for name in (CLUSTER_MANIFEST, ANOMALY_MANIFEST):
        (output / name).write_bytes((manifest_dir / name).read_bytes())
    return {"clustering":cluster_manifest,"anomaly":anomaly_manifest}


def _peak_rss_bytes() -> int | None:
    """Return the process resident-memory high-water mark, never the current RSS."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        class PROCESS_MEMORY_COUNTERS_EX(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
                        ("PrivateUsage", ctypes.c_size_t)]

        counters = PROCESS_MEMORY_COUNTERS_EX()
        counters.cb = ctypes.sizeof(counters)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        psapi = ctypes.WinDLL("psapi", use_last_error=True)
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE,
                                               ctypes.POINTER(PROCESS_MEMORY_COUNTERS_EX), wintypes.DWORD]
        psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
        if psapi.GetProcessMemoryInfo(kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
            return int(counters.PeakWorkingSetSize)
        return None
    try:
        import resource
        peak = int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        return peak if platform.system() == "Darwin" else peak * 1024
    except (ImportError, AttributeError, OSError, ValueError):
        return None


def score_export(catalogue: Path, bundle_root: Path, output: Path, *, batch_size=512,
                 reference_labels: Path | None = None) -> dict:
    """Score all verified export chunks in bounded batches with resumable checkpoints."""
    catalogue, output = Path(catalogue), Path(output)
    if not 1 <= batch_size <= 10000:
        raise ValueError("batch-size musi należeć do zakresu 1–10000.")
    model_bundle = load_bundle(bundle_root)
    export_manifest_path = catalogue / "manifest.json"
    export_manifest = json.loads(export_manifest_path.read_text(encoding="utf-8"))
    if (export_manifest.get("schema_version") != 2 or export_manifest.get("feature_version") != FEATURE_VERSION or
            export_manifest.get("dimensions") != FEATURE_DIMENSIONS or _digest(catalogue / "metadata.jsonl") != export_manifest.get("metadata_sha256")):
        raise ValueError("Manifest lub metadane eksportu katalogu są niezgodne.")
    count = int(export_manifest["exported_shapes"])
    source_sha = _digest(export_manifest_path)
    bundle_sha = hashlib.sha256(((bundle_root / CLUSTER_MANIFEST).read_bytes()) +
                                ((bundle_root / ANOMALY_MANIFEST).read_bytes())).hexdigest()
    output.mkdir(parents=True, exist_ok=True)
    paths = {"ids":output/"file_ids.npy","cluster_labels":output/"cluster_labels.npy",
             "anomaly_scores":output/"anomaly_scores.npy"}
    checkpoint_path = output / "checkpoint.json"
    if checkpoint_path.exists():
        checkpoint = json.loads(checkpoint_path.read_text(encoding="utf-8"))
        if (checkpoint.get("source_manifest_sha256") != source_sha or checkpoint.get("model_manifests_sha256") != bundle_sha or
                checkpoint.get("batch_size") != batch_size):
            raise ModelBundleError("Checkpoint does not match the export or model manifests.")
        completed = int(checkpoint["completed_rows"])
        if completed and not all(path.is_file() for path in paths.values()):
            raise ModelBundleError("Checkpoint exists, but result files are missing.")
    else:
        completed = 0
        checkpoint = {"schema_version":1,"source_manifest_sha256":source_sha,
                      "model_manifests_sha256":bundle_sha,"batch_size":batch_size,"completed_rows":0,"completed_chunks":[]}
    expected_rows = sum(int(chunk["rows"]) for chunk in export_manifest["chunks"])
    if expected_rows != count or completed > count:
        raise ValueError("Liczba rekordów eksportu lub checkpointu jest niezgodna.")
    arrays = {}
    for key, path in paths.items():
        if completed and path.is_file():
            arrays[key] = np.load(path, mmap_mode="r+", allow_pickle=False)
        else:
            dtype = {"ids":np.int64,"cluster_labels":np.int16,"anomaly_scores":np.float32}[key]
            arrays[key] = np.lib.format.open_memmap(path, mode="w+", dtype=dtype, shape=(count,))
    if any(len(value) != count for value in arrays.values()):
        raise ValueError("Wymiary plików wynikowych nie odpowiadają eksportowi.")
    rep_state = checkpoint.get("representatives", {})
    representative_distances = np.full(model_bundle["cluster_model"].n_clusters, np.inf, dtype=np.float64)
    representative_ids = np.full(model_bundle["cluster_model"].n_clusters, -1, dtype=np.int64)
    representative_digests = [None] * model_bundle["cluster_model"].n_clusters
    for cluster_key, value in rep_state.items():
        label = int(cluster_key)
        representative_distances[label] = float(value["center_distance"])
        representative_ids[label] = int(value["file_id"])
        representative_digests[label] = value.get("feature_digest")
    metadata_path = catalogue / "metadata.jsonl"
    start = time.perf_counter(); offset = 0; chunk_records = []
    with metadata_path.open(encoding="utf-8") as metadata:
        for chunk in export_manifest["chunks"]:
            name, rows = chunk["file"], int(chunk["rows"])
            vectors_path = catalogue / name
            if _digest(vectors_path) != chunk.get("sha256"):
                raise ValueError(f"Niezgodna suma pliku eksportu: {name}.")
            vectors = np.load(vectors_path, mmap_mode="r", allow_pickle=False)
            if vectors.shape != (rows, FEATURE_DIMENSIONS) or vectors.dtype != np.float32:
                raise ValueError(f"Nieprawidłowy kształt eksportu: {name}.")
            chunk_start, chunk_end = offset, offset + rows
            lines = [metadata.readline() for _ in range(rows)]
            if any(not line for line in lines):
                raise ValueError("Metadane eksportu kończą się przed danymi fotometrycznymi.")
            if chunk_end <= completed:
                missing_representatives = {int(fid):i for i,fid in enumerate(representative_ids)
                                           if fid >= 0 and not representative_digests[i]}
                if missing_representatives:
                    for line in lines:
                        row = json.loads(line)
                        representative_index = missing_representatives.get(int(row["file_id"]))
                        if representative_index is not None:
                            representative_digests[representative_index] = row.get("feature_digest")
                offset = chunk_end
                chunk_records.append({"file":name,"sha256":chunk["sha256"],"rows":rows})
                continue
            if chunk_start != completed:
                raise ModelBundleError("Checkpoint ends in the middle of an export batch.")
            metadata_rows = [json.loads(line) for line in lines]
            ids = np.asarray([row["file_id"] for row in metadata_rows], dtype=np.int64)
            for start_i in range(0, rows, batch_size):
                end_i = min(start_i + batch_size, rows)
                prediction = predict_vectors(vectors[start_i:end_i], model_bundle)
                lo, hi = chunk_start + start_i, chunk_start + end_i
                arrays["ids"][lo:hi] = ids[start_i:end_i]
                arrays["cluster_labels"][lo:hi] = prediction["cluster_labels"]
                arrays["anomaly_scores"][lo:hi] = prediction["anomaly_scores"]
                centers = np.asarray(model_bundle["cluster_model"].cluster_centers_, dtype=np.float64)
                embeddings = prediction["cluster_embedding"].astype(np.float64)
                batch_labels = prediction["cluster_labels"]
                batch_ids = ids[start_i:end_i]
                for label in np.unique(batch_labels):
                    selected = np.flatnonzero(batch_labels == label)
                    distances = np.linalg.norm(embeddings[selected] - centers[int(label)], axis=1)
                    best = int(selected[int(np.argmin(distances))])
                    if distances.min() < representative_distances[int(label)]:
                        representative_distances[int(label)] = distances.min()
                        representative_ids[int(label)] = batch_ids[best]
                        representative_digests[int(label)] = metadata_rows[start_i + best].get("feature_digest")
            for value in arrays.values():
                value.flush()
            completed = chunk_end; offset = chunk_end
            chunk_records.append({"file":name,"sha256":chunk["sha256"],"rows":rows})
            checkpoint["completed_rows"] = completed
            checkpoint["completed_chunks"] = chunk_records.copy()
            checkpoint["representatives"] = {str(i): {"file_id":int(fid),"center_distance":float(distance),
                                                       "feature_digest":representative_digests[i]}
                                             for i,(fid,distance) in enumerate(zip(representative_ids,representative_distances)) if fid >= 0}
            _write_json(checkpoint_path, checkpoint)
    if offset != count or completed != count:
        raise ValueError("Scoring nie objął pełnego eksportu.")
    scores = np.asarray(arrays["anomaly_scores"], dtype=np.float64)
    labels = np.asarray(arrays["cluster_labels"], dtype=np.int64)
    reference_agreement = None
    if reference_labels is not None:
        frozen = np.load(reference_labels, allow_pickle=False)
        if not np.array_equal(frozen["file_ids"], arrays["ids"]):
            raise ValueError("Zamrożone etykiety grupowania mają inną kolejność ID eksportu.")
        reference_agreement = float(np.mean(frozen["labels"] == labels))
    report = {"scope":"full deduplicated export; statistical score, not a photometric error verdict",
              "shapes":count,"batch_size":batch_size,"build_seconds":time.perf_counter()-start,
              "peak_rss_bytes":_peak_rss_bytes(),
              "peak_memory_measure":"process peak resident working set (Windows PeakWorkingSetSize; POSIX getrusage.ru_maxrss)",
              "source_manifest_sha256":source_sha,
              "model_manifests_sha256":bundle_sha,
              "cluster_counts":{str(int(k)):int(v) for k,v in zip(*np.unique(labels,return_counts=True))},
              "agreement_with_existing_full_catalogue_labels":reference_agreement,
              "anomaly_score_quantiles":{str(q):float(np.quantile(scores,q)) for q in (0,.5,.9,.95,.99,1)},
              "above_synthetic_tune_threshold":int(np.sum(scores >= model_bundle["anomaly_manifest"]["configuration"]["selected_tune_threshold"])),
              "synthetic_threshold_is_real_error_threshold":False,
              "checkpoint_sha256":_digest(checkpoint_path),
              "output_sha256":{key:_digest(path) for key,path in paths.items()}}
    _write_json(output/"report.json",report)
    representatives = [{"cluster":int(i),"file_id":int(fid),"center_distance":float(distance),
                        "feature_digest":representative_digests[i]}
                       for i,(fid,distance) in enumerate(zip(representative_ids,representative_distances)) if fid >= 0]
    _write_json(output/"representatives.json",{"source_manifest_sha256":source_sha,"models_sha256":bundle_sha,
                                                "representatives":representatives})
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    package = sub.add_parser("package")
    for name in ("cluster-sample","anomaly-roots","anomaly-protocol","anomaly-results","cluster-results","output","manifest-dir"):
        package.add_argument("--"+name,type=Path,required=True)
    score = sub.add_parser("score-export")
    score.add_argument("--catalogue",type=Path,required=True);score.add_argument("--bundle",type=Path,default=DEFAULT_BUNDLE)
    score.add_argument("--output",type=Path,required=True);score.add_argument("--batch-size",type=int,default=512)
    score.add_argument("--reference-labels",type=Path)
    args = parser.parse_args()
    if args.command == "package":
        result=package_models(args.cluster_sample,args.anomaly_roots,args.anomaly_protocol,args.anomaly_results,
                              args.cluster_results,args.output,args.manifest_dir)
        print(json.dumps({"clustering":result["clustering"]["artifacts"],"anomaly":result["anomaly"]["artifacts"]},indent=2))
    else:
        print(json.dumps(score_export(args.catalogue,args.bundle,args.output,batch_size=args.batch_size,
                                      reference_labels=args.reference_labels),indent=2))


if __name__ == "__main__":
    main()
