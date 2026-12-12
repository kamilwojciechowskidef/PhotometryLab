import numpy as np
import pytest
import joblib
from sklearn.model_selection import GroupShuffleSplit

from photolab.ml_autoencoder_study import _encode, _fit_autoencoder


def test_autoencoder_uses_grouped_early_stopping_and_32d_latent(tmp_path):
    rng = np.random.default_rng(42)
    x = rng.random((96, 19), dtype=np.float32)
    groups = np.repeat(np.arange(24), 4)
    model, scaler, curve, summary = _fit_autoencoder(
        x, groups, seed=7, max_epochs=5, patience=2, max_seconds=30,
        checkpoint=tmp_path / "checkpoint.joblib")
    assert model.hidden_layer_sizes == (128, 32, 128)
    assert _encode(model, scaler, x[:3]).shape == (3, 32)
    assert curve and summary["best_epoch"] <= len(curve) <= 5
    assert (tmp_path / "checkpoint.joblib").is_file()
    assert np.isfinite(_encode(model, scaler, x[:3])).all()
    train_pos, stop_pos = next(GroupShuffleSplit(n_splits=1, train_size=.9,
                                                 random_state=7).split(x, groups=groups))
    assert set(groups[train_pos]).isdisjoint(groups[stop_pos])
    saved = joblib.load(tmp_path / "checkpoint.joblib")
    np.testing.assert_allclose(saved["scaler"].mean_, x[train_pos].mean(axis=0), rtol=1e-6)
    np.testing.assert_allclose(scaler.mean_, x.mean(axis=0), rtol=1e-6)


def test_autoencoder_rejects_insufficient_independent_groups():
    with pytest.raises(ValueError, match="groups"):
        _fit_autoencoder(np.ones((8, 4), dtype=np.float32), np.zeros(8), max_epochs=1)
