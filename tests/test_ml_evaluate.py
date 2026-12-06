import numpy as np
import pytest

from photolab.ml_evaluate import ranking_metrics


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
