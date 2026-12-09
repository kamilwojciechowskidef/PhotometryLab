"""Offline PCA index and online hybrid shape search on a bounded catalogue sample.

Artifacts contain numeric arrays and JSON only; no pickle or executable payloads.
"""

from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path
import warnings

import numpy as np
import sklearn
from sklearn.decomposition import PCA
from sklearn.neighbors import NearestNeighbors
from sklearn.model_selection import GroupShuffleSplit

from .features import FEATURE_DIMENSIONS, FEATURE_VERSION, build_feature
from .ml_test_sample import _scores
from .models import Photometry


ARTIFACT_VERSION = 1

# One reviewed legacy artifact, not a blanket exemption for shape-v2.  These
# fingerprints bind both code revisions and both immutable artifact files.
COMPATIBILITY_ATTESTATIONS = ({
    "id": "pca16-rotation-integration-20261209-v1",
    "legacy_contract": {
        "analysis.py": "d0efbf7fd6fadf523a2f9bbe9addbac18246dbd44d1779d893876ab878d08319",
        "features.py": "abbbc2961dd77e28a05d9a4d38da2716496dca03ffee7a8a45c20ffe1ebecc9a",
    },
    "current_contract": {
        "analysis.py": "847c413e45b9ff1765acb880bb26427b7a3918d741a4dc9a1336c3b3e3211483",
        "features.py": "abbbc2961dd77e28a05d9a4d38da2716496dca03ffee7a8a45c20ffe1ebecc9a",
    },
    "metadata_sha256": "874356e28f0c4c9189d3a0080f44c7d5a56fe25263c6f52f983a274cc6ea933b",
    "index_sha256": "c4e98f9018239d007ae97ec251d1f020b25e082337ad47ee8ada8888578c9a2e",
},)


