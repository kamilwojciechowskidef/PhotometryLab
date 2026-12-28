import numpy as np
import pandas as pd
import pytest

from photolab.ml_presentation import prediction_table, score_figure, score_status


@pytest.mark.parametrize('score,threshold,expected', [
    (.51, .42, 'Above model threshold'),
    (.31, .42, 'Below model threshold'),
    (.42, .42, 'At model threshold'),
    (0., 0., 'At model threshold'),
    (np.nextafter(.42, 0), .42, 'Below model threshold'),
    (np.nextafter(.42, 1), .42, 'Above model threshold'),
])
def test_score_status_boundary(score, threshold, expected):
    assert score_status(score, threshold) == expected


@pytest.mark.parametrize('missing', [None, np.nan, np.inf, -np.inf, pd.NA])
def test_score_status_unavailable(missing):
    assert score_status(missing, .42) == 'Score unavailable'
    assert score_status(.42, missing) == 'Model threshold unavailable'
    assert score_status(missing, missing) == 'Score unavailable'


def test_display_keeps_source_and_csv_identical():
    source = pd.DataFrame({'File': ['a', 'b', 'c'], 'PC1': [1, 2, 3], 'PC2': [3, 2, 1],
                           'Cluster': ['Cluster 2', 'Cluster 0', 'Cluster 7'],
                           'Unusualness score': [.51, .42, .31],
                           'Data quality': ['valid', 'warning', 'valid']})
    before = source.copy(deep=True)
    csv = source.to_csv(index=False).encode('utf-8-sig')
    display = prediction_table(source, .42)
    assert display['Cluster ID'].tolist() == [2, 0, 7]
    assert display['Anomaly score'].tolist() == [.51, .42, .31]
    assert display['Model threshold'].tolist() == [.42] * 3
    assert display['Data quality status'].tolist() == ['valid', 'warning', 'valid']
    fig = score_figure(display, .42)
    assert {trace.name for trace in fig.data} == {
        'Above model threshold', 'At model threshold', 'Below model threshold'}
    assert fig.layout.shapes[0].y0 == .42
    pd.testing.assert_frame_equal(source, before)
    assert source.to_csv(index=False).encode('utf-8-sig') == csv


@pytest.mark.parametrize('threshold', [None, np.nan, np.inf, -np.inf])
def test_chart_omits_unavailable_threshold(threshold):
    frame = pd.DataFrame({'File': ['a'], 'Anomaly score': [.42],
                          'Threshold interpretation': [score_status(.42, threshold)]})
    fig = score_figure(frame, threshold)
    assert not fig.layout.shapes
    assert not fig.data
