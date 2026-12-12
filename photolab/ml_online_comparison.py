"""Bounded read-only comparison including PostgreSQL vector retrieval."""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import sys
from time import perf_counter

import numpy as np
import psycopg

from .database import database_url
from .features import FEATURE_VERSION, build_feature, feature_bucket_matrix
from .ml_candidate_policy import eligible_candidates
from .ml_fourier_pca import fourier_magnitude
from .ml_large_crowding import peak_memory, read_query_file
from .ml_split import _digest, load_export
from .ml_test_sample import _scores
from .ml_validation_comparison import load_inputs
from .storage import photometry_from_data


def fetch_vectors(connection, ids, expected_vectors, expected_digests, *, batch_size=500):
    """Fetch current DB vectors and fail closed on missing or changed records."""
    loaded = np.empty((len(ids), 684), dtype=np.float32)
    for start in range(0, len(ids), batch_size):
        stop = min(start+batch_size, len(ids))
        subset = [int(x) for x in ids[start:stop]]
        found = connection.execute('''SELECT file_id, feature_digest, vector FROM photolab.feature_sets
                                      WHERE algorithm_version=%s AND file_id=ANY(%s)''',
                                   (FEATURE_VERSION, subset)).fetchall()
        mapping = {int(i): (d, v) for i, d, v in found}
        if len(mapping) != len(subset):
            raise ValueError('Database feature records missing or duplicated')
        for offset, file_id in enumerate(subset):
            digest, vector = mapping[file_id]
            value = np.asarray(vector, dtype=np.float32)
            if digest.strip() != str(expected_digests[start+offset]) or not np.array_equal(value, expected_vectors[start+offset]):
                raise ValueError(f'Database feature differs from frozen corpus for file {file_id}')
            loaded[start+offset] = value
    return loaded


