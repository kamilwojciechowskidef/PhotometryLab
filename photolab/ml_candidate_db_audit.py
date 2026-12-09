"""Read-only verification of screened query candidates against a frozen export."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import platform

import numpy as np
import psycopg

from .database import database_url
from .features import FEATURE_VERSION, build_feature
from .ml_candidate_policy import product_key
from .ml_groups import load_product_keys
from .ml_snapshot import read_records
from .ml_split import _digest, load_export
from .storage import photometry_from_data


def run(connection, source: Path, candidate_report: Path, output: Path):
    if output.exists():
        raise FileExistsError(output)
    report = json.loads(candidate_report.read_text(encoding='utf-8'))
    ids = report['accepted_ids']
    if (len(ids) != report['accepted_count'] or not ids or len(set(ids)) != len(ids) or
            report.get('large_export_sha256') != _digest(source/'manifest.json')):
        raise ValueError('Candidate list or source manifest mismatch')
    rows, vectors = load_export(source, max_shapes=150000)
    position = {int(r['file_id']): i for i, r in enumerate(rows)}
    if not set(ids) <= set(position):
        raise ValueError('Candidate missing from source export')
    records = read_records(connection, ids)
    keys = load_product_keys(connection, ids)
    results = []
    for file_id, key in zip(ids, keys):
        old = rows[position[file_id]]; current = records.get(file_id)
        entry = {'file_id': file_id, 'status': 'ok'}
        try:
            if current is None:
                raise ValueError('Record missing')
            item = photometry_from_data(current['photometry']); feature = build_feature(item)
            stored = np.asarray(current['feature_vector'], dtype=np.float32)
            checks = {'sha': current['sha256'] == old['sha256'],
                      'digest': current['feature_digest'] == old['feature_digest'] == feature.digest,
                      'export_vector': np.array_equal(stored, vectors[position[file_id]]),
                      'recomputed_vector': np.array_equal(stored, feature.vector),
                      'version': current['feature_version'] == FEATURE_VERSION,
                      'product_key': product_key({'manufacturer': key[0], 'catalogue_number': key[1]}) == product_key(old),
                      'quality': current['quality_status'] == old['quality_status']}
            entry['checks'] = checks
            if not all(checks.values()): entry['status'] = 'mismatch'
        except (ValueError, TypeError, KeyError) as error:
            entry.update(status='error', checks={'error': str(error)})
        results.append(entry)
    result = {'scope': 'candidate IDs only, current DB vs frozen export and recomputed features; not raw source bytes',
              'candidate_report_sha256': _digest(candidate_report), 'source_manifest_sha256': _digest(source/'manifest.json'),
              'code_sha256': _digest(Path(__file__)), 'feature_version': FEATURE_VERSION,
              'numpy_version': np.__version__, 'python_version': platform.python_version(),
              'timestamp_utc': datetime.now(timezone.utc).isoformat(),
              'counts': dict(Counter(r['status'] for r in results)), 'records': results}
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('x', encoding='utf-8') as handle: json.dump(result, handle, indent=2, allow_nan=False)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--candidates', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--env-file', type=Path, default=Path('.env'))
    args = parser.parse_args()
    with psycopg.connect(database_url(args.env_file), connect_timeout=5,
                         options='-c default_transaction_read_only=on -c statement_timeout=120000') as connection:
        result = run(connection, args.source, args.candidates, args.output)
    print(json.dumps(result['counts']))


if __name__ == '__main__':
    main()
