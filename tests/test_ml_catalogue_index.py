import json

import numpy as np
import pytest
from types import SimpleNamespace

from photolab.features import FEATURE_VERSION
from photolab.ml_catalogue_index import build
from photolab.ml_fourier_pca import fourier_magnitude
from photolab.ml_split import _digest
from photolab.ml_catalogue_search import select_candidates, search
from photolab.ml_catalogue_audit import audit
from photolab.demo import make_ies
from photolab.features import build_feature
from photolab.parsers import load_photometry
from scripts.performance_search import StageProfiler


def fixture_export(tmp_path, monkeypatch):
    catalogue = tmp_path / 'export'; catalogue.mkdir()
    fourier = tmp_path / 'fourier'; fourier.mkdir()
    (fourier / 'pca-32.npz').write_bytes(b'frozen')
    monkeypatch.setattr('photolab.ml_catalogue_index.FROZEN_MODEL_SHA256', _digest(fourier / 'pca-32.npz'))
    model = {'mean': np.zeros(361, dtype=np.float32), 'components': np.eye(361, dtype=np.float32)[:32]}
    monkeypatch.setattr('photolab.ml_catalogue_index.load_inputs', lambda *args: (None, None, model))
    rng = np.random.default_rng(42)
    vectors = rng.random((4, 684), dtype=np.float32)
    np.save(catalogue / 'vectors-000000.npy', vectors)
    rows = [dict(file_id=i + 1, feature_digest=str(i), sha256=str(i), manufacturer='x', catalogue_number=str(i)) for i in range(4)]
    metadata = catalogue / 'metadata.jsonl'
    metadata.write_text(''.join(json.dumps(r) + '\n' for r in rows), encoding='utf-8')
    manifest = dict(schema_version=2, feature_version=FEATURE_VERSION, dimensions=684, exported_shapes=4,
                    metadata_sha256=_digest(metadata), chunks=[dict(file='vectors-000000.npy', rows=4,
                    sha256=_digest(catalogue / 'vectors-000000.npy'))])
    (catalogue / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
    return catalogue, fourier, vectors, model, rows, manifest


def test_streamed_build_matches_direct_transform(tmp_path, monkeypatch):
    catalogue, fourier, vectors, model, _, _ = fixture_export(tmp_path, monkeypatch)
    out = tmp_path / 'index'
    report = build(tmp_path, tmp_path, tmp_path, fourier, catalogue, out, batch_size=2)
    assert report['shapes'] == 4
    assert np.load(out / 'ids-000000.npy').tolist() == [1, 2, 3, 4]
    np.testing.assert_allclose(np.load(out / 'embedding-000000.npy'),
                               (fourier_magnitude(vectors) - model['mean']) @ model['components'].T)
    with pytest.raises(FileExistsError):
        build(tmp_path, tmp_path, tmp_path, fourier, catalogue, out)


def test_rejects_duplicate_and_corruption_without_success_manifest(tmp_path, monkeypatch):
    catalogue, fourier, _, _, rows, manifest = fixture_export(tmp_path, monkeypatch)
    rows[1]['feature_digest'] = rows[0]['feature_digest']
    metadata = catalogue / 'metadata.jsonl'
    metadata.write_text(''.join(json.dumps(r) + '\n' for r in rows), encoding='utf-8')
    manifest['metadata_sha256'] = _digest(metadata)
    (catalogue / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
    with pytest.raises(ValueError, match='Duplicate'):
        build(tmp_path, tmp_path, tmp_path, fourier, catalogue, tmp_path / 'bad')
    assert not (tmp_path / 'bad' / 'manifest.json').exists()
    (catalogue / 'vectors-000000.npy').write_bytes(b'corrupted')
    with pytest.raises(ValueError, match='checksum'):
        build(tmp_path, tmp_path, tmp_path, fourier, catalogue, tmp_path / 'bad2')


def test_search_filters_before_limit_and_detects_corruption(tmp_path, monkeypatch):
    catalogue, fourier, vectors, model, _, _ = fixture_export(tmp_path, monkeypatch)
    model_path = fourier / 'pca-32.npz'
    np.savez(model_path, **model)
    model_sha = _digest(model_path)
    monkeypatch.setattr('photolab.ml_catalogue_index.FROZEN_MODEL_SHA256', model_sha)
    monkeypatch.setattr('photolab.ml_catalogue_search.FROZEN_MODEL_SHA256', model_sha)
    out = tmp_path / 'index'
    build(tmp_path, tmp_path, tmp_path, fourier, catalogue, out, batch_size=2)
    feature = SimpleNamespace(vector=vectors[0], digest='0')
    ids, expected, manifest = select_candidates(out, fourier, feature,
                                                reference_product=('x', '2'))
    assert 1 not in ids and 3 not in ids
    distances = np.linalg.norm((fourier_magnitude(vectors) - model['mean']) @ model['components'].T -
                               (fourier_magnitude(vectors[0]) - model['mean']) @ model['components'].T, axis=1)
    assert ids == sorted([2, 4], key=lambda i: (distances[i-1], i))
    assert set(expected) == {2, 4} and manifest['candidate_pool'] == 2000
    (out / 'ids-000000.npy').write_bytes(b'damaged')
    with pytest.raises(ValueError, match='checksum'):
        select_candidates(out, fourier, feature)


def test_search_fills_pool_after_excluding_same_product(tmp_path, monkeypatch):
    catalogue, fourier, _, model, _, manifest = fixture_export(tmp_path, monkeypatch)
    model_path = fourier / 'pca-32.npz'
    np.savez(model_path, **model)
    monkeypatch.setattr('photolab.ml_catalogue_index.FROZEN_MODEL_SHA256', _digest(model_path))
    monkeypatch.setattr('photolab.ml_catalogue_search.FROZEN_MODEL_SHA256', _digest(model_path))
    vectors = np.zeros((2004, 684), dtype=np.float32)
    np.save(catalogue/'vectors-000000.npy', vectors)
    rows = [dict(file_id=i+1, feature_digest=str(i), sha256=str(i), manufacturer='x',
                 catalogue_number='same' if i < 4 else str(i)) for i in range(len(vectors))]
    metadata = catalogue/'metadata.jsonl'
    metadata.write_text(''.join(json.dumps(row)+'\n' for row in rows), encoding='utf-8')
    manifest.update(exported_shapes=len(vectors), metadata_sha256=_digest(metadata),
                    chunks=[{'file': 'vectors-000000.npy', 'rows': len(vectors),
                             'sha256': _digest(catalogue/'vectors-000000.npy')}])
    (catalogue/'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
    out = tmp_path/'index'
    build(tmp_path, tmp_path, tmp_path, fourier, catalogue, out)
    ids, _, _ = select_candidates(out, fourier, SimpleNamespace(vector=vectors[0], digest='query'),
                                  reference_product=('x', 'same'))
    assert ids == list(range(5, 2005))


def test_search_reranks_exactly_and_rejects_stale_database(monkeypatch, tmp_path):
    reference = load_photometry('q.ies', make_ies('Query', 'narrow'))
    same = load_photometry('a.ies', make_ies('A', 'narrow'))
    different = load_photometry('b.ies', make_ies('B', 'wide'))
    from photolab.storage import photometry_to_data
    items = {1: same, 2: different}
    features = {i: build_feature(item) for i, item in items.items()}
    records = {i: {'sha256': str(i), 'feature_digest': features[i].digest,
                   'quality_status': 'valid', 'photometry': photometry_to_data(item),
                   'feature_vector': features[i].vector.tolist()} for i, item in items.items()}
    expected = {i: (features[i].digest, str(i), None, None) for i in items}
    monkeypatch.setattr('photolab.ml_catalogue_search.select_candidates',
                        lambda *a, **k: ([2, 1], expected, {'shapes': 2}))
    class Cursor:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def execute(self, statement, params): self.ids = params[1]
        def fetchall(self):
            return [(i, records[i]['sha256'], records[i]['quality_status'], 1,
                     records[i]['photometry'], records[i]['feature_digest'],
                     records[i]['feature_vector'], None, None) for i in self.ids]
    class Connection:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def cursor(self): return Cursor()
    monkeypatch.setattr('photolab.ml_catalogue_search.psycopg.connect', lambda *a, **k: Connection())
    result, _ = search('unused', reference, tmp_path, tmp_path)
    assert [i for i, _ in result.results] == [1, 2]
    assert result.results[0][1].rmse == pytest.approx(0, abs=1e-8)
    records[1]['feature_digest'] = 'changed'
    with pytest.raises(ValueError, match='differs from index'):
        search('unused', reference, tmp_path, tmp_path)


def test_catalogue_search_cli_reads_file_and_emits_results(tmp_path, monkeypatch, capsys):
    import sys
    import photolab.ml_catalogue_search as module
    path = tmp_path / 'input.ies'
    path.write_bytes(make_ies('Query', 'narrow'))
    score = SimpleNamespace(rmse=0.1, cosine=0.9, rotation_deg=10)
    calls = []
    monkeypatch.setattr(module, 'database_url', lambda path: 'unused')
    monkeypatch.setattr(module, 'search', lambda *args, **kwargs:
                        (calls.append((args, kwargs)) or SimpleNamespace(candidates_examined=1, results=[(3, score)]),
                         {'scope': 'test sample', 'shapes': 4}))
    monkeypatch.setattr(sys, 'argv', ['ml_catalogue_search', str(path), '--index', 'idx', '--fourier', 'model'])
    module.main()
    output = json.loads(capsys.readouterr().out)
    assert output['candidates_examined'] == 1 and output['results'][0]['file_id'] == 3
    assert calls[0][1]['reference_sha256'] == _digest(path)


def test_index_audit_detects_changed_database_digest(tmp_path, monkeypatch):
    catalogue, fourier, _, _, _, _ = fixture_export(tmp_path, monkeypatch)
    index = tmp_path/'index'
    build(tmp_path, tmp_path, tmp_path, fourier, catalogue, index)
    class Cursor:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def execute(self, query, params=None):
            if params:
                self.results = [(i, str(i-1), 'valid', 'changed' if i == 2 else str(i-1), i, 'x', str(i-1))
                                for i in params[1]]
        def fetchall(self): return self.results
    class Connection:
        def cursor(self): return Cursor()
    report = audit(Connection(), index, tmp_path/'audit.json', batch_size=2)
    assert report['counts']['checked'] == 4
    assert report['counts']['digest_mismatch'] == 1
    assert report['counts']['product_mismatch'] == 0


def test_search_checks_ids_across_batches_even_if_filtered(tmp_path, monkeypatch):
    catalogue, fourier, vectors, model, _, _ = fixture_export(tmp_path, monkeypatch)
    np.savez(fourier / 'pca-32.npz', **model)
    sha = _digest(fourier / 'pca-32.npz')
    monkeypatch.setattr('photolab.ml_catalogue_index.FROZEN_MODEL_SHA256', sha)
    monkeypatch.setattr('photolab.ml_catalogue_search.FROZEN_MODEL_SHA256', sha)
    monkeypatch.setattr('photolab.ml_catalogue_search._METADATA_BATCH_SIZE', 2)
    out = tmp_path / 'index'
    manifest = build(tmp_path, tmp_path, tmp_path, fourier, catalogue, out)
    query = SimpleNamespace(vector=vectors[0], digest='0')
    ids_path = out / 'ids-000000.npy'
    # ID 1 is excluded by the query digest and replaces ID 4 in another batch.
    np.save(ids_path, np.array([1, 2, 3, 1], dtype=np.int64))
    manifest['chunks'][0]['ids_sha256'] = _digest(ids_path)
    (out / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
    with pytest.raises(ValueError, match='Index IDs'):
        select_candidates(out, fourier, query)


def test_pool_cutoff_keeps_smaller_ids_on_ties_and_filters_late_candidates(tmp_path, monkeypatch):
    catalogue, fourier, _, model, _, manifest = fixture_export(tmp_path, monkeypatch)
    np.savez(fourier / 'pca-32.npz', **model)
    sha = _digest(fourier / 'pca-32.npz')
    monkeypatch.setattr('photolab.ml_catalogue_index.FROZEN_MODEL_SHA256', sha)
    monkeypatch.setattr('photolab.ml_catalogue_search.FROZEN_MODEL_SHA256', sha)
    monkeypatch.setattr('photolab.ml_catalogue_search._METADATA_BATCH_SIZE', 2000)
    # First batch fills the pool. The next one has five smaller IDs and
    # a larger one at the same distance. Only two smaller IDs are eligible.
    order = [*range(6, 2006), 5, 4, 3, 2, 1, 2006]
    rows = [dict(file_id=i, feature_digest=f'd{i}', sha256=f's{i}',
                 manufacturer=' Maker ', catalogue_number=' A ' if i == 3 else None)
            for i in order]
    metadata = catalogue / 'metadata.jsonl'
    metadata.write_text(''.join(json.dumps(row) + '\n' for row in rows), encoding='utf-8')
    chunks = []
    for n, size in enumerate([1500, 506]):
        path = catalogue / f'vectors-{n:06d}.npy'
        np.save(path, np.zeros((size, 684), dtype=np.float32))
        chunks.append(dict(file=path.name, rows=size, sha256=_digest(path)))
    manifest.update(exported_shapes=len(order), metadata_sha256=_digest(metadata), chunks=chunks)
    (catalogue / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
    out = tmp_path / 'index'
    build(tmp_path, tmp_path, tmp_path, fourier, catalogue, out)
    query = SimpleNamespace(vector=np.zeros(684, dtype=np.float32), digest='d1')
    ids, expected, _ = select_candidates(out, fourier, query, reference_sha256='s2',
                                         reference_product=('maker', 'a'))
    assert ids == list(range(4, 2004))
    assert set(expected) == set(ids)


def test_sqlite_read_error_has_actionable_message(monkeypatch, tmp_path):
    import sqlite3

    def broken_index(*args, **kwargs):
        raise sqlite3.DatabaseError('invalid database')

    monkeypatch.setattr('photolab.ml_catalogue_search.select_candidates', broken_index)
    reference = load_photometry('q.ies', make_ies('Query', 'narrow'))
    with pytest.raises(ValueError, match='SQLite catalogue'):
        search('unused', reference, tmp_path, tmp_path)


def test_candidate_selection_results_match_with_stage_profile(tmp_path, monkeypatch):
    import photolab.ml_catalogue_search as search
    catalogue, fourier, vectors, model, _, _ = fixture_export(tmp_path, monkeypatch)
    model_path = fourier / 'pca-32.npz'
    np.savez(model_path, **model)
    model_sha = _digest(model_path)
    monkeypatch.setattr('photolab.ml_catalogue_index.FROZEN_MODEL_SHA256', model_sha)
    monkeypatch.setattr('photolab.ml_catalogue_search.FROZEN_MODEL_SHA256', model_sha)
    out = tmp_path / 'index'
    build(tmp_path, tmp_path, tmp_path, fourier, catalogue, out, batch_size=2)
    feature = SimpleNamespace(vector=vectors[0], digest='query')

    plain = select_candidates(out, fourier, feature)
    search._SQLITE_ID_CACHE.clear()
    profile = StageProfiler()
    measured = select_candidates(out, fourier, feature, profile=profile)

    assert measured == plain
    assert profile.stages['fourier.vector_distance']['calls'] == 1
    assert profile.stages['sqlite.catalogue_id_scan']['calls'] == 1
