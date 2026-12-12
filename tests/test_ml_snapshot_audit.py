from copy import deepcopy
import json

import pytest

from photolab.demo import make_ies
from photolab.features import FEATURE_VERSION, build_feature
from photolab.ml_snapshot import digest_json
from photolab.ml_snapshot_audit import audit, load_snapshot, run
from photolab.parsers import load_photometry
from photolab.storage import photometry_to_data


def snapshot():
    item = load_photometry("demo.ies", make_ies("demo", "oval"))
    feature = build_feature(item)
    data = photometry_to_data(item)
    vector = feature.vector.tolist()
    record = {"sha256": "sha", "quality_status": "valid", "photometry_schema_version": 1,
              "photometry_application_version": "v1", "photometry": data,
              "photometry_sha256": digest_json(data), "feature_version": FEATURE_VERSION,
              "feature_digest": feature.digest, "feature_vector": vector,
              "feature_vector_sha256": digest_json(vector)}
    return {"schema_version": 1, "feature_version": FEATURE_VERSION, "pairs_sha256": "a",
            "queries_sha256": "b", "expected": {"1": {}}, "records": {"1": record},
            "historical_mismatches": []}


def test_audit_identifies_changed_data_and_stale_features():
    before = snapshot()
    after = deepcopy(before)
    after["records"]["1"]["photometry"]["intensity"][0][1] *= 2
    after["records"]["1"]["photometry_sha256"] = digest_json(after["records"]["1"]["photometry"])
    report = audit(before, after)
    assert report["changed_photometry_fields"] == {"intensity": 1}
    assert report["feature_recompute_status"] == {"mismatch": 1}
    assert report["records"][0]["max_absolute_difference"] > 0
    assert audit(before, before)["feature_recompute_status"] == {"match": 1}


def test_snapshot_audit_checks_hash_and_refuses_overwrite(tmp_path):
    data = snapshot()
    before, after, out = (tmp_path / name for name in ("before.json", "after.json", "out.json"))
    before.write_text(json.dumps(data), encoding="utf-8")
    after.write_text(json.dumps(data), encoding="utf-8")
    assert run(before, after, out)["changed_record_count"] == 0
    with pytest.raises(FileExistsError):
        run(before, after, out)
    data["records"]["1"]["photometry"]["manufacturer"] = "tampered"
    after.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="invalid content hashes"):
        load_snapshot(after)
