"""Visual explanations of aligned photometric comparisons."""

import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from .analysis import C_GRID, GAMMA_GRID, estimated_zonal_lumens, sample, shape_matrix
from .diagnostics import half_maximum_width
from .diagnostics import diagnose
from .diagnostics_ui import polar_figure


def polar_comparison(reference, candidate):
    """Native polar views with a common intensity scale for both luminaires."""
    scale = 'absolute' if reference.to_cd is not None and candidate.to_cd is not None else 'normalized'
    results = (diagnose(reference, scale), diagnose(candidate, scale))
    radial_max = max(result.peak for result in results)
    figures = []
    for result in results:
        figure = polar_figure(result)
        figure.update_layout(height=470, polar_radialaxis_range=[0, radial_max * 1.05])
        figures.append(figure)
    return results, figures


def section_comparison(reference, candidate, rotation_deg: int):
    """Overlay two aligned, maximum-normalized opposite-plane sections."""
    reference_values = shape_matrix(reference)
    candidate_values = np.roll(shape_matrix(candidate), rotation_deg // 10, axis=0)
    angles = np.r_[-GAMMA_GRID[:0:-1], GAMMA_GRID]
    figure = make_subplots(rows=2, cols=1, shared_xaxes=True,
                           subplot_titles=('C0–C180', 'C90–C270'), vertical_spacing=0.16)
    for row, plane_index in enumerate((0, 9), start=1):
        opposite = (plane_index + 18) % len(C_GRID)
        for label, matrix, color, dash in (
            ('Reference', reference_values, '#38bdf8', 'solid'),
            ('Candidate', candidate_values, '#fb923c', 'dash'),
        ):
            values = np.r_[matrix[opposite, :0:-1], matrix[plane_index]]
            figure.add_trace(go.Scatter(
                x=angles, y=values, mode='lines', name=label,
                legendgroup=label, showlegend=row == 1,
                line=dict(color=color, dash=dash, width=2),
                hovertemplate='Signed γ=%{x:.0f}°<br>I / Imax=%{y:.3f}<extra>%{fullData.name}</extra>',
            ), row=row, col=1)
            peak_index = int(np.argmax(values))
            figure.add_trace(go.Scatter(
                x=[angles[peak_index]], y=[values[peak_index]], mode='markers',
                marker=dict(color=color, size=9, symbol='diamond'),
                name=f'{label} peak', legendgroup=label, showlegend=False,
                hovertemplate='Peak: γ=%{x:.0f}°, I / Imax=%{y:.3f}<extra>%{fullData.name}</extra>',
            ), row=row, col=1)
            axis_consistent = np.allclose(matrix[:, 0], matrix[0, 0], rtol=1e-3, atol=1e-8)
            beam = half_maximum_width(angles, values) if axis_consistent else None
            if beam is not None and beam.width_deg is not None:
                figure.add_trace(go.Scatter(
                    x=[beam.left_deg, beam.right_deg],
                    y=[values[peak_index] / 2] * 2, mode='markers',
                    marker=dict(color=color, size=9, symbol='x'),
                    name=f'{label} FWHM {beam.width_deg:.1f}°',
                    legendgroup=label, showlegend=False,
                    hovertemplate='Half-maximum boundary: γ=%{x:.1f}°<extra>%{fullData.name}</extra>',
                ), row=row, col=1)
        figure.update_yaxes(title_text='I / Imax [-]', rangemode='tozero', row=row, col=1)
    figure.update_xaxes(title_text='Signed γ [°]', row=2, col=1)
    figure.update_layout(title='Aligned cross-section comparison', height=660,
                         legend=dict(orientation='h', y=-0.12),
                         margin=dict(l=60, r=20, t=75, b=70))
    return figure


def difference_map(reference, candidate, rotation_deg: int, absolute: bool = False):
    """Signed candidate-minus-reference difference on the comparison grid."""
    if absolute:
        reference_values = sample(reference, C_GRID, GAMMA_GRID, absolute=True)
        candidate_values = sample(candidate, C_GRID, GAMMA_GRID, absolute=True)
        unit = 'cd'
    else:
        reference_values = shape_matrix(reference)
        candidate_values = shape_matrix(candidate)
        unit = 'I / Imax [-]'
    difference = np.roll(candidate_values, rotation_deg // 10, axis=0) - reference_values
    limit = max(float(np.max(np.abs(difference))), 1e-12)
    figure = go.Figure(go.Heatmap(
        x=GAMMA_GRID, y=C_GRID, z=difference, zmin=-limit, zmax=limit,
        zmid=0, colorscale='RdBu_r', colorbar=dict(title=unit),
        hovertemplate='C=%{y:.0f}°<br>γ=%{x:.0f}°<br>Candidate − reference=%{z:.3f}<extra></extra>',
    ))
    figure.update_layout(
        title='Difference map · candidate − reference', height=390,
        xaxis_title='γ [°]', yaxis_title='C [°]',
        margin=dict(l=20, r=20, t=50, b=20),
    )
    return figure


def angular_error_profile(reference, candidate, rotation_deg: int):
    """RMS shape difference across C planes at each gamma comparison angle."""
    reference_values = shape_matrix(reference)
    candidate_values = np.roll(shape_matrix(candidate), rotation_deg // 10, axis=0)
    profile = np.sqrt(np.mean((candidate_values - reference_values) ** 2, axis=0))
    figure = go.Figure(go.Scatter(
        x=GAMMA_GRID, y=profile, mode='lines+markers',
        line=dict(color='#fb923c', width=2),
        name='RMS across C planes',
        hovertemplate='γ=%{x:.0f}°<br>RMS=%{y:.4f}<extra></extra>',
    ))
    figure.update_layout(
        title='Difference by gamma angle', height=360,
        xaxis_title='γ [°]', yaxis_title='RMS of normalized intensity [-]',
        margin=dict(l=65, r=20, t=55, b=55),
    )
    figure.update_yaxes(rangemode='tozero')
    return figure


def zonal_flux_comparison(reference, candidate):
    """Compare estimated zonal flux, using upper zones only with full coverage."""
    full_sphere = reference.gamma_angles[-1] >= 180 - 1e-6 and candidate.gamma_angles[-1] >= 180 - 1e-6
    edges = [0, 30, 60, 90, 120, 150, 180] if full_sphere else [0, 30, 60, 90]
    labels = [f'{lower}–{upper}°' for lower, upper in zip(edges[:-1], edges[1:])]
    figure = go.Figure()
    for label, item, color in (('Reference', reference, '#38bdf8'),
                               ('Candidate', candidate, '#fb923c')):
        values = estimated_zonal_lumens(item, edges)
        figure.add_trace(go.Bar(x=labels, y=values, name=label, marker_color=color,
                                hovertemplate='γ=%{x}<br>Estimated flux=%{y:.1f} lm<extra>%{fullData.name}</extra>'))
    figure.update_layout(title='Estimated luminous flux by gamma zone', height=420,
                         barmode='group', xaxis_title='Gamma zone γ [°]',
                         yaxis_title='Estimated luminous flux [lm]',
                         margin=dict(l=65, r=20, t=55, b=55))
    figure.update_yaxes(rangemode='tozero')
    return figure
