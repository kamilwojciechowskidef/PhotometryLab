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
                    max_files: int = 10000) -> dict:
    """Export one lowest-file-id representative per digest; max_files=0 scans all.

    Each .npy chunk is independently memory-mappable. The SQLite uniqueness table
    lives in the output directory so the digest set does not grow in process RAM.
    """
    if not 1 <= batch_size <= 10000 or max_files < 0:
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
        for rows in _batches(connection, batch_size, max_files):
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
                               "sha256": sha256(path.read_bytes()).hexdigest()})
                exported += len(vectors)
            seen.commit()
    manifest = {
        "schema_version": 2, "feature_version": FEATURE_VERSION,
        "dimensions": FEATURE_DIMENSIONS, "order": "ascending file_id",
        "deduplication": "one lowest file_id per feature_digest; file sha256 unique in database",
        "batch_size": batch_size, "max_files": max_files,
        "scanned_files": scanned, "exported_shapes": exported,
        "metadata_sha256": sha256((output / "metadata.jsonl").read_bytes()).hexdigest(),
        "chunks": chunks,
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main():
    parser = argparse.ArgumentParser(description="Export deduplicated ML features")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--batch-size", type=int, default=1000)
    parser.add_argument("--max-files", type=int, default=10000,
                        help="Qualified files to scan; 0 scans the full catalogue")
    args = parser.parse_args()
    with psycopg.connect(database_url(), connect_timeout=5,
                         options="-c default_transaction_read_only=on -c statement_timeout=120000") as connection:
        result = export_features(connection, args.output, batch_size=args.batch_size,
                                 max_files=args.max_files)
    print(f"Exported {result['exported_shapes']} shapes from {result['scanned_files']} files")


if __name__ == "__main__":
    main()
