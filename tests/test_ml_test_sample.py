import numpy as np
import pytest

from photolab.ml_test_sample import _scores, _write_csv


def test_scores_align_c_rotation_and_separate_scale_from_shape():
    query = np.zeros((36, 19), dtype=np.float32)
    query[0, 5] = 0.4
    query[1, 8] = 0.8
    rotated = np.roll(query, 7, axis=0).reshape(-1)
    changed = (2 * np.roll(query, 7, axis=0)).reshape(-1)
    rows = [(1, "a", rotated, "sha1", "IES"),
            (2, "b", changed, "sha2", "IES")]
    rmse, cosine = _scores(query.reshape(-1), rows)
    assert float(rmse[0]) == pytest.approx(0, abs=1e-3)
    assert float(cosine[0]) == pytest.approx(1, abs=1e-6)
    assert rmse[1] > rmse[0]
    assert float(cosine[1]) == pytest.approx(1, abs=1e-6)


def test_scores_match_direct_rotation_search_for_nontrivial_shape():
    rng = np.random.default_rng(17)
    query = rng.random((36, 19), dtype=np.float32)
    candidate = np.roll(query, 11, axis=0).copy()
    candidate[4, 7] += np.float32(0.03)
    rows = [(9, "different", candidate.reshape(-1), "sha", "IES")]
    rmse, cosine = _scores(query.reshape(-1), rows)
    direct = min(float(np.linalg.norm(np.roll(query, shift, axis=0).astype(np.float64)
                                      - candidate.astype(np.float64))) for shift in range(36))
    assert float(rmse[0]) == pytest.approx(direct, rel=2e-4, abs=1e-6)
    assert 0 < float(cosine[0]) <= 1


def test_holdout_export_refuses_to_replace_existing_sample(tmp_path):
    path = tmp_path / "sample.csv"
    _write_csv(path, [{"file_id": 1}])
    before = path.read_bytes()
    with pytest.raises(FileExistsError):
        _write_csv(path, [{"file_id": 2}])
    assert path.read_bytes() == before
