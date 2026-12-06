"""Visual explanations of aligned photometric comparisons."""

import numpy as np
import plotly.graph_objects as go

from .analysis import C_GRID, GAMMA_GRID, sample, shape_matrix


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
