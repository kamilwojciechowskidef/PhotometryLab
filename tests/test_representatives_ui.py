"""Representative presentation preserves measured samples and session isolation."""
import json

import numpy as np
import pytest

from photolab.demo import make_ies, make_ldt
from photolab.parsers import load_photometry
from photolab.representatives_ui import enlarged_polar, representative_polar


@pytest.mark.parametrize('format,shape', [('ies', 'oval'), ('ies', 'asymmetric'),
                                         ('ies', 'narrow'), ('ldt', 'wide')])
def test_native_cuts_normalization_and_angles_are_exactly_unchanged(format, shape):
    raw = make_ies('Test', shape) if format == 'ies' else make_ldt('Test', shape)
    item = load_photometry('sample.' + format, raw)
    saved = item.intensity.copy()
    # Original app.py formula, including repeated nearest native planes.
    curves = [item.intensity[np.argmin(np.abs(item.c_angles - target))]
              for target in (0, 90, 180, 270)]
    maximum = max(float(np.max(values)) for values in curves)
    small = representative_polar(item)
    before = small.to_json()
    large = enlarged_polar(small)
    assert small.to_json() == before
    assert len(small.data) == len(large.data) == 4
    for index, trace in enumerate(small.data):
        np.testing.assert_array_equal(trace.r, curves[index] / maximum)
        np.testing.assert_array_equal(trace.theta, item.gamma_angles)
    assert json.loads(large.to_json())['data'] == json.loads(small.to_json())['data']
    np.testing.assert_array_equal(saved, item.intensity)
    for field in ('rotation', 'direction', 'tickvals', 'ticktext'):
        assert getattr(small.layout.polar.angularaxis, field) is None
        assert getattr(large.layout.polar.angularaxis, field) is None
    assert small.layout.polar.radialaxis.range is None
    assert large.layout.polar.radialaxis.range is None
    assert small.layout.polar.radialaxis.title.text == 'I / shared Imax'
    names = [trace.name for trace in small.data if trace.showlegend]
    assert len(names) == len(set(names))
    styles = {}
    for trace in small.data:
        style = (trace.line.color, trace.line.dash)
        assert styles.setdefault(trace.legendgroup, style) == style


def test_zero_distribution_is_not_invented_or_divided_by_zero():
    item = load_photometry('zero.ies', make_ies('Zero', 'oval'))
    item.intensity[:] = 0
    assert not representative_polar(item).data


def test_fragment_view_reuses_data_figures_and_keeps_sessions_separate(monkeypatch):
    from streamlit.testing.v1 import AppTest
    import photolab.representatives_ui as ui
    import photolab.database as database
    import photolab.artifacts as artifacts
    import photolab.ml_deployment as ml
    import psycopg

    calls = []
    for name in ('representative_polar', 'enlarged_polar'):
        original = getattr(ui, name)
        def observe(*args, _function=original, _name=name, **kwargs):
            calls.append(_name)
            return _function(*args, **kwargs)
        monkeypatch.setattr(ui, name, observe)
    def forbidden(*args, **kwargs):
        raise AssertionError('Changing a representative view must not read or predict')
    for module, name in [(database, 'load_stored_photometries'), (psycopg, 'connect'),
                         (artifacts, 'read_source'), (ml, 'predict_items')]:
        monkeypatch.setattr(module, name, forbidden)
    script = '''
import streamlit as st
from photolab.demo import make_ies
from photolab.parsers import load_photometry
from photolab.representatives_ui import representative_polar, render_representatives
if 'entries' not in st.session_state:
    item = load_photometry('sample.ies', make_ies('Test', 'oval'))
    st.session_state.entries = [(i, item, representative_polar(item), ('bundle', i)) for i in range(8)]
def cache(key, build):
    store = st.session_state.setdefault('views', {})
    if key not in store:
        store[key] = build()
    return store[key]
render_representatives(st.session_state.entries, cache)
'''
    app = AppTest.from_string(script, default_timeout=30).run()
    assert not app.exception and calls == ['representative_polar'] * 8
    app.selectbox(key='ml_representative_enlarged').select(3).run()
    assert not app.exception and calls == ['representative_polar'] * 8 + ['enlarged_polar']
    app.run()
    assert not app.exception and calls == ['representative_polar'] * 8 + ['enlarged_polar']
    second = AppTest.from_string(script, default_timeout=30).run()
    assert not second.exception
    assert second.selectbox(key='ml_representative_enlarged').value is None
    assert app.selectbox(key='ml_representative_enlarged').value == 3
    assert 'views' not in second.session_state


def test_metadata_is_escaped_and_full_long_names_are_available(monkeypatch):
    import photolab.representatives_ui as ui
    item = load_photometry('sample.ies', make_ies('Test', 'oval'))
    item.manufacturer = '<script>alert("private")</script>'
    item.catalogue_number = 'A' * 240 + ' & model'
    html = []
    monkeypatch.setattr(ui.st, 'html', html.append)
    ui._label(7, item)
    assert '<script>' not in html[0]
    assert '&lt;script&gt;' in html[0] and '&quot;' in html[0]
    assert 'A' * 240 in html[0] and '&amp; model' in html[0]
    assert 'Cluster 7' in html[0]
