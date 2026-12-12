"""Explain known validation retrieval failures without selecting parameters."""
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
import sklearn

from .ml_candidate_policy import eligible_candidates, product_key
from .ml_fourier_pca import fourier_magnitude
from .ml_large_crowding import peak_memory
from .ml_split import _digest, load_export
from .ml_test_sample import _scores
from .ml_validation_comparison import load_inputs


def ranking(distances, ids, eligible):
    order = np.lexsort((ids, distances))
    order = order[eligible[order]]
    ranks = np.zeros(len(ids), dtype=np.int64)
    ranks[order] = np.arange(1, len(order)+1)
    return order, ranks


def reflected(vector):
    return np.asarray(vector).reshape(36, 19)[(-np.arange(36)) % 36].reshape(-1)


def run(source, split, artifact, fourier, large_export, index_dir, output, query_ids):
    if output.exists():
        raise FileExistsError(output)
    start = perf_counter()
    original_rows, base, model = load_inputs(source, split, artifact, fourier)
    if not query_ids or len(set(query_ids)) != len(query_ids) or not set(query_ids) <= set(map(int, base['validation_ids'])):
        raise ValueError('Queries must be unique validation IDs')
    all_rows, all_vectors = load_export(large_export, max_shapes=150000)
    historical = json.loads((index_dir/'report.json').read_text(encoding='utf-8'))
    if (historical['index_size'] != 100000 or historical['source_export_sha256'] != _digest(large_export/'manifest.json')
        or historical['source_model_sha256'] != _digest(fourier/'pca-32.npz')
        or historical['index_sha256'] != _digest(index_dir/'index.npz')):
        raise ValueError('Index provenance mismatch')
    selected = np.linspace(0, len(all_rows)-1, 100000, dtype=int)
    rows = [all_rows[i] for i in selected]; vectors = all_vectors[selected]
    del all_rows, all_vectors
    ids = np.asarray([r['file_id'] for r in rows])
    with np.load(index_dir/'index.npz', allow_pickle=False) as data:
        if not np.array_equal(data['file_ids'], ids):
            raise ValueError('Index ID order mismatch')
        embedding = data['embedding']
    if embedding.shape != (100000, 32) or not np.isfinite(embedding).all():
        raise ValueError('Invalid embedding')
    fft = np.empty((len(ids), 361), dtype=np.float32)
    for offset in range(0, len(ids), 2048):
        fft[offset:offset+2048] = fourier_magnitude(vectors[offset:offset+2048])
    source_by_id = {int(r['file_id']): r for r in original_rows}
    query_position = {int(i): n for n, i in enumerate(base['file_ids'])}
    details, queries = [], []
    for qid in query_ids:
        pos = query_position[qid]; query = base['vectors'][pos]
        eligible, eligibility = eligible_candidates([source_by_id[qid]]+rows, 0); eligible = eligible[1:]
        qfft = fourier_magnitude(query)
        fpca = (qfft-model['mean']) @ model['components'].T
        fft_dist = np.linalg.norm(fft-qfft, axis=1)
        pca_dist = np.linalg.norm(embedding-fpca, axis=1)
        pca_order, pca_ranks = ranking(pca_dist, ids, eligible)
        _, fft_ranks = ranking(fft_dist, ids, eligible)
        rmse = np.empty(len(ids)); cosine = np.empty(len(ids))
        for offset in range(0, len(ids), 2048):
            end = min(offset+2048, len(ids))
            block = [(int(ids[i]), rows[i]['feature_digest'], vectors[i], None, None) for i in range(offset, end)]
            rmse[offset:end], cosine[offset:end] = _scores(query, block)
        rmse[~eligible] = np.inf
        exact = np.lexsort((ids, -cosine, rmse))[:10]
        query_asymmetry = float(_scores(query, [(0, '', reflected(query), None, None)])[0][0])
        close_rows = [(int(ids[i]), rows[i]['feature_digest'], vectors[i], None, None) for i in pca_order[:2000]]
        crowd, _ = _scores(vectors[pca_order[0]], close_rows)
        for exact_rank, i in enumerate(exact, 1):
            mirror_rmse = float(_scores(query, [(0, '', reflected(vectors[i]), None, None)])[0][0])
            candidate_asymmetry = float(_scores(vectors[i], [(0, '', reflected(vectors[i]), None, None)])[0][0])
            details.append({'query_file_id': qid, 'candidate_file_id': int(ids[i]), 'exact_rank': exact_rank,
                            'exact_rmse': float(rmse[i]), 'fft_rank': int(fft_ranks[i]),
                            'pca_rank': int(pca_ranks[i]), 'fft_distance': float(fft_dist[i]),
                            'pca_distance': float(pca_dist[i]), 'mirror_query_distance': mirror_rmse,
                            'candidate_reflection_asymmetry': candidate_asymmetry,
                            'candidate_missing_product_metadata': int(product_key(rows[i]) is None)})
        queries.append({'query_file_id': qid, 'pca_pool_for_top10': int(max(pca_ranks[exact])),
                        'fft_pool_for_top10': int(max(fft_ranks[exact])),
                        'pca_recall_100': float(np.mean(pca_ranks[exact] <= 100)),
                        'pca_recall_400': float(np.mean(pca_ranks[exact] <= 400)),
                        'crowd_first2000_within_1e-3_of_first': int(np.sum(crowd <= 1e-3)),
                        'query_reflection_asymmetry': query_asymmetry,
                        'query_missing_product_metadata': eligibility['query_missing_product_metadata'],
                        'corpus_missing_product_metadata': eligibility['missing_product_metadata']})
    output.mkdir(parents=True)
    for name, records in [('per_query.csv', queries), ('top10.csv', details)]:
        with (output/name).open('x', encoding='utf-8', newline='') as handle:
            writer = csv.DictWriter(handle, fieldnames=records[0].keys()); writer.writeheader(); writer.writerows(records)
    report = {'scope': 'previously observed validation failures, exploratory; no tuning or test evaluation',
              'query_ids': query_ids, 'candidate_corpus_size': len(ids),
              'reflection': 'mirror C -> -C, then minimum weighted distance over discrete C rotations; not full photometric symmetry',
              'crowding': 'distance <= 0.001 from first PCA neighbour among first 2000 eligible, not a clustering count',
              'large_index_sha256': _digest(index_dir/'index.npz'), 'large_export_sha256': _digest(large_export/'manifest.json'),
              'source_sha256': _digest(source/'manifest.json'), 'split_sha256': _digest(split/'manifest.json'),
              'model_sha256': _digest(fourier/'pca-32.npz'), 'code_sha256': _digest(Path(__file__)),
              'top10_sha256': _digest(output/'top10.csv'), 'per_query_sha256': _digest(output/'per_query.csv'),
              'elapsed_seconds': perf_counter()-start, 'peak_working_set_bytes_windows': peak_memory(),
              'timestamp_utc': datetime.now(timezone.utc).isoformat(), 'python': sys.version.split()[0],
              'numpy': np.__version__, 'sklearn': sklearn.__version__, 'platform': platform.platform()}
    with (output/'report.json').open('x', encoding='utf-8') as handle: json.dump(report, handle, indent=2, allow_nan=False)
    return queries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source','split','artifact','fourier','large-export','index-dir','output'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--query-ids', nargs='+', type=int, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.source, args.split, args.artifact, args.fourier,
                         args.large_export, args.index_dir, args.output, args.query_ids), indent=2))


if __name__ == '__main__':
    main()
