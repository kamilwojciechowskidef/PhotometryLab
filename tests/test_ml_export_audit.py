import json
from contextlib import nullcontext

import numpy as np
import pytest

from photolab.features import FEATURE_VERSION, build_feature
from photolab.ml_export_audit import audit, load_large_inputs
from photolab.models import Photometry
from photolab.storage import photometry_to_data


def test_audit_compares_export_database_and_recomputed_features(tmp_path, monkeypatch):
    item = Photometry('a', 'test', 'm', 'n', [0], [0, 90], [[10, 5]],
                      'radial', 'cd', 1).validate()
    feature = build_feature(item)
    row = {'file_id': 1, 'sha256': 'abc', 'feature_digest': feature.digest,
           'manufacturer': 'm', 'catalogue_number': 'n', 'quality_status': 'valid', 'format': 'test'}
    assignment = {'file_id': 1, 'feature_digest': feature.digest, 'split': 'train'}
    monkeypatch.setattr('photolab.ml_export_audit.load_inputs',
                        lambda *args: ([row], np.array([feature.vector]), [assignment]))
    source, split, output = tmp_path/'source', tmp_path/'split', tmp_path/'out'
    source.mkdir(); split.mkdir()
    (source/'manifest.json').write_text('{}'); (split/'manifest.json').write_text('{}')

    class Cursor:
        def execute(self, *args):
            pass
        def fetchall(self):
            return [(1, 'abc', 'valid', 'test', 1, 'v1', photometry_to_data(item),
                     FEATURE_VERSION, feature.digest, feature.vector.tolist(), 'm', 'changed')]
    class Connection:
        def cursor(self):
            return nullcontext(Cursor())
    result = audit(Connection(), source, split, output)
    assert result['totals']['status:mismatch'] == 1
    assert result['totals']['catalogue_match_no'] == 1
    assert result['totals']['recomputed_vector_match_yes'] == 1
    assert json.loads((output/'report.json').read_text(encoding='utf-8'))['records'] == 1
    with pytest.raises(FileExistsError):
        audit(Connection(), source, split, output)


def test_large_audit_rejects_mismatched_index_provenance(tmp_path, monkeypatch):
    source, index = tmp_path/'source', tmp_path/'index'
    source.mkdir(); index.mkdir()
    (source/'manifest.json').write_text('{}', encoding='utf-8')
    (index/'report.json').write_text(json.dumps({'index_size': 100000,
        'source_export_sha256': 'wrong', 'index_sha256': 'wrong'}), encoding='utf-8')
    monkeypatch.setattr('photolab.ml_export_audit.load_export', lambda *args, **kwargs: ([{}]*100000, None))
    with pytest.raises(ValueError, match='provenance'):
        load_large_inputs(source, index)
