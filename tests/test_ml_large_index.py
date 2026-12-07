import csv

import numpy as np
import pytest

from photolab.ml_fourier_pca import fourier_magnitude
from photolab.ml_large_index import benchmark


def test_large_index_excludes_query_and_matches_exact_reference(tmp_path, monkeypatch):
    rng = np.random.default_rng(42)
    vectors = rng.random((105, 684), dtype=np.float32)
    rows = [dict(file_id=i, feature_digest=str(i), manufacturer="m", catalogue_number=str(i))
            for i in range(len(vectors))]
    base = {"file_ids": np.array([0]), "validation_ids": np.array([0]),
            "vectors": vectors[:1]}
    features = fourier_magnitude(vectors)
    model = {"mean": np.zeros(features.shape[1], dtype=np.float32),
             "components": np.eye(features.shape[1], dtype=np.float32)[:32]}
    monkeypatch.setattr("photolab.ml_large_index.load_inputs", lambda *a: (rows, base, model))
    monkeypatch.setattr("photolab.ml_large_index.load_export", lambda *a, **k: (rows, vectors))
    monkeypatch.setattr("photolab.ml_large_index._digest", lambda _: "hash")
    report = benchmark(tmp_path, tmp_path, tmp_path, tmp_path, tmp_path, tmp_path / "out",
                       size=105, query_count=1, pool=104)
    assert report["recall_mean"] == 1
    assert report["index_size"] == 105
    with np.load(tmp_path / "out" / "index.npz", allow_pickle=False) as index:
        assert index["embedding"].shape == (105, 32)
        assert index["file_ids"].tolist() == list(range(105))
    with (tmp_path / "out" / "per_query.csv").open(encoding="utf-8", newline="") as handle:
        item = next(csv.DictReader(handle))
    assert int(item["retrieved"]) == 104
    with pytest.raises(FileExistsError):
        benchmark(tmp_path, tmp_path, tmp_path, tmp_path, tmp_path, tmp_path / "out", size=105)
