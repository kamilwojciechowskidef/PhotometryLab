import json

import numpy as np
import pytest

from photolab.features import FEATURE_DIMENSIONS
from photolab.ml_export import _stratum_bounds, export_features, export_snapshot


class Cursor:
    def __init__(self, rows):
        self.rows = rows

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def execute(self, _query, params):
        last_id, _version, count = params
        self.result = [row for row in self.rows if row[0] > last_id][:count]

    def fetchall(self):
        return self.result


class Connection:
    def __init__(self, rows):
        self.rows = rows

    def cursor(self):
        return Cursor(self.rows)


def test_export_deduplicates_across_batches_and_aligns_metadata(tmp_path):
    rows = [(i, digest, np.full(FEATURE_DIMENSIONS, i), f"sha-{i}", "IES",
             "valid", {"source": "test"}, "Maker", "Model")
            for i, digest in [(1, "a"), (2, "b"), (3, "a"), (4, "c")]]
    output = tmp_path / "export"
    manifest = export_features(Connection(rows), output, batch_size=2, max_files=4)
    assert (manifest["scanned_files"], manifest["exported_shapes"]) == (4, 3)
    metadata = [json.loads(line) for line in (output / "metadata.jsonl").read_text().splitlines()]
    assert [row["file_id"] for row in metadata] == [1, 2, 4]
    assert metadata[0]["catalogue_number"] == "Model"
    vectors = np.concatenate([np.load(output / chunk["file"], mmap_mode="r")
                              for chunk in manifest["chunks"]])
    assert vectors.shape == (3, FEATURE_DIMENSIONS)
    assert vectors[:, 0].tolist() == [1, 2, 4]
    with pytest.raises(FileExistsError):
        export_features(Connection(rows), output)


def test_export_rejects_bad_limits_and_vectors(tmp_path):
    with pytest.raises(ValueError):
        export_features(Connection([]), tmp_path / "bad", batch_size=10001)
    row = (1, "a", [float("nan")] * FEATURE_DIMENSIONS, "sha", "IES", "valid", {}, None, None)
    with pytest.raises(ValueError, match="Invalid vector"):
        export_features(Connection([row]), tmp_path / "invalid", max_files=1)


def test_strata_cover_entire_id_range_without_overlap():
    assert _stratum_bounds(10, 3) == [(1, 4), (4, 7), (7, 11)]
    with pytest.raises(ValueError):
        _stratum_bounds(2, 3)


def test_snapshot_sets_isolation_and_rejects_incomplete_export(tmp_path):
    class SnapshotCursor(Cursor):
        def execute(self, query, params=None):
            if query.startswith('SET TRANSACTION'):
                self.connection.started = True
            elif query.startswith('SELECT count'):
                assert self.connection.started
                self.result = (2, 2, 2)
            else:
                super().execute(query, params)

        def fetchone(self):
            return self.result

    class SnapshotConnection(Connection):
        started = False
        def cursor(self):
            cursor = SnapshotCursor(self.rows)
            cursor.connection = self
            return cursor

    row = (1, 'a', np.ones(FEATURE_DIMENSIONS), 'sha', 'IES', 'valid', {}, None, None)
    with pytest.raises(ValueError, match='snapshot'):
        export_snapshot(SnapshotConnection([row]), tmp_path/'incomplete', max_files=0)
    assert not (tmp_path/'incomplete'/'manifest.json').exists()
    second = (2, 'b', np.zeros(FEATURE_DIMENSIONS), 'sha2', 'IES', 'valid', {}, None, None)
    result = export_snapshot(SnapshotConnection([row, second]), tmp_path/'complete', max_files=0, batch_size=1)
    assert result['scanned_files'] == 2
    assert result['database_snapshot']['eligible_missing_features'] == 0
    assert result['database_snapshot']['isolation'] == 'repeatable read, read only'
