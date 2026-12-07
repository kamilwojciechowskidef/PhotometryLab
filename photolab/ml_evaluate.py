"""Evaluate three rankings only within the human-rated holdout candidate pools."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
import psycopg
from sklearn.decomposition import PCA

from .database import database_url
from .features import FEATURE_VERSION
from .ml_review import load_pairs, load_reviews, pair_key
from .ml_snapshot import capture, compare_snapshots
from .ml_test_sample import _scores, SEED


def ranking_metrics(ratings: list[int], order: np.ndarray, k: int) -> dict[str, float]:
    """Precision at a pilot-defined threshold and graded nDCG within one pool."""
    scores = np.asarray(ratings, dtype=int)
    if not 1 <= k <= len(scores) or sorted(order.tolist()) != list(range(len(scores))):
        raise ValueError("Invalid ranking or k")
    chosen = scores[order[:k]]
    precision = float(np.mean(chosen >= 2))
    discount = 1 / np.log2(np.arange(2, k + 2))
    actual = float(np.sum((2 ** chosen - 1) * discount))
    ideal = float(np.sum((2 ** np.sort(scores)[::-1][:k] - 1) * discount))
    return {f"precision@{k}": precision, f"ndcg@{k}": actual / ideal if ideal else 0.0}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def evaluate(connection, pairs, reviews):
    groups = defaultdict(list)
    for row in pairs:
        groups[row["query_file_id"]].append(row)
    ids = {int(row["query_file_id"]) for row in pairs} | {
        int(row["candidate_file_id"]) for row in pairs}
    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT file_id, vector FROM photolab.feature_sets
            WHERE algorithm_version = %s AND file_id = ANY(%s)
        """, (FEATURE_VERSION, sorted(ids)))
        features = {file_id: np.asarray(vector, dtype=np.float32)
                    for file_id, vector in cursor.fetchall()}
        if set(features) != ids:
            raise ValueError("Holdout feature set is incomplete")
        excluded = list({row["query_feature_digest"] for row in pairs} |
                        {row["candidate_feature_digest"] for row in pairs})
        cursor.execute("""
            SELECT vector FROM photolab.feature_sets
            WHERE algorithm_version = %s
              AND left(md5(file_id::text || %s), 3) IN ('004','005','006','007')
              AND NOT (feature_digest = ANY(%s))
            ORDER BY file_id LIMIT 1600
        """, (FEATURE_VERSION, SEED, excluded))
        training = np.asarray([row[0] for row in cursor.fetchall()], dtype=np.float32)
    if len(training) < 100:
        raise ValueError("Independent PCA training pool is too small")
    pca = PCA(n_components=16, svd_solver="randomized", random_state=42).fit(training)
    embedded = {file_id: pca.transform(vector.reshape(1, -1))[0]
                for file_id, vector in features.items()}

    results = []
    for query_id, rows in groups.items():
        query = features[int(query_id)]
        candidates = [(int(row["candidate_file_id"]), row["candidate_feature_digest"],
                       features[int(row["candidate_file_id"])], None, None) for row in rows]
        rmse, cosine = _scores(query, candidates)
        pca_distance = np.asarray([
            np.linalg.norm(embedded[int(query_id)] - embedded[int(row["candidate_file_id"])])
            for row in rows
        ])
        ratings = [int(reviews[pair_key(row)]["human_shape_rating"]) for row in rows]
        for method, order in (
            ("rmse", np.argsort(rmse, kind="stable")),
            ("cosine", np.argsort(-cosine, kind="stable")),
            ("pca16", np.argsort(pca_distance, kind="stable")),
        ):
            result = {"query_file_id": query_id, "method": method,
                      "relevant_in_pool": sum(rating >= 2 for rating in ratings)}
            for k in (1, 3, 5):
                result.update(ranking_metrics(ratings, order, k))
            results.append(result)
    return results, len(training), float(pca.explained_variance_ratio_.sum())


def main():
    parser = argparse.ArgumentParser(description="Evaluate rankings within rated holdout pools")
    parser.add_argument("--pairs", type=Path, default=Path("benchmark/ml_holdout_pairs.csv"))
    parser.add_argument("--ratings", type=Path, default=Path("benchmark/ml_holdout_ratings_frozen.csv"))
    parser.add_argument("--queries", type=Path, default=Path("benchmark/ml_holdout_queries.csv"))
    parser.add_argument("--snapshot", type=Path, required=True,
                        help="Previously captured snapshot with no historical mismatches")
    parser.add_argument("--output", type=Path, default=Path("benchmark/ml_holdout_evaluation.json"))
    args = parser.parse_args()
    pairs = load_pairs(args.pairs)
    reviews = load_reviews(args.ratings, pairs)
    if len(reviews) != len(pairs):
        raise ValueError("All holdout pairs must be rated before evaluation")
    saved = json.loads(args.snapshot.read_text(encoding="utf-8"))
    with psycopg.connect(database_url(), connect_timeout=5,
                         options="-c default_transaction_read_only=on -c statement_timeout=120000") as connection:
        current = capture(connection, args.pairs, args.queries)
        changes = compare_snapshots(saved, current)
        if changes or saved.get("historical_mismatches") or current["historical_mismatches"]:
            raise ValueError("Snapshot mismatch or historical inconsistency; evaluation stopped")
        rows, training_size, variance = evaluate(connection, pairs, reviews)
    methods = sorted({row["method"] for row in rows})
    metrics = [key for key in rows[0] if key.startswith(("precision@", "ndcg@"))]
    summary = {method: {metric: float(np.mean([row[metric] for row in rows
                         if row["method"] == method])) for metric in metrics} for method in methods}
    result = {"scope": "ranking within 8 rated candidates per query, not full catalogue",
              "positive_threshold": 2, "feature_version": FEATURE_VERSION,
              "pca_components": 16, "pca_random_state": 42,
              "pca_training_size": training_size, "pca_explained_variance_sum": variance,
              "pairs_sha256": _sha(args.pairs), "ratings_sha256": _sha(args.ratings),
              "snapshot_sha256": _sha(args.snapshot),
              "summary": summary, "per_query": rows}
    if args.output.exists():
        raise FileExistsError(f"Evaluation output already exists: {args.output}")
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"summary": summary, "pca_training_size": training_size}, indent=2))


if __name__ == "__main__":
    main()
