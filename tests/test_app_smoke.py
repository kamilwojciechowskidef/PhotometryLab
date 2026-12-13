"""Exercise the UI script with synthetic uploads without requiring Streamlit on CI.

This is a mock smoke test; it does not replace testing in a real browser.
"""
import runpy
import sys
import pytest
from contextlib import nullcontext
from types import ModuleType, SimpleNamespace


@pytest.fixture(autouse=True)
def catalogue_statistics_without_database(monkeypatch):
    import photolab.catalogue_controls as controls
    import photolab.database as database
    monkeypatch.setattr(controls, 'get_count', lambda *args, **kwargs: 100)
    monkeypatch.setattr(controls, 'get_brands', lambda *args, **kwargs: ('Example',))
    monkeypatch.setattr(database, 'catalogue_data_revision', lambda *args, **kwargs: 'test-revision')


def open_main_catalogue(app):
    app.checkbox(key='main_catalogue_browser').check().run(timeout=30)


@pytest.mark.parametrize('unavailable', [False, True])
def test_catalogue_comparison_with_same_filenames(monkeypatch, unavailable):
    from photolab.demo import make_ies
    from photolab.parsers import load_photometry
    import photolab.database as database
    stub = ModuleType('streamlit')
    noop = lambda *a, **k: None
    errors, tables = [], []
    for method in ['set_page_config', 'title', 'caption', 'write', 'header', 'divider',
                   'warning', 'info', 'success', 'download_button', 'plotly_chart', 'subheader']:
        setattr(stub, method, noop)
    stub.error = errors.append
    stub.dataframe = lambda data, **k: tables.append(data)
    stub.sidebar = nullcontext()
    stub.file_uploader = lambda *a, **k: []
    stub.checkbox = lambda *a, **k: k.get('key') == 'browse_catalogue'
    stub.button = lambda label, **k: label == 'Add selected to comparison'
    stub.text_input = lambda *a, **k: ''
    stub.number_input = lambda *a, **k: 1
    stub.multiselect = lambda label, options, **k: options
    stub.expander = lambda *a, **k: nullcontext()
    stub.container = lambda *a, **k: nullcontext()
    stub.tabs = lambda labels: [nullcontext() for _ in labels]
    stub.columns = lambda count: [SimpleNamespace(metric=noop, subheader=noop, plotly_chart=noop) for _ in range(count)]
    stub.selectbox = lambda label, options, **k: list(options)[0]
    stub.slider = lambda *a, **k: k['value']
    monkeypatch.setitem(sys.modules, 'streamlit', stub)
    monkeypatch.setattr(database, 'database_url', lambda: 'unused')
    def listing(*a, **k):
        if unavailable:
            raise database.DatabaseError('Catalogue unavailable')
        return [dict(file_id=i, filename='same.ies', manufacturer='Example', model='Lamp',
                     format='IES', sha256=str(i) * 64) for i in (1, 2)]
    monkeypatch.setattr(database, 'list_catalogue', listing)
    monkeypatch.setattr(database, 'load_stored_photometries',
                        lambda url, ids: {i: load_photometry('same.ies', make_ies('Test', 'oval')) for i in ids})
    runpy.run_path('app.py', run_name='__main__')
    if unavailable:
        assert errors == ['Catalogue unavailable']
    else:
        ranking = next(table for table in tables if 'Candidate' in table.columns)
        assert ranking['Candidate'].tolist() == ['[DB 2] same.ies']
        assert ranking['Brand'].tolist() == ['SYNTHETIC SAMPLES / NOT A MANUFACTURER']
        assert ranking['Catalogue number'].tolist() == ['Test']
        assert not errors


