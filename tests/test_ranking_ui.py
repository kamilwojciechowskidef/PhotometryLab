"""Comparison/catalogue separation, unchanged results and explicit search lifecycle."""
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from photolab.analysis import Similarity, find_similar
from photolab.demo import make_ies
from photolab.parsers import load_photometry

APP = Path(__file__).resolve().parents[1] / 'app.py'


@pytest.fixture
def panel(monkeypatch):
    import photolab.analysis as analysis
    import photolab.catalogue_controls as controls
    import photolab.database as database
    import photolab.indexing as indexing
    import photolab.ml_catalogue_search as fourier

    def create(count=2):
        items = {index + 1: load_photometry(f'{index + 1}.ies', make_ies(str(index), kind))
                 for index, kind in enumerate(['oval', 'wide', 'narrow', 'asymmetric'][:count])}
        records = [dict(file_id=identity, filename=item.filename, manufacturer='Example',
                        model='Lamp', catalogue_number=str(identity), format='IES',
                        sha256=f'{identity:064x}') for identity, item in items.items()]
        state = dict(revision='v1', artifacts=('a1',), error=None, empty=False)
        catalogue_calls, local_calls = [], []
        scores = [(91, Similarity('b.ies', .987654321, .0123456789, 350, 'Maker B', 'B')),
                  (90, Similarity('a.ies', .912345678, .087654321, 10, 'Maker A', 'A'))]

        def listing(*args, **kwargs):
            ids = kwargs.get('file_ids')
            return [record for record in records if ids is None or record['file_id'] in ids]

        def rank(method, *args, **kwargs):
            catalogue_calls.append((method, args, kwargs))
            if state['error']:
                raise ValueError(state['error'])
            result = SimpleNamespace(candidates_examined=7, results=[] if state['empty'] else scores)
            return result if method == 'LSH' else (result, {'shapes': 123})

        def local(*args, **kwargs):
            result = find_similar(*args, **kwargs)
            local_calls.append((args, kwargs, result))
            return result

        monkeypatch.setattr(database, 'database_url', lambda: 'ranking-fixture')
        monkeypatch.setattr(database, 'catalogue_data_revision', lambda *args: state['revision'])
        monkeypatch.setattr(database, 'list_catalogue', listing)
        monkeypatch.setattr(database, 'load_stored_photometries',
                            lambda url, ids: {identity: items[identity] for identity in ids})
        monkeypatch.setattr(controls, 'catalogue_data_revision', lambda *args: state['revision'])
        monkeypatch.setattr(controls, 'list_catalogue', listing)
        monkeypatch.setattr(controls, 'get_count', lambda *args, **kwargs: count)
        monkeypatch.setattr(controls, 'get_brands', lambda *args, **kwargs: ('Example',))
        monkeypatch.setattr(indexing, 'rank_catalogue', lambda *args, **kwargs: rank('LSH', *args, **kwargs))
        monkeypatch.setattr(fourier, 'search', lambda *args, **kwargs: rank('Fourier', *args, **kwargs))
        monkeypatch.setattr(fourier, 'artifact_state_signature', lambda *args: state['artifacts'])
        monkeypatch.setattr(analysis, 'find_similar', local)
        monkeypatch.delenv('PHOTOLAB_DEMO_MODE', raising=False)
        app = AppTest.from_file(APP).run(timeout=30)
        app.checkbox(key='main_catalogue_browser').check().run(timeout=30)
        choice = app.multiselect(key='main_select_page')
        for option in choice.options:
            choice.select(option)
        choice.run(timeout=30)
        app.button(key='main_add_catalogue').click().run(timeout=30)
        assert len(app.session_state['selected_catalogue_files']) == count
        assert not app.exception
        return SimpleNamespace(app=app, state=state, items=items, scores=scores,
                               catalogue_calls=catalogue_calls, local_calls=local_calls)
    return create


def status(app):
    return app.session_state['indexed_catalogue_status']['state']


def has_catalogue_results(app):
    return any('Catalogue ID' in frame.value.columns for frame in app.dataframe)


