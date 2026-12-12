import numpy as np
import pytest
from sklearn.metrics import roc_auc_score

from photolab.ml_anomaly_benchmark import _best_f1_threshold, prepare
from photolab.ml_anomaly_study import corrupt, fit_detector, anomaly_scores, CORRUPTION_TYPES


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
    assert len(set(zip(tune['corruption_type'],tune['severity'])))==12
