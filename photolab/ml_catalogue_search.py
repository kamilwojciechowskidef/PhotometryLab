"""Experimental catalogue search using the frozen Fourier candidate policy."""
from __future__ import annotations

import argparse
from contextlib import closing, nullcontext
from collections import OrderedDict
import ctypes
from functools import lru_cache
import hashlib
import os
import json
from pathlib import Path
import sqlite3
from threading import RLock
from time import time_ns

import numpy as np
import psycopg

from .analysis import compare_many, shape_matrix
from .database import DatabaseError, database_url
from .features import FEATURE_VERSION, build_feature
from .indexing import CatalogueSearch
from .ml_candidate_policy import product_key
from .ml_catalogue_index import FROZEN_MODEL_SHA256
from .ml_fourier_pca import REPRESENTATION_VERSION, fourier_magnitude
from .ml_search import MAX_SOURCE_BYTES
from .ml_split import _digest
from .parsers import load_photometry
from .storage import photometry_from_data

_METADATA_BATCH_SIZE = 10_000
_NO_PROFILE_STAGE = nullcontext()
_SQLITE_ID_CACHE = OrderedDict()
_SQLITE_ID_CACHE_LOCK = RLock()


def _profile_stage(profile, name):
    return profile.measure(name) if profile is not None else _NO_PROFILE_STAGE


def _strong_file_state(path: Path):
    """Return a reuse token only when the platform exposes a change timestamp."""
    try:
        resolved = path.resolve(strict=True)
        stat = resolved.stat()
        changed = _file_change_time(resolved, None)
        if changed is None:
            return None
        return (stat.st_size, stat.st_mtime_ns, changed, getattr(stat, 'st_ino', 0))
    except OSError:
        return None


def _catalogue_ids(db, path: Path, digest: str, count: int, state, profile=None):
    key = (str(path.resolve()), digest, state, count)
    if state is not None:
        with _SQLITE_ID_CACHE_LOCK:
            cached = _SQLITE_ID_CACHE.get(key)
            if cached is not None:
                _SQLITE_ID_CACHE.move_to_end(key)
                return cached
    with _profile_stage(profile, 'sqlite.catalogue_id_scan'):
        rows = db.execute('SELECT file_id FROM records ORDER BY file_id')
        values = np.fromiter((row[0] for row in rows), dtype=np.int64, count=count)
    if len(values) != count:
        raise ValueError('Index record count mismatch')
    values.flags.writeable = False
    if state is not None:
        if _strong_file_state(path) != state or _verified_digest(path) != digest:
            raise ValueError('SQLite catalogue changed while its IDs were being read')
        with _SQLITE_ID_CACHE_LOCK:
            _SQLITE_ID_CACHE[key] = values
            while len(_SQLITE_ID_CACHE) > 2:
                _SQLITE_ID_CACHE.popitem(last=False)
    return values


def _index_metadata_matches(current, expected):
    current_sha, quality, schema, _data, current_digest, _vector, current_manufacturer, current_catalogue = current
    digest, file_sha, manufacturer, catalogue = expected
    return (current_sha.strip() == file_sha and current_digest is not None and
            current_digest.strip() == digest and quality in ('valid', 'valid with limitations') and
            schema == 1 and
            product_key({'manufacturer': current_manufacturer, 'catalogue_number': current_catalogue}) ==
            product_key({'manufacturer': manufacturer, 'catalogue_number': catalogue}))


def _indexed_feature_matches(item, sampled, digest, vector):
    actual = build_feature(item, sampled_shape=sampled)
    return (actual.digest == digest and vector is not None and
            np.array_equal(actual.vector, np.asarray(vector, dtype=np.float32)))


