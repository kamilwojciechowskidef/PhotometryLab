from types import SimpleNamespace

import pytest

from photolab.ml_ui import choose_cluster_count, has_second_pca_dimension


def test_pca_dimension_ignores_numerical_noise():
    assert not has_second_pca_dimension([1.0, 0.0])
    assert not has_second_pca_dimension([1.0, 1e-17])
    assert has_second_pca_dimension([0.8, 0.2])


def test_three_luminaires_use_two_groups_without_invalid_slider():
    captions = []
    st = SimpleNamespace(caption=captions.append,
                         slider=lambda *args, **kwargs: pytest.fail("Slider has equal limits"))
    assert choose_cluster_count(st, 3) == 2
    assert captions


def test_more_luminaires_offer_valid_slider_range():
    calls = []
    st = SimpleNamespace(caption=lambda message: None,
                         slider=lambda label, **kwargs: calls.append(kwargs) or kwargs["value"])
    assert choose_cluster_count(st, 4) == 3
    assert calls == [{"min_value": 2, "max_value": 3, "value": 3}]


def test_too_few_luminaires_are_rejected():
    with pytest.raises(ValueError, match="at least three"):
        choose_cluster_count(None, 2)
