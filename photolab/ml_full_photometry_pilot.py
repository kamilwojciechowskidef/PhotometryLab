"""Stream a full classic ranking of saved DB photometry on a frozen corpus."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import platform
import sys
from time import perf_counter

import numpy as np
import psycopg

from .analysis import compare
from .database import database_url
from .features import build_feature
from .ml_candidate_policy import eligible_candidates
from .ml_large_crowding import peak_memory, read_query_file
from .ml_split import _digest, load_export
from .ml_validation_comparison import load_inputs
from .storage import photometry_from_data


def run(connection, source, split, artifact, fourier, large_export, index_dir, query_file, output,
        *, query_count=1, batch_size=200):
    if output.exists():
        raise FileExistsError(output)
    query_ids = read_query_file(query_file, split)
    if not 1 <= query_count <= len(query_ids) or not 1 <= batch_size <= 1000:
        raise ValueError('Invalid pilot bounds')
    rows_small, base, _ = load_inputs(source, split, artifact, fourier)
    query_ids = query_ids[:query_count]
    if not set(query_ids) <= set(map(int, base['validation_ids'])):
        raise ValueError('Queries must be validation records')
    large_rows, _ = load_export(large_export, max_shapes=150000)
    index_report = json.loads((index_dir/'report.json').read_text(encoding='utf-8'))
    if (len(large_rows) < 100000 or index_report.get('index_size') != 100000 or
            index_report.get('source_export_sha256') != _digest(large_export/'manifest.json') or
            index_report.get('index_sha256') != _digest(index_dir/'index.npz')):
        raise ValueError('Large index provenance mismatch')
    selected = np.linspace(0, len(large_rows)-1, 100000, dtype=int)
    rows = [large_rows[i] for i in selected]; ids = np.asarray([r['file_id'] for r in rows])
    with np.load(index_dir/'index.npz', allow_pickle=False) as data:
        if not np.array_equal(data['file_ids'], ids):
            raise ValueError('Index IDs differ from export')
    metadata = {int(r['file_id']): r for r in rows_small}
    qpos = {int(i): n for n, i in enumerate(base['file_ids'])}
    connection.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
    output.mkdir(parents=True)
    manifest = {'status': 'started; report.json indicates completion', 'query_count': query_count, 'batch_size': batch_size,
                'query_file_sha256': _digest(query_file), 'large_export_sha256': _digest(large_export/'manifest.json'),
                'large_index_sha256': _digest(index_dir/'index.npz'), 'code_sha256': _digest(Path(__file__))}
    with (output/'run_manifest.json').open('x', encoding='utf-8') as handle:
        json.dump(manifest, handle, indent=2)
    result = []
    for qid in query_ids:
        total_start = perf_counter(); start = perf_counter()
        saved = connection.execute('SELECT data FROM photolab.photometries WHERE file_id=%s', (qid,)).fetchone()
        query_read = perf_counter()-start
        if saved is None:
            raise ValueError('Missing query photometry')
        start = perf_counter(); item = photometry_from_data(saved[0]); feature = build_feature(item)
        extraction = perf_counter()-start; pos = qpos[qid]
        if feature.digest != str(base['digests'][pos]) or not np.array_equal(feature.vector, base['vectors'][pos]):
            raise ValueError('Query differs from validated export')
        start = perf_counter(); eligible, _ = eligible_candidates([metadata[qid]]+rows, 0)
        selected_ids = ids[eligible[1:]]; filter_seconds = perf_counter()-start
        top = []; fetch_seconds = compare_seconds = 0.
        for offset in range(0, len(selected_ids), batch_size):
            block = [int(x) for x in selected_ids[offset:offset+batch_size]]
            start = perf_counter()
            found = connection.execute('SELECT file_id,data FROM photolab.photometries WHERE file_id=ANY(%s)', (block,)).fetchall()
            fetch_seconds += perf_counter()-start
            if len(found) != len(block) or {int(i) for i, _ in found} != set(block):
                raise ValueError('Missing or duplicated candidate photometry')
            start = perf_counter()
            current = [(int(i), compare(item, photometry_from_data(data))) for i, data in found]
            top.extend(current); top.sort(key=lambda x: (x[1].rmse, -x[1].cosine, x[0])); del top[10:]
            compare_seconds += perf_counter()-start
            processed = min(offset+batch_size, len(selected_ids))
            if processed % 10000 == 0:
                print(f'Query {len(result)+1}/{query_count}: {processed}/{len(selected_ids)} candidates', flush=True)
        result.append({'query_file_id': qid, 'candidate_count': len(selected_ids),
                       'query_read_seconds': query_read, 'feature_seconds': extraction,
                       'filter_seconds': filter_seconds, 'photometry_fetch_seconds': fetch_seconds,
                       'classic_compare_seconds': compare_seconds, 'total_seconds': perf_counter()-total_start,
                       'top10_ids': '|'.join(str(i) for i, _ in top)})
        with (output/'checkpoint.jsonl').open('a', encoding='utf-8') as handle:
            handle.write(json.dumps(result[-1], allow_nan=False) + '\n')
        print(f'Completed {len(result)}/{query_count} queries; last query {result[-1]["total_seconds"]:.1f} s', flush=True)
    with (output/'per_query.csv').open('x', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=result[0].keys()); writer.writeheader(); writer.writerows(result)
    report = {'scope': 'catalogue query and full DB photometry scan with classic compare; warm connection; no UI or index loading',
              'query_count': query_count, 'batch_size': batch_size, 'corpus_size': len(ids),
              'query_file_sha256': _digest(query_file), 'large_export_sha256': _digest(large_export/'manifest.json'),
              'large_index_sha256': _digest(index_dir/'index.npz'), 'code_sha256': _digest(Path(__file__)),
              'checkpoint_sha256': _digest(output/'checkpoint.jsonl'),
              'per_query_sha256': _digest(output/'per_query.csv'), 'python': sys.version.split()[0],
              'numpy': np.__version__, 'platform': platform.platform(), 'peak_working_set_bytes_windows': peak_memory()}
    with (output/'report.json').open('x', encoding='utf-8') as handle: json.dump(report, handle, indent=2)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source','split','artifact','fourier','large-export','index-dir','query-file','output'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--env-file', type=Path, default=Path('.env'))
    parser.add_argument('--query-count', type=int, default=1)
    args = parser.parse_args()
    with psycopg.connect(database_url(args.env_file), connect_timeout=5,
                         options='-c default_transaction_read_only=on -c statement_timeout=120000') as connection:
        result = run(connection, args.source, args.split, args.artifact, args.fourier,
                     args.large_export, args.index_dir, args.query_file, args.output, query_count=args.query_count)
    print(json.dumps({'query_count': len(result), 'total_seconds': [r['total_seconds'] for r in result]}))


if __name__ == '__main__':
    main()
