"""Compare reviewed-sample snapshots and recompute saved features offline."""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np

from .features import FEATURE_VERSION, build_feature
from .ml_snapshot import compare_snapshots, file_hash
from .storage import photometry_from_data


def load_snapshot(path: Path):
    snapshot = json.loads(path.read_text(encoding="utf-8"))
    if compare_snapshots(snapshot, snapshot):
        raise ValueError("Snapshot has invalid content hashes")
    if set(snapshot["expected"]) != set(snapshot["records"]):
        raise ValueError("Snapshot has missing or unexpected records")
    return snapshot


def audit(before: dict, after: dict):
    if before.get("feature_version") != FEATURE_VERSION or after.get("feature_version") != FEATURE_VERSION:
        raise ValueError("Snapshot feature version differs from current implementation")
    changes = compare_snapshots(before, after)
    old = {int(i): r for i, r in before["records"].items()}
    new = {int(i): r for i, r in after["records"].items()}
    field_counts = Counter()
    entries = []
    recomputed = Counter()
    for file_id in sorted(new):
        current = new[file_id]
        previous = old.get(file_id)
        changed_fields = []
        if previous is not None and previous.get("photometry") is not None and current.get("photometry") is not None:
            a, b = previous["photometry"], current["photometry"]
            changed_fields = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
            field_counts.update(changed_fields)
        result = {"file_id": file_id, "photometry_changed_fields": changed_fields}
        try:
            if current.get("feature_version") != FEATURE_VERSION or current.get("photometry") is None:
                raise ValueError("Missing photometry or incompatible feature")
            expected_vector = np.asarray(current["feature_vector"], dtype=np.float32)
            feature = build_feature(photometry_from_data(current["photometry"]))
            if expected_vector.shape != feature.vector.shape or not np.isfinite(expected_vector).all():
                raise ValueError("Invalid stored feature vector")
            vector_matches = bool(np.array_equal(feature.vector, expected_vector))
            digest_matches = feature.digest == current.get("feature_digest")
            result.update({"status": "match" if vector_matches and digest_matches else "mismatch",
                           "vector_matches": vector_matches, "digest_matches": digest_matches,
                           "max_absolute_difference": float(np.max(np.abs(feature.vector - expected_vector)))})
        except (ValueError, TypeError, KeyError) as error:
            result.update({"status": "error", "error": str(error)})
        recomputed[result["status"]] += 1
        entries.append(result)
    return {"scope": "offline snapshot comparison and current-code feature recomputation",
            "before_captured_at_utc": before.get("captured_at_utc"),
            "after_captured_at_utc": after.get("captured_at_utc"),
            "before_historical_mismatches": len(before.get("historical_mismatches", [])),
            "after_historical_mismatches": len(after.get("historical_mismatches", [])),
            "record_count": len(new), "changes": changes,
            "changed_record_count": len({x["file_id"] for x in changes if "file_id" in x}),
            "changed_snapshot_fields": dict(Counter(x["field"] for x in changes)),
            "changed_photometry_fields": dict(sorted(field_counts.items())),
            "feature_recompute_status": dict(recomputed), "records": entries}


def run(before_path: Path, after_path: Path, output: Path):
    if output.exists():
        raise FileExistsError(output)
    before, after = load_snapshot(before_path), load_snapshot(after_path)
    report = audit(before, after)
    report.update({"schema_version": 1, "before_snapshot_sha256": file_hash(before_path),
                   "after_snapshot_sha256": file_hash(after_path),
                   "code_sha256": {name: file_hash(Path(__file__).parent / name) for name in
                                   ("ml_snapshot_audit.py", "ml_snapshot.py", "storage.py",
                                    "features.py", "analysis.py", "models.py")},
                   "feature_version": FEATURE_VERSION, "numpy_version": np.__version__})
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2, allow_nan=False)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--after", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = run(args.before, args.after, args.output)
    print(json.dumps({key: report[key] for key in ("record_count", "changed_record_count",
          "changed_snapshot_fields", "changed_photometry_fields", "feature_recompute_status")}))


if __name__ == "__main__":
    main()
