from hashlib import sha256
import os
from time import sleep

import pytest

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


def test_digest_rehashes_when_change_time_cannot_be_read(tmp_path, monkeypatch):
    import photolab.ml_catalogue_search as search

    artifact = tmp_path / 'no-change-time.bin'
    artifact.write_bytes(b'verified')
    original_digest = search._digest
    reads = []
    monkeypatch.setattr(search, '_file_change_time', lambda _path, fallback=None: None)
    monkeypatch.setattr(search, '_digest', lambda path: reads.append(True) or original_digest(path))

    assert _verified_digest(artifact) == sha256(b'verified').hexdigest()
    assert _verified_digest(artifact) == sha256(b'verified').hexdigest()
    assert len(reads) == 4


def test_digest_retries_if_artifact_changes_while_hashing(tmp_path, monkeypatch):
    import photolab.ml_catalogue_search as search

    artifact = tmp_path / 'during-read.bin'
    artifact.write_bytes(b'old-data')
    original_stat = artifact.stat()
    generation = [1]
    changed = [False]
    original_digest = search._digest

    def digest(path):
        value = original_digest(path)
        if not changed[0]:
            changed[0] = True
            artifact.write_bytes(b'new-data')
            os.utime(artifact, ns=(original_stat.st_atime_ns, original_stat.st_mtime_ns))
            generation[0] += 1
        return value

    monkeypatch.setattr(search, '_file_change_time', lambda _path, fallback=None: generation[0])
    monkeypatch.setattr(search, '_digest', digest)

    assert _verified_digest(artifact) == sha256(b'new-data').hexdigest()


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


def test_fourier_rank_matches_with_profile_using_simulated_database_cursor(monkeypatch):
    import numpy as np
    import photolab.ml_catalogue_search as search
    from photolab.demo import make_ies
    from photolab.features import build_feature
    from photolab.parsers import load_photometry
    from photolab.storage import photometry_to_data
    from scripts.performance_search import StageProfiler

    candidate = load_photometry('candidate.ies', make_ies('candidate', 'narrow'))
    reference = load_photometry('reference.ies', make_ies('reference', 'oval'))
    feature = build_feature(candidate)
    row = (17, 'source-sha', 'valid', 1, photometry_to_data(candidate),
           feature.digest, np.asarray(feature.vector, dtype=np.float32),
           candidate.manufacturer, candidate.catalogue_number)

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

        def execute(self, *_args):
            return self

        def fetchall(self):
            return [row]

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

        def cursor(self):
            return Cursor()

    monkeypatch.setattr(search.psycopg, 'connect', lambda *_args, **_kwargs: Connection())
    expected = {17: (feature.digest, 'source-sha', candidate.manufacturer,
                     candidate.catalogue_number)}

    unprofiled = search._rank_database('simulated://cursor', reference, [17], expected)
    profile = StageProfiler()
    profiled = search._rank_database('simulated://cursor', reference, [17], expected,
                                     profile=profile)

    assert profiled == unprofiled
    assert profile.stages['candidate.feature_validate']['calls'] == 1


@pytest.mark.parametrize('profiled', [False, True])
@pytest.mark.parametrize('manufacturer', ['Acme Lighting', None])
def test_fourier_rank_uses_stored_vector_and_rejects_mismatch(monkeypatch, profiled, manufacturer):
    from unittest.mock import MagicMock
    import photolab.ml_catalogue_search as search
    from photolab.demo import make_ies
    from photolab.storage import photometry_to_data
    from scripts.performance_search import StageProfiler

    item = search.load_photometry('sample.ies', make_ies('sample', 'narrow'))
    feature = search.build_feature(item)
    vector = feature.vector.tolist()
    row = (17, 'a' * 64, 'valid', 1, photometry_to_data(item), feature.digest,
           vector, manufacturer, 'X-42')
    expected = {17: (feature.digest, 'a' * 64, manufacturer, 'X-42')}
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchall.return_value = [row]
    monkeypatch.setattr(search.psycopg, 'connect', lambda *_args, **_kwargs: connection)
    profile = StageProfiler() if profiled else None

    ranked = search._rank_database('unused', item, [17], expected, profile=profile)
    assert [file_id for file_id, _ in ranked] == [17]
    assert ranked[0][1].rmse == pytest.approx(0, abs=1e-7)
    vector[0] += 1.0
    with pytest.raises(ValueError, match='Current photometry differs'):
        search._rank_database('unused', item, [17], expected, profile=profile)


