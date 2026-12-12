import numpy as np
import pytest

from photolab.ml_online_comparison import fetch_vectors


class Cursor:
    def __init__(self, rows):
        self.rows = rows

    def fetchall(self):
        return self.rows


class Connection:
    def __init__(self, rows):
        self.rows = rows

    def execute(self, query, parameters):
        selected = set(parameters[1])
        return Cursor([row for row in self.rows if row[0] in selected])


def test_fetch_vectors_reorders_results_and_rejects_stale_data():
    vectors = np.stack([np.ones(684, dtype=np.float32), np.full(684, 2, dtype=np.float32)])
    connection = Connection([(2, 'b', vectors[1].tolist()), (1, 'a', vectors[0].tolist())])
    loaded = fetch_vectors(connection, [1, 2], vectors, ['a', 'b'], batch_size=1)
    np.testing.assert_array_equal(loaded, vectors)
    with pytest.raises(ValueError, match='differs'):
        fetch_vectors(connection, [1, 2], vectors, ['changed', 'b'])
    with pytest.raises(ValueError, match='missing'):
        fetch_vectors(Connection([]), [1], vectors[:1], ['a'])
