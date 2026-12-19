import hashlib
import json

import numpy as np
import pytest

from photolab.analysis import compare_many, shape_matrix
from photolab.demo import make_ies
from photolab.features import build_feature
from photolab.numeric_photometry_index import NumericPhotometryIndex, build
from photolab.parsers import load_photometry
from photolab.storage import photometry_to_data


class _Cursor:
    def __init__(self, item, data_sha):
        self.item, self.data_sha = item, data_sha
        self.result = []

    def __enter__(self): return self
    def __exit__(self, *args): return False
    def execute(self, sql, params=None):
        if sql.startswith("SET"):
            self.result = []
        elif sql.startswith("SHOW"):
            self.result = [("on",)]
        elif "SELECT p.file_id, p.data" in sql:
            feature = build_feature(self.item)
            self.result = [(19, photometry_to_data(self.item), self.data_sha,
                            feature.digest, feature.vector.tolist())]
        elif "SELECT f.id, f.sha256" in sql:
            feature = build_feature(self.item)
            self.result = [(19, "f" * 64, "valid", 1, self.data_sha,
                            feature.digest, feature.vector.tolist(), "Maker", "Model",
                            self.item.filename, self.item.manufacturer, self.item.catalogue_number)]
        elif "SELECT file_id, encode" in sql:
            self.result = [(19, self.data_sha)]
        else:
            raise AssertionError(sql)
    def fetchone(self): return self.result[0]
    def fetchall(self): return self.result


class _Connection:
    def __init__(self, cursor): self.value = cursor
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def cursor(self): return self.value


def test_numeric_pilot_publishes_exact_matrix_and_ranks_without_json_payload(monkeypatch, tmp_path):
    item = load_photometry("candidate.ies", make_ies("Maker", "oval"))
    digest = hashlib.sha256(b"canonical jsonb data").hexdigest()
    cursor = _Cursor(item, digest)
    monkeypatch.setattr("photolab.numeric_photometry_index.psycopg.connect",
                        lambda *args, **kwargs: _Connection(cursor))
    root = tmp_path / "index"
    version = root / "pilot-v1"
    manifest = build("unused", [19, 19], version)
    assert manifest["ids_count"] == 1
    assert (root / "CURRENT").read_text().strip() == "pilot-v1"
    mapped = np.load(version / "shape-matrices-f64.npy", mmap_mode="r", allow_pickle=False)
    assert mapped.dtype == np.float64 and mapped.shape == (1, 36, 19)
    np.testing.assert_array_equal(mapped[0], shape_matrix(item))
    direct_feature = build_feature(item)
    indexed_feature = build_feature(item, sampled_shape=mapped[0])
    assert indexed_feature.digest == direct_feature.digest
    np.testing.assert_array_equal(indexed_feature.vector, direct_feature.vector)

    index = NumericPhotometryIndex(root)
    ranked = index.rank("unused", item, [19])
    assert ranked is not None
    baseline = compare_many(item, [item], True)
    assert ranked[0][0] == 19
    assert ranked[0][1].rmse.hex() == baseline[0].rmse.hex()
    assert ranked[0][1].cosine.hex() == baseline[0].cosine.hex()
    assert ranked[0][1].filename == item.filename
    assert index.rank("unused", item, [19, 20]) is None  # partial hit uses caller's classic fallback


def test_numeric_index_returns_fallback_on_corruption_or_database_change(monkeypatch, tmp_path):
    item = load_photometry("candidate.ies", make_ies("Maker", "oval"))
    digest = hashlib.sha256(b"canonical jsonb data").hexdigest()
    cursor = _Cursor(item, digest)
    monkeypatch.setattr("photolab.numeric_photometry_index.psycopg.connect",
                        lambda *args, **kwargs: _Connection(cursor))
    root = tmp_path / "index"
    version = root / "pilot-v1"
    build("unused", [19], version)
    matrix_path = version / "shape-matrices-f64.npy"
    with matrix_path.open("r+b") as stream:
        stream.seek(-1, 2)
        stream.write(b"x")
    assert NumericPhotometryIndex(root).rank("unused", item, [19]) is None

    # A completed DB update after the initial batched read is detected before reuse.
    build("unused", [19], tmp_path / "second-index" / "pilot-v2")
    changing = _Cursor(item, digest)
    calls = {"n": 0}
    original_execute = changing.execute
    def execute(sql, params=None):
        original_execute(sql, params)
        if "SELECT file_id, encode" in sql:
            calls["n"] += 1
            changing.result = [(19, "0" * 64)]
    changing.execute = execute
    monkeypatch.setattr("photolab.numeric_photometry_index.psycopg.connect",
                        lambda *args, **kwargs: _Connection(changing))
    assert NumericPhotometryIndex(tmp_path / "second-index").rank("unused", item, [19]) is None


def test_numeric_index_rejects_incompatible_feature_version(monkeypatch, tmp_path):
    item = load_photometry("candidate.ies", make_ies("Maker", "oval"))
    digest = hashlib.sha256(b"canonical jsonb data").hexdigest()
    cursor = _Cursor(item, digest)
    monkeypatch.setattr("photolab.numeric_photometry_index.psycopg.connect",
                        lambda *args, **kwargs: _Connection(cursor))
    root = tmp_path / "index"
    version = root / "pilot-v1"
    build("unused", [19], version)
    manifest_path = version / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["feature_version"] = "incompatible"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    assert NumericPhotometryIndex(root).rank("unused", item, [19]) is None
