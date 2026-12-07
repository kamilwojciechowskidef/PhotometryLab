"""Shared candidate eligibility rules for offline retrieval evaluation."""

from __future__ import annotations

import numpy as np


def product_key(row):
    """Use the same conservative product identity as the split procedure."""
    values = (row.get("manufacturer"), row.get("catalogue_number"))
    if not all(value and str(value).strip() for value in values):
        return None
    return tuple(str(value).strip().casefold() for value in values)


def eligible_candidates(rows, query_position):
    """Return a mask and audit counts; unknown product identities remain eligible."""
    if not 0 <= query_position < len(rows):
        raise ValueError("Invalid query position")
    query = rows[query_position]
    if not query.get("feature_digest") or query.get("file_id") is None:
        raise ValueError("Query requires file ID and feature digest")
    key = product_key(query)
    mask = np.ones(len(rows), dtype=bool)
    counts = {"query": 0, "same_digest": 0, "same_product": 0,
              "missing_product_metadata": 0}
    for i, row in enumerate(rows):
        if row.get("file_id") is None or not row.get("feature_digest"):
            raise ValueError("Candidate requires file ID and feature digest")
        candidate_key = product_key(row)
        if candidate_key is None:
            counts["missing_product_metadata"] += 1
        if row["file_id"] == query["file_id"]:
            reason = "query"
        elif row["feature_digest"] == query["feature_digest"]:
            reason = "same_digest"
        elif key is not None and candidate_key == key:
            reason = "same_product"
        else:
            continue
        mask[i] = False
        counts[reason] += 1
    counts["query_missing_product_metadata"] = int(key is None)
    counts["eligible"] = int(mask.sum())
    return mask, counts


def filter_candidate_order(order, eligible, limit):
    """Apply eligibility before limiting any method's ordered candidate list."""
    if limit < 1:
        raise ValueError("Candidate limit must be positive")
    result = []
    seen = set()
    for position in order:
        i = int(position)
        if i < 0 or i >= len(eligible) or i in seen:
            raise ValueError("Invalid or repeated candidate position")
        seen.add(i)
        if eligible[i]:
            result.append(i)
            if len(result) == limit:
                break
    return result
