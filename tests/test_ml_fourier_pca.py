import json

import numpy as np
import pytest

from photolab.ml_fourier_pca import (FOURIER_DIMENSIONS, compare_fourier,
                                    fit_fourier_pca, fourier_magnitude, run_experiment)
from photolab.ml_pipeline import fit_index, save_index
from photolab.ml_test_sample import _scores


def _base():
    rng = np.random.default_rng(42)
    vectors = rng.random((12, 684), dtype=np.float32)
    ids = np.arange(12)
    labels = np.asarray(["train"] * 8 + ["validation"] * 2 + ["test"] * 2)
    return fit_index(ids, [str(i) for i in ids], vectors, components=2, split_labels=labels)


def test_fourier_magnitude_is_rotation_invariant_and_dimensioned():
    rng = np.random.default_rng(7)
    vector = rng.random((36, 19), dtype=np.float32)
    first = fourier_magnitude(vector.ravel())
    second = fourier_magnitude(np.roll(vector, 11, axis=0).ravel())
    assert first.shape == (FOURIER_DIMENSIONS,)
    np.testing.assert_allclose(first, second, rtol=0, atol=1e-6)
    with pytest.raises(ValueError):
        fourier_magnitude(np.zeros(683))


def test_fourier_magnitude_can_identify_mirror_images_that_are_not_rotations():
    rng = np.random.default_rng(17)
    base = rng.random((36, 19), dtype=np.float32)
    mirrored = base[::-1].copy()
    np.testing.assert_allclose(fourier_magnitude(base.ravel()),
                               fourier_magnitude(mirrored.ravel()), rtol=0, atol=1e-6)
    rmse, _ = _scores(base.ravel(), [(2, "mirror", mirrored.ravel(), None, None)])
    assert float(rmse[0]) > 0.1


def test_fourier_pca_fit_ignores_validation_and_test_vectors():
    base = _base()
    first = fit_fourier_pca(base, 2)
    changed = dict(base)
    changed["vectors"] = base["vectors"].copy()
    changed["vectors"][8:] *= 100
    second = fit_fourier_pca(changed, 2)
    np.testing.assert_array_equal(first["mean"], second["mean"])
    np.testing.assert_array_equal(first["components"], second["components"])
    assert second["validation_reconstruction_rmse"] > first["validation_reconstruction_rmse"]


def test_fourier_comparison_accepts_same_product_policy_and_checks_digests():
    base = _base()
    model = fit_fourier_pca(base, 2)
    metadata = [dict(file_id=i, feature_digest=str(i), manufacturer="m",
                     catalogue_number="shared" if i in (0, 8) else str(i))
                for i in range(12)]
    summary, queries = compare_fourier(base, {2: model}, query_count=1, top_k=2,
                                       candidate_sizes=(3,), candidate_metadata=metadata)
    assert len(summary) == len(queries) == 1
    assert queries[0]["retrieved_candidates"] == 3
    assert queries[0]["reranked_recall_top_k"] == queries[0]["recall_top_k"]
    assert queries[0]["rerank_seconds"] >= 0
    assert summary[0]["embedding_corpus_bytes"] == 10 * 2 * 4
    metadata[0]["feature_digest"] = "wrong"
    with pytest.raises(ValueError, match="digest mismatch"):
        compare_fourier(base, {2: model}, query_count=1, top_k=2,
                        candidate_sizes=(3,), candidate_metadata=metadata)


def test_fourier_experiment_writes_versioned_nonpickle_artifacts(tmp_path):
    base = _base()
    source = tmp_path / "source"
    save_index(source, base, source="synthetic test")
    result = run_experiment(source, tmp_path / "fourier", dimensions=(2, 3),
                            query_count=2, top_k=2, candidate_sizes=(3, 5))
    assert result["representation_version"].startswith("fourier-magnitude")
    assert result["test_size_not_evaluated"] == 2
    assert len(result["source_index_sha256"]) == 64
    assert set(result["model_sha256"]) == {"2", "3"}
    assert len(result["summary"]) == 2
    with np.load(tmp_path / "fourier" / "pca-2.npz", allow_pickle=False) as data:
        assert data["components"].shape == (2, FOURIER_DIMENSIONS)
    assert json.loads((tmp_path / "fourier" / "run.json").read_text())["query_count"] == 2
    with pytest.raises(FileExistsError):
        run_experiment(source, tmp_path / "fourier", dimensions=(2,),
                       query_count=2, top_k=2, candidate_sizes=(3,))
