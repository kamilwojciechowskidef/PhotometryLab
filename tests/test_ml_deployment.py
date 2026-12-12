import json
import platform

import joblib
import numpy as np
import pytest
import sklearn
from sklearn.cluster import MiniBatchKMeans
from sklearn.decomposition import PCA
from sklearn.ensemble import IsolationForest

from photolab.features import FEATURE_VERSION, build_feature
from photolab.ml_deployment import (_digest, load_bundle, predict_items,
                                    predict_vectors, verify_representative_records,
                                    _peak_rss_bytes)
from photolab.ml_fourier_pca import REPRESENTATION_VERSION
from photolab.ml_inspect import inspect_file
from photolab.parsers import load_photometry


def make_bundle(root):
    rng = np.random.default_rng(42)
    cluster_pca = PCA(32, svd_solver='randomized', random_state=11).fit(rng.normal(size=(120, 361)))
    anomaly_pca = PCA(32, svd_solver='randomized', random_state=12).fit(rng.normal(size=(120, 361)))
    cluster_model = MiniBatchKMeans(n_clusters=8, random_state=13, n_init=3, batch_size=32).fit(
        rng.normal(size=(200, 32)))
    anomaly_model = IsolationForest(n_estimators=20, random_state=14, n_jobs=1).fit(
        rng.normal(size=(200, 32)))
    (root/'clustering').mkdir(parents=True)
    (root/'anomaly').mkdir()
    entries = {}
    for key, path, model in (
        ('cluster_pca',root/'clustering'/'pca.joblib',cluster_pca),
        ('cluster_estimator',root/'clustering'/'model.joblib',cluster_model),
        ('anomaly_pca',root/'anomaly'/'pca.joblib',anomaly_pca),
        ('anomaly_estimator',root/'anomaly'/'model.joblib',anomaly_model),
    ):
        joblib.dump(model,path)
        entries[key]={'file':path.relative_to(root).as_posix(),'sha256':_digest(path)}
    versions={'python':platform.python_version(),'numpy':np.__version__,'scikit_learn':sklearn.__version__}
    common={'schema_version':1,'feature_version':FEATURE_VERSION,
            'representation_version':REPRESENTATION_VERSION,'dimensions':{'input':684,'fourier':361,'pca':32},
            'versions':versions}
    cluster={**common,'model_version':'test-cluster-v1','task':'clustering',
             'pca_fit_scope':'clustering comparison sample only',
             'artifacts':{'pca':{'file':entries['cluster_pca']['file'],'sha256':entries['cluster_pca']['sha256']},
                          'estimator':{'file':entries['cluster_estimator']['file'],'sha256':entries['cluster_estimator']['sha256']}}}
    anomaly={**common,'model_version':'test-if-v1','task':'synthetic-anomaly-screening',
             'pca_fit_scope':'normal training roots only',
             'configuration':{'selected_tune_threshold':0.5},
             'artifacts':{'pca':{'file':entries['anomaly_pca']['file'],'sha256':entries['anomaly_pca']['sha256']},
                          'estimator':{'file':entries['anomaly_estimator']['file'],'sha256':entries['anomaly_estimator']['sha256']}}}
    for filename, manifest in (('clustering.json',cluster),('anomaly.json',anomaly)):
        (root/filename).write_text(json.dumps(manifest),encoding='utf-8')
    return root


def test_saved_bundle_predictions_are_finite_and_repeatable(tmp_path):
    root=make_bundle(tmp_path/'bundle')
    bundle=load_bundle(root,manifest_dir=root)
    rng=np.random.default_rng(100)
    values=rng.random((3,684),dtype=np.float32)
    first=predict_vectors(values,bundle)
    second=predict_vectors(values,bundle)
    np.testing.assert_array_equal(first['cluster_labels'],second['cluster_labels'])
    np.testing.assert_array_equal(first['anomaly_scores'],second['anomaly_scores'])
    assert np.isfinite(first['cluster_embedding']).all()
    assert (first['cluster_labels'] >= 0).all()


def test_loader_refuses_changed_model_bytes(tmp_path):
    root=make_bundle(tmp_path/'bundle')
    model=root/'anomaly'/'model.joblib'
    model.write_bytes(model.read_bytes()+b'corruption')
    with pytest.raises(ValueError,match='SHA-256'):
        load_bundle(root,manifest_dir=root)


def test_loader_accepts_manifest_line_endings_but_rejects_content_change(tmp_path):
    import shutil
    root = make_bundle(tmp_path/'bundle')
    manifests = tmp_path/'tracked'
    manifests.mkdir()
    for name in ('clustering.json', 'anomaly.json'):
        data = (root/name).read_bytes()
        (root/name).write_bytes(data.replace(b'{', b'{\r\n', 1))
        (manifests/name).write_bytes(data.replace(b'{', b'{\n', 1))
    load_bundle(root, manifest_dir=manifests)
    (manifests/'clustering.json').write_bytes((manifests/'clustering.json').read_bytes()+b' ')
    with pytest.raises(ValueError, match='differs'):
        load_bundle(root, manifest_dir=manifests)


def test_cli_and_application_share_prediction_path_for_real_parsed_photometry(tmp_path,monkeypatch,capsys):
    from photolab.demo import make_ies
    import photolab.ml_inspect as cli
    import sys

    root=make_bundle(tmp_path/'bundle')
    monkeypatch.setattr(cli,'load_bundle',lambda path,manifest_dir=None:load_bundle(root,manifest_dir=root))
    file=tmp_path/'sample.ies'
    file.write_bytes(make_ies('Fixture','oval'))
    result=inspect_file(file,root,manifest_dir=root)
    item=load_photometry(file.name,file.read_bytes())
    bundle=load_bundle(root,manifest_dir=root)
    ui_prediction=predict_items([item],bundle)
    assert result['statistical_unusualness']['cluster']==int(ui_prediction['cluster_labels'][0])
    assert 0 <= result['statistical_unusualness']['cluster'] <= 7
    assert result['statistical_unusualness']['isolation_forest_score']==pytest.approx(
        float(ui_prediction['anomaly_scores'][0]),abs=0)
    assert result['statistical_unusualness']['threshold_is_photometric_error_verdict'] is False
    assert 'status' in result['quality']
    monkeypatch.setattr(sys,'argv',['ml_inspect',str(file),'--bundle',str(root)])
    cli.main()
    cli_output=json.loads(capsys.readouterr().out)
    assert cli_output['statistical_unusualness']==result['statistical_unusualness']


def test_representative_check_accepts_current_feature_and_real_cluster_id(tmp_path):
    from photolab.demo import make_ies

    root = make_bundle(tmp_path/'bundle')
    bundle = load_bundle(root, manifest_dir=root)
    item = load_photometry('sample.ies', make_ies('Fixture', 'oval'))
    prediction = predict_items([item], bundle)
    row = {'file_id': 123, 'cluster': int(prediction['cluster_labels'][0]),
           'feature_digest': build_feature(item).digest}
    verify_representative_records([row], {123: item}, bundle)
    with pytest.raises(ValueError, match='stale'):
        verify_representative_records([{**row, 'feature_digest': 'stale'}], {123: item}, bundle)


def test_peak_rss_reports_process_high_water_mark():
    peak = _peak_rss_bytes()
    assert peak is None or peak > 0
