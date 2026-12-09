"""Read-only Fourier lookup followed by DB photometry and classic comparison."""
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
from .ml_fourier_pca import fourier_magnitude
from .ml_large_crowding import peak_memory, read_query_file
from .ml_split import _digest, load_export
from .ml_validation_comparison import load_inputs
from .storage import photometry_from_data


def run(connection, source, split, artifact, fourier, large_export, index_dir, query_file, output,
        *, query_count=1, pools=(400, 2000)):
    if output.exists():
        raise FileExistsError(output)
    query_ids = read_query_file(query_file, split)
    if not 1 <= query_count <= len(query_ids) or not pools or any(p < 10 or p > 20000 for p in pools):
        raise ValueError('Invalid query count or candidate pool')
    old_rows, base, model = load_inputs(source, split, artifact, fourier)
    query_ids = query_ids[:query_count]
    if not set(query_ids) <= set(map(int, base['validation_ids'])):
        raise ValueError('Queries must be validation records')
    large_rows, _ = load_export(large_export, max_shapes=150000)
    report = json.loads((index_dir/'report.json').read_text(encoding='utf-8'))
    if (len(large_rows) < 100000 or report.get('index_size') != 100000 or
            report.get('source_export_sha256') != _digest(large_export/'manifest.json') or
            report.get('source_model_sha256') != _digest(fourier/'pca-32.npz') or
            report.get('index_sha256') != _digest(index_dir/'index.npz')):
        raise ValueError('Large index provenance mismatch')
    selected = np.linspace(0, len(large_rows)-1, 100000, dtype=int)
    rows = [large_rows[i] for i in selected]; ids = np.asarray([r['file_id'] for r in rows])
    with np.load(index_dir/'index.npz', allow_pickle=False) as data:
        if not np.array_equal(data['file_ids'], ids):
            raise ValueError('Large index IDs mismatch')
        embedding = data['embedding']
    by_id = {int(r['file_id']): r for r in old_rows}
    qpos = {int(i): n for n, i in enumerate(base['file_ids'])}
    connection.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
    output_rows = []
    for qid in query_ids:
        for pool in pools:
            total_start = perf_counter()
            start = perf_counter()
            stored = connection.execute('SELECT data FROM photolab.photometries WHERE file_id=%s', (qid,)).fetchone()
            query_read = perf_counter()-start
            if stored is None:
                raise ValueError('Query photometry missing')
            start = perf_counter()
            item = photometry_from_data(stored[0]); feature = build_feature(item)
            extraction = perf_counter()-start
            pos = qpos[qid]
            if feature.digest != str(base['digests'][pos]) or not np.array_equal(feature.vector, base['vectors'][pos]):
                raise ValueError('Query differs from validated export')
            start = perf_counter()
            eligible, _ = eligible_candidates([by_id[qid]]+rows, 0); eligible = eligible[1:]
            filter_seconds = perf_counter()-start
            start = perf_counter()
            q = (fourier_magnitude(feature.vector)-model['mean']) @ model['components'].T
            distance = np.linalg.norm(embedding-q, axis=1)
            order = np.lexsort((ids, distance)); chosen = order[eligible[order]][:pool]
            selection = perf_counter()-start
            chosen_ids = [int(x) for x in ids[chosen]]
            start = perf_counter()
            found = connection.execute('SELECT file_id,data FROM photolab.photometries WHERE file_id=ANY(%s)',
                                       (chosen_ids,)).fetchall()
            fetch = perf_counter()-start
            mapping = {int(file_id): data for file_id, data in found}
            if len(mapping) != len(chosen_ids):
                raise ValueError('Candidate photometry missing')
            start = perf_counter()
            ranked = [(file_id, compare(item, photometry_from_data(mapping[file_id]))) for file_id in chosen_ids]
            ranked.sort(key=lambda x: (x[1].rmse, -x[1].cosine, x[0]))
            ranking = perf_counter()-start
            output_rows.append({'query_file_id': qid, 'pool': pool, 'candidate_count': len(chosen_ids),
                                'query_read_seconds': query_read, 'feature_seconds': extraction,
                                'filter_seconds': filter_seconds, 'selection_seconds': selection,
                                'photometry_fetch_seconds': fetch, 'classic_compare_seconds': ranking,
                                'total_seconds': perf_counter()-total_start})
    output.mkdir(parents=True)
    with (output/'per_query.csv').open('x', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=output_rows[0].keys()); writer.writeheader(); writer.writerows(output_rows)
    report = {'scope': 'catalogue query: DB photometry, cached Fourier index, DB candidate photometry, classic compare; UI and connection excluded',
              'query_count': query_count, 'pools': list(pools), 'corpus_size': len(ids),
              'query_file_sha256': _digest(query_file), 'large_export_sha256': _digest(large_export/'manifest.json'),
              'large_index_sha256': _digest(index_dir/'index.npz'), 'model_sha256': _digest(fourier/'pca-32.npz'),
              'code_sha256': _digest(Path(__file__)), 'per_query_sha256': _digest(output/'per_query.csv'),
              'python': sys.version.split()[0], 'numpy': np.__version__, 'platform': platform.platform(),
              'peak_working_set_bytes_windows': peak_memory(),
              'limitations': 'warm shared connection and cached index; fixed pool order; loading index and opening connection excluded; not expert evaluation'}
    with (output/'report.json').open('x', encoding='utf-8') as handle: json.dump(report, handle, indent=2)
    return output_rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source','split','artifact','fourier','large-export','index-dir','query-file','output'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--env-file', type=Path, default=Path('.env'))
    parser.add_argument('--query-count', type=int, default=1)
    args = parser.parse_args()
    with psycopg.connect(database_url(args.env_file), connect_timeout=5,
                         options='-c default_transaction_read_only=on -c statement_timeout=120000') as connection:
        rows = run(connection, args.source, args.split, args.artifact, args.fourier,
                   args.large_export, args.index_dir, args.query_file, args.output, query_count=args.query_count)
    print(json.dumps({'rows': len(rows), 'queries': args.query_count}))


if __name__ == '__main__':
    main()
