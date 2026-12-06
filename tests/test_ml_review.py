import csv

import pytest

from photolab.ml_review import load_pairs, load_reviews, pair_key, save_review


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
