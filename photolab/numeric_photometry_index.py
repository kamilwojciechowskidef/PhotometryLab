"""Versioned, exact sampled-photometry mmap pilot with safe DB fallback."""
from __future__ import annotations

import hashlib
from functools import lru_cache
import json
import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace

import numpy as np
import psycopg

from .analysis import C_GRID, GAMMA_GRID, compare_many, shape_matrix
from .features import FEATURE_VERSION, build_feature
from .models import Photometry
from .storage import photometry_from_data

FORMAT = "photolab-numeric-photometry-v1"
SHAPE = (len(C_GRID), len(GAMMA_GRID))
BUILD_BATCH = 128


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _parser_digest() -> str:
    root = Path(__file__).parent
    h = hashlib.sha256()
    for name in ("parsers.py", "storage.py", "analysis.py"):
        h.update(name.encode("ascii"))
        h.update((root / name).read_bytes())
    return h.hexdigest()


def _file_state(path: Path):
    """Strong change token: Windows ChangeTime or POSIX ctime plus identity."""
    try:
        stat = path.stat()
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes

            class BasicInfo(ctypes.Structure):
                _fields_ = [("CreationTime", ctypes.c_longlong), ("LastAccessTime", ctypes.c_longlong),
                            ("LastWriteTime", ctypes.c_longlong), ("ChangeTime", ctypes.c_longlong),
                            ("FileAttributes", wintypes.DWORD)]

            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                           wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
            kernel.CreateFileW.restype = wintypes.HANDLE
            kernel.GetFileInformationByHandleEx.argtypes = [wintypes.HANDLE, ctypes.c_int,
                                                            wintypes.LPVOID, wintypes.DWORD]
            kernel.GetFileInformationByHandleEx.restype = wintypes.BOOL
            kernel.CloseHandle.argtypes = [wintypes.HANDLE]
            handle = kernel.CreateFileW(str(path), 0x80, 0x1 | 0x2 | 0x4, None, 3, 0x80, None)
            if handle == wintypes.HANDLE(-1).value:
                return None
            try:
                info = BasicInfo()
                if not kernel.GetFileInformationByHandleEx(handle, 0, ctypes.byref(info), ctypes.sizeof(info)):
                    return None
                changed = info.ChangeTime
            finally:
                kernel.CloseHandle(handle)
        else:
            changed = stat.st_ctime_ns
        return (stat.st_size, stat.st_mtime_ns, changed, getattr(stat, "st_ino", 0))
    except OSError:
        return None


