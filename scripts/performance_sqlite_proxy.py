"""Light in-memory benchmark of proxy iteration and per-row profiling overhead."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import random
import sqlite3
import statistics
import sys
from time import perf_counter_ns
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.performance_search import SQLiteConnectionProxy, StageProfiler


class _LegacyCursorProxy:
    """Reproduce the pre-fix per-row timer and row-count path for A/B only."""

    def __init__(self, cursor, profiler):
        self._cursor = cursor
        self._profiler = profiler

    def __iter__(self):
        return self

    def __next__(self):
        with self._profiler.measure('sqlite.fetch_buffered'):
            row = next(self._cursor)
        self._profiler.count('sqlite_rows_fetched', 1)
        return row


class _LegacyConnectionProxy:
    def __init__(self, connection, counts, profiler):
        self._connection, self._counts, self._profiler = connection, counts, profiler

    def execute(self, *args, **kwargs):
        with self._profiler.measure('sqlite.execute_combined'):
            cursor = self._connection.execute(*args, **kwargs)
        self._counts['sqlite_statements'] += 1
        return _LegacyCursorProxy(cursor, self._profiler)


def _lower_priority():
    if sys.platform != 'win32':
        return False
    try:
        import ctypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        kernel.SetPriorityClass.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
        kernel.SetPriorityClass.restype = ctypes.c_int
        return bool(kernel.SetPriorityClass(kernel.GetCurrentProcess(), 0x4000))
    except (AttributeError, OSError):
        return False


def _scan(connection, count, variant):
    profiler = None
    counts = {'sqlite_statements': 0}
    if variant == 'sqlite_direct':
        active_connection = connection
    elif variant == 'proxy_unprofiled':
        active_connection = SQLiteConnectionProxy(connection, counts)
    elif variant == 'proxy_profiled_before':
        profiler = StageProfiler()
        active_connection = _LegacyConnectionProxy(connection, counts, profiler)
    elif variant == 'proxy_profiled_after':
        profiler = StageProfiler()
        active_connection = SQLiteConnectionProxy(connection, counts, profiler)
    else:
        raise ValueError(f'Unknown benchmark variant: {variant}')

    started = perf_counter_ns()
    if profiler is None:
        ids = np.fromiter((row[0] for row in active_connection.execute(
            'SELECT file_id FROM records ORDER BY file_id')), dtype=np.int64, count=count)
    else:
        with profiler.measure('sqlite.catalogue_id_scan'):
            ids = np.fromiter((row[0] for row in active_connection.execute(
                'SELECT file_id FROM records ORDER BY file_id')), dtype=np.int64, count=count)
    elapsed_ns = perf_counter_ns() - started
    if variant != 'sqlite_direct' and counts['sqlite_statements'] != 1:
        raise RuntimeError(f'{variant} must execute one statement through the proxy.')
    if profiler is not None and profiler.counters.get('sqlite_rows_fetched') != count:
        raise RuntimeError(f'{variant} recorded an incorrect row count.')
    digest = hashlib.sha256(ids.tobytes()).hexdigest()
    return elapsed_ns, digest, len(ids)


def _scan_variant(connection, count, name):
    return _scan(connection, count, name)


def _setup_connection(count):
    connection = sqlite3.connect(':memory:')
    connection.execute('CREATE TABLE records (file_id INTEGER PRIMARY KEY)')
    connection.executemany('INSERT INTO records VALUES (?)', ((value,) for value in range(1, count + 1)))
    return connection


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sizes', type=int, nargs='+', default=[1_000, 10_000, 50_000])
    parser.add_argument('--repetitions', type=int, default=5)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--output', help='Optional path for the synthetic JSON report.')
    args = parser.parse_args(argv)
    if args.repetitions < 5 or any(size < 1 for size in args.sizes):
        parser.error('Use at least five repetitions and positive record counts.')

    priority_lowered = _lower_priority()
    variants = ('sqlite_direct', 'proxy_unprofiled', 'proxy_profiled_before', 'proxy_profiled_after')
    rng = random.Random(args.seed)
    report = {
        'benchmark': 'synthetic_sqlite_proxy_iteration',
        'environment': {'python': platform.python_version(), 'platform': platform.platform(),
                        'sqlite': sqlite3.sqlite_version, 'numpy': np.__version__,
                        'priority_lowered': priority_lowered,
                        'thread_limits': {key: os.environ.get(key) for key in
                                          ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS')}},
        'configuration': {'sizes': args.sizes, 'warmups_per_variant': 1,
                          'repetitions_per_variant': args.repetitions, 'seed': args.seed,
                          'order': 'randomized independently for each warmup and repetition; serial execution'},
        'results': {},
    }

    for count in args.sizes:
        connection = _setup_connection(count)
        samples = {name: [] for name in variants}
        hashes = {name: set() for name in variants}
        orders = []

        def run(name):
            elapsed_ns, digest, returned = _scan_variant(connection, count, name)
            if returned != count:
                raise RuntimeError(f'{name} returned {returned} rows; expected {count}.')
            hashes[name].add(digest)
            return elapsed_ns

        warm_order = list(variants)
        rng.shuffle(warm_order)
        orders.append({'kind': 'warmup', 'variants': warm_order})
        for name in warm_order:
            run(name)

        for repetition in range(args.repetitions):
            order = list(variants)
            rng.shuffle(order)
            orders.append({'kind': 'measurement', 'repetition': repetition + 1, 'variants': order})
            for name in order:
                samples[name].append(run(name))

        if len({next(iter(value)) for value in hashes.values() if len(value) == 1}) != 1 or any(
                len(value) != 1 for value in hashes.values()):
            raise RuntimeError('Variant result digests differ.')
        direct_median = statistics.median(samples['sqlite_direct'])
        result = {}
        for name in variants:
            median_ns = statistics.median(samples[name])
            result[name] = {
                'median_ms': median_ns / 1_000_000,
                'maximum_ms': max(samples[name]) / 1_000_000,
                'samples_ms': [value / 1_000_000 for value in samples[name]],
                'overhead_vs_direct_percent': (median_ns / direct_median - 1) * 100,
                'result_sha256': next(iter(hashes[name])),
            }
        report['results'][str(count)] = {'records': count, 'variants': result,
                                         'order': orders,
                                         'all_result_digests_equal': True}
        connection.close()

    encoded = json.dumps(report, indent=2) + '\n'
    if args.output:
        from pathlib import Path
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(encoded, encoding='utf-8')
    print(encoded, end='')


if __name__ == '__main__':
    main()
