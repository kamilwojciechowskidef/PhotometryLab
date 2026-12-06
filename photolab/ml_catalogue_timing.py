"""Read-only end-to-end timing of LSH catalogue ranking on validation queries."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from .analysis import compare
from .database import database_url, load_stored_photometries
from .indexing import candidate_file_ids
from .ml_pipeline import load_index


def measure_query(url: str, query_id: int, *, candidates: int = 100, result_limit: int = 10) -> dict:
    if not 1 <= result_limit <= candidates <= 20000:
        raise ValueError("Invalid candidate or result limit")
    start = perf_counter()
    reference = load_stored_photometries(url, [query_id])[query_id]
    reference_seconds = perf_counter() - start
    start = perf_counter()
    _, ids = candidate_file_ids(url, reference, max_candidates=candidates, unique_shapes=True)
    lookup_seconds = perf_counter() - start
    start = perf_counter()
    loaded = load_stored_photometries(url, ids)
    load_seconds = perf_counter() - start
    start = perf_counter()
    ranked = [(file_id, compare(reference, item)) for file_id, item in loaded.items()]
    ranked.sort(key=lambda row: (row[1].rmse, -row[1].cosine, row[0]))
    rerank_seconds = perf_counter() - start
    return {"query_file_id": query_id, "retrieved_ids": len(ids),
            "loaded_photometries": len(loaded), "result_count": min(len(ranked), result_limit),
            "reference_seconds": reference_seconds, "lookup_seconds": lookup_seconds,
            "load_seconds": load_seconds, "rerank_seconds": rerank_seconds,
            "total_seconds": reference_seconds + lookup_seconds + load_seconds + rerank_seconds}


def main():
    parser = argparse.ArgumentParser(description="Time complete LSH catalogue search on validation queries")
    parser.add_argument("--artifact", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--query-count", type=int, default=20)
    parser.add_argument("--candidates", type=int, default=100)
    parser.add_argument("--result-limit", type=int, default=10)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    _, arrays = load_index(args.artifact)
    validation = np.flatnonzero(np.isin(arrays["file_ids"], arrays["validation_ids"]))
    if args.query_count < 1 or len(validation) < args.query_count:
        raise ValueError("Too few validation queries")
    positions = validation[np.linspace(0, len(validation) - 1, args.query_count, dtype=int)]
    url = database_url()
    rows = [measure_query(url, int(arrays["file_ids"][pos]), candidates=args.candidates,
                          result_limit=args.result_limit) for pos in positions]
    args.output.mkdir(parents=True)
    with (args.output / "per_query.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    report = {"query_count": len(rows), "candidates": args.candidates,
              "result_limit": args.result_limit,
              "median_total_seconds": float(np.median([row["total_seconds"] for row in rows])),
              "p95_total_seconds": float(np.quantile([row["total_seconds"] for row in rows], 0.95)),
              "median_lookup_seconds": float(np.median([row["lookup_seconds"] for row in rows])),
              "median_load_seconds": float(np.median([row["load_seconds"] for row in rows])),
              "median_rerank_seconds": float(np.median([row["rerank_seconds"] for row in rows])),
              "min_loaded_photometries": min(row["loaded_photometries"] for row in rows),
              "scope": "read-only local catalogue search; includes PostgreSQL connections and exact comparison; excludes UI rendering"}
    (args.output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
