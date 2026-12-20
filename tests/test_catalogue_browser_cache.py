from collections import OrderedDict
from pathlib import Path

import pytest

from photolab import catalogue_controls as controls
from photolab.database import DatabaseError


def row(key):
    return {'file_id': key, 'filename': f'{key}.ies', 'sha256': str(key),
            'manufacturer': 'Acme', 'model': 'Model', 'catalogue_number': 'CAT', 'format': 'IES'}


def test_pages_and_counts_are_session_owned_revision_checked_and_filter_specific(monkeypatch):
    revision = ['v1']
    reads = []
    monkeypatch.setattr(controls, 'catalogue_data_revision', lambda url: revision[0])
    monkeypatch.setattr(controls, 'list_catalogue', lambda url, **kw: reads.append((url, kw)) or [row(1)])
    monkeypatch.setattr(controls, 'count_catalogue', lambda url, **kw: reads.append((url, kw)) or 51)
    first, second = controls.CatalogueCache(), controls.CatalogueCache()
    assert controls.get_count('a', 'Acme', cache=first) == 51
    assert controls.get_count('a', 'Acme', cache=first) == 51
    controls.get_page('a', 'Acme', cache=first)
    controls.get_page('a', 'Acme', cache=first)
    assert len(reads) == 2
    for args in [('a', 'Acme', ''), ('b', 'Acme', ''), ('a', 'Other', ''), ('a', 'Acme', '%')]:
        controls.get_page(*args, cache=second)
    assert len(reads) == 6
    controls.get_page('a', 'Acme', offset=50, cache=first)
    assert len(reads) == 7
    revision[0] = 'v2'
    controls.get_page('a', 'Acme', cache=first)
    assert len(reads) == 8
    controls.invalidate_catalogue_cache()
    controls.get_page('a', 'Acme', cache=first)
    assert len(reads) == 9
    # This formerly expired at every minute boundary; only revisions now matter.
    controls.get_page('a', 'Acme', cache=first)
    assert len(reads) == 9


def test_unknown_revision_and_read_failures_are_never_reused(monkeypatch):
    cache = controls.CatalogueCache()
    reads = []
    def missing(url):
        raise DatabaseError('token unavailable')
    monkeypatch.setattr(controls, 'catalogue_data_revision', missing)
    monkeypatch.setattr(controls, 'list_catalogue', lambda *a, **k: reads.append(1) or [row(1)])
    controls.get_page('db', cache=cache)
    controls.get_page('db', cache=cache)
    assert len(reads) == 2 and not cache.entries
    monkeypatch.setattr(controls, 'catalogue_data_revision', lambda url: 'v1')
    def fail(*a, **k):
        raise DatabaseError('temporary read failure')
    monkeypatch.setattr(controls, 'list_catalogue', fail)
    with pytest.raises(DatabaseError):
        controls.get_page('db', cache=cache)
    assert not cache.entries


def test_change_during_page_read_retries_before_caching(monkeypatch):
    versions = iter(['v1', 'v1', 'v2', 'v2', 'v2'])
    monkeypatch.setattr(controls, 'catalogue_data_revision', lambda url: next(versions))
    reads = []
    monkeypatch.setattr(controls, 'list_catalogue', lambda *a, **k: reads.append(1) or [row(len(reads))])
    cache = controls.CatalogueCache()
    assert controls.get_page('db', cache=cache) == ([row(2)], 'v2')
    assert len(reads) == 2 and len(cache.entries) == 1


def test_cache_limits_entries_and_bytes(monkeypatch):
    monkeypatch.setattr(controls, 'catalogue_data_revision', lambda url: 'v1')
    monkeypatch.setattr(controls, 'list_catalogue', lambda *a, **k: [row(1)])
    cache = controls.CatalogueCache(max_entries=2)
    for offset in (0, 50, 100):
        controls.get_page('db', offset=offset, cache=cache)
    assert len(cache.entries) == 2
    tiny = controls.CatalogueCache(max_bytes=1)
    assert controls.get_page('db', cache=tiny)[0] == [row(1)]
    assert not tiny.entries