def _file_change_time(path: Path, fallback: int | None = None) -> int | None:
    """Use Windows ChangeTime (not creation time) when available."""
    if os.name != 'nt':
        return fallback
    from ctypes import wintypes

    class FileBasicInfo(ctypes.Structure):
        _fields_ = [('CreationTime', ctypes.c_longlong), ('LastAccessTime', ctypes.c_longlong),
                    ('LastWriteTime', ctypes.c_longlong), ('ChangeTime', ctypes.c_longlong),
                    ('FileAttributes', wintypes.DWORD)]

    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                     wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.GetFileInformationByHandleEx.argtypes = [wintypes.HANDLE, ctypes.c_int,
                                                      wintypes.LPVOID, wintypes.DWORD]
    kernel32.GetFileInformationByHandleEx.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    handle = kernel32.CreateFileW(str(path), 0x80, 0x1 | 0x2 | 0x4, None, 3, 0x80, None)
    if handle == wintypes.HANDLE(-1).value:
        return None
    try:
        info = FileBasicInfo()
        if kernel32.GetFileInformationByHandleEx(handle, 0, ctypes.byref(info), ctypes.sizeof(info)):
            return info.ChangeTime
        return None
    finally:
        kernel32.CloseHandle(handle)


@lru_cache(maxsize=1_024)
def _digest_for_file_state(path: str, size: int, modified_ns: int, changed_ns: int, file_id: int) -> str:
    """Reuse a verified digest while the local file identity and stat stay fixed."""
    return _digest(Path(path))


def _verified_digest(path: Path) -> str:
    resolved = path.resolve(strict=True)
    for _ in range(2):
        before = resolved.stat()
        change_time = _file_change_time(resolved, getattr(before, 'st_ctime_ns', 0))
        state = (before.st_size, before.st_mtime_ns, change_time,
                 getattr(before, 'st_ino', 0))
        if change_time is None:
            digest = _digest(resolved)
            if digest != _digest(resolved):
                continue
        else:
            digest = _digest_for_file_state(str(resolved), *state)
        after = resolved.stat()
        after_state = (after.st_size, after.st_mtime_ns,
                       _file_change_time(resolved, getattr(after, 'st_ctime_ns', 0)),
                       getattr(after, 'st_ino', 0))
        if state == after_state:
            return digest
    raise OSError(f'Artifact changed while its digest was being verified: {resolved}')


def path_state_signature(paths):
    """Return stable file-state keys; hash content whenever ChangeTime is unavailable."""
    signatures = []
    for path in paths:
        resolved = Path(path).resolve(strict=True)
        before = resolved.stat()
        changed = _file_change_time(resolved, getattr(before, 'st_ctime_ns', 0))
        state = (before.st_size, before.st_mtime_ns, changed,
                 getattr(before, 'st_ino', 0))
        digest = None
        if changed is None:
            digest = _digest(resolved)
            if digest != _digest(resolved):
                return ('unstable', time_ns())
        after = resolved.stat()
        after_state = (after.st_size, after.st_mtime_ns,
                       _file_change_time(resolved, getattr(after, 'st_ctime_ns', 0)),
                       getattr(after, 'st_ino', 0))
        if state != after_state:
            return ('unstable', time_ns())
        signatures.append((str(resolved), *state, digest))
    return tuple(signatures)


def artifact_state_signature(index_dir, fourier_dir):
    """Cheaply invalidate displayed results when any search artifact changes."""
    index_dir, fourier_dir = Path(index_dir), Path(fourier_dir)
    manifest_path = index_dir / 'manifest.json'
    paths = [manifest_path, fourier_dir / 'pca-32.npz', index_dir / 'catalogue.sqlite3']
    try:
        manifest_bytes = manifest_path.read_bytes()
        manifest = json.loads(manifest_bytes.decode('utf-8'))
        for number, chunk in enumerate(manifest.get('chunks', [])):
            for field, fallback in (("embedding_file", f"embedding-{number:06d}.npy"),
                                    ("ids_file", f"ids-{number:06d}.npy")):
                name = chunk.get(field)
                if isinstance(name, str) and Path(name).name == name:
                    paths.append(index_dir / name)
                else:
                    paths.append(index_dir / fallback)
    except (OSError, TypeError, ValueError):
        return ('unreadable', time_ns())
    try:
        directories_before = tuple((str(path.resolve()), path.stat().st_mtime_ns)
                                   for path in (index_dir, fourier_dir))
        signatures = path_state_signature(dict.fromkeys(paths))
        manifest_after = manifest_path.read_bytes()
        directories_after = tuple((str(path.resolve()), path.stat().st_mtime_ns)
                                  for path in (index_dir, fourier_dir))
    except OSError:
        return ('unreadable', time_ns())
    if (signatures and signatures[0] == 'unstable') or manifest_bytes != manifest_after or directories_before != directories_after:
        return ('unstable', time_ns())
    return (hashlib.sha256(manifest_bytes).hexdigest(), *signatures)


