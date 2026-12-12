import numpy as np
import pytest

from photolab.ml_groups import shape_groups


def test_shape_families_join_transitive_neighbours_and_product_identity():
    vectors = np.array([[0.0], [0.00006], [0.00012], [0.4], [0.8], [0.9]], dtype=np.float32)
    keys = [(None, None), (None, None), (None, None),
            (" Maker ", " Model A "), ("maker", "model a"), (None, None)]
    groups = shape_groups(vectors, keys, radius=0.0001)
    assert groups[0] == groups[1] == groups[2]
    assert groups[3] == groups[4]
    assert len(set(groups)) == 3


def test_shape_family_rejects_bad_input_without_linking_missing_metadata():
    vectors = np.array([[0.0], [0.5]], dtype=np.float32)
    assert len(set(shape_groups(vectors, [(None, None), (None, None)]))) == 2
    with pytest.raises(ValueError):
        shape_groups(vectors, radius=0)
    with pytest.raises(ValueError):
        shape_groups(np.array([[np.nan]]))
    with pytest.raises(ValueError):
        shape_groups(vectors, [("only", "one")])


def test_shape_families_join_near_identical_rotated_684d_vectors():
    rng = np.random.default_rng(42)
    base = rng.random((36, 19), dtype=np.float32)
    turned = np.roll(base, 7, axis=0).copy()
    turned[4, 5] += np.float32(1e-6)
    unrelated = rng.random((36, 19), dtype=np.float32)
    groups = shape_groups(np.stack([base.ravel(), turned.ravel(), unrelated.ravel()]))
    assert groups[0] == groups[1]
    assert groups[0] != groups[2]


def test_fourier_prefilter_does_not_merge_reflection_without_rotational_match():
    rng = np.random.default_rng(7)
    base = rng.random((36, 19), dtype=np.float32)
    reflected = base[::-1].copy()
    groups = shape_groups(np.stack([base.ravel(), reflected.ravel()]))
    assert groups[0] != groups[1]
