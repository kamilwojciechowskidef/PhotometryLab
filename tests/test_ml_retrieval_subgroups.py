import csv
from hashlib import sha256
import json

import pytest

from photolab.ml_retrieval_subgroups import subgroup_summary


def test_subgroup_summary_joins_queries_to_verified_export(tmp_path):
    export = tmp_path / "export"
    export.mkdir()
    metadata = export / "metadata.jsonl"
    metadata.write_text("\n".join(json.dumps(row) for row in [
        {"file_id": 1, "format": "IES", "quality_status": "valid"},
        {"file_id": 2, "format": "LDT", "quality_status": "valid"},
    ]) + "\n", encoding="utf-8")
    (export / "manifest.json").write_text(json.dumps({
        "metadata_sha256": sha256(metadata.read_bytes()).hexdigest()}), encoding="utf-8")
    per_query = tmp_path / "queries.csv"
    with per_query.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=("query_file_id", "method", "candidate_pool",
                                                    "candidate_recall_top_k", "retrieved_candidates"))
        writer.writeheader()
        writer.writerows([
            {"query_file_id": 1, "method": "PCA", "candidate_pool": 25,
             "candidate_recall_top_k": 0.8, "retrieved_candidates": 25},
            {"query_file_id": 2, "method": "PCA", "candidate_pool": 25,
             "candidate_recall_top_k": 0.4, "retrieved_candidates": 20},
        ])
    rows = subgroup_summary(export, per_query)
    formats = {r["group_value"]: r for r in rows if r["group_field"] == "format"}
    assert formats["IES"]["mean_recall_top_k"] == pytest.approx(0.8)
    assert formats["LDT"]["min_retrieved_candidates"] == 20
    with metadata.open("a", encoding="utf-8") as handle:
        handle.write("{}\n")
    with pytest.raises(ValueError, match="checksum"):
        subgroup_summary(export, per_query)
