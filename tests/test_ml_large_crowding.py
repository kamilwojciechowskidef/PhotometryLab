import numpy as np

from photolab.ml_large_crowding import diversify


def test_diversification_expands_rotation_near_shapes_but_respects_scan_limit():
    rng = np.random.default_rng(42)
    first = rng.random((36, 19), dtype=np.float32)
    rotated = np.roll(first, 9, axis=0)
    other = rng.random((36, 19), dtype=np.float32)
    vectors = np.stack([first, rotated, other, first]).reshape(4, 684)
    representatives, expanded = diversify(np.arange(4), vectors, scan=3, representatives=2, radius=1e-4)
    assert representatives == [0, 2]
    assert expanded == [0, 1, 2]


def test_diversification_cannot_expand_unselected_family():
    rng = np.random.default_rng(7)
    vectors = rng.random((5, 684), dtype=np.float32)
    representatives, expanded = diversify(np.arange(5), vectors, scan=5, representatives=2, radius=1e-4)
    assert representatives == [0, 1]
    assert expanded == [0, 1]
