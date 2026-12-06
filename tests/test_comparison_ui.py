import numpy as np
import pytest

from photolab.analysis import C_GRID, GAMMA_GRID, sample, shape_matrix
from photolab.comparison_ui import difference_map, section_comparison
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
