"""Bounded feasibility pilot for group-disjoint future query sampling; no evaluation."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict, deque
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import platform
import sys
from time import perf_counter

import numpy as np

from .ml_candidate_policy import product_key
from .ml_groups import NEAR_DUPLICATE_RADIUS
from .ml_large_crowding import peak_memory
from .ml_review_independence import load_sample
from .ml_split import _digest, load_export
from .ml_test_sample import _scores


def signature_matrix(vectors, *, chunk=2048):
    x = np.asarray(vectors, dtype=np.float32)
    if x.ndim != 2 or x.shape[1] != 684 or not np.isfinite(x).all():
        raise ValueError('Invalid feature matrix')
    result = np.empty((len(x), 361), dtype=np.float64)
    for offset in range(0, len(x), chunk):
        part = x[offset:offset+chunk].astype(np.float64).reshape(-1, 36, 19)
        result[offset:offset+chunk] = np.abs(np.fft.rfft(part, axis=1, norm='ortho')).reshape(len(part), -1)
    return result


def connected_component(start, vectors, signatures, norms, references, token_lists, token_map,
                        *, radius=NEAR_DUPLICATE_RADIUS, max_nodes=500):
    """Follow identity/product and verified rotation-near links; fail closed if bounded out."""
    queue = deque([int(start)]); seen = {int(start)}
    while queue:
        i = queue.popleft()
        if references[i]:
            return 'reference', seen
        for token in token_lists[i]:
            for j in token_map[token]:
                if j not in seen:
                    seen.add(j); queue.append(j)
                    if references[j]:
                        return 'reference', seen
                    if len(seen) > max_nodes:
                        return 'unresolved', seen
        # Parseval: distance between FFT magnitudes is a lower bound for all
        # cyclic shifts. Extra squared-distance slack avoids excluding close
        # pairs due to cancellation in the dot-product identity.
        lower_sq = norms + norms[i] - 2 * (signatures @ signatures[i])
        nearby = np.flatnonzero(lower_sq <= radius*radius + 1e-10)
        pending = [int(j) for j in nearby if int(j) not in seen]
        for offset in range(0, len(pending), 1024):
            part = pending[offset:offset+1024]
            if not part:
                continue
            rmse, _ = _scores(vectors[i], [(j, '', vectors[j], None, None) for j in part])
            for j, distance in zip(part, rmse):
                if distance <= radius:
                    seen.add(j); queue.append(j)
                    if references[j]:
                        return 'reference', seen
                    if len(seen) > max_nodes:
                        return 'unresolved', seen
    return 'isolated', seen


def tokens(row, products=()):
    result = [('id', str(row['file_id'])), ('sha256', str(row['sha256']).strip()),
              ('digest', str(row['feature_digest']).strip())]
    key = product_key(row)
    if key is not None:
        result.append(('product', *key))
    result.extend(('product', *key) for key in products)
    return tuple(set(result))


def run(large_export, index_dir, source, pilot_snapshot, pilot_pairs, holdout_snapshot, holdout_pairs,
        output, *, count=10, max_candidates=100, max_nodes=500, seed='isolation-feasibility-20261209-v1',
        exclude_report=None):
    if output.exists():
        raise FileExistsError(output)
    if not 1 <= count <= max_candidates <= 1000 or not 1 <= max_nodes <= 5000 or not seed:
        raise ValueError('Invalid feasibility bounds')
    started = perf_counter()
    large_rows, large_vectors = load_export(large_export, max_shapes=150000)
    small_rows, small_vectors = load_export(source)
    previous = json.loads((index_dir/'report.json').read_text(encoding='utf-8'))
    if (len(large_rows) < 100000 or previous.get('index_size') != 100000 or
            previous.get('source_export_sha256') != _digest(large_export/'manifest.json') or
            previous.get('index_sha256') != _digest(index_dir/'index.npz')):
        raise ValueError('Large index provenance mismatch')
    indexed = np.linspace(0, len(large_rows)-1, 100000, dtype=int)
    with np.load(index_dir/'index.npz', allow_pickle=False) as index:
        if not np.array_equal(index['file_ids'], [large_rows[i]['file_id'] for i in indexed]):
            raise ValueError('Large index ID mismatch')
    review_rows, review_vectors, review_keys = [], [], []
    for snapshot_path, pairs_path in ((pilot_snapshot, pilot_pairs), (holdout_snapshot, holdout_pairs)):
        snapshot, records, keys = load_sample(snapshot_path, pairs_path)
        if snapshot.get('feature_version') != json.loads((source/'manifest.json').read_text(encoding='utf-8'))['feature_version']:
            raise ValueError('Reviewed snapshot feature version mismatch')
        for file_id, row in sorted(records.items()):
            review_rows.append({'file_id': file_id, 'sha256': row['sha256'], 'feature_digest': row['feature_digest']})
            review_vectors.append(row['feature_vector']); review_keys.append(keys.get(file_id, set()))
    vectors = np.concatenate((large_vectors, small_vectors, np.asarray(review_vectors, dtype=np.float32)))
    del large_vectors, small_vectors
    all_rows = large_rows + small_rows + review_rows
    references = np.ones(len(all_rows), dtype=bool)
    references[:len(large_rows)] = False; references[indexed] = True
    excluded_pilot_ids = set()
    exclusion_paths = ([] if exclude_report is None else
                       list(exclude_report) if isinstance(exclude_report, (tuple, list)) else [exclude_report])
    for exclusion_path in exclusion_paths:
        old_report = json.loads(exclusion_path.read_text(encoding='utf-8'))
        if (old_report.get('scope') != 'bounded feasibility pilot only; no model evaluation and no frozen test sample' or
                old_report.get('large_export_sha256') != _digest(large_export/'manifest.json') or
                old_report.get('small_export_sha256') != _digest(source/'manifest.json') or
                old_report.get('index_sha256') != _digest(index_dir/'index.npz') or
                old_report.get('review_source_sha256') != {
                    p.name: _digest(p) for p in (pilot_snapshot, pilot_pairs, holdout_snapshot, holdout_pairs)}):
            raise ValueError('Pilot exclusion report does not match sources')
        excluded_pilot_ids.update(int(row['file_id']) for row in old_report['candidates'])
    if exclusion_paths:
        found = {int(r['file_id']) for r in large_rows if int(r['file_id']) in excluded_pilot_ids}
        if found != excluded_pilot_ids:
            raise ValueError('Pilot exclusion IDs missing from source')
        for i, row in enumerate(large_rows):
            if int(row['file_id']) in excluded_pilot_ids:
                references[i] = True
    token_lists = [tokens(row) for row in large_rows+small_rows]
    token_lists.extend(tokens(row, products=keys) for row, keys in zip(review_rows, review_keys))
    token_map = defaultdict(list)
    for i, values in enumerate(token_lists):
        for value in values:
            token_map[value].append(i)
    signatures = signature_matrix(vectors)
    norms = np.einsum('ij,ij->i', signatures, signatures)
    if not np.isfinite(norms).all() or np.max(norms) > 1.0001:
        raise ValueError('Unexpected feature norm; cannot bound numerical prefilter')
    candidates = [i for i in range(len(large_rows)) if not references[i] and product_key(large_rows[i]) is not None]
    candidates.sort(key=lambda i: (sha256(f"{seed}:{large_rows[i]['file_id']}".encode('utf-8')).hexdigest(),
                                   int(large_rows[i]['file_id'])))
    counts = Counter(); accepted, covered, per_candidate = [], set(), []
    for i in candidates[:max_candidates]:
        if i in covered:
            counts['already_accepted_group'] += 1
            per_candidate.append({'file_id': int(large_rows[i]['file_id']),
                                  'status': 'already_accepted_group', 'visited_nodes': 0})
            continue
        status, component = connected_component(i, vectors, signatures, norms, references, token_lists, token_map,
                                                max_nodes=max_nodes)
        counts[status] += 1
        per_candidate.append({'file_id': int(large_rows[i]['file_id']), 'status': status, 'visited_nodes': len(component)})
        if status == 'isolated':
            accepted.append(int(large_rows[i]['file_id'])); covered.update(component)
            if len(accepted) == count:
                break
    output.mkdir(parents=True)
    report = {'scope': 'bounded feasibility pilot only; no model evaluation and no frozen test sample',
              'seed': seed, 'requested': count, 'max_candidates': max_candidates, 'max_nodes_per_group': max_nodes,
              'radius': NEAR_DUPLICATE_RADIUS, 'large_export_shapes': len(large_rows),
              'reference_nodes': int(references.sum()), 'candidate_records_with_product_key': len(candidates),
              'counts': dict(counts), 'accepted_count': len(accepted), 'accepted_ids': accepted,
              'excluded_pilot_records': len(excluded_pilot_ids),
              'exclude_report_sha256': _digest(exclusion_paths[0]) if len(exclusion_paths) == 1 else None,
              'exclude_reports_sha256': [_digest(p) for p in exclusion_paths],
              'candidates': per_candidate, 'large_export_sha256': _digest(large_export/'manifest.json'),
              'small_export_sha256': _digest(source/'manifest.json'), 'index_sha256': _digest(index_dir/'index.npz'),
              'review_source_sha256': {_p.name: _digest(_p) for _p in (pilot_snapshot, pilot_pairs, holdout_snapshot, holdout_pairs)},
              'code_sha256': _digest(Path(__file__)), 'python': sys.version.split()[0], 'numpy': np.__version__,
              'platform': platform.platform(), 'timestamp_utc': datetime.now(timezone.utc).isoformat(),
              'elapsed_seconds': perf_counter()-started, 'peak_working_set_bytes_windows': peak_memory(),
              'limitations': 'known metadata and fixed radius only; unknown aliases and near-duplicates beyond radius remain possible; same overall source population'}
    with (output/'report.json').open('x', encoding='utf-8') as handle: json.dump(report, handle, indent=2, allow_nan=False)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('large-export','index-dir','source','pilot-snapshot','pilot-pairs','holdout-snapshot','holdout-pairs','output'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--count', type=int, default=10)
    parser.add_argument('--max-candidates', type=int, default=100)
    parser.add_argument('--seed', default='isolation-feasibility-20261209-v1')
    parser.add_argument('--exclude-report', type=Path, nargs='+')
    args = parser.parse_args()
    report = run(args.large_export, args.index_dir, args.source, args.pilot_snapshot, args.pilot_pairs,
                 args.holdout_snapshot, args.holdout_pairs, args.output, count=args.count, max_candidates=args.max_candidates,
                 seed=args.seed, exclude_report=args.exclude_report)
    print(json.dumps({key: report[key] for key in ('accepted_count','counts','elapsed_seconds','peak_working_set_bytes_windows')}))


if __name__ == '__main__':
    main()
