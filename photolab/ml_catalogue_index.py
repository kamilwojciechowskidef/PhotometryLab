"""Build a disk-backed Fourier index from a verified deduplicated export."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sqlite3
from time import perf_counter

import numpy as np

from .features import FEATURE_DIMENSIONS, FEATURE_VERSION
from .ml_fourier_pca import REPRESENTATION_VERSION, fourier_magnitude
from .ml_split import _digest
from .ml_validation_comparison import load_inputs

FROZEN_MODEL_SHA256 = '168385aa925f9720ddd8bd7d4e45290e3a65bc1115efcd433dd0c71947de165e'


def build(source, split, artifact, fourier, catalogue, output, *, batch_size=512):
    """Use the frozen model without fitting; a manifest denotes successful completion."""
    if output.exists():
        raise FileExistsError(output)
    if not 1 <= batch_size <= 10000:
        raise ValueError('Invalid batch size')
    model_path = fourier / 'pca-32.npz'
    if _digest(model_path) != FROZEN_MODEL_SHA256:
        raise ValueError('Fourier model is not the frozen research candidate')
    _, _, model = load_inputs(source, split, artifact, fourier)
    manifest_path = catalogue / 'manifest.json'
    export = json.loads(manifest_path.read_text(encoding='utf-8'))
    count = export.get('exported_shapes')
    if (export.get('schema_version') != 2 or export.get('feature_version') != FEATURE_VERSION or
            export.get('dimensions') != FEATURE_DIMENSIONS or not isinstance(count, int) or count < 1):
        raise ValueError('Unsupported export manifest')
    metadata = catalogue / 'metadata.jsonl'
    if _digest(metadata) != export.get('metadata_sha256'):
        raise ValueError('Metadata checksum mismatch')
    chunks = export.get('chunks')
    if not isinstance(chunks, list) or not chunks:
        raise ValueError('Export has no chunks')
    output.mkdir(parents=True)
    start = perf_counter()
    generated = []
    total = 0
    with sqlite3.connect(output / 'catalogue.sqlite3') as db, metadata.open(encoding='utf-8') as rows:
        db.execute('CREATE TABLE records (file_id INTEGER PRIMARY KEY, digest TEXT NOT NULL UNIQUE, sha256 TEXT NOT NULL UNIQUE, manufacturer TEXT, catalogue_number TEXT)')
        for n, chunk in enumerate(chunks):
            name = chunk.get('file', '')
            if not re.fullmatch(r'vectors-[0-9]{6}\.npy', name) or name != f'vectors-{n:06d}.npy':
                raise ValueError('Invalid or nonsequential chunk name')
            path = catalogue / name
            if _digest(path) != chunk.get('sha256'):
                raise ValueError('Vector checksum mismatch')
            vectors = np.load(path, mmap_mode='r', allow_pickle=False)
            if vectors.shape != (chunk.get('rows'), FEATURE_DIMENSIONS) or vectors.dtype != np.float32:
                raise ValueError('Invalid vector chunk')
            dest = output / f'embedding-{n:06d}.npy'
            embedding = np.lib.format.open_memmap(dest, mode='w+', dtype=np.float32, shape=(len(vectors), 32))
            ids = np.lib.format.open_memmap(output / f'ids-{n:06d}.npy', mode='w+', dtype=np.int64, shape=(len(vectors),))
            for offset in range(0, len(vectors), batch_size):
                end = min(offset + batch_size, len(vectors))
                part = vectors[offset:end]
                if not np.isfinite(part).all():
                    raise ValueError('Non-finite vector')
                transformed = (fourier_magnitude(part) - model['mean']) @ model['components'].T
                if not np.isfinite(transformed).all():
                    raise ValueError('Non-finite embedding')
                embedding[offset:end] = transformed
                for pos in range(offset, end):
                    line = rows.readline()
                    if not line:
                        raise ValueError('Metadata shorter than vectors')
                    row = json.loads(line)
                    file_id = row['file_id']
                    if not isinstance(file_id, int) or isinstance(file_id, bool) or file_id < 1 or not row.get('feature_digest') or not row.get('sha256'):
                        raise ValueError('Invalid metadata record')
                    ids[pos] = file_id
                    try:
                        db.execute('INSERT INTO records VALUES (?,?,?,?,?)', (file_id, row['feature_digest'], row['sha256'], row.get('manufacturer'), row.get('catalogue_number')))
                    except sqlite3.IntegrityError as exc:
                        raise ValueError('Duplicate ID, digest or source hash') from exc
            embedding.flush(); ids.flush()
            del embedding, ids
            generated.append({'rows': len(vectors), 'embedding_file': dest.name, 'embedding_sha256': _digest(dest),
                              'ids_file': f'ids-{n:06d}.npy', 'ids_sha256': _digest(output / f'ids-{n:06d}.npy')})
            total += len(vectors)
            db.commit()
        if rows.readline() or total != count:
            raise ValueError('Export count does not match vectors and metadata')
    report = {'schema_version': 1, 'representation_version': REPRESENTATION_VERSION,
              'feature_version': FEATURE_VERSION, 'candidate_pool': 2000,
              'model_sha256': FROZEN_MODEL_SHA256, 'source_manifest_sha256': _digest(manifest_path),
              'source_metadata_sha256': export['metadata_sha256'], 'catalogue_sqlite_sha256': _digest(output / 'catalogue.sqlite3'),
              'shapes': total, 'batch_size': batch_size, 'build_seconds': perf_counter()-start,
              'sampling': export.get('sampling'), 'chunks': generated,
              'scope': 'index of export only; freshness and completeness depend on export and database snapshot'}
    (output / 'manifest.json').write_text(json.dumps(report, indent=2, allow_nan=False), encoding='utf-8')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source', 'split', 'artifact', 'fourier', 'catalogue', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--batch-size', type=int, default=512)
    args = parser.parse_args()
    report = build(args.source, args.split, args.artifact, args.fourier, args.catalogue, args.output, batch_size=args.batch_size)
    print(json.dumps({k: report[k] for k in ('shapes', 'build_seconds', 'model_sha256')}))


if __name__ == '__main__':
    main()
