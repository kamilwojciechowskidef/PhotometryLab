"""Private audit of which retrieval pools contain blinded expert candidates."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from .features import feature_buckets, feature_bucket_matrix
from .ml_candidate_policy import eligible_candidates
from .ml_fourier_pca import fourier_magnitude
from .ml_split import _digest, load_export
from .ml_test_sample import _scores
from .ml_validation_comparison import load_inputs


def run(source, split, artifact, fourier, large_export, index_dir, sample_dir, output):
    if output.exists(): raise FileExistsError(output)
    sample_report = json.loads((sample_dir/'report.json').read_text(encoding='utf-8'))
    if (sample_report.get('pairs_sha256') != _digest(sample_dir/'pairs.csv') or
            sample_report.get('queries_sha256') != _digest(sample_dir/'queries.csv') or
            sample_report.get('large_index_sha256') != _digest(index_dir/'index.npz') or
            sample_report.get('model_sha256') != _digest(fourier/'pca-32.npz')):
        raise ValueError('Expert sample provenance mismatch')
    with (sample_dir/'pairs.csv').open(encoding='utf-8-sig', newline='') as h: pairs = list(csv.DictReader(h))
    with (sample_dir/'queries.csv').open(encoding='utf-8-sig', newline='') as h: query_rows = list(csv.DictReader(h))
    if len(pairs) != 500 or len(query_rows) != 50: raise ValueError('Unexpected expert sample size')
    _, _, model = load_inputs(source, split, artifact, fourier)
    all_rows, all_vectors = load_export(large_export, max_shapes=150000)
    index_report = json.loads((index_dir/'report.json').read_text(encoding='utf-8'))
    if (index_report.get('source_export_sha256') != _digest(large_export/'manifest.json') or
            index_report.get('index_sha256') != _digest(index_dir/'index.npz')):
        raise ValueError('Index provenance mismatch')
    selected = np.linspace(0, len(all_rows)-1, 100000, dtype=int)
    rows = [all_rows[i] for i in selected]; vectors = all_vectors[selected]
    ids = np.asarray([r['file_id'] for r in rows]); by_id = {int(r['file_id']): i for i,r in enumerate(all_rows)}
    with np.load(index_dir/'index.npz', allow_pickle=False) as index:
        if not np.array_equal(index['file_ids'], ids): raise ValueError('Index order mismatch')
        embedding = index['embedding']
    buckets = feature_bucket_matrix(vectors)
    membership = []; start = perf_counter()
    for query_row in query_rows:
        qid = int(query_row['file_id']); qi = by_id[qid]; query = all_vectors[qi]; qrow = all_rows[qi]
        eligible, _ = eligible_candidates([qrow]+rows, 0); eligible = eligible[1:]
        scores = np.empty(len(ids)); cosines = np.empty(len(ids))
        for offset in range(0, len(ids), 2048):
            end = min(offset+2048, len(ids))
            scores[offset:end], cosines[offset:end] = _scores(query, [(int(ids[i]), rows[i]['feature_digest'], vectors[i], None, None) for i in range(offset,end)])
        scores[~eligible] = np.inf
        exact = np.lexsort((ids, -cosines, scores)); exact = exact[eligible[exact]]
        transformed = (fourier_magnitude(query)-model['mean']) @ model['components'].T
        distances = np.linalg.norm(embedding-transformed, axis=1)
        f_candidates = np.lexsort((ids, distances)); f_candidates = f_candidates[eligible[f_candidates]][:2000]
        f = f_candidates[np.lexsort((ids[f_candidates], -cosines[f_candidates], scores[f_candidates]))]
        matches = np.count_nonzero(buckets == np.asarray(feature_buckets(query)), axis=1)
        l_candidates = np.lexsort((ids, -matches)); l_candidates = l_candidates[(matches[l_candidates] > 0) & eligible[l_candidates]][:2000]
        l = l_candidates[np.lexsort((ids[l_candidates], -cosines[l_candidates], scores[l_candidates]))]
        pools = {'classic_top10': set(map(int, ids[exact[:10]])), 'fourier_top10': set(map(int, ids[f[:10]])),
                 'fourier_pool2000': set(map(int, ids[f])), 'lsh_top10': set(map(int, ids[l[:10]])),
                 'lsh_pool2000': set(map(int, ids[l]))}
        def rank_map(order): return {int(ids[pos]): rank for rank, pos in enumerate(order, 1)}
        ranks = {'classic_rank': rank_map(exact), 'fourier_candidate_rank': rank_map(f_candidates),
                 'fourier_reranked_rank': rank_map(f), 'lsh_candidate_rank': rank_map(l_candidates),
                 'lsh_reranked_rank': rank_map(l)}
        for pair in pairs:
            if int(pair['query_file_id']) == qid:
                candidate = int(pair['candidate_file_id'])
                membership.append({'query_file_id': qid, 'candidate_file_id': candidate,
                                   **{name: candidate in values for name, values in pools.items()},
                                   **{name: values.get(candidate) for name, values in ranks.items()}})
    if len(membership) != 500: raise ValueError('Pairs do not match expert queries')
    result = {'scope': 'private method-pool membership audit; no ratings or tuning',
              'pairs_sha256': _digest(sample_dir/'pairs.csv'), 'sample_report_sha256': _digest(sample_dir/'report.json'),
              'code_sha256': _digest(Path(__file__)), 'elapsed_seconds': perf_counter()-start,
              'counts': {name: sum(row[name] for row in membership) for name in
                         ('classic_top10','fourier_top10','fourier_pool2000','lsh_top10','lsh_pool2000')},
              'pairs': membership}
    with output.open('x', encoding='utf-8') as h: json.dump(result, h, indent=2, allow_nan=False)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source','split','artifact','fourier','large-export','index-dir','sample-dir','output'):
        parser.add_argument('--'+name, type=Path, required=True)
    args = parser.parse_args()
    result = run(args.source, args.split, args.artifact, args.fourier, args.large_export,
                 args.index_dir, args.sample_dir, args.output)
    print(json.dumps(result['counts']))


if __name__ == '__main__':
    main()