@pytest.mark.parametrize('count', [1, 2, 4])
def test_local_and_catalogue_scopes_preserve_local_metrics_csv_and_cache(panel, count):
    case = panel(count)
    app = case.app
    assert [header.value for header in app.subheader if header.value.startswith('4.')] == [
        '4.1 Local comparison', '4.2 Catalogue similarity search']
    assert status(app) == 'not_searched'
    assert not case.catalogue_calls
    if count == 1:
        assert not case.local_calls
        assert any('at least two valid luminaires' in message.value for message in app.info)
    else:
        reference = app.selectbox(key='ref_file').value
        items = [replace(item, filename=f'[DB {identity}] {item.filename}')
                 for identity, item in case.items.items()]
        ref = next(item for item in items if item.filename == reference)
        expected = find_similar(ref, items, True)
        assert case.local_calls[-1][2] == expected  # raw cosine/RMSE/rotation and ordering
        frame, payload = next(iter(app.session_state['_local_result_table_cache'].values()))
        baseline = pd.DataFrame([{'Rank': index + 1, 'Candidate': score.filename,
            'Brand': score.manufacturer or 'unavailable',
            'Catalogue number': score.catalogue_number or 'unavailable',
            'Cosine (1 = identical)': round(score.cosine, 5),
            'RMSE (0 = identical)': round(score.rmse, 5), 'Rotation [°]': score.rotation_deg}
            for index, score in enumerate(expected)])
        pd.testing.assert_frame_equal(frame, baseline)
        assert payload == baseline.to_csv(index=False, sep=';').encode('utf-8-sig')
        assert any(button.label == 'Download local comparison CSV' for button in app.get('download_button'))
        local_count = len(case.local_calls)
        app.slider(key='comparison_distance').set_value(15.).run(timeout=30)
        app.selectbox(key='comparison_beam_plane').select(90).run(timeout=30)
        app.selectbox(key='difference_map_scale').select('Absolute intensity [cd]').run(timeout=30)
        assert len(case.local_calls) == local_count
        assert not case.catalogue_calls
    app.button(key='search_indexed_catalogue').click().run(timeout=30)
    assert status(app) == 'results_available' and has_catalogue_results(app)
    assert len(case.catalogue_calls) == 1
    assert any('Candidate pool examined: 7' in message.value for message in app.caption)
    assert any(button.label == 'Download catalogue search CSV' for button in app.get('download_button'))
    method, args, kwargs = case.catalogue_calls[0]
    assert method == 'LSH' and len(args) == 2
    assert kwargs == {'allow_rotation': True,
                      'reference_sha256': f"{int(args[1].filename.split()[1][:-1]):064x}"}
    frame, payload = next(iter(app.session_state['_indexed_result_table_cache'].values()))
    baseline = pd.DataFrame([{'Catalogue ID': identity, 'Candidate': score.filename,
        'Brand': score.manufacturer, 'Catalogue number': score.catalogue_number,
        'Cosine (1 = identical)': round(score.cosine, 5), 'RMSE (0 = identical)': round(score.rmse, 5),
        'Rotation [°]': score.rotation_deg} for identity, score in case.scores])
    pd.testing.assert_frame_equal(frame, baseline)
    assert payload == baseline.to_csv(index=False, sep=';').encode('utf-8-sig')
    local_count = len(case.local_calls)
    app.run(timeout=30)
    assert len(case.local_calls) == local_count and len(case.catalogue_calls) == 1
    assert not app.exception