@pytest.mark.parametrize('include_rejected', [False, True])
def test_app_uploaded_files_flow(monkeypatch, include_rejected):
    import pyarrow as pa
    from photolab.demo import samples
    quality_tables = []
    def check_arrow(data, **kwargs):
        arrow = pa.Table.from_pandas(data, preserve_index=False)
        if 'Header flux [lm]' in data.columns:
            quality_tables.append(data)
            assert pa.types.is_floating(arrow.schema.field('Header flux [lm]').type)
            assert pa.types.is_integer(arrow.schema.field('C planes').type)
            if include_rejected:
                assert data.loc[data['File'] == 'damaged.ies', 'C planes'].isna().all()

    stub = ModuleType('streamlit')
    stub.sidebar = nullcontext()
    noop = lambda *args, **kwargs: None
    for method in ['set_page_config', 'title', 'caption', 'write', 'header', 'divider',
                   'warning', 'info', 'error', 'success', 'dataframe', 'download_button', 'plotly_chart', 'subheader']:
        setattr(stub, method, noop)
    stub.dataframe = check_arrow
    uploads = [SimpleNamespace(name=name, getvalue=lambda data=data: data) for name, data in samples().items()]
    if include_rejected:
        uploads.append(SimpleNamespace(name='damaged.ies', getvalue=lambda: b'bad'))
    stub.file_uploader = lambda *a, **k: uploads
    stub.checkbox = lambda *a, **k: False if k.get('key') in (
        'browse_catalogue', 'main_catalogue_browser', 'browse_sources', 'open_bulk',
        'catalogue_assets', 'show_import_progress') else True
    stub.button = lambda *a, **k: False
    stub.expander = lambda *a, **k: nullcontext()
    stub.container = lambda *a, **k: nullcontext()
    stub.columns = lambda count: [SimpleNamespace(metric=noop, subheader=noop, plotly_chart=noop) for _ in range(count)]
    stub.metric = noop
    stub.selectbox = lambda label, options, **k: ('damaged.ies' if include_rejected and k.get('key') == 'ref_file'
                                                   else list(options)[0])
    stub.slider = lambda *args, **kwargs: kwargs['value']
    stub.multiselect = lambda label, options, **k: []
    stub.number_input = lambda *args, **kwargs: kwargs.get('value', 1)
    stub.text_input = lambda *args, **kwargs: ''
    stub.stop = lambda: (_ for _ in ()).throw(AssertionError('Unexpected empty upload'))
    monkeypatch.setitem(sys.modules, 'streamlit', stub)
    runpy.run_path('app.py', run_name='__main__')
    assert len(quality_tables) == 1


def test_app_reuses_upload_parse_across_reruns(monkeypatch):
    from photolab.demo import make_ies
    import photolab.parsers as parsers

    stub = ModuleType('streamlit')
    stub.session_state = {}
    stub.sidebar = nullcontext()
    noop = lambda *args, **kwargs: None
    for method in ['set_page_config', 'title', 'caption', 'write', 'header', 'divider',
                   'warning', 'info', 'error', 'success', 'dataframe', 'download_button',
                   'plotly_chart', 'subheader']:
        setattr(stub, method, noop)
    content = make_ies('Fixture', 'narrow')
    upload = SimpleNamespace(name='fixture.ies', getvalue=lambda: content)
    stub.file_uploader = lambda *a, **k: [upload]
    stub.checkbox = lambda *a, **k: False
    stub.button = lambda *a, **k: False
    stub.expander = lambda *a, **k: nullcontext()
    stub.container = lambda *a, **k: nullcontext()
    stub.tabs = lambda labels: [nullcontext() for _ in labels]
    stub.columns = lambda count: [SimpleNamespace(metric=noop, subheader=noop, plotly_chart=noop) for _ in range(count)]
    stub.metric = noop
    stub.selectbox = lambda label, options, **k: list(options)[0]
    stub.slider = lambda *args, **kwargs: kwargs['value']
    stub.multiselect = lambda label, options, **k: []
    stub.number_input = lambda *args, **kwargs: kwargs.get('value', 1)
    stub.text_input = lambda *args, **kwargs: ''
    monkeypatch.setitem(sys.modules, 'streamlit', stub)
    original = parsers.load_photometry
    calls = []
    monkeypatch.setattr(parsers, 'load_photometry', lambda *args, **kwargs:
                        calls.append(args[0]) or original(*args, **kwargs))

    runpy.run_path('app.py', run_name='__main__')
    runpy.run_path('app.py', run_name='__main__')

    assert calls == ['fixture.ies']
    assert len(stub.session_state['_photometry_parse_cache']) == 1


