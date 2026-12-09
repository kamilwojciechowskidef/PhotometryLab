"""Verify a blinded expert sample and capture a read-only review snapshot."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

import psycopg

from .database import database_url
from .ml_candidate_policy import product_key
from .ml_groups import load_product_keys
from .ml_snapshot import capture
from .ml_snapshot_audit import audit
from .ml_split import _digest, load_export


def run(connection, source: Path, pairs: Path, queries: Path, snapshot_path: Path, audit_path: Path):
    if snapshot_path.exists() or audit_path.exists():
        raise FileExistsError('Expert snapshot or audit output already exists')
    rows, _ = load_export(source, max_shapes=150000)
    metadata = {int(r['file_id']): r for r in rows}
    snapshot = capture(connection, pairs, queries)
    ids = sorted(map(int, snapshot['expected']))
    if not set(ids) <= set(metadata):
        raise ValueError('Pair references a record absent from source export')
    current_keys = load_product_keys(connection, ids)
    changed = [i for i, key in zip(ids, current_keys)
               if product_key({'manufacturer': key[0], 'catalogue_number': key[1]}) != product_key(metadata[i])]
    snapshot['product_keys'] = {str(i): product_key({'manufacturer': key[0], 'catalogue_number': key[1]})
                                for i, key in zip(ids, current_keys)}
    result = audit(snapshot, snapshot)
    ok = (not snapshot['historical_mismatches'] and not changed and
          result['feature_recompute_status'] == {'match': len(ids)})
    summary = {'ok': ok, 'records': len(ids), 'historical_mismatches': len(snapshot['historical_mismatches']),
               'product_key_mismatches': changed, 'feature_recompute_status': result['feature_recompute_status'],
               'source_manifest_sha256': _digest(source/'manifest.json'), 'pairs_sha256': _digest(pairs),
               'queries_sha256': _digest(queries), 'code_sha256': _digest(Path(__file__)),
               'timestamp_utc': datetime.now(timezone.utc).isoformat(),
               'scope': 'current DB data vs pair IDs/digests, recomputed features and product keys; not raw source bytes'}
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    with audit_path.open('x', encoding='utf-8') as handle: json.dump(summary, handle, indent=2, allow_nan=False)
    if not ok:
        raise ValueError('Expert sample failed verification; see audit report')
    snapshot_path.parent.mkdir(parents=True, exist_ok=True)
    with snapshot_path.open('x', encoding='utf-8') as handle:
        json.dump(snapshot, handle, ensure_ascii=False, indent=2, allow_nan=False)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source','pairs','queries','snapshot','audit'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--env-file', type=Path, default=Path('.env'))
    args = parser.parse_args()
    with psycopg.connect(database_url(args.env_file), connect_timeout=5,
                         options='-c default_transaction_read_only=on -c statement_timeout=120000') as connection:
        result = run(connection, args.source, args.pairs, args.queries, args.snapshot, args.audit)
    print(json.dumps({key: result[key] for key in ('ok','records','historical_mismatches','feature_recompute_status')}))


if __name__ == '__main__':
    main()
