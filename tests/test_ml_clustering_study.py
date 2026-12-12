from photolab.ml_clustering_study import _model
from sklearn.cluster import KMeans, MiniBatchKMeans


def test_ari_audit_uses_distinct_declared_estimators():
    kmeans = _model('kmeans', 123)
    minibatch = _model('minibatch', 123)
    assert isinstance(kmeans, KMeans)
    assert isinstance(minibatch, MiniBatchKMeans)
    assert kmeans.n_clusters == minibatch.n_clusters == 8
    assert kmeans.random_state == minibatch.random_state == 123
