"""Read-only pilot for exact float64 C-gamma matrices stored in NumPy mmap files."""
from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
import time
from pathlib import Path

import numpy as np
import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from photolab.analysis import shape_matrix
from photolab.database import database_url, load_stored_photometries
from photolab.features import build_feature
from photolab.storage import photometry_to_data


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def _timed(function):
    started = time.perf_counter()
    value = function()
    return value, time.perf_counter() - started


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--env-file', type=Path, default=Path('.env'))
    parser.add_argument('--search-results', type=Path, nargs=2, required=True,
                        help='Two existing Fourier/LSH benchmark result files with candidate pools.')
    parser.add_argument('--output', type=Path, required=True,
                        help='New, empty pilot directory; existing paths are rejected.')
    parser.add_argument('--per-set', type=int, default=128)
    args = parser.parse_args(argv)
    if args.per_set < 1:
        parser.error('--per-set must be positive')
    output = args.output.resolve()
    if output.exists():
        raise FileExistsError(f'Pilot output already exists: {output}')

    connect = psycopg.connect
    def connect_read_only(*values, **kwargs):
        options = kwargs.get('options', '')
        kwargs['options'] = (options + ' -c default_transaction_read_only=on').strip()
        return connect(*values, **kwargs)
    psycopg.connect = connect_read_only

    pools = []
    for path in args.search_results:
        result = json.loads(path.read_text(encoding='utf-8'))
        if not result.get('queries') or not result['queries'][0].get('candidate_pool'):
            raise ValueError(f'No saved candidate pool in {path}')
        pools.append(list(dict.fromkeys(map(int, result['queries'][0]['candidate_pool'])))[:args.per_set])
    if pools[0] == pools[1]:
        raise ValueError('The selected candidate sets are identical.')
    ids = sorted(set(pools[0]) | set(pools[1]))
    url = database_url(args.env_file)
    by_id = {}
    load_seconds = 0.0
    for start in range(0, len(ids), 250):
        batch, elapsed = _timed(lambda: load_stored_photometries(url, ids[start:start + 250]))
        load_seconds += elapsed
        by_id.update(batch)
    if set(by_id) != set(ids):
        raise ValueError('The current database does not contain every selected candidate.')

    output.mkdir(parents=True)
    matrix_path, ids_path = output / 'shape-matrices-f64.npy', output / 'file-ids-i64.npy'
    matrices = np.lib.format.open_memmap(matrix_path, mode='w+', dtype=np.float64,
                                         shape=(len(ids), 36, 19))
    feature_digests = {}
    live_matrix_digests = {}
    photometry_digests = {}
    matrix_seconds = 0.0
    for position, file_id in enumerate(ids):
        item = by_id[file_id]
        matrix, elapsed = _timed(lambda: shape_matrix(item))
        matrix_seconds += elapsed
        matrices[position] = matrix
        feature = build_feature(item, sampled_shape=matrix)
        direct_feature = build_feature(item)
        if (feature.digest != direct_feature.digest or
                not np.array_equal(feature.vector, direct_feature.vector)):
            raise ValueError(f'Feature digest mismatch for current photometry ID {file_id}.')
        feature_digests[str(file_id)] = feature.digest
        encoded_photometry = json.dumps(photometry_to_data(item), sort_keys=True,
                                        ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        photometry_digests[str(file_id)] = hashlib.sha256(encoded_photometry).hexdigest()
        live_matrix_digests[str(file_id)] = hashlib.sha256(
            np.ascontiguousarray(matrix, dtype='<f8').tobytes()).hexdigest()
    matrices.flush()
    del matrices
    np.save(ids_path, np.asarray(ids, dtype=np.int64), allow_pickle=False)
    manifest = {
        'format': 'photolab-shape-matrix-mmap-pilot-v1',
        'dtype': 'float64', 'shape_per_item': [36, 19],
        'orientation': 'C planes by gamma angles; C_GRID then GAMMA_GRID',
        'ids_count': len(ids), 'candidate_set_sizes': list(map(len, pools)),
        'candidate_set_overlap': len(set(pools[0]) & set(pools[1])),
        'photometry_digests_sha256': photometry_digests,
        'feature_digests': feature_digests,
        'matrix_digests_sha256': live_matrix_digests,
        'files': {path.name: {'bytes': path.stat().st_size, 'sha256': _sha256(path)}
                  for path in (matrix_path, ids_path)},
        'database_load_seconds': load_seconds,
        'matrix_build_seconds': matrix_seconds,
    }
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')

    id_position = {file_id: position for position, file_id in enumerate(ids)}
    mapped_ids = np.load(ids_path, mmap_mode='r', allow_pickle=False)
    mapped_matrices = np.load(matrix_path, mmap_mode='r', allow_pickle=False)
    timings = {}
    for name, pool in zip(('set_a', 'set_b'), pools):
        positions = np.asarray([id_position[file_id] for file_id in pool], dtype=np.int64)
        first, cold_seconds = _timed(lambda: np.take(mapped_matrices, positions, axis=0))
        warm_runs = [_timed(lambda: np.take(mapped_matrices, positions, axis=0))[1]
                     for _ in range(7)]
        exact = all(np.array_equal(first[i], shape_matrix(by_id[file_id]))
                    for i, file_id in enumerate(pool))
        digests_exact = all(
            hashlib.sha256(np.ascontiguousarray(first[i], dtype='<f8').tobytes()).hexdigest()
            == live_matrix_digests[str(file_id)] for i, file_id in enumerate(pool))
        if not exact or not digests_exact:
            raise ValueError(f'Mmap matrices differ from live photometry for {name}.')
        timings[name] = {'first_mmap_access_seconds': cold_seconds,
                         'warm_median_seconds': statistics.median(warm_runs),
                         'warm_max_seconds': max(warm_runs),
                         'matrix_bytes_read': len(pool) * 36 * 19 * 8,
                         'matrix_and_feature_digest_matches': True}
    report = {'manifest': manifest, 'access': timings,
              'note': 'First mmap access does not flush the operating-system page cache; cold here means first mapping in this process.'}
    (output / 'benchmark.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: value for key, value in report.items() if key != 'manifest'}, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
