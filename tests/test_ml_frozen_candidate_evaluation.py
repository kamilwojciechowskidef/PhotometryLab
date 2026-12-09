import numpy as np
import pytest

from photolab.ml_frozen_candidate_evaluation import reference_top10


def test_reference_excludes_ineligible_and_uses_cosine_then_id_for_ties():
    ids = np.arange(12, 0, -1)
    distances = np.ones(12)
    cosines = np.arange(12) / 100
    eligible = np.ones(12, dtype=bool); eligible[11] = False
    result = reference_top10(ids, distances, cosines, eligible)
    assert 11 not in result and result[0] == 10
    eligible[:3] = False
    with pytest.raises(ValueError, match='Too few'):
        reference_top10(ids, distances, cosines, eligible)