def _file_sha256(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _compatibility_attestation(directory: Path, saved_contract, current_contract):
    for entry in COMPATIBILITY_ATTESTATIONS:
        if (saved_contract == entry["legacy_contract"] and
                current_contract == entry["current_contract"] and
                _file_sha256(directory / "metadata.json") == entry["metadata_sha256"] and
                _file_sha256(directory / "index.npz") == entry["index_sha256"]):
            return entry["id"]
    return None


def _contract_hashes():
    root = Path(__file__).parent
    return {name: sha256((root / name).read_text(encoding="utf-8").replace("\r\n", "\n").encode("utf-8")).hexdigest()
            for name in ("analysis.py", "features.py")}


def fit_index(file_ids: np.ndarray, digests: list[str], vectors: np.ndarray,
              *, components: int = 32, seed: int = 42, train_fraction: float = 0.8,
              split_groups: np.ndarray | None = None,
              split_labels: np.ndarray | None = None):
    """Fit PCA once and embed one representative per unique shape digest."""
    x = np.asarray(vectors, dtype=np.float32)
    ids = np.asarray(file_ids, dtype=np.int64)
    if x.ndim != 2 or x.shape[1] != FEATURE_DIMENSIONS or len(x) != len(ids):
        raise ValueError("Invalid feature matrix")
    if len(set(digests)) != len(digests) or len(digests) != len(ids):
        raise ValueError("Shape digests must be unique")
    if not np.isfinite(x).all() or not (1 <= components < len(x)) or not 0 < train_fraction < 1:
        raise ValueError("Invalid vectors or PCA component count")
    if split_labels is not None:
        if split_groups is not None:
            raise ValueError("Provide split labels or groups, not both")
        labels = np.asarray(split_labels)
        if labels.shape != (len(x),) or set(labels.tolist()) != {"train", "validation", "test"}:
            raise ValueError("Explicit split requires train, validation and test labels")
        training = np.flatnonzero(labels == "train")
        validation = np.flatnonzero(labels == "validation")
        test = np.flatnonzero(labels == "test")
        permutation = np.concatenate((training, validation, test))
        training_count = len(training)
        validation_count = len(validation)
    elif split_groups is None:
        permutation = np.random.default_rng(seed).permutation(len(x))
        training_count = int(len(x) * train_fraction)
    else:
        groups = np.asarray(split_groups)
        if groups.shape != (len(x),):
            raise ValueError("Split groups must match sample size")
        training, validation = next(GroupShuffleSplit(n_splits=1, train_size=train_fraction,
                                                        random_state=seed).split(x, groups=groups))
        permutation = np.concatenate((training, validation))
        training_count = len(training)
    if split_labels is None:
        validation_count = len(x) - training_count
        test = np.empty(0, dtype=np.int64)
    if training_count <= components or training_count == len(x):
        raise ValueError("Training split is too small")
    model = PCA(n_components=components, svd_solver="randomized", random_state=seed)
    model.fit(x[permutation[:training_count]])
    embedding = model.transform(x).astype(np.float32)
    validation = x[permutation[training_count:training_count + validation_count]]
    reconstruction = model.inverse_transform(model.transform(validation))
    validation_rmse = float(np.sqrt(np.mean((validation - reconstruction) ** 2)))
    return {
        "file_ids": ids, "digests": np.asarray(digests, dtype="U64"), "vectors": x,
        "mean": model.mean_.astype(np.float32),
        "components": model.components_.astype(np.float32),
        "embedding": embedding,
        "explained_variance_ratio": model.explained_variance_ratio_.astype(np.float32),
        "training_ids": ids[permutation[:training_count]],
        "validation_ids": ids[permutation[training_count:training_count + validation_count]],
        "test_ids": ids[test],
        "validation_reconstruction_rmse": np.asarray(validation_rmse, dtype=np.float32),
        "split_method": np.asarray("explicit_group" if split_labels is not None else
                                   "group_shuffle" if split_groups is not None else "record_shuffle"),
    }


def save_index(directory: Path, arrays: dict, *, source: str, seed: int = 42) -> None:
    if directory.exists():
        raise FileExistsError(f"Artifact directory exists: {directory}")
    directory.mkdir(parents=True)
    np.savez_compressed(directory / "index.npz", **arrays)
    metadata = {
        "artifact_version": ARTIFACT_VERSION, "feature_version": FEATURE_VERSION,
        "dimensions": FEATURE_DIMENSIONS, "source": source, "seed": seed,
        "sample_size": len(arrays["file_ids"]),
        "training_size": len(arrays["training_ids"]),
        "validation_size": len(arrays["validation_ids"]),
        "test_size": len(arrays.get("test_ids", [])),
        "validation_reconstruction_rmse": float(arrays["validation_reconstruction_rmse"]),
        "pca_components": len(arrays["components"]),
        "normalization": "per-file maximum on lower hemisphere; solid-angle weighted",
        "orientation": "canonical C rotation, 10-degree steps",
        "distance": "euclidean PCA for retrieval; weighted RMSE for reranking",
        "numpy_version": np.__version__, "sklearn_version": sklearn.__version__,
        "contract_hashes": _contract_hashes(),
        "sample_digest_sha256": sha256("\n".join(arrays["digests"]).encode("ascii")).hexdigest(),
        "split_method": str(arrays.get("split_method", "record_shuffle")),
    }
    (directory / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")


def load_index(directory: Path):
    metadata = json.loads((directory / "metadata.json").read_text(encoding="utf-8"))
    if (metadata.get("artifact_version") != ARTIFACT_VERSION or
            metadata.get("feature_version") != FEATURE_VERSION or
            metadata.get("dimensions") != FEATURE_DIMENSIONS):
        raise ValueError("Artifact does not match the current feature contract")
    current_contract = _contract_hashes()
    if metadata.get("contract_hashes") != current_contract:
        attestation = _compatibility_attestation(directory, metadata.get("contract_hashes"), current_contract)
        if attestation is None:
            raise ValueError("Artifact does not match the current feature contract")
        warnings.warn(f"Loading legacy artifact under compatibility attestation {attestation}; "
                      "see docs/ML_TECHNICAL_AUDIT_20261209.md.", RuntimeWarning, stacklevel=2)
    with np.load(directory / "index.npz", allow_pickle=False) as data:
        arrays = {key: data[key] for key in data.files}
    n = metadata["sample_size"]
    d = metadata["pca_components"]
    if (arrays["vectors"].shape != (n, FEATURE_DIMENSIONS) or
            arrays["embedding"].shape != (n, d) or
            arrays["components"].shape != (d, FEATURE_DIMENSIONS) or
            arrays["mean"].shape != (FEATURE_DIMENSIONS,) or
            arrays["file_ids"].shape != (n,) or not np.isfinite(arrays["embedding"]).all()):
        raise ValueError("Artifact arrays have inconsistent dimensions")
    return metadata, arrays


class HybridIndex:
    """Load once, query repeatedly without refitting PCA or the neighbour index."""

    def __init__(self, arrays: dict):
        self.arrays = arrays
        self.nn = NearestNeighbors(metric="euclidean").fit(arrays["embedding"])

    def search(self, item: Photometry, *, candidates: int = 100,
               limit: int = 10) -> list[dict[str, float | int]]:
        """PCA neighbours followed by rotation-aligned weighted RMSE."""
        arrays = self.arrays
        if not 1 <= limit <= candidates <= len(arrays["file_ids"]):
            raise ValueError("Invalid candidate or result limit")
        feature = build_feature(item)
        query = feature.vector.astype(np.float32)
        embedded = (query - arrays["mean"]) @ arrays["components"].T
        contains_query = bool(np.any(arrays["digests"] == feature.digest))
        pool_size = min(len(arrays["file_ids"]), candidates + int(contains_query))
        distances, positions = self.nn.kneighbors(embedded.reshape(1, -1), n_neighbors=pool_size)
        rows = [(int(arrays["file_ids"][pos]), str(arrays["digests"][pos]),
                 arrays["vectors"][pos], None, None) for pos in positions[0]]
        rmse, cosine = _scores(query, rows)
        ranked = sorted(range(len(rows)), key=lambda i: (float(rmse[i]), -float(cosine[i]), rows[i][0]))
        return [{"file_id": rows[i][0], "pca_distance": float(distances[0, i]),
                 "rmse": float(rmse[i]), "cosine": float(cosine[i])}
                for i in ranked if rows[i][1] != feature.digest][:limit]
