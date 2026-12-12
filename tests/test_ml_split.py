import json

import numpy as np
import pytest

from photolab.features import FEATURE_DIMENSIONS
from photolab.ml_export import export_features
from photolab.ml_split import split_export
from photolab.ml_train_export import train_export
from photolab.ml_pipeline import load_index


class Cursor:
    def __init__(self, rows):
        self.rows = rows

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def execute(self, _query, params):
        last, _version, limit = params
        self.result = [row for row in self.rows if row[0] > last][:limit]

    def fetchall(self):
        return self.result


class Connection:
    def __init__(self, rows):
        self.rows = rows

    def cursor(self):
        return Cursor(self.rows)


def test_split_keeps_close_shapes_and_products_together(tmp_path):
    rows = []
    for i in range(1, 13):
        values = np.zeros(FEATURE_DIMENSIONS, dtype=np.float32)
        values[0] = i / 10
        if i == 2:
            values[0] = 0.10005
        maker, number = ("Maker", "A") if i in (3, 5) else (None, None)
        rows.append((i, str(i), values, f"sha-{i}", "IES", "valid", {}, maker, number))
    source = tmp_path / "source"
    export_features(Connection(rows), source, batch_size=3, max_files=12)
    first = split_export(source, tmp_path / "first", excluded_digests={"6"})
    second = split_export(source, tmp_path / "second", excluded_digests={"6"})
    assignments = [json.loads(line) for line in (tmp_path / "first" / "assignments.jsonl").read_text().splitlines()]
    splits = {row["file_id"]: row["split"] for row in assignments}
    assert splits[1] == splits[2]
    assert splits[3] == splits[5]
    assert splits[6] == "excluded"
    assert all(first["counts"][name] for name in ("train", "validation", "test"))
    assert first["assignments_sha256"] == second["assignments_sha256"]
    with pytest.raises(FileExistsError):
        split_export(source, tmp_path / "first")


def test_split_rejects_tampered_export(tmp_path):
    rows = [(i, str(i), np.full(FEATURE_DIMENSIONS, i), f"sha-{i}", "IES", "valid", {}, None, None)
            for i in range(1, 5)]
    source = tmp_path / "source"
    export_features(Connection(rows), source, max_files=4)
    with (source / "metadata.jsonl").open("a") as handle:
        handle.write("{}\n")
    with pytest.raises(ValueError, match="checksum"):
        split_export(source, tmp_path / "split")


def test_training_uses_frozen_split_and_writes_run_metadata(tmp_path):
    rows = []
    for i in range(1, 13):
        vector = np.zeros(FEATURE_DIMENSIONS, dtype=np.float32)
        vector[i] = 1
        rows.append((i, str(i), vector, f"sha-{i}", "IES", "valid", {}, None, None))
    source, split, model = (tmp_path / name for name in ("source", "split", "model"))
    export_features(Connection(rows), source, max_files=12)
    split_export(source, split)
    train_export(source, split, model, components=2)
    metadata, arrays = load_index(model)
    run = json.loads((model / "run.json").read_text())
    assert metadata["test_size"] == len(arrays["test_ids"])
    assert len(arrays["training_ids"]) + len(arrays["validation_ids"]) + len(arrays["test_ids"]) == 12
    assert run["test_metrics"] is None
    assert run["validation_reconstruction_rmse"] >= 0
    with pytest.raises(FileExistsError):
        train_export(source, split, model, components=2)
