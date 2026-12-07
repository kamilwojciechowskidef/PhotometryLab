import csv
import json

import numpy as np
import pytest

from photolab.ml_review_independence import audit, load_sample, run
from photolab.ml_snapshot import digest_json, file_hash


def record(vector, *, sha, digest):
    values = np.asarray(vector, dtype=np.float32).reshape(-1).tolist()
    photometry = {"intensity": [1]}
    return {"sha256": sha, "feature_digest": digest, "feature_version": "test-v1",
            "feature_vector": values, "feature_vector_sha256": digest_json(values),
            "photometry": photometry, "photometry_sha256": digest_json(photometry)}


def test_audit_finds_rotations_and_normalized_product_identity():
    rng = np.random.default_rng(42)
    vector = rng.random((36, 19), dtype=np.float32)
    other = rng.random((36, 19), dtype=np.float32)
    meta = {"feature_version": "test-v1", "historical_mismatches": []}
    left = {1: record(vector, sha="sha1", digest="a")}
    right = {2: record(np.roll(vector, 7, axis=0), sha="sha2", digest="b"),
             3: record(other, sha="sha3", digest="c")}
    result = audit((meta, left, {1: {("acme", "x")}}),
                   (meta, right, {2: {("acme", "x")}, 3: set()}))
    assert result["identity_or_product_overlaps"] == [
        {"left_file_id": 1, "right_file_id": 2, "reasons": ["known_product"]}]
    assert len(result["near_shape_pairs"]) == 1
    assert result["near_shape_pairs"][0]["rotation_aligned_distance"] < 1e-10
    assert result["right_missing_product_key"] == 1


def test_input_checksums_vectors_and_no_overwrite(tmp_path):
    pairs = tmp_path / "pairs.csv"
    with pairs.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["query_file_id", "candidate_file_id",
            "query_feature_digest", "candidate_feature_digest"])
        writer.writeheader()
        writer.writerow(dict(query_file_id="1", candidate_file_id="2",
                             query_feature_digest="a", candidate_feature_digest="b"))
    snapshot = tmp_path / "snapshot.json"
    vector = np.ones(684, dtype=np.float32)
    saved = {"schema_version": 1, "pairs_sha256": file_hash(pairs), "feature_version": "test-v1",
             "expected": {"1": {}, "2": {}},
             "records": {"1": record(vector, sha="x", digest="a"),
                         "2": record(vector, sha="y", digest="b")}}
    snapshot.write_text(json.dumps(saved), encoding="utf-8")
    assert len(load_sample(snapshot, pairs)[1]) == 2
    output = tmp_path / "out.json"
    assert len(run(snapshot, pairs, snapshot, pairs, output)["near_shape_pairs"]) == 4
    with pytest.raises(FileExistsError):
        run(snapshot, pairs, snapshot, pairs, output)
    saved["records"]["1"]["feature_vector"][0] = 4
    snapshot.write_text(json.dumps(saved), encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid or incomplete"):
        load_sample(snapshot, pairs)
    pairs.write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError, match="checksum"):
        load_sample(snapshot, pairs)