def test_app_exports_quality_report_for_rejected_file(monkeypatch):
    stub = ModuleType('streamlit')
    stub.sidebar = nullcontext()
    noop = lambda *args, **kwargs: None
    downloaded = []
    for method in ['set_page_config', 'title', 'caption', 'write', 'header', 'divider',
                   'warning', 'info', 'error', 'success', 'dataframe', 'plotly_chart', 'subheader']:
        setattr(stub, method, noop)
    stub.download_button = lambda *args, **kwargs: downloaded.append(kwargs.get('file_name'))
    stub.file_uploader = lambda *a, **k: [SimpleNamespace(name='damaged.ies', getvalue=lambda: b'not an ies')]
    stub.checkbox = lambda *a, **k: False
    stub.button = lambda *a, **k: False
    stub.expander = lambda *a, **k: nullcontext()
    stub.container = lambda *a, **k: nullcontext()
    stub.tabs = lambda labels: [nullcontext() for _ in labels]
    stub.columns = lambda count: [SimpleNamespace(metric=noop, subheader=noop, plotly_chart=noop) for _ in range(count)]
    stub.metric = noop
    stub.selectbox = lambda label, options, **k: list(options)[0]
    stub.slider = lambda *args, **kwargs: kwargs['value']
    stub.multiselect = lambda label, options, **k: []
    stub.number_input = lambda *args, **kwargs: kwargs.get('value', 1)
    stub.text_input = lambda *args, **kwargs: ''
    stub.stop = lambda: (_ for _ in ()).throw(AssertionError('The application must not stop the quality report'))
    monkeypatch.setitem(sys.modules, 'streamlit', stub)
    runpy.run_path('app.py', run_name='__main__')
    assert 'import_quality_report.csv' in downloaded


def test_app_saves_uploaded_file_to_catalogue(monkeypatch):
    from photolab.demo import make_ies
    import photolab.database as database
    import photolab.catalogue_controls as controls

    stub = ModuleType('streamlit')
    stub.sidebar = nullcontext()
    notices = []
    noop = lambda *args, **kwargs: None
    for method in ['set_page_config', 'title', 'caption', 'write', 'header', 'divider',
                   'warning', 'info', 'error', 'dataframe', 'download_button', 'plotly_chart', 'subheader']:
        setattr(stub, method, noop)
    stub.success = lambda message: notices.append(message)
    stub.file_uploader = lambda *a, **k: [
        SimpleNamespace(name='fixture.ies', getvalue=lambda: make_ies('Fixture', 'narrow')),
    ]
    stub.checkbox = lambda *a, **k: False
    stub.button = lambda label, **k: label == 'Save uploaded files to PostgreSQL'
    stub.expander = lambda *a, **k: nullcontext()
    stub.container = lambda *a, **k: nullcontext()
    stub.tabs = lambda labels: [nullcontext() for _ in labels]
    stub.columns = lambda count: [SimpleNamespace(metric=noop, subheader=noop, plotly_chart=noop) for _ in range(count)]
    stub.metric = noop
    stub.selectbox = lambda label, options, **k: list(options)[0]
    stub.slider = lambda *args, **kwargs: kwargs['value']
    stub.multiselect = lambda label, options, **k: []
    stub.number_input = lambda *args, **kwargs: kwargs.get('value', 1)
    stub.text_input = lambda *args, **kwargs: ''
    stub.stop = lambda: (_ for _ in ()).throw(AssertionError('Unexpected stop'))
    registered = []
    invalidations = []
    monkeypatch.setattr(controls, 'invalidate_catalogue_cache', lambda: invalidations.append(True))
    monkeypatch.setattr(database, 'database_url', lambda: 'postgresql://test')
    monkeypatch.setattr(database, 'register_file_import',
                        lambda *args, **kwargs: registered.append(kwargs) or SimpleNamespace(duplicate=False))
    monkeypatch.setitem(sys.modules, 'streamlit', stub)

    runpy.run_path('app.py', run_name='__main__')

    assert registered[0]['original_filename'] == 'fixture.ies'
    assert registered[0]['source_description'] == 'Streamlit upload'
    assert registered[0]['photometry'].filename == 'fixture.ies'
    assert notices == ['Added 1 new file(s) to the catalogue.']
    assert invalidations == [True]


