import csv

import pytest

from photolab.ml_review import (expert_review_path, load_pairs, load_reviews,
                                load_verified_pair, latest_expert_review_path, pair_key,
                                save_expert_review, save_review)


def _pairs(path):
    rows = [
        {"query_file_id": "1", "candidate_file_id": "2", "query_feature_digest": "a",
         "candidate_feature_digest": "b"},
        {"query_file_id": "1", "candidate_file_id": "3", "query_feature_digest": "a",
         "candidate_feature_digest": "c"},
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    return load_pairs(path)


def test_review_save_preserves_previous_ratings_and_allows_correction(tmp_path):
    pairs = _pairs(tmp_path / "pairs.csv")
    output = tmp_path / "ratings.csv"
    save_review(output, pairs, pairs[0], 2, "pierwsza uwaga")
    save_review(output, pairs, pairs[1], 0, "")
    save_review(output, pairs, pairs[0], 3, "korekta")
    reviews = load_reviews(output, pairs)
    assert len(reviews) == 2
    assert reviews[pair_key(pairs[0])]["human_shape_rating"] == "3"
    assert reviews[pair_key(pairs[0])]["review_notes"] == "korekta"
    assert reviews[pair_key(pairs[1])]["human_shape_rating"] == "0"


def test_review_rejects_changed_pair_digest_without_modifying_file(tmp_path):
    pairs = _pairs(tmp_path / "pairs.csv")
    output = tmp_path / "ratings.csv"
    save_review(output, pairs, pairs[0], 1, "")
    before = output.read_bytes()
    changed = {**pairs[0], "candidate_feature_digest": "other"}
    with pytest.raises(ValueError, match="Para nie należy"):
        save_review(output, pairs, changed, 2, "")
    assert output.read_bytes() == before


def test_review_rejects_rating_outside_scale(tmp_path):
    pairs = _pairs(tmp_path / "pairs.csv")
    with pytest.raises(ValueError, match="0–3"):
        save_review(tmp_path / "ratings.csv", pairs, pairs[0], 4, "")


def test_expert_review_paths_are_separate_and_confined(tmp_path):
    assert expert_review_path(tmp_path, 'anna_1') != expert_review_path(tmp_path, 'jan_2')
    assert expert_review_path(tmp_path, 'Anna') == expert_review_path(tmp_path, 'anna')
    with pytest.raises(ValueError):
        expert_review_path(tmp_path, '../escape')


def test_expert_review_versions_preserve_history_and_independent_profiles(tmp_path):
    pairs = _pairs(tmp_path/'pairs.csv')
    first = save_expert_review(tmp_path, 'anna', pairs, pairs[0], 1, 'pierwsza')
    before = first.read_bytes()
    second = save_expert_review(tmp_path, 'anna', pairs, pairs[0], 3, 'zmiana')
    other = save_expert_review(tmp_path, 'jan', pairs, pairs[1], 0, '')
    assert first.read_bytes() == before and first != second
    assert latest_expert_review_path(tmp_path, 'anna') == second
    assert load_reviews(first, pairs)[pair_key(pairs[0])]['human_shape_rating'] == '1'
    assert load_reviews(second, pairs)[pair_key(pairs[0])]['human_shape_rating'] == '3'
    assert pair_key(pairs[0]) not in load_reviews(other, pairs)


def test_expert_pair_rejects_changed_photometry(monkeypatch):
    from photolab.models import Photometry
    from photolab.storage import photometry_to_data
    item = Photometry('a', 'test', 'm', 'n', [0], [0, 90], [[10, 5]], 'radial', 'cd', 1).validate()
    saved = {'sha256': 'x', 'photometry_schema_version': 1, 'photometry_application_version': 'v',
             'photometry_sha256': 'p', 'feature_version': 'v', 'feature_digest': 'd',
             'feature_vector_sha256': 'f', 'photometry': photometry_to_data(item)}
    current = {1: dict(saved), 2: dict(saved)}
    monkeypatch.setattr('photolab.ml_snapshot.read_records', lambda *args: current)
    monkeypatch.setattr('photolab.ml_groups.load_product_keys', lambda *args: [('m', 'n'), ('m', 'n')])
    snapshot = {'records': {'1': saved, '2': saved}, 'product_keys': {'1': ['m', 'n'], '2': ['m', 'n']}}
    assert set(load_verified_pair(None, [1, 2], snapshot)) == {1, 2}
    current[2]['photometry_sha256'] = 'changed'
    with pytest.raises(ValueError, match='zmieniły'):
        load_verified_pair(None, [1, 2], snapshot)
    current[2]['photometry_sha256'] = 'p'
    snapshot['product_keys']['2'] = ['m', 'other']
    with pytest.raises(ValueError, match='Metadane'):
        load_verified_pair(None, [1, 2], snapshot)
