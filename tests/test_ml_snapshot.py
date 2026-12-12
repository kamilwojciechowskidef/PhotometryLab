import csv
import json

import pytest

from photolab.ml_snapshot import capture, compare_snapshots, expected_records


class Cursor:
    def __init__(self, rows):
        self.rows = rows
        self.commands = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def execute(self, query, params=None):
        self.commands.append(query)

    def fetchall(self):
        return self.rows


class Connection:
    def __init__(self, rows):
        self.c = Cursor(rows)

    def cursor(self):
        return self.c


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def test_snapshot_detects_historical_and_later_data_changes(tmp_path):
    pairs, queries = tmp_path / "pairs.csv", tmp_path / "queries.csv"
    write_csv(pairs, [dict(query_file_id=1, candidate_file_id=2, query_feature_digest="a",
                           candidate_feature_digest="b", candidate_sha256="sha2")])
    write_csv(queries, [dict(file_id=1, sha256="sha1", feature_digest="a")])
    db_rows = [(1, "sha1", "valid", 1, "v1", {"intensity": [1]}, "shape", "a", [1.0]),
               (2, "sha2", "valid", 1, "v1", {"intensity": [2]}, "shape", "b", [2.0])]
    connection = Connection(db_rows)
    saved = capture(connection, pairs, queries)
    assert not saved["historical_mismatches"]
    assert "REPEATABLE READ READ ONLY" in connection.c.commands[0]
    nested = Connection(db_rows)
    capture(nested, pairs, queries, begin_transaction=False)
    assert len(nested.c.commands) == 1 and "SELECT" in nested.c.commands[0]
    restored = json.loads(json.dumps(saved))
    changed = list(db_rows)
    changed[1] = (2, "sha2", "valid", 1, "v2", {"intensity": [3]}, "shape", "new", [2.0])
    current = capture(Connection(changed), pairs, queries)
    assert {issue["field"] for issue in current["historical_mismatches"]} == {"feature_digest"}
    assert {issue["field"] for issue in compare_snapshots(restored, current)} == {
        "feature_digest", "photometry_application_version", "photometry_sha256"}
    restored["records"]["1"]["photometry"]["intensity"] = [99]
    assert any(issue["field"] == "photometry_sha256_corrupt"
               for issue in compare_snapshots(restored, saved))


def test_snapshot_rejects_conflicting_historical_identifiers(tmp_path):
    pairs, queries = tmp_path / "pairs.csv", tmp_path / "queries.csv"
    write_csv(pairs, [dict(query_file_id=1, candidate_file_id=2, query_feature_digest="wrong",
                           candidate_feature_digest="b", candidate_sha256="sha2")])
    write_csv(queries, [dict(file_id=1, sha256="sha1", feature_digest="a")])
    with pytest.raises(ValueError, match="Conflicting"):
        expected_records(pairs, queries)