def test_pending_selection_survives_pages_and_is_atomic_at_twenty():
    pending = OrderedDict()
    controls.update_pending_selection(pending, [1, 2], {i: row(i) for i in (1, 2)}, {})
    controls.update_pending_selection(pending, [3], {3: row(3)}, {})
    controls.update_pending_selection(pending, [2], {i: row(i) for i in (1, 2)}, {})
    assert set(pending) == {2, 3}
    snapshot = dict(pending)
    with pytest.raises(ValueError, match='at most 20'):
        controls.update_pending_selection(pending, [4], {4: row(4)}, {i: {} for i in range(10, 29)})
    assert pending == snapshot
    with pytest.raises(ValueError, match='page changed'):
        controls.update_pending_selection(pending, [100], {4: row(4)}, {})
    assert pending == snapshot


@pytest.mark.parametrize('exact,brand,model,exists,compact', [
    (True, ' Acme ', '', True, True), (True, 'Acme', '  ', True, True),
    (True, '', '', True, False), (False, 'Acme', '', True, False),
    (True, 'Acme', '%', True, False), (True, 'Acme', '_', True, False),
    (True, 'Acme', '\\', True, False), (True, 'Acme', '', False, False),
])
@pytest.mark.parametrize('rls', [(False, False), (True, False), (False, True)])
def test_compact_counts_only_for_equivalent_filters(monkeypatch, exact, brand, model, exists, compact, rls):
    from photolab import database
    statements = []
    class Cursor:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def execute(self, query, params=()): statements.append((query, params))
        def fetchone(self):
            return (('photolab.manufacturer_search_values' if exists else None), *rls) if 'to_regclass' in statements[-1][0] else (17,)
    class Connection(Cursor):
        def cursor(self): return Cursor()
    monkeypatch.setattr(database.psycopg, 'connect', lambda *a, **k: Connection())
    assert database.count_catalogue('test', manufacturer=brand, model=model, manufacturer_exact=exact) == 17
    used_compact = compact and not any(rls)
    assert ('sum(source_count)' in statements[-1][0]) is used_compact
    if used_compact:
        assert statements[-1][1] == (brand.strip(),)


def test_catalogue_fragment_selection_does_not_read_or_render_analysis(monkeypatch):
    from streamlit.testing.v1 import AppTest
    import streamlit as st
    monkeypatch.setenv('DATABASE_URL', 'postgresql://catalogue-fragment-test')
    monkeypatch.setenv('PHOTOLAB_DEMO_MODE', '1')
    reads = []
    monkeypatch.setattr(controls, 'catalogue_data_revision', lambda url: reads.append('revision') or 'v1')
    monkeypatch.setattr(controls, 'get_brands', lambda *a: ('Acme', 'Beta'))
    monkeypatch.setattr(controls, 'count_catalogue', lambda *a, **k: reads.append('count') or 100)
    monkeypatch.setattr(controls, 'list_catalogue', lambda *a, **k: reads.append('page') or [row(k.get('offset', 0) + 1), row(k.get('offset', 0) + 2)])
    titles = []
    title = st.title
    monkeypatch.setattr(st, 'title', lambda *a, **k: (titles.append(1), title(*a, **k))[1])
    script = Path(__file__).resolve().parents[1] / 'app.py'
    app = AppTest.from_file(script, default_timeout=30).run()
    app.checkbox(key='main_catalogue_browser').set_value(True).run()
    assert not app.exception
    before = len(reads), len(titles)
    app.multiselect(key='main_select_page').set_value([1]).run()
    assert not app.exception
    assert (len(reads), len(titles)) == before
    assert 1 in app.session_state['_main_catalogue_draft']
    assert not app.session_state['selected_catalogue_files']
    # A page change leaves analysis untouched and preserves pending IDs.
    page = next(x for x in app.selectbox if x.label == 'Catalogue page')
    page.set_value(2).run()
    app.multiselect(key='main_select_page').set_value([51]).run()
    assert set(app.session_state['_main_catalogue_draft']) == {1, 51}
    next(x for x in app.selectbox if x.label == 'Catalogue page').set_value(1).run()
    assert app.multiselect(key='main_select_page').value == [1]
    assert len(titles) == before[1]
    second = AppTest.from_file(script, default_timeout=30).run()
    second.checkbox(key='main_catalogue_browser').set_value(True).run()
    assert not second.session_state['_main_catalogue_draft']
    assert second.session_state['_catalogue_browser_cache'] is not app.session_state['_catalogue_browser_cache']
    before_refresh = len(reads)
    app.button(key='main_refresh_catalogue').click().run()
    assert not app.exception
    assert not app.session_state['_main_catalogue_draft']
    assert len(reads) > before_refresh
