"""Read-only, reproducible pilot query selection from the local catalogue."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import numpy as np
import psycopg

from .database import database_url
from .features import FEATURE_VERSION


def select_queries(connection, per_format: int = 8, *, salt: str = "",
                   excluded_digests: tuple[str, ...] = ()) -> list[dict[str, object]]:
    """Select one representative per shape digest, separately for IES and LDT."""
    if per_format < 1:
        raise ValueError("per_format must be positive")
    sql = """
        WITH distinct_shapes AS (
            SELECT DISTINCT ON (s.feature_digest)
                f.id, f.sha256, f.format, s.feature_digest
            FROM photolab.feature_sets s
            JOIN photolab.photometry_files f ON f.id = s.file_id
            WHERE s.algorithm_version = %s
              AND f.quality_status IN ('valid', 'valid with limitations')
              AND f.format IN ('IES LM-63 / typ C', 'EULUMDAT LDT')
              AND NOT (s.feature_digest = ANY(%s))
            ORDER BY s.feature_digest, f.id
        ), ranked AS (
            SELECT *, row_number() OVER (
                PARTITION BY format ORDER BY md5(feature_digest || %s), id
            ) AS sample_rank
            FROM distinct_shapes
        )
        SELECT r.id, r.sha256, r.format, r.feature_digest,
               b.metadata->>'manufacturString', b.metadata->>'lumcat'
        FROM ranked r
        LEFT JOIN LATERAL (
            SELECT bundle.metadata
            FROM photolab.zip_bundle_assets a
            JOIN photolab.zip_product_bundles bundle ON bundle.id = a.bundle_id
            WHERE a.photometry_file_id = r.id
            ORDER BY a.bundle_id
            LIMIT 1
        ) b ON TRUE
        WHERE r.sample_rank <= %s
        ORDER BY r.format, r.sample_rank
    """
    with connection.cursor() as cursor:
        cursor.execute(sql, (FEATURE_VERSION, list(excluded_digests), salt, per_format))
        return [dict(zip(("file_id", "sha256", "format", "feature_digest",
                          "manufacturer", "catalogue_number"), row))
                for row in cursor.fetchall()]


def _feature_rows(cursor, query_id: int, bucket_0: int, bucket_1: int):
    cursor.execute("""
        SELECT s.file_id, s.feature_digest, s.vector, f.sha256, f.format
        FROM photolab.feature_sets s
        JOIN photolab.photometry_files f ON f.id = s.file_id
        WHERE s.algorithm_version = %s AND s.file_id <> %s
          AND (s.bucket_0 = %s OR s.bucket_1 = %s)
        ORDER BY ((s.bucket_0 = %s)::int + (s.bucket_1 = %s)::int) DESC, s.file_id
        LIMIT 1500
    """, (FEATURE_VERSION, query_id, bucket_0, bucket_1, bucket_0, bucket_1))
    return cursor.fetchall()


def _select_spread(rows, query_vector: np.ndarray, excluded_digests: set[str]):
    """Choose near, middle and distant examples within a bounded LSH pool."""
    unique = {}
    for file_id, digest, vector, sha256, fmt in rows:
        if digest not in excluded_digests and digest not in unique:
            unique[digest] = (file_id, digest, vector, sha256, fmt)
    if len(unique) < 6:
        raise ValueError("Too few distinct indexed candidates for a pilot query")
    ordered = sorted(unique.values(), key=lambda row: (
        float(np.linalg.norm(np.asarray(row[2], dtype=np.float32) - query_vector)), row[0]
    ))
    n = len(ordered)
    positions = [0, 1, n // 2 - 1, n // 2, n - 2, n - 1]
    return [(label, ordered[pos]) for label, pos in zip(
        ("near", "near", "middle", "middle", "pool_edge", "pool_edge"), positions
    )]


def select_candidate_pairs(connection, queries: list[dict[str, object]]) -> list[dict[str, object]]:
    """Create an unlabelled review sheet; distances only select examples."""
    query_digests = {str(row["feature_digest"]) for row in queries}
    result = []
    with connection.cursor() as cursor:
        for query in queries:
            cursor.execute("""
                SELECT vector, bucket_0, bucket_1 FROM photolab.feature_sets
                WHERE file_id = %s AND algorithm_version = %s
            """, (query["file_id"], FEATURE_VERSION))
            feature = cursor.fetchone()
            if feature is None:
                raise ValueError(f"Missing feature for query {query['file_id']}")
            vector, bucket_0, bucket_1 = feature
            candidates = _select_spread(
                _feature_rows(cursor, int(query["file_id"]), bucket_0, bucket_1),
                np.asarray(vector, dtype=np.float32), query_digests,
            )
            for category, (file_id, digest, candidate_vector, sha256, fmt) in candidates:
                cursor.execute("""
                    SELECT b.metadata->>'manufacturString', b.metadata->>'lumcat'
                    FROM photolab.zip_bundle_assets a
                    JOIN photolab.zip_product_bundles b ON b.id = a.bundle_id
                    WHERE a.photometry_file_id = %s ORDER BY a.bundle_id LIMIT 1
                """, (file_id,))
                metadata = cursor.fetchone() or (None, None)
                result.append({
                    "query_file_id": query["file_id"], "query_feature_digest": query["feature_digest"],
                    "query_manufacturer": query["manufacturer"],
                    "query_catalogue_number": query["catalogue_number"],
                    "candidate_file_id": file_id, "candidate_sha256": sha256,
                    "candidate_feature_digest": digest,
                    "candidate_format": fmt, "candidate_manufacturer": metadata[0],
                    "candidate_catalogue_number": metadata[1], "selection_band": category,
                    "screening_distance": round(float(np.linalg.norm(
                        np.asarray(candidate_vector, dtype=np.float32) - np.asarray(vector, dtype=np.float32)
                    )), 6), "human_shape_rating": "", "review_notes": "",
                })
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Export a deterministic ML pilot query sample")
    parser.add_argument("--per-format", type=int, default=8)
    parser.add_argument("--output", type=Path, default=Path("ml_query_sample.csv"))
    parser.add_argument("--pairs-output", type=Path, default=Path("ml_candidate_pairs.csv"))
    args = parser.parse_args()
    with psycopg.connect(database_url(), connect_timeout=5,
                         options="-c default_transaction_read_only=on -c statement_timeout=120000") as connection:
        rows = select_queries(connection, args.per_format)
        pairs = select_candidate_pairs(connection, rows)
    with args.output.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=("file_id", "sha256", "format",
                                               "feature_digest", "manufacturer", "catalogue_number"))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Exported {len(rows)} pilot queries to {args.output}")
    with args.pairs_output.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=pairs[0].keys())
        writer.writeheader()
        writer.writerows(pairs)
    print(f"Exported {len(pairs)} unlabelled candidate pairs to {args.pairs_output}")


if __name__ == "__main__":
    main()
