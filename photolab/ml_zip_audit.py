"""Read-only source verification for a bounded, frozen export sample."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import time

import numpy as np
import psycopg

from .database import database_url
from .features import FEATURE_VERSION
from .ml_split import _digest, load_export
from .reprocess_zip_trial import archive_links, prepare_group, resolve_archive


def choose_ids(rows, changed, changed_limit, distributed_limit):
    ids = [int(row['file_id']) for row in rows]
    changed_ids = sorted(set(ids).intersection(changed))[:changed_limit]
    available = [i for i in ids if i not in set(changed_ids)]
    distributed = ([available[i] for i in np.linspace(0, len(available)-1,
                   min(distributed_limit, len(available)), dtype=int)] if available else [])
    return changed_ids, distributed


def audit(connection, source, zip_root, output, *, changed_limit=50, distributed_limit=50,
          start_index=0, stop_index=None):
    if output.exists():
        raise FileExistsError(output)
    if changed_limit < 0 or distributed_limit < 0 or changed_limit + distributed_limit < 1:
        raise ValueError('Invalid sample sizes')
    zip_root = zip_root.resolve()
    if not zip_root.is_dir():
        raise ValueError('ZIP root is not a directory')
    rows, _ = load_export(source)
    if start_index < 0 or start_index >= len(rows) or (stop_index is not None and stop_index <= start_index):
        raise ValueError('Invalid export index range')
    rows = rows[start_index:stop_index]
    ids = [int(row['file_id']) for row in rows]
    start = time.monotonic()
    connection.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
    changes = connection.execute('''
        SELECT p.file_id FROM photolab.photometries p
        JOIN photolab.reprocessing_history h ON h.file_id=p.file_id
            AND h.processing_version='reparse-2026-12-audit-v1'
        WHERE p.file_id=ANY(%s) AND
          (p.data->'to_cd' IS DISTINCT FROM h.previous_photometry->'data'->'to_cd'
           OR p.data->'source_flux_lm' IS DISTINCT FROM h.previous_photometry->'data'->'source_flux_lm')
    ''', (ids,)).fetchall()
    changed, distributed = choose_ids(rows, {int(r[0]) for r in changes}, changed_limit, distributed_limit)
    selected = changed + distributed
    found = connection.execute('''
        SELECT f.id,f.sha256,f.size_bytes,f.format,f.quality_status,f.quality_report,
               p.schema_version,p.application_version,p.data,s.feature_digest,s.vector,
               h.previous_photometry->'data'->'to_cd',h.previous_photometry->'data'->'source_flux_lm'
        FROM photolab.photometry_files f
        JOIN photolab.photometries p ON p.file_id=f.id
        LEFT JOIN photolab.feature_sets s ON s.file_id=f.id AND s.algorithm_version=%s
        LEFT JOIN photolab.reprocessing_history h ON h.file_id=f.id
              AND h.processing_version='reparse-2026-12-audit-v1'
        WHERE f.id=ANY(%s)
    ''', (FEATURE_VERSION, selected)).fetchall()
    keys = ('id','sha256','size_bytes','format','status','quality','schema','version','data',
            'digest','vector','old_to_cd','old_source_flux_lm')
    records = {int(r[0]): dict(zip(keys, r)) for r in found}
    if set(records) != set(selected):
        raise ValueError('Selected database records are missing')
    links = archive_links(connection, selected)
    pending = {}
    for file_id in selected:
        choices = []
        for member, description in links[file_id]:
            path = resolve_archive(zip_root, description)
            if path and (str(path), member) not in choices:
                choices.append((str(path), member))
        pending[file_id] = choices
    results = {}
    attempts = Counter()
    while any(pending.values()):
        groups = defaultdict(list)
        for file_id in selected:
            if file_id not in results and pending[file_id]:
                path, member = pending[file_id].pop(0)
                attempts[file_id] += 1
                groups[path].append((records[file_id], member))
        if not groups:
            break
        for path, group in groups.items():
            for record, prepared in prepare_group((path, group)):
                if 'error' not in prepared:
                    results[record['id']] = prepared
                else:
                    records[record['id']]['last_error'] = prepared['error']
    output.mkdir(parents=True)
    counts = Counter()
    with (output/'records.jsonl').open('x', encoding='utf-8') as handle:
        for file_id in selected:
            record = records[file_id]
            entry = {'file_id': file_id, 'selection': 'changed' if file_id in changed else 'distributed',
                     'attempts': attempts[file_id]}
            prepared = results.get(file_id)
            if prepared is None:
                entry.update(status='unavailable_or_error', error=record.get('last_error', 'No linked ZIP found'))
            else:
                feature = prepared['feature']
                stored = record['data']
                entry.update(status='verified', photometry_match=prepared['data'] == stored,
                             changed_fields=sorted(k for k in set(stored) | set(prepared['data'])
                                                   if stored.get(k) != prepared['data'].get(k)),
                             feature_digest_match=bool(feature is not None and record['digest'] and
                                                       feature.digest == record['digest'].strip()),
                             feature_vector_match=bool(feature is not None and record['vector'] is not None and
                                                       np.array_equal(feature.vector, np.asarray(record['vector'], dtype=np.float32))),
                             quality_match=prepared['quality']['status'] == record['status'],
                             previous_to_cd=record['old_to_cd'], stored_to_cd=stored.get('to_cd'),
                             parsed_to_cd=prepared['data'].get('to_cd'),
                             previous_source_flux_lm=record['old_source_flux_lm'],
                             stored_source_flux_lm=stored.get('source_flux_lm'),
                             parsed_source_flux_lm=prepared['data'].get('source_flux_lm'))
                for key in ('photometry_match','feature_digest_match','feature_vector_match','quality_match'):
                    counts[key + ('_yes' if entry[key] else '_no')] += 1
            counts[entry['status']] += 1
            handle.write(json.dumps(entry, ensure_ascii=False, allow_nan=False) + '\n')
    report = {'scope': 'bounded sample; ZIP member bytes verified against database size and SHA-256; current parser compared to database',
              'captured_at_utc': datetime.now(timezone.utc).isoformat(), 'feature_version': FEATURE_VERSION,
              'source_manifest_sha256': _digest(source/'manifest.json'), 'code_sha256': _digest(Path(__file__)),
              'records_sha256': _digest(output/'records.jsonl'), 'changed_in_export': len(changes),
              'selected_changed': len(changed), 'selected_distributed': len(distributed),
              'source_start_index': start_index, 'source_stop_index': start_index + len(rows),
              'elapsed_seconds': time.monotonic()-start, 'counts': dict(counts)}
    with (output/'report.json').open('x', encoding='utf-8') as handle:
        json.dump(report, handle, indent=2, ensure_ascii=False, allow_nan=False)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--zip-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--env-file', type=Path, default=Path('.env'))
    parser.add_argument('--changed-limit', type=int, default=50)
    parser.add_argument('--distributed-limit', type=int, default=50)
    parser.add_argument('--start-index', type=int, default=0)
    parser.add_argument('--stop-index', type=int)
    args = parser.parse_args()
    with psycopg.connect(database_url(args.env_file), connect_timeout=5,
                         options='-c default_transaction_read_only=on -c statement_timeout=120000') as c:
        result = audit(c, args.source, args.zip_root, args.output,
                       changed_limit=args.changed_limit, distributed_limit=args.distributed_limit,
                       start_index=args.start_index, stop_index=args.stop_index)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
