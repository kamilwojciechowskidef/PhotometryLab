import numpy as np
import pytest

from photolab.ml_sample import _select_spread, select_queries


def test_spread_excludes_query_shape_and_repeated_candidates():
    rows = [(i, f"shape-{i}", [float(i)], f"sha-{i}", "IES") for i in range(10)]
    rows.append((99, "shape-1", [99.0], "sha-99", "IES"))
    selected = _select_spread(rows, np.array([0.0], dtype=np.float32), {"shape-0"})
    assert [category for category, _ in selected] == [
        "near", "near", "middle", "middle", "pool_edge", "pool_edge"
    ]
    assert [row[0] for _, row in selected] == [1, 2, 4, 5, 8, 9]
    assert len({row[1] for _, row in selected}) == 6


def test_spread_requires_six_distinct_nonquery_shapes():
    rows = [(i, f"shape-{i}", [float(i)], f"sha-{i}", "IES") for i in range(5)]
    with pytest.raises(ValueError, match="Too few"):
        _select_spread(rows, np.array([0.0], dtype=np.float32), set())


def test_query_count_must_be_positive():
    with pytest.raises(ValueError, match="positive"):
        select_queries(None, 0)
