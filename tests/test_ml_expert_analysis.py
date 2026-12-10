import csv
import hashlib
import json

import pytest

from photolab.ml_expert_analysis import analyze
from photolab.ml_expert_report import run
from photolab.ml_review import REVIEW_COLUMNS


def make_inputs(tmp_path, count=10):
    pairs = tmp_path / 'pairs.csv'
    rows = [dict(query_file_id='1', candidate_file_id=str(i+2), query_feature_digest='q', candidate_feature_digest=str(i)) for i in range(count)]
    with pairs.open('w', newline='', encoding='utf-8') as h:
        w = csv.DictWriter(h, fieldnames=rows[0]); w.writeheader(); w.writerows(rows)
    membership = tmp_path / 'membership.json'
    membership.write_text(json.dumps({'pairs_sha256': hashlib.sha256(pairs.read_bytes()).hexdigest(),
        'pairs': [dict(query_file_id=1, candidate_file_id=i+2, classic_rank=i+1,
                       fourier_reranked_rank=i+1, lsh_reranked_rank=i+1) for i in range(count)]}))
    ratings = tmp_path / 'ratings.csv'
    with ratings.open('w', newline='', encoding='utf-8') as h:
        w = csv.DictWriter(h, fieldnames=REVIEW_COLUMNS); w.writeheader()
        for i, row in enumerate(rows): w.writerow({**row, 'human_shape_rating': str(i % 4), 'review_notes': ''})
    return pairs, membership, ratings


def test_complete_ranking_and_missing_positions(tmp_path):
    pairs, membership, ratings = make_inputs(tmp_path)
    report = analyze(pairs, membership, ratings, tmp_path/'result')
    assert report['rated_pairs'] == 10
    assert report['summary'][0]['mean_precision_at_10_complete_queries'] == 0.4
    assert report['summary'][0]['bootstrap_95_percentile_ci_complete_queries'] is None
    rows = list(csv.DictReader(ratings.open(encoding='utf-8')))
    with ratings.open('w', newline='', encoding='utf-8') as h:
        w = csv.DictWriter(h, fieldnames=REVIEW_COLUMNS); w.writeheader(); w.writerows(rows[:-1])
    report = analyze(pairs, membership, ratings, tmp_path/'partial')
    assert report['summary'][0]['rated_top10_positions'] == 9
    assert report['summary'][0]['mean_precision_at_10_complete_queries'] is None


def test_rejects_mismatched_provenance_and_existing_output(tmp_path):
    pairs, membership, ratings = make_inputs(tmp_path)
    analyze(pairs, membership, ratings, tmp_path/'result')
    with pytest.raises(FileExistsError): analyze(pairs, membership, ratings, tmp_path/'result')
    pairs.write_text(pairs.read_text()+'\n')
    with pytest.raises(ValueError, match='provenance'): analyze(pairs, membership, ratings, tmp_path/'other')


def test_report_counts_reviewed_pairs_and_method_overlap(tmp_path):
    pairs, membership, ratings = make_inputs(tmp_path)
    report, details = run(pairs, membership, ratings, tmp_path/'report')
    assert report['rated_pairs'] == 10
    assert details['ratings_distribution'] == {'0': 3, '1': 3, '2': 2, '3': 2}
    assert details['classic_fourier_same_evaluated_pairs'] is True
    assert details['classic_lsh_overlap'] == 10
    assert (tmp_path/'report'/'rating_distribution.html').is_file()
