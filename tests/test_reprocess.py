from pathlib import Path
from contextlib import contextmanager

import pytest

from photolab.artifacts import save_source
from photolab.demo import make_ies
from photolab.identifiers import identify_file
from photolab.parsers import load_photometry
from photolab.reprocess import prepare_record, publish_record, fetch_reverse_page, PROCESSING_VERSION
from photolab.storage import photometry_to_data


def make_record(tmp_path):
    content = make_ies('test', 'wide')
    identifier = identify_file(content)
    save_source(tmp_path, content)
    item = load_photometry('test.ies', content)
    return {'id': 42, 'sha256': identifier.sha256, 'size_bytes': len(content),
            'format': item.format, 'status': 'valid', 'quality': {}, 'schema': 1,
            'version': 'old', 'data': photometry_to_data(item)}


def test_prepare_checks_source_and_generates_consistent_feature(tmp_path):
    record = make_record(tmp_path)
    result = prepare_record(record, str(tmp_path))
    assert result['data'] == record['data']
    assert result['feature'] is not None
    assert result['quality']['comparison_ready']
    (tmp_path / record['sha256'][:2] / record['sha256']).write_bytes(b'corrupted')
    assert 'integrity' in prepare_record(record, str(tmp_path))['error'].lower()


def test_prepare_missing_source_and_unknown_schema(tmp_path):
    record = make_record(tmp_path)
    record['schema'] = 2
    assert 'schema' in prepare_record(record, str(tmp_path))['error'].lower()
    record['schema'] = 1
    assert 'missing' in prepare_record(record, str(tmp_path / 'missing'))['error'].lower()


def test_reverse_page_uses_exclusive_cursor_and_lower_bound():
    class Cursor:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def execute(self, query, params):
            assert 'f.id < %s AND f.id > %s' in query
            assert 'ORDER BY f.id DESC' in query
            assert params == (101, 10, 2)
        def fetchall(self):
            return [(100, 'a', 1, 'f', 'valid', {}, 1, 'v', {}),
                    (50, 'b', 1, 'f', 'valid', {}, 1, 'v', {})]
    class Connection:
        def cursor(self): return Cursor()
    assert [r['id'] for r in fetch_reverse_page(Connection(), 101, 10, 2)] == [100, 50]


class FakeConnection:
    def __init__(self, record, *, already=False, fail=False):
        self.record, self.already, self.fail = record, already, fail
        self.calls, self.committed, self.rolled_back = [], False, False

    @contextmanager
    def transaction(self):
        try:
            yield
            self.committed = True
        except Exception:
            self.rolled_back = True
            raise

    @contextmanager
    def cursor(self):
        yield self

    def execute(self, query, params):
        self.calls.append((query, params))
        if self.fail and 'UPDATE photolab.photometries' in query:
            raise RuntimeError('simulated failure')

    def fetchone(self):
        if 'FOR UPDATE' in self.calls[-1][0]:
            r = self.record
            return tuple(r[k] for k in ('sha256', 'size_bytes', 'format', 'status', 'quality', 'schema', 'version', 'data'))
        return (1,) if self.already else None


def test_publish_snapshots_before_replacement_and_is_idempotent(tmp_path):
    record = make_record(tmp_path)
    prepared = prepare_record(record, str(tmp_path))
    connection = FakeConnection(record)
    assert publish_record(connection, record, prepared) == 'updated'
    statements = [sql for sql, _ in connection.calls]
    assert connection.committed
    assert next(i for i, sql in enumerate(statements) if 'INSERT INTO photolab.reprocessing_history' in sql) < next(i for i, sql in enumerate(statements) if 'DELETE FROM photolab.feature_sets' in sql)
    assert any('INSERT INTO photolab.feature_sets' in sql for sql in statements)
    assert any(PROCESSING_VERSION in params for _, params in connection.calls)
    repeated = FakeConnection(record, already=True)
    assert publish_record(repeated, record, prepared) == 'already_processed'
    assert not any('DELETE FROM' in sql for sql, _ in repeated.calls)


def test_publish_detects_concurrent_changes_and_rolls_back_on_failure(tmp_path):
    record = make_record(tmp_path)
    prepared = prepare_record(record, str(tmp_path))
    changed = dict(record, version='other')
    connection = FakeConnection(changed)
    assert publish_record(connection, record, prepared) == 'changed_concurrently'
    assert not any('DELETE FROM' in sql for sql, _ in connection.calls)
    failing = FakeConnection(record, fail=True)
    with pytest.raises(RuntimeError, match='simulated'):
        publish_record(failing, record, prepared)
    assert failing.rolled_back and not failing.committed
