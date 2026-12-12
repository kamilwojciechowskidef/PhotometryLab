"""Run the frozen-group synthetic anomaly benchmark and save resumable checkpoints."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import time

import numpy as np
from sklearn.model_selection import GroupShuffleSplit
from sklearn.metrics import (average_precision_score, precision_recall_fscore_support,
                             roc_auc_score, precision_recall_curve)

from .ml_anomaly_study import (CORRUPTION_TYPES, SEED, anomaly_scores, corrupt,
                               fit_detector, normalize_weighted, representations)
from .ml_groups import NEAR_DUPLICATE_RADIUS, shape_groups
from .ml_split import _digest


def prepare(source_npz: Path, output: Path, *, seed=SEED):
    """Freeze a near-shape grouped split and balanced deterministic variants."""
    if output.exists():
        raise FileExistsError(output)
    source = np.load(source_npz)
    ids, original_weighted = source['file_ids'], source['weighted']
    if len(set(map(int, ids))) != len(ids):
        raise ValueError('Source file IDs must be unique')
    # Group on original shape-v2 vectors before the shared intensity
    # normalization. This prevents rotated near-shapes crossing partitions.
    groups = shape_groups(original_weighted, radius=NEAR_DUPLICATE_RADIUS)
    eligible = np.arange(len(ids))
    train_pos, remainder = next(GroupShuffleSplit(n_splits=1, train_size=.6,
                                                   random_state=seed).split(eligible, groups=groups))
    other = eligible[remainder]
    tune_rel, test_rel = next(GroupShuffleSplit(n_splits=1, train_size=.5,
                                                 random_state=seed + 1).split(other, groups=groups[other]))
    split = {'train': np.sort(eligible[train_pos]), 'tune': np.sort(other[tune_rel]),
             'test': np.sort(other[test_rel])}
    for left, right in (('train', 'tune'), ('train', 'test'), ('tune', 'test')):
        if set(groups[split[left]]) & set(groups[split[right]]):
            raise ValueError('Near-shape groups overlap between splits')
    weighted = normalize_weighted(original_weighted)
    output.mkdir(parents=True)
    np.savez_compressed(output/'roots.npz', file_ids=ids, weighted=weighted, group_ids=groups,
                        **{f'{k}_positions': v for k,v in split.items()})
    combos = [(kind, level) for kind in CORRUPTION_TYPES for level in (1,2,3)]
    for part, split_seed in (('tune',seed+11),('test',seed+12)):
        pos=split[part]; rng=np.random.default_rng(split_seed)
        assignment=[combos[i%len(combos)] for i in range(len(pos))];rng.shuffle(assignment)
        variants=np.empty((len(pos),684),np.float32); kinds=[]; levels=[]
        for j,i in enumerate(pos):
            kind,level=assignment[j];variants[j]=corrupt(weighted[i],kind,level,rng)
            kinds.append(kind);levels.append(level)
        np.savez_compressed(output/f'{part}_data.npz',root_ids=ids[pos],normal=weighted[pos],
                            corrupted=variants,corruption_type=np.asarray(kinds),
                            severity=np.asarray(levels,dtype=np.int8))
    protocol={'schema_version':2,'seed':seed,'source_sample_sha256':_digest(source_npz),
              'source_count':len(ids),'split_root_counts':{k:len(v) for k,v in split.items()},
              'group_key':'connected components of original weighted vectors under 36 C rotations',
              'near_duplicate_radius':NEAR_DUPLICATE_RADIUS,'group_count':int(len(np.unique(groups))),
              'split_group_counts':{k:int(len(np.unique(groups[v]))) for k,v in split.items()},
              'normalization':'intensity recovered with sqrt(analysis._angular_weights()); gamma=0 is unrecoverable and set to zero; same max-normalization and weights applied to clean and corrupted rows',
              'corruption_types':list(CORRUPTION_TYPES),'severity_levels':[1,2,3],
              'variants_per_tune_test_root':1,'assignment':'balanced combinations shuffled within split',
              'tune_variant_seed':seed+11,'test_variant_seed':seed+12,
              'angular_inconsistency_axis':'gamma samples (axis=1) shifted within selected contiguous C planes',
              'prepared_artifacts_sha256':{name:_digest(output/name) for name in
                                           ('roots.npz','tune_data.npz','test_data.npz')},
              'no_parameter_selection_from_test':True}
    (output/'protocol.json').write_text(json.dumps(protocol,indent=2),encoding='utf-8')
    (output/'protocol.sha256').write_text(_digest(output/'protocol.json')+'\n',encoding='ascii')
    return protocol


def _best_f1_threshold(scores, labels):
    precision, recall, thresholds = precision_recall_curve(labels, scores)
    f1 = 2*precision*recall / np.maximum(precision+recall, 1e-12)
    best = max(range(len(thresholds)), key=lambda i: (f1[i], thresholds[i]))
    return float(thresholds[best]), float(precision[best]), float(recall[best]), float(f1[best])


def _metrics(labels, scores, threshold):
    pred = scores >= threshold
    p, r, f, _ = precision_recall_fscore_support(labels, pred, average='binary', zero_division=0)
    return {'roc_auc': float(roc_auc_score(labels, scores)),
            'average_precision': float(average_precision_score(labels, scores)),
            'precision': float(p), 'recall': float(r), 'f1': float(f)}


def run(source_npz: Path, output: Path):
    if output.exists() and (output/'results.json').exists():
        raise FileExistsError(output/'results.json')
    roots = np.load(source_npz)
    ids, weighted = roots['file_ids'], roots['weighted']
    train_pos, tune_pos, test_pos = (roots[k] for k in ('train_positions', 'tune_positions', 'test_positions'))
    protocol_path = output.parent/'protocol.json'
    protocol = json.loads(protocol_path.read_text(encoding='utf-8'))
    frozen_sha = (output.parent/'protocol.sha256').read_text(encoding='ascii').strip()
    if protocol.get('schema_version') != 2 or _digest(protocol_path) != frozen_sha:
        raise ValueError('Corrected group protocol is not frozen or has changed')
    for name, expected in protocol.get('prepared_artifacts_sha256', {}).items():
        if _digest(output.parent/name) != expected:
            raise ValueError(f'Prepared protocol artifact changed after freeze: {name}')
    groups = roots['group_ids']
    for left, right in ((train_pos, tune_pos), (train_pos, test_pos), (tune_pos, test_pos)):
        if set(groups[left]) & set(groups[right]):
            raise ValueError('Near-shape groups overlap in frozen protocol')
    tuning, testing = np.load(output.parent/'tune_data.npz'), np.load(output.parent/'test_data.npz')
    train_count, tune_count, test_count = map(len, (train_pos, tune_pos, test_pos))
    roots_digest=hashlib.sha256(ids.tobytes()+groups.tobytes()+ids[train_pos].tobytes()+ids[tune_pos].tobytes()+ids[test_pos].tobytes()).hexdigest()
    all_weighted = np.concatenate((weighted[train_pos], tuning['normal'], tuning['corrupted'],
                                   testing['normal'], testing['corrupted']))
    transformed = representations(all_weighted, train_count=train_count, seed=SEED)
    output.mkdir(parents=True, exist_ok=True)
    partial_path=output/'results_partial.json'
    if partial_path.exists():
        partial=json.loads(partial_path.read_text(encoding='utf-8'))
        if (partial.get('seed')!=SEED or partial.get('train_roots')!=train_count or
                partial.get('tune_roots')!=tune_count or partial.get('test_roots')!=test_count or
                partial.get('root_ids_sha256')!=roots_digest):
            raise ValueError('Checkpoint does not match the prepared grouped split')
    else:
        partial = {'seed': SEED, 'protocol_sha256': frozen_sha,
                   'train_roots': train_count, 'tune_roots': tune_count,
                   'test_roots': test_count, 'root_ids_sha256': roots_digest,
                   'methods': {}, 'checkpoint_states': []}
    for rep, x in transformed.items():
        train = x[:train_count]
        tune_normal = x[train_count:train_count+tune_count]
        tune_corrupt = x[train_count+tune_count:train_count+2*tune_count]
        test_normal = x[train_count+2*tune_count:train_count+2*tune_count+test_count]
        test_corrupt = x[train_count+2*tune_count+test_count:]
        tune_x = np.concatenate((tune_normal, tune_corrupt))
        tune_y = np.r_[np.zeros(tune_count, int), np.ones(tune_count, int)]
        test_x = np.concatenate((test_normal, test_corrupt))
        test_y = np.r_[np.zeros(test_count, int), np.ones(test_count, int)]
        partial['methods'].setdefault(rep, {})
        for method in ('isolation_forest', 'lof'):
            score_path=output/f'{rep}_{method}_test_scores.npy'
            if method in partial['methods'].get(rep,{}) and score_path.is_file():
                continue
            start = time.perf_counter()
            model = fit_detector(method, train, seed=SEED)
            fit_seconds = time.perf_counter()-start
            tune_scores = anomaly_scores(model, method, tune_x)
            threshold, tune_p, tune_r, tune_f1 = _best_f1_threshold(tune_scores, tune_y)
            test_start = time.perf_counter()
            test_scores = anomaly_scores(model, method, test_x)
            score_seconds = time.perf_counter()-test_start
            record = {'fit_seconds': fit_seconds, 'test_score_seconds': score_seconds,
                      'threshold_tuned_only': threshold,
                      'tune_metrics': {'precision': tune_p, 'recall': tune_r, 'f1': tune_f1},
                      **_metrics(test_y, test_scores, threshold), 'per_corruption': {}, 'per_severity': {}}
            types = testing['corruption_type'].astype(str); levels = testing['severity']
            for kind in sorted(set(types)):
                mask = types == kind
                labels = np.r_[np.zeros(test_count, int), np.ones(int(mask.sum()), int)]
                scores = np.r_[test_scores[:test_count], test_scores[test_count:][mask]]
                record['per_corruption'][kind] = {'count': int(mask.sum()), 'roc_auc': float(roc_auc_score(labels, scores)),
                                                  'average_precision': float(average_precision_score(labels, scores))}
            for level in sorted(set(levels.tolist())):
                mask = levels == level
                labels = np.r_[np.zeros(test_count, int), np.ones(int(mask.sum()), int)]
                scores = np.r_[test_scores[:test_count], test_scores[test_count:][mask]]
                record['per_severity'][str(level)] = {'count': int(mask.sum()), 'roc_auc': float(roc_auc_score(labels, scores)),
                                                      'average_precision': float(average_precision_score(labels, scores))}
            partial['methods'][rep][method] = record
            np.save(score_path, test_scores.astype(np.float32))
            partial['checkpoint_states'].append(f'{rep}:{method}')
            (output/'results_partial.json').write_text(json.dumps(partial, indent=2), encoding='utf-8')
    # LOF outlier mode scores fitted points only; record its training diagnostics separately from novelty scores.
    partial['lof_outlier_mode'] = {}
    for rep, x in transformed.items():
        model = fit_detector('lof', x[:train_count], seed=SEED, lof_mode='outlier')
        partial['lof_outlier_mode'][rep] = {'scope': 'training observations only; not used for held-out test scoring',
                                            'training_score_percentiles': np.quantile(-model.negative_outlier_factor_,
                                                                                     [.5,.9,.95,.99]).tolist()}
    partial['numpy_version'] = np.__version__
    partial['protocol_sha256'] = frozen_sha
    partial['split_group_counts'] = protocol['split_group_counts']
    partial['six_configurations'] = [f'{rep}:{method}' for rep in transformed
                                     for method in ('isolation_forest', 'lof')]
    partial['checkpoint_states'].append('complete')
    (output/'results.json').write_text(json.dumps(partial, indent=2), encoding='utf-8')
    return partial


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True,
                        help='Prepared roots.npz, or source representations.npz with --prepare')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--prepare', action='store_true', help='Create grouped corruption data before fitting')
    args = parser.parse_args()
    if args.prepare:
        prepare(args.source,args.output)
        raise SystemExit(0)
    result = run(args.source, args.output)
    print(json.dumps({k: {m: {x: v[x] for x in ('roc_auc','average_precision','precision','recall','f1')}
                          for m,v in methods.items()} for k,methods in result['methods'].items()}, indent=2))


if __name__ == '__main__':
    main()
