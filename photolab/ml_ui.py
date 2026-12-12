"""Small UI decisions for exploratory ML controls."""

import numpy as np


def has_second_pca_dimension(explained_variance, threshold: float = 1e-10) -> bool:
    """Ignore a second PCA axis containing only floating point noise."""
    variance = np.asarray(explained_variance, dtype=float)
    return bool(variance.size > 1 and np.isfinite(variance[1]) and variance[1] > threshold)


def choose_cluster_count(st, item_count: int) -> int:
    """Use a slider only when more than one KMeans group count is available."""
    if item_count < 3:
        raise ValueError("KMeans exploration requires at least three luminaires.")
    maximum = min(6, item_count - 1)
    if maximum == 2:
        st.caption("Przy trzech oprawach dostępne są dokładnie dwie grupy KMeans.")
        return 2
    return st.slider("Number of KMeans groups", min_value=2, max_value=maximum,
                     value=min(3, maximum))
