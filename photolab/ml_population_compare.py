"""Compare an exported shape sample with an independent hash sample of the catalogue."""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

import psycopg

from .database import database_url
from .features import FEATURE_VERSION
from .ml_split import _digest


def _population_rows(connection):
    """About 1/64 of eligible files by deterministic hash, without vector transfer."""
    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT s.file_id, s.feature_digest, f.format, f.quality_status,
                   b.metadata->>'manufacturString'
            FROM photolab.photometry_files f
            JOIN photolab.feature_sets s ON s.file_id = f.id AND s.algorithm_version = %s
            LEFT JOIN LATERAL (
                SELECT p.metadata FROM photolab.zip_bundle_assets a
                JOIN photolab.zip_product_bundles p ON p.id = a.bundle_id
                WHERE a.photometry_file_id = f.id ORDER BY a.bundle_id LIMIT 1
            ) b ON TRUE
            WHERE left(md5(f.id::text || 'ml-population-v1'), 2) IN ('00','01','02','03')
              AND f.quality_status IN ('valid', 'valid with limitations')
            ORDER BY s.file_id
        """, (FEATURE_VERSION,))
        return cursor.fetchall()


def _representatives(rows):
    seen = set()
    result = []
    for row in rows:
        digest = str(row[1]).strip()
        if digest not in seen:
            seen.add(digest)
            result.append(row)
    return result


def _summary(rows):
    manufacturers = [str(row[4]).strip().casefold() for row in rows if row[4] and str(row[4]).strip()]
    return {"shapes": len(rows), "format": dict(Counter(row[2] for row in rows)),
            "quality": dict(Counter(row[3] for row in rows)),
            "manufacturer_present": len(manufacturers),
            "manufacturers_distinct": len(set(manufacturers)),
            "manufacturer_counts": dict(Counter(manufacturers))}


def compare_population(connection, export: Path):
    manifest = json.loads((export / "manifest.json").read_text(encoding="utf-8"))
    if (manifest.get("feature_version") != FEATURE_VERSION or
            _digest(export / "metadata.jsonl") != manifest.get("metadata_sha256")):
        raise ValueError("Export metadata checksum or feature version mismatch")
    exported = [json.loads(line) for line in (export / "metadata.jsonl").open(encoding="utf-8")]
    if len(exported) != manifest["exported_shapes"]:
        raise ValueError("Export metadata count mismatch")
    sample_rows = [(row["file_id"], row["feature_digest"], row["format"],
                    row["quality_status"], row.get("manufacturer")) for row in exported]
    population_files = _population_rows(connection)
    baseline = _representatives(population_files)
    return {"method": "independent 1/64 file-ID hash sample, then digest deduplication",
            "population_sample_files": len(population_files),
            "export": _summary(sample_rows), "baseline": _summary(baseline),
            "scope": "compares sampled unique shapes, not a census of all database shapes"}


def main():
    parser = argparse.ArgumentParser(description="Audit shape sample composition against independent catalogue sample")
    parser.add_argument("--export", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    with psycopg.connect(database_url(), connect_timeout=5,
                         options="-c default_transaction_read_only=on -c statement_timeout=30000") as connection:
        report = compare_population(connection, args.export)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    for name in ("export", "baseline"):
        result = report[name]
        print(name, result["shapes"], result["format"], result["quality"],
              "manufacturers", result["manufacturers_distinct"])


if __name__ == "__main__":
    main()
