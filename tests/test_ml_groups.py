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
