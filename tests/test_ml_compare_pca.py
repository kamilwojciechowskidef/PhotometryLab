import numpy as np
import pytest

from photolab.ml_compare_pca import compare_models
from photolab.ml_pipeline import fit_index


def test_dimension_comparison_uses_same_non_test_corpus():
    rng = np.random.default_rng(16)
    vectors = rng.random((30, 684), dtype=np.float32)
    ids = np.arange(30)
    labels = np.asarray(["train"] * 20 + ["validation"] * 5 + ["test"] * 5)
    digests = [str(i) for i in ids]
    low = fit_index(ids, digests, vectors, components=2, split_labels=labels)
    high = fit_index(ids, digests, vectors, components=5, split_labels=labels)
    summaries, per_query = compare_models({2: low, 5: high}, query_count=3,
                                          top_k=2, candidate_sizes=(3, 10))
    assert len(summaries) == 2
    assert len(per_query) == 12
    assert {row["query_file_id"] for row in per_query} == {20, 22, 24}
    assert all(0 <= row["recall_at_k"] <= 1 for row in per_query)
    changed = dict(high)
    changed["test_ids"] = np.asarray([99])
    with pytest.raises(ValueError, match="same frozen"):
        compare_models({2: low, 5: changed}, query_count=3, top_k=2, candidate_sizes=(3, 10))
