"""Verify saved model predictions for frozen representative catalogue IDs."""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import sys
from pathlib import Path

import numpy as np


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--checkout', type=Path, required=True)
    parser.add_argument('--checkout-sha', required=True)
    parser.add_argument('--env-file', type=Path, required=True)
    parser.add_argument('--model-bundle', type=Path, required=True)
    parser.add_argument('--scoring-results', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    checkout = args.checkout.resolve()
    sys.path.insert(0, str(checkout))

    import psycopg

    real_connect = psycopg.connect

    def connect_read_only(*values, **kwargs):
        kwargs = dict(kwargs)
        options = kwargs.get('options', '')
        if 'default_transaction_read_only=on' not in options:
            kwargs['options'] = (options + ' -c default_transaction_read_only=on').strip()
        return real_connect(*values, **kwargs)

    psycopg.connect = connect_read_only
    from photolab.database import database_url, load_stored_photometries
    from photolab.ml_deployment import load_bundle, predict_items

    url = database_url(args.env_file)
    with real_connect(url, connect_timeout=5,
                      options='-c default_transaction_read_only=on') as connection:
        with connection.cursor() as cursor:
            cursor.execute('SHOW transaction_read_only')
            read_only = cursor.fetchone()[0]
    if read_only != 'on':
        raise RuntimeError('Prediction benchmark database connection is not read-only.')

    results = Path(args.scoring_results)
    representative = json.loads((results / 'representatives.json').read_text(encoding='utf-8'))
    records = sorted(representative['representatives'], key=lambda row: int(row['file_id']))
    ids = [int(row['file_id']) for row in records]
    items = load_stored_photometries(url, ids)
    if sorted(items) != ids:
        raise ValueError('A saved representative photometry is missing from PostgreSQL.')
    bundle = load_bundle(Path(args.model_bundle), checkout / 'photolab' / 'model_manifests')
    predictions = predict_items([items[file_id] for file_id in ids], bundle)

    saved_ids = np.load(results / 'file_ids.npy', allow_pickle=False)
    saved_clusters = np.load(results / 'cluster_labels.npy', allow_pickle=False)
    saved_anomaly = np.load(results / 'anomaly_scores.npy', allow_pickle=False)
    saved_index = {int(file_id): i for i, file_id in enumerate(saved_ids)}
    positions = [saved_index[file_id] for file_id in ids]
    expected_clusters = saved_clusters[positions]
    expected_anomaly = saved_anomaly[positions]
    got_clusters = predictions['cluster_labels']
    got_anomaly = predictions['anomaly_scores']
    report = {
        'checkout_sha': args.checkout_sha,
        'checkout_dirty': bool(subprocess.check_output(
            ['git', '-C', str(checkout), 'status', '--porcelain'], text=True
        ).strip()) if (checkout / '.git').exists() else None,
        'python': platform.python_version(),
        'numpy': np.__version__,
        'postgres_read_only': read_only,
        'model_pair_sha256': bundle['bundle_pair_sha256'],
        'scoring_model_pair_sha256': representative['models_sha256'],
        'representative_ids': ids,
        'cluster_labels_equal_scoring': bool(np.array_equal(got_clusters, expected_clusters)),
        'anomaly_scores_bitwise_equal_scoring': bool(np.array_equal(got_anomaly, expected_anomaly)),
        'scoring_anomaly_dtype': str(saved_anomaly.dtype),
        'anomaly_scores_max_abs_delta': float(np.max(np.abs(got_anomaly - expected_anomaly))),
        'anomaly_scores_within_float32_rounding': bool(
            np.allclose(got_anomaly, expected_anomaly, rtol=0.0, atol=2e-8)),
        'cluster_sha256': hashlib.sha256(got_clusters.tobytes()).hexdigest(),
        'anomaly_sha256': hashlib.sha256(got_anomaly.tobytes()).hexdigest(),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
