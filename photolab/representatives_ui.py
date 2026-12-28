"""Presentation of verified, measured representatives; no data access or inference."""
from html import escape

import numpy as np
import plotly.graph_objects as go
import streamlit as st

VIEW_VERSION = 'representatives-presentation-1'
CONFIG = dict(displaylogo=False, toImageButtonOptions=dict(format='png', scale=2))
_CSS = '''<style>
.st-key-ml_representative_grid {container-type: inline-size;}
.st-key-ml_representative_cards [data-testid="stHorizontalBlock"] {
    display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 1rem;
}
.st-key-ml_representative_cards [data-testid="stColumn"] {
    width: 100% !important; min-width: 0 !important; flex: none !important;
}
@container (max-width: 1199px) {
    .st-key-ml_representative_cards [data-testid="stHorizontalBlock"] {
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }
}
.ml-representative-label {height: 76px; min-width: 0; line-height: 1.5;}
.ml-representative-label strong {display: block; font-size: 1.1rem;}
.ml-representative-label span {
    display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
</style>'''


def representative_polar(item):
    """Retain the original four nearest native cuts and shared normalization."""
    curves = []
    for target_c in (0, 90, 180, 270):
        row = int(np.argmin(np.abs(item.c_angles - target_c)))
        curves.append((row, item.intensity[row]))
    maximum = max((float(np.max(values)) for _, values in curves), default=0.0)
    figure = go.Figure()
    seen = set()
    styles = {}
    if maximum > 0:
        for index, (row, values) in enumerate(curves):
            style = styles.setdefault(row, index)
            figure.add_trace(go.Scatterpolar(
                r=values / maximum, theta=item.gamma_angles, mode='lines',
                name=f'C{item.c_angles[row]:g}°', legendgroup=str(row),
                showlegend=row not in seen,
                line=dict(color=('#0072b2', '#d55e00', '#009e73', '#cc79a7')[style],
                          dash=('solid', 'dash', 'dot', 'dashdot')[style], width=2),
            ))
            seen.add(row)
    grid = 'rgba(128,128,128,0.28)'
    figure.update_layout(
        template='none', height=390, title=dict(text='Native distribution',
            x=0.02, font=dict(size=14)), margin=dict(t=46, b=102, l=42, r=42, pad=0),
        font=dict(size=12),
        legend=dict(orientation='h', x=0.5, xanchor='center', y=0.02,
                    yref='container', yanchor='bottom', font=dict(size=10)),
        polar=dict(bgcolor='rgba(0,0,0,0)',
            radialaxis=dict(title=dict(text='I / shared Imax', font=dict(size=11)),
                            angle=45, tickangle=0, tickfont=dict(size=10), gridcolor=grid),
            angularaxis=dict(tickfont=dict(size=11), gridcolor=grid)),
    )
    return figure


def enlarged_polar(figure):
    """Copy the cached view; retain all samples, ranges and angular orientation."""
    result = go.Figure(figure)
    result.update_layout(height=650, margin=dict(t=72, b=68, l=48, r=48),
                         title_font_size=18, font_size=14,
                         legend=dict(y=-0.08, yref='paper', yanchor='top', font_size=14))
    result.update_polars(radialaxis_tickfont_size=13, angularaxis_tickfont_size=13)
    return result


def _label(cluster_id, item):
    brand = item.manufacturer or 'Manufacturer not provided'
    model = item.catalogue_number or item.luminaire or item.filename
    st.html(f'<div class="ml-representative-label"><strong>Cluster {int(cluster_id)}</strong>'
            f'<span title="{escape(brand, quote=True)}">{escape(brand)}</span>'
            f'<span title="{escape(model, quote=True)}">{escape(model)}</span></div>')


@st.fragment
def render_representatives(entries, cache):
    """View-only reruns use already verified, session-local items and figures."""
    st.html(_CSS)
    st.caption('These are measured distributions of real luminaires representing the clusters, '
               'not cluster centroids. Native C cuts share one maximum per luminaire '
               '(I / shared Imax); angles and orientation follow the native plot.')
    with st.container(key='ml_representative_grid'):
        with st.container(key='ml_representative_cards'):
            for column, (cluster_id, item, figure, signature) in zip(st.columns(len(entries)), entries):
                with column:
                    _label(cluster_id, item)
                    st.plotly_chart(figure, width='stretch', theme='streamlit', config=CONFIG,
                                    key=f'ml_cluster_rep_{cluster_id}')
    by_id = {entry[0]: entry for entry in entries}
    selected = st.selectbox('Enlarge representative', [None, *by_id],
                            format_func=lambda value: 'Choose a cluster…' if value is None else f'Cluster {value}',
                            placeholder='Choose a cluster…',
                            key='ml_representative_enlarged')
    if selected is not None:
        cluster_id, item, figure, signature = by_id[selected]
        _label(cluster_id, item)
        large = cache((VIEW_VERSION, 'large', signature), lambda: enlarged_polar(figure))
        with st.container(horizontal_alignment='center'):
            st.plotly_chart(large, width=760, theme='streamlit', config=CONFIG,
                            key=f'ml_cluster_rep_large_{cluster_id}')
