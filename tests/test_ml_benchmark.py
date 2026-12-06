import numpy as np

from photolab.ml_benchmark import benchmark


def test_benchmark_recall_is_bounded_and_increases_with_candidate_pool():
    rng = np.random.default_rng(42)
    vectors = rng.random((30, 684), dtype=np.float32)
    arrays = {"file_ids": np.arange(30), "digests": np.array([str(i) for i in range(30)]),
              "vectors": vectors, "embedding": vectors[:, :5],
              "validation_ids": np.array([0, 1])}
    result = benchmark(arrays, query_count=2, top_k=3, candidate_sizes=(5, 10))
    assert result["candidate_recall"]["5"] <= result["candidate_recall"]["10"]
    assert 0 <= result["candidate_recall"]["10"] <= 1
    assert result["queries"] == [0, 1]
