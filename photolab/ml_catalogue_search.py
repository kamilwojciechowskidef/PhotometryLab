"""Experimental catalogue search using the frozen Fourier candidate policy."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sqlite3

import numpy as np
import psycopg

from .analysis import compare
from .database import DatabaseError, database_url
from .features import FEATURE_VERSION, build_feature
from .indexing import CatalogueSearch
from .ml_candidate_policy import product_key
from .ml_catalogue_index import FROZEN_MODEL_SHA256
from .ml_fourier_pca import REPRESENTATION_VERSION, fourier_magnitude
from .ml_groups import load_product_keys
from .ml_search import MAX_SOURCE_BYTES
from .ml_snapshot import read_records
from .ml_split import _digest
from .parsers import load_photometry
from .storage import photometry_from_data


def select_candidates(index_dir, fourier_dir, feature, *, reference_sha256=None, reference_product=None):
    """Verify files, filter before the fixed pool limit and scan in bounded chunks."""
    manifest = json.loads((index_dir / 'manifest.json').read_text(encoding='utf-8'))
    model_path = fourier_dir / 'pca-32.npz'
    db_path = index_dir / 'catalogue.sqlite3'
    if (manifest.get('schema_version') != 1 or manifest.get('feature_version') != FEATURE_VERSION or
            manifest.get('representation_version') != REPRESENTATION_VERSION or manifest.get('candidate_pool') != 2000 or
            manifest.get('model_sha256') != FROZEN_MODEL_SHA256 or _digest(model_path) != FROZEN_MODEL_SHA256 or
            _digest(db_path) != manifest.get('catalogue_sqlite_sha256')):
        raise ValueError('Index or model integrity verification failed')
    with np.load(model_path, allow_pickle=False) as saved:
        mean, components = saved['mean'], saved['components']
    if mean.shape != (361,) or components.shape != (32, 361) or not np.isfinite(mean).all() or not np.isfinite(components).all():
        raise ValueError('Invalid Fourier model')
    query = (fourier_magnitude(feature.vector) - mean) @ components.T
    best_ids = np.empty(0, dtype=np.int64)
    best_distances = np.empty(0, dtype=np.float64)
    seen_count = 0
    with sqlite3.connect(db_path.resolve().as_uri() + '?mode=ro', uri=True) as db:
        for n, chunk in enumerate(manifest['chunks']):
            ename, iname = f'embedding-{n:06d}.npy', f'ids-{n:06d}.npy'
            if chunk.get('embedding_file') != ename or chunk.get('ids_file') != iname:
                raise ValueError('Invalid index chunk path')
            ep, ip = index_dir / ename, index_dir / iname
            if _digest(ep) != chunk.get('embedding_sha256') or _digest(ip) != chunk.get('ids_sha256'):
                raise ValueError('Index chunk checksum mismatch')
            emb, ids = np.load(ep, mmap_mode='r', allow_pickle=False), np.load(ip, mmap_mode='r', allow_pickle=False)
            if emb.shape != (chunk['rows'], 32) or ids.shape != (chunk['rows'],) or emb.dtype != np.float32 or ids.dtype != np.int64:
                raise ValueError('Index chunk shape mismatch')
            for offset in range(0, len(ids), 500):
                subset = ids[offset:offset+500]
                values = np.asarray(emb[offset:offset+500])
                if not np.isfinite(values).all():
                    raise ValueError('Non-finite index embedding')
                records = db.execute('SELECT file_id,digest,sha256,manufacturer,catalogue_number FROM records WHERE file_id IN (' + ','.join('?' for _ in subset) + ')', [int(x) for x in subset]).fetchall()
                metadata = {row[0]: row for row in records}
                if len(metadata) != len(subset):
                    raise ValueError('Index IDs missing or duplicated')
                eligible = []
                for pos, file_id in enumerate(subset):
                    _, digest, file_sha, manufacturer, catalogue = metadata[int(file_id)]
                    key = product_key({'manufacturer': manufacturer, 'catalogue_number': catalogue})
                    if digest != feature.digest and file_sha != reference_sha256 and (reference_product is None or key != reference_product):
                        eligible.append(pos)
                chosen = np.asarray(eligible, dtype=int)
                distances = np.linalg.norm(values[chosen] - query, axis=1)
                all_ids = np.concatenate((best_ids, subset[chosen]))
                all_distances = np.concatenate((best_distances, distances))
                order = np.lexsort((all_ids, all_distances))[:2000]
                best_ids, best_distances = all_ids[order], all_distances[order]
                seen_count += len(subset)
        if seen_count != manifest.get('shapes') or db.execute('SELECT count(*) FROM records').fetchone()[0] != seen_count:
            raise ValueError('Index record count mismatch')
        expected = {}
        for start in range(0, len(best_ids), 500):
            subset = [int(x) for x in best_ids[start:start+500]]
            rows = db.execute('SELECT file_id,digest,sha256,manufacturer,catalogue_number FROM records WHERE file_id IN (' + ','.join('?' for _ in subset) + ')', subset).fetchall()
            expected.update({int(row[0]): row[1:] for row in rows})
    return list(map(int, best_ids)), expected, manifest


def search(url, reference, index_dir, fourier_dir, *, reference_sha256=None, result_limit=50):
    if not 1 <= result_limit <= 500:
        raise ValueError('Result limit must be between 1 and 500')
    feature = build_feature(reference)
    query_key = product_key({'manufacturer': reference.manufacturer, 'catalogue_number': reference.catalogue_number})
    ids, expected, manifest = select_candidates(index_dir, fourier_dir, feature, reference_sha256=reference_sha256, reference_product=query_key)
    if not ids:
        return CatalogueSearch(0, []), manifest
    try:
        ranked = _rank_database(url, reference, ids, expected)
    except psycopg.Error:
        raise DatabaseError('PostgreSQL candidate read failed.') from None
    ranked.sort(key=lambda value: (value[1].rmse, -value[1].cosine, value[0]))
    return CatalogueSearch(len(ranked), ranked[:result_limit]), manifest


def _rank_database(url, reference, ids, expected):
    with psycopg.connect(url, connect_timeout=10, options='-c default_transaction_read_only=on -c statement_timeout=120000') as connection:
        records = read_records(connection, ids)
        keys = load_product_keys(connection, ids)
        ranked = []
        for file_id, key in zip(ids, keys):
            current = records.get(file_id)
            digest, file_sha, manufacturer, catalogue = expected[file_id]
            if (current is None or current['sha256'] != file_sha or current['feature_digest'] != digest or
                    current['quality_status'] not in ('valid', 'valid with limitations') or
                    product_key({'manufacturer': key[0], 'catalogue_number': key[1]}) != product_key({'manufacturer': manufacturer, 'catalogue_number': catalogue})):
                raise ValueError('Database record differs from index; rebuild or audit the index')
            item = photometry_from_data(current['photometry'])
            actual = build_feature(item)
            if actual.digest != digest or not np.array_equal(actual.vector, np.asarray(current['feature_vector'], dtype=np.float32)):
                raise ValueError('Current photometry differs from indexed features; rebuild or audit the index')
            ranked.append((file_id, compare(reference, item, True)))
    return ranked


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file', type=Path)
    parser.add_argument('--index', type=Path, required=True)
    parser.add_argument('--fourier', type=Path, required=True)
    parser.add_argument('--env-file', type=Path, default=Path('.env'))
    parser.add_argument('--limit', type=int, default=10)
    args = parser.parse_args()
    if args.file.suffix.lower() not in ('.ies', '.ldt') or args.file.stat().st_size > MAX_SOURCE_BYTES:
        raise ValueError('Only IES/LDT files up to 5 MB are supported')
    data = args.file.read_bytes()
    reference = load_photometry(args.file.name, data)
    result, manifest = search(database_url(args.env_file), reference, args.index, args.fourier,
                              reference_sha256=hashlib.sha256(data).hexdigest(), result_limit=args.limit)
    print(json.dumps({'scope': manifest['scope'], 'index_shapes': manifest['shapes'],
                      'candidates_examined': result.candidates_examined,
                      'results': [{'file_id': i, 'rmse': s.rmse, 'cosine': s.cosine, 'rotation_deg': s.rotation_deg}
                                  for i, s in result.results]}, indent=2))


if __name__ == '__main__':
    main()