def run(connection, source, split, artifact, fourier, query_file, output, *, query_count=5, pool=400,
        large_export=None, index_dir=None):
    if output.exists():
        raise FileExistsError(output)
    ids_requested = read_query_file(query_file, split)
    rows, base, fourier_model = load_inputs(source, split, artifact, fourier)
    if not 1 <= query_count <= len(ids_requested) or pool < 10:
        raise ValueError('Invalid query count or pool')
    query_ids = ids_requested[:query_count]
    if not set(query_ids) <= set(map(int, base['validation_ids'])):
        raise ValueError('All queries must be validation records')
    metadata_map = {int(r['file_id']): r for r in rows}
    if (large_export is None) != (index_dir is None):
        raise ValueError('Provide large export and index together')
    setup_started = perf_counter()
    if large_export:
        large_rows, large_vectors = load_export(large_export, max_shapes=150000)
        old = json.loads((index_dir/'report.json').read_text(encoding='utf-8'))
        if (len(large_rows) < 100000 or old.get('index_size') != 100000 or
                old.get('source_export_sha256') != _digest(large_export/'manifest.json') or
                old.get('source_model_sha256') != _digest(fourier/'pca-32.npz') or
                old.get('index_sha256') != _digest(index_dir/'index.npz')):
            raise ValueError('Large index provenance mismatch')
        positions = np.linspace(0, len(large_rows)-1, 100000, dtype=int)
        metadata = [large_rows[i] for i in positions]; vectors = large_vectors[positions]
        del large_rows, large_vectors
        ids = np.asarray([r['file_id'] for r in metadata]); digests = np.asarray([r['feature_digest'] for r in metadata])
        pca = (vectors-base['mean']) @ base['components'].T
        with np.load(index_dir/'index.npz', allow_pickle=False) as index:
            if not np.array_equal(index['file_ids'], ids):
                raise ValueError('Large index ID order mismatch')
            fembedding = index['embedding']
    else:
        positions = np.flatnonzero(np.isin(base['file_ids'], np.r_[base['training_ids'], base['validation_ids']]))
        ids = base['file_ids'][positions]; vectors = base['vectors'][positions]
        digests = base['digests'][positions]; pca = base['embedding'][positions]
        fembedding = fourier_model['embedding'][positions]
        metadata = [metadata_map[int(i)] for i in ids]
    buckets = feature_bucket_matrix(vectors)
    setup_seconds = perf_counter()-setup_started
    base_positions = {int(value): i for i, value in enumerate(base['file_ids'])}
    connection.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
    result = []
    for qid in query_ids:
        t = perf_counter()
        record = connection.execute('SELECT data FROM photolab.photometries WHERE file_id=%s', (qid,)).fetchone()
        query_read = perf_counter()-t
        if record is None:
            raise ValueError('Missing query photometry')
        t = perf_counter()
        feature = build_feature(photometry_from_data(record[0])); query = feature.vector
        extraction = perf_counter()-t
        own = base_positions[qid]
        if feature.digest != str(base['digests'][own]) or not np.array_equal(query, base['vectors'][own]):
            raise ValueError('Query feature differs from frozen corpus')
        t = perf_counter()
        eligible, _ = eligible_candidates([metadata_map[qid]] + metadata, 0)
        eligible = eligible[1:]
        eligible_positions = np.flatnonzero(eligible)
        filter_seconds = perf_counter()-t
        t = perf_counter()
        current = fetch_vectors(connection, ids[eligible_positions], vectors[eligible_positions], digests[eligible_positions])
        reference_fetch = perf_counter()-t
        t = perf_counter()
        ref_rmse = np.empty(len(eligible_positions)); ref_cosine = np.empty(len(eligible_positions))
        for offset in range(0, len(eligible_positions), 2048):
            part = eligible_positions[offset:offset+2048]
            ref_rmse[offset:offset+len(part)], ref_cosine[offset:offset+len(part)] = _scores(
                query, [(int(ids[i]), str(digests[i]), current[offset+j], None, None) for j, i in enumerate(part)])
        ref_order = np.lexsort((ids[eligible_positions], -ref_cosine, ref_rmse))[:10]
        exact = set(map(int, eligible_positions[ref_order]))
        reference_rank = perf_counter()-t
        common = query_read + extraction + filter_seconds
        result.append({'query_file_id': qid, 'method': 'exact_db', 'query_read_seconds': query_read,
                       'feature_seconds': extraction, 'filter_seconds': filter_seconds,
                       'transform_select_seconds': 0., 'candidate_fetch_seconds': reference_fetch,
                       'exact_rank_seconds': reference_rank, 'total_seconds': common+reference_fetch+reference_rank,
                       'candidate_count': len(eligible_positions), 'recall_at_10': 1.0})
        for method in ('LSH_memory', 'PCA_memory', 'Fourier_PCA_memory'):
            t = perf_counter()
            if method == 'LSH_memory':
                matches = np.count_nonzero(buckets == np.asarray(feature.buckets), axis=1)
                order = np.lexsort((ids, -matches)); order = order[(matches[order] > 0) & eligible[order]]
            else:
                embedded = ((query - base['mean']) @ base['components'].T if method == 'PCA_memory' else
                            (fourier_magnitude(query) - fourier_model['mean']) @ fourier_model['components'].T)
                db_embeddings = pca if method == 'PCA_memory' else fembedding
                distances = np.linalg.norm(db_embeddings-embedded, axis=1)
                order = np.lexsort((ids, distances)); order = order[eligible[order]]
            chosen = order[:pool]; selection = perf_counter()-t
            t = perf_counter()
            current = fetch_vectors(connection, ids[chosen], vectors[chosen], digests[chosen])
            candidate_fetch = perf_counter()-t
            t = perf_counter()
            rmse, cosine = _scores(query, [(int(ids[i]), str(digests[i]), current[j], None, None)
                                           for j, i in enumerate(chosen)])
            top = np.lexsort((ids[chosen], -cosine, rmse))[:10]
            final = set(map(int, chosen[top])); rank_seconds = perf_counter()-t
            result.append({'query_file_id': qid, 'method': method, 'query_read_seconds': query_read,
                           'feature_seconds': extraction, 'filter_seconds': filter_seconds,
                           'transform_select_seconds': selection, 'candidate_fetch_seconds': candidate_fetch,
                           'exact_rank_seconds': rank_seconds, 'total_seconds': common+selection+candidate_fetch+rank_seconds,
                           'candidate_count': len(chosen), 'recall_at_10': len(final & exact)/10})
    output.mkdir(parents=True)
    with (output/'per_query.csv').open('x', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=result[0].keys()); writer.writeheader(); writer.writerows(result)
    report = {'scope': 'bounded corpus; read-only PostgreSQL current vectors; LSH/PCA/Fourier selections in RAM; not production end-to-end',
              'query_count': query_count, 'pool': pool, 'corpus_size': len(ids),
              'query_file_sha256': _digest(query_file), 'source_sha256': _digest(source/'manifest.json'),
              'split_sha256': _digest(split/'manifest.json'), 'index_sha256': _digest(artifact/'index.npz'),
              'fourier_model_sha256': _digest(fourier/'pca-32.npz'), 'code_sha256': _digest(Path(__file__)),
              'large_export_sha256': _digest(large_export/'manifest.json') if large_export else None,
              'large_index_sha256': _digest(index_dir/'index.npz') if index_dir else None,
              'offline_setup_seconds': setup_seconds,
              'per_query_sha256': _digest(output/'per_query.csv'), 'python': sys.version.split()[0],
              'numpy': np.__version__, 'platform': platform.platform(), 'timestamp_utc': datetime.now(timezone.utc).isoformat(),
              'peak_working_set_bytes_windows': peak_memory(),
              'timing_limitations': 'warm shared connection and indexes; query read/extraction/filter measured once and shared; methods fixed order; reference computed first; setup and DB connection excluded'}
    with (output/'report.json').open('x', encoding='utf-8') as handle: json.dump(report, handle, indent=2, allow_nan=False)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source','split','artifact','fourier','query-file','output'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--env-file', type=Path, default=Path('.env'))
    parser.add_argument('--query-count', type=int, default=5)
    parser.add_argument('--pool', type=int, default=400)
    parser.add_argument('--large-export', type=Path)
    parser.add_argument('--index-dir', type=Path)
    args = parser.parse_args()
    with psycopg.connect(database_url(args.env_file), connect_timeout=5,
                         options='-c default_transaction_read_only=on -c statement_timeout=120000') as connection:
        result = run(connection, args.source, args.split, args.artifact, args.fourier,
                     args.query_file, args.output, query_count=args.query_count, pool=args.pool,
                     large_export=args.large_export, index_dir=args.index_dir)
    print(json.dumps({'rows': len(result), 'queries': args.query_count}))


if __name__ == '__main__':
    main()
