"""Conservative near-duplicate groups for leakage-safe sample splitting."""

from __future__ import annotations

import numpy as np
from sklearn.neighbors import NearestNeighbors


NEAR_DUPLICATE_RADIUS = 1e-4


def load_product_keys(connection, file_ids) -> list[tuple[str | None, str | None]]:
    """Fetch one available catalogue identity for each sampled file."""
    ids = [int(value) for value in file_ids]
    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT f.id, b.metadata->>'manufacturString', b.metadata->>'lumcat'
            FROM photolab.photometry_files f
            LEFT JOIN LATERAL (
                SELECT p.metadata FROM photolab.zip_bundle_assets a
                JOIN photolab.zip_product_bundles p ON p.id = a.bundle_id
                WHERE a.photometry_file_id = f.id ORDER BY a.bundle_id LIMIT 1
            ) b ON TRUE
            WHERE f.id = ANY(%s)
        """, (ids,))
        found = {int(i): (manufacturer, number) for i, manufacturer, number in cursor.fetchall()}
    if set(found) != set(ids):
        raise ValueError("Missing product metadata rows for sample")
    return [found[i] for i in ids]


def shape_groups(vectors: np.ndarray, product_keys=(), *, radius: float = NEAR_DUPLICATE_RADIUS) -> np.ndarray:
    """Connected components of rotation-close shapes and equal known product keys.

    Product keys are (manufacturer, catalogue number); missing fields do not link.
    The radius describes a leakage guard, not photometric interchangeability.
    """
    x = np.asarray(vectors, dtype=np.float32)
    if x.ndim != 2 or not np.isfinite(x).all() or radius <= 0:
        raise ValueError("Invalid shape vectors or radius")
    n = len(x)
    if product_keys and len(product_keys) != n:
        raise ValueError("Product key count does not match vectors")
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(a, b):
        parent[find(a)] = find(b)

    if x.shape[1] == 684:
        # FFT magnitude is invariant to cyclic C rotations. Its distance is a
        # lower bound on every rotation-aligned distance (Parseval + |a|-|b|).
        matrix = x.astype(np.float64).reshape(n, 36, 19)
        signature = np.abs(np.fft.rfft(matrix, axis=1, norm="ortho")).reshape(n, -1)
        search_radius = radius + 1e-9
    else:
        signature = x
        search_radius = radius
    neighbours = NearestNeighbors(radius=search_radius, metric="euclidean").fit(signature)
    for i, nearby in enumerate(neighbours.radius_neighbors(signature, return_distance=False)):
        for j in nearby:
            if j > i:
                j = int(j)
                if x.shape[1] != 684 or any(
                    np.sum((np.roll(matrix[i], shift, axis=0) - matrix[j]) ** 2) <= radius ** 2
                    for shift in range(36)
                ):
                    union(i, j)
    seen = {}
    for i, key in enumerate(product_keys):
        if key and len(key) == 2 and all(value and str(value).strip() for value in key):
            normalized = tuple(str(value).strip().casefold() for value in key)
            if normalized in seen:
                union(i, seen[normalized])
            else:
                seen[normalized] = i
    roots = [find(i) for i in range(n)]
    labels = {root: index for index, root in enumerate(sorted(set(roots)))}
    return np.asarray([labels[root] for root in roots], dtype=np.int64)
