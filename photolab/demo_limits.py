"""Admission limits for the single-process demonstration; no ranking changes."""
from contextlib import contextmanager
from threading import BoundedSemaphore

MAX_UPLOAD_FILES = 5
MAX_UPLOAD_BYTES = 5_000_000  # Same decimal limit as the existing parser.
MAX_UPLOAD_TOTAL_BYTES = 25_000_000
_SEARCH_SLOT = BoundedSemaphore(1)


def validate_upload_sizes(sizes):
    sizes = list(sizes)
    if len(sizes) > MAX_UPLOAD_FILES:
        raise ValueError('Demonstration accepts at most 5 uploaded files per session.')
    if any(size < 0 or size > MAX_UPLOAD_BYTES for size in sizes):
        raise ValueError('Each file must be at most 5,000,000 bytes.')
    if sum(sizes) > MAX_UPLOAD_TOTAL_BYTES:
        raise ValueError('Uploaded files exceed the session byte limit.')


@contextmanager
def search_slot(enabled=True):
    acquired = False
    if enabled:
        acquired = _SEARCH_SLOT.acquire(blocking=False)
        if not acquired:
            raise ValueError('Catalogue search is busy. Please retry after the current search finishes.')
    try:
        yield
    finally:
        if acquired:
            _SEARCH_SLOT.release()
