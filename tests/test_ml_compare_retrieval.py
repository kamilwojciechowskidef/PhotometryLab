import numpy as np
import pytest

from photolab.ml_compare_retrieval import _lsh_order, _rotation_pca_order, compare_retrieval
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
    rotated_summary, rotated_queries = compare_retrieval(
        arrays, query_count=3, top_k=2, candidate_sizes=(3,), rotation_pca=True)
    assert {row["method"] for row in rotated_summary} == {"PCA", "LSH", "PCA-rotation"}
    assert len(rotated_queries) == 9
    with pytest.raises(ValueError):
        compare_retrieval(arrays, query_count=100)


def test_lsh_order_matches_band_count_then_file_id():
    buckets = np.array([[0, 0, 0, 0], [0, 0, 1, 1], [0, 0, 2, 2],
                        [0, 3, 3, 3], [4, 4, 4, 4]])
    ids = np.array([10, 30, 20, 40, 50])
    assert _lsh_order(buckets, 0, ids) == [2, 1, 3]


def test_comparison_applies_product_exclusions_before_filling_pool():
    rng = np.random.default_rng(16)
    ids = np.arange(30)
    labels = np.asarray(["train"] * 20 + ["validation"] * 5 + ["test"] * 5)
    arrays = fit_index(ids, [str(i) for i in ids], rng.random((30, 684), dtype=np.float32),
                       components=4, split_labels=labels)
    metadata = [dict(file_id=int(i), feature_digest=str(i), manufacturer="m",
                     catalogue_number="shared" if i in (0, 20) else str(i)) for i in ids]
    _, rows = compare_retrieval(arrays, query_count=1, top_k=2,
                                candidate_sizes=(3,), candidate_metadata=metadata)
    assert all(row["policy_same_product"] == 1 for row in rows)
    assert all(row["policy_eligible"] == 23 for row in rows)
    assert next(row for row in rows if row["method"] == "PCA")["retrieved_candidates"] == 3
    metadata[0]["feature_digest"] = "wrong"
    with pytest.raises(ValueError, match="digest mismatch"):
        compare_retrieval(arrays, query_count=1, top_k=2, candidate_sizes=(3,),
                          candidate_metadata=metadata)


def test_rotation_pca_recovers_rotated_vector_with_bounded_chunks():
    rng = np.random.default_rng(42)
    base = rng.random((36, 19), dtype=np.float32)
    other = rng.random((36, 19), dtype=np.float32)
    vectors = np.stack([base.ravel(), other.ravel()])
    arrays = {"mean": np.zeros(684, dtype=np.float32),
              "components": np.eye(684, dtype=np.float32),
              "embedding": vectors, "file_ids": np.array([10, 20])}
    query = np.roll(base, 11, axis=0).ravel()
    assert _rotation_pca_order(query, arrays, np.array([0, 1]), chunk_size=1) == [0, 1]
    assert _rotation_pca_order(query, arrays, np.array([0, 1]), chunk_size=2) == [0, 1]
    with pytest.raises(ValueError):
        _rotation_pca_order(query, arrays, np.array([0, 1]), chunk_size=0)
