import json
import csv

import numpy as np
import pytest

from photolab.demo import make_ies
from photolab.features import build_feature
from photolab.ml_pipeline import HybridIndex, fit_index, load_index, save_index
from photolab.parsers import load_photometry
from photolab.ml_train import review_exclusions
from photolab.ml_groups import shape_groups
from photolab.ml_test_sample import _scores


def _sample():
    kinds = ("narrow", "narrow_similar", "wide", "batwing", "oval", "asymmetric")
    items = [load_photometry(f"{kind}.ies", make_ies(kind, kind)) for kind in kinds]
    features = [build_feature(item) for item in items]
    return items, np.arange(1, len(items) + 1), features


def test_offline_artifact_roundtrip_and_self_exclusion(tmp_path):
    items, ids, features = _sample()
    arrays = fit_index(ids, [f.digest for f in features],
                       np.stack([f.vector for f in features]), components=2)
    output = tmp_path / "model"
    save_index(output, arrays, source="synthetic test")
    metadata, loaded = load_index(output)
    assert metadata["feature_version"]
    assert metadata["training_size"] == 4
    assert metadata["validation_size"] == 2
    np.testing.assert_allclose(loaded["embedding"], arrays["embedding"])
    results = HybridIndex(loaded).search(items[0], candidates=6, limit=3)
    assert len(results) == 3
    assert all(row["file_id"] != 1 for row in results)
    assert all(row["rmse"] >= 0 for row in results)


def test_artifact_refuses_wrong_feature_version(tmp_path):
    _, ids, features = _sample()
    arrays = fit_index(ids, [f.digest for f in features],
                       np.stack([f.vector for f in features]), components=2)
    output = tmp_path / "model"
    save_index(output, arrays, source="synthetic test")
    path = output / "metadata.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["feature_version"] = "wrong"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="feature contract"):
        load_index(output)


def test_legacy_compatibility_requires_exact_code_and_artifact_files(tmp_path, monkeypatch):
    import photolab.ml_pipeline as pipeline
    _, ids, features = _sample()
    arrays = fit_index(ids, [f.digest for f in features],
                       np.stack([f.vector for f in features]), components=2)
    output = tmp_path / 'model'
    save_index(output, arrays, source='synthetic')
    metadata_file = output / 'metadata.json'
    metadata = json.loads(metadata_file.read_text(encoding='utf-8'))
    legacy = {'analysis.py': 'old', 'features.py': 'unchanged'}
    metadata['contract_hashes'] = legacy
    metadata_file.write_text(json.dumps(metadata), encoding='utf-8')
    attestation = {'id': 'test-attestation', 'legacy_contract': legacy,
                   'current_contract': pipeline._contract_hashes(),
                   'metadata_sha256': pipeline._file_sha256(metadata_file),
                   'index_sha256': pipeline._file_sha256(output / 'index.npz')}
    monkeypatch.setattr(pipeline, 'COMPATIBILITY_ATTESTATIONS', (attestation,))
    with pytest.warns(RuntimeWarning, match='test-attestation'):
        _, loaded = load_index(output)
    np.testing.assert_array_equal(loaded['vectors'], arrays['vectors'])
    with (output / 'index.npz').open('ab') as handle:
        handle.write(b'tampered')
    with pytest.raises(ValueError, match='feature contract'):
        load_index(output)
    attestation['index_sha256'] = pipeline._file_sha256(output / 'index.npz')
    monkeypatch.setattr(pipeline, '_contract_hashes', lambda: {'analysis.py': 'new unknown'})
    with pytest.raises(ValueError, match='feature contract'):
        load_index(output)


def test_training_excludes_all_review_query_and_candidate_shapes(tmp_path):
    path = tmp_path / "pairs.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=("query_file_id", "candidate_file_id",
                                                    "query_feature_digest", "candidate_feature_digest"))
        writer.writeheader()
        writer.writerow({"query_file_id": "1", "candidate_file_id": "2",
                         "query_feature_digest": "query-shape", "candidate_feature_digest": "candidate-shape"})
    assert review_exclusions([path]) == {"query-shape", "candidate-shape"}
    with pytest.raises(FileNotFoundError):
        review_exclusions([tmp_path / "missing.csv"])


