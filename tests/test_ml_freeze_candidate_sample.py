import json

import pytest

from photolab.ml_freeze_candidate_sample import freeze
from photolab.ml_split import _digest


def test_freeze_requires_complete_audit_and_preserves_input(tmp_path, monkeypatch):
    import photolab.ml_freeze_candidate_sample as module
    candidates, audit, model, index, out = [tmp_path/n for n in ('c.json','a.json','model','index','out.json')]
    model.write_bytes(b'model'); index.write_bytes(b'index')
    original_digest = module._digest
    monkeypatch.setattr(module, '_digest', lambda p: ('168385aa925f9720ddd8bd7d4e45290e3a65bc1115efcd433dd0c71947de165e'
                                                     if p == model else original_digest(p)))
    ids = list(range(100))
    candidates.write_text(json.dumps({'accepted_count': 100, 'accepted_ids': ids,
        'index_sha256': _digest(index), 'large_export_sha256': 'large', 'small_export_sha256': 'small'}))
    records = [{'file_id': i, 'status': 'ok', 'checks': {'same': True}} for i in ids]
    audit.write_text(json.dumps({'candidate_report_sha256': _digest(candidates), 'source_manifest_sha256': 'large', 'counts': {'ok': 100}, 'records': records}))
    result = freeze(candidates, audit, model, index, out)
    assert result['candidate_pool'] == 2000 and result['query_ids'] == ids
    with pytest.raises(FileExistsError):
        freeze(candidates, audit, model, index, out)
    records[0]['status'] = 'mismatch'
    audit.write_text(json.dumps({'candidate_report_sha256': _digest(candidates), 'source_manifest_sha256': 'large', 'counts': {'ok': 100}, 'records': records}))
    with pytest.raises(ValueError, match='incomplete'):
        freeze(candidates, audit, model, index, tmp_path/'another.json')
