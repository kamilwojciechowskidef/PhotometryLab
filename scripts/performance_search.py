"""Repeatable read-only full-search timing and result capture for local checkouts."""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
import statistics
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--checkout', type=Path, required=True, help='Code checkout to benchmark.')
    parser.add_argument('--env-file', type=Path, required=True, help='Local .env path; never copied to the checkout.')
    parser.add_argument('--query-ids', type=Path, required=True, help='JSON array of stable photometry file IDs.')
    parser.add_argument('--mode', choices=('lsh', 'fourier'), required=True)
    parser.add_argument('--index', type=Path, help='Frozen Fourier index directory.')
    parser.add_argument('--fourier', type=Path, help='Fourier model directory with pca-32.npz.')
    parser.add_argument('--max-candidates', type=int, default=10_000)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()

    checkout = args.checkout.resolve()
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

    psycopg.connect = lambda *values, **kwargs: ConnectionProxy(postgres_connect(*values, **kwargs))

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
    query_ids = json.loads(args.query_ids.read_text(encoding='utf-8-sig'))
    if args.mode == 'fourier':
        if args.index is None or args.fourier is None:
            parser.error('--index and --fourier are required in fourier mode.')
        import photolab.ml_catalogue_search as search_module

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
        else:
            result = indexing_module.rank_catalogue(url, reference,
                                                    max_candidates=args.max_candidates,
                                                    result_limit=50, allow_rotation=True)
            index_shapes = None
        seconds = perf_counter() - started
        statements = counts['postgres_statements'] - rank_counts['postgres_statements']
        sqlite_statements = counts['sqlite_statements'] - rank_counts['sqlite_statements']
        query_selects.append(seconds)
        query_rows.append({
            'file_id': int(file_id), 'reference_read_seconds': reference_seconds,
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
        'mode': args.mode, 'checkout': str(checkout), 'query_ids': [int(value) for value in query_ids],
        'query_count': len(query_rows), 'candidate_limit': 2_000 if args.mode == 'fourier' else args.max_candidates,
        'median_seconds': statistics.median(query_selects),
        'p95_seconds': _nearest_rank(query_selects, .95),
        'first_seconds': query_selects[0],
        'warm_median_seconds': statistics.median(query_selects[1:]) if len(query_selects) > 1 else None,
        'peak_working_set_bytes': _peak_working_set_bytes(), 'queries': query_rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: value for key, value in report.items() if key != 'queries'}, indent=2))


if __name__ == '__main__':
    main()
