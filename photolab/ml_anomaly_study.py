"""Grouped, reproducible evaluation of outlier detectors on photometric shapes."""
from __future__ import annotations

import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor

from .analysis import GAMMA_GRID
from .ml_fourier_pca import fourier_magnitude

SEED = 20261215
CORRUPTION_TYPES = ('local_jump', 'noise', 'dropout', 'angular_inconsistency')


def corrupt(vector: np.ndarray, kind: str, severity: int, rng: np.random.Generator) -> np.ndarray:
    """Return a modified weighted shape; never mutates the source vector."""
    if kind not in CORRUPTION_TYPES or severity not in (1, 2, 3):
        raise ValueError('Unknown corruption or severity')
    source = np.asarray(vector, dtype=np.float32)
    if source.shape != (684,) or not np.isfinite(source).all():
        raise ValueError('Expected one finite 684D weighted shape')
    weights = np.sqrt(np.sin(np.deg2rad(GAMMA_GRID))).astype(np.float32)
    intensity = np.divide(source.reshape(36, 19), weights[None, :], out=np.zeros((36, 19), np.float32), where=weights[None, :] > 1e-6)
    x = intensity.copy()
    if kind == 'local_jump':
        c, g = int(rng.integers(0, 36)), int(rng.integers(3, 17))
        c_width, g_width = (1, 1) if severity == 1 else ((2, 2) if severity == 2 else (3, 3))
        x[np.arange(c-c_width, c+c_width+1) % 36, max(1,g-g_width):min(19,g+g_width+1)] *= (1.5, 2.5, 4.0)[severity-1]
    elif kind == 'noise':
        x += rng.normal(0, (0.025, 0.06, 0.12)[severity-1], x.shape).astype(np.float32)
    elif kind == 'dropout':
        c, g = int(rng.integers(0, 36)), int(rng.integers(3, 16))
        cw, gw = ((1, 2), (3, 4), (6, 6))[severity-1]
        x[np.arange(c-cw, c+cw+1) % 36, max(1,g-gw):min(19,g+gw+1)] = 0
    else:
        start = int(rng.integers(0, 36)); width = (2, 5, 9)[severity-1]
        shift = (1, 3, 6)[severity-1]
        rows = (np.arange(start, start+width) % 36)
        x[rows] = np.roll(x[rows], shift, axis=0)
    x = np.maximum(x, 0)
    maximum = float(x.max())
    if not np.isfinite(maximum) or maximum <= 0:
        raise ValueError('Corruption removed all emission')
    x /= maximum
    return (x * weights[None, :]).reshape(-1).astype(np.float32)


def representations(weighted: np.ndarray, *, train_count: int, seed=SEED):
    """Fit PCA bases on normal training roots only; transform all provided rows."""
    from sklearn.decomposition import PCA
    x = np.asarray(weighted, dtype=np.float32)
    if x.ndim != 2 or x.shape[1] != 684 or not np.isfinite(x).all():
        raise ValueError('Expected a finite N x 684 matrix')
    if not 2 <= train_count <= len(x):
        raise ValueError('Invalid normal training count')
    fourier = fourier_magnitude(x)
    return {'weighted684': x,
            'pca32': PCA(32, svd_solver='randomized', random_state=seed).fit(x[:train_count]).transform(x).astype(np.float32),
            'fourier_pca32': PCA(32, svd_solver='randomized', random_state=seed).fit(fourier[:train_count]).transform(fourier).astype(np.float32)}


def fit_detector(method: str, x: np.ndarray, *, seed=SEED, lof_mode='novelty'):
    if method == 'isolation_forest':
        return IsolationForest(n_estimators=200, contamination='auto', random_state=seed, n_jobs=1).fit(x)
    if method == 'lof' and lof_mode == 'novelty':
        return LocalOutlierFactor(n_neighbors=20, novelty=True, contamination='auto', n_jobs=1).fit(x)
    if method == 'lof' and lof_mode == 'outlier':
        return LocalOutlierFactor(n_neighbors=20, novelty=False, contamination='auto', n_jobs=1).fit(x)
    raise ValueError('Unknown detector or LOF mode')


def anomaly_scores(model, method: str, x: np.ndarray, *, lof_mode='novelty'):
    if method == 'isolation_forest':
        return -model.score_samples(x)
    if lof_mode == 'novelty':
        return -model.score_samples(x)
    raise ValueError('LOF outlier mode scores only its fitted observations')
