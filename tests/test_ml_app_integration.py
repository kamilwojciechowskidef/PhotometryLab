from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest


@pytest.mark.parametrize('score,threshold,interpretation', [
    (.51, .42, 'Above model threshold'),
    (.42, .42, 'At model threshold'),
    (.31, .42, 'Below model threshold'),
    (np.nan, .42, 'Score unavailable'),
    (np.inf, .42, 'Score unavailable'),
    (.51, None, 'Model threshold unavailable'),
    (.51, np.inf, 'Model threshold unavailable'),
])
def test_streamlit_ml_panel_uses_saved_inference_and_keeps_quality_separate(
        monkeypatch, tmp_path, score, threshold, interpretation):
    from streamlit.testing.v1 import AppTest
    from photolab.demo import make_ies
    from photolab.parsers import load_photometry
    import photolab.database as database
    import photolab.ml_deployment as deployment
    import photolab.catalogue_controls as controls
    import photolab.ml_presentation as presentation

    item = load_photometry('catalogue.ies', make_ies('CAT-ML', 'oval'))
    monkeypatch.setattr(database, 'database_url', lambda: 'unused')
    monkeypatch.setattr(database, 'catalogue_data_revision', lambda url: 'stable-fixture')
    monkeypatch.setattr(database, 'list_catalogue', lambda *a, **k: [
        dict(file_id=81, filename='catalogue.ies', manufacturer='Example', model='Lamp',
             catalogue_number='CAT-ML', format='IES', sha256='81'*32)])
    stored_reads = []
    monkeypatch.setattr(database, 'load_stored_photometries',
                        lambda url, ids: stored_reads.append(tuple(ids)) or {81:item})
    monkeypatch.setattr(controls, 'list_catalogue', lambda *a, **k: database.list_catalogue(*a, **k))
    monkeypatch.setattr(controls, 'get_count', lambda *a, **k: 1)
    monkeypatch.setattr(controls, 'get_brands', lambda *a, **k: ('Example',))
    bundle = {'cluster_manifest': {'model_version':'cluster-fixture'},
              'anomaly_manifest': {'configuration':{'selected_tune_threshold':threshold}},
              'bundle_pair_sha256':'test-pair-sha'}
    loads=[]; predictions=[]
    monkeypatch.setattr(deployment, 'load_bundle_cached', lambda root: loads.append(root) or bundle)
    monkeypatch.setattr(deployment, 'predict_items', lambda items, model: (
        predictions.append([value.filename for value in items]) or
        {'cluster_labels':np.array([2]),'cluster_embedding':np.array([[.2,.3]+[0.]*30]),
         'anomaly_scores':np.array([score])}))
    monkeypatch.setenv('PHOTOLAB_ML_MODEL_DIR', str(tmp_path/'bundle'))
    monkeypatch.setenv('PHOTOLAB_ML_RESULTS_DIR', str(tmp_path/'scoring'))
    pca_builds = []
    original_pca = presentation.pca_figure
    def build_pca(*args, **kwargs):
        result = original_pca(*args, **kwargs)
        pca_builds.append(result)
        return result
    monkeypatch.setattr(presentation, 'pca_figure', build_pca)

    app=AppTest.from_file(Path(__file__).resolve().parents[1]/'app.py').run(timeout=30)
    app.checkbox(key='main_catalogue_browser').check().run(timeout=30)
    app.button(key='main_add_displayed').click().run(timeout=30)
    app.checkbox(key='load_ml_exploration').check().run(timeout=30)
    assert not app.exception
    assert loads and predictions == [['[DB 81] catalogue.ies']]
    reads_after_ml = list(stored_reads)
    app.run(timeout=30)
    assert predictions == [['[DB 81] catalogue.ies']]
    assert stored_reads == reads_after_ml
    assert len(pca_builds) == 1
    pca, = pca_builds
    assert sum(len(trace.x) for trace in pca.data) == 1
    trace, = pca.data
    assert list(trace.x) == [.2] and list(trace.y) == [.3]
    assert list(trace.ids) == ['input-1']
    assert trace.name == 'Cluster 2'
    assert trace.marker.color == presentation.CLUSTER_COLORS[2]
    assert trace.marker.size == 11
    assert any('first two PCA components' in message.value for message in app.caption)
    ml_table=next(frame.value for frame in app.dataframe if 'Anomaly score' in frame.value.columns)
    assert ml_table['Cluster ID'].tolist()==[2]
    assert ml_table['Luminaire ID'].tolist() == ['L1']
    assert ml_table['Threshold interpretation'].tolist() == [interpretation]
    assert 'Model threshold' in ml_table.columns
    if threshold is not None and np.isfinite(threshold):
        assert ml_table['Model threshold'].tolist() == [threshold]
    else:
        assert ml_table['Model threshold'].isna().all()
    legacy, csv = next(iter(app.session_state['_ml_result_table_cache'].values()))
    expected = pd.DataFrame([{'File': '[DB 81] catalogue.ies', 'PC1': .2, 'PC2': .3,
                              'Cluster': 'Cluster 2', 'Unusualness score': score,
                              'Data quality': ml_table['Data quality status'].iloc[0]}])
    pd.testing.assert_frame_equal(legacy, expected)
    assert csv == expected.to_csv(index=False, sep=';').encode('utf-8-sig')
    quality=next(frame.value for frame in app.dataframe if 'Quality status' in frame.value.columns)
    assert 'Quality status' in quality.columns
    assert any('does not mean a photometric error' in message.value for message in app.caption)


def test_streamlit_ml_panel_keeps_predictions_usable_when_models_are_missing(monkeypatch, tmp_path):
    from streamlit.testing.v1 import AppTest
    from photolab.demo import make_ies
    from photolab.parsers import load_photometry
    import photolab.database as database
    import photolab.ml_deployment as deployment
    import photolab.catalogue_controls as controls

    item = load_photometry('catalogue.ies', make_ies('CAT-ML', 'oval'))
    monkeypatch.setattr(database, 'database_url', lambda: 'unused')
    monkeypatch.setattr(database, 'list_catalogue', lambda *a, **k: [
        dict(file_id=81, filename='catalogue.ies', manufacturer='Example', model='Lamp',
             catalogue_number='CAT-ML', format='IES', sha256='81'*32)])
    monkeypatch.setattr(database, 'load_stored_photometries', lambda url, ids: {81:item})
    monkeypatch.setattr(controls, 'list_catalogue', lambda *a, **k: database.list_catalogue(*a, **k))
    monkeypatch.setattr(controls, 'get_count', lambda *a, **k: 1)
    monkeypatch.setattr(controls, 'get_brands', lambda *a, **k: ('Example',))
    monkeypatch.setattr(deployment, 'load_bundle_cached',
                        lambda root: (_ for _ in ()).throw(deployment.ModelBundleError('missing bundle')))
    monkeypatch.setenv('PHOTOLAB_ML_MODEL_DIR', str(tmp_path/'absent'))

    app = AppTest.from_file(Path(__file__).resolve().parents[1]/'app.py').run(timeout=30)
    app.checkbox(key='main_catalogue_browser').check().run(timeout=30)
    app.button(key='main_add_displayed').click().run(timeout=30)
    app.checkbox(key='load_ml_exploration').check().run(timeout=30)
    assert not app.exception
    assert any('Saved ML models are unavailable or incompatible' in message.value
               for message in app.warning)
