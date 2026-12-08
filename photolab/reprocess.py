"""Bounded, auditable reprocessing of archived sources; dry-run is the default."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
import json
import os
from pathlib import Path
import sys

import psycopg
from psycopg.types.json import Jsonb

from .artifacts import artifact_root, read_source
from .database import database_url, store_feature
from .features import build_feature
from .parsers import load_photometry
from .quality import assess_quality
from .storage import photometry_to_data

# Change whenever the parser or repair semantics change; never reuse an old label.
PROCESSING_VERSION = 'reparse-2026-12-audit-v1'


def prepare_record(record: dict, root: str) -> dict:
    """Verify source and build all new values without touching PostgreSQL."""
    try:
        if record['schema'] != 1:
            raise ValueError('Unsupported stored photometry schema version.')
        content = read_source(Path(root), record['sha256'], record['size_bytes'])
        return prepare_content(record, content)
    except (OSError, ValueError, TypeError, KeyError, IndexError, OverflowError) as error:
        return {'id': record['id'], 'error': str(error)}


def prepare_content(record: dict, content: bytes) -> dict:
    """Build a result from source bytes that have already passed integrity checks."""
    try:
        if record['schema'] != 1:
            raise ValueError('Unsupported stored photometry schema version.')
        item = load_photometry(record['data']['filename'], content)
        quality = assess_quality(item)
        feature = build_feature(item) if quality.comparison_ready else None
        report = asdict(quality)
        report.pop('filename')
        report['issues'] = list(report['issues'])
        return {'id': record['id'], 'data': photometry_to_data(item),
                'format': item.format, 'quality': report, 'feature': feature}
    except (OSError, ValueError, TypeError, KeyError, IndexError, OverflowError) as error:
        return {'id': record['id'], 'error': str(error)}


def publish_record(connection, record: dict, prepared: dict) -> str:
    """Replace one record atomically, retaining its complete previous state."""
    with connection.transaction():
        with connection.cursor() as cursor:
            cursor.execute('''SELECT f.sha256, f.size_bytes, f.format, f.quality_status,
                f.quality_report, p.schema_version, p.application_version, p.data
                FROM photolab.photometry_files f
                JOIN photolab.photometries p ON p.file_id=f.id
                WHERE f.id=%s FOR UPDATE OF f,p''', (record['id'],))
            row = cursor.fetchone()
            if row is None:
                return 'changed_concurrently'
            sha, size, fmt, status, quality, schema, version, data = row
            if (sha != record['sha256'] or size != record['size_bytes'] or
                    schema != record['schema'] or version != record['version'] or data != record['data'] or
                    fmt != record['format'] or status != record['status'] or quality != record['quality']):
                return 'changed_concurrently'
            cursor.execute('SELECT 1 FROM photolab.reprocessing_history WHERE file_id=%s AND processing_version=%s',
                           (record['id'], PROCESSING_VERSION))
            if cursor.fetchone():
                return 'already_processed'
            cursor.execute('''INSERT INTO photolab.reprocessing_history
                (file_id, processing_version, previous_photometry, previous_file_state,
                 previous_features, previous_feature_errors)
                SELECT %s,%s,%s,%s,
                    COALESCE((SELECT jsonb_agg(to_jsonb(s)) FROM photolab.feature_sets s WHERE s.file_id=%s), '[]'::jsonb),
                    COALESCE((SELECT jsonb_agg(to_jsonb(e)) FROM photolab.feature_generation_errors e WHERE e.file_id=%s), '[]'::jsonb)''',
                (record['id'], PROCESSING_VERSION,
                 Jsonb({'schema_version': schema, 'application_version': version, 'data': data}),
                 Jsonb({'format': fmt, 'quality_status': status, 'quality_report': quality}),
                 record['id'], record['id']))
            cursor.execute('DELETE FROM photolab.feature_sets WHERE file_id=%s', (record['id'],))
            cursor.execute('DELETE FROM photolab.feature_generation_errors WHERE file_id=%s', (record['id'],))
            cursor.execute('''UPDATE photolab.photometries SET application_version=%s, data=%s
                              WHERE file_id=%s''',
                           (PROCESSING_VERSION, Jsonb(prepared['data']), record['id']))
            cursor.execute('''UPDATE photolab.photometry_files SET format=%s, quality_status=%s, quality_report=%s
                              WHERE id=%s''',
                           (prepared['format'], prepared['quality']['status'], Jsonb(prepared['quality']), record['id']))
            if prepared['feature'] is not None:
                store_feature(cursor, record['id'], prepared['feature'])
    return 'updated'


def fetch_page(connection, after_id: int, end_id: int, limit: int) -> list[dict]:
    with connection.cursor() as cursor:
        cursor.execute('''SELECT f.id, f.sha256, f.size_bytes, f.format, f.quality_status, f.quality_report,
                                 p.schema_version, p.application_version, p.data
                          FROM photolab.photometries p JOIN photolab.photometry_files f ON f.id=p.file_id
                          WHERE f.id > %s AND f.id <= %s ORDER BY f.id LIMIT %s''',
                       (after_id, end_id, limit))
        keys = ('id', 'sha256', 'size_bytes', 'format', 'status', 'quality', 'schema', 'version', 'data')
        return [dict(zip(keys, row)) for row in cursor.fetchall()]


def fetch_reverse_page(connection, before_id: int, start_after: int, limit: int) -> list[dict]:
    """Fetch descending IDs, excluding both the cursor and lower bound."""
    with connection.cursor() as cursor:
        cursor.execute('''SELECT f.id, f.sha256, f.size_bytes, f.format, f.quality_status, f.quality_report,
                                 p.schema_version, p.application_version, p.data
                          FROM photolab.photometries p JOIN photolab.photometry_files f ON f.id=p.file_id
                          WHERE f.id < %s AND f.id > %s ORDER BY f.id DESC LIMIT %s''',
                       (before_id, start_after, limit))
        keys = ('id', 'sha256', 'size_bytes', 'format', 'status', 'quality', 'schema', 'version', 'data')
        return [dict(zip(keys, row)) for row in cursor.fetchall()]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--start-after', type=int, default=0, help='Resume after this file ID.')
    parser.add_argument('--end-id', type=int, required=True, help='Inclusive upper file ID bound.')
    parser.add_argument('--limit', type=int, default=100, help='Maximum records for this invocation.')
    parser.add_argument('--batch-size', type=int, default=32)
    parser.add_argument('--workers', type=int, default=min(4, os.cpu_count() or 1))
    parser.add_argument('--report', type=Path, required=True, help='New JSONL report path; never overwritten.')
    parser.add_argument('--apply', action='store_true', help='Publish changes; default is dry-run.')
    args = parser.parse_args()
    if args.start_after < 0 or args.end_id <= args.start_after or not 1 <= args.limit <= 1_000_000:
        parser.error('Invalid ID range or limit (1..1000000).')
    if not 1 <= args.batch_size <= 200 or not 1 <= args.workers <= 20:
        parser.error('Batch size must be 1..200 and workers 1..20.')
    url, root = database_url(), str(artifact_root())
    count, last_id, problems = 0, args.start_after, 0
    # Avoid multiplying BLAS threads by the number of worker processes.
    for name in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
        os.environ[name] = '1'
    # Exclusive creation protects earlier reports and acts as a run identifier.
    with args.report.open('x', encoding='utf-8') as output, \
            psycopg.connect(url, autocommit=True, connect_timeout=10) as connection, \
            ProcessPoolExecutor(max_workers=args.workers) as pool:
        if args.apply:
            # Fail before any changes if migration 007 is missing.
            if connection.execute("SELECT to_regclass('photolab.reprocessing_history')").fetchone()[0] is None:
                raise RuntimeError('Apply schema migration 007 before using --apply.')
        while count < args.limit:
            records = fetch_page(connection, last_id, args.end_id, min(args.batch_size, args.limit - count))
            if not records:
                break
            prepared_rows = pool.map(prepare_record, records, [root] * len(records))
            for record, prepared in zip(records, prepared_rows):
                entry = {'file_id': record['id'], 'sha256': record['sha256'],
                         'processing_version': PROCESSING_VERSION}
                if 'error' in prepared:
                    entry.update(status='error', error=prepared['error'])
                else:
                    entry.update(status='dry_run', old_to_cd=record['data'].get('to_cd'),
                                 new_to_cd=prepared['data'].get('to_cd'),
                                 old_quality=record['status'], new_quality=prepared['quality']['status'],
                                 photometry_changed=record['data'] != prepared['data'],
                                 comparison_ready=prepared['quality']['comparison_ready'],
                                 issues=prepared['quality']['issues'])
                    if args.apply:
                        try:
                            entry['status'] = publish_record(connection, record, prepared)
                        except psycopg.Error as error:
                            entry.update(status='database_error', error=str(error))
                output.write(json.dumps(entry, ensure_ascii=False, allow_nan=False) + '\n')
                output.flush()
                if entry['status'] in ('error', 'database_error', 'changed_concurrently'):
                    problems += 1
                last_id = record['id']
                count += 1
    print(f'Processed {count} records; problems: {problems}; last file ID: {last_id}; report: {args.report}')
    if problems:
        sys.exit(1)


if __name__ == '__main__':
    main()