def test_fourier_rank_uses_optional_numeric_index_before_jsonb(monkeypatch):
    import photolab.ml_catalogue_search as search
    from photolab.demo import make_ies
    item = search.load_photometry('sample.ies', make_ies('sample', 'narrow'))
    feature = search.build_feature(item)
    expected = {17: (feature.digest, 'a' * 64, item.manufacturer, item.catalogue_number)}
    expected_rank = [(17, search.compare_many(item, [item])[0])]
    class Numeric:
        def rank(self, url, reference, ids, *, expected, allow_rotation):
            assert ids == [17] and allow_rotation and expected[17][0] == feature.digest
            return expected_rank
    monkeypatch.setattr(search.psycopg, 'connect',
                        lambda *_args, **_kwargs: pytest.fail('numeric path should avoid JSONB loading'))
    assert search._rank_database('unused', item, [17], expected,
                                 numeric_index=Numeric()) == expected_rank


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


def test_model_bundle_signature_detects_same_size_replacement_with_old_mtime(tmp_path):
    import json
    from photolab.ml_deployment import bundle_artifact_state_signature

    root = tmp_path / 'bundle'
    root.mkdir()
    (root / 'model.joblib').write_bytes(b'old-model')
    for name in ('clustering.json', 'anomaly.json'):
        (root / name).write_text(json.dumps({'artifacts': {'model': {'file': 'model.joblib'}}}),
                                 encoding='utf-8')
    before = bundle_artifact_state_signature(root)
    stat = (root / 'model.joblib').stat()
    (root / 'model.joblib').write_bytes(b'new-model')
    os.utime(root / 'model.joblib', ns=(stat.st_atime_ns, stat.st_mtime_ns))
    after = bundle_artifact_state_signature(root)
    assert before != after


def test_sqlite_catalogue_id_scan_reuses_only_matching_digest_state(tmp_path, monkeypatch):
    import sqlite3
    import photolab.ml_catalogue_search as search
    from scripts.performance_search import StageProfiler

    path = tmp_path / 'catalogue.sqlite3'
    connection = sqlite3.connect(path)
    connection.execute('CREATE TABLE records(file_id INTEGER PRIMARY KEY)')
    connection.executemany('INSERT INTO records VALUES (?)', [(3,), (1,), (2,)])
    connection.commit()
    current = {'state': (1,), 'digest': 'digest-1'}
    monkeypatch.setattr(search, '_strong_file_state', lambda _path: current['state'])
    monkeypatch.setattr(search, '_verified_digest', lambda _path: current['digest'])
    search._SQLITE_ID_CACHE.clear()
    profile = StageProfiler()

    first = search._catalogue_ids(connection, path, 'digest-1', 3, current['state'], profile)
    warm = search._catalogue_ids(connection, path, 'digest-1', 3, current['state'], profile)
    assert first is warm
    assert first.tolist() == [1, 2, 3]
    assert not first.flags.writeable
    assert profile.stages['sqlite.catalogue_id_scan']['calls'] == 1

    connection.execute('INSERT INTO records VALUES (4)')
    connection.commit()
    current.update(state=(2,), digest='digest-2')
    changed = search._catalogue_ids(connection, path, 'digest-2', 4, current['state'], profile)
    assert changed.tolist() == [1, 2, 3, 4]
    assert profile.stages['sqlite.catalogue_id_scan']['calls'] == 2
    connection.close()






def test_artifact_signature_does_not_cache_when_manifest_changes_during_scan(tmp_path, monkeypatch):
    import json
    import photolab.ml_catalogue_search as search

    index = tmp_path / 'race-index'
    model = tmp_path / 'race-model'
    index.mkdir(); model.mkdir()
    for name in ('embedding-000000.npy', 'ids-000000.npy', 'catalogue.sqlite3'):
        (index / name).write_bytes(name.encode())
    (model / 'pca-32.npz').write_bytes(b'model')
    manifest_path = index / 'manifest.json'
    original = json.dumps({'chunks': [{'embedding_file': 'embedding-000000.npy',
                                       'ids_file': 'ids-000000.npy'}]}).encode()
    manifest_path.write_bytes(original)
    original_signature = search.path_state_signature
    calls = []

    def mutate_after_scan(paths):
        result = original_signature(paths)
        if not calls:
            calls.append(True)
            manifest_path.write_text(json.dumps({'chunks': []}), encoding='utf-8')
        return result

    monkeypatch.setattr(search, 'path_state_signature', mutate_after_scan)
    unstable = artifact_state_signature(index, model)
    assert unstable[0] == 'unstable'
    stable = artifact_state_signature(index, model)
    assert stable[0] != 'unstable'
