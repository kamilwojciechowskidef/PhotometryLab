"""Isolated Docker smoke: real saved models, synthetic input, no database/network."""
import os
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
from streamlit.testing.v1 import AppTest

from photolab.demo import make_ies
from photolab.parsers import load_photometry
from photolab.ml_deployment import load_bundle_cached, predict_items
from photolab.ml_presentation import CLUSTER_COLORS, score_status


def main():
    item = load_photometry('smoke.ies', make_ies('ML-SMOKE', 'oval'))
    bundle = load_bundle_cached(os.environ['PHOTOLAB_ML_MODEL_DIR'])
    expected = predict_items([item], bundle)
    predictions = []

    def infer(items, model):
        result = predict_items(items, model)
        predictions.append(result)
        return result

    with (
        patch('photolab.database.database_url', return_value='unused'),
        patch('photolab.database.list_catalogue', return_value=[dict(
            file_id=81, filename='smoke.ies', manufacturer='Example', model='Lamp',
            catalogue_number='ML-SMOKE', format='IES', sha256='81' * 32)]),
        patch('photolab.database.load_stored_photometries', return_value={81: item}),
        patch('photolab.catalogue_controls.get_count', return_value=1),
        patch('photolab.catalogue_controls.get_brands', return_value=('Example',)),
        patch('photolab.ml_deployment.predict_items', side_effect=infer),
    ):
        app = AppTest.from_file(Path('/app/app.py')).run(timeout=30)
        app.checkbox(key='main_catalogue_browser').check().run(timeout=30)
        app.button(key='main_add_displayed').click().run(timeout=30)
        app.checkbox(key='load_ml_exploration').check().run(timeout=30)
        assert not app.exception, app.exception
        app.run(timeout=30)
        assert not app.exception, app.exception
        assert len(predictions) == 1
        for key in ('cluster_labels', 'cluster_embedding', 'anomaly_scores'):
            np.testing.assert_array_equal(predictions[0][key], expected[key])
        table = next(f.value for f in app.dataframe if 'Anomaly score' in f.value.columns)
        threshold = bundle['anomaly_manifest']['configuration']['selected_tune_threshold']
        assert table['Model threshold'].iloc[0] == threshold
        assert table['Threshold interpretation'].iloc[0] == score_status(
            expected['anomaly_scores'][0], threshold)
        legacy, csv = next(iter(app.session_state['_ml_result_table_cache'].values()))
        baseline = pd.DataFrame([{
            'File': '[DB 81] smoke.ies', 'PC1': expected['cluster_embedding'][0, 0],
            'PC2': expected['cluster_embedding'][0, 1],
            'Cluster': f"Cluster {int(expected['cluster_labels'][0])}",
            'Unusualness score': expected['anomaly_scores'][0],
            'Data quality': table['Data quality status'].iloc[0],
        }])
        pd.testing.assert_frame_equal(legacy, baseline)
        assert csv == baseline.to_csv(index=False, sep=';').encode('utf-8-sig')
        pca = next(iter(app.session_state['_ml_figure_cache'].values()))
        trace, = pca.data
        np.testing.assert_array_equal(trace.x, expected['cluster_embedding'][:, 0])
        np.testing.assert_array_equal(trace.y, expected['cluster_embedding'][:, 1])
        cluster_id = int(expected['cluster_labels'][0])
        assert trace.name == f'Cluster {cluster_id}'
        assert trace.marker.color == CLUSTER_COLORS[cluster_id]
        assert list(trace.ids) == ['input-1']
        assert trace.marker.size == 11
        assert len(app.get('plotly_chart')) >= 2
    print('PASS: Docker AppTest, real model threshold, identical predictions, PCA coordinates and CSV, stable cluster color, cached rerun.')


if __name__ == '__main__':
    main()
