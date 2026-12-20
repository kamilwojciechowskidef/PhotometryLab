"""Bounded catalogue controls and revision-checked, session-owned page caches."""
from collections import OrderedDict
from hashlib import sha256
from sys import getsizeof
from threading import RLock

from .database import (DatabaseError, catalogue_data_revision, count_catalogue,
                      list_catalogue,
                      list_catalogue_manufacturer_search_index,
                      list_catalogue_manufacturers, normalize_manufacturer_search)
from .cache_control import cached_catalogue_read

PAGE_SIZE = 50
PAGES_PER_RANGE = 1000
PAGES_PER_SUBRANGE = 100
BRAND_LIMIT = 500
MAX_COMPARISON_FILES = 20
_catalogue_cache_revision = 0
_brand_index_cache = OrderedDict()
_brand_index_lock = RLock()
_BRAND_INDEX_CACHE_SIZE = 4


def add_to_comparison(selection, selected_ids, choices):
    """Add page entries atomically to a session selection; retain DB IDs and hashes."""
    if not selected_ids:
        raise ValueError('Choose at least one saved luminaire first.')
    if any(file_id not in choices for file_id in selected_ids):
        raise ValueError('The catalogue page changed. Select the files again.')
    new_ids = list(dict.fromkeys(file_id for file_id in selected_ids if file_id not in selection))
    if len(selection) + len(new_ids) > MAX_COMPARISON_FILES:
        raise ValueError(f'Select at most {MAX_COMPARISON_FILES} saved photometry files for the local comparison.')
    records = {}
    for file_id in new_ids:
        row = choices[file_id]
        records[file_id] = {
            'sha256': row['sha256'], 'filename': row['filename'],
            'label': f"#{file_id} · {row['manufacturer']} · {row.get('catalogue_number') or row['model'] or 'Unavailable'}",
        }
    selection.update(records)
    return len(new_ids)


class CatalogueCache:
    """Keep at most 16 metadata pages/counts and 8 MiB in one browser session.

    Every *read* checks the database revision. Selecting IDs in the already
    displayed page is a separate fragment, not another database read.
    """

    def __init__(self, max_entries=16, max_bytes=8 * 1024 * 1024):
        self.entries = OrderedDict()
        self.max_entries = max_entries
        self.max_bytes = max_bytes

    def read(self, url, key, reader):
        value, revision = cached_catalogue_read(
            self.entries, url, key, reader,
            invalidation=catalogue_cache_revision(), maxsize=self.max_entries,
            revision_reader=catalogue_data_revision,
        )
        while self.entries and _cache_size(self.entries) > self.max_bytes:
            self.entries.popitem(last=False)
        return value, revision


def _cache_size(value):
    size = getsizeof(value)
    if isinstance(value, dict):
        size += sum(_cache_size(k) + _cache_size(v) for k, v in value.items())
    elif isinstance(value, (tuple, list)):
        size += sum(_cache_size(v) for v in value)
    return size


def update_pending_selection(pending, selected_ids, choices, committed):
    """Remember an unapplied selection across pages without changing analysis."""
    if any(file_id not in choices for file_id in selected_ids):
        raise ValueError('The catalogue page changed. Select the files again.')
    updated = {key: value for key, value in pending.items() if key not in choices}
    updated.update({key: dict(choices[key]) for key in selected_ids})
    if len(set(updated) | set(committed)) > MAX_COMPARISON_FILES:
        raise ValueError(f'Select at most {MAX_COMPARISON_FILES} saved photometry files for the local comparison.')
    pending.clear()
    pending.update(updated)


def selection_identity(url):
    return sha256(url.encode('utf-8')).hexdigest()


def _group_brand_search_values(rows):
    grouped = {}
    order = []
    for brand, normalized_source in rows:
        if brand not in grouped:
            grouped[brand] = []
            order.append(brand)
        grouped[brand].append(normalized_source)
    return tuple((brand, tuple(grouped[brand])) for brand in order)


