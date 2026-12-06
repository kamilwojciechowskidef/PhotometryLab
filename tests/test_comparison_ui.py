import numpy as np
import pytest

from photolab.analysis import C_GRID, GAMMA_GRID, sample, shape_matrix
from photolab.comparison_ui import angular_error_profile, difference_map, section_comparison
from photolab.demo import make_ies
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