def test_group_split_keeps_near_duplicates_and_product_variants_together():
    _, ids, features = _sample()
    vectors = np.stack([feature.vector for feature in features])
    vectors[1] = vectors[0] + np.float32(1e-7)
    keys = [("Maker", "A"), (None, None), ("Maker", "B"),
            ("Maker", "B"), (None, None), (None, None)]
    groups = shape_groups(vectors, keys)
    assert groups[0] == groups[1]
    assert groups[2] == groups[3]
    arrays = fit_index(ids, [f.digest for f in features], vectors,
                       components=2, split_groups=groups)
    train = set(arrays["training_ids"])
    assert (1 in train) == (2 in train)
    assert (3 in train) == (4 in train)
    assert str(arrays["split_method"]) == "group_shuffle"


def test_near_identical_shapes_keep_nonzero_distance_and_bounded_cosine():
    query = np.zeros(684, dtype=np.float32)
    query[19] = 1.0
    candidate = query.copy()
    candidate[20] = 1e-5
    rmse, cosine = _scores(query, [(2, "different", candidate, None, None)])
    assert float(rmse[0]) == pytest.approx(1e-5, rel=1e-5)
    assert -1 <= float(cosine[0]) <= 1


def test_validation_vectors_do_not_affect_fitted_pca():
    rng = np.random.default_rng(17)
    vectors = rng.random((12, 684), dtype=np.float32)
    ids = np.arange(12)
    groups = np.arange(12)
    digests = [f"digest-{i}" for i in ids]
    first = fit_index(ids, digests, vectors, components=3, split_groups=groups)
    changed = vectors.copy()
    changed[np.isin(ids, first["validation_ids"])] *= 100
    second = fit_index(ids, digests, changed, components=3, split_groups=groups)
    np.testing.assert_array_equal(first["training_ids"], second["training_ids"])
    np.testing.assert_array_equal(first["validation_ids"], second["validation_ids"])
    np.testing.assert_allclose(first["mean"], second["mean"], rtol=0, atol=0)
    np.testing.assert_allclose(first["components"], second["components"], rtol=0, atol=0)
    assert second["validation_reconstruction_rmse"] > first["validation_reconstruction_rmse"]


def test_explicit_test_vectors_do_not_affect_fitted_pca_or_validation_error():
    rng = np.random.default_rng(42)
    vectors = rng.random((12, 684), dtype=np.float32)
    ids = np.arange(12)
    labels = np.asarray(["train"] * 8 + ["validation"] * 2 + ["test"] * 2)
    digests = [f"digest-{i}" for i in ids]
    first = fit_index(ids, digests, vectors, components=3, split_labels=labels)
    changed = vectors.copy()
    changed[10:] *= 100
    second = fit_index(ids, digests, changed, components=3, split_labels=labels)
    np.testing.assert_array_equal(first["test_ids"], [10, 11])
    np.testing.assert_allclose(first["mean"], second["mean"], rtol=0, atol=0)
    np.testing.assert_allclose(first["components"], second["components"], rtol=0, atol=0)
    assert first["validation_reconstruction_rmse"] == second["validation_reconstruction_rmse"]


def test_hybrid_search_fills_limit_after_excluding_query_itself():
    items, ids, features = _sample()
    arrays = fit_index(ids, [f.digest for f in features],
                       np.stack([f.vector for f in features]), components=2)
    results = HybridIndex(arrays).search(items[0], candidates=3, limit=3)
    assert len(results) == 3
    assert all(row["file_id"] != ids[0] for row in results)
    assert [row["rmse"] for row in results] == sorted(row["rmse"] for row in results)
