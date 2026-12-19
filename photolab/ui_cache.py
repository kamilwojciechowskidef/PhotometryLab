"""Small per-session caches for tabular UI output."""
from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable, MutableMapping
from typing import Any

import pandas as pd


def table_payload(cache: MutableMapping, key: Any, rows: Callable[[], list[dict]], *,
                  maxsize: int = 16) -> tuple[pd.DataFrame, bytes]:
    """Memoize presentation-only DataFrame and CSV bytes in a caller-owned cache.

    The caller owns the cache (Streamlit session state), so values cannot cross
    users. The key must include every data/model revision that affects rows.
    """
    if key in cache:
        cache.move_to_end(key)
        return cache[key]
    frame = pd.DataFrame(rows())
    payload = (frame, frame.to_csv(index=False, sep=";").encode("utf-8-sig"))
    cache[key] = payload
    while len(cache) > maxsize:
        cache.popitem(last=False)
    return payload


def session_table_payload(session_state: MutableMapping, namespace: str, key: Any,
                          rows: Callable[[], list[dict]], *, maxsize: int = 16):
    cache = session_state.setdefault(namespace, OrderedDict())
    return table_payload(cache, key, rows, maxsize=maxsize)