def build(url: str, file_ids, output: Path, *, progress=None) -> dict:
    """Build a new index directory from explicit IDs using bounded DB batches."""
    output = Path(output)
    if output.exists():
        raise FileExistsError(output)
    ids = np.asarray(sorted(set(map(int, file_ids))), dtype=np.int64)
    if not len(ids):
        raise ValueError("No candidate IDs supplied")
    output.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=f".{output.name}-", dir=output.parent))
    try:
        ids_path, matrices_path = work / "file-ids-i64.npy", work / "shape-matrices-f64.npy"
        vectors_path = work / "feature-vectors-f32.npy"
        photometry_path, feature_path = work / "photometry-sha256-s64.npy", work / "feature-sha256-s64.npy"
        np.save(ids_path, ids, allow_pickle=False)
        matrices = np.lib.format.open_memmap(matrices_path, mode="w+", dtype=np.float64,
                                             shape=(len(ids), *SHAPE))
        vectors = np.lib.format.open_memmap(vectors_path, mode="w+", dtype=np.float32,
                                            shape=(len(ids), len(C_GRID) * len(GAMMA_GRID)))
        photo_hashes = np.lib.format.open_memmap(photometry_path, mode="w+", dtype="S64", shape=(len(ids),))
        feature_hashes = np.lib.format.open_memmap(feature_path, mode="w+", dtype="S64", shape=(len(ids),))
        count = 0
        with psycopg.connect(url, connect_timeout=10,
                             options="-c default_transaction_read_only=on -c statement_timeout=120000") as conn:
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
                cur.execute("SHOW transaction_read_only")
                if cur.fetchone()[0] != "on":
                    raise RuntimeError("Index build requires a read-only transaction")
                for start in range(0, len(ids), BUILD_BATCH):
                    batch = ids[start:start + BUILD_BATCH].tolist()
                    cur.execute("""
                        SELECT p.file_id, p.data, encode(sha256(convert_to(p.data::text, 'UTF8')), 'hex'),
                               s.feature_digest, s.vector
                        FROM photolab.photometries p
                        LEFT JOIN photolab.feature_sets s
                          ON s.file_id=p.file_id AND s.algorithm_version=%s
                        WHERE p.file_id=ANY(%s) ORDER BY p.file_id
                    """, (FEATURE_VERSION, batch))
                    rows = cur.fetchall()
                    by_id = {int(row[0]): row[1:] for row in rows}
                    for file_id in batch:
                        row = by_id.get(file_id)
                        if row is None:
                            raise ValueError(f"Missing photometry {file_id}")
                        data, data_sha, feature_digest, vector = row
                        item = photometry_from_data(data)
                        matrix = shape_matrix(item)
                        feature = build_feature(item, sampled_shape=matrix)
                        if (not feature_digest or feature.digest != feature_digest.strip() or vector is None or
                                not np.array_equal(feature.vector, np.asarray(vector, dtype=np.float32))):
                            raise ValueError(f"Feature/schema mismatch for file {file_id}")
                        pos = count
                        matrices[pos] = matrix
                        vectors[pos] = feature.vector
                        photo_hashes[pos] = data_sha.encode("ascii")
                        feature_hashes[pos] = feature.digest.encode("ascii")
                        count += 1
                    if progress:
                        progress(count, len(ids))
        if count != len(ids):
            raise ValueError("Not every requested ID was indexed")
        arrays = (matrices, vectors, photo_hashes, feature_hashes)
        for array in arrays:
            array.flush()
            array._mmap.close()
        del array, arrays
        del matrices, vectors, photo_hashes, feature_hashes
        files = (ids_path, matrices_path, vectors_path, photometry_path, feature_path)
        manifest = {
            "format": FORMAT, "dtype": "float64", "shape_per_item": list(SHAPE),
            "orientation": "C_GRID rows, GAMMA_GRID columns", "feature_version": FEATURE_VERSION,
            "parser_digest": _parser_digest(), "c_grid": list(map(float, C_GRID)),
            "gamma_grid": list(map(float, GAMMA_GRID)), "ids_count": len(ids),
            "files": {p.name: {"bytes": p.stat().st_size, "sha256": _sha(p)} for p in files},
        }
        manifest_path = work / "manifest.json"
        manifest_path.write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n", encoding="utf-8")
        # Publish a complete immutable version atomically; never overwrite existing data.
        for attempt in range(8):
            try:
                os.replace(work, output)
                break
            except PermissionError:
                if attempt == 7:
                    raise
                time.sleep(0.1 * (attempt + 1))
        pointer_tmp = output.parent / f".CURRENT-{os.getpid()}"
        pointer_tmp.write_text(output.name + "\n", encoding="utf-8")
        os.replace(pointer_tmp, output.parent / "CURRENT")
        return manifest
    except BaseException:
        # Keep a partial build for diagnosis/resume safety; it is never referenced by CURRENT.
        raise


