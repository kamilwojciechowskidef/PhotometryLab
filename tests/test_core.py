import numpy as np
import pytest

from photolab.parsers import load_photometry, PhotometryError
from photolab.demo import make_ies, make_ldt
from photolab.analysis import (C_GRID, GAMMA_GRID, compare, compare_many, embedding,
                               estimated_downward_lumens, sample, shape_matrix)
from photolab.models import Photometry
from photolab.quality import assess_quality, rejected_file_report


def read_ies(kind="narrow"):
    return load_photometry(f"{kind}.ies", make_ies(kind, kind))


def test_axis_only_distribution_is_not_comparison_ready():
    item = load_photometry('axis.ldt', make_ldt_with_c_symmetry(
        1, [0], [0, 5, 90], [[100, 0, 0]]))
    report = assess_quality(item)
    assert not report.comparison_ready
    with pytest.raises(ValueError, match='weighted norm'):
        compare(item, item)


def make_ldt_with_c_symmetry(isym, c_angles, gamma_angles, intensities):
    """Minimal LDT: consecutive intensity rows are read by the parser."""
    lines = ["TEST", "1", str(isym), str(len(c_angles)), "0", str(len(gamma_angles)), "0",
             "report", "luminaire", "number", "file", "date",
             "0", "0", "0", "0", "0", "0", "0", "0", "0", "0", "0", "1", "0", "1",
             "1", "LED", "1000", "4000", "80", "10"]
    lines.extend("0" for _ in range(10))
    lines.extend(str(value) for value in c_angles)
    lines.extend(str(value) for value in gamma_angles)
    lines.extend(str(value) for row in intensities for value in row)
    return ("\n".join(lines) + "\n").encode("ascii")


def test_read_ies_and_symmetry():
    item = read_ies("oval")
    assert item.format.startswith("IES")
    assert item.unit == "cd"
    assert len(item.c_angles) == 36  # 360º duplicate removed
    a = sample(item, np.array([0, 90, 180]), np.array([0, 45, 90]))
    assert a.shape == (3, 3)
    assert np.isclose(a[0, 0], a[1, 0], atol=1e-4)


def test_ldt_radial_and_units():
    item = load_photometry("demo.ldt", make_ldt("Downlight", "wide", 3500))
    assert item.unit == "cd/klm"
    assert item.to_cd == pytest.approx(3.5)
    cs = np.array([0., 110., 270.])
    a = sample(item, cs, np.array([0., 30., 90.]), absolute=True)
    assert np.allclose(a[0], a[1])
    assert a[0, 0] == pytest.approx(620, rel=0.01)


def test_same_shape_in_ies_and_ldt():
    ies = read_ies("narrow")
    ldt = load_photometry("lamp.ldt", make_ldt("Spot", "narrow", 3500))
    r = compare(ies, ldt)
    assert r.cosine > 0.99999
    assert r.rmse < 0.0001


def test_similar_beats_different():
    a = read_ies("narrow")
    b = read_ies("narrow_similar")
    c = read_ies("wide")
    assert compare(a, b).rmse < compare(a, c).rmse
    assert compare(a, b).cosine > compare(a, c).cosine


def test_ies_invalid_tilt_and_type():
    data = make_ies("Test", "narrow")
    with pytest.raises(PhotometryError, match="TILT=NONE"):
        load_photometry("x.ies", data.replace(b"TILT=NONE", b"TILT=INCLUDE"))
    with pytest.raises(PhotometryError, match="Type C"):
        load_photometry("x.ies", data.replace(b"19 37 1 2", b"19 37 2 2"))


def test_unsupported_ies_type_keeps_parser_status():
    data = make_ies("Test", "narrow").replace(b"19 37 1 2", b"19 37 2 2")
    with pytest.raises(PhotometryError) as caught:
        load_photometry("x.ies", data)
    assert rejected_file_report("x.ies", caught.value).status == "unsupported"


def test_missing_ies_section_keeps_incomplete_status():
    with pytest.raises(PhotometryError) as caught:
        load_photometry("x.ies", b"IESNA91\n")
    assert rejected_file_report("x.ies", caught.value).status == "incomplete"


def test_broken_data_rejected():
    with pytest.raises(PhotometryError):
        load_photometry("bad.ies", b"IESNA:LM-63-2002\nTILT=NONE\n1 2 3\n")
    with pytest.raises(PhotometryError):
        load_photometry("bad.ldt", b"broken\n")
    with pytest.raises(PhotometryError):
        load_photometry("bad.exe", b"123")


def test_no_extrapolation():
    item = read_ies("narrow")
    with pytest.raises(ValueError, match="not extrapolated"):
        sample(item, C_GRID, np.array([-5, 0, 90]))


