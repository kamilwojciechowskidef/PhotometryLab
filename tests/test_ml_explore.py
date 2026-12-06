import numpy as np

from photolab.ml_explore import explore


def test_exploration_returns_separate_cluster_and_anomaly_outputs():
    rng = np.random.default_rng(42)
    x = np.concatenate((rng.normal(-2, 0.3, (60, 3)),
                        rng.normal(2, 0.3, (60, 3))), axis=0).astype(np.float32)
    ids = np.arange(120)
    report, outputs = explore({"file_ids": ids, "training_ids": ids,
                               "embedding": x})
    assert report["sample_size"] == 120
    assert len(outputs["kmeans_labels"]) == 120
    assert len(outputs["hdbscan_labels"]) == 120
    assert np.isfinite(outputs["isolation_scores"]).all()
    assert np.isfinite(outputs["lof_scores"]).all()
    assert len(set(outputs["kmeans_labels"])) == report["kmeans_selected_k"]


def test_anomaly_scores_rank_obvious_outlier_above_regular_shapes():
    rng = np.random.default_rng(7)
    regular = rng.normal(0, 0.1, size=(120, 3)).astype(np.float32)
    x = np.vstack((regular, np.array([[8, 8, 8]], dtype=np.float32)))
    ids = np.arange(len(x))
    _, outputs = explore({"file_ids": ids, "training_ids": ids, "embedding": x})
    assert outputs["file_ids"][-1] == 120
    for name in ("isolation_scores", "lof_scores"):
        assert outputs[name][-1] > np.quantile(outputs[name][:-1], 0.95)
