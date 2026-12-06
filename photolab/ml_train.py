"""Offline training command for a bounded, deduplicated database sample."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import psycopg

from .database import database_url
from .features import FEATURE_VERSION
from .ml_pipeline import fit_index, save_index


def load_training_sample(connection, limit: int):
    if not 100 <= limit <= 20_000:
        raise ValueError("Sample size must be between 100 and 20,000")
    with connection.cursor() as cursor:
        cursor.execute("""
            WITH sampled AS (
                SELECT DISTINCT ON (s.feature_digest)
                    s.file_id, s.feature_digest, s.vector
                FROM photolab.feature_sets s
                JOIN photolab.photometry_files f ON f.id = s.file_id
                WHERE s.algorithm_version = %s
                  AND f.quality_status IN ('valid', 'valid with limitations')
                  AND left(md5(s.file_id::text || 'ml-train-v1'), 3)
                      IN ('000','001','002','003','004','005','006','007',
                          '008','009','00a','00b','00c','00d','00e','00f')
                ORDER BY s.feature_digest, s.file_id
            )
            SELECT file_id, feature_digest, vector FROM sampled
            ORDER BY md5(feature_digest || 'ml-train-v1'), file_id LIMIT %s
        """, (FEATURE_VERSION, limit))
        rows = cursor.fetchall()
    if len(rows) < limit:
        raise ValueError(f"Only {len(rows)} qualified unique shapes available")
    return (np.asarray([row[0] for row in rows], dtype=np.int64),
            [row[1] for row in rows],
            np.asarray([row[2] for row in rows], dtype=np.float32))


def main():
    parser = argparse.ArgumentParser(description="Train a versioned PCA hybrid index offline")
    parser.add_argument("--sample-size", type=int, default=2000)
    parser.add_argument("--components", type=int, default=32)
    parser.add_argument("--output", type=Path, default=Path("experiments/runs/pca32-v1"))
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"Artifact directory exists: {args.output}")
    with psycopg.connect(database_url(), connect_timeout=5,
                         options="-c default_transaction_read_only=on -c statement_timeout=120000") as connection:
        ids, digests, vectors = load_training_sample(connection, args.sample_size)
    arrays = fit_index(ids, digests, vectors, components=args.components)
    save_index(args.output, arrays, source="local PostgreSQL feature_sets; ml-train-v1 sample")
    print(f"Saved {len(ids)} unique shapes and PCA-{args.components} to {args.output}")
    print(f"Validation reconstruction RMSE: {float(arrays['validation_reconstruction_rmse']):.6g}")


if __name__ == "__main__":
    main()
