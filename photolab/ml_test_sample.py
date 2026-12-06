"""Frozen, unlabelled holdout sample drawn from several retrieval strategies."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import numpy as np
import psycopg

from .database import database_url
from .features import FEATURE_VERSION
from .ml_review import load_pairs
from .ml_sample import _feature_rows, select_queries


SEED = "holdout-2026-12-06-v1"


def _scores(query_vector, rows):
    """Rotation-aligned weighted RMSE and cosine on saved 36 × 19 vectors."""
    vectors = np.asarray([row[2] for row in rows], dtype=np.float32)
    query = np.asarray(query_vector, dtype=np.float32).reshape(36, 19)
    rotations = np.asarray([np.roll(query, step, axis=0).reshape(-1)
                            for step in range(36)], dtype=np.float32)
    best_dot = (rotations @ vectors.T).max(axis=0)
    query_sq = float(np.sum(query * query))
    candidate_sq = np.sum(vectors * vectors, axis=1)
    rmse = np.sqrt(np.maximum(0, query_sq + candidate_sq - 2 * best_dot))
    # Subtracting nearly equal squared norms loses precision for near duplicates.
    # Recalculate only these candidates from their residuals to keep large pools cheap.
    for index in np.flatnonzero(rmse < 1e-3):
        delta = rotations - vectors[index]
        rmse[index] = float(np.sqrt(np.min(np.sum(delta.astype(np.float64) ** 2, axis=1))))
    cosine = np.clip(best_dot / np.sqrt(query_sq * candidate_sq), -1.0, 1.0)
    return rmse, cosine


def _global_pool(cursor):
    cursor.execute("""
        SELECT s.file_id, s.feature_digest, s.vector, f.sha256, f.format
        FROM photolab.feature_sets s
        JOIN photolab.photometry_files f ON f.id = s.file_id
        WHERE s.algorithm_version = %s
          AND left(md5(s.file_id::text || %s), 3) IN ('000','001','002','003')
          AND f.quality_status IN ('valid', 'valid with limitations')
        ORDER BY s.file_id
    """, (FEATURE_VERSION, SEED))
    return cursor.fetchall()


def _metadata(cursor, file_id):
    cursor.execute("""
        SELECT b.metadata->>'manufacturString', b.metadata->>'lumcat'
        FROM photolab.zip_bundle_assets a
        JOIN photolab.zip_product_bundles b ON b.id = a.bundle_id
        WHERE a.photometry_file_id = %s ORDER BY a.bundle_id LIMIT 1
    """, (file_id,))
    return cursor.fetchone() or (None, None)


def _choose(query, query_vector, global_rows, lsh_rows, excluded, cursor):
    selected = []
    seen = set(excluded)

    def add(rows, order, group, count):
        for i in order:
            file_id, digest, vector, sha256, fmt = rows[int(i)]
            if digest in seen or int(file_id) == int(query["file_id"]):
                continue
            manufacturer, catalogue = _metadata(cursor, file_id)
            if (manufacturer and catalogue and manufacturer == query["manufacturer"]
                    and catalogue == query["catalogue_number"]):
                continue
            seen.add(digest)
            selected.append({
                "query_file_id": query["file_id"],
                "query_feature_digest": query["feature_digest"],
                "query_manufacturer": query["manufacturer"],
                "query_catalogue_number": query["catalogue_number"],
                "candidate_file_id": file_id, "candidate_sha256": sha256,
                "candidate_feature_digest": digest, "candidate_format": fmt,
                "candidate_manufacturer": manufacturer,
                "candidate_catalogue_number": catalogue,
                "selection_band": group, "human_shape_rating": "", "review_notes": "",
            })
            if sum(item["selection_band"] == group for item in selected) == count:
                return
        raise ValueError(f"Too few distinct candidates in group {group}")

    rmse, cosine = _scores(query_vector, global_rows)
    add(global_rows, np.argsort(rmse, kind="stable"), "rmse", 2)
    add(global_rows, np.argsort(-cosine, kind="stable"), "cosine", 2)
    lsh_rmse, _ = _scores(query_vector, lsh_rows)
    add(lsh_rows, np.argsort(lsh_rmse, kind="stable"), "lsh", 2)
    rng = np.random.default_rng(int(query["file_id"]))
    add(global_rows, rng.permutation(len(global_rows)), "random_control", 2)
    return selected


def build_sample(connection, pilot_pairs, per_format=8):
    excluded = {digest for row in pilot_pairs for digest in (
        row["query_feature_digest"], row["candidate_feature_digest"])}
    queries = select_queries(connection, per_format, salt=SEED,
                             excluded_digests=tuple(sorted(excluded)))
    excluded.update(str(row["feature_digest"]) for row in queries)
    with connection.cursor() as cursor:
        global_rows = _global_pool(cursor)
        if len(global_rows) < 100:
            raise ValueError("Global control pool is too small")
        pairs = []
        for query in queries:
            cursor.execute("""
                SELECT vector, bucket_0, bucket_1 FROM photolab.feature_sets
                WHERE file_id = %s AND algorithm_version = %s
            """, (query["file_id"], FEATURE_VERSION))
            vector, bucket_0, bucket_1 = cursor.fetchone()
            lsh_rows = _feature_rows(cursor, int(query["file_id"]), bucket_0, bucket_1)
            pairs.extend(_choose(query, vector, global_rows, lsh_rows, excluded, cursor))
    return queries, pairs, len(global_rows)


def _write_csv(path, rows):
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite frozen sample: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description="Build an unlabelled holdout review sample")
    parser.add_argument("--pilot-pairs", type=Path, default=Path("benchmark/ml_candidate_pairs.csv"))
    parser.add_argument("--per-format", type=int, default=8)
    parser.add_argument("--queries-output", type=Path, default=Path("benchmark/ml_holdout_queries.csv"))
    parser.add_argument("--pairs-output", type=Path, default=Path("benchmark/ml_holdout_pairs.csv"))
    args = parser.parse_args()
    if args.queries_output.exists() or args.pairs_output.exists():
        raise FileExistsError("Holdout files already exist; refusing to overwrite them")
    pilot = load_pairs(args.pilot_pairs)
    with psycopg.connect(database_url(), connect_timeout=5,
                         options="-c default_transaction_read_only=on -c statement_timeout=120000") as connection:
        queries, pairs, pool_size = build_sample(connection, pilot, args.per_format)
    _write_csv(args.queries_output, queries)
    _write_csv(args.pairs_output, pairs)
    print(f"Exported {len(queries)} queries and {len(pairs)} pairs; independent pool: {pool_size} records")


if __name__ == "__main__":
    main()
