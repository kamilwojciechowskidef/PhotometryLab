from contextlib import closing
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.performance_search import (
    PostgresConnectionProxy,
    SQLiteConnectionProxy,
    SQLiteCursorProxy,
    StageProfiler,
    _stage_summary,
    _supports_keyword,
)


def test_sqlite_proxy_counts_and_supports_cursor_fetch_and_close():
    counts = {'sqlite_statements': 0}
    profiler = StageProfiler()
    connection = SQLiteConnectionProxy(sqlite3.connect(':memory:'), counts, profiler)

    with closing(connection) as db:
        with db:
            db.execute('CREATE TABLE values_table (value INTEGER)')
            cursor = db.cursor()
            with cursor:
                cursor.execute('INSERT INTO values_table VALUES (?)', (1,))
                cursor.executemany('INSERT INTO values_table VALUES (?)', [(2,), (3,), (4,), (5,)])
                cursor.execute('SELECT value FROM values_table ORDER BY value')
                assert cursor.fetchone() == (1,)
                assert cursor.fetchmany(2) == [(2,), (3,)]
                assert cursor.fetchall() == [(4,), (5,)]
                cursor.execute('SELECT value FROM values_table ORDER BY value')
                assert list(cursor) == [(1,), (2,), (3,), (4,), (5,)]

    assert counts['sqlite_statements'] == 5
    assert profiler.counters['sqlite_rows_fetched'] == 10
    with pytest.raises(sqlite3.ProgrammingError, match='closed'):
        connection.execute('SELECT 1')


def test_sqlite_proxy_closes_after_exception():
    connection = SQLiteConnectionProxy(sqlite3.connect(':memory:'), {'sqlite_statements': 0})
    with pytest.raises(RuntimeError, match='injected'):
        with closing(connection) as db:
            db.execute('CREATE TABLE values_table (value INTEGER)')
            raise RuntimeError('injected')
    with pytest.raises(sqlite3.ProgrammingError, match='closed'):
        connection.execute('SELECT 1')


def test_sqlite_iteration_counts_only_rows_yielded_and_mixes_fetchmany():
    profiler = StageProfiler()
    connection = SQLiteConnectionProxy(sqlite3.connect(':memory:'), {'sqlite_statements': 0}, profiler)
    with closing(connection) as db:
        db.execute('CREATE TABLE values_table (value INTEGER)')
        db.executemany('INSERT INTO values_table VALUES (?)', [(i,) for i in range(6)])
        cursor = db.execute('SELECT value FROM values_table ORDER BY value')
        assert next(cursor) == (0,)
        assert cursor.fetchmany(2) == [(1,), (2,)]
        assert list(cursor) == [(3,), (4,), (5,)]
        empty = db.execute('SELECT value FROM values_table WHERE value < 0')
        assert list(empty) == []
    assert profiler.counters['sqlite_rows_fetched'] == 6


def test_sqlite_profiled_iteration_has_no_per_row_timer():
    profiler = StageProfiler()
    calls = []
    original_measure = profiler.measure

    def measure(name):
        calls.append(name)
        return original_measure(name)

    profiler.measure = measure
    connection = SQLiteConnectionProxy(sqlite3.connect(':memory:'), {'sqlite_statements': 0}, profiler)
    with closing(connection) as db:
        db.execute('CREATE TABLE values_table (value INTEGER)')
        db.executemany('INSERT INTO values_table VALUES (?)', [(i,) for i in range(20)])
        cursor = db.execute('SELECT value FROM values_table ORDER BY value')
        with profiler.measure('sqlite.catalogue_id_scan'):
            assert len(list(cursor)) == 20
    assert calls.count('sqlite.catalogue_id_scan') == 1
    assert 'sqlite.fetch_buffered' not in calls


def test_sqlite_profiled_iteration_counts_partial_read_and_exception():
    profiler = StageProfiler()
    connection = SQLiteConnectionProxy(sqlite3.connect(':memory:'), {'sqlite_statements': 0}, profiler)
    with closing(connection) as db:
        db.execute('CREATE TABLE values_table (value INTEGER)')
        db.executemany('INSERT INTO values_table VALUES (?)', [(i,) for i in range(5)])
        cursor = db.execute('SELECT value FROM values_table ORDER BY value')
        assert next(cursor) == (0,)
        assert next(cursor) == (1,)
        cursor.close()
        with pytest.raises(sqlite3.OperationalError):
            db.execute('SELECT missing FROM values_table')
    assert profiler.counters['sqlite_rows_fetched'] == 2


def test_sqlite_iteration_propagates_midstream_exception_without_counting_missing_rows():
    class FailingCursor:
        def __init__(self):
            self.rows = iter([(1,), RuntimeError('iteration failed')])

        def __iter__(self):
            return self

        def __next__(self):
            row = next(self.rows)
            if isinstance(row, Exception):
                raise row
            return row

    profiler = StageProfiler()
    cursor = SQLiteCursorProxy(FailingCursor(), {}, profiler)
    assert next(cursor) == (1,)
    with pytest.raises(RuntimeError, match='iteration failed'):
        next(cursor)
    assert profiler.counters['sqlite_rows_fetched'] == 1


def test_sqlite_benchmark_unprofiled_variant_uses_proxy(monkeypatch):
    import scripts.performance_sqlite_proxy as benchmark

    raw_proxy = benchmark.SQLiteConnectionProxy
    calls = []

    def proxy_spy(*args, **kwargs):
        calls.append(True)
        return raw_proxy(*args, **kwargs)

    monkeypatch.setattr(benchmark, 'SQLiteConnectionProxy', proxy_spy)
    connection = benchmark._setup_connection(8)
    try:
        _elapsed, digest, count = benchmark._scan_variant(connection, 8, 'proxy_unprofiled')
        assert count == 8
        assert digest
        assert calls == [True]
    finally:
        connection.close()


