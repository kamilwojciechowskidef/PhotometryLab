from collections import OrderedDict

import pytest

from photolab.cache_control import cached_catalogue_read, read_with_catalogue_revision
from photolab.database import DatabaseError


def test_missing_revision_reads_fresh_each_time_without_caching():
    cache = OrderedDict()
    reads = []

    def no_revision(_url):
        raise DatabaseError('WAL token unavailable')

    def read():
        reads.append(len(reads) + 1)
        return reads[-1]

    assert cached_catalogue_read(cache, 'db-a', ('ids',), read,
                                 revision_reader=no_revision) == (1, None)
    assert cached_catalogue_read(cache, 'db-a', ('ids',), read,
                                 revision_reader=no_revision) == (2, None)
    assert len(reads) == 2
    assert not cache


def test_cache_key_includes_database_identity_and_explicit_invalidation():
    cache = OrderedDict()
    reads = []
    revision = lambda _url: '0/10'
    read = lambda: reads.append(True) or object()

    first, _ = cached_catalogue_read(cache, 'db-a', ('ids',), read,
                                     revision_reader=revision)
    assert cached_catalogue_read(cache, 'db-a', ('ids',), read,
                                 revision_reader=revision)[0] is first
    cached_catalogue_read(cache, 'db-b', ('ids',), read, revision_reader=revision)
    cached_catalogue_read(cache, 'db-a', ('ids',), read, invalidation=1,
                          revision_reader=revision)
    assert len(reads) == 3


def test_changed_revision_invalidates_previous_cache_entry():
    cache = OrderedDict()
    revision = ['0/1']
    reads = []

    def read():
        reads.append(len(reads) + 1)
        return reads[-1]

    assert cached_catalogue_read(cache, 'db', (), read,
                                 revision_reader=lambda _url: revision[0])[0] == 1
    assert cached_catalogue_read(cache, 'db', (), read,
                                 revision_reader=lambda _url: revision[0])[0] == 1
    revision[0] = '0/2'
    assert cached_catalogue_read(cache, 'db', (), read,
                                 revision_reader=lambda _url: revision[0])[0] == 2
    assert reads == [1, 2]


def test_cache_read_rechecks_revision_and_retries_during_change():
    cache = OrderedDict()
    revisions = iter(['0/1', '0/1', '0/2', '0/2', '0/2'])
    reads = []

    def read():
        reads.append(len(reads) + 1)
        return reads[-1]

    value, stable = cached_catalogue_read(cache, 'db', (), read,
                                          revision_reader=lambda _url: next(revisions))
    assert (value, stable) == (2, '0/2')
    assert reads == [1, 2]


def test_reader_exception_is_not_cached():
    cache = OrderedDict()
    revision = lambda _url: '0/1'

    def broken():
        raise OSError('temporary read failure')

    with pytest.raises(OSError):
        cached_catalogue_read(cache, 'db', (), broken, revision_reader=revision)
    assert not cache


def test_read_with_revision_returns_uncached_value_after_repeated_changes():
    revisions = iter(['0/1', '0/2', '0/2', '0/3'])
    reads = []
    value, revision = read_with_catalogue_revision(
        'db', lambda: reads.append(1) or len(reads), attempts=2,
        revision_reader=lambda _url: next(revisions),
    )
    assert value == 2
    assert revision is None
    assert len(reads) == 2
