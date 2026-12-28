import numpy as np
import pandas as pd
import pytest

from photolab.ml_presentation import (CLUSTER_COLORS, pca_figure, prediction_table,
                                      score_figure, score_status)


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


@pytest.fixture
def projection():
    # Repeated filenames, scores AND indices must not determine identity.
    return pd.DataFrame({
        'File': ['same.ies'] * 8,
        'PC1': [index * .17 for index in range(8)],
        'PC2': [-index * .31 for index in range(8)],
        'Cluster': [f'Cluster {index}' for index in range(8)],
        'Unusualness score': [.51] * 8, 'Data quality': ['valid'] * 8,
    }, index=[0] * 8)


def test_pca_preserves_every_point_assignment_and_csv(projection):
    before = projection.copy(deep=True)
    csv = projection.to_csv(index=False, sep=';').encode('utf-8-sig')
    ids = [f'input-{index}' for index in range(8)]
    fig = pca_figure(projection, point_ids=ids)
    points = {identity: (x, y, trace.name) for trace in fig.data
              for identity, x, y in zip(trace.ids, trace.x, trace.y)}
    assert len(points) == sum(len(trace.x) for trace in fig.data) == len(projection)
    for index, row in enumerate(projection.itertuples(index=False)):
        assert points[ids[index]] == (row.PC1, row.PC2, f'Cluster {index}')
    pd.testing.assert_frame_equal(projection, before)
    assert projection.to_csv(index=False, sep=';').encode('utf-8-sig') == csv


@pytest.mark.parametrize('order', [list(reversed(range(8))), [7, 2, 0], [5], []])
def test_pca_colors_and_legend_are_stable_for_subsets(projection, order):
    fig = pca_figure(projection.iloc[order], point_ids=[f'row-{index}' for index in order])
    assert [trace.name for trace in fig.data] == [f'Cluster {index}' for index in sorted(order)]
    for trace in fig.data:
        cluster_id = int(trace.name.split()[-1])
        assert trace.marker.color == CLUSTER_COLORS[cluster_id]
        assert trace.legendrank == cluster_id


def test_pca_highlight_uses_ids_even_with_duplicate_names_and_scores(projection):
    frame = projection.iloc[[7, 2, 0]].copy()
    frame['Cluster'] = 'Cluster 2'
    fig = pca_figure(frame, point_ids=['db-7', 'upload-2', 'db-0'], selected_ids=['upload-2'])
    trace, = fig.data
    assert list(trace.ids) == ['db-7', 'upload-2', 'db-0']
    assert trace.customdata[:, 0].tolist() == list(trace.ids)
    assert trace.customdata[:, 1].tolist() == ['same.ies'] * 3
    assert list(trace.marker.size) == [8, 14, 8]
    assert list(trace.marker.symbol) == ['circle', 'diamond', 'circle']
    assert list(trace.marker.opacity) == [.35, 1, .35]
    assert trace.marker.color == CLUSTER_COLORS[2]


@pytest.mark.parametrize('selected', [[], ['a', 'b'], ['unknown']])
def test_pca_uniform_style_without_mixed_background(projection, selected):
    fig = pca_figure(projection.iloc[:2], point_ids=['a', 'b'], selected_ids=selected)
    assert all(trace.marker.size == 11 and trace.marker.opacity == .9 for trace in fig.data)


@pytest.mark.parametrize('ids', [[], ['a'], ['a', 'a']])
def test_pca_rejects_ambiguous_point_identity(projection, ids):
    with pytest.raises(ValueError, match='unique and match'):
        pca_figure(projection.iloc[:2], point_ids=ids)


def test_pca_hover_and_theme_inheritance_without_io(projection, monkeypatch):
    from pathlib import Path
    import builtins

    # Initialize Plotly before forbidding IO (lazy imports may read Python files).
    pca_figure(projection, point_ids=list(range(8)))
    def forbidden(*args, **kwargs):
        pytest.fail('PCA presentation must not read files')
    monkeypatch.setattr(builtins, 'open', forbidden)
    monkeypatch.setattr(Path, 'read_bytes', forbidden)
    monkeypatch.setattr(Path, 'read_text', forbidden)
    fig = pca_figure(projection, point_ids=list(range(8)))
    assert fig.layout.font.color is None
    assert fig.layout.paper_bgcolor == fig.layout.plot_bgcolor == 'rgba(0,0,0,0)'
    assert fig.layout.xaxis.automargin and fig.layout.yaxis.automargin
    assert fig.layout.legend.orientation == 'h'
    assert fig.layout.margin.b >= 100
    hover = fig.data[0].hovertemplate
    for label in ('Projection point:', 'Cluster ID:', 'PC1:', 'PC2:',
                  'Anomaly score:', 'Data quality status:'):
        assert label in hover


def test_score_ids_disambiguate_repeated_long_names_without_changing_values():
    frame = pd.DataFrame({'File': ['very-long-name-' * 15 + '.ies'] * 4,
                          'Anomaly score': [.51, .42, .31, .51],
                          'Threshold interpretation': [score_status(value, .42) for value in [.51, .42, .31, .51]]})
    before = frame.copy(deep=True)
    fig = score_figure(frame, .42)
    values = {identity: (score, data[0]) for trace in fig.data
              for identity, score, data in zip(trace.x, trace.y, trace.customdata)}
    assert values == {f'L{index+1}': (row['Anomaly score'], row['File']) for index, row in frame.iterrows()}
    assert list(fig.layout.xaxis.categoryarray) == ['L1', 'L2', 'L3', 'L4']
    assert fig.layout.legend.y > 1 and fig.layout.legend.yanchor == 'bottom'
    assert fig.layout.height - fig.layout.margin.t - fig.layout.margin.b >= 200
    pd.testing.assert_frame_equal(frame, before)


@pytest.mark.parametrize('background', [(255, 255, 255), (23, 22, 20)])
def test_cluster_seven_contrast_includes_opacity(background):
    assert CLUSTER_COLORS[:7] == ['#0072b2', '#d55e00', '#009e73', '#cc79a7',
                                  '#e69f00', '#56b4e9', '#7b61a8']
    color = tuple(int(CLUSTER_COLORS[7][index:index+2], 16) for index in (1, 3, 5))
    rendered = tuple(.9 * foreground + .1 * back for foreground, back in zip(color, background))
    def luminance(rgb):
        channels = [value / 255 for value in rgb]
        linear = [value / 12.92 if value <= .04045 else ((value + .055) / 1.055) ** 2.4 for value in channels]
        return sum(weight * value for weight, value in zip((.2126, .7152, .0722), linear))
    values = sorted([luminance(rendered), luminance(background)])
    assert (values[1] + .05) / (values[0] + .05) >= 3
