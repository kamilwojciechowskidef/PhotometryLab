import numpy as np
import pytest
from sklearn.metrics import roc_auc_score

from photolab.ml_anomaly_benchmark import _best_f1_threshold, prepare, run
from photolab.analysis import _angular_weights
from photolab.ml_anomaly_study import (corrupt, fit_detector, anomaly_scores,
                                       CORRUPTION_TYPES, normalize_weighted,
                                       angular_inconsistency)


@pytest.mark.parametrize('kind', CORRUPTION_TYPES)
@pytest.mark.parametrize('severity', (1, 2, 3))
def test_corruptions_are_deterministic_finite_and_preserve_source(kind, severity):
    source = np.random.default_rng(42).random(684, dtype=np.float32)
    before = source.copy()
    a = corrupt(source, kind, severity, np.random.default_rng(7))
    b = corrupt(source, kind, severity, np.random.default_rng(7))
    np.testing.assert_array_equal(source, before)
    np.testing.assert_array_equal(a, b)
    assert np.isfinite(a).all() and a.min() >= 0 and a.max() > 0
    prepared = normalize_weighted(a)
    intensity = np.divide(prepared.reshape(36, 19), np.sqrt(_angular_weights())[0][None, :],
                          out=np.zeros((36, 19), dtype=np.float32),
                          where=np.sqrt(_angular_weights())[0][None, :] > 0)
    assert intensity.max() == pytest.approx(1.0, abs=1e-6)
    assert np.all(prepared.reshape(36, 19)[:, 0] == 0)


def test_common_normalization_uses_analysis_weights_and_roundtrips_visible_samples():
    rng = np.random.default_rng(42)
    intensity = rng.random((36, 19), dtype=np.float32)
    intensity /= intensity.max()
    w = _angular_weights()
    expected = intensity * np.sqrt(w)
    expected[:, 0] = 0
    normalized = normalize_weighted(expected.reshape(-1))
    np.testing.assert_allclose(normalized.reshape(36, 19), expected, atol=1e-7)
    np.testing.assert_allclose(normalize_weighted(normalized), normalized, atol=1e-7)
    old_scale_ratio = np.sqrt(np.sin(np.deg2rad(5.0)) / w[0, 1])
    assert old_scale_ratio == pytest.approx(20.7429, rel=1e-4)
    assert w[:, 0].sum() == 0


def test_angular_inconsistency_shifts_gamma_axis_within_selected_c_planes():
    x = np.broadcast_to(np.arange(19, dtype=np.float32), (36, 19)).copy()
    seed = 13
    start = int(np.random.default_rng(seed).integers(0, 36))
    width, shift = 5, 3
    result = angular_inconsistency(x, 2, np.random.default_rng(seed))
    selected = np.arange(start, start + width) % 36
    expected = x.copy()
    expected[selected] = np.roll(x[selected], shift, axis=1)
    np.testing.assert_array_equal(result, expected)


def test_threshold_is_selected_on_tuning_labels_and_detects_separable_test():
    scores = np.array([.1,.2,.3,.4])
    labels = np.array([0,0,1,1])
    threshold, precision, recall, f1 = _best_f1_threshold(scores, labels)
    assert threshold == .3
    assert (precision, recall, f1) == (1,1,1)
    assert roc_auc_score(labels, scores) == 1


def test_lof_outlier_and_novelty_modes_have_distinct_scoring_contracts():
    rng = np.random.default_rng(19)
    train = rng.normal(0, .2, (80, 4))
    novelty = fit_detector('lof', train, seed=3, lof_mode='novelty')
    query = np.array([[8,8,8,8]], dtype=float)
    assert anomaly_scores(novelty, 'lof', query)[0] > np.median(anomaly_scores(novelty, 'lof', train))
    outlier = fit_detector('lof', train, seed=3, lof_mode='outlier')
    with pytest.raises(ValueError, match='fitted observations'):
        anomaly_scores(outlier, 'lof', query, lof_mode='outlier')
    assert outlier.negative_outlier_factor_.shape == (len(train),)


def test_prepare_groups_all_corruption_variants_with_original(tmp_path):
    source = tmp_path/'source.npz'
    rng=np.random.default_rng(42)
    np.savez_compressed(source,file_ids=np.arange(120),weighted=rng.random((120,684),dtype=np.float32))
    out=tmp_path/'prepared'
    protocol=prepare(source,out,seed=8)
    roots=np.load(out/'roots.npz')
    tune=np.load(out/'tune_data.npz');test=np.load(out/'test_data.npz')
    train_ids=set(roots['file_ids'][roots['train_positions']])
    tune_ids=set(roots['file_ids'][roots['tune_positions']])
    test_ids=set(roots['file_ids'][roots['test_positions']])
    assert not (train_ids&tune_ids or train_ids&test_ids or tune_ids&test_ids)
    assert set(tune['root_ids'])==tune_ids and set(test['root_ids'])==test_ids
    assert protocol['split_root_counts']=={'train':72,'tune':24,'test':24}
    groups=roots['group_ids']
    assert not (set(groups[roots['train_positions']]) & set(groups[roots['tune_positions']]))
    assert not (set(groups[roots['train_positions']]) & set(groups[roots['test_positions']]))
    assert not (set(groups[roots['tune_positions']]) & set(groups[roots['test_positions']]))
    assert len(set(zip(tune['corruption_type'],tune['severity'])))==12
    assert (out/'protocol.sha256').is_file()
    assert set(protocol['prepared_artifacts_sha256']) == {'roots.npz','tune_data.npz','test_data.npz'}
    with pytest.raises(ValueError, match='artifact changed after freeze'):
        (out/'test_data.npz').write_bytes((out/'test_data.npz').read_bytes()+b'changed')
        run(out/'roots.npz', out/'run')
