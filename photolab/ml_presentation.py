"""Presentation helpers for saved ML predictions; never performs inference."""
from math import isfinite

import plotly.express as px
import plotly.graph_objects as go

CLUSTER_COLORS = ['#0072b2', '#d55e00', '#009e73', '#cc79a7',
                  '#e69f00', '#56b4e9', '#7b61a8', '#555555']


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
    result['Model threshold'] = threshold if _is_finite(threshold) else None
    result['Threshold interpretation'] = [score_status(score, threshold)
                                           for score in result['Anomaly score']]
    return result[['File', 'Cluster ID', 'Anomaly score', 'Model threshold',
                   'Threshold interpretation', 'Data quality status']]


def pca_figure(frame, labels, selected):
    result = px.scatter(frame, x='PC1', y='PC2', color='Cluster',
                        hover_name='File', hover_data=['Unusualness score', 'Data quality'],
                        title='Cluster projection · Fourier-PCA-32',
                        color_discrete_sequence=CLUSTER_COLORS)
    selected = set(selected)
    for trace in result.data:
        trace.marker.size = [13 if name in selected else 8 for name in trace.customdata[:, 0]] if trace.customdata is not None else 8
        trace.marker.line = dict(width=1, color='#f0ab00')
        trace.marker.opacity = .95 if selected else .58
    result.update_layout(height=470, template='none', paper_bgcolor=None,
        plot_bgcolor=None, font=dict(color=None, size=13),
        title=dict(font_size=17, x=.02), margin=dict(t=58, b=62, l=68, r=28),
        legend=dict(title_text='Cluster assignment', orientation='h',
                    x=.5, xanchor='center', y=-.2, yanchor='top'))
    result.update_xaxes(title='Principal component 1 (PCA units)', gridcolor='rgba(128,128,128,.25)')
    result.update_yaxes(title='Principal component 2 (PCA units)', gridcolor='rgba(128,128,128,.25)')
    return result


def score_figure(frame, threshold):
    fig = go.Figure()
    for label, color in [('Below model threshold', '#0072b2'),
                         ('At model threshold', '#e69f00'),
                         ('Above model threshold', '#d55e00')]:
        rows = frame[frame['Threshold interpretation'] == label]
        if len(rows):
            fig.add_trace(go.Bar(x=rows['File'], y=rows['Anomaly score'], name=label,
                                 marker_color=color, hovertemplate='%{x}<br>Score: %{y:.6f}<extra>%{fullData.name}</extra>'))
    if _is_finite(threshold):
        fig.add_hline(y=threshold, line_dash='dash', line_color='#7b61a8',
                      annotation_text='Model threshold', annotation_position='top left')
    fig.update_layout(height=300, barmode='group', template='none',
                      paper_bgcolor=None, plot_bgcolor=None,
                      xaxis_title='Analyzed luminaire', yaxis_title='Isolation Forest score',
                      margin=dict(t=54,b=70,l=68,r=24), legend=dict(orientation='h',y=-.3,x=.5,xanchor='center'))
    return fig
