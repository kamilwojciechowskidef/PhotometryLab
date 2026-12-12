"""Build blinded expert-review pairs from classic, ML, LSH and control pools."""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import platform
import sys
from time import perf_counter

import numpy as np

from .features import feature_buckets, feature_bucket_matrix
from .ml_candidate_policy import eligible_candidates, product_key
from .ml_fourier_pca import fourier_magnitude
from .ml_independence_screen import connected_component, signature_matrix, tokens
from .ml_large_crowding import peak_memory
from .ml_review_independence import load_sample
from .ml_split import _digest, load_export
from .ml_test_sample import _scores
from .ml_validation_comparison import load_inputs


def choose_orders(exact_order, fourier_order, lsh_order, add):
    """Interleave method results then add four spread controls via a group-aware callback."""
    accepted = 0
    orders = (('classic', exact_order[:2000]), ('fourier', fourier_order), ('lsh', lsh_order))
    for rank in range(2000):
        for name, order in orders:
            if rank < len(order) and add(order[rank], name): accepted += 1
            if accepted == 6: break
        if accepted == 6: break
    if accepted != 6: raise ValueError('Insufficient group-distinct method candidates')
    for quantile in (.10, .35, .65, .90):
        start = int(quantile*(len(exact_order)-1))
        for offset in range(len(exact_order)):
            if add(exact_order[(start+offset) % len(exact_order)], f'control_{quantile}'):
                break
        else: raise ValueError('Insufficient group-distinct control candidates')


def build_graph(large_rows, large_vectors, small_rows, small_vectors, review_sets, excluded_ids):
    review_rows, review_vectors, review_keys = [], [], []
    for snapshot, pairs in review_sets:
        _, records, keys = load_sample(snapshot, pairs)
        for file_id, row in sorted(records.items()):
            review_rows.append({'file_id': file_id, 'sha256': row['sha256'], 'feature_digest': row['feature_digest']})
            review_vectors.append(row['feature_vector']); review_keys.append(keys.get(file_id, set()))
    vectors = np.concatenate((large_vectors, small_vectors, np.asarray(review_vectors, dtype=np.float32)))
    refs = np.zeros(len(vectors), dtype=bool); refs[len(large_rows):] = True
    found = set()
    for i, row in enumerate(large_rows):
        if int(row['file_id']) in excluded_ids:
            refs[i] = True; found.add(int(row['file_id']))
    if found != set(excluded_ids):
        raise ValueError('Prior screened or expert query IDs missing from large export')
    token_lists = [tokens(row) for row in large_rows+small_rows]
    token_lists.extend(tokens(row, products=keys) for row, keys in zip(review_rows, review_keys))
    token_map = defaultdict(list)
    for i, values in enumerate(token_lists):
        for value in values: token_map[value].append(i)
    signatures = signature_matrix(vectors)
    norms = np.einsum('ij,ij->i', signatures, signatures)
    if not np.isfinite(norms).all() or np.max(norms) > 1.0001:
        raise ValueError('Unexpected feature norm')
    return vectors, signatures, norms, refs, token_lists, token_map


