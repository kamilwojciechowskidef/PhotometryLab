"""Read-only audit of the frozen PCA sample and its train/validation split."""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np
import psycopg
from sklearn.neighbors import NearestNeighbors

from .database import database_url
from .features import FEATURE_VERSION
from .ml_pipeline import load_index


def catalogue_population(connection) -> dict:
    """Count qualified, feature-bearing file rows without loading their vectors."""
    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT f.format, f.quality_status, count(*)
            FROM photolab.feature_sets s
            JOIN photolab.photometry_files f ON f.id = s.file_id
            WHERE s.algorithm_version = %s
              AND f.quality_status IN ('valid', 'valid with limitations')
            GROUP BY f.format, f.quality_status
        """, (FEATURE_VERSION,))
        rows = cursor.fetchall()
    by_format = Counter()
    by_quality = Counter()
    for file_format, quality, count in rows:
        by_format[file_format or "unknown"] += int(count)
        by_quality[quality] += int(count)
    return {"file_rows": sum(by_format.values()), "format": dict(by_format),
            "quality_status": dict(by_quality)}


def population_comparison(sample: dict, population: dict) -> dict:
    """Show percentage-point gaps; distinguish sampled shapes from file rows."""
    total = int(population["file_rows"])
    sampled = int(sample["size"])
    if total <= 0 or sampled <= 0:
        raise ValueError("Population and sample must be nonempty")
    return {
        field: {key: {
            "sample_percent": 100 * sample[field].get(key, 0) / sampled,
            "catalogue_file_percent": 100 * population[field].get(key, 0) / total,
            "difference_percentage_points": 100 * (sample[field].get(key, 0) / sampled
                                                    - population[field].get(key, 0) / total),
        } for key in sorted(set(sample[field]) | set(population[field]))}
        for field in ("format", "quality_status")
    }


def summarize(arrays: dict, rows: list[tuple]) -> dict:
    ids = [int(value) for value in arrays["file_ids"]]
    metadata = {int(row[0]): row[1:] for row in rows}
    if len(metadata) != len(ids) or set(metadata) != set(ids):
        raise ValueError("Database metadata does not match the saved sample")
    train = set(map(int, arrays["training_ids"]))
    validation = set(map(int, arrays["validation_ids"]))
    if train & validation or train | validation != set(ids):
        raise ValueError("Saved train/validation split is inconsistent")
    counts = {}
    for label, selection in (("all", set(ids)), ("train", train), ("validation", validation)):
        selected = [metadata[i] for i in ids if i in selection]
        counts[label] = {
            "size": len(selected),
            "format": dict(Counter(row[0] or "unknown" for row in selected)),
            "quality_status": dict(Counter(row[1] or "unknown" for row in selected)),
            "manufacturer_metadata_present": sum(bool(row[2] and str(row[2]).strip()) for row in selected),
            "catalogue_number_metadata_present": sum(bool(row[3] and str(row[3]).strip()) for row in selected),
        }
    product_keys = {}
    for file_id in ids:
        _, _, manufacturer, number = metadata[file_id]
        if manufacturer and number:
            key = (str(manufacturer).strip().casefold(), str(number).strip().casefold())
            product_keys.setdefault(key, set()).add("train" if file_id in train else "validation")
    x = np.asarray(arrays["vectors"], dtype=np.float32)
    train_mask = np.isin(arrays["file_ids"], arrays["training_ids"])
    model = NearestNeighbors(n_neighbors=1, metric="euclidean").fit(x[train_mask])
    distances, positions = model.kneighbors(x[~train_mask])
    train_ids = np.asarray(ids)[train_mask]
    validation_ids = np.asarray(ids)[~train_mask]
    nearest = sorted(zip(distances[:, 0], validation_ids, train_ids[positions[:, 0]]))
    return {
        "sample": counts,
        "unique_manufacturers_with_metadata": len({str(metadata[i][2]).strip().casefold()
                                                   for i in ids if metadata[i][2]}),
        "same_manufacturer_and_catalogue_number_across_split": sum(len(sides) > 1 for sides in product_keys.values()),
        "validation_to_train_nearest_euclidean_quantiles": {
            str(q): float(np.quantile(distances[:, 0], q)) for q in (0, 0.01, 0.05, 0.5, 0.95, 1)
        },
        "closest_cross_split_pairs": [
            {"validation_file_id": int(v), "training_file_id": int(t), "euclidean_distance": float(d)}
            for d, v, t in nearest[:10]
        ],
        "distance_note": "Euclidean distance on saved 684-dimensional weighted, max-normalized vectors; no similarity threshold is inferred",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit a frozen PCA sample without modifying the database")
    parser.add_argument("--artifact", type=Path, default=Path("experiments/runs/pca32-v5"))
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    _, arrays = load_index(args.artifact)
    ids = [int(value) for value in arrays["file_ids"]]
    with psycopg.connect(database_url(), connect_timeout=5,
                         options="-c default_transaction_read_only=on -c statement_timeout=120000") as connection:
        population = catalogue_population(connection)
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT f.id, f.format, f.quality_status,
                       b.metadata->>'manufacturString', b.metadata->>'lumcat'
                FROM photolab.photometry_files f
                LEFT JOIN LATERAL (
                    SELECT p.metadata FROM photolab.zip_bundle_assets a
                    JOIN photolab.zip_product_bundles p ON p.id = a.bundle_id
                    WHERE a.photometry_file_id = f.id ORDER BY a.bundle_id LIMIT 1
                ) b ON TRUE
                WHERE f.id = ANY(%s)
            """, (ids,))
            rows = cursor.fetchall()
    report = summarize(arrays, rows)
    report["qualified_catalogue_file_rows"] = population
    report["sample_vs_catalogue_file_rows"] = population_comparison(report["sample"]["all"], population)
    report["population_comparison_note"] = ("Sample counts one representative per selected shape digest "
                                             "and excludes reviewed shapes; catalogue counts every qualified "
                                             "feature-bearing file. Gaps describe this difference in units, "
                                             "not a shape-level sampling bias estimate.")
    content = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if args.output is None:
        print(content, end="")
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(content, encoding="utf-8")
        print(f"Saved audit to {args.output}")


if __name__ == "__main__":
    main()
