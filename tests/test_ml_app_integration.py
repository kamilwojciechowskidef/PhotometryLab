from pathlib import Path
from types import SimpleNamespace

import numpy as np


def test_streamlit_ml_panel_uses_saved_inference_and_keeps_quality_separate(monkeypatch, tmp_path):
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
    bundle = {'cluster_manifest': {'model_version':'cluster-fixture'},
              'anomaly_manifest': {'configuration':{'selected_tune_threshold':0.42}},
              'bundle_pair_sha256':'test-pair-sha'}
    loads=[]; predictions=[]
    monkeypatch.setattr(deployment, 'load_bundle_cached', lambda root: loads.append(root) or bundle)
    monkeypatch.setattr(deployment, 'predict_items', lambda items, model: (
        predictions.append([value.filename for value in items]) or
        {'cluster_labels':np.array([2]),'cluster_embedding':np.array([[.2,.3]+[0.]*30]),
         'anomaly_scores':np.array([.51])}))
    monkeypatch.setenv('PHOTOLAB_ML_MODEL_DIR', str(tmp_path/'bundle'))
    monkeypatch.setenv('PHOTOLAB_ML_RESULTS_DIR', str(tmp_path/'scoring'))

    app=AppTest.from_file(Path(__file__).resolve().parents[1]/'app.py').run(timeout=30)
    app.checkbox(key='main_catalogue_browser').check().run(timeout=30)
    app.button(key='main_add_displayed').click().run(timeout=30)
    app.checkbox(key='load_ml_exploration').check().run(timeout=30)
    assert not app.exception
    assert loads and predictions == [['[DB 81] catalogue.ies']]
    app.run(timeout=30)
    assert predictions == [['[DB 81] catalogue.ies']]
    ml_table=next(frame.value for frame in app.dataframe if 'Unusualness score' in frame.value.columns)
    assert ml_table['Cluster'].tolist()==['Cluster 2']
    assert 'Data quality' in ml_table.columns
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
