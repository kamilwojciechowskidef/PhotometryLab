from collections import defaultdict

import numpy as np

from photolab.ml_independence_screen import connected_component, signature_matrix, tokens


def test_transitive_product_and_rotation_links_reach_reference():
    rng = np.random.default_rng(42)
    first = rng.random((36, 19), dtype=np.float32) / 40
    second = np.roll(first, 7, axis=0)
    unrelated = rng.random((36, 19), dtype=np.float32) / 40
    vectors = np.stack([first, second, unrelated]).reshape(3, 684)
    sig = signature_matrix(vectors)
    norms = np.einsum('ij,ij->i', sig, sig)
    token_lists = [(('product', 'a', '1'),), (('product', 'a', '1'),), (('other',),)]
    # Rotation connects 0 to 1; product connects 1 to reference 2.
    token_lists[1] = (('product', 'a', '1'), ('product', 'b', '2'))
    token_lists[2] = (('product', 'b', '2'),)
    mapping = defaultdict(list)
    for i, values in enumerate(token_lists):
        for value in values:
            mapping[value].append(i)
    status, visited = connected_component(0, vectors, sig, norms, np.array([False, False, True]), token_lists, mapping)
    assert status == 'reference' and 2 in visited


def test_group_bound_fails_closed():
    vectors = np.ones((3, 684), dtype=np.float32) / 100
    sig = signature_matrix(vectors); norms = np.einsum('ij,ij->i', sig, sig)
    values = [(('same',),)] * 3
    status, _ = connected_component(0, vectors, sig, norms, np.zeros(3, dtype=bool), values,
                                    {('same',): [0, 1, 2]}, max_nodes=1)
    assert status == 'unresolved'


def test_tokens_normalize_product_identity():
    item = {'file_id': 1, 'sha256': 'x', 'feature_digest': 'y', 'manufacturer': ' ACME ', 'catalogue_number': ' X '}
    assert ('product', 'acme', 'x') in tokens(item)