@pytest.mark.parametrize('change', ['reference', 'rotation', 'revision', 'method', 'artifact', 'path'])
def test_outdated_results_are_hidden_until_explicit_search(panel, change):
    case = panel(2)
    app = case.app
    if change in ('artifact', 'path'):
        app.selectbox(key='catalogue_method').select('Fourier-PCA-32 (experimental)').run(timeout=30)
        app.text_input(key='fourier_catalogue_index').set_value('index').run(timeout=30)
        app.text_input(key='fourier_catalogue_model').set_value('model').run(timeout=30)
    app.button(key='search_indexed_catalogue').click().run(timeout=30)
    assert status(app) == 'results_available'
    if change == 'reference':
        box = app.selectbox(key='ref_file')
        value = next(f'[DB {identity}] {item.filename}' for identity, item in case.items.items()
                     if f'[DB {identity}] {item.filename}' != box.value)
        box.set_value(value).run(timeout=30)
    elif change == 'rotation':
        next(box for box in app.checkbox if box.label.startswith('Align C rotation')).uncheck().run(timeout=30)
    elif change == 'method':
        app.selectbox(key='catalogue_method').select('Fourier-PCA-32 (experimental)').run(timeout=30)
    elif change == 'revision':
        case.state['revision'] = 'v2'
        app.run(timeout=30)
    elif change == 'artifact':
        case.state['artifacts'] = ('a2',)
        app.run(timeout=30)
    else:
        app.text_input(key='fourier_catalogue_index').set_value('other-index').run(timeout=30)
    assert not has_catalogue_results(app) and status(app) == 'outdated'
    assert len(case.catalogue_calls) == 1
    assert any('Outdated results.' in message.value for message in app.info)
    assert not any(button.label == 'Download catalogue search CSV' for button in app.get('download_button'))
    app.run(timeout=30)
    assert status(app) == 'outdated' and len(case.catalogue_calls) == 1
    if change == 'method':
        app.text_input(key='fourier_catalogue_index').set_value('index').run(timeout=30)
        app.text_input(key='fourier_catalogue_model').set_value('model').run(timeout=30)
    app.button(key='search_indexed_catalogue').click().run(timeout=30)
    assert status(app) == 'results_available' and len(case.catalogue_calls) == 2
    assert not app.exception


def test_no_matches_error_retry_and_missing_revision(panel):
    case = panel(2)
    app = case.app
    case.state['empty'] = True
    app.button(key='search_indexed_catalogue').click().run(timeout=30)
    assert status(app) == 'no_matches' and not has_catalogue_results(app)
    assert any('No matches.' in message.value for message in app.info)
    case.state['error'] = 'index unavailable'
    app.button(key='search_indexed_catalogue').click().run(timeout=30)
    assert status(app) == 'unavailable'
    assert any('index unavailable' in message.value for message in app.error)
    count = len(case.catalogue_calls)
    app.run(timeout=30)
    assert status(app) == 'unavailable' and len(case.catalogue_calls) == count
    case.state.update(error=None, empty=False, revision=None)
    app.button(key='search_indexed_catalogue').click().run(timeout=30)
    assert status(app) == 'results_available' and has_catalogue_results(app)
    count = len(case.catalogue_calls)
    app.run(timeout=30)
    assert status(app) == 'outdated' and not has_catalogue_results(app)
    assert len(case.catalogue_calls) == count and not app.exception


def test_fourier_metadata_parameters_local_availability_and_session_isolation(panel):
    case = panel(2)
    app = case.app
    local_count = len(case.local_calls)
    app.selectbox(key='catalogue_method').select('Fourier-PCA-32 (experimental)').run(timeout=30)
    app.text_input(key='fourier_catalogue_index').set_value('index').run(timeout=30)
    app.text_input(key='fourier_catalogue_model').set_value('model').run(timeout=30)
    app.button(key='search_indexed_catalogue').click().run(timeout=30)
    method, args, kwargs = case.catalogue_calls[0]
    assert method == 'Fourier' and args[2:] == (Path('index'), Path('model'))
    assert set(kwargs) == {'reference_sha256'}  # Fourier's fixed rotation/pool unchanged
    assert len(case.local_calls) == local_count
    assert any('123 unique shapes (index size)' in message.value for message in app.caption)
    assert any('Fixed pool: 2000 candidates' in message.value for message in app.caption)
    case.state['error'] = 'missing index'
    app.button(key='search_indexed_catalogue').click().run(timeout=30)
    assert status(app) == 'unavailable'
    assert any('Rank' in frame.value.columns for frame in app.dataframe)
    other = AppTest.from_file(APP).run(timeout=30)
    other.checkbox(key='main_catalogue_browser').check().run(timeout=30)
    choice = other.multiselect(key='main_select_page')
    for option in choice.options:
        choice.select(option)
    choice.run(timeout=30)
    other.button(key='main_add_catalogue').click().run(timeout=30)
    assert status(other) == 'not_searched' and not has_catalogue_results(other)
    assert status(app) == 'unavailable'
    assert not app.exception and not other.exception


