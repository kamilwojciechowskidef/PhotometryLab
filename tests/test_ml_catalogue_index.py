import json

import numpy as np
import pytest

from photolab.features import FEATURE_VERSION
from photolab.ml_catalogue_index import build
from photolab.ml_fourier_pca import fourier_magnitude
from photolab.ml_split import _digest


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
