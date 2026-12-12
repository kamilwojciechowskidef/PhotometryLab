import numpy as np

from photolab.ml_fourier_pca import fourier_magnitude
from photolab.ml_hard_query_audit import ranking, reflected


def test_ranking_filters_before_assigning_stable_ranks():
    order, ranks = ranking(np.array([1., 1., 0., 2.]), np.array([3, 2, 1, 4]),
                           np.array([True, True, False, True]))
    assert order.tolist() == [1, 0, 3]
    assert ranks.tolist() == [2, 1, 0, 3]


def test_reflection_preserves_fft_magnitudes_and_is_involution():
    x = np.random.default_rng(42).random(684, dtype=np.float32)
    np.testing.assert_array_equal(reflected(reflected(x)), x)
    np.testing.assert_allclose(fourier_magnitude(reflected(x)), fourier_magnitude(x), atol=1e-6)
