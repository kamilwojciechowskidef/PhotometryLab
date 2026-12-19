"""Measure Fourier selection on temporary synthetic data, without PostgreSQL."""
from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
import json
import math
import platform
from pathlib import Path
import sqlite3
import statistics
import sys
import tempfile
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np


def _peak_working_set_bytes():
    if sys.platform == 'win32':
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [('cb', wintypes.DWORD), ('PageFaultCount', wintypes.DWORD),
                        ('PeakWorkingSetSize', ctypes.c_size_t), ('WorkingSetSize', ctypes.c_size_t),
                        ('QuotaPeakPagedPoolUsage', ctypes.c_size_t), ('QuotaPagedPoolUsage', ctypes.c_size_t),
                        ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t), ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
                        ('PagefileUsage', ctypes.c_size_t), ('PeakPagefileUsage', ctypes.c_size_t)]

        values = Counters(); values.cb = ctypes.sizeof(values)
        kernel = ctypes.WinDLL('kernel32'); psapi = ctypes.WinDLL('psapi')
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(Counters), wintypes.DWORD]
        if not psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(values), values.cb):
            return None
        return int(values.PeakWorkingSetSize)
    try:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return int(peak if sys.platform == 'darwin' else peak * 1024)
    except (ImportError, OSError, ValueError):
        return None


def _percentile(values, q):
    return sorted(values)[max(0, math.ceil(len(values) * q) - 1)]


def _index(root, rng, search):
    count = 441_413
    model = root / 'pca-32.npz'
    np.savez(model, mean=np.zeros(361, np.float32), components=np.eye(361, dtype=np.float32)[:32])
    database = root / 'catalogue.sqlite3'
    with closing(sqlite3.connect(database)) as db:
        db.execute('CREATE TABLE records (file_id INTEGER PRIMARY KEY, digest TEXT NOT NULL UNIQUE, '
                   'sha256 TEXT NOT NULL UNIQUE, manufacturer TEXT, catalogue_number TEXT)')
        db.executemany('INSERT INTO records VALUES (?,?,?,?,?)', (
            (i, f'{i:064x}', f'{i+77:064x}', ' Maker ', ' A ' if i % 7 == 0 else f'model{i}')
            for i in range(1, count + 1)))
        db.commit()

    chunks = []
    for n, ids in enumerate(np.array_split(np.arange(1, count + 1, dtype=np.int64), 285)):
        embedding = root / f'embedding-{n:06d}.npy'
        id_path = root / f'ids-{n:06d}.npy'
        np.save(id_path, ids)
        np.save(embedding, rng.random((len(ids), 32), dtype=np.float32))
        chunks.append(dict(embedding_file=embedding.name, ids_file=id_path.name, rows=len(ids),
                           embedding_sha256=search._digest(embedding), ids_sha256=search._digest(id_path)))
    manifest = dict(schema_version=1, feature_version=search.FEATURE_VERSION,
                    representation_version=search.REPRESENTATION_VERSION, candidate_pool=2000,
                    model_sha256=search._digest(model), catalogue_sqlite_sha256=search._digest(database),
                    shapes=count, chunks=chunks)
    (root / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
    return manifest['model_sha256']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--checkout', type=Path, default=Path(__file__).resolve().parents[1],
                        help='Trusted local checkout to measure')
    args = parser.parse_args()
    sys.path.insert(0, str(args.checkout.resolve()))
    import photolab.ml_catalogue_search as search

    rng = np.random.default_rng(42)
    times = []
    digest = hashlib.sha256()
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        model_sha = _index(root, rng, search)
        # Only the synthetic fixture in this fresh directory uses a dummy projection.
        with patch.object(search, 'FROZEN_MODEL_SHA256', model_sha):
            for i in range(8):
                feature = SimpleNamespace(vector=rng.random(684, dtype=np.float32), digest=f'{i+1:064x}')
                start = perf_counter()
                ids, metadata, _ = search.select_candidates(
                    root, root, feature, reference_sha256=f'{i+80:064x}', reference_product=('maker', 'a'))
                times.append(perf_counter() - start)
                if len(ids) != 2000 or len(metadata) != 2000 or set(ids) != set(metadata):
                    raise ValueError('Incomplete synthetic pool')
                digest.update(json.dumps([ids, metadata], sort_keys=True).encode())
    warm = times[1:]
    print(json.dumps(dict(checkout=str(args.checkout.resolve()), python=platform.python_version(),
                          platform=platform.platform(), numpy=np.__version__, sqlite=sqlite3.sqlite_version,
                          seed=42, repetitions=len(warm), first_seconds=times[0], warm_seconds=warm,
                          warm_median_seconds=statistics.median(warm), warm_p95_seconds=_percentile(warm, .95),
                          warm_max_seconds=max(warm), peak_working_set_bytes=_peak_working_set_bytes(),
                          pool_and_metadata_sha256=digest.hexdigest()), indent=2))


if __name__ == '__main__':
    main()
