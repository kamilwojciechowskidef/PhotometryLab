import numpy as np
import pytest

from photolab.analysis import C_GRID, GAMMA_GRID, estimated_zonal_lumens, sample, shape_matrix
from photolab.comparison_ui import (angular_error_profile, difference_map,
                                    polar_comparison, section_comparison, zonal_flux_comparison)
from photolab.demo import make_ies
from photolab.models import Photometry
from photolab.parsers import load_photometry


def test_difference_map_matches_aligned_comparison_values():
    reference = load_photometry('reference.ies', make_ies('Reference', 'narrow'))
    candidate = load_photometry('candidate.ies', make_ies('Candidate', 'oval'))
    for absolute in (False, True):
        figure = difference_map(reference, candidate, 90, absolute=absolute)
        ref = sample(reference, C_GRID, GAMMA_GRID, absolute=True) if absolute else shape_matrix(reference)
        cand = sample(candidate, C_GRID, GAMMA_GRID, absolute=True) if absolute else shape_matrix(candidate)
        expected = np.roll(cand, 9, axis=0) - ref
        np.testing.assert_allclose(figure.data[0].z, expected)
        assert figure.data[0].zmin == pytest.approx(-figure.data[0].zmax)
        assert figure.data[0].colorbar.title.text == ('cd' if absolute else 'I / Imax [-]')


def test_absolute_difference_requires_cd_conversion():
    reference = load_photometry('reference.ies', make_ies('Reference', 'narrow'))
    candidate = load_photometry('candidate.ies', make_ies('Candidate', 'oval'))
    candidate.to_cd = None
    with pytest.raises(ValueError, match='conversion to cd'):
        difference_map(reference, candidate, 0, absolute=True)


def test_section_comparison_uses_opposite_planes_after_rotation():
    reference = load_photometry('reference.ies', make_ies('Reference', 'narrow'))
    candidate = load_photometry('candidate.ies', make_ies('Candidate', 'oval'))
    figure = section_comparison(reference, candidate, 90)
    angles = np.r_[-GAMMA_GRID[:0:-1], GAMMA_GRID]
    candidate_values = np.roll(shape_matrix(candidate), 9, axis=0)
    for row, plane in enumerate((0, 9)):
        candidate_trace = next(trace for trace in figure.data
                               if trace.name == 'Candidate' and trace.yaxis == ('y' if row == 0 else 'y2'))
        np.testing.assert_array_equal(candidate_trace.x, angles)
        np.testing.assert_allclose(candidate_trace.y,
                                   np.r_[candidate_values[plane + 18, :0:-1], candidate_values[plane]])
    assert [annotation.text for annotation in figure.layout.annotations] == ['C0–C180', 'C90–C270']


def test_angular_error_profile_known_values_and_rotation(monkeypatch):
    reference = object()
    candidate = object()
    ref_values = np.zeros((len(C_GRID), len(GAMMA_GRID)))
    ref_values[9, 0] = 0.1
    cand_values = np.zeros_like(ref_values)
    cand_values[0, 0] = 0.6
    cand_values[1, 0] = 0.8
    cand_values[0, 1] = 0.3
    monkeypatch.setattr('photolab.comparison_ui.shape_matrix',
                        lambda item: ref_values if item is reference else cand_values)
    figure = angular_error_profile(reference, candidate, 90)
    expected = np.zeros(len(GAMMA_GRID))
    expected[:2] = [np.sqrt((0.5**2 + 0.8**2) / len(C_GRID)), 0.3 / np.sqrt(len(C_GRID))]
    np.testing.assert_array_equal(figure.data[0].x, GAMMA_GRID)
    np.testing.assert_allclose(figure.data[0].y, expected)
    assert figure.layout.yaxis.rangemode == 'tozero'


def _uniform_photometry(name, gamma_end=180, to_cd=1.0):
    gammas = np.arange(0, gamma_end + 1, 10.0)
    return Photometry(name, 'IES', 'Test', name, np.array([0.0]), gammas,
                      np.full((1, len(gammas)), 100.0), 'radial', 'cd', to_cd).validate()


def test_zonal_flux_uniform_intensity_matches_solid_angle():
    item = _uniform_photometry('uniform.ies')
    edges = [0, 30, 60, 90, 120, 150, 180]
    values = estimated_zonal_lumens(item, edges)
    expected = 200 * np.pi * (np.cos(np.deg2rad(edges[:-1])) - np.cos(np.deg2rad(edges[1:])))
    np.testing.assert_allclose(values, expected, rtol=0.001)
    assert values.sum() == pytest.approx(400 * np.pi, rel=0.001)


def test_zonal_chart_omits_unmeasured_upper_hemisphere():
    reference = _uniform_photometry('reference.ies')
    candidate = _uniform_photometry('candidate.ies', gamma_end=90)
    figure = zonal_flux_comparison(reference, candidate)
    assert list(figure.data[0].x) == ['0–30°', '30–60°', '60–90°']
    assert len(figure.data[0].y) == len(figure.data[1].y) == 3
    with pytest.raises(ValueError, match='measured coverage'):
        estimated_zonal_lumens(candidate, [0, 90, 180])
    candidate.to_cd = None
    with pytest.raises(ValueError, match='conversion to cd'):
        zonal_flux_comparison(reference, candidate)


def test_polar_comparison_uses_common_cd_scale_and_native_directions():
    reference = _uniform_photometry('reference.ies')
    candidate = _uniform_photometry('candidate.ies', to_cd=2.0)
    results, figures = polar_comparison(reference, candidate)
    assert [result.peak for result in results] == [100, 200]
    assert [result.unit for result in results] == ['cd', 'cd']
    assert figures[0].layout.polar.radialaxis.range == figures[1].layout.polar.radialaxis.range == (0, 210)
    assert all(len(figure.data) == 4 for figure in figures)
    candidate.to_cd = None
    results, figures = polar_comparison(reference, candidate)
    assert [result.peak for result in results] == [1, 1]
    assert [result.unit for result in results] == ['I / native Imax [-]'] * 2
    assert results[1].axis_cd is None
