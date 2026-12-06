import numpy as np
import pytest

from photolab.ml_lsh_online_audit import _query, audit


class Cursor:
    def __init__(self):
        self.statement = None
        self.parameters = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def execute(self, statement, parameters):
        self.statement, self.parameters = statement, parameters

    def fetchall(self):
        return [(11, "digest-a"), (12, "digest-a"), (13, "digest-b")]


class Connection:
    def __init__(self):
        self.last = None

    def cursor(self):
        self.last = Cursor()
        return self.last


def test_online_lsh_query_uses_existing_eight_band_contract():
    connection = Connection()
    rows = _query(connection, tuple(range(8)), 100)
    assert len(rows) == 3
    assert len(connection.last.parameters) == 18
    assert connection.last.parameters[1:9] == tuple(range(8))
    assert connection.last.parameters[9:17] == tuple(range(8))
    assert "ORDER BY" in connection.last.statement


def test_audit_counts_duplicate_shapes_without_using_test_queries():
    arrays = {"file_ids": np.array([10, 20, 30, 40]),
              "validation_ids": np.array([20, 30]),
              "digests": np.array(["other", "digest-a", "digest-b", "other2"]),
              "vectors": np.ones((4, 684), dtype=np.float32)}
    rows = audit(Connection(), arrays, query_count=2, limit=3)
    assert [row["query_file_id"] for row in rows] == [20, 30]
    assert all(row["unique_feature_digests"] == 2 for row in rows)
    unique = audit(Connection(), arrays, query_count=2, limit=2, unique_shapes=True)
    assert [row["selected_unique_candidates"] for row in unique] == [1, 1]
    with pytest.raises(ValueError):
        audit(Connection(), arrays, query_count=3)
