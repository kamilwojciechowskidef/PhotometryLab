import json

import pytest

from photolab.ml_expert_snapshot import run


def test_snapshot_is_not_published_if_product_metadata_changed(tmp_path, monkeypatch):
    source = tmp_path/'source'; source.mkdir(); (source/'manifest.json').write_text('{}')
    pairs = tmp_path/'pairs'; pairs.write_text('pairs')
    queries = tmp_path/'queries'; queries.write_text('queries')
    snapshot = {'expected': {'1': {}}, 'records': {'1': {}}, 'historical_mismatches': []}
    monkeypatch.setattr('photolab.ml_expert_snapshot.load_export', lambda *a, **k: ([{'file_id': 1, 'manufacturer': 'm', 'catalogue_number': 'n'}], None))
    monkeypatch.setattr('photolab.ml_expert_snapshot.capture', lambda *a: snapshot)
    monkeypatch.setattr('photolab.ml_expert_snapshot.audit', lambda *a: {'feature_recompute_status': {'match': 1}})
    monkeypatch.setattr('photolab.ml_expert_snapshot.load_product_keys', lambda *a: [('m', 'changed')])
    out, audit_path = tmp_path/'snapshot.json', tmp_path/'audit.json'
    with pytest.raises(ValueError, match='failed verification'):
        run(None, source, pairs, queries, out, audit_path)
    assert not out.exists()
    assert json.loads(audit_path.read_text())['product_key_mismatches'] == [1]
