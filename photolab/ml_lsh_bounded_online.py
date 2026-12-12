"""Read-only LSH SQL selection restricted to a frozen 100k shape corpus."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from time import perf_counter

import numpy as np
import psycopg

from .database import database_url
from .features import FEATURE_VERSION, feature_buckets, feature_bucket_matrix
from .ml_candidate_policy import eligible_candidates
from .ml_large_crowding import read_query_file
from .ml_split import _digest, load_export
from .ml_validation_comparison import load_inputs


def query_lsh(connection, buckets, eligible_ids, limit):
    conditions = ' OR '.join(f'bucket_{i} = %s' for i in range(8))
    score = ' + '.join(f'(bucket_{i} = %s)::int' for i in range(8))
    return connection.execute(f'''SELECT file_id,feature_digest FROM photolab.feature_sets
        WHERE algorithm_version=%s AND ({conditions}) AND file_id=ANY(%s)
        ORDER BY ({score}) DESC, file_id LIMIT %s''',
        (FEATURE_VERSION, *buckets, [int(i) for i in eligible_ids], *buckets, limit)).fetchall()


def run(connection, source, split, artifact, fourier, large_export, index_dir, query_file, output, *, query_count=1, limit=400):
    if output.exists():
        raise FileExistsError(output)
    query_ids = read_query_file(query_file, split)[:query_count]
    if not query_ids or len(query_ids) != query_count or not 1 <= limit <= 20000:
        raise ValueError('Invalid query count or limit')
    old_rows, base, _ = load_inputs(source, split, artifact, fourier)
    if not set(query_ids) <= set(map(int, base['validation_ids'])):
        raise ValueError('Queries must be validation records')
    source_rows, source_vectors = load_export(large_export, max_shapes=150000)
    index_report = json.loads((index_dir/'report.json').read_text(encoding='utf-8'))
    if (len(source_rows) < 100000 or index_report.get('index_size') != 100000 or
            index_report.get('source_export_sha256') != _digest(large_export/'manifest.json') or
            index_report.get('index_sha256') != _digest(index_dir/'index.npz')):
        raise ValueError('Index provenance mismatch')
    positions = np.linspace(0, len(source_rows)-1, 100000, dtype=int)
    rows = [source_rows[i] for i in positions]; vectors = source_vectors[positions]
    ids = np.asarray([r['file_id'] for r in rows])
    with np.load(index_dir/'index.npz', allow_pickle=False) as data:
        if not np.array_equal(data['file_ids'], ids):
            raise ValueError('Index order mismatch')
    buckets = feature_bucket_matrix(vectors)
    meta = {int(r['file_id']): r for r in old_rows}
    qpos = {int(i): n for n, i in enumerate(base['file_ids'])}
    connection.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
    result = []
    for qid in query_ids:
        query_buckets = feature_buckets(base['vectors'][qpos[qid]])
        eligible, _ = eligible_candidates([meta[qid]]+rows, 0); eligible = eligible[1:]
        matches = np.count_nonzero(buckets == np.asarray(query_buckets), axis=1)
        ordered = np.lexsort((ids, -matches)); expected = ids[ordered[(matches[ordered] > 0) & eligible[ordered]][:limit]]
        start = perf_counter()
        found = query_lsh(connection, query_buckets, ids[eligible], limit)
        seconds = perf_counter()-start
        actual = np.asarray([int(row[0]) for row in found])
        if not np.array_equal(actual, expected):
            raise ValueError(f'PostgreSQL and frozen LSH selection differ for query {qid}')
        result.append({'query_file_id': qid, 'returned': len(found), 'sql_seconds': seconds})
    output.mkdir(parents=True)
    with (output/'per_query.csv').open('x', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=result[0].keys()); writer.writeheader(); writer.writerows(result)
    report = {'scope': 'read-only SQL bucket selection constrained to frozen eligible corpus; excludes query extraction, eligibility computation, candidate fetch and reranking',
              'query_count': query_count, 'limit': limit, 'corpus_size': len(ids),
              'query_file_sha256': _digest(query_file), 'large_export_sha256': _digest(large_export/'manifest.json'),
              'index_sha256': _digest(index_dir/'index.npz'), 'code_sha256': _digest(Path(__file__)),
              'per_query_sha256': _digest(output/'per_query.csv')}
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
                         options='-c default_transaction_read_only=on -c statement_timeout=30000') as connection:
        result = run(connection, args.source, args.split, args.artifact, args.fourier,
                     args.large_export, args.index_dir, args.query_file, args.output, query_count=args.query_count)
    print(json.dumps({'query_count': len(result), 'sql_seconds': [r['sql_seconds'] for r in result]}))


if __name__ == '__main__':
    main()