def test_isym_quadrant_and_plane90():
    base = read_ies("oval")
    # Manually specified distributions test mirror rules independently of file IO.
    quadrant = Photometry("q", "test", "m", "n", np.array([0, 90]),
                          np.array([0, 90]), np.array([[10, 2], [6, 2]]), "quadrants", "cd", 1).validate()
    arr = sample(quadrant, np.array([30, 150, 210, 330]), np.array([0, 90]))
    assert np.allclose(arr[0], arr[1])
    assert np.allclose(arr[1], arr[2])
    assert np.allclose(arr[2], arr[3])
    plane90 = Photometry("p", "test", "m", "n", np.array([90, 180, 270]),
                         np.array([0, 90]), np.array([[5, 2], [8, 2], [4, 2]]), "plane90", "cd", 1).validate()
    arr = sample(plane90, np.array([60, 120, 240, 300]), np.array([0, 90]))
    assert np.allclose(arr[0], arr[1])
    assert np.allclose(arr[2], arr[3])


def test_ldt_isym_plane90_preserves_descending_file_order():
    # EULUMDAT Isym=3 stores planes in the C=270° ... 90° order.
    data = make_ldt_with_c_symmetry(
        3, [0, 90, 180, 270], [0, 90], [[270, 27], [180, 18], [90, 9]],
    )
    item = load_photometry("plane90.ldt", data)
    assert np.array_equal(item.c_angles, [90, 180, 270])
    assert np.array_equal(item.intensity, [[90, 9], [180, 18], [270, 27]])


@pytest.mark.parametrize(
    ("isym", "c_angles", "intensities"),
    [
        (2, [0, 90, 170, 350], [[1, 1], [2, 2], [3, 3]]),
        (3, [0, 90, 180, 260], [[1, 1], [2, 2], [3, 3]]),
        (4, [0, 30, 60, 80], [[1, 1], [2, 2], [3, 3], [4, 4]]),
    ],
)
def test_ldt_symmetry_rejects_missing_boundary_c_plane(isym, c_angles, intensities):
    data = make_ldt_with_c_symmetry(isym, c_angles, [0, 90], intensities)
    with pytest.raises(PhotometryError, match="incomplete C-angle range"):
        load_photometry("incomplete.ldt", data)


def test_uniform_downward_hemisphere_flux():
    item = Photometry("uniform", "test", "a", "b", np.array([0.]),
                     np.array([0., 90., 180.]), np.array([[100., 100., 100.]]),
                     "radial", "cd", 1).validate()
    assert estimated_downward_lumens(item) == pytest.approx(2*np.pi*100, rel=0.001)


def test_ml_shapes():
    from photolab.demo import samples
    items = [load_photometry(name, val) for name, val in samples().items()]
    xy, labels, anomalies, var = embedding(items, clusters=3)
    assert xy.shape == (8, 2)
    assert len(set(labels)) == 3
    assert anomalies.shape == (8,)
    assert (var > 0).all()


def test_rotation_invariant_comparison():
    cs = np.arange(0, 360, 10)
    g = np.array([0., 45., 90.])
    # Shape changes with both C angle and gamma: meaningful azimuth shift.
    def values(angles):
        a = np.deg2rad(angles)
        return 5 + 20 * (1 + np.cos(a[:,None])) * np.array([1, 0.7, 0.2])[None, :]
    source = Photometry('a.ies', 'test', 'a', 'b', cs, g, values(cs), 'none', 'cd', 1).validate()
    turned = Photometry('b.ies', 'test', 'a', 'b', cs, g, values((cs-90)%360), 'none', 'cd', 1).validate()
    fixed = compare(source, turned, allow_rotation=False)
    free = compare(source, turned, allow_rotation=True)
    assert fixed.rmse > 0.05
    assert free.rmse < 1e-12
    assert free.rotation_deg == 270


def test_compare_many_matches_single_comparisons_and_tie_rules():
    cs = np.arange(0, 360, 10)
    gamma = np.array([0., 45., 90.])
    values = 5 + 20 * (1 + np.cos(np.deg2rad(cs[:, None]))) * np.array([1, 0.7, 0.2])[None, :]
    reference = Photometry('reference', 'test', 'a', 'b', cs, gamma, values,
                           'none', 'cd', 1).validate()
    rotated = Photometry('rotated', 'test', 'a', 'b', cs,
                         gamma, np.roll(values, 9, axis=0), 'none', 'cd', 1).validate()
    candidates = [reference, rotated, rotated]
    batched = compare_many(reference, candidates)
    scalar = [compare(reference, item) for item in candidates]
    assert [(item.rmse, item.cosine, item.rotation_deg) for item in batched] == [
        (item.rmse, item.cosine, item.rotation_deg) for item in scalar
    ]
    assert batched[1].rotation_deg == 270
    assert [item.rotation_deg for item in compare_many(reference, candidates, False)] == [0, 0, 0]
    assert compare_many(reference, []) == []


