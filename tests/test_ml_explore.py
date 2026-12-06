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
