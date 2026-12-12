import json

import pytest

from photolab.ml_large_crowding import read_query_file
from photolab.ml_split import _digest
from photolab.ml_validation_sample import build_sample


def test_query_sample_excludes_previous_groups_and_checks_integrity(tmp_path):
    split = tmp_path/'split'; split.mkdir()
    assignments = [{'file_id': n, 'group': n // 2, 'split': 'validation'} for n in range(10)]
    path = split/'assignments.jsonl'
    path.write_text(''.join(json.dumps(a)+'\n' for a in assignments), encoding='utf-8')
    (split/'manifest.json').write_text(json.dumps({'assignments_sha256': _digest(path)}), encoding='utf-8')
    excluded = tmp_path/'previous.csv'; excluded.write_text('query_file_id\n2\n', encoding='utf-8')
    out = tmp_path/'sample.json'
    sample = build_sample(split, [excluded], out, count=3, seed='test')
    assert 2 not in sample['query_ids'] and 3 not in sample['query_ids']
    assert len({n//2 for n in sample['query_ids']}) == 3
    assert read_query_file(out, split) == sample['query_ids']
    sample['query_ids'][0] = 999
    out.write_text(json.dumps(sample), encoding='utf-8')
    with pytest.raises(ValueError, match='checksum'):
        read_query_file(out, split)
