"""Inspect retrieval recall by photometry format and quality on frozen queries."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from .ml_split import _digest


def subgroup_summary(export: Path, per_query: Path):
    manifest = json.loads((export / "manifest.json").read_text(encoding="utf-8"))
    metadata_file = export / "metadata.jsonl"
    if _digest(metadata_file) != manifest["metadata_sha256"]:
        raise ValueError("Export metadata checksum mismatch")
    metadata = {int(row["file_id"]): row for row in
                (json.loads(line) for line in metadata_file.open(encoding="utf-8"))}
    with per_query.open(encoding="utf-8", newline="") as handle:
        records = list(csv.DictReader(handle))
    if not records:
        raise ValueError("Empty retrieval results")
    groups = {}
    for row in records:
        item = metadata.get(int(row["query_file_id"]))
        if item is None:
            raise ValueError("Retrieval query missing from export")
        for field in ("format", "quality_status"):
            key = (row["method"], int(row["candidate_pool"]), field, item[field])
            groups.setdefault(key, []).append(row)
    return [{"method": method, "candidate_pool": pool, "group_field": field,
             "group_value": value, "queries": len(rows),
             "mean_recall_top_k": float(np.mean([float(r["candidate_recall_top_k"]) for r in rows])),
             "min_retrieved_candidates": min(int(r["retrieved_candidates"]) for r in rows)}
            for (method, pool, field, value), rows in sorted(groups.items())]


def main():
    parser = argparse.ArgumentParser(description="Audit retrieval recall by format and quality")
    parser.add_argument("--export", type=Path, required=True)
    parser.add_argument("--per-query", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    rows = subgroup_summary(args.export, args.per_query)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(f"Saved {len(rows)} subgroup rows to {args.output}")


if __name__ == "__main__":
    main()
