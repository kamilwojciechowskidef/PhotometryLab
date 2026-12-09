"""Audit a frozen ML export against current PostgreSQL photometry, read-only."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import platform
import time

import numpy as np
import psycopg

from .database import database_url
from .features import FEATURE_VERSION, build_feature
from .ml_split import _digest, load_export
from .storage import photometry_from_data


def load_inputs(source, split):
    rows, vectors = load_export(source)
    manifest = json.loads((split / 'manifest.json').read_text(encoding='utf-8'))
    assignments_path = split / 'assignments.jsonl'
    if (manifest['source_manifest_sha256'] != _digest(source / 'manifest.json') or
            manifest['assignments_sha256'] != _digest(assignments_path)):
        raise ValueError('Split checksum mismatch')
    assignments = [json.loads(x) for x in assignments_path.read_text(encoding='utf-8').splitlines()]
    if (len(assignments) != len(rows) or any(
        (r['file_id'], r['feature_digest']) != (a['file_id'], a['feature_digest'])
        for r, a in zip(rows, assignments)
    )):
        raise ValueError('Split does not correspond to export')
    if dict(Counter(a['split'] for a in assignments)) != manifest['counts']:
        raise ValueError('Split counts mismatch')
    return rows, vectors, assignments


def load_large_inputs(source, index_dir):
    rows, vectors = load_export(source, max_shapes=150000)
    report = json.loads((index_dir/'report.json').read_text(encoding='utf-8'))
    if (report.get('index_size') != 100000 or len(rows) < 100000 or
            report.get('source_export_sha256') != _digest(source/'manifest.json') or
            report.get('index_sha256') != _digest(index_dir/'index.npz')):
        raise ValueError('Large index provenance mismatch')
    positions = np.linspace(0, len(rows)-1, 100000, dtype=int)
    selected_rows = [rows[i] for i in positions]
    with np.load(index_dir/'index.npz', allow_pickle=False) as index:
        if not np.array_equal(index['file_ids'], [r['file_id'] for r in selected_rows]):
            raise ValueError('Large index IDs differ from export')
    return selected_rows, vectors[positions], [{'split': 'large_corpus'} for _ in selected_rows]


def audit(connection, source, split, output, batch_size=100, limit=None, large_index=None):
    if output.exists():
        raise FileExistsError(output)
    if not 1 <= batch_size <= 1000 or (limit is not None and limit < 1):
        raise ValueError('Invalid batch size or limit')
    if (split is None) == (large_index is None):
        raise ValueError('Provide exactly one split or large index')
    rows, vectors, assignments = (load_large_inputs(source, large_index) if large_index
                                  else load_inputs(source, split))
    count = min(limit or len(rows), len(rows))
    started = time.monotonic()
    totals, by_split, errors = Counter(), {}, []
    output.mkdir(parents=True)
    fields = ['file_id', 'split', 'status', 'sha_match', 'digest_match', 'export_vector_match',
              'recomputed_vector_match', 'recomputed_digest_match', 'manufacturer_match',
              'catalogue_match', 'quality_match', 'format_match', 'feature_version',
              'photometry_schema', 'photometry_application', 'unit', 'to_cd', 'source_flux_lm',
              'max_export_difference', 'max_recompute_difference', 'error']
    with connection.cursor() as cursor, (output / 'records.csv').open('x', encoding='utf-8', newline='') as handle:
        cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for start in range(0, count, batch_size):
            end = min(start + batch_size, count)
            ids = [r['file_id'] for r in rows[start:end]]
            cursor.execute('''
                SELECT f.id, f.sha256, f.quality_status, f.format, p.schema_version,
                       p.application_version, p.data, s.algorithm_version, s.feature_digest, s.vector,
                       b.metadata->>'manufacturString', b.metadata->>'lumcat'
                FROM photolab.photometry_files f
                LEFT JOIN photolab.photometries p ON p.file_id = f.id
                LEFT JOIN photolab.feature_sets s ON s.file_id = f.id AND s.algorithm_version = %s
                LEFT JOIN LATERAL (
                    SELECT p2.metadata FROM photolab.zip_bundle_assets a
                    JOIN photolab.zip_product_bundles p2 ON p2.id = a.bundle_id
                    WHERE a.photometry_file_id = f.id ORDER BY a.bundle_id LIMIT 1
                ) b ON TRUE WHERE f.id = ANY(%s)
            ''', (FEATURE_VERSION, ids))
            found = {int(r[0]): r for r in cursor.fetchall()}
            for i in range(start, end):
                expected, assignment = rows[i], assignments[i]
                result = {'file_id': expected['file_id'], 'split': assignment['split'], 'status': 'ok'}
                try:
                    row = found[expected['file_id']]
                    _, file_sha, quality, fmt, schema, app, data, version, digest, vector, manufacturer, catalogue = row
                    saved = np.asarray(vector, dtype=np.float32)
                    if saved.shape != vectors[i].shape or not np.isfinite(saved).all():
                        raise ValueError('missing or invalid stored vector')
                    item = photometry_from_data(data)
                    feature = build_feature(item)
                    checks = {
                        'sha_match': file_sha.strip() == expected['sha256'],
                        'digest_match': digest.strip() == expected['feature_digest'],
                        'export_vector_match': np.array_equal(saved, vectors[i]),
                        'recomputed_vector_match': np.array_equal(feature.vector, saved),
                        'recomputed_digest_match': feature.digest == digest.strip(),
                        'manufacturer_match': manufacturer == expected.get('manufacturer'),
                        'catalogue_match': catalogue == expected.get('catalogue_number'),
                        'quality_match': quality == expected.get('quality_status'),
                        'format_match': fmt == expected.get('format'),
                    }
                    result.update(checks)
                    result.update(feature_version=version, photometry_schema=schema,
                                  photometry_application=app, unit=item.unit, to_cd=item.to_cd,
                                  source_flux_lm=item.source_flux_lm,
                                  max_export_difference=float(np.max(np.abs(saved - vectors[i]))),
                                  max_recompute_difference=float(np.max(np.abs(feature.vector - saved))))
                    if not all(checks.values()):
                        result['status'] = 'mismatch'
                    for name, value in checks.items():
                        totals[name + ('_yes' if value else '_no')] += 1
                    for name, value in [('unit', item.unit), ('feature_version', version),
                                        ('photometry_schema', schema), ('photometry_application', app)]:
                        totals[f'{name}:{value}'] += 1
                    totals['missing_product_metadata'] += int(not manufacturer or not catalogue)
                    totals['missing_to_cd'] += int(item.to_cd is None)
                    totals['missing_source_flux'] += int(item.source_flux_lm is None)
                except (KeyError, TypeError, ValueError, AttributeError) as error:
                    result.update(status='error', error=str(error))
                    errors.append(expected['file_id'])
                totals['status:' + result['status']] += 1
                part = by_split.setdefault(assignment['split'], Counter())
                part['status:' + result['status']] += 1
                for name in ('sha_match', 'digest_match', 'export_vector_match', 'recomputed_vector_match',
                             'recomputed_digest_match', 'manufacturer_match', 'catalogue_match'):
                    if result.get(name) is False:
                        part[name + '_no'] += 1
                writer.writerow(result)
    report = {'scope': 'current saved photometry and feature comparison; no source-file reparse',
              'timestamp_utc': datetime.now(timezone.utc).isoformat(), 'read_only': True,
              'source_manifest_sha256': _digest(source / 'manifest.json'),
              'split_manifest_sha256': _digest(split / 'manifest.json') if split else None,
              'large_index_sha256': _digest(large_index/'index.npz') if large_index else None,
              'audit_code_sha256': _digest(Path(__file__)), 'feature_version': FEATURE_VERSION,
              'numpy_version': np.__version__, 'python_version': platform.python_version(),
              'records': count, 'elapsed_seconds': time.monotonic() - started,
              'totals': dict(totals), 'by_split': {k: dict(v) for k, v in by_split.items()},
              'record_csv_sha256': _digest(output / 'records.csv'), 'errors': errors}
    with (output / 'report.json').open('x', encoding='utf-8') as handle:
        json.dump(report, handle, indent=2, ensure_ascii=False, allow_nan=False)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--split', type=Path)
    group.add_argument('--large-index', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--env-file', type=Path, default=Path('.env'))
    parser.add_argument('--batch-size', type=int, default=100)
    parser.add_argument('--limit', type=int)
    args = parser.parse_args()
    with psycopg.connect(database_url(args.env_file), connect_timeout=5,
                         options='-c default_transaction_read_only=on -c statement_timeout=120000') as connection:
        report = audit(connection, args.source, args.split, args.output, args.batch_size, args.limit,
                       large_index=args.large_index)
    print(json.dumps({key: report[key] for key in ('records', 'elapsed_seconds', 'totals', 'by_split')}))


if __name__ == '__main__':
    main()
