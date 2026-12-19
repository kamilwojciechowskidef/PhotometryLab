"""Reproducible comparison algorithms on an aligned C-gamma grid."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np

from .models import Photometry

# Coverage shared by typical 0..90 deg and 0..180 deg reports.
C_GRID = np.arange(0.0, 360.0, 10.0)  # 36 planes
GAMMA_GRID = np.arange(0.0, 90.01, 5.0)  # 19 values

# NumPy 1.24 supports trapz; trapezoid was added in NumPy 2.0.
_trapezoid = np.trapezoid if hasattr(np, "trapezoid") else np.trapz


def sample(item: Photometry, c_angles: np.ndarray, gamma_angles: np.ndarray,
           absolute: bool = False) -> np.ndarray:
    """Interpolate native data without extrapolating missing gamma measurements.

    Returns [C, gamma], using the real symmetry defined in the input format.
    """
    c_angles = np.asarray(c_angles, dtype=float).reshape(-1)
    gamma_angles = np.asarray(gamma_angles, dtype=float).reshape(-1)
    if (gamma_angles.min() < item.gamma_angles[0] - 1e-6 or
            gamma_angles.max() > item.gamma_angles[-1] + 1e-6):
        raise ValueError("The data do not cover the required gamma range. Measurements are not extrapolated.")
    if absolute and item.to_cd is None:
        raise ValueError("No data are available for a reliable conversion to cd.")
    # Interpolation along gamma at native C planes.
    interpolated = np.stack([np.interp(gamma_angles, item.gamma_angles, row)
                             for row in item.intensity])
    azimuth = np.mod(c_angles, 360.0)
    if item.symmetry == "radial":
        result = np.tile(interpolated[0], (len(azimuth), 1))
    else:
        if item.symmetry == "quadrants":
            mod = np.mod(azimuth, 180.0)
            folded = np.minimum(mod, 180.0 - mod)
        elif item.symmetry == "plane0":
            folded = np.minimum(azimuth, 360.0 - azimuth)
        elif item.symmetry == "plane90":
            folded = np.where(azimuth < 90, 180-azimuth, np.where(azimuth > 270, 540-azimuth, azimuth))
        elif item.symmetry == "none":
            folded = azimuth
        else:
            raise ValueError(f"Unknown symmetry: {item.symmetry}")
        if item.symmetry == "none":
            x = np.r_[item.c_angles, item.c_angles[0] + 360.0]
            y = np.vstack([interpolated, interpolated[:1]])
        else:
            x, y = item.c_angles, interpolated
        result = np.stack([np.interp(folded, x, y[:, k]) for k in range(len(gamma_angles))], axis=1)
    return result * (item.to_cd if absolute else 1.0)


def shape_matrix(item: Photometry) -> np.ndarray:
    """Each file is scaled to its own maximum, ignoring lamp flux differences."""
    a = sample(item, C_GRID, GAMMA_GRID)
    maximum = a.max()
    if maximum <= 0:
        raise ValueError("No emission in the lower hemisphere (0–90°).")
    result = a / maximum
    norm = float(np.linalg.norm(result * np.sqrt(_angular_weights())))
    if not np.isfinite(norm) or norm <= 0:
        raise ValueError("Distribution has zero or non-finite weighted norm on the comparison grid.")
    return result


def _angular_weights() -> np.ndarray:
    # Solid-angle weight sin(gamma), normalized over the sampled domain.
    w = np.broadcast_to(np.sin(np.deg2rad(GAMMA_GRID))[None, :], (len(C_GRID), len(GAMMA_GRID)))
    return w / w.sum()


def weighted_shape_vector(item: Photometry, sampled_shape: np.ndarray | None = None) -> np.ndarray:
    """Flattened shape vector weighted by the same solid angle as cosine/RMSE."""
    shape = shape_matrix(item) if sampled_shape is None else sampled_shape
    return shape * np.sqrt(_angular_weights())


@dataclass
class Similarity:
    filename: str
    cosine: float           # [-1, 1], typically [0, 1] for nonnegative intensities
    rmse: float             # lower is better, max-normalized intensities
    rotation_deg: int       # candidate azimuth shift yielding best alignment
    manufacturer: str = ''
    catalogue_number: str | None = None


def compare(reference: Photometry, candidate: Photometry, allow_rotation: bool = True) -> Similarity:
    """Weighted cosine and normalized RMSE. Searches C rotations in steps of 10°."""
    x, y = shape_matrix(reference), shape_matrix(candidate)
    w = _angular_weights()
    nx = np.sqrt(np.sum(w * x*x))
    best: Similarity | None = None
    for shift in (range(len(C_GRID)) if allow_rotation else [0]):
        z = np.roll(y, shift, axis=0)
        nz = np.sqrt(np.sum(w * z*z))
        cos = _clip_cosine(float(np.sum(w * x * z) / (nx * nz)))
        rms = float(np.sqrt(np.sum(w * (x-z)**2)))
        # Choose minimum error, then cosine; stable 0 degree on exact ties.
        result = Similarity(candidate.filename, cos, rms, int(C_GRID[shift]),
                            candidate.manufacturer, candidate.catalogue_number)
        if best is None or (result.rmse < best.rmse - 1e-12) or (
            abs(result.rmse-best.rmse) <= 1e-12 and result.cosine > best.cosine + 1e-12
        ):
            best = result
    assert best is not None
    return best


def _clip_cosine(value: float) -> float:
    """Scalar equivalent of np.clip(value, -1, 1), without array dispatch."""
    if value < -1.0:
        return -1.0
    if value > 1.0:
        return 1.0
    return value


def compare_many(reference: Photometry, candidates: Sequence[Photometry],
                 allow_rotation: bool = True, *,
                 candidate_shapes: Sequence[np.ndarray] | None = None) -> list[Similarity]:
    """Compare a batch while sampling the reference and weights only once.

    Rotation planes are gathered together; per-orientation reductions retain
    ``compare``'s exact NumPy operation shape and stable tie behavior.
    """
    items = list(candidates)
    if not items:
        if candidate_shapes is not None and len(candidate_shapes) != 0:
            raise ValueError("Candidate shape count does not match candidate count.")
        return []
    if candidate_shapes is not None and len(candidate_shapes) != len(items):
        raise ValueError("Candidate shape count does not match candidate count.")
    reference_shape = shape_matrix(reference)
    weights = _angular_weights()
    reference_norm = np.sqrt(np.sum(weights * reference_shape * reference_shape))
    shifts = np.arange(len(C_GRID)) if allow_rotation else np.array([0])
    positions = (np.arange(len(C_GRID))[None, :] - shifts[:, None]) % len(C_GRID)
    results = []
    weighted_reference = weights * reference_shape
    for index, candidate in enumerate(items):
        if candidate_shapes is None:
            candidate_shape = shape_matrix(candidate)
        else:
            candidate_shape = np.asarray(candidate_shapes[index])
            if (candidate_shape.shape != (len(C_GRID), len(GAMMA_GRID))
                    or not np.isfinite(candidate_shape).all()):
                raise ValueError("Invalid precomputed candidate shape.")
        rotated = candidate_shape[positions] if allow_rotation else candidate_shape[None, :, :]
        # Sum each contiguous C-gamma grid independently. Reusing the norm
        # across rotations would change rounding for some orientations.
        norms = np.sqrt(np.sum(weights * rotated * rotated, axis=(1, 2)))
        if np.any(norms <= 0) or not np.isfinite(norms).all():
            raise ValueError("Invalid weighted norm of candidate shape.")
        cosines = np.sum(weighted_reference * rotated, axis=(1, 2)) / (reference_norm * norms)
        errors = np.sqrt(np.sum(weights * (reference_shape - rotated) ** 2, axis=(1, 2)))
        best_rmse: float | None = None
        best_cosine = 0.0
        best_rotation = 0
        # Keep the ordered, tolerance-aware tie rule from compare().
        for shift_index, (rmse, raw_cosine) in enumerate(zip(errors.tolist(), cosines.tolist())):
            cosine = _clip_cosine(raw_cosine)
            if best_rmse is None or rmse < best_rmse - 1e-12 or (
                abs(rmse - best_rmse) <= 1e-12 and cosine > best_cosine + 1e-12
            ):
                best_rmse, best_cosine = rmse, cosine
                best_rotation = int(C_GRID[shifts[shift_index]])
        assert best_rmse is not None
        results.append(Similarity(candidate.filename, best_cosine, best_rmse, best_rotation,
                                  candidate.manufacturer, candidate.catalogue_number))
    return results


def find_similar(reference: Photometry, candidates: Sequence[Photometry],
                 allow_rotation: bool = True) -> list[Similarity]:
    eligible = [candidate for candidate in candidates if candidate.filename != reference.filename]
    results = compare_many(reference, eligible, allow_rotation)
    return sorted(results, key=lambda x: (x.rmse, -x.cosine, x.filename))


def estimated_downward_lumens(item: Photometry) -> float | None:
    """Numerical lower-hemisphere flux from Type-C luminous intensity; not a certified value."""
    if not item.covers_downward or item.to_cd is None:
        return None
    cs = np.arange(0, 361, 5.0)
    gs = np.arange(0, 91, 2.5)
    intensity_cd = sample(item, cs, gs, absolute=True)
    theta = np.deg2rad(gs)
    az = np.deg2rad(cs)
    integrand = intensity_cd * np.sin(theta)[None, :]
    return float(_trapezoid(_trapezoid(integrand, theta, axis=1), az, axis=0))


def estimated_zonal_lumens(item: Photometry, gamma_edges: Sequence[float]) -> np.ndarray:
    """Integrate Type-C intensity over complete C circles in measured gamma zones."""
    edges = np.asarray(gamma_edges, dtype=float)
    if (edges.ndim != 1 or len(edges) < 2 or not np.isfinite(edges).all()
            or np.any(np.diff(edges) <= 0) or edges[0] < 0 or edges[-1] > 180):
        raise ValueError('Provide increasing gamma zone edges from 0 to 180 degrees.')
    if item.to_cd is None:
        raise ValueError('Zonal flux requires a reliable conversion to cd.')
    if edges[0] < item.gamma_angles[0] - 1e-6 or edges[-1] > item.gamma_angles[-1] + 1e-6:
        raise ValueError('Zonal flux requires measured coverage of every requested zone.')
    cs = np.arange(0, 361, 5.0)
    az = np.deg2rad(cs)
    result = []
    for lower, upper in zip(edges[:-1], edges[1:]):
        gs = np.linspace(lower, upper, max(2, int(np.ceil((upper - lower) / 2.5)) + 1))
        theta = np.deg2rad(gs)
        intensity_cd = sample(item, cs, gs, absolute=True)
        integrand = intensity_cd * np.sin(theta)[None, :]
        result.append(float(_trapezoid(_trapezoid(integrand, theta, axis=1), az)))
    return np.asarray(result)


def embedding(items: Sequence[Photometry], clusters: int = 3) -> tuple[np.ndarray, np.ndarray, np.ndarray | None, np.ndarray]:
    """PCA + KMeans on photometry shapes. Optional IsolationForest at n>=8.

    Return XY, cluster labels, anomaly flags or None, explained variance ratio.
    Machine learning is exploratory; no performance claims on synthetic sample data.
    """
    if len(items) < 3:
        raise ValueError("ML analysis requires at least 3 luminaires.")
    from sklearn.decomposition import PCA
    from sklearn.cluster import KMeans
    from sklearn.ensemble import IsolationForest
    x = np.array([weighted_shape_vector(item).flatten() for item in items])
    pca = PCA(n_components=2, random_state=42)
    xy = pca.fit_transform(x)
    k = min(max(2, clusters), len(items)-1)
    labels = KMeans(n_clusters=k, n_init=10, random_state=42).fit_predict(x)
    anomalies = None
    if len(items) >= 8:
        anomalies = IsolationForest(n_estimators=100, contamination=0.15,
                                    random_state=42).fit_predict(x) == -1
    return xy, labels, anomalies, pca.explained_variance_ratio_
