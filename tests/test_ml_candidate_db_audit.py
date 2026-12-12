import json

import numpy as np
import pytest

from photolab.features import FEATURE_VERSION, build_feature
from photolab.ml_candidate_db_audit import run
from photolab.ml_split import _digest
from photolab.models import Photometry
from photolab.storage import photometry_to_data


def test_candidate_audit_reports_mismatched_metadata(tmp_path, monkeypatch):
    source = tmp_path/'source'; source.mkdir(); (source/'manifest.json').write_text('{}')
    item = Photometry('a', 'test', 'm', 'n', [0], [0, 90], [[10, 5]], 'radial', 'cd', 1).validate()
    feature = build_feature(item)
    row = {'file_id': 1, 'sha256': 'x', 'feature_digest': feature.digest, 'manufacturer': 'm',
           'catalogue_number': 'n', 'quality_status': 'valid'}
    path = tmp_path/'c.json'; path.write_text(json.dumps({'accepted_ids': [1], 'accepted_count': 1,
                                                         'large_export_sha256': _digest(source/'manifest.json')}))
    monkeypatch.setattr('photolab.ml_candidate_db_audit.load_export', lambda *a, **k: ([row], np.array([feature.vector])))
    monkeypatch.setattr('photolab.ml_candidate_db_audit.read_records', lambda *a: {1: {
        'photometry': photometry_to_data(item), 'sha256': 'x', 'feature_digest': feature.digest,
        'feature_vector': feature.vector, 'feature_version': FEATURE_VERSION, 'quality_status': 'valid'}})
    monkeypatch.setattr('photolab.ml_candidate_db_audit.load_product_keys', lambda *a: [('m', 'changed')])
    out = tmp_path/'out.json'; report = run(None, source, path, out)
    assert report['counts'] == {'mismatch': 1}
    assert report['records'][0]['checks']['product_key'] is False
    with pytest.raises(FileExistsError): run(None, source, path, out)
