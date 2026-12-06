import json

import numpy as np
import pytest

from photolab.demo import make_ies
from photolab.features import build_feature
from photolab.ml_pipeline import HybridIndex, fit_index, load_index, save_index
from photolab.parsers import load_photometry


def _sample():
    kinds = ("narrow", "narrow_similar", "wide", "batwing", "oval", "asymmetric")
    items = [load_photometry(f"{kind}.ies", make_ies(kind, kind)) for kind in kinds]
    features = [build_feature(item) for item in items]
    return items, np.arange(1, len(items) + 1), features


def test_offline_artifact_roundtrip_and_self_exclusion(tmp_path):
    items, ids, features = _sample()
    arrays = fit_index(ids, [f.digest for f in features],
                       np.stack([f.vector for f in features]), components=2)
    output = tmp_path / "model"
    save_index(output, arrays, source="synthetic test")
    metadata, loaded = load_index(output)
    assert metadata["feature_version"]
    assert metadata["training_size"] == 4
    assert metadata["validation_size"] == 2
    np.testing.assert_allclose(loaded["embedding"], arrays["embedding"])
    results = HybridIndex(loaded).search(items[0], candidates=6, limit=3)
    assert len(results) == 3
    assert all(row["file_id"] != 1 for row in results)
    assert all(row["rmse"] >= 0 for row in results)


def test_artifact_refuses_wrong_feature_version(tmp_path):
    _, ids, features = _sample()
    arrays = fit_index(ids, [f.digest for f in features],
                       np.stack([f.vector for f in features]), components=2)
    output = tmp_path / "model"
    save_index(output, arrays, source="synthetic test")
    path = output / "metadata.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["feature_version"] = "wrong"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="feature contract"):
        load_index(output)
