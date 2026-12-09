"""Freeze a vetted candidate-query list and one preselected retrieval policy."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

from .ml_split import _digest


def freeze(candidates: Path, audit: Path, model: Path, index: Path, output: Path, *, pool=2000):
    if output.exists():
        raise FileExistsError(output)
    if pool != 2000:
        raise ValueError('This protocol freezes the preselected pool of 2000')
    screened = json.loads(candidates.read_text(encoding='utf-8'))
    checked = json.loads(audit.read_text(encoding='utf-8'))
    ids = screened.get('accepted_ids', [])
    checks = checked.get('records', [])
    if (screened.get('accepted_count') != 100 or len(ids) != 100 or len(set(ids)) != 100 or
            checked.get('candidate_report_sha256') != _digest(candidates) or
            checked.get('source_manifest_sha256') != screened.get('large_export_sha256') or
            screened.get('index_sha256') != _digest(index) or
            _digest(model) != '168385aa925f9720ddd8bd7d4e45290e3a65bc1115efcd433dd0c71947de165e' or
            checked.get('counts') != {'ok': 100} or len(checks) != 100 or
            {int(r['file_id']) for r in checks} != set(ids) or
            any(r['status'] != 'ok' or not all(r['checks'].values()) for r in checks)):
        raise ValueError('Candidate screening or database audit is incomplete')
    manifest = {'schema_version': 1, 'scope': 'frozen candidate evaluation queries; same source population; unknown product aliases remain possible',
                'policy': 'Fourier-PCA-32, fixed 2000 eligible candidates, exact shape reranking',
                'candidate_pool': pool, 'count': len(ids), 'query_ids': ids,
                'query_ids_sha256': sha256('\n'.join(map(str, ids)).encode('ascii')).hexdigest(),
                'screen_report_sha256': _digest(candidates), 'database_audit_sha256': _digest(audit),
                'large_export_manifest_sha256': screened['large_export_sha256'],
                'small_export_manifest_sha256': screened['small_export_sha256'],
                'large_index_sha256': _digest(index), 'fourier_model_sha256': _digest(model),
                'frozen_at_utc': datetime.now(timezone.utc).isoformat(),
                'selection_uses_ranking_metrics': False}
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('x', encoding='utf-8') as handle: json.dump(manifest, handle, indent=2, allow_nan=False)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('candidates','audit','model','index','output'):
        parser.add_argument('--'+name, type=Path, required=True)
    args = parser.parse_args()
    result = freeze(args.candidates, args.audit, args.model, args.index, args.output)
    print(json.dumps({key: result[key] for key in ('count','candidate_pool','query_ids_sha256')}))


if __name__ == '__main__':
    main()
