"""Presentation changes must retain photometry, scales and cached computation."""
from copy import deepcopy

import numpy as np
import pytest

from photolab import diagnostics_ui as ui
from photolab.comparison_ui import polar_comparison
from photolab.demo import make_ies, make_ldt
from photolab.diagnostics import diagnose, distance_rows
from photolab.parsers import load_photometry


def test_missing_values_are_dashes_only_in_the_view():
    import pandas as pd
    rows = [{'Distance [m]': 2., 'Width [m]': None},
            {'Distance [m]': 4., 'Width [m]': 1.23456789}]
    before = deepcopy(rows)
    csv = pd.DataFrame(rows).to_csv(index=False, sep=';').encode('utf-8-sig')
    view = ui._display_table(rows, ['Distance [m]', 'Width [m]'])
    assert view['Width [m]'].tolist() == ['—', '1.23']
    assert view['Distance [m]'].tolist() == ['2', '4']
    assert rows == before and rows[0]['Width [m]'] is None
    assert pd.DataFrame(rows).to_csv(index=False, sep=';').encode('utf-8-sig') == csv


@pytest.mark.parametrize('scale', ['absolute', 'source', 'normalized'])
@pytest.mark.parametrize('format', ['ies', 'ldt'])
def test_presentation_preserves_all_curve_samples_units_and_axis_scales(scale, format):
    content = make_ies('Oval', 'oval') if format == 'ies' else make_ldt('Wide', 'wide')
    item = load_photometry('sample.' + format, content)
    intensity = item.intensity.copy()
    result = diagnose(item, scale)
    rows = distance_rows(result, [2, 4, 6, 8, 10])
    figures = [ui.polar_figure(result), *ui.distribution_figures(item, result),
               ui.measurement_coverage_figure(item),
               ui.beam_cone_figure(rows, 0, item.symmetry == 'radial'),
               ui.beam_figure(result, rows)]
    for figure in figures:
        original = deepcopy(figure)
        # Plotly's Figure deepcopy serializes NumPy arrays into typed-array
        # dictionaries; retain the actual samples separately for exact comparison.
        samples = [{key: deepcopy(getattr(trace, key, None))
                    for key in ('x', 'y', 'z', 'r', 'theta', 'customdata')}
                   for trace in figure.data]
        ui._diagnostic_presentation(figure)
        assert len(figure.data) == len(original.data)
        for actual, expected, values in zip(figure.data, original.data, samples):
            for name in ('x', 'y', 'z', 'r', 'theta', 'customdata'):
                np.testing.assert_array_equal(getattr(actual, name, None),
                                              values[name])
            for name in ('legendgroup', 'showlegend', 'hovertemplate', 'colorscale',
                         'zmin', 'zmax', 'zmid'):
                assert getattr(actual, name, None) == getattr(expected, name, None)
        for axis in ('xaxis', 'yaxis'):
            for key in ('range', 'rangemode', 'tickvals', 'ticktext'):
                assert getattr(getattr(figure.layout, axis), key) == getattr(getattr(original.layout, axis), key)
            assert getattr(figure.layout, axis).title.text == getattr(original.layout, axis).title.text
        assert figure.layout.polar.radialaxis.range == original.layout.polar.radialaxis.range
        for name in ('rotation', 'direction', 'tickvals', 'ticktext'):
            assert getattr(figure.layout.polar.angularaxis, name) == getattr(original.layout.polar.angularaxis, name)
        for actual, expected in zip(figure.layout.shapes, original.layout.shapes):
            assert (actual.type, actual.x0, actual.x1, actual.y0, actual.y1) == (
                expected.type, expected.x0, expected.x1, expected.y0, expected.y1)
        for actual, expected in zip(figure.layout.annotations, original.layout.annotations):
            assert (actual.text, actual.x, actual.y) == (expected.text, expected.x, expected.y)
        visible = [trace.name for trace in figure.data if trace.showlegend is not False]
        assert len(visible) == len(set(visible))
    np.testing.assert_array_equal(item.intensity, intensity)
    assert result.unit in figures[0].layout.title.text


def test_diagnostic_style_does_not_change_shared_comparison_views():
    first = load_photometry('first.ies', make_ies('First', 'oval'))
    second = load_photometry('second.ies', make_ies('Second', 'wide'))
    expected = [figure.to_json() for figure in polar_comparison(first, second)[1]]
    styled = ui._diagnostic_presentation(ui.polar_figure(diagnose(first)))
    assert styled.layout.height == 650
    assert styled.layout.polar.radialaxis.angle == 45
    assert styled.layout.polar.radialaxis.tickangle == 0
    assert styled.layout.paper_bgcolor is None
    assert styled.layout.polar.bgcolor == 'rgba(0,0,0,0)'
    assert [trace.name for trace in styled.data if trace.showlegend] == ['C0° / C180°', 'C90° / C270°']
    assert [figure.to_json() for figure in polar_comparison(first, second)[1]] == expected


def test_cartesian_plotting_area_is_preserved_for_marker_autoranges():
    item = load_photometry('sample.ies', make_ies('Oval', 'oval'))
    figure = ui.distribution_figures(item, diagnose(item))[0]
    margin = deepcopy(figure.layout.margin)
    ui._diagnostic_presentation(figure)
    assert figure.layout.margin.t + figure.layout.margin.b == margin.t + margin.b
    assert (figure.layout.margin.l, figure.layout.margin.r) == (margin.l, margin.r)
    assert figure.layout.margin.pad == 0
    assert not figure.layout.xaxis.automargin and not figure.layout.yaxis.automargin


def test_unchanged_diagnostics_reuse_every_figure_and_calculation(monkeypatch):
    from streamlit.testing.v1 import AppTest
    import photolab.artifacts as artifacts
    import psycopg

    calls = []
    for name in ('diagnose', 'distance_rows', 'polar_figure', 'distribution_figures',
                 'measurement_coverage_figure', 'beam_cone_figure', 'beam_figure'):
        original = getattr(ui, name)
        def observe(*args, _function=original, _name=name, **kwargs):
            calls.append(_name)
            return _function(*args, **kwargs)
        monkeypatch.setattr(ui, name, observe)
    def forbidden(*args, **kwargs):
        raise AssertionError('Diagnostics presentation must not read SQL or source files')
    monkeypatch.setattr(psycopg, 'connect', forbidden)
    monkeypatch.setattr(artifacts, 'read_source', forbidden)
    app = AppTest.from_string('''
import streamlit as st
from photolab.demo import make_ies
from photolab.parsers import load_photometry
from photolab.diagnostics_ui import render_diagnostics
item = load_photometry('sample.ies', make_ies('Oval', 'oval'))
def cache(key, build):
    store = st.session_state.setdefault('views', {})
    if key not in store:
        store[key] = build()
    return store[key]
render_diagnostics(st, [item], selected=item.filename, cache=cache)
''', default_timeout=30).run()
    assert not app.exception
    first = list(calls)
    assert set(first) == {'diagnose', 'distance_rows', 'polar_figure', 'distribution_figures',
                          'measurement_coverage_figure', 'beam_cone_figure', 'beam_figure'}
    app.run()
    assert not app.exception and calls == first
    app.slider(key='diagnostic_distance').set_value(12.0).run()
    assert not app.exception
    assert calls[len(first):] == ['distance_rows', 'beam_cone_figure', 'beam_figure']
    changed = list(calls)
    app.run()
    assert not app.exception and calls == changed
