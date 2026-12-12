"""Produce descriptive tables and a local figure for an expert evaluation."""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

import numpy as np
import plotly.graph_objects as go

from .ml_expert_analysis import METHODS, analyze, digest
from .ml_review import load_pairs, load_reviews, pair_key


def run(pairs_path, membership_path, ratings_path, output):
    result = analyze(pairs_path, membership_path, ratings_path, output)
    pairs = load_pairs(pairs_path)
    ratings = load_reviews(ratings_path, pairs)
    membership = json.loads(membership_path.read_text(encoding='utf-8'))['pairs']
    groups = {'all_sampled_pairs': list(ratings)}
    for method, field in METHODS.items():
        groups[method + '_observed_top10'] = [
            (str(row['query_file_id']), str(row['candidate_file_id']))
            for row in membership if row.get(field) is not None and 1 <= row[field] <= 10
            and (str(row['query_file_id']), str(row['candidate_file_id'])) in ratings]
    counts = []
    for group, keys in groups.items():
        distribution = Counter(int(ratings[key]['human_shape_rating']) for key in keys)
        for rating in range(4):
            counts.append({'group': group, 'rating': rating, 'count': distribution[rating],
                           'denominator': len(keys),
                           'fraction': distribution[rating] / len(keys) if keys else None})
    with (output / 'rating_distribution.csv').open('w', encoding='utf-8', newline='') as h:
        writer = csv.DictWriter(h, fieldnames=counts[0].keys()); writer.writeheader(); writer.writerows(counts)
    fig = go.Figure()
    names = {'all_sampled_pairs': 'Wszystkie ocenione pary', 'classic_observed_top10': 'Klasyczny: ocenione top-10',
             'fourier_observed_top10': 'Fourier: ocenione top-10', 'lsh_observed_top10': 'LSH: ocenione top-10'}
    for rating in range(4):
        fig.add_bar(name=str(rating), x=[names[key] for key in groups],
                    y=[next(row['fraction'] for row in counts if row['group'] == key and row['rating'] == rating)
                       for key in groups],
                    customdata=[len(groups[key]) for key in groups],
                    hovertemplate='Ocena '+str(rating)+'<br>Udział: %{y:.1%}<br>Liczba ocen: %{customdata}<extra></extra>')
    fig.update_layout(barmode='stack', title='Rozkład ocen wybranych par — niepełne pokrycie top-10',
                      yaxis_title='Udział w ocenionych pozycjach', yaxis_tickformat='.0%',
                      legend_title='Ocena podobieństwa', template='plotly_white')
    fig.write_html(output / 'rating_distribution.html', include_plotlyjs=True, full_html=True)
    classic = set(groups['classic_observed_top10']); fourier = set(groups['fourier_observed_top10'])
    comparison = {'classic_fourier_same_evaluated_pairs': classic == fourier,
                  'classic_fourier_overlap': len(classic & fourier),
                  'classic_lsh_overlap': len(classic & set(groups['lsh_observed_top10'])),
                  'ratings_distribution': {str(i): sum(1 for r in ratings.values() if int(r['human_shape_rating']) == i)
                                           for i in range(4)},
                  'source_ratings_sha256': digest(ratings_path),
                  'interpretation': 'selected, overlapping observations; not full ranking metrics'}
    (output / 'descriptive.json').write_text(json.dumps(comparison, indent=2, ensure_ascii=False), encoding='utf-8')
    return result, comparison


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('pairs', 'membership', 'ratings', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    _, summary = run(args.pairs, args.membership, args.ratings, args.output)
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
