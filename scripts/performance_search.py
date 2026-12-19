"""Repeatable read-only full-search timing and result capture for local checkouts."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from functools import wraps
from contextvars import ContextVar
import json
import math
import sqlite3
import statistics
import subprocess
import platform
import sys
from pathlib import Path
from time import perf_counter, perf_counter_ns


def _sqlite_script_statement_count(script):
    pending = ''
    count = 0
    for character in script:
        pending += character
        if character == ';' and sqlite3.complete_statement(pending):
            count += 1
            pending = ''
    if pending.strip():
        count += 1
    return count


class StageProfiler:
    """Collect inclusive and exclusive nanoseconds without double counting nesting."""

    def __init__(self):
        self.stages = {}
        self._stack = ContextVar(f'search_profile_stack_{id(self)}', default=())
        self.counters = {}

    @contextmanager
    def measure(self, name):
        stack = self._stack.get()
        started = perf_counter_ns()
        token = self._stack.set((*stack, (name, started, 0)))
        try:
            yield
        finally:
            finished = perf_counter_ns()
            elapsed = finished - started
            current = self._stack.get()
            _, _, children = current[-1]
            entry = self.stages.setdefault(name, {'calls': 0, 'inclusive_ns': 0, 'self_ns': 0})
            entry['calls'] += 1
            entry['inclusive_ns'] += elapsed
            entry['self_ns'] += max(0, elapsed - children)
            self._stack.reset(token)
            if stack:
                parent_name, parent_started, parent_children = stack[-1]
                self._stack.set((*stack[:-1], (parent_name, parent_started, parent_children + elapsed)))

    def count(self, name, amount=1):
        self.counters[name] = self.counters.get(name, 0) + amount

    def record(self, name, elapsed_ns):
        entry = self.stages.setdefault(name, {'calls': 0, 'inclusive_ns': 0, 'self_ns': 0})
        entry['calls'] += 1
        entry['inclusive_ns'] += elapsed_ns
        entry['self_ns'] += elapsed_ns

    def reset(self):
        self.stages.clear()
        self.counters.clear()

    def report(self, total_ns):
        stages = {}
        for name, value in self.stages.items():
            stages[name] = {**value,
                            'inclusive_ms': value['inclusive_ns'] / 1_000_000,
                            'self_ms': value['self_ns'] / 1_000_000,
                            'share_of_total_percent': (value['self_ns'] / total_ns * 100
                                                        if total_ns else 0.0)}
        return {'stages': stages, 'counters': dict(self.counters),
                'timing_note': ('Stage self_ms excludes nested profiled stages. Inclusive times overlap and '
                                'must not be summed. PostgreSQL execute includes driver/network work and may '
                                'include server execution, transfer, and decoding; it is not server-only time.')}


class SQLiteCursorProxy:
    def __init__(self, cursor, counts, profiler=None):
        self._cursor, self._counts, self._profiler = cursor, counts, profiler

    def __getattr__(self, name):
        return getattr(self._cursor, name)

    def __enter__(self):
        enter = getattr(self._cursor, '__enter__', None)
        if enter is not None:
            enter()
        return self

    def __exit__(self, *exc):
        exit_method = getattr(self._cursor, '__exit__', None)
        if exit_method is not None:
            return exit_method(*exc)
        self._cursor.close()
        return False

    def close(self):
        return self._cursor.close()

    def execute(self, *args, **kwargs):
        self._counts['sqlite_statements'] += 1
        if self._profiler is None:
            self._cursor.execute(*args, **kwargs)
        else:
            with self._profiler.measure('sqlite.execute_combined'):
                self._cursor.execute(*args, **kwargs)
        return self

    def executemany(self, *args, **kwargs):
        self._counts['sqlite_statements'] += 1
        self._cursor.executemany(*args, **kwargs)
        return self

    def executescript(self, *args, **kwargs):
        self._counts['sqlite_statements'] += _sqlite_script_statement_count(args[0])
        self._cursor.executescript(*args, **kwargs)
        return self

    def _record_rows(self, rows):
        if self._profiler is not None:
            self._profiler.count('sqlite_rows_fetched', len(rows) if rows is not None else 0)
        return rows

    def fetchone(self):
        if self._profiler is None:
            row = self._cursor.fetchone()
        else:
            with self._profiler.measure('sqlite.fetch_buffered'):
                row = self._cursor.fetchone()
        self._record_rows([row] if row is not None else [])
        return row

    def fetchmany(self, size=None):
        if self._profiler is None:
            rows = self._cursor.fetchmany() if size is None else self._cursor.fetchmany(size)
        else:
            with self._profiler.measure('sqlite.fetch_buffered'):
                rows = self._cursor.fetchmany() if size is None else self._cursor.fetchmany(size)
        return self._record_rows(rows)

    def fetchall(self):
        if self._profiler is None:
            rows = self._cursor.fetchall()
        else:
            with self._profiler.measure('sqlite.fetch_buffered'):
                rows = self._cursor.fetchall()
        return self._record_rows(rows)

    def __iter__(self):
        # With no profiler, iterate the native cursor directly. This avoids a
        # Python proxy call per row when only SQL statement counts are needed.
        return iter(self._cursor) if self._profiler is None else self

    def __next__(self):
        row = next(self._cursor)
        if self._profiler is not None:
            self._profiler.count('sqlite_rows_fetched')
        return row


class SQLiteConnectionProxy:
    def __init__(self, connection, counts, profiler=None):
        self._connection, self._counts, self._profiler = connection, counts, profiler

    def __getattr__(self, name):
        return getattr(self._connection, name)

    def __enter__(self):
        self._connection.__enter__()
        return self

    def __exit__(self, *exc):
        return self._connection.__exit__(*exc)

    def close(self):
        return self._connection.close()

    def cursor(self, *args, **kwargs):
        return SQLiteCursorProxy(self._connection.cursor(*args, **kwargs), self._counts, self._profiler)

    def execute(self, *args, **kwargs):
        self._counts['sqlite_statements'] += 1
        if self._profiler is None:
            cursor = self._connection.execute(*args, **kwargs)
        else:
            with self._profiler.measure('sqlite.execute_combined'):
                cursor = self._connection.execute(*args, **kwargs)
        return SQLiteCursorProxy(cursor, self._counts, self._profiler)

    def executemany(self, *args, **kwargs):
        self._counts['sqlite_statements'] += 1
        return SQLiteCursorProxy(self._connection.executemany(*args, **kwargs), self._counts, self._profiler)

    def executescript(self, *args, **kwargs):
        self._counts['sqlite_statements'] += _sqlite_script_statement_count(args[0])
        return SQLiteCursorProxy(self._connection.executescript(*args, **kwargs), self._counts, self._profiler)


class PostgresCursorProxy:
    def __init__(self, cursor, counts, profiler=None):
        self._cursor, self._counts, self._profiler = cursor, counts, profiler

    def __getattr__(self, name):
        return getattr(self._cursor, name)

    def __enter__(self):
        self._cursor.__enter__()
        return self

    def __exit__(self, *exc):
        return self._cursor.__exit__(*exc)

    def close(self):
        return self._cursor.close()

    def execute(self, *args, **kwargs):
        self._counts['postgres_statements'] += 1
        if self._profiler is None:
            self._cursor.execute(*args, **kwargs)
            return self
        sql = str(args[0]).lower() if args else ''
        if 'from photolab.feature_sets' in sql:
            stage = 'postgres.execute_lsh_candidate_query'
        elif 'from photolab.photometry_files f' in sql:
            stage = 'postgres.execute_fourier_candidate_query'
        elif 'from photolab.photometries' in sql:
            stage = 'postgres.execute_reference_or_photometry_query'
        else:
            stage = 'postgres.execute_other'
        with self._profiler.measure(stage):
            self._cursor.execute(*args, **kwargs)
        return self

    def _record_rows(self, rows):
        if self._profiler is not None:
            self._profiler.count('postgres_rows_fetched', len(rows) if rows is not None else 0)
        return rows

    def fetchone(self):
        if self._profiler is None:
            row = self._cursor.fetchone()
        else:
            with self._profiler.measure('postgres.fetch_buffered'):
                row = self._cursor.fetchone()
        self._record_rows([row] if row is not None else [])
        return row

    def fetchmany(self, size=None):
        if self._profiler is None:
            rows = self._cursor.fetchmany() if size is None else self._cursor.fetchmany(size)
        else:
            with self._profiler.measure('postgres.fetch_buffered'):
                rows = self._cursor.fetchmany() if size is None else self._cursor.fetchmany(size)
        return self._record_rows(rows)

    def fetchall(self):
        if self._profiler is None:
            rows = self._cursor.fetchall()
        else:
            with self._profiler.measure('postgres.fetch_buffered'):
                rows = self._cursor.fetchall()
        return self._record_rows(rows)

    def __iter__(self):
        return iter(self._cursor) if self._profiler is None else self

    def __next__(self):
        row = next(self._cursor)
        if self._profiler is not None:
            self._profiler.count('postgres_rows_fetched')
        return row


class PostgresConnectionProxy:
    def __init__(self, connection, counts, profiler=None):
        self._connection, self._counts, self._profiler = connection, counts, profiler

    def __getattr__(self, name):
        return getattr(self._connection, name)

    def __enter__(self):
        self._connection.__enter__()
        return self

    def __exit__(self, *exc):
        return self._connection.__exit__(*exc)

    def close(self):
        return self._connection.close()

    def cursor(self, *args, **kwargs):
        return PostgresCursorProxy(self._connection.cursor(*args, **kwargs), self._counts, self._profiler)


def _time_function(module, attribute, stage, profiler):
    if module is None or not hasattr(module, attribute):
        return None
    original = getattr(module, attribute)

    @wraps(original)
    def timed(*args, **kwargs):
        with profiler.measure(stage):
            return original(*args, **kwargs)
    setattr(module, attribute, timed)
    return original


def _supports_keyword(function, keyword):
    import inspect
    try:
        return keyword in inspect.signature(function).parameters
    except (TypeError, ValueError):
        return False


def _stage_summary(query_rows, operation_times):
    rows = [row['profile'] for row in query_rows if 'profile' in row]
    names = sorted({name for row in rows for name in row['stages'] if name != 'operation.total'})
    result = {}
    total_ns = sum(int(seconds * 1_000_000_000) for seconds in operation_times)
    for name in names:
        values = [row['stages'].get(name, {}).get('self_ns', 0) for row in rows]
        calls = sum(row['stages'].get(name, {}).get('calls', 0) for row in rows)
        self_total = sum(values)
        result[name] = {
            'calls': calls,
            'median_self_ms': statistics.median(values) / 1_000_000,
            'p95_self_ms': _nearest_rank(values, .95) / 1_000_000,
            'max_self_ms': max(values, default=0) / 1_000_000,
            'share_of_total_percent': self_total / total_ns * 100 if total_ns else 0.0,
        }
    return result


def _instrument_common(profiler, mode, search_module, indexing_module, database_module):
    """Instrument expensive boundaries only in this benchmark process."""
    import photolab.analysis as analysis_module
    import photolab.features as features_module

    _time_function(database_module, 'load_stored_photometry', 'reference.load_and_deserialize', profiler)
    _time_function(database_module, 'photometry_from_data', 'photometry.deserialize', profiler)
    _time_function(analysis_module, 'shape_matrix', 'photometry.interpolate_normalize', profiler)
    _time_function(analysis_module, 'sample', 'photometry.interpolate', profiler)
    _time_function(features_module, '_canonical_vector', 'feature.canonical_vector', profiler)
    _time_function(features_module, 'feature_bucket_matrix', 'feature.bucket_generation', profiler)

    if mode == 'fourier':
        _time_function(search_module, 'build_feature', 'feature.build', profiler)
        _time_function(search_module, 'shape_matrix', 'photometry.interpolate_normalize', profiler)
        _time_function(search_module, 'photometry_from_data', 'photometry.deserialize', profiler)
        _time_function(search_module, 'select_candidates', 'fourier.select_candidates_total', profiler)
        _time_function(search_module, '_rank_database', 'fourier.fetch_validate_rank_total', profiler)
        _time_function(search_module, 'search', 'engine.search_total', profiler)
    else:
        _time_function(indexing_module, 'build_feature', 'feature.build', profiler)
        _time_function(indexing_module, 'candidate_file_ids', 'lsh.candidate_lookup_total', profiler)
        _time_function(indexing_module, 'load_stored_photometries', 'lsh.fetch_deserialize_total', profiler)
        _time_function(indexing_module, 'rank_catalogue', 'lsh.rank_catalogue_total', profiler)


def _peak_working_set_bytes() -> int | None:
    if sys.platform == 'win32':
        import ctypes
        from ctypes import wintypes

        class MemoryCounters(ctypes.Structure):
            _fields_ = [('cb', wintypes.DWORD), ('PageFaultCount', wintypes.DWORD),
                        ('PeakWorkingSetSize', ctypes.c_size_t), ('WorkingSetSize', ctypes.c_size_t),
                        ('QuotaPeakPagedPoolUsage', ctypes.c_size_t), ('QuotaPagedPoolUsage', ctypes.c_size_t),
                        ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t), ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
                        ('PagefileUsage', ctypes.c_size_t), ('PeakPagefileUsage', ctypes.c_size_t)]

        counters = MemoryCounters()
        counters.cb = ctypes.sizeof(counters)
        kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
        psapi = ctypes.WinDLL('psapi', use_last_error=True)
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(MemoryCounters), wintypes.DWORD]
        psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
        process = kernel32.GetCurrentProcess()
        if not psapi.GetProcessMemoryInfo(process, ctypes.byref(counters), counters.cb):
            return None
        return int(counters.PeakWorkingSetSize)
    try:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return int(peak if sys.platform == 'darwin' else peak * 1024)
    except (ImportError, OSError, ValueError):
        return None


def _nearest_rank(values, percentile):
    return sorted(values)[max(0, math.ceil(percentile * len(values)) - 1)]


def _checkout_sha(checkout, supplied):
    actual = None
    if (checkout / '.git').exists():
        try:
            actual = subprocess.check_output(
                ['git', '-C', str(checkout), 'rev-parse', 'HEAD'], text=True,
                stderr=subprocess.DEVNULL,
            ).strip()
        except (OSError, subprocess.CalledProcessError):
            raise ValueError('Cannot read the checkout HEAD SHA.')
    if supplied:
        if actual is not None and supplied.lower() != actual.lower():
            raise ValueError(f'--checkout-sha {supplied} does not match actual HEAD {actual}.')
        return supplied
    if actual is None:
        raise ValueError('Checkout has no .git metadata; pass --checkout-sha for this archived revision.')
    return actual


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--checkout', type=Path, required=True, help='Code checkout to benchmark.')
    parser.add_argument('--checkout-sha', help='Required for archived checkouts without .git.')
    parser.add_argument('--env-file', type=Path, required=True, help='Local .env path; never copied to the checkout.')
    parser.add_argument('--query-ids', type=Path, required=True, help='JSON array of stable photometry file IDs.')
    parser.add_argument('--mode', choices=('lsh', 'fourier'), required=True)
    parser.add_argument('--index', type=Path, help='Frozen Fourier index directory.')
    parser.add_argument('--fourier', type=Path, help='Fourier model directory with pca-32.npz.')
    parser.add_argument('--metadata-batch-size', type=int,
                        help='Fourier SQLite metadata batch size for controlled A/B tests.')
    parser.add_argument('--max-candidates', type=int, default=10_000)
    parser.add_argument('--numeric-index', type=Path,
                        help='Optional exact float64 mmap pilot root with CURRENT; stale/partial indexes fall back.')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--profile-stages', action='store_true',
                        help='Collect detailed per-query stage timing and counters.')
    parser.add_argument('--profile-summary', action='store_true',
                        help='Print the most expensive profiled stages in a readable form.')
    args = parser.parse_args()
    if args.profile_summary and not args.profile_stages:
        parser.error('--profile-summary requires --profile-stages.')

    checkout = args.checkout.resolve()
    checkout_sha = _checkout_sha(checkout, args.checkout_sha)
    checkout_dirty = None
    if (checkout / '.git').exists():
        checkout_dirty = bool(subprocess.check_output(
            ['git', '-C', str(checkout), 'status', '--porcelain'], text=True
        ).strip())
    sys.path.insert(0, str(checkout))
    import psycopg

    counts = {'postgres_statements': 0, 'sqlite_statements': 0}
    profiler = StageProfiler() if args.profile_stages else None
    postgres_connect = psycopg.connect

    def connect_read_only(*values, **kwargs):
        kwargs = dict(kwargs)
        options = kwargs.get('options', '')
        if 'default_transaction_read_only=on' not in options:
            kwargs['options'] = (options + ' -c default_transaction_read_only=on').strip()
        counts['postgres_connects'] = counts.get('postgres_connects', 0) + 1
        if profiler is None:
            connection = postgres_connect(*values, **kwargs)
        else:
            with profiler.measure('postgres.connect'):
                connection = postgres_connect(*values, **kwargs)
        return PostgresConnectionProxy(connection, counts, profiler)

    psycopg.connect = connect_read_only

    sqlite_connect = sqlite3.connect

    sqlite3.connect = lambda *values, **kwargs: SQLiteConnectionProxy(
        sqlite_connect(*values, **kwargs), counts, profiler)

    import photolab.database as database_module
    from photolab.database import database_url

    url = database_url(args.env_file)
    import numpy as np
    import psycopg as psycopg_module
    with postgres_connect(url, connect_timeout=5,
                          options='-c default_transaction_read_only=on') as connection:
        with connection.cursor() as cursor:
            cursor.execute('SHOW transaction_read_only')
            read_only = cursor.fetchone()[0]
            cursor.execute('SHOW server_version')
            postgres_version = cursor.fetchone()[0]
    if read_only != 'on':
        raise RuntimeError('Benchmark PostgreSQL connection is not read-only.')
    query_ids = json.loads(args.query_ids.read_text(encoding='utf-8-sig'))
    if args.mode == 'fourier':
        if args.index is None or args.fourier is None:
            parser.error('--index and --fourier are required in fourier mode.')
        import photolab.ml_catalogue_search as search_module
        numeric_index = None
        if args.numeric_index is not None:
            from photolab.numeric_photometry_index import NumericPhotometryIndex
            numeric_index = NumericPhotometryIndex(args.numeric_index)
        if args.metadata_batch_size is not None:
            if not 1 <= args.metadata_batch_size <= 30_000:
                parser.error('--metadata-batch-size must be between 1 and 30000.')
            if not hasattr(search_module, '_METADATA_BATCH_SIZE'):
                parser.error('This checkout has no configurable metadata batching.')
            search_module._METADATA_BATCH_SIZE = args.metadata_batch_size
        active_metadata_batch_size = getattr(search_module, '_METADATA_BATCH_SIZE', None)

        if profiler is not None:
            _instrument_common(profiler, args.mode, search_module, None, database_module)

        original_select = search_module.select_candidates
        def capture_select(*values, **kwargs):
            outcome = original_select(*values, **kwargs)
            captured['candidate_ids'] = outcome[0]
            captured['feature_digest'] = values[2].digest
            return outcome
        search_module.select_candidates = capture_select
    else:
        import photolab.indexing as indexing_module
        numeric_index = None
        if args.numeric_index is not None:
            from photolab.numeric_photometry_index import NumericPhotometryIndex
            numeric_index = NumericPhotometryIndex(args.numeric_index)

        if profiler is not None:
            _instrument_common(profiler, args.mode, None, indexing_module, database_module)

        original_candidates = indexing_module.candidate_file_ids
        def capture_candidates(*values, **kwargs):
            outcome = original_candidates(*values, **kwargs)
            captured['candidate_ids'] = outcome[1]
            captured['feature_digest'] = outcome[0].digest
            return outcome
        indexing_module.candidate_file_ids = capture_candidates

    load_stored_photometry = database_module.load_stored_photometry
    profile_search_supported = (profiler is not None and args.mode == 'fourier' and
                                 _supports_keyword(search_module.search, 'profile'))
    profile_rank_supported = (profiler is not None and args.mode == 'lsh' and
                              _supports_keyword(indexing_module.rank_catalogue, 'profile'))
    report_manifest_path = args.index / 'manifest.json' if args.mode == 'fourier' else None

    query_rows = []
    query_selects = []
    full_operation_times = []
    artifact_info = None
    for file_id in query_ids:
        if profiler is not None:
            profiler.reset()
        captured = {}
        before_counts = counts.copy()
        operation_started_ns = perf_counter_ns()
        reference_started_ns = perf_counter_ns()
        reference = load_stored_photometry(url, int(file_id))
        reference_elapsed_ns = perf_counter_ns() - reference_started_ns
        reference_seconds = reference_elapsed_ns / 1_000_000_000
        reference_statements = counts['postgres_statements'] - before_counts['postgres_statements']
        if reference is None:
            raise ValueError(f'No photometry for query file_id={file_id}.')
        rank_counts = counts.copy()
        if args.mode == 'fourier':
            search_kwargs = {'result_limit': 50}
            if numeric_index is not None:
                search_kwargs['numeric_index'] = numeric_index
            if profile_search_supported:
                search_kwargs['profile'] = profiler
        else:
            search_kwargs = {'max_candidates': args.max_candidates,
                             'result_limit': 50, 'allow_rotation': True}
            if numeric_index is not None:
                search_kwargs['numeric_index'] = numeric_index
            if profile_rank_supported:
                search_kwargs['profile'] = profiler
        manifest_state_before = None
        if report_manifest_path is not None:
            stat = report_manifest_path.stat()
            manifest_state_before = (stat.st_size, stat.st_mtime_ns)
        search_started_ns = perf_counter_ns()
        if args.mode == 'fourier':
            result, manifest = search_module.search(url, reference, args.index, args.fourier,
                                                    **search_kwargs)
        else:
            result = indexing_module.rank_catalogue(url, reference,
                                                    **search_kwargs)
        search_elapsed_ns = perf_counter_ns() - search_started_ns
        operation_elapsed_ns = perf_counter_ns() - operation_started_ns
        seconds = search_elapsed_ns / 1_000_000_000
        full_operation_ns = operation_elapsed_ns
        full_operation_seconds = full_operation_ns / 1_000_000_000
        component_sum_seconds = reference_seconds + seconds
        component_delta_seconds = full_operation_seconds - component_sum_seconds
        index_shapes = int(manifest['shapes']) if args.mode == 'fourier' else None
        if report_manifest_path is not None:
            manifest_bytes = report_manifest_path.read_bytes()
            stat_after = report_manifest_path.stat()
            if manifest_state_before != (stat_after.st_size, stat_after.st_mtime_ns):
                raise RuntimeError('Fourier manifest changed during the measured operation.')
            if artifact_info is None:
                artifact_info = {
                    'manifest_sha256': __import__('hashlib').sha256(manifest_bytes).hexdigest(),
                    'catalogue_sqlite_sha256': manifest.get('catalogue_sqlite_sha256'),
                    'fourier_model_sha256': manifest.get('model_sha256'),
                    'shape_count': index_shapes,
                }
        if profiler is not None:
            profiler.record('operation.total', operation_elapsed_ns)
        statements = counts['postgres_statements'] - rank_counts['postgres_statements']
        sqlite_statements = counts['sqlite_statements'] - rank_counts['sqlite_statements']
        query_selects.append(seconds)
        full_operation_times.append(full_operation_seconds)
        query_row = {
            'file_id': int(file_id), 'reference_read_seconds': reference_seconds,
            'full_operation_seconds': full_operation_seconds,
            'full_operation_component_sum_seconds': component_sum_seconds,
            'full_operation_component_delta_seconds': component_delta_seconds,
            'reference_postgres_statements': reference_statements,
            'search_seconds': seconds, 'postgres_statements': statements,
            'sqlite_statements': sqlite_statements,
            'candidates_examined': result.candidates_examined,
            'candidate_pool': captured.get('candidate_ids', []),
            'candidate_pool_sha256': __import__('hashlib').sha256(
                json.dumps(captured.get('candidate_ids', []), separators=(',', ':')).encode()).hexdigest(),
            'feature_digest': captured.get('feature_digest'), 'index_shapes': index_shapes,
            'top50': [{'file_id': int(candidate_id), 'filename': score.filename,
                       'rmse': score.rmse, 'cosine': score.cosine,
                       'rotation_deg': score.rotation_deg}
                      for candidate_id, score in result.results],
        }
        if profiler is not None:
            query_row['profile'] = profiler.report(full_operation_ns)
            operation_profile_ns = query_row['profile']['stages'].get(
                'operation.total', {}).get('inclusive_ns')
            query_row['profile']['operation_total_delta_ns'] = (
                operation_profile_ns - full_operation_ns if operation_profile_ns is not None else None)
            query_row['profile']['counters'].update({
                'postgres_connects': counts.get('postgres_connects', 0) - before_counts.get('postgres_connects', 0),
                'postgres_statements': counts['postgres_statements'] - before_counts['postgres_statements'],
                'sqlite_statements': counts['sqlite_statements'] - before_counts['sqlite_statements'],
                'candidates_processed': result.candidates_examined,
            })
        query_rows.append(query_row)
        print(f"{args.mode} file_id={file_id} candidates={result.candidates_examined} "
              f"search_s={seconds:.4f} db={statements} sqlite={sqlite_statements}", flush=True)

    report = {
        'mode': args.mode, 'checkout': str(checkout), 'checkout_sha': checkout_sha,
        'checkout_dirty': checkout_dirty,
        'environment': {'python': platform.python_version(), 'platform': platform.platform(),
                        'numpy': np.__version__, 'sqlite': sqlite3.sqlite_version,
                        'psycopg': psycopg_module.__version__, 'postgresql': postgres_version,
                        'postgres_read_only': read_only},
        'query_ids': [int(value) for value in query_ids],
        'query_count': len(query_rows), 'candidate_limit': 2_000 if args.mode == 'fourier' else args.max_candidates,
        'metadata_batch_size': active_metadata_batch_size if args.mode == 'fourier' else None,
        'index_artifacts': artifact_info,
        'checkout_sha_verified_against_head': (checkout_sha == subprocess.check_output(
            ['git', '-C', str(checkout), 'rev-parse', 'HEAD'], text=True,
            stderr=subprocess.DEVNULL).strip()) if (checkout / '.git').exists() else None,
        'configuration': {'allow_rotation': True,
                          'result_limit': 50,
                          'fourier_pool': 2_000 if args.mode == 'fourier' else None,
                          'numeric_index': str(args.numeric_index) if args.numeric_index else None},
        'median_seconds': statistics.median(query_selects),
        'p95_seconds': _nearest_rank(query_selects, .95),
        'max_seconds': max(query_selects),
        'first_seconds': query_selects[0],
        'warm_median_seconds': statistics.median(query_selects[1:]) if len(query_selects) > 1 else None,
        'warm_p95_seconds': _nearest_rank(query_selects[1:], .95) if len(query_selects) > 1 else None,
        'warm_max_seconds': max(query_selects[1:]) if len(query_selects) > 1 else None,
        'full_operation_median_seconds': statistics.median(full_operation_times),
        'full_operation_p95_seconds': _nearest_rank(full_operation_times, .95),
        'full_operation_max_seconds': max(full_operation_times),
        'full_operation_first_seconds': full_operation_times[0],
        'full_operation_warm_median_seconds': (statistics.median(full_operation_times[1:])
                                                if len(full_operation_times) > 1 else None),
        'full_operation_warm_p95_seconds': (_nearest_rank(full_operation_times[1:], .95)
                                            if len(full_operation_times) > 1 else None),
        'full_operation_warm_max_seconds': max(full_operation_times[1:])
                                           if len(full_operation_times) > 1 else None,
        'peak_working_set_bytes': _peak_working_set_bytes(), 'queries': query_rows,
        'profile_stages_active': profiler is not None,
        'profile_overhead_calibration': (
            'Instrumentation is included in profiled elapsed times. Its overhead is not subtracted; '
            'estimate it with matched profile-on/profile-off runs using identical query IDs and settings.'
            if profiler is not None else None),
        'profile_compatibility': (
            'Profile-aware checkouts report internal stages; older checkouts fall back to available '
            'function boundaries and SQL proxy timings.' if profiler is not None else None),
    }
    if profiler is not None:
        report['stage_summary'] = _stage_summary(query_rows, full_operation_times)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: value for key, value in report.items() if key != 'queries'}, indent=2))
    if args.profile_summary:
        ranked_stages = sorted(report['stage_summary'].items(),
                               key=lambda item: item[1]['median_self_ms'], reverse=True)[:10]
        print('Most expensive stages (median exclusive ms; p95 exclusive ms; calls):')
        for name, stats in ranked_stages:
            print(f"{name}: {stats['median_self_ms']:.3f}; {stats['p95_self_ms']:.3f}; {stats['calls']}")


if __name__ == '__main__':
    main()