def test_sqlite_context_manager_rolls_back_and_propagates_exception():
    connection = SQLiteConnectionProxy(sqlite3.connect(':memory:'), {'sqlite_statements': 0})
    with closing(connection) as db:
        db.execute('CREATE TABLE values_table (value INTEGER)')
        with pytest.raises(RuntimeError, match='rollback'):
            with db:
                db.execute('INSERT INTO values_table VALUES (1)')
                raise RuntimeError('rollback')
        assert db.execute('SELECT count(*) FROM values_table').fetchone() == (0,)


def test_sqlite_executescript_counts_each_statement():
    counts = {'sqlite_statements': 0}
    connection = SQLiteConnectionProxy(sqlite3.connect(':memory:'), counts)
    with closing(connection) as db:
        db.executescript("CREATE TABLE values_table (value TEXT); INSERT INTO values_table VALUES ('a;b');")
        assert db.execute('SELECT value FROM values_table').fetchone() == ('a;b',)
    assert counts['sqlite_statements'] == 3


class _FakeCursor:
    def __init__(self):
        self.rows = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, *_args, **_kwargs):
        self.rows = [(1,), (2,), (3,)]
        return self

    def fetchone(self):
        return self.rows.pop(0) if self.rows else None

    def fetchmany(self, size=1):
        result, self.rows = self.rows[:size], self.rows[size:]
        return result

    def fetchall(self):
        result, self.rows = self.rows, []
        return result

    def __iter__(self):
        return self

    def __next__(self):
        if not self.rows:
            raise StopIteration
        return self.rows.pop(0)


class _FakeConnection:
    def __init__(self):
        self.closed = False
        self.cursor_value = _FakeCursor()

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()
        return False

    def cursor(self):
        return self.cursor_value

    def close(self):
        self.closed = True


def test_postgres_proxy_context_fetch_methods_iteration_and_counts():
    counts = {'postgres_statements': 0}
    profiler = StageProfiler()
    raw_connection = _FakeConnection()
    connection = PostgresConnectionProxy(raw_connection, counts, profiler)
    with connection:
        cursor = connection.cursor()
        with cursor:
            assert cursor.execute('SELECT 1') is cursor
            assert cursor.fetchone() == (1,)
            assert cursor.execute('SELECT 2') is cursor
            assert cursor.fetchmany(2) == [(1,), (2,)]
            assert cursor.execute('SELECT 3') is cursor
            assert cursor.fetchall() == [(1,), (2,), (3,)]
            assert cursor.execute('SELECT 4') is cursor
            assert list(cursor) == [(1,), (2,), (3,)]
    assert counts['postgres_statements'] == 4
    assert profiler.counters['postgres_rows_fetched'] == 9
    assert raw_connection.closed


def test_postgres_proxy_propagates_exception_and_closes_connection():
    raw_connection = _FakeConnection()
    connection = PostgresConnectionProxy(raw_connection, {'postgres_statements': 0})
    with pytest.raises(RuntimeError, match='postgres failure'):
        with connection:
            raise RuntimeError('postgres failure')
    assert raw_connection.closed


def test_stage_profiler_attributes_nested_time_without_double_count(monkeypatch):
    ticks = iter([100, 110, 150, 200])
    monkeypatch.setattr('scripts.performance_search.perf_counter_ns', lambda: next(ticks))
    profile = StageProfiler()
    with profile.measure('outer'):
        with profile.measure('inner'):
            pass
    report = profile.report(100)
    assert report['stages']['outer']['inclusive_ns'] == 100
    assert report['stages']['outer']['self_ns'] == 60
    assert report['stages']['inner']['inclusive_ns'] == 40
    assert report['stages']['inner']['self_ns'] == 40
    assert sum(stage['self_ns'] for stage in report['stages'].values()) == 100


def test_profile_report_handles_empty_stages_and_exceptions():
    profile = StageProfiler()
    with pytest.raises(ValueError, match='injected'):
        with profile.measure('failing'):
            raise ValueError('injected')
    assert profile.report(0)['stages']['failing']['share_of_total_percent'] == 0
    profile.reset()
    assert profile.report(0)['stages'] == {}
    assert json.dumps(profile.report(0))


def test_aggregate_stage_report_serializes_and_treats_missing_as_zero():
    profile = StageProfiler()
    profile.record('present', 10_000)
    rows = [{'profile': profile.report(10_000)}, {'profile': {'stages': {}}}]
    summary = _stage_summary(rows, [0.00001, 0.00001])
    assert summary['present']['calls'] == 1
    assert summary['present']['median_self_ms'] == pytest.approx(0.005)
    assert summary['present']['max_self_ms'] == pytest.approx(0.01)
    assert json.dumps(summary)


def test_performance_search_cli_keeps_old_arguments_and_adds_profile_flags():
    script = Path(__file__).resolve().parents[1] / 'scripts' / 'performance_search.py'
    result = subprocess.run([sys.executable, str(script), '--help'], capture_output=True, text=True, check=True)
    assert '--query-ids' in result.stdout
    assert '--profile-stages' in result.stdout
    assert '--profile-summary' in result.stdout


def test_old_call_signatures_remain_profile_compatible():
    def old_search(url, reference):
        return url, reference

    def profiled_search(url, reference, *, profile=None):
        return url, reference, profile

    assert not _supports_keyword(old_search, 'profile')
    assert _supports_keyword(profiled_search, 'profile')
