"""Read-only, bounded-memory export of unique shape features for offline ML."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

import numpy as np
import psycopg

from .database import database_url
from .features import FEATURE_DIMENSIONS, FEATURE_VERSION


def _file_sha256(path: Path) -> str:
    hasher = sha256()
    with path.open('rb') as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b''):
            hasher.update(block)
    return hasher.hexdigest()


def _stratum_bounds(max_id: int, strata: int):
    if max_id < 1 or strata < 1 or strata > max_id:
        raise ValueError("Invalid stratified sampling range")
    return [((max_id * i) // strata + 1, (max_id * (i + 1)) // strata + 1)
            for i in range(strata)]


def _stratified_batches(connection, strata: int, files_per_stratum: int, seed: str):
    with connection.cursor() as cursor:
        cursor.execute("SELECT max(id) FROM photolab.photometry_files")
        max_id = cursor.fetchone()[0]
    for lower, upper in _stratum_bounds(max_id, strata):
        with connection.cursor() as cursor:
            cursor.execute("""
                WITH selected AS (
                    SELECT id FROM photolab.photometry_files
                    WHERE id >= %s AND id < %s
                      AND quality_status IN ('valid', 'valid with limitations')
                    ORDER BY md5(id::text || %s) LIMIT %s
                )
                SELECT s.file_id, s.feature_digest, s.vector, f.sha256, f.format,
                       f.quality_status, f.provenance,
                       b.metadata->>'manufacturString', b.metadata->>'lumcat'
                FROM selected q
                JOIN photolab.feature_sets s ON s.file_id = q.id AND s.algorithm_version = %s
                JOIN photolab.photometry_files f ON f.id = q.id
                LEFT JOIN LATERAL (
                    SELECT p.metadata FROM photolab.zip_bundle_assets a
                    JOIN photolab.zip_product_bundles p ON p.id = a.bundle_id
                    WHERE a.photometry_file_id = q.id ORDER BY a.bundle_id LIMIT 1
                ) b ON TRUE
                ORDER BY s.file_id
            """, (lower, upper, seed, files_per_stratum, FEATURE_VERSION))
            yield cursor.fetchall()


def _batches(connection, batch_size: int, max_files: int):
    last_id = 0
    scanned = 0
    while max_files == 0 or scanned < max_files:
        count = batch_size if max_files == 0 else min(batch_size, max_files - scanned)
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT s.file_id, s.feature_digest, s.vector, f.sha256, f.format,
                       f.quality_status, f.provenance,
                       b.metadata->>'manufacturString', b.metadata->>'lumcat'
                FROM photolab.feature_sets s
                JOIN photolab.photometry_files f ON f.id = s.file_id
                LEFT JOIN LATERAL (
                    SELECT p.metadata FROM photolab.zip_bundle_assets a
                    JOIN photolab.zip_product_bundles p ON p.id = a.bundle_id
                    WHERE a.photometry_file_id = f.id ORDER BY a.bundle_id LIMIT 1
                ) b ON TRUE
                WHERE s.file_id > %s AND s.algorithm_version = %s
                  AND f.quality_status IN ('valid', 'valid with limitations')
                ORDER BY s.file_id LIMIT %s
            """, (last_id, FEATURE_VERSION, count))
            rows = cursor.fetchall()
        if not rows:
            break
        last_id = int(rows[-1][0])
        scanned += len(rows)
        yield rows