def test_app_searches_indexed_catalogue_with_one_uploaded_reference(monkeypatch):
    from photolab.demo import make_ies
    import photolab.indexing as indexing
    monkeypatch.setenv('DATABASE_URL', 'postgresql://test.invalid/test')

    stub = ModuleType('streamlit')
    stub.sidebar = nullcontext()
    calls = []
    noop = lambda *args, **kwargs: None
    for method in ['set_page_config', 'title', 'caption', 'write', 'header', 'divider',
                   'warning', 'error', 'success', 'dataframe', 'download_button', 'plotly_chart', 'subheader']:
        setattr(stub, method, noop)
    stub.info = lambda message: calls.append(('info', message))
    stub.file_uploader = lambda *a, **k: [
        SimpleNamespace(name='reference.ies', getvalue=lambda: make_ies('Reference', 'narrow')),
    ]
    stub.checkbox = lambda *a, **k: False
    stub.button = lambda label, **k: label == 'Search indexed catalogue'
    stub.expander = lambda *a, **k: nullcontext()
    stub.container = lambda *a, **k: nullcontext()
    stub.tabs = lambda labels: [nullcontext() for _ in labels]
    stub.columns = lambda count: [SimpleNamespace(metric=noop, subheader=noop, plotly_chart=noop) for _ in range(count)]
    stub.metric = noop
    stub.selectbox = lambda label, options, **k: list(options)[0]
    stub.slider = lambda *args, **kwargs: kwargs['value']
    stub.multiselect = lambda label, options, **k: []
    stub.number_input = lambda *args, **kwargs: kwargs.get('value', 1)
    stub.text_input = lambda *args, **kwargs: ''
    monkeypatch.setitem(sys.modules, 'streamlit', stub)
    monkeypatch.setattr(indexing, 'rank_catalogue',
                        lambda *args, **kwargs: calls.append(('search', args[1].filename)) or
                        SimpleNamespace(candidates_examined=0, results=[]))

    runpy.run_path('app.py', run_name='__main__')

    assert ('search', 'reference.ies') in calls
    assert any('No indexed candidates' in message for kind, message in calls if kind == 'info')


def test_saved_selection_persists_between_pages_and_becomes_reference(monkeypatch):
    from pathlib import Path
    from streamlit.testing.v1 import AppTest
    from photolab.demo import make_ies
    from photolab.parsers import load_photometry
    import photolab.database as database

    monkeypatch.setattr(database, 'database_url', lambda: 'unused')
    def listing(url, *, offset=0, **kwargs):
        number = 10 if offset == 0 else 20
        return [dict(file_id=number, filename=f'{number}.ies', manufacturer='Example',
                     model=f'Model {number}', catalogue_number=f'CAT-{number}',
                     format='IES', sha256=f'{number:064x}')]
    monkeypatch.setattr(database, 'list_catalogue', listing)
    monkeypatch.setattr(database, 'load_stored_photometries',
                        lambda url, ids: {i: load_photometry(f'{i}.ies', make_ies(f'CAT-{i}', 'narrow'))
                                          for i in ids})

    app = AppTest.from_file(Path(__file__).resolve().parents[1] / 'app.py').run(timeout=30)
    app.checkbox(key='browse_catalogue').check().run(timeout=30)
    app.multiselect(key='sidebar_select_page').select(app.multiselect(key='sidebar_select_page').options[0]).run(timeout=30)
    app.button(key='add_catalogue_selection').click().run(timeout=30)
    assert app.selectbox(key='ref_file').value.startswith('[DB 10]')
    assert list(app.session_state['selected_catalogue_files']) == [10]
    app.selectbox(key='sidebar_page_None__1').select(2).run(timeout=30)
    assert list(app.session_state['selected_catalogue_files']) == [10]
    app.multiselect(key='sidebar_select_page').select(app.multiselect(key='sidebar_select_page').options[0]).run(timeout=30)
    app.button(key='add_catalogue_selection').click().run(timeout=30)
    assert list(app.session_state['selected_catalogue_files']) == [10, 20]
    assert app.selectbox(key='ref_file').value.startswith('[DB 20]')
    app.checkbox(key='browse_catalogue').uncheck().run(timeout=30)
    assert list(app.session_state['selected_catalogue_files']) == [10, 20]
    assert not app.exception


