"""Backend failures retain private diagnostics without exposing paths in demo."""
from pathlib import Path
import logging

import numpy as np
import pytest
from streamlit.testing.v1 import AppTest


@pytest.mark.parametrize('failure', ['models', 'representatives', 'historical'])
def test_demo_ml_failures_hide_details_and_keep_private_traceback(monkeypatch, tmp_path, caplog, failure):
    import photolab.catalogue_controls as controls
    import photolab.database as database
    import photolab.ml_deployment as deployment
    import photolab.ml_pipeline as pipeline
    from photolab.demo import make_ies
    from photolab.parsers import load_photometry

    marker = 'private-backend-detail-5b2'
    item = load_photometry('sample.ies', make_ies('Privacy regression', 'oval'))
    monkeypatch.setenv('PHOTOLAB_DEMO_MODE', '1')
    monkeypatch.setenv('PHOTOLAB_ML_MODEL_DIR', str(tmp_path / marker / 'models'))
    monkeypatch.setenv('PHOTOLAB_ML_RESULTS_DIR', str(tmp_path / marker / 'results'))
    monkeypatch.setattr(database, 'database_url', lambda: 'unused')
    monkeypatch.setattr(database, 'catalogue_data_revision', lambda url: 'privacy-fixture')
    monkeypatch.setattr(database, 'list_catalogue', lambda *a, **k: [dict(
        file_id=81, filename='sample.ies', manufacturer='Example', model='Lamp',
        catalogue_number='Privacy', format='IES', sha256='81' * 32)])
    monkeypatch.setattr(database, 'load_stored_photometries', lambda *a, **k: {81: item})
    monkeypatch.setattr(controls, 'list_catalogue', lambda *a, **k: database.list_catalogue(*a, **k))
    monkeypatch.setattr(controls, 'get_count', lambda *a, **k: 1)
    monkeypatch.setattr(controls, 'get_brands', lambda *a, **k: ('Example',))
    def missing_models(root):
        raise deployment.ModelBundleError(f'Model artifact is missing: {root}/{marker}.joblib')
    bundle = {'cluster_manifest': {'model_version': 'privacy-fixture'},
              'anomaly_manifest': {'configuration': {'selected_tune_threshold': .42}},
              'bundle_pair_sha256': 'privacy-pair'}
    monkeypatch.setattr(deployment, 'load_bundle_cached', missing_models if failure == 'models' else lambda root: bundle)
    monkeypatch.setattr(deployment, 'predict_items', lambda *a: {
        'cluster_labels': np.array([2]), 'cluster_embedding': np.array([[.2, .3] + [0.] * 30]),
        'anomaly_scores': np.array([.31])})
    def missing_history(root):
        raise FileNotFoundError(2, 'No such file', str(tmp_path / marker / 'metadata.json'))
    monkeypatch.setattr(pipeline, 'load_index', missing_history)
    caplog.set_level(logging.ERROR)
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / 'app.py', default_timeout=30).run()
    app.checkbox(key='main_catalogue_browser').check().run()
    app.button(key='main_add_displayed').click().run()
    if failure == 'historical':
        app.button(key='offline_ml_search').click().run()
        expected = 'Historical PCA index is unavailable or incompatible. Contact the operator.'
    else:
        app.checkbox(key='load_ml_exploration').check().run()
        expected = ('Saved ML models are unavailable or incompatible. Contact the operator.'
                    if failure == 'models' else
                    'Could not load verified representative photometry. Predictions remain available.')
    assert not app.exception
    visible = '\n'.join(element.value for group in (app.warning, app.error, app.info) for element in group)
    assert expected in visible
    assert marker not in visible and str(tmp_path) not in visible
    assert 'No such file' not in visible and 'Traceback' not in visible
    assert any(record.exc_info and marker in str(record.exc_info[1]) for record in caplog.records)
    if failure == 'representatives':
        table, csv = next(iter(app.session_state['_ml_result_table_cache'].values()))
        assert table['PC1'].tolist() == [.2] and table['PC2'].tolist() == [.3]
        assert table['Unusualness score'].tolist() == [.31]
        assert csv == table.to_csv(index=False, sep=';').encode('utf-8-sig')


def test_demo_entrypoint_hides_client_errors_without_disabling_xsrf(monkeypatch, tmp_path):
    import os
    import runpy
    import sys
    import psycopg

    class Cursor:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def execute(self, *args): pass
        def fetchone(self): return next(self.rows)
        rows = iter([(False, False, False), None, None, None])
    class Connection:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def cursor(self): return Cursor()
    monkeypatch.setattr(psycopg, 'connect', lambda *a, **k: Connection())
    read_text = Path.read_text
    monkeypatch.setattr(Path, 'read_text', lambda path, *a, **k:
                        'postgresql://test-only' if path.as_posix() == '/run/secrets/database_url'
                        else read_text(path, *a, **k))
    for key, name in [('PHOTOLAB_FOURIER_INDEX_DIR', 'manifest.json'),
                      ('PHOTOLAB_FOURIER_MODEL_DIR', 'pca-32.npz'),
                      ('PHOTOLAB_ML_MODEL_DIR', 'clustering.json'),
                      ('PHOTOLAB_ML_RESULTS_DIR', 'representatives.json')]:
        directory = tmp_path / key
        directory.mkdir(); (directory / name).touch()
        monkeypatch.setenv(key, str(directory))
    monkeypatch.setattr(sys, 'path', list(sys.path))
    monkeypatch.setenv('DATABASE_URL', '')
    monkeypatch.setenv('PGOPTIONS', '')
    monkeypatch.setenv('PHOTOLAB_DEMO_MODE', '')
    calls = []
    monkeypatch.setattr(os, 'execvp', lambda executable, arguments: calls.append(arguments))
    runpy.run_path(str(Path(__file__).resolve().parents[1] / 'deploy/entrypoint.py'))
    arguments, = calls
    assert '--client.showErrorDetails=none' in arguments
    assert '--server.enableXsrfProtection=true' in arguments
    assert '--server.enableCORS=false' not in arguments
    assert os.environ['PHOTOLAB_DEMO_MODE'] == '1'
    assert os.environ['PGOPTIONS'] == '-c default_transaction_read_only=on'


def test_compose_exposes_only_required_benchmark_artifacts():
    import re
    content = (Path(__file__).resolve().parents[1] / 'compose.yaml').read_text(encoding='utf-8-sig')
    targets = re.findall(r'^\s+target:\s*(/app/benchmark\S*)\s*$', content, re.MULTILINE)
    assert set(targets) == {
        '/app/benchmark/ml-model-bundle-final-20261212',
        '/app/benchmark/ml-scoring-final2-20261212/representatives.json',
        '/app/benchmark/ml-scoring-final2-20261212/report.json',
    }
    assert len(targets) == 3
