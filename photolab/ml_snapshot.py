"""Capture and verify the current database state of existing reviewed pairs."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

import psycopg

from .database import database_url
from .features import FEATURE_VERSION
from .ml_review import load_pairs


def digest_json(value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                     allow_nan=False).encode("utf-8")
    return sha256(raw).hexdigest()


def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def expected_records(pairs_path, queries_path):
    pairs = load_pairs(pairs_path)
    with queries_path.open(encoding="utf-8-sig", newline="") as handle:
        queries = list(csv.DictReader(handle))
    result = {}

    def add(file_id, field, value):
        file_id = int(file_id)
        if not value:
            raise ValueError(f"Missing historical {field} for file {file_id}")
        record = result.setdefault(file_id, {})
        if field in record and record[field] != value:
            raise ValueError(f"Conflicting historical {field} for file {file_id}")
        record[field] = value

    for row in queries:
        add(row["file_id"], "sha256", row["sha256"])
        add(row["file_id"], "feature_digest", row["feature_digest"])
    for row in pairs:
        add(row["query_file_id"], "feature_digest", row["query_feature_digest"])
        add(row["candidate_file_id"], "feature_digest", row["candidate_feature_digest"])
        add(row["candidate_file_id"], "sha256", row["candidate_sha256"])
    if not result or any(set(value) != {"sha256", "feature_digest"} for value in result.values()):
        raise ValueError("Historical query or candidate file hashes are incomplete")
    return result


def read_records(connection, ids, *, begin_transaction=True):
    with connection.cursor() as cursor:
        if begin_transaction:
            cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        cursor.execute("""
            SELECT f.id, f.sha256, f.quality_status, p.schema_version,
                   p.application_version, p.data, s.algorithm_version,
                   s.feature_digest, s.vector
            FROM photolab.photometry_files f
            LEFT JOIN photolab.photometries p ON p.file_id = f.id
            LEFT JOIN photolab.feature_sets s ON s.file_id = f.id AND s.algorithm_version = %s
            WHERE f.id = ANY(%s) ORDER BY f.id
        """, (FEATURE_VERSION, sorted(ids)))
        records = {}
        for file_id, file_sha, quality, schema, app, data, version, digest, vector in cursor.fetchall():
            records[int(file_id)] = {
                "sha256": file_sha.strip(), "quality_status": quality,
                "photometry_schema_version": schema, "photometry_application_version": app,
                "photometry": data, "photometry_sha256": digest_json(data) if data is not None else None,
                "feature_version": version, "feature_digest": digest.strip() if digest else None,
                "feature_vector": list(vector) if vector is not None else None,
                "feature_vector_sha256": digest_json(list(vector)) if vector is not None else None,
            }
    return records


def historical_mismatches(expected, records):
    issues = []
    for file_id, historical in sorted(expected.items()):
        current = records.get(file_id)
        if current is None:
            issues.append({"file_id": file_id, "field": "record_missing"})
            continue
        for field in ("sha256", "feature_digest"):
            if current.get(field) != historical[field]:
                issues.append({"file_id": file_id, "field": field,
                               "expected": historical[field], "current": current.get(field)})
        if current["photometry"] is None:
            issues.append({"file_id": file_id, "field": "photometry_missing"})
        if current["feature_vector"] is None:
            issues.append({"file_id": file_id, "field": "feature_vector_missing"})
    return issues


def capture(connection, pairs_path, queries_path, *, begin_transaction=True):
    expected = expected_records(pairs_path, queries_path)
    records = read_records(connection, expected, begin_transaction=begin_transaction)
    return {"schema_version": 1, "captured_at_utc": datetime.now(timezone.utc).isoformat(),
            "scope": "current state only; historical photometry content cannot be reconstructed from pair hashes",
            "pairs_sha256": file_hash(pairs_path), "queries_sha256": file_hash(queries_path),
            "feature_version": FEATURE_VERSION, "expected": expected,
            "historical_mismatches": historical_mismatches(expected, records), "records": records}


def compare_snapshots(saved, current):
    issues = []
    if saved.get("schema_version") != 1:
        raise ValueError("Unsupported snapshot version")
    for field in ("pairs_sha256", "queries_sha256", "feature_version"):
        if saved.get(field) != current.get(field):
            issues.append({"field": field})
    old = {int(k): v for k, v in saved["records"].items()}
    new = {int(k): v for k, v in current["records"].items()}
    for file_id in sorted(set(old) | set(new)):
        if file_id not in old or file_id not in new:
            issues.append({"file_id": file_id, "field": "record_presence"})
            continue
        for value, fingerprint in (("photometry", "photometry_sha256"),
                                   ("feature_vector", "feature_vector_sha256")):
            expected_hash = digest_json(old[file_id][value]) if old[file_id][value] is not None else None
            if old[file_id][fingerprint] != expected_hash:
                issues.append({"file_id": file_id, "field": fingerprint + "_corrupt"})
        for field in ("sha256", "quality_status", "photometry_schema_version",
                      "photometry_application_version", "photometry_sha256",
                      "feature_version", "feature_digest", "feature_vector_sha256"):
            if old[file_id][field] != new[file_id][field]:
                issues.append({"file_id": file_id, "field": field})
    return issues


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairs", type=Path, required=True)
    parser.add_argument("--queries", type=Path, required=True)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if not args.verify and args.snapshot.exists():
        raise FileExistsError(args.snapshot)
    saved = json.loads(args.snapshot.read_text(encoding="utf-8")) if args.verify else None
    with psycopg.connect(database_url(), connect_timeout=5,
                         options="-c default_transaction_read_only=on -c statement_timeout=30000") as connection:
        current = capture(connection, args.pairs, args.queries)
    if args.verify:
        changes = compare_snapshots(saved, current)
        print(json.dumps({"changes": changes, "historical_mismatches": current["historical_mismatches"]}))
        if changes or saved.get("historical_mismatches") or current["historical_mismatches"]:
            raise SystemExit(1)
    else:
        args.snapshot.parent.mkdir(parents=True, exist_ok=True)
        with args.snapshot.open("x", encoding="utf-8") as handle:
            json.dump(current, handle, ensure_ascii=False, indent=2, allow_nan=False)
        print(json.dumps({"records": len(current["records"]),
                          "historical_mismatches": len(current["historical_mismatches"]),
                          "snapshot_sha256": file_hash(args.snapshot)}))


if __name__ == "__main__":
    main()
