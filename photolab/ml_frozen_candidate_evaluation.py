"""One fixed-policy evaluation on frozen, group-screened candidate queries."""
from __future__ import annotations

import argparse
import csv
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
from .ml_large_crowding import peak_memory
from .ml_split import _digest, load_export
from .ml_test_sample import _scores
from .ml_validation_comparison import load_inputs


def reference_top10(ids, distances, cosines, eligible):
    values = np.asarray(distances, dtype=np.float64).copy()
    values[~eligible] = np.inf
    if int(np.sum(eligible)) < 10:
        raise ValueError('Too few eligible reference candidates')
    return np.lexsort((ids, -cosines, values))[:10]


def run(source, split, artifact, fourier, large_export, index_dir, frozen, screen, audit, output):
    if output.exists():
        raise FileExistsError(output)
    manifest = json.loads(frozen.read_text(encoding='utf-8')); query_ids = manifest['query_ids']
    if (manifest.get('schema_version') != 1 or manifest.get('count') != 100 or len(query_ids) != 100 or
            len(set(query_ids)) != 100 or manifest.get('candidate_pool') != 2000 or
            manifest.get('selection_uses_ranking_metrics') is not False or
            manifest.get('query_ids_sha256') != sha256('\n'.join(map(str, query_ids)).encode('ascii')).hexdigest() or
            manifest.get('screen_report_sha256') != _digest(screen) or manifest.get('database_audit_sha256') != _digest(audit) or
            manifest.get('large_export_manifest_sha256') != _digest(large_export/'manifest.json') or
            manifest.get('small_export_manifest_sha256') != _digest(source/'manifest.json') or
            manifest.get('large_index_sha256') != _digest(index_dir/'index.npz') or
            manifest.get('fourier_model_sha256') != _digest(fourier/'pca-32.npz')):
        raise ValueError('Frozen evaluation input mismatch')
    start = perf_counter()
    _, base, model = load_inputs(source, split, artifact, fourier)
    all_rows, all_vectors = load_export(large_export, max_shapes=150000)
    if len(all_rows) < 100000:
        raise ValueError('Large export too small')
    positions = np.linspace(0, len(all_rows)-1, 100000, dtype=int)
    rows = [all_rows[i] for i in positions]; vectors = all_vectors[positions]
    ids = np.asarray([r['file_id'] for r in rows])
    with np.load(index_dir/'index.npz', allow_pickle=False) as data:
        if not np.array_equal(data['file_ids'], ids):
            raise ValueError('Large index ID order mismatch')
        embedding = data['embedding']
    if set(query_ids) & set(map(int, ids)):
        raise ValueError('Evaluation query appears in candidate corpus')
    by_id = {int(r['file_id']): i for i, r in enumerate(all_rows)}
    if not set(query_ids) <= set(by_id):
        raise ValueError('Evaluation query missing from source')
    output.mkdir(parents=True)
    results = []
    for qid in query_ids:
        idx = by_id[qid]; query = all_vectors[idx]; qrow = all_rows[idx]
        eligible, policy = eligible_candidates([qrow]+rows, 0); eligible = eligible[1:]
        t = perf_counter()
        qembedding = (fourier_magnitude(query)-model['mean']) @ model['components'].T
        distance = np.linalg.norm(embedding-qembedding, axis=1)
        order = np.lexsort((ids, distance)); chosen = order[eligible[order]][:2000]
        selection_seconds = perf_counter()-t
        if len(chosen) != 2000:
            raise ValueError('Insufficient eligible candidates')
        t = perf_counter()
        rmse = np.empty(len(ids)); cosine = np.empty(len(ids))
        for offset in range(0, len(ids), 2048):
            end = min(offset+2048, len(ids))
            block = [(int(ids[i]), rows[i]['feature_digest'], vectors[i], None, None) for i in range(offset, end)]
            rmse[offset:end], cosine[offset:end] = _scores(query, block)
        exact = set(map(int, reference_top10(ids, rmse, cosine, eligible)))
        reference_seconds = perf_counter()-t
        t = perf_counter()
        score, angle = _scores(query, [(int(ids[i]), rows[i]['feature_digest'], vectors[i], None, None) for i in chosen])
        ranking = np.lexsort((ids[chosen], -angle, score))[:10]
        final = set(map(int, chosen[ranking]))
        results.append({'query_file_id': qid, 'candidates': len(chosen),
                        'candidate_recall_at_10': len(exact.intersection(chosen))/10,
                        'reranked_recall_at_10': len(exact.intersection(final))/10,
                        'selection_seconds': selection_seconds, 'reference_seconds': reference_seconds,
                        'rerank_seconds': perf_counter()-t,
                        'query_missing_product_metadata': policy['query_missing_product_metadata']})
        with (output/'checkpoint.jsonl').open('a', encoding='utf-8') as handle:
            handle.write(json.dumps(results[-1], allow_nan=False)+'\n')
        if len(results) % 10 == 0:
            print(f'Evaluated {len(results)}/100 frozen queries', flush=True)
    with (output/'per_query.csv').open('x', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=results[0].keys()); writer.writeheader(); writer.writerows(results)
    values = np.asarray([r['reranked_recall_at_10'] for r in results])
    report = {'scope': 'one fixed 2000-candidate policy; 100 group-screened queries from same source population; no model refit',
              'query_count': len(results), 'corpus_size': len(ids), 'pool': 2000,
              'mean_recall_at_10': float(values.mean()), 'min_recall_at_10': float(values.min()),
              'incomplete_queries': int(np.sum(values < 1)), 'frozen_manifest_sha256': _digest(frozen),
              'code_sha256': _digest(Path(__file__)), 'per_query_sha256': _digest(output/'per_query.csv'),
              'checkpoint_sha256': _digest(output/'checkpoint.jsonl'), 'python': sys.version.split()[0],
              'numpy': np.__version__, 'sklearn': sklearn.__version__, 'platform': platform.platform(),
              'logical_cpus': os.cpu_count(),
              'timestamp_utc': datetime.now(timezone.utc).isoformat(), 'elapsed_seconds': perf_counter()-start,
              'peak_working_set_bytes_windows': peak_memory(),
              'limitations': 'not external population; incomplete product aliases; FFT screening threshold; timings RAM only; not expert ratings'}
    with (output/'report.json').open('x', encoding='utf-8') as handle: json.dump(report, handle, indent=2, allow_nan=False)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source','split','artifact','fourier','large-export','index-dir','frozen','screen','audit','output'):
        parser.add_argument('--'+name, type=Path, required=True)
    args = parser.parse_args()
    report = run(args.source, args.split, args.artifact, args.fourier, args.large_export,
                 args.index_dir, args.frozen, args.screen, args.audit, args.output)
    print(json.dumps({key: report[key] for key in ('query_count','mean_recall_at_10','min_recall_at_10','incomplete_queries')}))


if __name__ == '__main__':
    main()
