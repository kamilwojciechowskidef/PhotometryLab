"""Freeze a group-disjoint validation query sample without using retrieval results."""
from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path

from .ml_split import _digest


def build_sample(split: Path, excluded_files: list[Path], output: Path, *, count=100, seed='large-validation-20261209-v1'):
    if output.exists():
        raise FileExistsError(output)
    if count < 1 or not seed or not excluded_files:
        raise ValueError('A positive count, seed and exclusion files are required')
    manifest = json.loads((split/'manifest.json').read_text(encoding='utf-8'))
    assignment_path = split/'assignments.jsonl'
    if _digest(assignment_path) != manifest['assignments_sha256']:
        raise ValueError('Assignment checksum mismatch')
    assignments = [json.loads(line) for line in assignment_path.read_text(encoding='utf-8').splitlines()]
    if len({a['file_id'] for a in assignments}) != len(assignments):
        raise ValueError('Duplicate assignment file IDs')
    previous = set()
    for path in excluded_files:
        with path.open(encoding='utf-8-sig', newline='') as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames or 'query_file_id' not in reader.fieldnames:
                raise ValueError('Exclusion CSV lacks query_file_id')
            previous.update(int(row['query_file_id']) for row in reader)
    groups = {a['group'] for a in assignments if int(a['file_id']) in previous}
    candidates = [a for a in assignments if a['split'] == 'validation' and a['group'] not in groups]
    def rank(a):
        return sha256(f"{seed}:{a['file_id']}".encode('utf-8')).hexdigest()
    ordered = sorted(candidates, key=lambda a: (rank(a), int(a['file_id'])))
    chosen, used_groups = [], set()
    for row in ordered:
        if row['group'] not in used_groups:
            chosen.append(int(row['file_id']))
            used_groups.add(row['group'])
            if len(chosen) == count:
                break
    if len(chosen) != count:
        raise ValueError('Insufficient independent validation groups')
    result = {'schema_version': 1, 'scope': 'previously unused validation groups; not a frozen independent test',
              'selection': 'sort validation records by SHA-256(seed:file_id), one query per unexcluded group',
              'seed': seed, 'count': count, 'eligible_records': len(candidates),
              'eligible_groups': len({a['group'] for a in candidates}),
              'excluded_previous_query_ids': len(previous), 'excluded_groups': len(groups),
              'split_manifest_sha256': _digest(split/'manifest.json'),
              'exclusion_files': [{'name': p.name, 'sha256': _digest(p)} for p in excluded_files],
              'query_ids_sha256': sha256('\n'.join(map(str, chosen)).encode('ascii')).hexdigest(),
              'query_ids': chosen}
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('x', encoding='utf-8') as handle:
        json.dump(result, handle, indent=2, allow_nan=False)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--split', type=Path, required=True)
    parser.add_argument('--exclude', type=Path, nargs='+', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--count', type=int, default=100)
    parser.add_argument('--seed', default='large-validation-20261209-v1')
    args = parser.parse_args()
    sample = build_sample(args.split, args.exclude, args.output, count=args.count, seed=args.seed)
    print(json.dumps({key: sample[key] for key in ('count','eligible_records','eligible_groups','excluded_previous_query_ids','excluded_groups','query_ids_sha256')}))


if __name__ == '__main__':
    main()
