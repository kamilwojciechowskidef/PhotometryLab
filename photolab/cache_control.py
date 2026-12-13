"""Conservative helpers for caching data read from the mutable catalogue."""
from __future__ import annotations

from collections.abc import Callable
from collections import OrderedDict
from hashlib import sha256
from typing import TypeVar

from . import database
from .database import DatabaseError

T = TypeVar('T')
REVISION_UNSET = object()


def catalogue_revision_or_none(url: str) -> str | None:
    """Return the cluster WAL token, or None when cache reuse is unsafe."""
    return _revision_or_none(url, database.catalogue_data_revision)


def _revision_or_none(url, revision_reader):
    try:
        return revision_reader(url)
    except DatabaseError:
        return None


def read_with_catalogue_revision(url: str, reader: Callable[[], T], *,
                                 attempts: int = 2,
                                 revision_reader: Callable[[str], str] | None = None
                                 ) -> tuple[T, str | None]:
    """Read fresh data and return a reusable token only for a stable read.

    A missing token never prevents the read. A changed token gets one bounded
    retry; repeated changes return the last value for this request, uncached.
    Reader exceptions propagate so failures are never stored as results.
    """
    if attempts < 1:
        raise ValueError('At least one catalogue read attempt is required.')
    revision_reader = revision_reader or database.catalogue_data_revision
    value: T
    for _ in range(attempts):
        before = _revision_or_none(url, revision_reader)
        value = reader()
        after = _revision_or_none(url, revision_reader)
        if before is not None and before == after:
            return value, before
        if before is None or after is None:
            return value, None
    return value, None


def cached_catalogue_read(cache: OrderedDict, url: str, key_parts: object,
                          reader: Callable[[], T], *, invalidation: int = 0,
                          maxsize: int = 8,
                          revision_override=REVISION_UNSET,
                          revision_reader: Callable[[str], str] | None = None
                          ) -> tuple[T, str | None]:
    """Return a cached value only while both database identity and revision fit."""
    revision_reader = revision_reader or database.catalogue_data_revision
    identity = sha256(url.encode('utf-8')).hexdigest()
    revision = (_revision_or_none(url, revision_reader)
                if revision_override is REVISION_UNSET else revision_override)
    if revision is not None:
        key = (identity, key_parts, revision, invalidation)
        if key in cache:
            cache.move_to_end(key)
            return cache[key], revision

    value, stable_revision = read_with_catalogue_revision(
        url, reader, revision_reader=revision_reader)
    if stable_revision is not None:
        key = (identity, key_parts, stable_revision, invalidation)
        cache[key] = value
        cache.move_to_end(key)
        while len(cache) > maxsize:
            cache.popitem(last=False)
    return value, stable_revision
