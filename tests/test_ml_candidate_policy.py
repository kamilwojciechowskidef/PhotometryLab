import pytest

from photolab.ml_candidate_policy import eligible_candidates, filter_candidate_order


def test_common_policy_excludes_known_matches_before_pool_limit():
    rows = [
        dict(file_id=1, feature_digest="a", manufacturer=" Acme ", catalogue_number="X"),
        dict(file_id=2, feature_digest="a", manufacturer="other", catalogue_number="Y"),
        dict(file_id=3, feature_digest="c", manufacturer="ACME", catalogue_number="x"),
        dict(file_id=4, feature_digest="d", manufacturer=None, catalogue_number="X"),
        dict(file_id=5, feature_digest="e", manufacturer="acme", catalogue_number="Y"),
    ]
    mask, counts = eligible_candidates(rows, 0)
    assert mask.tolist() == [False, False, False, True, True]
    assert counts == {"query": 1, "same_digest": 1, "same_product": 1,
                      "missing_product_metadata": 1,
                      "query_missing_product_metadata": 0, "eligible": 2}
    assert filter_candidate_order([0, 1, 2, 3, 4], mask, 2) == [3, 4]
    assert filter_candidate_order([2, 4, 1, 3], mask, 2) == [4, 3]


def test_missing_query_product_identity_is_not_matched_and_invalid_input_fails():
    rows = [dict(file_id=1, feature_digest="a"), dict(file_id=2, feature_digest="b")]
    mask, counts = eligible_candidates(rows, 0)
    assert mask.tolist() == [False, True]
    assert counts["query_missing_product_metadata"] == 1
    with pytest.raises(ValueError):
        eligible_candidates([dict(file_id=1)], 0)
    with pytest.raises(ValueError):
        filter_candidate_order([0, 0], mask, 2)
