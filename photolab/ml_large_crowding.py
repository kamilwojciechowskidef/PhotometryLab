"""Exploratory large-index validation of crowding policies on fixed queries."""
from __future__ import annotations

import argparse
import csv
import ctypes
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import sys
from time import perf_counter

import numpy as np
import sklearn

from .ml_candidate_policy import eligible_candidates
from .ml_fourier_pca import fourier_magnitude
from .ml_split import _digest, load_export
from .ml_test_sample import _scores
from .ml_validation_comparison import load_inputs


def diversify(order, vectors, *, scan=2000, representatives=100, radius=1e-3):
    """Greedy rotation-near families of the first scan candidates, not global clusters."""
    positions = np.asarray(order[:scan], dtype=int)
    x = np.asarray(vectors[positions], dtype=np.float64).reshape(-1, 36, 19)
    signatures = np.abs(np.fft.rfft(x, axis=1, norm='ortho')).reshape(len(x), -1)
    reps, members = [], []
    for i, position in enumerate(positions):
        assigned = False
        if reps:
            delta = signatures[reps] - signatures[i]
            near = np.flatnonzero(np.linalg.norm(delta, axis=1) <= radius + 1e-9)
            if len(near):
                rows = [(0, '', x[reps[j]].reshape(-1), None, None) for j in near]
                rmse, _ = _scores(x[i].reshape(-1), rows)
                assigned = bool(np.any(rmse <= radius))
        if assigned:
            members.append(int(position))
        elif len(reps) < representatives:
            reps.append(i)
            members.append(int(position))
    return [int(positions[i]) for i in reps], members


def peak_memory():
    if sys.platform != 'win32':
        return None
    class Counters(ctypes.Structure):
        _fields_ = [('cb', ctypes.c_ulong), ('faults', ctypes.c_ulong),
                    ('peak_working_set', ctypes.c_size_t), ('working_set', ctypes.c_size_t),
                    ('quota_peak_paged', ctypes.c_size_t), ('quota_paged', ctypes.c_size_t),
                    ('quota_peak_nonpaged', ctypes.c_size_t), ('quota_nonpaged', ctypes.c_size_t),
                    ('pagefile', ctypes.c_size_t), ('peak_pagefile', ctypes.c_size_t)]
    values = Counters(); values.cb = ctypes.sizeof(values)
    ctypes.windll.kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    ctypes.windll.psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(Counters), ctypes.c_ulong]
    process = ctypes.windll.kernel32.GetCurrentProcess()
    return int(values.peak_working_set) if ctypes.windll.psapi.GetProcessMemoryInfo(process, ctypes.byref(values), values.cb) else None


def read_query_file(path, split):
    sample = json.loads(path.read_text(encoding='utf-8'))
    ids = sample['query_ids']
    if (sample.get('schema_version') != 1 or sample.get('count') != len(ids) or
            sample.get('split_manifest_sha256') != _digest(split/'manifest.json') or
            sample.get('query_ids_sha256') != sha256('\n'.join(map(str, ids)).encode('ascii')).hexdigest()):
        raise ValueError('Invalid query sample or split checksum')
    return ids


