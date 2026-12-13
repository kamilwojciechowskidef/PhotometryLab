"""A/B benchmark for scalar cosine clipping in compare_many."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import statistics
import sys
from pathlib import Path
from time import perf_counter

import numpy as np


def _peak_working_set_bytes():
    if sys.platform != 'win32':
        return None
    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [('cb', wintypes.DWORD), ('PageFaultCount', wintypes.DWORD),
                    ('PeakWorkingSetSize', ctypes.c_size_t), ('WorkingSetSize', ctypes.c_size_t),
                    ('QuotaPeakPagedPoolUsage', ctypes.c_size_t), ('QuotaPagedPoolUsage', ctypes.c_size_t),
                    ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t), ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
                    ('PagefileUsage', ctypes.c_size_t), ('PeakPagefileUsage', ctypes.c_size_t)]

    values = Counters(); values.cb = ctypes.sizeof(values)
    kernel = ctypes.WinDLL('kernel32'); psapi = ctypes.WinDLL('psapi')
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(Counters), wintypes.DWORD]
    if not psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(values), values.cb):
        return None
    return int(values.PeakWorkingSetSize)


def _percentile(values, q):
    return sorted(values)[max(0, math.ceil(len(values) * q) - 1)]


def _digest(results):
    packed = [(item.rmse.hex(), item.cosine.hex(), item.rotation_deg) for item in results]
    return hashlib.sha256(json.dumps(packed, separators=(',', ':')).encode()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidates', type=int, default=1200)
    parser.add_argument('--iterations', type=int, default=7)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.candidates < 1 or args.iterations < 3:
        parser.error('Use at least one candidate and three iterations.')

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from dataclasses import replace
    from photolab.analysis import C_GRID, GAMMA_GRID, _angular_weights, compare_many
    from photolab.demo import make_ies
    from photolab.parsers import load_photometry
    import photolab.analysis as analysis

    reference = load_photometry('reference.ies', make_ies('reference', 'narrow'))
    generator = np.random.default_rng(args.seed)
    shapes = [generator.random((len(C_GRID), len(GAMMA_GRID))) for _ in range(args.candidates)]
    items = [replace(reference, filename=f'candidate-{index}.ies') for index in range(args.candidates)]
    scalar_clip = analysis._clip_cosine

    variants = {
        'numpy_clip': lambda value: float(np.clip(value, -1.0, 1.0)),
        'scalar_branch': scalar_clip,
    }
    reports = {}
    reference_digest = None
    for name, clip in variants.items():
        analysis._clip_cosine = clip
        samples = []
        output = None
        for iteration in range(args.iterations + 1):
            started = perf_counter()
            output = compare_many(reference, items, True, candidate_shapes=shapes)
            elapsed = perf_counter() - started
            if iteration:
                samples.append(elapsed)
        digest = _digest(output)
        if reference_digest is None:
            reference_digest = digest
        reports[name] = {
            'median_seconds': statistics.median(samples),
            'p95_seconds': _percentile(samples, .95),
            'max_seconds': max(samples), 'samples_seconds': samples,
            'result_sha256': digest,
        }
    analysis._clip_cosine = scalar_clip
    weights = _angular_weights()
    reference_shape = analysis.shape_matrix(reference)
    weighted_reference = weights * reference_shape
    dot_variants = {'recompute_reference_product': [], 'reuse_weighted_reference': []}
    dot_outputs = {}
    for name in dot_variants:
        samples = []
        result_values = None
        for iteration in range(4):
            started = perf_counter()
            values = []
            if name == 'reuse_weighted_reference':
                for shape in shapes:
                    for shift in range(36):
                        rotated = np.roll(shape, shift, axis=0)
                        values.append(float(np.sum(weighted_reference * rotated)))
            else:
                for shape in shapes:
                    for shift in range(36):
                        rotated = np.roll(shape, shift, axis=0)
                        values.append(float(np.sum(weights * reference_shape * rotated)))
            elapsed = perf_counter() - started
            if iteration:
                samples.append(elapsed)
            result_values = values
        dot_variants[name] = {
            'median_seconds': statistics.median(samples),
            'p95_seconds': _percentile(samples, .95),
            'max_seconds': max(samples), 'samples_seconds': samples,
        }
        dot_outputs[name] = result_values

    norm_difference_count = 0
    cosine_difference_count = 0
    for shape in shapes:
        reused_norm = np.sqrt(np.sum(weights * shape * shape))
        for shift in range(36):
            rotated = np.roll(shape, shift, axis=0)
            current_norm = np.sqrt(np.sum(weights * rotated * rotated))
            if current_norm != reused_norm:
                norm_difference_count += 1
            numerator = np.sum(weighted_reference * rotated)
            if analysis._clip_cosine(float(numerator / current_norm)) != analysis._clip_cosine(
                    float(numerator / reused_norm)):
                cosine_difference_count += 1
    report = {
        'checkout_sha': __import__('subprocess').check_output(
            ['git', 'rev-parse', 'HEAD'], text=True).strip(),
        'checkout_dirty': bool(__import__('subprocess').check_output(
            ['git', 'status', '--porcelain'], text=True).strip()),
        'configuration': {'candidates': args.candidates, 'rotations': 36,
                          'grid': [36, 19], 'iterations_per_variant': args.iterations,
                          'seed': args.seed},
        'environment': {'python': platform.python_version(), 'platform': platform.platform(),
                        'numpy': np.__version__},
        'bitwise_results_equal': reports['numpy_clip']['result_sha256'] ==
                                 reports['scalar_branch']['result_sha256'],
        'weighted_reference_outputs_bitwise_equal': dot_outputs['recompute_reference_product'] ==
                                                     dot_outputs['reuse_weighted_reference'],
        'weighted_reference_variants': dot_variants,
        'rotation_norm_reuse_probe': {
            'different_rotation_norms': norm_difference_count,
            'different_cosine_values': cosine_difference_count,
            'tested_rotations': args.candidates * 36,
        },
        'peak_working_set_bytes': _peak_working_set_bytes(),
        'variants': reports,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: value for key, value in report.items() if key != 'variants'}, indent=2))
    for name, result in reports.items():
        print(name, json.dumps({key: result[key] for key in ('median_seconds', 'p95_seconds',
                                                              'max_seconds', 'result_sha256')}))


if __name__ == '__main__':
    main()
