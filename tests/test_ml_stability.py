import numpy as np
import pytest

from photolab.ml_stability import _representatives, assess_stability


def test_representatives_ignore_noise_and_use_existing_file_ids():
    x = np.array([[0.0], [0.2], [4.0], [5.0]])
    ids = np.array([10, 11, 12, 13])
    labels = np.array([0, 0, 1, -1])
    assert _representatives(x, ids, labels) == {"0": 10, "1": 12}


def test_stability_reports_subsamples_without_treating_noise_as_error():
    rng = np.random.default_rng(42)
    x = np.concatenate((rng.normal(-2, 0.2, (70, 3)),
                        rng.normal(2, 0.2, (70, 3)))).astype(np.float32)
    ids = np.arange(140)
    report = assess_stability({"file_ids": ids, "training_ids": ids,
                               "embedding": x}, k=2, repetitions=2)
    assert len(report["kmeans_seed_ari"]) == 2
    assert len(report["hdbscan_subsample_ari"]) == 2
    assert all(0 <= value <= 1 for value in report["hdbscan_subsample_noise_fraction"])
    assert set(report["kmeans_representative_file_ids"].values()).issubset(set(ids))
    with pytest.raises(ValueError):
        assess_stability({"file_ids": ids, "training_ids": ids,
                          "embedding": x}, k=1)
