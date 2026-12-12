"""Read-only audit of expert-rating snapshot parity and measured candidate pools."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def audit(expert_dir: Path, study_dir: Path, output: Path | None = None) -> dict:
    v500 = expert_dir / "ratings_1" / "v000500.csv"
    v501 = expert_dir / "ratings_1" / "v000501.csv"
    pairs_path = expert_dir / "pairs.csv"
    membership_path = expert_dir / "membership_private_v2.json"
    study_report_path = study_dir / "report.json"
    membership = json.loads(membership_path.read_text(encoding="utf-8"))
    report = json.loads(study_report_path.read_text(encoding="utf-8"))
    pairs = list(csv.DictReader(pairs_path.open(encoding="utf-8-sig", newline="")))
    rated = []
    with v501.open(encoding="utf-8-sig", newline="") as handle:
        rated = list(csv.DictReader(handle))
    pair_keys = {(r["query_file_id"], r["candidate_file_id"]) for r in pairs}
    rated_keys = {(r["query_file_id"], r["candidate_file_id"]) for r in rated}
    if len(pair_keys) != 500 or len(rated_keys) != 500 or pair_keys != rated_keys:
        raise ValueError("The approved ratings do not cover the frozen 500 pairs exactly")
    if membership.get("pairs_sha256") != _sha(pairs_path):
        raise ValueError("Frozen membership does not match the pairs")
    if _sha(v500) != _sha(v501):
        raise ValueError("v000500 and approved v000501 differ; saved metrics need targeted recomputation")
    if report.get("expert_ratings", {}).get("ratings_sha256") != _sha(v501):
        raise ValueError("Autoencoder report is not tied to the approved ratings snapshot")
    expert_metrics = report.get("expert_ratings", {}).get("metrics", [])
    if len(expert_metrics) != 3 or any(m.get("rated_pairs_covered") != 500 for m in expert_metrics):
        raise ValueError("Stored embedding metrics do not cover all 500 pairs")
    retrieval_rows = list(csv.DictReader((study_dir / "retrieval_per_query.csv").open(encoding="utf-8-sig", newline="")))
    retrieved = {}
    for method in ("pca32", "fourier_pca32", "autoencoder32"):
        counts = [int(r["candidate_pool"]) for r in retrieval_rows if r["method"] == method]
        if len(counts) != report.get("validation_queries"):
            raise ValueError("Candidate-pool rows do not cover the validation query list")
        retrieved[method] = {"query_count": len(counts), "min": min(counts),
                             "median": sorted(counts)[len(counts)//2], "max": max(counts)}
    result = {
        "scope": "read-only snapshot and coverage audit; no model training or rating rows emitted",
        "pair_count": len(pairs), "approved_rating_count": len(rated),
        "v500_v501_byte_identical": True,
        "v500_sha256": _sha(v500), "v501_sha256": _sha(v501),
        "pairs_sha256": _sha(pairs_path), "membership_sha256": _sha(membership_path),
        "autoencoder_report_sha256": _sha(study_report_path),
        "embedding_metric_coverage": {m["method"]: m["rated_pairs_covered"] for m in expert_metrics},
        "frozen_candidate_pool_membership_counts": membership["counts"],
        "retrieval_comparison_actual_pools": retrieved,
        "expert_metrics": [{k: m[k] for k in ("method", "rated_pairs_covered", "mean_within_query_spearman",
                                               "queries_with_defined_spearman", "pairwise_auc_rating_ge_2")}
                           for m in expert_metrics],
    }
    if output is not None:
        output.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expert-dir", type=Path, required=True)
    parser.add_argument("--study-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.expert_dir, args.study_dir, args.output), indent=2))


if __name__ == "__main__":
    main()