def _read_brand_index(url, revision):
    key = (url, revision)
    cached = _brand_index_cache.get(key)
    if cached is not None:
        _brand_index_cache.move_to_end(key)
        return cached

    current_revision = revision
    last_rows = None
    for _ in range(2):
        rows = list_catalogue_manufacturer_search_index(url)
        last_rows = _group_brand_search_values(rows)
        try:
            after = catalogue_data_revision(url)
        except DatabaseError:
            return last_rows
        if after == current_revision:
            _brand_index_cache[(url, current_revision)] = last_rows
            _brand_index_cache.move_to_end((url, current_revision))
            while len(_brand_index_cache) > _BRAND_INDEX_CACHE_SIZE:
                _brand_index_cache.popitem(last=False)
            return last_rows
        current_revision = after

    # A busy catalogue can change during both scans. Return the last read for
    # this render, but leave it uncached so the next render must check again.
    return last_rows or ()


def invalidate_catalogue_cache():
    global _catalogue_cache_revision
    _catalogue_cache_revision += 1
    with _brand_index_lock:
        _brand_index_cache.clear()


def catalogue_cache_revision():
    return _catalogue_cache_revision


def get_count(url, manufacturer='', model='', *, cache=None):
    reader = lambda: count_catalogue(url, manufacturer=manufacturer, model=model,
                                     manufacturer_exact=bool(manufacturer))
    if cache is None:
        return reader()
    return cache.read(url, ('count', manufacturer, model), reader)[0]


def get_page(url, manufacturer='', model='', *, offset=0, cache=None):
    reader = lambda: list_catalogue(url, manufacturer=manufacturer, model=model,
                                    manufacturer_exact=bool(manufacturer),
                                    limit=PAGE_SIZE, offset=offset)
    if cache is None:
        return reader(), None
    return cache.read(url, ('page', manufacturer, model, offset, PAGE_SIZE), reader)


def get_brands(url, search=''):
    try:
        revision = catalogue_data_revision(url)
    except DatabaseError:
        # A missing/unreliable revision token disables cache reuse.
        return tuple(list_catalogue_manufacturers(url, search=search, limit=BRAND_LIMIT))

    with _brand_index_lock:
        rows = _read_brand_index(url, revision)
    search_key = normalize_manufacturer_search(url, search) if search.strip() else ''
    matches = []
    for brand, source_values in rows:
        if not search_key or any(search_key in value for value in source_values):
            matches.append(brand)
            if len(matches) == BRAND_LIMIT:
                break
    return tuple(matches)


def select_page(st, total, *, key):
    """Select a page through bounded 1000-page and 100-page ranges."""
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    blocks = (pages + PAGES_PER_RANGE - 1) // PAGES_PER_RANGE
    block = 1
    if blocks > 1:
        block = st.selectbox('Page range', range(1, blocks + 1), key=f'{key}_range',
            format_func=lambda b: f'{(b-1)*PAGES_PER_RANGE+1}–{min(b*PAGES_PER_RANGE, pages)}')
    first = (block - 1) * PAGES_PER_RANGE + 1
    last = min(block * PAGES_PER_RANGE, pages)
    subranges = (last - first + PAGES_PER_SUBRANGE) // PAGES_PER_SUBRANGE
    subrange = 1
    if subranges > 1:
        subrange = st.selectbox('Page range (100 pages)', range(1, subranges + 1),
                                key=f'{key}_subrange_{block}',
                                format_func=lambda n: f'{first+(n-1)*PAGES_PER_SUBRANGE}–'
                                                      f'{min(first+n*PAGES_PER_SUBRANGE-1, last)}')
    start = first + (subrange - 1) * PAGES_PER_SUBRANGE
    end = min(start + PAGES_PER_SUBRANGE - 1, last)
    page_key = f'{key}_{block}' if subrange == 1 else f'{key}_{block}_{subrange}'
    return st.selectbox('Catalogue page', range(start, end + 1), key=page_key)
