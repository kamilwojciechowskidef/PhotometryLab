"""Audit overlap between two reviewed samples using local snapshots only."""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path

import numpy as np

from .features import FEATURE_DIMENSIONS
from .ml_candidate_policy import product_key
from .ml_groups import NEAR_DUPLICATE_RADIUS
from .ml_review import load_pairs
from .ml_snapshot import digest_json, file_hash
from .ml_test_sample import _scores


def load_sample(snapshot_path: Path, pairs_path: Path):
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    if snapshot.get("schema_version") != 1 or snapshot.get("pairs_sha256") != file_hash(pairs_path):
        raise ValueError("Snapshot version or pair file checksum mismatch")
    pairs = load_pairs(pairs_path)
    pair_ids = {int(row[name]) for row in pairs for name in ("query_file_id", "candidate_file_id")}
    expected = {int(i) for i in snapshot["expected"]}
    records = {int(i): row for i, row in snapshot["records"].items()}
    if set(records) != expected or set(records) != pair_ids:
        raise ValueError("Snapshot contains missing or unexpected sample records")
    keys = defaultdict(set)
    for pair in pairs:
        for side in ("query", "candidate"):
            key = product_key({"manufacturer": pair.get(side + "_manufacturer"),
                               "catalogue_number": pair.get(side + "_catalogue_number")})
            if key is not None:
                keys[int(pair[side + "_file_id"])].add(key)
    for file_id, row in records.items():
        vector = np.asarray(row.get("feature_vector"), dtype=np.float64)
        if (row.get("feature_version") != snapshot.get("feature_version") or
                vector.shape != (FEATURE_DIMENSIONS,) or not np.isfinite(vector).all() or
                not np.any(vector) or not row.get("sha256") or not row.get("feature_digest") or
                digest_json(row["feature_vector"]) != row.get("feature_vector_sha256") or
                row.get("photometry") is None or
                digest_json(row["photometry"]) != row.get("photometry_sha256")):
            raise ValueError(f"Invalid or incomplete snapshot record {file_id}")
    return snapshot, records, keys


def audit(first, second, *, radius=NEAR_DUPLICATE_RADIUS):
    first_snapshot, left, left_keys = first
    second_snapshot, right, right_keys = second
    if (not np.isfinite(radius) or radius <= 0 or
            first_snapshot.get("feature_version") != second_snapshot.get("feature_version")):
        raise ValueError("Invalid threshold or incompatible feature versions")
    left_ids, right_ids = sorted(left), sorted(right)
    right_rows = [(i, right[i]["feature_digest"], right[i]["feature_vector"], None, None)
                  for i in right_ids]
    overlaps = []
    near_pairs = []
    for left_id in left_ids:
        lrow = left[left_id]
        distances, _ = _scores(lrow["feature_vector"], right_rows)
        for pos, right_id in enumerate(right_ids):
            rrow = right[right_id]
            reasons = []
            if left_id == right_id:
                reasons.append("file_id")
            if lrow["sha256"] == rrow["sha256"]:
                reasons.append("sha256")
            if lrow["feature_digest"] == rrow["feature_digest"]:
                reasons.append("feature_digest")
            if left_keys[left_id] & right_keys[right_id]:
                reasons.append("known_product")
            if reasons:
                overlaps.append({"left_file_id": left_id, "right_file_id": right_id,
                                 "reasons": reasons})
            if distances[pos] <= radius:
                near_pairs.append({"left_file_id": left_id, "right_file_id": right_id,
                                   "rotation_aligned_distance": float(distances[pos])})
    return {"radius": radius, "distance": "weighted L2 minimum over 36 cyclic C rotations",
            "left_records": len(left_ids), "right_records": len(right_ids),
            "left_missing_product_key": sum(not left_keys[i] for i in left_ids),
            "right_missing_product_key": sum(not right_keys[i] for i in right_ids),
            "left_multiple_product_keys": sum(len(left_keys[i]) > 1 for i in left_ids),
            "right_multiple_product_keys": sum(len(right_keys[i]) > 1 for i in right_ids),
            "left_historical_mismatches": len(first_snapshot.get("historical_mismatches", [])),
            "right_historical_mismatches": len(second_snapshot.get("historical_mismatches", [])),
            "identity_or_product_overlaps": overlaps, "near_shape_pairs": near_pairs}


def run(left_snapshot: Path, left_pairs: Path, right_snapshot: Path, right_pairs: Path,
        output: Path, *, radius=NEAR_DUPLICATE_RADIUS):
    if output.exists():
        raise FileExistsError(output)
    first = load_sample(left_snapshot, left_pairs)
    second = load_sample(right_snapshot, right_pairs)
    report = audit(first, second, radius=radius)
    report.update({"schema_version": 1, "created_at_utc": datetime.now(timezone.utc).isoformat(),
                   "left_snapshot_sha256": file_hash(left_snapshot),
                   "right_snapshot_sha256": file_hash(right_snapshot),
                   "left_pairs_sha256": file_hash(left_pairs),
                   "right_pairs_sha256": file_hash(right_pairs),
                   "code_sha256": {name: file_hash(Path(__file__).parent / name) for name in
                                   ("ml_review_independence.py", "ml_test_sample.py", "ml_snapshot.py",
                                    "ml_candidate_policy.py", "ml_groups.py", "ml_review.py")},
                   "numpy_version": np.__version__,
                   "feature_version": first[0]["feature_version"],
                   "scope": "offline snapshot state, not verified historical photometry or current database"})
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2, allow_nan=False)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("left-snapshot", "left-pairs", "right-snapshot", "right-pairs", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    report = run(args.left_snapshot, args.left_pairs, args.right_snapshot, args.right_pairs, args.output)
    print(json.dumps({"left_records": report["left_records"], "right_records": report["right_records"],
                      "identity_or_product_overlaps": len(report["identity_or_product_overlaps"]),
                      "near_shape_pairs": len(report["near_shape_pairs"])}))


if __name__ == "__main__":
    main()