def test_main_catalogue_manufacturer_and_number_filters(monkeypatch):
    from pathlib import Path
    from streamlit.testing.v1 import AppTest
    import photolab.database as database

    calls = []
    monkeypatch.setattr(database, 'database_url', lambda: 'unused')
    def listing(url, **kwargs):
        calls.append(kwargs)
        return [dict(file_id=10, filename='10.ies', manufacturer='Example',
                     model='Description', catalogue_number='CAT-10',
                     format='IES', sha256='a' * 64)]
    monkeypatch.setattr(database, 'list_catalogue', listing)

    app = AppTest.from_file(Path(__file__).resolve().parents[1] / 'app.py').run(timeout=30)
    open_main_catalogue(app)
    assert 'Example' in app.selectbox(key='main_catalogue_brand').options
    app.selectbox(key='main_catalogue_brand').select('Example').run(timeout=30)
    app.text_input(key='main_catalogue_model').set_value('CAT-10').run(timeout=30)
    assert calls[-1]['manufacturer'] == 'Example'
    assert calls[-1]['manufacturer_exact'] is True
    assert calls[-1]['model'] == 'CAT-10'
    assert not app.exception


def test_main_catalogue_is_not_loaded_until_expanded(monkeypatch):
    from pathlib import Path
    from streamlit.testing.v1 import AppTest
    import photolab.catalogue_controls as controls

    def unexpected_query(*args, **kwargs):
        raise AssertionError('The collapsed catalogue must not query PostgreSQL')

    monkeypatch.setattr(controls, 'get_brands', unexpected_query)
    monkeypatch.setattr(controls, 'get_count', unexpected_query)
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / 'app.py').run(timeout=30)
    assert not app.exception
    assert app.checkbox(key='main_catalogue_browser').value is False


def test_displayed_catalogue_luminaire_works_without_upload(monkeypatch):
    from pathlib import Path
    from streamlit.testing.v1 import AppTest
    from photolab.demo import make_ies
    from photolab.parsers import load_photometry
    import photolab.database as database

    monkeypatch.setattr(database, 'database_url', lambda: 'unused')
    monkeypatch.setattr(database, 'list_catalogue', lambda *a, **kw: [
        dict(file_id=10, filename='10.ies', manufacturer='Example', model='Lamp',
             catalogue_number='CAT-10', format='IES', sha256='a' * 64)])
    monkeypatch.setattr(database, 'load_stored_photometries',
                        lambda url, ids: {10: load_photometry('10.ies', make_ies('CAT-10', 'narrow'))})
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / 'app.py').run(timeout=30)
    open_main_catalogue(app)
    app.button(key='main_add_displayed').click().run(timeout=30)
    assert list(app.session_state['selected_catalogue_files']) == [10]
    assert app.selectbox(key='ref_file').value.startswith('[DB 10]')
    quality = next(frame.value for frame in app.dataframe if 'Quality status' in frame.value.columns)
    assert quality['File'].tolist() == ['[DB 10] 10.ies']
    assert any('Single-luminaire photometric diagnostics' in header.value for header in app.subheader)
    assert not app.exception


