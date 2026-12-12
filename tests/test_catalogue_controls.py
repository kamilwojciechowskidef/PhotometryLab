import pytest

from photolab.catalogue_controls import (add_to_comparison, catalogue_cache_revision,
                                         get_brands, invalidate_catalogue_cache, select_page)


class Stub:
    def __init__(self, range_choice=1, subrange_choice=1):
        self.range_choice = range_choice
        self.subrange_choice = subrange_choice
        self.calls = []

    def selectbox(self, label, options, **kwargs):
        options = list(options)
        self.calls.append((label, options))
        if label == 'Page range':
            return self.range_choice
        if label == 'Page range (100 pages)':
            return self.subrange_choice
        return options[-1]


def test_page_dropdown_never_lists_nonexistent_pages():
    stub = Stub()
    assert select_page(stub, 101, key='test') == 3
    assert stub.calls == [('Catalogue page', [1, 2, 3])]


def test_three_million_records_have_bounded_page_options():
    stub = Stub(range_choice=60, subrange_choice=10)
    assert select_page(stub, 3_000_000, key='test') == 60_000
    assert len(stub.calls[0][1]) == 60
    assert len(stub.calls[1][1]) == 10
    assert stub.calls[2][1][0] == 59_901
    assert len(stub.calls[2][1]) == 100


def test_partial_range_has_only_existing_pages():
    stub = Stub(range_choice=2, subrange_choice=2)
    assert select_page(stub, 55_050, key='test') == 1101
    assert stub.calls[-1][1] == [1101]


def test_empty_catalogue_has_single_page():
    stub = Stub()
    assert select_page(stub, 0, key='test') == 1


def test_catalogue_invalidation_advances_the_session_cache_revision():
    before = catalogue_cache_revision()
    invalidate_catalogue_cache()
    assert catalogue_cache_revision() == before + 1


def test_brand_index_is_cached_by_database_revision_and_manual_invalidation(monkeypatch):
    import photolab.catalogue_controls as controls
    revisions = ['0/10']
    reads = []
    monkeypatch.setattr(controls, 'catalogue_data_revision', lambda _url: revisions[0])
    monkeypatch.setattr(controls, 'list_catalogue_manufacturer_search_index',
                        lambda _url: reads.append(True) or [('Acme', 'acme'), ('Beta', 'beta')])
    monkeypatch.setattr(controls, 'normalize_manufacturer_search', lambda _url, value: value.lower())
    monkeypatch.setattr(controls, 'list_catalogue_manufacturers',
                        lambda *a, **k: pytest.fail('A valid revision must use the cached search index.'))
    invalidate_catalogue_cache()

    assert get_brands('brand-cache-test', 'AC') == ('Acme',)
    assert get_brands('brand-cache-test', 'be') == ('Beta',)
    assert reads == [True]
    revisions[0] = '0/11'
    assert get_brands('brand-cache-test', 'ac') == ('Acme',)
    assert reads == [True, True]
    invalidate_catalogue_cache()
    assert get_brands('brand-cache-test', 'be') == ('Beta',)
    assert reads == [True, True, True]


def test_brand_index_retries_when_catalogue_changes_during_read(monkeypatch):
    import photolab.catalogue_controls as controls
    revisions = iter(['0/20', '0/21', '0/21'])
    reads = []
    monkeypatch.setattr(controls, 'catalogue_data_revision', lambda _url: next(revisions))
    monkeypatch.setattr(controls, 'list_catalogue_manufacturer_search_index',
                        lambda _url: reads.append(True) or
                        ([('Old', 'old')] if len(reads) == 1 else [('New', 'new')]))
    monkeypatch.setattr(controls, 'normalize_manufacturer_search', lambda _url, value: value.lower())
    invalidate_catalogue_cache()

    assert get_brands('brand-race-test', '') == ('New',)
    assert reads == [True, True]


def test_missing_revision_disables_brand_cache(monkeypatch):
    import photolab.catalogue_controls as controls
    monkeypatch.setattr(controls, 'catalogue_data_revision',
                        lambda _url: (_ for _ in ()).throw(controls.DatabaseError('unavailable')))
    reads = []
    monkeypatch.setattr(controls, 'list_catalogue_manufacturers',
                        lambda url, **kwargs: reads.append((url, kwargs)) or ['Fresh'])

    assert get_brands('brand-no-token-test', 'fr') == ('Fresh',)
    assert get_brands('brand-no-token-test', 'fr') == ('Fresh',)
    assert len(reads) == 2


def test_adding_catalogue_items_preserves_ids_and_avoids_duplicates():
    selection = {}
    choices = {1: {'filename': 'a.ies', 'sha256': 'a' * 64, 'manufacturer': 'Brand',
                   'model': 'Description', 'catalogue_number': 'CAT'}}
    assert add_to_comparison(selection, [1, 1], choices) == 1
    assert add_to_comparison(selection, [1], choices) == 0
    assert selection[1]['filename'] == 'a.ies'
    assert 'CAT' in selection[1]['label']


def test_limit_and_stale_page_never_partially_modify_selection():
    selection = {n: {'filename': str(n)} for n in range(19)}
    choices = {n: {'filename': str(n), 'sha256': 'a' * 64, 'manufacturer': 'B', 'model': 'M'}
               for n in (20, 21)}
    with pytest.raises(ValueError, match='at most 20'):
        add_to_comparison(selection, [20, 21], choices)
    assert len(selection) == 19
    with pytest.raises(ValueError, match='page changed'):
        add_to_comparison(selection, [20, 22], choices)
    assert len(selection) == 19
