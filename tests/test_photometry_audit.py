import numpy as np
import pytest

from photolab.analysis import (C_GRID, GAMMA_GRID, compare, estimated_zonal_lumens,
                               sample, shape_matrix, weighted_shape_vector)
from photolab.models import Photometry


def radial(name, values, to_cd=1):
    return Photometry(name, 'test', 'm', 'n', np.array([0.]), np.array([0., 90., 180.]),
                      np.array([values]), 'radial', 'cd', to_cd).validate()


def test_weighted_rmse_and_cosine_against_independent_sum():
    a = radial('a', [10., 5., 5.])
    b = radial('b', [5., 10., 10.])
    gamma = np.arange(0., 91., 5.)
    x = np.interp(gamma, [0., 90.], [1., .5])
    y = np.interp(gamma, [0., 90.], [.5, 1.])
    weights = np.sin(np.deg2rad(gamma))
    weights /= weights.sum()
    result = compare(a, b, allow_rotation=False)
    assert result.rmse == pytest.approx(np.sqrt(np.sum(weights * (x-y)**2)))
    assert result.cosine == pytest.approx(np.sum(weights*x*y) /
                                          np.sqrt(np.sum(weights*x*x)*np.sum(weights*y*y)))
    assert shape_matrix(a).max() == 1


def test_interpolation_wraps_azimuth_and_interpolates_gamma():
    item = Photometry('a', 'test', 'm', 'n', np.array([0., 180.]),
                      np.array([0., 90.]), np.array([[10., 20.], [30., 40.]]),
                      'none', 'cd', 1).validate()
    result = sample(item, np.array([90., 270., 360.]), np.array([45.]))[:, 0]
    assert result == pytest.approx([25., 25., 15.])


def test_uniform_flux_zones_and_unavailable_absolute_scale():
    item = radial('uniform', [100., 100., 100.], to_cd=2)
    zones = estimated_zonal_lumens(item, [0., 90., 180.])
    assert zones == pytest.approx([400*np.pi, 400*np.pi], rel=0.001)
    with pytest.raises(ValueError, match='conversion'):
        estimated_zonal_lumens(radial('relative', [1., 1., 1.], to_cd=None), [0., 90.])


def test_shape_contract_matches_legacy_formula_for_rotations_and_small_values():
    rng = np.random.default_rng(42)
    gamma = np.array([0., 30., 60., 90.])
    weights = np.broadcast_to(np.sin(np.deg2rad(GAMMA_GRID)), (36, 19))
    weights = weights / weights.sum()
    for scale in (1e-100, 1., 1e100):
        raw = scale * rng.uniform(.01, 1., size=(36, len(gamma)))
        for shift in (0, 1, 17, 35):
            item = Photometry('a', 'test', 'm', 'n', C_GRID, gamma,
                              np.roll(raw, shift, axis=0), 'none', 'cd', 1).validate()
            legacy = sample(item, C_GRID, GAMMA_GRID)
            legacy /= legacy.max()
            assert np.any(legacy * weights > 0)  # Previous admission check.
            np.testing.assert_array_equal(weighted_shape_vector(item), legacy * np.sqrt(weights))