class NumericPhotometryIndex:
    """Open one immutable version and return validated matrices or a classic fallback."""
    def __init__(self, directory: Path):
        self.directory = Path(directory)
        self.last_error = None
        self._verified_states = {}

    def _active_directory(self):
        pointer = self.directory / "CURRENT"
        if not pointer.exists():
            return self.directory, None
        name = pointer.read_text(encoding="utf-8").strip()
        if not name or Path(name).name != name:
            raise ValueError("Invalid numeric index version pointer")
        return self.directory / name, pointer.read_bytes()

    def _open(self):
        version_dir, pointer_bytes = self._active_directory()
        manifest_bytes = (version_dir / "manifest.json").read_bytes()
        manifest = json.loads(manifest_bytes.decode("utf-8"))
        if (manifest.get("format") != FORMAT or manifest.get("dtype") != "float64" or
                manifest.get("shape_per_item") != list(SHAPE) or
                manifest.get("feature_version") != FEATURE_VERSION or
                manifest.get("parser_digest") != _parser_digest() or
                manifest.get("c_grid") != list(map(float, C_GRID)) or
                manifest.get("gamma_grid") != list(map(float, GAMMA_GRID))):
            raise ValueError("Numeric photometry index version mismatch")
        states_before = {}
        for name, info in manifest["files"].items():
            path = version_dir / name
            if (path.name != name or path.is_symlink() or
                    path.resolve().parent != version_dir.resolve() or
                    path.stat().st_size != info["bytes"]):
                raise ValueError("Numeric photometry index integrity failure")
            state = _file_state(path)
            states_before[name] = state
            cache_key = (str(version_dir.resolve()), name, state)
            if state is None or cache_key not in self._verified_states:
                if _sha(path) != info["sha256"]:
                    raise ValueError("Numeric photometry index integrity failure")
                if state is not None:
                    self._verified_states[cache_key] = info["sha256"]
                    if len(self._verified_states) > 32:
                        self._verified_states.clear()
        ids = np.load(version_dir / "file-ids-i64.npy", mmap_mode="r", allow_pickle=False)
        matrices = np.load(version_dir / "shape-matrices-f64.npy", mmap_mode="r", allow_pickle=False)
        vectors = np.load(version_dir / "feature-vectors-f32.npy", mmap_mode="r", allow_pickle=False)
        photo_hashes = np.load(version_dir / "photometry-sha256-s64.npy", mmap_mode="r", allow_pickle=False)
        feature_hashes = np.load(version_dir / "feature-sha256-s64.npy", mmap_mode="r", allow_pickle=False)
        n = int(manifest["ids_count"])
        if (ids.shape != (n,) or matrices.shape != (n, *SHAPE) or matrices.dtype != np.float64 or
                vectors.shape != (n, len(C_GRID) * len(GAMMA_GRID)) or vectors.dtype != np.float32 or
                photo_hashes.shape != (n,) or feature_hashes.shape != (n,) or
                (n > 1 and np.any(ids[1:] <= ids[:-1]))):
            raise ValueError("Numeric photometry index shape or ID map mismatch")
        states_after = {name: _file_state(version_dir / name) for name in manifest["files"]}
        if (states_before != states_after or
                (version_dir / "manifest.json").read_bytes() != manifest_bytes or
                (pointer_bytes is not None and (self.directory / "CURRENT").read_bytes() != pointer_bytes)):
            raise ValueError("Numeric photometry index changed while opening")
        return (version_dir, pointer_bytes, manifest_bytes, states_after, manifest,
                ids, matrices, vectors, photo_hashes, feature_hashes)

    def rank(self, url, reference: Photometry, file_ids, *, expected=None, allow_rotation=True):
        """Return exact scores; return None if any candidate needs classic fallback."""
        try:
            (version_dir, pointer_bytes, manifest_bytes, states, manifest,
             ids, matrices, vectors, photo_hashes, feature_hashes) = self._open()
            positions = np.searchsorted(ids, np.asarray(file_ids, dtype=np.int64))
            if np.any(positions >= len(ids)) or not np.array_equal(ids[positions], file_ids):
                return None
            with psycopg.connect(url, connect_timeout=10,
                                 options="-c default_transaction_read_only=on -c statement_timeout=120000") as conn:
                with conn.cursor() as cur:
                    cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
                    cur.execute("""
                        SELECT f.id, f.sha256, f.quality_status, p.schema_version,
                               encode(sha256(convert_to(p.data::text, 'UTF8')), 'hex'),
                               s.feature_digest, s.vector,
                               b.manufacturer, b.catalogue_number,
                               p.data->>'filename', p.data->>'manufacturer', p.data->>'catalogue_number'
                        FROM photolab.photometry_files f
                        JOIN photolab.photometries p ON p.file_id=f.id
                        LEFT JOIN photolab.feature_sets s ON s.file_id=f.id AND s.algorithm_version=%s
                        LEFT JOIN LATERAL (
                            SELECT product.metadata->>'manufacturString' AS manufacturer,
                                   product.metadata->>'lumcat' AS catalogue_number
                            FROM photolab.zip_bundle_assets asset
                            JOIN photolab.zip_product_bundles product ON product.id=asset.bundle_id
                            WHERE asset.photometry_file_id=f.id ORDER BY asset.bundle_id LIMIT 1
                        ) b ON TRUE WHERE f.id=ANY(%s)
                    """, (FEATURE_VERSION, list(map(int, file_ids))))
                    live = {int(r[0]): r[1:] for r in cur.fetchall()}
                    if set(live) != set(map(int, file_ids)):
                        return None
                    for file_id, position in zip(file_ids, positions):
                        row = live[int(file_id)]
                        sha, quality, schema, data_sha, feature_digest, vector, manufacturer, catalogue, *_ = row
                        if (data_sha != bytes(photo_hashes[position]).decode("ascii") or
                                feature_digest != bytes(feature_hashes[position]).decode("ascii") or
                                vector is None or not np.array_equal(np.asarray(vector, dtype=np.float32), vectors[position]) or
                                quality not in ("valid", "valid with limitations") or schema != 1):
                            return None
                        if expected is not None:
                            from .ml_catalogue_search import _index_metadata_matches
                            if not _index_metadata_matches((sha, quality, schema, None, feature_digest, vector,
                                                            manufacturer, catalogue), expected[int(file_id)]):
                                raise ValueError("Database record differs from Fourier candidate index")
            # Keep current result labels from small JSONB scalar projections, not full JSONB payloads.
            items = []
            for file_id in file_ids:
                row = live[int(file_id)]
                items.append(SimpleNamespace(
                    filename=row[8] or str(file_id), manufacturer=row[9] or "",
                    catalogue_number=row[10]))
            if ((version_dir / "manifest.json").read_bytes() != manifest_bytes or
                    (pointer_bytes is not None and (self.directory / "CURRENT").read_bytes() != pointer_bytes)):
                return None
            shapes = [matrices[int(pos)] for pos in positions]
            scores = compare_many(reference, items, allow_rotation, candidate_shapes=shapes)
            # A second compact digest read catches concurrent photometry edits during scoring.
            with psycopg.connect(url, connect_timeout=10,
                                 options="-c default_transaction_read_only=on -c statement_timeout=120000") as conn:
                with conn.cursor() as cur:
                    cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
                    cur.execute("SELECT file_id, encode(sha256(convert_to(data::text, 'UTF8')), 'hex') "
                                "FROM photolab.photometries WHERE file_id=ANY(%s)",
                                (list(map(int, file_ids)),))
                    after = dict(cur.fetchall())
            if any(after.get(int(file_id)) != live[int(file_id)][3] for file_id in file_ids):
                return None
            if ((version_dir / "manifest.json").read_bytes() != manifest_bytes or
                    (pointer_bytes is not None and (self.directory / "CURRENT").read_bytes() != pointer_bytes)):
                return None
            states_after = {name: _file_state(version_dir / name) for name in manifest["files"]}
            if states_after != states:
                return None
            if any(state is None for state in states.values()):
                if any(_sha(version_dir / name) != info["sha256"]
                       for name, info in manifest["files"].items()):
                    return None
            return list(zip(map(int, file_ids), scores))
        except (OSError, ValueError, KeyError, TypeError, IndexError, psycopg.Error) as error:
            self.last_error = f"{type(error).__name__}: {error}"
            return None


@lru_cache(maxsize=4)
def configured_index(directory: str):
    """Share only verified immutable-index state across calls, never rankings."""
    return NumericPhotometryIndex(Path(directory))