def test_compare_many_batched_reductions_match_scalar_bit_for_bit():
    rng = np.random.default_rng(20261212)
    c_angles = np.arange(0., 360., 10.)
    gamma = np.arange(0., 91., 5.)
    reference = Photometry('reference', 'test', 'Maker', 'R', c_angles, gamma,
                           rng.random((36, 19)), 'none', 'cd', 1).validate()
    candidates = []
    for number in range(19):
        values = rng.random((36, 19))
        if number in (2, 3):
            values = np.roll(reference.intensity, number, axis=0).copy()
        candidates.append(Photometry(str(number), 'test', 'Maker', str(number), c_angles,
                                     gamma, values, 'none', 'cd', 1).validate())
    expected = [compare(reference, item) for item in candidates]
    actual = compare_many(reference, candidates)
    assert [(row.rmse, row.cosine, row.rotation_deg) for row in actual] == [
        (row.rmse, row.cosine, row.rotation_deg) for row in expected
    ]


def test_no_data_in_downward_hemisphere_excluded():
    up = Photometry('up', 'test', 'a', 'b', np.array([0.]),
                    np.array([90., 180.]), np.array([[10., 50.]]),
                    'radial', 'cd', 1).validate()
    with pytest.raises(ValueError, match='not extrapolated'):
        shape_matrix(up)


def test_axis_only_emission_is_not_comparison_ready():
    axis = Photometry("axis.ies", "test", "a", "b", np.array([0.]),
                      np.array([0., 5., 90.]), np.array([[10., 0., 0.]]),
                      "radial", "cd", 1).validate()
    report = assess_quality(axis)
    assert not report.comparison_ready
    assert report.status == "incomplete"
    with pytest.raises(ValueError, match="weighted norm"):
        compare(axis, axis)


def test_quality_report_distinguishes_comparison_and_absolute_flux_readiness():
    relative = Photometry("relative.ldt", "test", "a", "b", np.array([0.]),
                          np.array([0., 90., 180.]), np.array([[10., 5., 1.]]),
                          "radial", "cd/klm", None).validate()
    report = assess_quality(relative)
    assert report.comparison_ready
    assert not report.downward_flux_ready
    assert report.status == "valid with limitations"
    assert any("conversion" in issue for issue in report.issues)


def test_quality_report_marks_complete_absolute_photometry_as_correct():
    report = assess_quality(read_ies("narrow"))
    assert report.status == "valid"
    assert report.comparison_ready
    assert report.downward_flux_ready
    assert not report.issues


def test_quality_report_marks_missing_gamma_coverage_as_not_comparable():
    incomplete = Photometry("incomplete.ies", "test", "a", "b", np.array([0.]),
                            np.array([10., 180.]), np.array([[10., 1.]]),
                            "radial", "cd", 1).validate()
    report = assess_quality(incomplete)
    assert not report.comparison_ready
    assert not report.downward_flux_ready
    assert report.status == "incomplete"
    assert any("gamma" in issue.lower() for issue in report.issues)


@pytest.mark.parametrize(
    ("message", "expected_status"),
    [
        ("Supported formats are limited to .ies and .ldt.", "unsupported"),
        ("IES: too few data values (need 10, found 2).", "incomplete"),
        ("Invalid numeric value: 'abc'.", "damaged"),
    ],
)
def test_rejected_file_report_classifies_parser_errors(message, expected_status):
    report = rejected_file_report("file.test", message)
    assert report.status == expected_status
    assert not report.comparison_ready
    assert report.issues == (message,)


@pytest.mark.parametrize('rotate', [True, False])
def test_precomputed_comparisons_keep_scalar_order_and_ties(rotate):
    rng = np.random.default_rng(42)
    values = rng.random((len(C_GRID), len(GAMMA_GRID)))

    def item(name, data):
        return Photometry(name, 'test', 'Maker', name, C_GRID, GAMMA_GRID,
                          data, 'none', 'cd', 1).validate()

    ref = item('ref', values)
    candidates = [item(str(i), np.roll(values, i, axis=0)) for i in range(len(C_GRID))]
    candidates += [item('radial', np.ones_like(values)),
                   item('near-tie', 1 + 1e-14 * values),
                   item('periodic', np.tile(values[:6], (6, 1)))]
    shapes = [np.asfortranarray(shape_matrix(c)) for c in candidates]
    results = compare_many(ref, candidates, rotate, candidate_shapes=shapes)
    assert results == [compare(ref, c, rotate) for c in candidates]
    assert results[-2].rotation_deg == 0


def test_compare_many_rejects_precomputed_shape_with_zero_weighted_norm():
    ref = read_ies()
    shape = np.zeros((len(C_GRID), len(GAMMA_GRID)))
    shape[:, 0] = 1.0
    with pytest.raises(ValueError, match='weighted norm'):
        compare_many(ref, [ref], candidate_shapes=[shape])
