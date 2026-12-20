from pathlib import Path
from types import SimpleNamespace

import pytest

from photolab import database
from scripts import profile_catalogue_page as profile


def test_profile_baseline_is_the_application_query(monkeypatch):
    statements = []
    class Cursor:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def execute(self, query, params): statements.append((query, params))
        def fetchall(self): return []
    class Connection(Cursor):
        def cursor(self): return Cursor()
    monkeypatch.setattr(database.psycopg, 'connect', lambda *a, **k: Connection())
    database.list_catalogue('test', manufacturer='Gotham Architectural Lighting', manufacturer_exact=True)
    actual, params = statements[0]
    assert ''.join(actual.lower().split()) == ''.join(profile.queries()['original'].lower().split())
    assert params == ('Gotham Architectural Lighting', 50, 0)
    assert all(query.count('%s') == 3 for query in profile.queries().values())


def test_plan_walk_includes_nested_and_sibling_nodes():
    plan = {'Node Type': 'Limit', 'Plans': [
        {'Node Type': 'Nested Loop', 'Plans': [{'Node Type': 'Index Scan'}]},
        {'Node Type': 'Sort', 'Plans': [{'Node Type': 'Seq Scan'}]}]}
    assert [n['Node Type'] for n in profile.plan_nodes(plan)] == [
        'Limit', 'Nested Loop', 'Index Scan', 'Sort', 'Seq Scan']


@pytest.mark.parametrize('fk,rls', [(False, False), (True, True)])
def test_rewrite_profile_refuses_unproven_join_equivalence(monkeypatch, tmp_path, fk, rls):
    statements = []
    class Cursor:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def execute(self, query): statements.append(query)
        def fetchone(self):
            return (fk,) if 'convalidated' in statements[-1] else ('db', 'demo', '19', 'on', 'off', rls)
    class Connection(Cursor):
        def cursor(self): return Cursor()
    def connect(*a, **k):
        assert 'default_transaction_read_only=on' in k['options']
        return Connection()
    monkeypatch.setattr(profile.psycopg, 'connect', connect)
    monkeypatch.setattr(profile, 'database_url', lambda path: 'test')
    monkeypatch.setattr(profile.subprocess, 'check_output', lambda *a, **k: 'test-head\n')
    args = SimpleNamespace(url_file=None, env_file='.env', host=None,
                           output=tmp_path/'report.json', timeout_ms=1000)
    with pytest.raises(AssertionError):
        profile.run(args)
    assert not any('EXPLAIN' in query for query in statements)


def test_009_is_an_explicit_proposal_not_an_automatic_migration():
    root = Path(__file__).resolve().parents[1]
    assert not any(p.name.startswith('009') for p in database.migration_files(root/'database/migrations'))
    forward = (root/'database/proposals/009_catalogue_manufacturer_page.sql').read_text(encoding='utf-8')
    rollback = (root/'database/proposals/009_catalogue_manufacturer_page.rollback.sql').read_text(encoding='utf-8')
    assert forward.index('CREATE_CATALOGUE_INDEX_009') < forward.index('CREATE INDEX CONCURRENTLY')
    assert forward.index('current_database()') < forward.index('CREATE INDEX CONCURRENTLY')
    assert 'CREATE INDEX CONCURRENTLY IF NOT EXISTS' not in forward
    assert 'indisvalid AND i.indisready AND i.indislive' in forward
    assert forward.index('CREATE INDEX CONCURRENTLY') < forward.index("VALUES ('009')")
    assert rollback.index('DROP_CATALOGUE_INDEX_009') < rollback.index('DROP INDEX CONCURRENTLY')
    assert "WHERE version = '009'" in rollback
