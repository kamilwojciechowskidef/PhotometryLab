"""Presentation helpers for saved ML predictions; never performs inference."""
from math import isfinite

import plotly.graph_objects as go

CLUSTER_COLORS = ['#0072b2', '#d55e00', '#009e73', '#cc79a7',
                  '#e69f00', '#56b4e9', '#7b61a8', '#888888']


def score_status(score, threshold):
    if not _is_finite(score):
        return 'Score unavailable'
    if not _is_finite(threshold):
        return 'Model threshold unavailable'
    if score > threshold:
        return 'Above model threshold'
    if score < threshold:
        return 'Below model threshold'
    return 'At model threshold'


def _is_finite(value):
    try:
        return isfinite(value)
    except (TypeError, ValueError, OverflowError):
        return False


def prediction_table(frame, threshold):
    """Build a display copy, preserving the legacy prediction/CSV payload."""
    result = frame.rename(columns={'Cluster': 'Cluster ID',
                                   'Unusualness score': 'Anomaly score',
                                   'Data quality': 'Data quality status'}).copy()
    result['Cluster ID'] = result['Cluster ID'].str.removeprefix('Cluster ').astype(int)
    result['Luminaire ID'] = [f'L{index + 1}' for index in range(len(result))]
    result['Model threshold'] = threshold if _is_finite(threshold) else None
    result['Threshold interpretation'] = [score_status(score, threshold)
                                           for score in result['Anomaly score']]
    return result[['Luminaire ID', 'File', 'Cluster ID', 'Anomaly score', 'Model threshold',
                   'Threshold interpretation', 'Data quality status']]


def pca_figure(frame, *, point_ids, selected_ids=()):
    """Plot existing coordinates using unique IDs scoped to this projection.

    IDs must follow row order; filenames and DataFrame indices may repeat.
    Selection is emphasized only when analyzed and background points coexist.
    """
    point_ids = list(point_ids)
    if len(point_ids) != len(frame) or len(set(point_ids)) != len(point_ids):
        raise ValueError('PCA point IDs must be unique and match the projection rows.')
    data = frame.assign(_point_id=point_ids)
    cluster_names = [f'Cluster {index}' for index in range(len(CLUSTER_COLORS))]
    if not set(data['Cluster']).issubset(cluster_names):
        raise ValueError('PCA cluster labels must use IDs 0–7.')
    selected = set(selected_ids).intersection(point_ids)
    highlight = bool(selected) and len(selected) < len(point_ids)
    result = go.Figure()
    for cluster_id, (label, color) in enumerate(zip(cluster_names, CLUSTER_COLORS)):
        rows = data[data['Cluster'] == label]
        if rows.empty:
            continue
        active = [identity in selected for identity in rows['_point_id']]
        result.add_trace(go.Scatter(
            x=rows['PC1'], y=rows['PC2'], ids=rows['_point_id'],
            mode='markers', name=label, legendgroup=label, legendrank=cluster_id,
            customdata=rows[['_point_id', 'File', 'Unusualness score', 'Data quality']].to_numpy(),
            hovertemplate=(
                '<b>%{customdata[1]}</b><br>Projection point: %{customdata[0]}'
                f'<br>Cluster ID: {cluster_id}'
                '<br>PC1: %{x:.6g}<br>PC2: %{y:.6g}'
                '<br>Anomaly score: %{customdata[2]:.6f}'
                '<br>Data quality status: %{customdata[3]}<extra></extra>'),
            marker=dict(
                color=color,
                size=[14 if value else 8 for value in active] if highlight else 11,
                symbol=['diamond' if value else 'circle' for value in active] if highlight else 'circle',
                opacity=[1 if value else .35 for value in active] if highlight else .9,
                line=dict(width=1, color='rgba(128,128,128,.7)'))))
    result.update_layout(
        height=490, template='none', paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)', font=dict(size=13),
        title=dict(text='Cluster projection · Fourier-PCA-32', font_size=17, x=.02),
        margin=dict(t=65, b=110, l=70, r=25), hovermode='closest',
        legend=dict(title_text='Cluster ID (group label)', orientation='h',
                    x=0, xanchor='left', y=-.24, yanchor='top', traceorder='normal'))
    for update in (result.update_xaxes, result.update_yaxes):
        update(automargin=True, gridcolor='rgba(128,128,128,.25)',
               zerolinecolor='rgba(128,128,128,.45)')
    result.update_xaxes(title='Principal component 1 (PCA units)')
    result.update_yaxes(title='Principal component 2 (PCA units)')
    return result


def score_figure(frame, threshold):
    frame = frame.copy()
    if 'Luminaire ID' not in frame:
        frame['Luminaire ID'] = [f'L{index + 1}' for index in range(len(frame))]
    fig = go.Figure()
    for label, color in [('Below model threshold', '#0072b2'),
                         ('At model threshold', '#e69f00'),
                         ('Above model threshold', '#d55e00')]:
        rows = frame[frame['Threshold interpretation'] == label]
        if len(rows):
            fig.add_trace(go.Bar(
                x=rows['Luminaire ID'], y=rows['Anomaly score'], name=label,
                customdata=rows[['File']].to_numpy(), marker_color=color,
                hovertemplate='<b>%{x}</b><br>%{customdata[0]}<br>Anomaly score: %{y:.6f}<extra>%{fullData.name}</extra>'))
    if _is_finite(threshold):
        fig.add_hline(y=threshold, line_dash='dash', line_color='#7b61a8',
                      annotation_text='Model threshold', annotation_position='top left')
    fig.update_layout(height=360, barmode='group', template='none', showlegend=True,
                      paper_bgcolor=None, plot_bgcolor=None,
                      xaxis_title='Luminaire ID (see table)', yaxis_title='Isolation Forest score',
                      margin=dict(t=90,b=65,l=68,r=24),
                      legend=dict(orientation='h',y=1.12,yanchor='bottom',x=0,xanchor='left'))
    fig.update_xaxes(categoryorder='array', categoryarray=frame['Luminaire ID'].tolist(), tickangle=0)
    return fig