def test_experimental_fourier_catalogue_search_in_interface(monkeypatch):
    from pathlib import Path
    from types import SimpleNamespace
    from streamlit.testing.v1 import AppTest
    from photolab.demo import make_ies
    from photolab.parsers import load_photometry
    import photolab.database as database
    import photolab.ml_catalogue_search as fourier
    monkeypatch.setattr(fourier, 'artifact_state_signature', lambda *args: ('test-artifacts',))
    revision = ['revision-1']

    monkeypatch.setattr(database, 'database_url', lambda: 'unused')
    monkeypatch.setattr(database, 'catalogue_data_revision', lambda *a, **k: revision[0])
    monkeypatch.setattr(database, 'list_catalogue', lambda *a, **kw: [
        dict(file_id=10, filename='10.ies', manufacturer='Example', model='Lamp',
             catalogue_number='CAT-10', format='IES', sha256='a' * 64)])
    monkeypatch.setattr(database, 'load_stored_photometries',
                        lambda url, ids: {10: load_photometry('10.ies', make_ies('CAT-10', 'narrow'))})
    calls = []
    score = SimpleNamespace(filename='candidate.ies', manufacturer='Maker', catalogue_number='C1',
                            cosine=0.9, rmse=0.1, rotation_deg=0)
    monkeypatch.setattr(fourier, 'search', lambda *args, **kwargs:
                        (calls.append((args, kwargs)) or SimpleNamespace(candidates_examined=1, results=[(42, score)]),
                         {'shapes': 123}))
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / 'app.py').run(timeout=30)
    open_main_catalogue(app)
    app.button(key='main_add_displayed').click().run(timeout=30)
    app.selectbox(key='catalogue_method').select('Fourier-PCA-32 (experimental)').run(timeout=30)
    app.text_input(key='fourier_catalogue_index').set_value('index').run(timeout=30)
    app.text_input(key='fourier_catalogue_model').set_value('model').run(timeout=30)
    app.button(key='search_indexed_catalogue').click().run(timeout=30)
    assert len(calls) == 1 and calls[0][0][2:] == (Path('index'), Path('model'))
    assert any('Catalogue ID' in frame.value.columns and frame.value['Catalogue ID'].tolist() == [42]
               for frame in app.dataframe)
    app.run(timeout=30)
    assert len(calls) == 1
    assert any('Catalogue ID' in frame.value.columns and frame.value['Catalogue ID'].tolist() == [42]
               for frame in app.dataframe)
    revision[0] = 'revision-2'
    app.run(timeout=30)
    assert not any('Catalogue ID' in frame.value.columns for frame in app.dataframe)
    assert not app.exception


def test_missing_fourier_index_is_reported_without_crashing_interface(monkeypatch):
    from pathlib import Path
    from streamlit.testing.v1 import AppTest
    from photolab.demo import make_ies
    from photolab.parsers import load_photometry
    import photolab.database as database
    import photolab.ml_catalogue_search as fourier

    monkeypatch.setattr(database, 'database_url', lambda: 'unused')
    monkeypatch.setattr(database, 'list_catalogue', lambda *a, **kw: [
        dict(file_id=10, filename='10.ies', manufacturer='Example', model='Lamp',
             catalogue_number='CAT-10', format='IES', sha256='a'*64)])
    monkeypatch.setattr(database, 'load_stored_photometries', lambda url, ids: {
        10: load_photometry('10.ies', make_ies('CAT-10', 'narrow'))})
    monkeypatch.setattr(fourier, 'search', lambda *a, **kw: (_ for _ in ()).throw(
        FileNotFoundError('index manifest missing')))

    app = AppTest.from_file(Path(__file__).resolve().parents[1]/'app.py').run(timeout=30)
    open_main_catalogue(app)
    app.button(key='main_add_displayed').click().run(timeout=30)
    app.selectbox(key='catalogue_method').select('Fourier-PCA-32 (experimental)').run(timeout=30)
    app.text_input(key='fourier_catalogue_index').set_value('missing-index').run(timeout=30)
    app.text_input(key='fourier_catalogue_model').set_value('missing-model').run(timeout=30)
    app.button(key='search_indexed_catalogue').click().run(timeout=30)

    assert not app.exception
    assert any('index manifest missing' in message.value for message in app.error)