def run(source, split, artifact, fourier, large_export, index_dir, expert_screen, expert_audit,
        prior_reports, pilot_snapshot, pilot_pairs, holdout_snapshot, holdout_pairs, output, *, query_limit=50):
    if output.exists(): raise FileExistsError(output)
    screened = json.loads(expert_screen.read_text(encoding='utf-8'))
    audit = json.loads(expert_audit.read_text(encoding='utf-8')); queries = screened['accepted_ids']
    if (not 1 <= query_limit <= 50 or screened.get('accepted_count') != 50 or len(queries) != 50 or len(set(queries)) != 50 or
            screened.get('large_export_sha256') != _digest(large_export/'manifest.json') or
            screened.get('small_export_sha256') != _digest(source/'manifest.json') or
            screened.get('index_sha256') != _digest(index_dir/'index.npz') or
            audit.get('candidate_report_sha256') != _digest(expert_screen) or audit.get('counts') != {'ok': 50} or
            {int(r['file_id']) for r in audit['records']} != set(queries) or
            any(r['status'] != 'ok' or not all(r['checks'].values()) for r in audit['records'])):
        raise ValueError('Expert query screen or audit mismatch')
    expected_review_hashes = {p.name: _digest(p) for p in (pilot_snapshot, pilot_pairs, holdout_snapshot, holdout_pairs)}
    if screened.get('review_source_sha256') != expected_review_hashes:
        raise ValueError('Reviewed sample inputs changed')
    if sorted(screened.get('exclude_reports_sha256', [])) != sorted(_digest(p) for p in prior_reports):
        raise ValueError('Prior screened-query exclusions do not match')
    started = perf_counter()
    small_rows, _, model = load_inputs(source, split, artifact, fourier)
    _, small_vectors = load_export(source)
    large_rows, large_vectors = load_export(large_export, max_shapes=150000)
    index_report = json.loads((index_dir/'report.json').read_text(encoding='utf-8'))
    if (len(large_rows) < 100000 or index_report.get('source_export_sha256') != _digest(large_export/'manifest.json') or
            index_report.get('index_sha256') != _digest(index_dir/'index.npz') or
            index_report.get('source_model_sha256') != _digest(fourier/'pca-32.npz')):
        raise ValueError('Index provenance mismatch')
    selected = np.linspace(0, len(large_rows)-1, 100000, dtype=int)
    rows = [large_rows[i] for i in selected]; vectors = large_vectors[selected]
    ids = np.asarray([r['file_id'] for r in rows])
    with np.load(index_dir/'index.npz', allow_pickle=False) as data:
        if not np.array_equal(data['file_ids'], ids): raise ValueError('Index order mismatch')
        embedding = data['embedding']
    if set(queries) & set(map(int, ids)): raise ValueError('Expert query appears in candidate corpus')
    by_id = {int(r['file_id']): i for i, r in enumerate(large_rows)}
    excluded_ids = set(queries)
    for path in prior_reports:
        previous = json.loads(path.read_text(encoding='utf-8'))
        excluded_ids.update(int(r['file_id']) for r in previous['candidates'])
    graph = build_graph(large_rows, large_vectors, small_rows, small_vectors,
                        ((pilot_snapshot, pilot_pairs), (holdout_snapshot, holdout_pairs)), excluded_ids)
    buckets = feature_bucket_matrix(vectors)
    cache = {}; pairs = []; selections = []; query_rows = []
    for qid in queries[:query_limit]:
        qidx = by_id[qid]; query = large_vectors[qidx]; qrow = large_rows[qidx]
        eligible, _ = eligible_candidates([qrow]+rows, 0); eligible = eligible[1:]
        scores = np.empty(len(ids)); cosines = np.empty(len(ids))
        for offset in range(0, len(ids), 2048):
            end = min(offset+2048, len(ids))
            part = [(int(ids[i]), rows[i]['feature_digest'], vectors[i], None, None) for i in range(offset,end)]
            scores[offset:end], cosines[offset:end] = _scores(query, part)
        scores[~eligible] = np.inf
        exact_order = np.lexsort((ids, -cosines, scores)); exact_order = exact_order[eligible[exact_order]]
        qembedding = (fourier_magnitude(query)-model['mean']) @ model['components'].T
        distances = np.linalg.norm(embedding-qembedding, axis=1)
        f_order = np.lexsort((ids, distances)); f_order = f_order[eligible[f_order]][:2000]
        f_order = f_order[np.lexsort((ids[f_order], -cosines[f_order], scores[f_order]))]
        match = np.count_nonzero(buckets == np.asarray(feature_buckets(query)), axis=1)
        l_order = np.lexsort((ids, -match)); l_order = l_order[(match[l_order] > 0) & eligible[l_order]][:2000]
        l_order = l_order[np.lexsort((ids[l_order], -cosines[l_order], scores[l_order]))]
        chosen_groups = set(); chosen = []

        def add(position, source_name):
            i = int(position); graph_pos = int(selected[i])
            if product_key(rows[i]) is None: return False
            if graph_pos not in cache:
                status, component = connected_component(graph_pos, *graph)
                key = min(component) if status == 'isolated' else None
                for node in component: cache[node] = key
            group = cache[graph_pos]
            if group is None or group in chosen_groups: return False
            chosen_groups.add(group); chosen.append(i)
            selections.append({'query_file_id': qid, 'candidate_file_id': int(ids[i]), 'source': source_name,
                               'exact_rmse': float(scores[i])})
            return True

        choose_orders(exact_order, f_order, l_order, add)
        query_rows.append({'file_id': qid, 'sha256': qrow['sha256'], 'feature_digest': qrow['feature_digest']})
        for i in chosen:
            pairs.append({'query_file_id': qid, 'candidate_file_id': int(ids[i]),
                          'query_feature_digest': qrow['feature_digest'], 'candidate_feature_digest': rows[i]['feature_digest'],
                          'candidate_sha256': rows[i]['sha256']})
        if len(query_rows) % 10 == 0: print(f'Prepared {len(query_rows)}/{query_limit} expert queries', flush=True)
    rng = np.random.default_rng(20261209)
    pairs = [pairs[i] for i in rng.permutation(len(pairs))]
    output.mkdir(parents=True)
    for name, values in [('queries.csv', query_rows), ('pairs.csv', pairs)]:
        with (output/name).open('x', encoding='utf-8', newline='') as h:
            writer = csv.DictWriter(h, fieldnames=values[0].keys()); writer.writeheader(); writer.writerows(values)
    with (output/'selection_private.jsonl').open('x', encoding='utf-8') as h:
        for row in selections: h.write(json.dumps(row, allow_nan=False)+'\n')
    report = {'scope': 'blinded expert pair proposal; no ratings generated; conditional group isolation',
              'query_count': len(query_rows), 'pair_count': len(pairs), 'seed': 20261209,
              'selection': 'six distinct groups interleaved exact/Fourier/LSH; four exact-rank quantile controls',
              'expert_screen_sha256': _digest(expert_screen), 'expert_audit_sha256': _digest(expert_audit),
              'queries_sha256': _digest(output/'queries.csv'), 'pairs_sha256': _digest(output/'pairs.csv'),
              'private_selection_sha256': _digest(output/'selection_private.jsonl'),
              'large_index_sha256': _digest(index_dir/'index.npz'), 'model_sha256': _digest(fourier/'pca-32.npz'),
              'code_sha256': _digest(Path(__file__)), 'timestamp_utc': datetime.now(timezone.utc).isoformat(),
              'python': sys.version.split()[0], 'numpy': np.__version__, 'platform': platform.platform(),
              'elapsed_seconds': perf_counter()-started, 'peak_working_set_bytes_windows': peak_memory(),
              'limitations': 'same source population, known metadata and radius only; methods share candidate corpus; no human ratings'}
    with (output/'report.json').open('x', encoding='utf-8') as h: json.dump(report, h, indent=2, allow_nan=False)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source','split','artifact','fourier','large-export','index-dir','expert-screen','expert-audit',
                 'pilot-snapshot','pilot-pairs','holdout-snapshot','holdout-pairs','output'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--prior-reports', type=Path, nargs='+', required=True)
    parser.add_argument('--query-limit', type=int, default=50)
    args = parser.parse_args()
    report = run(args.source, args.split, args.artifact, args.fourier, args.large_export, args.index_dir,
                 args.expert_screen, args.expert_audit, args.prior_reports, args.pilot_snapshot, args.pilot_pairs,
                 args.holdout_snapshot, args.holdout_pairs, args.output, query_limit=args.query_limit)
    print(json.dumps({key: report[key] for key in ('query_count','pair_count','elapsed_seconds','peak_working_set_bytes_windows')}))


if __name__ == '__main__':
    main()
