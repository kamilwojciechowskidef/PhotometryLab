"""Analyze real blinded expert ratings; missing judgements are never imputed."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np

from .ml_review import load_pairs, load_reviews, pair_key

METHODS = {'classic': 'classic_rank', 'fourier': 'fourier_reranked_rank', 'lsh': 'lsh_reranked_rank'}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def analyze(pairs_path, membership_path, ratings_path, output, *, seed=20261209):
    pairs = load_pairs(pairs_path)
    membership = json.loads(membership_path.read_text(encoding='utf-8'))
    if membership.get('pairs_sha256') != digest(pairs_path):
        raise ValueError('Membership provenance does not match the pairs file')
    rows = membership.get('pairs', [])
    by_key = {(str(r['query_file_id']), str(r['candidate_file_id'])): r for r in rows}
    if len(by_key) != len(rows) or set(by_key) != {pair_key(p) for p in pairs}:
        raise ValueError('Membership must cover exactly the frozen pairs')
    reviews = load_reviews(ratings_path, pairs)
    if not ratings_path.is_file():
        raise FileNotFoundError(ratings_path)
    queries = sorted({p['query_file_id'] for p in pairs}, key=int)
    per_query = []
    for query in queries:
        for method, rank_field in METHODS.items():
            selected = [(key, row[rank_field]) for key, row in by_key.items()
                        if key[0] == query and row.get(rank_field) is not None and row[rank_field] <= 10]
            ranks = [rank for _, rank in selected]
            if any(not isinstance(rank, int) or rank < 1 for rank in ranks) or len(ranks) != len(set(ranks)):
                raise ValueError('Invalid or duplicated rank in membership')
            observed = [int(reviews[key]['human_shape_rating']) for key, _ in selected if key in reviews]
            complete = len(ranks) == 10 and len(observed) == 10
            per_query.append({'query_file_id': query, 'method': method,
                              'sampled_top10': len(ranks), 'rated_top10': len(observed),
                              'mean_observed_rating': float(np.mean(observed)) if observed else None,
                              'precision_at_10_rating_ge_2': sum(x >= 2 for x in observed) / 10 if complete else None})
    rng = np.random.default_rng(seed)
    summary = []
    for method in METHODS:
        subset = [r for r in per_query if r['method'] == method]
        precision = [r['precision_at_10_rating_ge_2'] for r in subset if r['precision_at_10_rating_ge_2'] is not None]
        observed_means = [r['mean_observed_rating'] for r in subset if r['mean_observed_rating'] is not None]
        observed_ci = None
        if len(observed_means) >= 2:
            samples = rng.choice(np.asarray(observed_means), size=(10000, len(observed_means)), replace=True).mean(axis=1)
            observed_ci = [float(x) for x in np.quantile(samples, [.025, .975])]
        ci = None
        if len(precision) >= 2:
            vals = np.asarray(precision)
            means = rng.choice(vals, size=(10000, len(vals)), replace=True).mean(axis=1)
            ci = [float(x) for x in np.quantile(means, [.025, .975])]
        summary.append({'method': method, 'queries': len(subset),
                        'sampled_top10_positions': sum(r['sampled_top10'] for r in subset),
                        'rated_top10_positions': sum(r['rated_top10'] for r in subset),
                        'queries_with_rated_top10': len(observed_means),
                        'mean_query_rating_observed_top10': float(np.mean(observed_means)) if observed_means else None,
                        'bootstrap_95_percentile_ci_observed_query_mean': observed_ci,
                        'complete_top10_queries': len(precision),
                        'mean_precision_at_10_complete_queries': float(np.mean(precision)) if precision else None,
                        'bootstrap_95_percentile_ci_complete_queries': ci})
    report = {'scope': 'descriptive ratings of sampled pairs; complete-top10 queries only for precision',
              'limitations': ['Missing ratings are not zero.', 'Observed top-10 positions and complete-top10 queries are selected and may not represent all queries.',
                              'One reviewer does not establish inter-rater agreement.', 'Same source population; product aliases may remain.'],
              'relevance_rule': 'rating >= 2 on 0–3 scale; descriptive threshold, no tuning',
              'pairs_sha256': digest(pairs_path), 'membership_sha256': digest(membership_path),
              'ratings_sha256': digest(ratings_path), 'pair_count': len(pairs), 'rated_pairs': len(reviews),
              'bootstrap_seed': seed, 'bootstrap_resamples': 10000, 'summary': summary}
    output.mkdir(parents=True, exist_ok=False)
    (output/'report.json').write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False), encoding='utf-8')
    with (output/'per_query.csv').open('w', encoding='utf-8', newline='') as h:
        writer = csv.DictWriter(h, fieldnames=per_query[0].keys()); writer.writeheader(); writer.writerows(per_query)
    with (output/'summary.csv').open('w', encoding='utf-8', newline='') as h:
        writer = csv.DictWriter(h, fieldnames=summary[0].keys()); writer.writeheader(); writer.writerows(summary)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('pairs', 'membership', 'ratings', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    result = analyze(args.pairs, args.membership, args.ratings, args.output)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