def run(source, split, artifact, fourier, large_export, index_dir, output, query_ids, query_file=None):
    if output.exists():
        raise FileExistsError(output)
    if not query_ids or len(query_ids) != len(set(query_ids)):
        raise ValueError('Query IDs must be nonempty and distinct')
    started = perf_counter()
    old_rows, base, model = load_inputs(source, split, artifact, fourier)
    validation_ids = set(map(int, base['validation_ids']))
    if not set(query_ids) <= validation_ids:
        raise ValueError('All requested queries must belong to validation')
    large_rows, large_vectors = load_export(large_export, max_shapes=150000)
    previous = json.loads((index_dir/'report.json').read_text(encoding='utf-8'))
    if (previous['index_size'] != 100000 or previous['source_export_sha256'] != _digest(large_export/'manifest.json')
            or previous['source_model_sha256'] != _digest(fourier/'pca-32.npz')
            or previous['index_sha256'] != _digest(index_dir/'index.npz')):
        raise ValueError('Large index provenance mismatch')
    positions = np.linspace(0, len(large_rows)-1, 100000, dtype=int)
    rows = [large_rows[i] for i in positions]
    vectors = large_vectors[positions]
    del large_vectors, large_rows
    ids = np.asarray([r['file_id'] for r in rows])
    with np.load(index_dir/'index.npz', allow_pickle=False) as data:
        if not np.array_equal(data['file_ids'], ids):
            raise ValueError('Large index ID order differs from export')
        embedding = data['embedding']
    if embedding.shape != (100000, 32) or not np.isfinite(embedding).all():
        raise ValueError('Invalid large index embedding')
    by_id = {int(row['file_id']): row for row in old_rows}
    base_positions = {int(value): i for i, value in enumerate(base['file_ids'])}
    results = []
    for qid in query_ids:
        query = base_positions[qid]; query_vector = base['vectors'][query]
        query_row = by_id[qid]
        t = perf_counter()
        eligible, eligibility = eligible_candidates([query_row] + rows, 0); eligible = eligible[1:]
        filter_seconds = perf_counter()-t
        t = perf_counter()
        transformed = (fourier_magnitude(query_vector)-model['mean']) @ model['components'].T
        distances = np.linalg.norm(embedding - transformed, axis=1)
        order = np.lexsort((ids, distances)); order = order[eligible[order]]
        lookup_seconds = perf_counter()-t
        t = perf_counter()
        rmse = np.empty(len(ids)); cosine = np.empty(len(ids))
        for offset in range(0, len(ids), 2048):
            end = min(offset+2048, len(ids))
            part = [(int(ids[i]), rows[i]['feature_digest'], vectors[i], None, None) for i in range(offset, end)]
            rmse[offset:end], cosine[offset:end] = _scores(query_vector, part)
        rmse[~eligible] = np.inf
        exact = set(np.lexsort((ids, -cosine, rmse))[:10].tolist())
        exact_seconds = perf_counter()-t
        spread = float((distances[order[99]] - distances[order[0]]) / max(float(distances[order[99]]), 1e-12))
        t = perf_counter()
        reps, expanded = diversify(order, vectors)
        diversify_seconds = perf_counter()-t
        policies = {'fixed_100': order[:100], 'fixed_400': order[:400], 'fixed_2000': order[:2000],
                    'adaptive_100_400': order[:400 if spread < .1 else 100],
                    'diverse_100_representatives': reps, 'families_expanded_within_2000': expanded}
        for name, candidates in policies.items():
            t = perf_counter()
            candidates = np.asarray(candidates, dtype=int)
            part = [(int(ids[i]), rows[i]['feature_digest'], vectors[i], None, None) for i in candidates]
            part_rmse, part_cosine = _scores(query_vector, part)
            ranking = np.lexsort((ids[candidates], -part_cosine, part_rmse))[:10]
            final = set(map(int, candidates[ranking]))
            results.append({'query_file_id': qid, 'method': name, 'candidate_count': len(candidates),
                            'candidate_recall_at_10': len(exact.intersection(candidates))/10,
                            'reranked_recall_at_10': len(exact.intersection(final))/10,
                            'filter_seconds': filter_seconds, 'lookup_seconds': lookup_seconds,
                            'diversify_seconds': diversify_seconds if name.startswith(('diverse', 'families')) else 0.,
                            'exact_seconds': exact_seconds, 'rerank_seconds': perf_counter()-t,
                            'relative_spread_first_100': spread,
                            'query_missing_product_metadata': eligibility['query_missing_product_metadata']})
    output.mkdir(parents=True)
    with (output/'per_query.csv').open('x', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=results[0].keys()); writer.writeheader(); writer.writerows(results)
    report = {'scope': 'selected validation queries; 100k historical real export; exploratory, not representative',
              'query_ids': query_ids, 'query_file_sha256': _digest(query_file) if query_file else None,
              'candidate_corpus_size': len(ids),
              'reference': 'exact shape-level weighted RMSE, 36 rotations, consistent exclusion',
              'adaptive_rule': 'pool 400 if (d100-d1)/max(d100,1e-12) < 0.1, otherwise 100',
              'diversity': 'greedy rotation-aligned radius 0.001 from first 2000 eligible candidates; first 100 representatives; expansion limited to those 2000',
              'timing_scope': 'local RAM after inputs loaded; exact baseline scans corpus; no PostgreSQL or feature extraction',
              'source_manifest_sha256': _digest(source/'manifest.json'), 'split_manifest_sha256': _digest(split/'manifest.json'),
              'large_export_manifest_sha256': _digest(large_export/'manifest.json'), 'large_index_sha256': _digest(index_dir/'index.npz'),
              'fourier_model_sha256': _digest(fourier/'pca-32.npz'),
              'code_sha256': {name: _digest(Path(__file__).parent/name) for name in ('ml_large_crowding.py', 'ml_test_sample.py', 'ml_validation_comparison.py', 'ml_candidate_policy.py')},
              'per_query_sha256': _digest(output/'per_query.csv'), 'python': sys.version.split()[0], 'numpy': np.__version__,
              'sklearn': sklearn.__version__, 'platform': platform.platform(), 'logical_cpus': os.cpu_count(),
              'timestamp_utc': datetime.now(timezone.utc).isoformat(), 'elapsed_seconds': perf_counter()-started,
              'peak_working_set_bytes_windows': peak_memory()}
    with (output/'report.json').open('x', encoding='utf-8') as handle: json.dump(report, handle, indent=2, allow_nan=False)
    return report, results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source','split','artifact','fourier','large-export','index-dir','output'):
        parser.add_argument('--'+name, type=Path, required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--query-ids', type=int, nargs='+')
    group.add_argument('--query-file', type=Path)
    args = parser.parse_args()
    query_ids = read_query_file(args.query_file, args.split) if args.query_file else args.query_ids
    report, results = run(args.source, args.split, args.artifact, args.fourier,
                          args.large_export, args.index_dir, args.output, query_ids, args.query_file)
    print(json.dumps({'elapsed_seconds': report['elapsed_seconds'], 'peak_working_set_bytes_windows': report['peak_working_set_bytes_windows'], 'result_rows': len(results)}, indent=2))


if __name__ == '__main__':
    main()
