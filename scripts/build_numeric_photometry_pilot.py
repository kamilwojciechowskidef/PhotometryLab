"""Build/compare the exact mmap ranking pilot from saved full search pools."""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import statistics
import sys
import time
from pathlib import Path
import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from photolab.database import database_url, load_stored_photometries
from photolab.numeric_photometry_index import NumericPhotometryIndex, build
from photolab.analysis import compare_many


def _pools(paths):
    values = []
    for path in paths:
        result = json.loads(path.read_text(encoding="utf-8"))
        for query in result.get("queries", []):
            pool = query.get("candidate_pool") or []
            if not pool:
                raise ValueError(f"Missing full candidate pool in {path}")
            values.append((int(query["file_id"]), list(dict.fromkeys(map(int, pool)))))
    return values


def _same(a, b):
    return (a.filename == b.filename and a.rotation_deg == b.rotation_deg and
            a.rmse.hex() == b.rmse.hex() and a.cosine.hex() == b.cosine.hex())


def _peak_rss_bytes():
    if os.name == "nt":
        from ctypes import wintypes
        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        process = ctypes.windll.kernel32.GetCurrentProcess()
        if ctypes.windll.psapi.GetProcessMemoryInfo(process, ctypes.byref(counters), counters.cb):
            return int(counters.PeakWorkingSetSize)
        return None
    try:
        import resource
        value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return int(value if os.uname().sysname == "Darwin" else value * 1024)
    except (ImportError, AttributeError):
        return None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument("--search-results", type=Path, nargs="+", required=True)
    parser.add_argument("--index-root", type=Path, required=True)
    parser.add_argument("--build", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    connect = psycopg.connect
    def connect_read_only(*values, **kwargs):
        options = kwargs.get("options", "")
        kwargs["options"] = (options + " -c default_transaction_read_only=on").strip()
        return connect(*values, **kwargs)
    psycopg.connect = connect_read_only
    searches = _pools(args.search_results)
    ids = sorted({file_id for _, pool in searches for file_id in pool})
    url = database_url(args.env_file)
    build_seconds = None
    if args.build:
        build_started = time.perf_counter()
        manifest = build(url, ids, args.index_root / f"pilot-{time.strftime('%Y%m%d-%H%M%S')}",
                         progress=lambda done, total: print(f"indexed={done}/{total}", flush=True))
        build_seconds = time.perf_counter() - build_started
    else:
        version_name = (args.index_root / "CURRENT").read_text(encoding="utf-8").strip()
        manifest = json.loads((args.index_root / version_name / "manifest.json").read_text(encoding="utf-8"))
    indexed_bytes = sum(item["bytes"] for item in manifest["files"].values())
    index = NumericPhotometryIndex(args.index_root)
    rows = []
    for query_id, pool in searches:
        reference = load_stored_photometries(url, [query_id]).get(query_id)
        if reference is None:
            raise ValueError(f"Missing reference photometry {query_id}")
        classic_times, numeric_times = [], []
        classic, accelerated = None, None
        for repetition in range(3):
            start = time.perf_counter()
            candidates = load_stored_photometries(url, pool)
            if list(candidates) != pool:
                if candidates.keys() != set(pool):
                    raise ValueError(f"Incomplete classical candidate pool for {query_id}")
                candidates = {key: candidates[key] for key in pool}
            scores = compare_many(reference, list(candidates.values()), True)
            classic = list(zip(pool, scores))
            classic_times.append(time.perf_counter() - start)
            start = time.perf_counter()
            accelerated = index.rank(url, reference, pool, allow_rotation=True)
            numeric_times.append(time.perf_counter() - start)
            if accelerated is None:
                raise ValueError("Numeric path fell back; index incomplete, stale or corrupt")
        classic.sort(key=lambda x: (x[1].rmse, -x[1].cosine, x[0]))
        accelerated.sort(key=lambda x: (x[1].rmse, -x[1].cosine, x[0]))
        if len(classic) != len(accelerated) or any(not _same(x[1], y[1]) or x[0] != y[0]
                                                     for x, y in zip(classic, accelerated)):
            raise ValueError(f"Ranking mismatch for query {query_id}")
        rows.append({"query_id": query_id, "pool_size": len(pool),
                     "classical_median_s": statistics.median(classic_times),
                     "numeric_median_s": statistics.median(numeric_times),
                     "classical_cold_s": classic_times[0], "numeric_cold_s": numeric_times[0],
                     "top50_identical": True, "full_order_identical": True,
                     "metrics_bitwise_identical": True})
    report = {"query_count": len(rows), "indexed_unique_ids": len(ids),
              "indexed_bytes": indexed_bytes, "build_seconds_this_run": build_seconds,
              "manifest": manifest, "queries": rows,
              "mean_speedup": statistics.mean(r["classical_median_s"] / r["numeric_median_s"] for r in rows),
              "classical_median_s": statistics.median(r["classical_median_s"] for r in rows),
              "numeric_median_s": statistics.median(r["numeric_median_s"] for r in rows),
              "classical_max_s": max(r["classical_median_s"] for r in rows),
              "numeric_max_s": max(r["numeric_median_s"] for r in rows),
              "peak_rss_bytes": _peak_rss_bytes(),
              "numeric_cold_first_query_s": rows[0]["numeric_cold_s"],
              "numeric_warm_median_s": statistics.median(r["numeric_median_s"] for r in rows[1:])}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"queries": len(rows), "indexed_unique_ids": len(ids),
                      "mean_speedup": report["mean_speedup"],
                      "all_exact": all(r["full_order_identical"] for r in rows)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
