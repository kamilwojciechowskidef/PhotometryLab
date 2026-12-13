"""Repeatable read-only full-search timing and result capture for local checkouts."""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
import statistics
import subprocess
import platform
import sys
from pathlib import Path
from time import perf_counter


def _peak_working_set_bytes() -> int | None:
    if sys.platform != 'win32':
        return None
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
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()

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
    postgres_connect = psycopg.connect

    class CursorProxy:
        def __init__(self, cursor):
            self._cursor = cursor

        def __getattr__(self, name):
            return getattr(self._cursor, name)

        def __enter__(self):
            self._cursor.__enter__()
            return self

        def __exit__(self, *exc):
            return self._cursor.__exit__(*exc)

        def execute(self, *values, **kwargs):
            counts['postgres_statements'] += 1
            return self._cursor.execute(*values, **kwargs)

    class ConnectionProxy:
        def __init__(self, connection):
            self._connection = connection

        def __getattr__(self, name):
            return getattr(self._connection, name)

        def __enter__(self):
            self._connection.__enter__()
            return self

        def __exit__(self, *exc):
            return self._connection.__exit__(*exc)

        def cursor(self, *values, **kwargs):
            return CursorProxy(self._connection.cursor(*values, **kwargs))

    def connect_read_only(*values, **kwargs):
        kwargs = dict(kwargs)
        options = kwargs.get('options', '')
        if 'default_transaction_read_only=on' not in options:
            kwargs['options'] = (options + ' -c default_transaction_read_only=on').strip()
        return ConnectionProxy(postgres_connect(*values, **kwargs))

    psycopg.connect = connect_read_only

    sqlite_connect = sqlite3.connect

    class SQLiteCursorProxy:
        def __init__(self, cursor):
            self._cursor = cursor

        def __getattr__(self, name):
            return getattr(self._cursor, name)

        def execute(self, *values, **kwargs):
            counts['sqlite_statements'] += 1
            return self._cursor.execute(*values, **kwargs)

    class SQLiteConnectionProxy:
        def __init__(self, connection):
            self._connection = connection

        def __enter__(self):
            self._connection.__enter__()
            return self

        def __exit__(self, *exc):
            return self._connection.__exit__(*exc)

        def execute(self, *values, **kwargs):
            counts['sqlite_statements'] += 1
            return self._connection.execute(*values, **kwargs)

    sqlite3.connect = lambda *values, **kwargs: SQLiteConnectionProxy(sqlite_connect(*values, **kwargs))

    from photolab.database import database_url, load_stored_photometry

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
        if args.metadata_batch_size is not None:
            if not 1 <= args.metadata_batch_size <= 30_000:
                parser.error('--metadata-batch-size must be between 1 and 30000.')
            if not hasattr(search_module, '_METADATA_BATCH_SIZE'):
                parser.error('This checkout has no configurable metadata batching.')
            search_module._METADATA_BATCH_SIZE = args.metadata_batch_size
        active_metadata_batch_size = getattr(search_module, '_METADATA_BATCH_SIZE', None)

        original_select = search_module.select_candidates
        def capture_select(*values, **kwargs):
            outcome = original_select(*values, **kwargs)
            captured['candidate_ids'] = list(outcome[0])
            captured['feature_digest'] = values[2].digest
            return outcome
        search_module.select_candidates = capture_select
    else:
        import photolab.indexing as indexing_module

        original_candidates = indexing_module.candidate_file_ids
        def capture_candidates(*values, **kwargs):
            outcome = original_candidates(*values, **kwargs)
            captured['candidate_ids'] = list(outcome[1])
            captured['feature_digest'] = outcome[0].digest
            return outcome
        indexing_module.candidate_file_ids = capture_candidates

    query_rows = []
    query_selects = []
    full_operation_times = []
    artifact_info = None
    for file_id in query_ids:
        captured = {}
        before_counts = counts.copy()
        reference_started = perf_counter()
        reference = load_stored_photometry(url, int(file_id))
        reference_seconds = perf_counter() - reference_started
        reference_statements = counts['postgres_statements'] - before_counts['postgres_statements']
        if reference is None:
            raise ValueError(f'No photometry for query file_id={file_id}.')
        rank_counts = counts.copy()
        started = perf_counter()
        if args.mode == 'fourier':
            result, manifest = search_module.search(url, reference, args.index, args.fourier,
                                                    result_limit=50)
            index_shapes = int(manifest['shapes'])
            if artifact_info is None:
                artifact_info = {
                    'manifest_sha256': __import__('hashlib').sha256(
                        (args.index / 'manifest.json').read_bytes()).hexdigest(),
                    'catalogue_sqlite_sha256': manifest.get('catalogue_sqlite_sha256'),
                    'fourier_model_sha256': manifest.get('model_sha256'),
                    'shape_count': index_shapes,
                }
        else:
            result = indexing_module.rank_catalogue(url, reference,
                                                    max_candidates=args.max_candidates,
                                                    result_limit=50, allow_rotation=True)
            index_shapes = None
        seconds = perf_counter() - started
        full_operation_seconds = reference_seconds + seconds
        statements = counts['postgres_statements'] - rank_counts['postgres_statements']
        sqlite_statements = counts['sqlite_statements'] - rank_counts['sqlite_statements']
        query_selects.append(seconds)
        full_operation_times.append(full_operation_seconds)
        query_rows.append({
            'file_id': int(file_id), 'reference_read_seconds': reference_seconds,
            'full_operation_seconds': full_operation_seconds,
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
        })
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
                          'fourier_pool': 2_000 if args.mode == 'fourier' else None},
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
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: value for key, value in report.items() if key != 'queries'}, indent=2))


if __name__ == '__main__':
    main()