def test_indexed_search_runs_fresh_when_wal_revision_is_unavailable(monkeypatch):
    from pathlib import Path
    from types import SimpleNamespace
    from streamlit.testing.v1 import AppTest
    from photolab.analysis import Similarity
    from photolab.database import DatabaseError
    from photolab.demo import make_ies
    from photolab.parsers import load_photometry
    import photolab.database as database
    import photolab.indexing as indexing

    monkeypatch.setattr(database, 'database_url', lambda: 'unavailable-token-test')
    monkeypatch.setattr(database, 'list_catalogue', lambda *a, **kw: [
        dict(file_id=12, filename='12.ies', manufacturer='Example', model='Lamp',
             catalogue_number='CAT-12', format='IES', sha256='c' * 64)])
    monkeypatch.setattr(database, 'load_stored_photometries', lambda url, ids: {
        12: load_photometry('12.ies', make_ies('CAT-12', 'narrow'))})
    monkeypatch.setattr(database, 'catalogue_data_revision',
                        lambda _url: (_ for _ in ()).throw(DatabaseError('token unavailable')))
    calls = []
    monkeypatch.setattr(indexing, 'rank_catalogue', lambda *a, **kw: calls.append(True) or
                        SimpleNamespace(candidates_examined=1, results=[
                            (99, Similarity('candidate.ies', .9, .1, 0, 'Example', 'C-99'))]))

    app = AppTest.from_file(Path(__file__).resolve().parents[1] / 'app.py').run(timeout=30)
    open_main_catalogue(app)
    app.button(key='main_add_displayed').click().run(timeout=30)
    app.button(key='search_indexed_catalogue').click().run(timeout=30)

    assert not app.exception
    assert len(calls) == 1
    assert any('Catalogue ID' in frame.value.columns and
               frame.value['Catalogue ID'].tolist() == [99] for frame in app.dataframe)


def test_main_catalogue_adds_across_pages_and_removes_individual_file(monkeypatch):
    from pathlib import Path
    from streamlit.testing.v1 import AppTest
    from photolab.demo import make_ies
    from photolab.parsers import load_photometry
    import photolab.database as database

    monkeypatch.setattr(database, 'database_url', lambda: 'unused')
    def listing(url, *, offset=0, **kwargs):
        number = 10 if offset == 0 else 20
        return [dict(file_id=number, filename=f'{number}.ies', manufacturer='Example',
                     model=f'Model {number}', catalogue_number=f'CAT-{number}',
                     format='IES', sha256=f'{number:064x}')]
    monkeypatch.setattr(database, 'list_catalogue', listing)
    monkeypatch.setattr(database, 'load_stored_photometries',
                        lambda url, ids: {i: load_photometry(f'{i}.ies', make_ies(f'CAT-{i}', 'narrow'))
                                          for i in ids})
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / 'app.py').run(timeout=30)
    open_main_catalogue(app)
    assert not app.tabs
    section_headers = [header.value for header in app.main.header]
    assert section_headers == ['1. Catalogue and file selection', '2. Data quality',
                               '3. Photometric diagnostics', '4. Comparison and ranking',
                               '5. ML exploration (experimental)']
    assert not any('File' in frame.value.columns for frame in app.dataframe)
    choice = app.multiselect(key='main_choose_None__1')
    choice.select(choice.options[0]).run(timeout=30)
    app.button(key='main_add_catalogue').click().run(timeout=30)
    assert list(app.session_state['selected_catalogue_files']) == [10]
    assert app.selectbox(key='ref_file').value.startswith('[DB 10]')
    quality = next(frame.value for frame in app.dataframe if 'Quality status' in frame.value.columns)
    assert quality['File'].tolist() == ['[DB 10] 10.ies']
    app.selectbox(key='main_page_None__1').select(2).run(timeout=30)
    choice = app.multiselect(key='main_choose_None__2')
    choice.select(choice.options[0]).run(timeout=30)
    app.button(key='main_add_catalogue').click().run(timeout=30)
    assert list(app.session_state['selected_catalogue_files']) == [10, 20]
    assert app.selectbox(key='ref_file').value.startswith('[DB 20]')
    quality = next(frame.value for frame in app.dataframe if 'Quality status' in frame.value.columns)
    assert quality['File'].tolist() == ['[DB 20] 20.ies']
    reference = app.selectbox(key='ref_file')
    reference.select(reference.options[0]).run(timeout=30)
    quality = next(frame.value for frame in app.dataframe if 'Quality status' in frame.value.columns)
    assert quality['File'].tolist() == ['[DB 10] 10.ies']
    removal = app.multiselect(key='main_remove_selection')
    removal.select(removal.options[0]).run(timeout=30)
    app.button(key='main_remove_catalogue').click().run(timeout=30)
    assert list(app.session_state['selected_catalogue_files']) == [20]
    assert app.selectbox(key='ref_file').value.startswith('[DB 20]')
    quality = next(frame.value for frame in app.dataframe if 'Quality status' in frame.value.columns)
    assert quality['File'].tolist() == ['[DB 20] 20.ies']
    assert not app.exception
