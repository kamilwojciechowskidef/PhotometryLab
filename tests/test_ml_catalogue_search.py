from hashlib import sha256
import os
from time import sleep

from photolab.ml_catalogue_search import (_same_product, _verified_digest,
                                         artifact_state_signature)


def test_verified_digest_cache_is_invalidated_by_file_changes(tmp_path):
    artifact = tmp_path / 'chunk.npy'
    artifact.write_bytes(b'original')
    first = _verified_digest(artifact)
    assert first == sha256(b'original').hexdigest()

    before = artifact.stat()
    sleep(0.01)
    artifact.write_bytes(b'corrupt!')
    os.utime(artifact, ns=(before.st_atime_ns, before.st_mtime_ns))
    second = _verified_digest(artifact)
    assert second == sha256(b'corrupt!').hexdigest()
    assert second != first


def test_product_filter_matches_normalization_and_keeps_unknown_metadata():
    reference = ('acme lighting', 'x-42')
    assert _same_product(' Acme Lighting ', 'X-42', reference)
    assert not _same_product('Acme Lighting', None, reference)
    assert not _same_product('Other', 'X-42', reference)
    assert not _same_product('Acme Lighting', 'X-42', None)


def test_build_feature_reuses_a_sampled_matrix_without_changing_feature():
    import numpy as np
    from photolab.demo import make_ies
    from photolab.features import build_feature
    from photolab.parsers import load_photometry
    from photolab.analysis import shape_matrix, weighted_shape_vector, C_GRID

    item = load_photometry('sample.ies', make_ies('sample', 'narrow'))
    original = build_feature(item)
    reused = build_feature(item, sampled_shape=shape_matrix(item))
    weighted = weighted_shape_vector(item).astype('<f4', copy=False)
    rotations = [(np.roll(weighted, shift, axis=0).tobytes(), shift)
                 for shift in range(len(C_GRID))]
    key, rotation = min(rotations)
    expected = np.ascontiguousarray(np.roll(weighted, rotation, axis=0).reshape(-1), dtype='<f4')
    assert np.array_equal(reused.vector, original.vector)
    assert np.array_equal(original.vector, expected)
    assert original.canonical_rotation == int(C_GRID[rotation])
    assert reused.digest == original.digest
    assert reused.buckets == original.buckets


def test_artifact_signature_invalidates_results_after_chunk_change(tmp_path):
    import json

    index = tmp_path / 'index'
    model = tmp_path / 'model'
    index.mkdir(); model.mkdir()
    chunk = index / 'embedding-000000.npy'
    chunk.write_bytes(b'original')
    (index / 'ids-000000.npy').write_bytes(b'ids')
    (index / 'catalogue.sqlite3').write_bytes(b'db')
    (model / 'pca-32.npz').write_bytes(b'model')
    (index / 'manifest.json').write_text(json.dumps({'chunks': [{
        'embedding_file': chunk.name, 'ids_file': 'ids-000000.npy'}]}), encoding='utf-8')
    first = artifact_state_signature(index, model)
    before = chunk.stat()
    sleep(0.01)
    chunk.write_bytes(b'corrupt!')
    os.utime(chunk, ns=(before.st_atime_ns, before.st_mtime_ns))
    assert artifact_state_signature(index, model) != first
