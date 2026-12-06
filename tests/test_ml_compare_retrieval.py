import numpy as np
import pytest

from photolab.ml_compare_retrieval import _lsh_order, compare_retrieval
from photolab.ml_pipeline import fit_index


def test_retrieval_comparison_uses_same_corpus_and_excludes_test():
    rng = np.random.default_rng(16)
    vectors = rng.random((30, 684), dtype=np.float32)
    ids = np.arange(30)
    labels = np.asarray(["train"] * 20 + ["validation"] * 5 + ["test"] * 5)
    arrays = fit_index(ids, [str(i) for i in ids], vectors, components=4, split_labels=labels)
    summary, queries = compare_retrieval(arrays, query_count=3, top_k=2,
                                         candidate_sizes=(3, 5))
    assert len(summary) == 4
    assert {row["query_file_id"] for row in queries} == {20, 22, 24}
    assert all(0 <= row["candidate_recall_top_k"] <= 1 for row in queries)
    assert all(row["retrieved_candidates"] <= row["candidate_pool"] for row in queries)
    assert all(row["reranked_recall_top_k"] <= row["candidate_recall_top_k"] for row in queries)
    with pytest.raises(ValueError):
        compare_retrieval(arrays, query_count=100)


def test_lsh_order_matches_band_count_then_file_id():
    buckets = np.array([[0, 0, 0, 0], [0, 0, 1, 1], [0, 0, 2, 2],
                        [0, 3, 3, 3], [4, 4, 4, 4]])
    ids = np.array([10, 30, 20, 40, 50])
    assert _lsh_order(buckets, 0, ids) == [2, 1, 3]
