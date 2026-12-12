"""Compare all indexed representatives with one current read-only DB snapshot."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sqlite3
from time import perf_counter

import psycopg

from .database import database_url
from .features import FEATURE_VERSION
from .ml_candidate_policy import product_key
from .ml_split import _digest


def audit(connection, index_dir, output, *, batch_size=2000):
    if output.exists():
        raise FileExistsError(output)
    if not 1 <= batch_size <= 10000:
        raise ValueError('Invalid batch size')
    manifest_path = index_dir/'manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    db_path = index_dir/'catalogue.sqlite3'
    if _digest(db_path) != manifest.get('catalogue_sqlite_sha256'):
        raise ValueError('Index metadata checksum mismatch')
    start = perf_counter()
    counters = Counter()
    with connection.cursor() as cursor:
        cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        with sqlite3.connect(db_path.resolve().as_uri()+'?mode=ro', uri=True) as db:
            iterator = db.execute('SELECT file_id,digest,sha256,manufacturer,catalogue_number FROM records ORDER BY file_id')
            while True:
                rows = iterator.fetchmany(batch_size)
                if not rows:
                    break
                cursor.execute('''SELECT f.id, f.sha256, f.quality_status, s.feature_digest, p.file_id,
                                         b.metadata->>'manufacturString', b.metadata->>'lumcat'
                                  FROM photolab.photometry_files f
                                  LEFT JOIN photolab.feature_sets s ON s.file_id=f.id AND s.algorithm_version=%s
                                  LEFT JOIN photolab.photometries p ON p.file_id=f.id
                                  LEFT JOIN LATERAL (
                                    SELECT z.metadata FROM photolab.zip_bundle_assets a
                                    JOIN photolab.zip_product_bundles z ON z.id=a.bundle_id
                                    WHERE a.photometry_file_id=f.id ORDER BY a.bundle_id LIMIT 1
                                  ) b ON TRUE WHERE f.id=ANY(%s)''', (FEATURE_VERSION, [int(r[0]) for r in rows]))
                current = {int(r[0]): r for r in cursor.fetchall()}
                for file_id, digest, sha, maker, catalog in rows:
                    counters['checked'] += 1
                    now = current.get(file_id)
                    if now is None:
                        counters['missing_file'] += 1
                        continue
                    _, new_sha, quality, new_digest, photometry, new_maker, new_catalog = now
                    counters['sha_mismatch'] += int(new_sha is None or new_sha.strip() != sha)
                    counters['digest_mismatch'] += int(new_digest is None or new_digest.strip() != digest)
                    counters['quality_ineligible'] += int(quality not in ('valid', 'valid with limitations'))
                    counters['missing_photometry'] += int(photometry is None)
                    counters['product_mismatch'] += int(product_key({'manufacturer': maker, 'catalogue_number': catalog}) !=
                                                        product_key({'manufacturer': new_maker, 'catalogue_number': new_catalog}))
    if counters['checked'] != manifest.get('shapes'):
        raise ValueError('Index row count mismatch')
    result = {'scope': 'all indexed representatives; current database hashes, product keys, eligibility and presence only',
              'limitations': ['Does not recompute photometry or compare feature vectors.',
                              'Does not verify nonrepresentative files or detect new eligible records.',
                              'Does not read or hash original source files.'],
              'index_manifest_sha256': _digest(manifest_path), 'feature_version': FEATURE_VERSION,
              'isolation': 'repeatable read, read only', 'batch_size': batch_size,
              'elapsed_seconds': perf_counter()-start, 'counts': dict(counters)}
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('x', encoding='utf-8') as handle:
        json.dump(result, handle, indent=2, allow_nan=False)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--env-file', type=Path, default=Path('.env'))
    args = parser.parse_args()
    with psycopg.connect(database_url(args.env_file), connect_timeout=5,
                         options='-c default_transaction_read_only=on -c statement_timeout=120000') as connection:
        result = audit(connection, args.index, args.output)
    print(json.dumps(result['counts']))


if __name__ == '__main__':
    main()
