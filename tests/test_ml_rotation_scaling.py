import numpy as np
import pytest

from photolab.ml_pipeline import fit_index
from photolab.ml_rotation_scaling import benchmark_scaling


def test_scaling_proxy_reports_bounded_scan_time():
    rng = np.random.default_rng(42)
    vectors = rng.random((12, 684), dtype=np.float32)
    ids = np.arange(12)
    labels = np.asarray(["train"] * 8 + ["validation"] * 2 + ["test"] * 2)
    arrays = fit_index(ids, [str(i) for i in ids], vectors, components=2, split_labels=labels)
    rows = benchmark_scaling(arrays, [10, 20], query_count=2)
    assert [row["rows"] for row in rows] == [10, 20]
    assert all(row["median_seconds"] >= 0 for row in rows)
    with pytest.raises(ValueError, match="128 MiB"):
        benchmark_scaling(arrays, [20_000_000], query_count=2)