def test_missing_demo_catalogue_configuration_keeps_local_comparison(panel, monkeypatch):
    case = panel(2)
    monkeypatch.setenv('PHOTOLAB_DEMO_MODE', '1')
    monkeypatch.delenv('PHOTOLAB_FOURIER_INDEX_DIR', raising=False)
    monkeypatch.delenv('PHOTOLAB_FOURIER_MODEL_DIR', raising=False)
    local_count = len(case.local_calls)
    app = case.app
    app.run(timeout=30)  # Demo mode is initialized outside the ranking fragment.
    app.selectbox(key='catalogue_method').select('Fourier-PCA-32 (experimental)').run(timeout=30)
    assert status(app) == 'unavailable'
    assert any('Unavailable index:' in message.value for message in app.error)
    assert any('Rank' in frame.value.columns for frame in app.dataframe)
    assert not case.catalogue_calls and len(case.local_calls) == local_count
    assert not app.exception


def test_empty_analysis_then_readding_reference_requires_explicit_search(panel):
    case = panel(1)
    app = case.app
    app.button(key='search_indexed_catalogue').click().run(timeout=30)
    assert has_catalogue_results(app)
    app.button(key='clear_catalogue_selection').click().run(timeout=30)
    assert not has_catalogue_results(app)
    app.button(key='main_add_displayed').click().run(timeout=30)
    assert not has_catalogue_results(app)
    assert status(app) == 'not_searched'
    assert len(case.catalogue_calls) == 1


def test_demo_search_error_does_not_expose_private_diagnostics(panel, monkeypatch):
    case = panel(2)
    monkeypatch.setenv('PHOTOLAB_DEMO_MODE', '1')
    case.state['error'] = 'Private sentinel: /sources/private.ies postgresql://user:password@private-db/db'
    app = case.app
    app.run(timeout=30)
    app.button(key='search_indexed_catalogue').click().run(timeout=30)
    assert status(app) == 'unavailable'
    assert all('sentinel' not in message.value and 'password' not in message.value
               and '/sources/' not in message.value for message in app.error)
    assert 'sentinel' not in app.session_state['indexed_catalogue_status']['message']


def test_reference_navigation_headings_and_demo_copy_preserve_selection(panel, monkeypatch):
    case = panel(2)
    app = case.app
    selected = app.selectbox(key='ref_file').value
    assert app.selectbox(key='ref_file').label == 'Selected luminaire / comparison reference'
    guide = next(message.value for message in app.markdown if 'How to use this page' in message.value)
    for anchor in ('1-catalogue-and-file-selection', '2-data-quality', '3-photometric-diagnostics',
                   '4-comparison-and-ranking', '5-ml-exploration-experimental'):
        assert f'](#{anchor})' in guide
    assert any(message.value == '#### Most similar distributions' for message in app.markdown)
    assert not any(message.value == 'Most similar distributions' for message in app.subheader)
    assert any('Upload at least one IES or LDT file to save' in message.value for message in app.info)
    calls = len(case.local_calls)
    monkeypatch.setenv('PHOTOLAB_DEMO_MODE', '1')
    app.run(timeout=30)
    assert app.selectbox(key='ref_file').value == selected
    assert any('read-only in this demonstration' in message.value for message in app.info)
    assert not any('Upload at least one IES or LDT file to save' in message.value for message in app.info)
    assert len(case.local_calls) == calls and not case.catalogue_calls
    assert not app.exception
