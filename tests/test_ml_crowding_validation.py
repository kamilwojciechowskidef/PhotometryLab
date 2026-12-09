import numpy as np
import pytest

from photolab.ml_crowding_validation import policies


def test_family_expansion_keeps_all_members_and_reference_unit_is_shape():
    order = np.arange(500)
    groups = np.arange(500)
    groups[1] = groups[0]
    distances = np.linspace(1., 1.01, 500)
    result, spread = policies(order, distances, groups)
    assert spread < .1
    assert len(result['fixed_100']) == 100
    assert len(result['adaptive_100_400']) == 400
    assert 1 not in result['diverse_100_representatives']
    assert 1 in result['family_100_expanded']
    assert len(result['family_100_expanded']) == 101


def test_adaptive_policy_retains_base_pool_when_spread_is_large():
    order = np.arange(500)
    result, spread = policies(order, np.arange(500, dtype=float), np.arange(500))
    assert spread >= .1
    assert len(result['adaptive_100_400']) == 100
    with pytest.raises(ValueError, match='Insufficient'):
        policies(order[:399], np.arange(500, dtype=float), np.arange(500))