def export_features(connection, output: Path, *, batch_size: int = 1000,
                    max_files: int = 10000, strata: int = 0,
                    files_per_stratum: int = 500, seed: str = "ml-strata-v1",
                    snapshot_summary: dict | None = None) -> dict:
    """Export one lowest-file-id representative per digest; max_files=0 scans all.

    Each .npy chunk is independently memory-mappable. The SQLite uniqueness table
    lives in the output directory so the digest set does not grow in process RAM.
    """
    if (not 1 <= batch_size <= 10000 or max_files < 0 or strata < 0 or
            not 1 <= files_per_stratum <= 10000 or not seed or len(seed) > 100):
        raise ValueError("Invalid export limits")
    if output.exists():
        raise FileExistsError(output)
    output.mkdir(parents=True)
    chunks = []
    scanned = exported = 0
    with sqlite3.connect(output / "dedup.sqlite3") as seen, (output / "metadata.jsonl").open(
        "w", encoding="utf-8"
    ) as metadata:
        seen.execute("CREATE TABLE digests (digest TEXT PRIMARY KEY)")
        batches = (_stratified_batches(connection, strata, files_per_stratum, seed)
                   if strata else _batches(connection, batch_size, max_files))
        for rows in batches:
            scanned += len(rows)
            vectors = []
            for file_id, digest, vector, file_sha, fmt, quality, provenance, manufacturer, catalogue in rows:
                if seen.execute("INSERT OR IGNORE INTO digests VALUES (?)", (digest,)).rowcount == 0:
                    continue
                values = np.asarray(vector, dtype=np.float32)
                if values.shape != (FEATURE_DIMENSIONS,) or not np.isfinite(values).all():
                    raise ValueError(f"Invalid vector for file {file_id}")
                vectors.append(values)
                metadata.write(json.dumps({
                    "file_id": int(file_id), "feature_digest": digest.strip(),
                    "sha256": file_sha.strip(), "format": fmt,
                    "quality_status": quality, "provenance": provenance,
                    "manufacturer": manufacturer, "catalogue_number": catalogue,
                }, ensure_ascii=False, default=str) + "\n")
            if vectors:
                name = f"vectors-{len(chunks):06d}.npy"
                path = output / name
                np.save(path, np.stack(vectors))
                chunks.append({"file": name, "rows": len(vectors),
                               "sha256": _file_sha256(path)})
                exported += len(vectors)
            seen.commit()
    if snapshot_summary is not None and not strata and max_files == 0 and scanned != snapshot_summary['eligible_with_features']:
        raise ValueError('Full export count does not match the database snapshot')
    manifest = {
        "schema_version": 2, "feature_version": FEATURE_VERSION,
        "dimensions": FEATURE_DIMENSIONS, "order": "ascending file_id",
        "deduplication": "one lowest file_id per feature_digest; file sha256 unique in database",
        "batch_size": batch_size, "max_files": None if strata else max_files,
        "sampling": ({"method": "hash_within_equal_id_ranges", "strata": strata,
                      "files_per_stratum": files_per_stratum, "seed": seed}
                     if strata else {"method": "first_qualified_file_ids"}),
        "scanned_files": scanned, "exported_shapes": exported,
        "metadata_sha256": _file_sha256(output / "metadata.jsonl"),
        "chunks": chunks,
    }
    if snapshot_summary is not None:
        manifest['database_snapshot'] = snapshot_summary
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def export_snapshot(connection, output: Path, **kwargs) -> dict:
    """Export and count rows inside one repeatable-read, read-only snapshot."""
    with connection.cursor() as cursor:
        cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        cursor.execute('''SELECT count(*), count(s.file_id), count(p.file_id)
                          FROM photolab.photometry_files f
                          LEFT JOIN photolab.feature_sets s ON s.file_id = f.id AND s.algorithm_version = %s
                          LEFT JOIN photolab.photometries p ON p.file_id = f.id
                          WHERE f.quality_status IN ('valid', 'valid with limitations')''', (FEATURE_VERSION,))
        eligible, features, photometry = cursor.fetchone()
    summary = {'isolation': 'repeatable read, read only', 'eligible_files': int(eligible),
               'eligible_with_features': int(features), 'eligible_with_photometry': int(photometry),
               'eligible_missing_features': int(eligible - features),
               'eligible_missing_photometry': int(eligible - photometry)}
    return export_features(connection, output, snapshot_summary=summary, **kwargs)


def main():
    parser = argparse.ArgumentParser(description="Export deduplicated ML features")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--batch-size", type=int, default=1000)
    parser.add_argument("--max-files", type=int, default=10000,
                        help="Qualified files to scan; 0 scans the full catalogue")
    parser.add_argument("--strata", type=int, default=0,
                        help="Sample across this many equal file-ID ranges instead of taking first IDs")
    parser.add_argument("--files-per-stratum", type=int, default=500)
    parser.add_argument("--seed", default="ml-strata-v1")
    parser.add_argument("--env-file", type=Path, default=Path('.env'))
    args = parser.parse_args()
    with psycopg.connect(database_url(args.env_file), connect_timeout=5,
                         options="-c default_transaction_read_only=on -c statement_timeout=120000") as connection:
        result = export_snapshot(connection, args.output, batch_size=args.batch_size,
                                 max_files=args.max_files, strata=args.strata,
                                 files_per_stratum=args.files_per_stratum, seed=args.seed)
    print(f"Exported {result['exported_shapes']} shapes from {result['scanned_files']} files")


if __name__ == "__main__":
    main()
