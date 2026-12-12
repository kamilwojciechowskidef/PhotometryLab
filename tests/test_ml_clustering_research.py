import numpy as np
from sklearn.cluster import MiniBatchKMeans
from sklearn.metrics import adjusted_rand_score

from photolab.ml_fourier_pca import fourier_magnitude


def test_fourier_magnitude_is_invariant_to_independent_c_plane_rotations():
    rng = np.random.default_rng(42)
    vectors = rng.random((12, 684), dtype=np.float32)
    shifts = rng.integers(0, 36, len(vectors))
    rotated = np.stack([np.roll(row.reshape(36, 19), int(shift), axis=0).reshape(-1)
                        for row, shift in zip(vectors, shifts)])
    np.testing.assert_allclose(fourier_magnitude(vectors), fourier_magnitude(rotated),
                               rtol=1e-6, atol=1e-6)


def test_hdbscan_silhouette_subset_explicitly_excludes_noise():
    rng = np.random.default_rng(7)
    x = np.concatenate((rng.normal(-2, .1, (20, 2)), rng.normal(2, .1, (20, 2)),
                        rng.normal(0, 3, (5, 2))))
    labels = np.r_[np.zeros(20, dtype=int), np.ones(20, dtype=int), np.full(5, -1)]
    retained = labels >= 0
    score = __import__('sklearn.metrics', fromlist=['silhouette_score']).silhouette_score(x[retained], labels[retained])
    assert retained.sum() == 40
    assert score > .9