def _same_product(manufacturer, catalogue_number, reference_product) -> bool:
    if reference_product is None or not manufacturer or not catalogue_number:
        return False
    return (str(manufacturer).strip().casefold() == reference_product[0] and
            str(catalogue_number).strip().casefold() == reference_product[1])


def _metadata(db, ids, profile=None):
    """Fetch only potential winners, even on SQLite builds limited to 999 parameters."""
    result = {}
    for start in range(0, len(ids), 500):
        batch = ids[start:start + 500].tolist()
        with _profile_stage(profile, 'sqlite.metadata_lookup'):
            rows = db.execute(
                'SELECT file_id,digest,sha256,manufacturer,catalogue_number FROM records WHERE file_id IN ('
                + ','.join('?' for _ in batch) + ')', batch)
            result.update((row[0], row[1:]) for row in rows)
    if len(result) != len(ids):
        raise ValueError('Index IDs missing or duplicated')
    return result


def select_candidates(index_dir, fourier_dir, feature, *, reference_sha256=None, reference_product=None,
                      profile=None):
    """Verify files, filter before the fixed pool limit and scan in bounded chunks."""
    with _profile_stage(profile, 'artifact.manifest_read'):
        manifest = json.loads((index_dir / 'manifest.json').read_text(encoding='utf-8'))
    model_path = fourier_dir / 'pca-32.npz'
    db_path = index_dir / 'catalogue.sqlite3'
    base_valid = (manifest.get('schema_version') == 1 and manifest.get('feature_version') == FEATURE_VERSION and
                  manifest.get('representation_version') == REPRESENTATION_VERSION and
                  manifest.get('candidate_pool') == 2000 and manifest.get('model_sha256') == FROZEN_MODEL_SHA256)
    if not base_valid:
        raise ValueError('Index or model integrity verification failed')
    with _profile_stage(profile, 'artifact.integrity_digest'):
        model_digest = _verified_digest(model_path)
        sqlite_digest = _verified_digest(db_path)
        sqlite_state = _strong_file_state(db_path)
        valid_artifacts = (model_digest == FROZEN_MODEL_SHA256 and
                           sqlite_digest == manifest.get('catalogue_sqlite_sha256'))
    if not valid_artifacts:
        raise ValueError('Index or model integrity verification failed')
    with _profile_stage(profile, 'fourier.model_read'):
        with np.load(model_path, allow_pickle=False) as saved:
            mean, components = saved['mean'], saved['components']
    if mean.shape != (361,) or components.shape != (32, 361) or not np.isfinite(mean).all() or not np.isfinite(components).all():
        raise ValueError('Invalid Fourier model')
    with _profile_stage(profile, 'fourier.query_projection'):
        query = (fourier_magnitude(feature.vector) - mean) @ components.T
    best_ids = np.empty(0, dtype=np.int64)
    best_distances = np.empty(0, dtype=np.float64)
    seen_count = 0
    with closing(sqlite3.connect(db_path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
        db.execute('BEGIN')
        count = db.execute('SELECT count(*) FROM records').fetchone()[0]
        if count != manifest.get('shapes'):
            raise ValueError('Index record count mismatch')
        if _strong_file_state(db_path) != sqlite_state:
            raise ValueError('SQLite catalogue changed while opening its read snapshot')
        # Check even IDs outside the candidate pool and duplicates across chunks.
        catalogue_ids = _catalogue_ids(db, db_path, sqlite_digest, count, sqlite_state, profile)
        seen = np.zeros(count, dtype=bool)
        pending_ids = []
        pending_embeddings = []
        pending_rows = 0

        def process_metadata_batch():
            nonlocal best_ids, best_distances, seen_count, pending_ids, pending_embeddings, pending_rows
            if not pending_rows:
                return
            subset = np.concatenate(pending_ids)
            values = np.concatenate(pending_embeddings, axis=0)
            positions = np.searchsorted(catalogue_ids, subset)
            if (np.any(positions == count) or not np.array_equal(catalogue_ids[positions], subset)
                    or seen[positions].any() or len(np.unique(positions)) != len(positions)):
                raise ValueError('Index IDs missing or duplicated')
            seen[positions] = True
            seen_count += len(subset)
            pending_ids, pending_embeddings, pending_rows = [], [], 0

            with _profile_stage(profile, 'fourier.vector_distance'):
                distances = np.linalg.norm(values - query, axis=1)
            if len(best_ids) == 2000:
                # The cutoff is an already eligible candidate. It can only
                # improve, so worse (distance, ID) pairs need no text metadata.
                competitive = ((distances < best_distances[-1]) |
                               ((distances == best_distances[-1]) & (subset < best_ids[-1])))
                subset, distances = subset[competitive], distances[competitive]
            metadata = _metadata(db, subset, profile)
            with _profile_stage(profile, 'fourier.candidate_filter'):
                eligible = []
                for pos, file_id in enumerate(subset):
                    digest, file_sha, manufacturer, catalogue = metadata[int(file_id)]
                    if (digest != feature.digest and file_sha != reference_sha256 and
                            not _same_product(manufacturer, catalogue, reference_product)):
                        eligible.append(pos)
            if not eligible:
                return
            all_ids = np.concatenate((best_ids, subset[eligible]))
            all_distances = np.concatenate((best_distances, distances[eligible]))
            order = np.lexsort((all_ids, all_distances))[:2000]
            best_ids, best_distances = all_ids[order], all_distances[order]

        for n, chunk in enumerate(manifest['chunks']):
            ename, iname = f'embedding-{n:06d}.npy', f'ids-{n:06d}.npy'
            if chunk.get('embedding_file') != ename or chunk.get('ids_file') != iname:
                raise ValueError('Invalid index chunk path')
            ep, ip = index_dir / ename, index_dir / iname
            embedding_state, ids_state = _strong_file_state(ep), _strong_file_state(ip)
            with _profile_stage(profile, 'artifact.integrity_digest'):
                embedding_digest, ids_digest = _verified_digest(ep), _verified_digest(ip)
                chunk_valid = (embedding_digest == chunk.get('embedding_sha256') and
                               ids_digest == chunk.get('ids_sha256'))
            if not chunk_valid:
                raise ValueError('Index chunk checksum mismatch')
            with _profile_stage(profile, 'fourier.chunk_map_read'):
                emb = np.load(ep, mmap_mode='r', allow_pickle=False)
                ids = np.load(ip, mmap_mode='r', allow_pickle=False)
            if (_strong_file_state(ep) != embedding_state or _strong_file_state(ip) != ids_state):
                raise ValueError('Index chunk changed while it was being mapped')
            if emb.shape != (chunk['rows'], 32) or ids.shape != (chunk['rows'],) or emb.dtype != np.float32 or ids.dtype != np.int64:
                raise ValueError('Index chunk shape mismatch')
            offset = 0
            while offset < len(ids):
                end = min(len(ids), offset + _METADATA_BATCH_SIZE - pending_rows)
                subset = ids[offset:end]
                values = np.array(emb[offset:end], copy=True)
                offset = end
                if not np.isfinite(values).all():
                    raise ValueError('Non-finite index embedding')
                pending_ids.append(np.array(subset, copy=True))
                pending_embeddings.append(values)
                pending_rows += len(subset)
                if pending_rows == _METADATA_BATCH_SIZE:
                    process_metadata_batch()
            if (_strong_file_state(ep) != embedding_state or _strong_file_state(ip) != ids_state):
                raise ValueError('Index chunk changed while it was being read')
        process_metadata_batch()
        if seen_count != count:
            raise ValueError('Index record count mismatch')
        expected = _metadata(db, best_ids, profile)
        if sqlite_state is not None and (
                _strong_file_state(db_path) != sqlite_state or _verified_digest(db_path) != sqlite_digest):
            raise ValueError('SQLite catalogue changed during candidate selection')
    return list(map(int, best_ids)), expected, manifest


def search(url, reference, index_dir, fourier_dir, *, reference_sha256=None, result_limit=50, profile=None,
           numeric_index=None):
    if not 1 <= result_limit <= 500:
        raise ValueError('Result limit must be between 1 and 500')
    if numeric_index is None:
        configured_path = os.environ.get('PHOTOLAB_NUMERIC_INDEX', '').strip()
        if configured_path:
            from .numeric_photometry_index import configured_index
            numeric_index = configured_index(configured_path)
    with _profile_stage(profile, 'reference.feature_prepare'):
        feature = build_feature(reference)
    query_key = product_key({'manufacturer': reference.manufacturer, 'catalogue_number': reference.catalogue_number})
    try:
        ids, expected, manifest = select_candidates(
            index_dir, fourier_dir, feature, reference_sha256=reference_sha256, reference_product=query_key,
            profile=profile)
    except sqlite3.Error:
        raise ValueError('Cannot read Fourier index metadata. Check the SQLite catalogue.') from None
    if not ids:
        return CatalogueSearch(0, []), manifest
    try:
        ranked = _rank_database(url, reference, ids, expected, profile=profile, numeric_index=numeric_index)
    except psycopg.Error:
        raise DatabaseError('PostgreSQL candidate read failed.') from None
    with _profile_stage(profile, 'ranking.sort_and_limit'):
        ranked.sort(key=lambda value: (value[1].rmse, -value[1].cosine, value[0]))
    return CatalogueSearch(len(ranked), ranked[:result_limit]), manifest


def _rank_database(url, reference, ids, expected, *, profile=None, numeric_index=None):
    if numeric_index is not None:
        with _profile_stage(profile, 'fourier.numeric_index_validation_and_rank'):
            ranked = numeric_index.rank(url, reference, ids, expected=expected, allow_rotation=True)
        if ranked is not None:
            return ranked
    connection = psycopg.connect(url, connect_timeout=10,
                                 options='-c default_transaction_read_only=on -c statement_timeout=120000')
    with connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT f.id, f.sha256, f.quality_status, p.schema_version, p.data,
                       s.feature_digest, s.vector, b.manufacturer, b.catalogue_number
                FROM photolab.photometry_files f
                LEFT JOIN photolab.photometries p ON p.file_id = f.id
                LEFT JOIN photolab.feature_sets s
                  ON s.file_id = f.id AND s.algorithm_version = %s
                LEFT JOIN LATERAL (
                    SELECT product.metadata->>'manufacturString' AS manufacturer,
                           product.metadata->>'lumcat' AS catalogue_number
                    FROM photolab.zip_bundle_assets asset
                    JOIN photolab.zip_product_bundles product ON product.id = asset.bundle_id
                    WHERE asset.photometry_file_id = f.id
                    ORDER BY asset.bundle_id LIMIT 1
                ) b ON TRUE
                WHERE f.id = ANY(%s)
            """, (FEATURE_VERSION, ids))
            with _profile_stage(profile, 'postgres.row_mapping'):
                records = {
                    int(file_id): (file_sha, quality, schema, data, digest, vector, manufacturer, catalogue)
                    for file_id, file_sha, quality, schema, data, digest, vector, manufacturer, catalogue
                    in cursor.fetchall()
                }
        if len(records) != len(ids):
            raise ValueError('Database record differs from index; rebuild or audit the index')
        ranked = []
        for file_id in ids:
            current = records.get(file_id)
            digest = expected[file_id][0]
            if current is None:
                raise ValueError('Database record differs from index; rebuild or audit the index')
            _sha, _quality, _schema, data, _digest_value, vector, _manufacturer, _catalogue = current
            if profile is None:
                metadata_matches = _index_metadata_matches(current, expected[file_id])
            else:
                with profile.measure('fourier.index_metadata_validation'):
                    metadata_matches = _index_metadata_matches(current, expected[file_id])
            if not metadata_matches:
                raise ValueError('Database record differs from index; rebuild or audit the index')
            item = photometry_from_data(data)
            sampled = shape_matrix(item)
            if profile is None:
                feature_matches = _indexed_feature_matches(item, sampled, digest, vector)
            else:
                with profile.measure('candidate.feature_validate'):
                    feature_matches = _indexed_feature_matches(item, sampled, digest, vector)
            if not feature_matches:
                raise ValueError('Current photometry differs from indexed features; rebuild or audit the index')
            ranked.append((file_id, item, sampled))
    with _profile_stage(profile, 'ranking.compare_many'):
        scores = compare_many(reference, [item for _, item, _ in ranked], True,
                              candidate_shapes=[sampled for _, _, sampled in ranked])
    return [(file_id, score) for (file_id, _, _), score in zip(ranked, scores)]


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
