"""Validation-only pilot of shape and family candidate selection policies."""
from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import sys
from time import perf_counter

import numpy as np
import sklearn

from .ml_candidate_policy import eligible_candidates
from .ml_split import _digest
from .ml_test_sample import _scores
from .ml_validation_comparison import load_inputs


def policies(order, distances, groups, *, pool=100, expanded_pool=400, relative_spread=0.1):
    """Return shape positions; family representatives are expanded only in the family policy."""
    if len(order) < expanded_pool or pool < 10 or expanded_pool < pool:
        raise ValueError('Insufficient eligible candidates')
    first, last = distances[order[0]], distances[order[pool - 1]]
    spread = float((last - first) / max(float(last), 1e-12))
    limit = expanded_pool if spread < relative_spread else pool
    representatives, chosen = [], set()
    for i in order:
        group = int(groups[i])
        if group not in chosen:
            representatives.append(int(i))
            chosen.add(group)
            if len(representatives) == pool:
                break
    families = [int(i) for i in order if int(groups[i]) in chosen]
    return {'fixed_100': list(order[:pool]), 'adaptive_100_400': list(order[:limit]),
            'diverse_100_representatives': representatives,
            'family_100_expanded': families}, spread


def run(source, split, artifact, fourier, output, *, query_count=20):
    if output.exists():
        raise FileExistsError(output)
    rows, base, model = load_inputs(source, split, artifact, fourier)
    assignments = [json.loads(line) for line in (split/'assignments.jsonl').read_text(encoding='utf-8').splitlines()]
    groups_by_id = {int(a['file_id']): int(a['group']) for a in assignments}
    metadata_by_id = {int(r['file_id']): r for r in rows}
    ids = base['file_ids']
    corpus = np.flatnonzero(np.isin(ids, np.r_[base['training_ids'], base['validation_ids']]))
    validation = np.flatnonzero(np.isin(ids, base['validation_ids']))
    validation = validation[np.argsort(ids[validation], kind='stable')]
    if not 1 <= query_count <= len(validation) or len(corpus) <= 400:
        raise ValueError('Invalid validation query count or corpus size')
    queries = validation[np.linspace(0, len(validation)-1, query_count, dtype=int)]
    corpus_ids = ids[corpus]
    metadata = [metadata_by_id[int(i)] for i in corpus_ids]
    groups = np.asarray([groups_by_id[int(i)] for i in corpus_ids])
    vectors = base['vectors'][corpus]
    embedding = model['embedding'][corpus]
    scoring_rows = [(int(corpus_ids[i]), metadata[i]['feature_digest'], vectors[i], None, None)
                    for i in range(len(corpus))]
    per_query = []
    for query in queries:
        own = int(np.flatnonzero(corpus == query)[0])
        eligible, _ = eligible_candidates(metadata, own)
        exact_rmse, exact_cosine = _scores(base['vectors'][query], scoring_rows)
        exact_rmse[~eligible] = np.inf
        exact = set(np.lexsort((corpus_ids, -exact_cosine, exact_rmse))[:10].tolist())
        start = perf_counter()
        distances = np.linalg.norm(embedding - model['embedding'][query], axis=1)
        order = np.lexsort((corpus_ids, distances))
        order = order[eligible[order]]
        variants, spread = policies(order, distances, groups)
        select_seconds = perf_counter() - start
        for name, positions in variants.items():
            start = perf_counter()
            rmse, cosine = _scores(base['vectors'][query], [scoring_rows[i] for i in positions])
            ranked = np.lexsort((corpus_ids[positions], -cosine, rmse))[:10]
            final = {positions[i] for i in ranked}
            per_query.append({'query_file_id': int(ids[query]), 'method': name,
                              'candidate_count': len(positions),
                              'candidate_recall_at_10': len(exact.intersection(positions))/10,
                              'reranked_recall_at_10': len(exact.intersection(final))/10,
                              'relative_spread_first_100': spread,
                              'selection_seconds_all_policies': select_seconds,
                              'rerank_seconds': perf_counter()-start})
    methods = ('fixed_100', 'adaptive_100_400', 'diverse_100_representatives', 'family_100_expanded')
    summary = []
    for method in methods:
        subset = [r for r in per_query if r['method'] == method]
        summary.append({'method': method, 'queries': len(subset),
                        'mean_recall_at_10': float(np.mean([r['reranked_recall_at_10'] for r in subset])),
                        'incomplete_queries': sum(r['reranked_recall_at_10'] < 1 for r in subset),
                        'median_candidate_count': float(np.median([r['candidate_count'] for r in subset])),
                        'max_candidate_count': max(r['candidate_count'] for r in subset),
                        'median_rerank_seconds': float(np.median([r['rerank_seconds'] for r in subset]))})
    output.mkdir(parents=True)
    for name, values in [('per_query.csv', per_query), ('summary.csv', summary)]:
        with (output/name).open('x', encoding='utf-8', newline='') as handle:
            writer = csv.DictWriter(handle, fieldnames=values[0].keys()); writer.writeheader(); writer.writerows(values)
    report = {'scope': 'validation queries and train+validation corpus; no test evaluation or refitting',
              'query_count': query_count, 'corpus_size': len(corpus), 'top_k': 10,
              'selection': 'first 100 distinct existing split groups; expand eligible members for family policy',
              'adaptive_rule': 'use 400 if (distance_100-distance_1)/max(distance_100,1e-12) < 0.1; otherwise 100; exploratory, not tuned',
              'reference': 'shape-level exact weighted RMSE after 36 rotations and identical eligibility',
              'timing_scope': 'in-memory diagnostic; selection time computed jointly for all policies; no PostgreSQL or extraction',
              'source_manifest_sha256': _digest(source/'manifest.json'), 'split_manifest_sha256': _digest(split/'manifest.json'),
              'index_sha256': _digest(artifact/'index.npz'), 'fourier_model_sha256': _digest(fourier/'pca-32.npz'),
              'code_sha256': {name: _digest(Path(__file__).parent/name) for name in
                              ('ml_crowding_validation.py','ml_candidate_policy.py','ml_test_sample.py','ml_validation_comparison.py')},
              'query_ids_sha256': sha256('\n'.join(map(str, sorted(int(ids[q]) for q in queries))).encode('ascii')).hexdigest(),
              'python': sys.version.split()[0], 'numpy': np.__version__, 'sklearn': sklearn.__version__,
              'platform': platform.platform(), 'logical_cpus': os.cpu_count(), 'summary': summary}
    with (output/'report.json').open('x', encoding='utf-8') as handle:
        json.dump(report, handle, indent=2, allow_nan=False)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source', 'split', 'artifact', 'fourier', 'output'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--query-count', type=int, default=20)
    args = parser.parse_args()
    result = run(args.source, args.split, args.artifact, args.fourier, args.output, query_count=args.query_count)
    print(json.dumps(result['summary'], indent=2))


if __name__ == '__main__':
    main()
