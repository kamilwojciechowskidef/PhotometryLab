"""Read-only latency and duplicate audit of the actual PostgreSQL LSH query."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from time import perf_counter

import numpy as np
import psycopg

from .database import database_url
from .features import FEATURE_VERSION, feature_buckets
from .ml_pipeline import load_index


def _query(connection, buckets, limit):
    conditions = " OR ".join(f"bucket_{i} = %s" for i in range(8))
    score = " + ".join(f"(bucket_{i} = %s)::int" for i in range(8))
    with connection.cursor() as cursor:
        cursor.execute(f"""
            SELECT file_id, feature_digest FROM photolab.feature_sets
            WHERE algorithm_version = %s AND ({conditions})
            ORDER BY ({score}) DESC, file_id LIMIT %s
        """, (FEATURE_VERSION, *buckets, *buckets, limit))
        return cursor.fetchall()


def audit(connection, arrays, *, query_count: int = 30, limit: int = 100):
    """Use frozen validation query vectors; never read the test set."""
    if query_count < 1 or not 1 <= limit <= 20000:
        raise ValueError("Invalid query count or candidate limit")
    ids = arrays["file_ids"]
    validation = np.flatnonzero(np.isin(ids, arrays["validation_ids"]))
    if len(validation) < query_count:
        raise ValueError("Too few validation queries")
    queries = validation[np.linspace(0, len(validation) - 1, query_count, dtype=int)]
    rows = []
    for pos in queries:
        start = perf_counter()
        found = _query(connection, feature_buckets(arrays["vectors"][pos]), limit)
        seconds = perf_counter() - start
        digests = [str(row[1]).strip() for row in found]
        rows.append({"query_file_id": int(ids[pos]), "returned": len(found),
                     "unique_feature_digests": len(set(digests)),
                     "self_present": any(int(row[0]) == int(ids[pos]) for row in found),
                     "seconds": seconds})
    return rows


def main():
    parser = argparse.ArgumentParser(description="Audit real PostgreSQL LSH lookup read-only")
    parser.add_argument("--artifact", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--query-count", type=int, default=30)
    parser.add_argument("--limit", type=int, default=100)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    metadata, arrays = load_index(args.artifact)
    with psycopg.connect(database_url(), connect_timeout=5,
                         options="-c default_transaction_read_only=on -c statement_timeout=20000") as connection:
        rows = audit(connection, arrays, query_count=args.query_count, limit=args.limit)
    args.output.mkdir(parents=True)
    with (args.output / "per_query.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    report = {"feature_version": metadata["feature_version"],
              "query_count": len(rows), "candidate_limit": args.limit,
              "median_seconds": float(np.median([row["seconds"] for row in rows])),
              "p95_seconds": float(np.quantile([row["seconds"] for row in rows], 0.95)),
              "median_unique_digests": float(np.median([row["unique_feature_digests"] for row in rows])),
              "min_unique_digests": min(row["unique_feature_digests"] for row in rows),
              "self_present_queries": sum(row["self_present"] for row in rows),
              "scope": "read-only PostgreSQL bucket query; excludes connection, feature extraction and exact reranking"}
    (args.output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
