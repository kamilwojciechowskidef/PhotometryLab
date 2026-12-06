import numpy as np
import pytest

from photolab.analysis import C_GRID, GAMMA_GRID, sample, shape_matrix
from photolab.comparison_ui import difference_map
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
