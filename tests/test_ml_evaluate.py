import numpy as np
import pytest

from photolab.ml_evaluate import exclude_review_groups, filter_affected_queries, ranking_metrics, rotation_pca_distances
from photolab.ml_test_sample import _scores
from photolab.ml_fourier_pca import fourier_magnitude


def test_ranking_metrics_reward_relevant_first_and_handle_no_relevant_items():
    ratings = [0, 3, 2, 1]
    best = ranking_metrics(ratings, np.array([1, 2, 3, 0]), 2)
    worst = ranking_metrics(ratings, np.array([0, 3, 2, 1]), 2)
    assert best["precision@2"] == 1
    assert best["ndcg@2"] == pytest.approx(1)
    assert worst["precision@2"] == 0
    assert worst["ndcg@2"] < best["ndcg@2"]
    assert ranking_metrics([0, 0], np.array([0, 1]), 1)["ndcg@1"] == 0


def test_ranking_metrics_reject_invalid_order():
    with pytest.raises(ValueError):
        ranking_metrics([0, 3], np.array([0, 0]), 2)


def test_excludes_affected_whole_query_pools():
    pairs = [dict(query_file_id="1", candidate_file_id="5"),
             dict(query_file_id="1", candidate_file_id="6"),
             dict(query_file_id="2", candidate_file_id="7")]
    report = {"near_shape_pairs": [{"right_file_id": 5}], "identity_or_product_overlaps": []}
    kept, queries, ids = filter_affected_queries(pairs, report)
    assert kept == [pairs[2]]
    assert queries == ["1"] and ids == [5]
    with pytest.raises(ValueError, match="No independent"):
        filter_affected_queries(pairs, {"near_shape_pairs": [{"right_file_id": 5}, {"right_file_id": 7}],
                                        "identity_or_product_overlaps": []})


def test_rotation_consistency_of_rmse_cosine_fourier_and_pca():
    class IdentityPCA:
        def transform(self, values):
            return values
    rng = np.random.default_rng(42)
    source = rng.random((36, 19), dtype=np.float32)
    rotated = np.roll(source, 7, axis=0).ravel()
    query = source.ravel()
    rmse, cosine = _scores(query, [(1, "rotated", rotated, None, None)])
    assert rmse[0] == pytest.approx(0, abs=1e-10)
    assert cosine[0] == pytest.approx(1, abs=1e-12)
    assert rotation_pca_distances(query, [rotated], IdentityPCA())[0] == pytest.approx(0, abs=1e-7)
    np.testing.assert_allclose(fourier_magnitude(query), fourier_magnitude(rotated), rtol=0, atol=1e-6)


def test_training_excludes_rotated_reviewed_shapes():
    rng = np.random.default_rng(7)
    reviewed = rng.random((36, 19), dtype=np.float32)
    other = rng.random((36, 19), dtype=np.float32)
    training = np.stack([np.roll(reviewed, 5, axis=0).ravel(), other.ravel()])
    result = exclude_review_groups(training, reviewed.reshape(1, -1))
    assert result.shape == (1, 684)
    np.testing.assert_array_equal(result[0], other.ravel())
