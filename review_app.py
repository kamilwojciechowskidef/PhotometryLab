"""Private Streamlit screen for one-person photometric shape ratings."""

from __future__ import annotations

from pathlib import Path
import os

import numpy as np
import plotly.graph_objects as go
import psycopg
import streamlit as st

from photolab.analysis import C_GRID, GAMMA_GRID, shape_matrix
from photolab.database import database_url, load_stored_photometries
from photolab.ml_review import (latest_expert_review_path, load_pairs, load_reviews,
                                load_verified_pair, pair_key, save_expert_review, save_review)
from photolab.ml_snapshot import file_hash
from photolab.ml_snapshot_audit import load_snapshot


DATASETS = {
    "Pilotaż — 96 par": (Path("benchmark/ml_candidate_pairs.csv"),
                           Path("benchmark/ml_human_ratings.csv")),
    "Próba testowa": (Path("benchmark/ml_holdout_pairs.csv"),
                       Path("benchmark/ml_holdout_ratings.csv")),
    "Nowa ocena ekspercka — 500 par": (Path("benchmark/ml_expert_v1/pairs.csv"), None),
}
SCALE = {
    0: "0 — wyraźnie różny kształt",
    1: "1 — częściowe podobieństwo",
    2: "2 — duże podobieństwo",
    3: "3 — praktycznie ten sam kształt",
}


@st.cache_data(show_spinner=False)
def load_two(file_ids: tuple[int, int]):
    return load_stored_photometries(database_url(os.environ.get('PHOTOLAB_REVIEW_ENV_FILE', '.env')), list(file_ids))


def polar_figure(matrix: np.ndarray, title: str) -> go.Figure:
    figure = go.Figure()
    for angle in (0, 90, 180, 270):
        index = int(np.where(C_GRID == angle)[0][0])
        figure.add_trace(go.Scatterpolar(
            r=matrix[index], theta=GAMMA_GRID, mode="lines", name=f"C={angle}°"
        ))
    figure.update_layout(title=title, height=440, polar=dict(
        radialaxis=dict(range=[0, 1]), angularaxis=dict(direction="clockwise")
    ), margin=dict(l=25, r=25, t=55, b=20), legend=dict(orientation="h"))
    return figure


def heatmap_figure(matrix: np.ndarray, title: str) -> go.Figure:
    figure = go.Figure(go.Heatmap(x=GAMMA_GRID, y=C_GRID, z=matrix,
                                 zmin=0, zmax=1, colorscale="Viridis"))
    figure.update_layout(title=title, height=430, xaxis_title="γ [°]", yaxis_title="C [°]",
                         margin=dict(l=25, r=25, t=55, b=35))
    return figure


st.set_page_config(page_title="Ocena par | PhotometryLab", layout="wide")
st.title("Ocena podobieństwa rozsyłów")
st.caption("Oceniasz kształt rozsyłu, nie zamienność oprawy. Wykresy są normalizowane osobno do maksimum.")
dataset = st.selectbox("Zbiór do oceny", list(DATASETS))
PAIRS_PATH, REVIEWS_PATH = DATASETS[dataset]
expert = REVIEWS_PATH is None
reviewer = ''
snapshot = None
if expert:
    reviewer = st.text_input('Identyfikator oceniającego',
                             help='Użyj własnego kodu: litery ASCII, cyfry, _ lub -.')
    try:
        REVIEWS_PATH = latest_expert_review_path(PAIRS_PATH.parent, reviewer)
    except ValueError as error:
        st.info(str(error))
        st.stop()

try:
    pairs = load_pairs(PAIRS_PATH)
    if expert:
        snapshot = load_snapshot(PAIRS_PATH.parent / 'snapshot.json')
        if (snapshot['pairs_sha256'] != file_hash(PAIRS_PATH) or
                snapshot['queries_sha256'] != file_hash(PAIRS_PATH.parent / 'queries.csv') or
                snapshot.get('historical_mismatches')):
            raise ValueError('Migawka nie odpowiada zamrożonej próbie.')
    reviews = load_reviews(REVIEWS_PATH, pairs)
except (OSError, ValueError, KeyError) as error:
    st.error(f"Nie można otworzyć próbki lub ocen: {error}")
    st.stop()

st.progress(len(reviews) / len(pairs), text=f"Oceniono {len(reviews)} z {len(pairs)} par")
index_key = "review_index_" + (('expert_' + reviewer) if expert else
                               ('pilot' if dataset.startswith('Pilotaż') else 'holdout'))
number_key = "number_" + index_key
pending_key = "pending_" + index_key
if index_key not in st.session_state:
    st.session_state[index_key] = next(
        (i for i, row in enumerate(pairs) if pair_key(row) not in reviews), 0
    )
if pending_key in st.session_state:
    st.session_state[index_key] = st.session_state.pop(pending_key)
    st.session_state[number_key] = st.session_state[index_key] + 1
if number_key not in st.session_state:
    st.session_state[number_key] = st.session_state[index_key] + 1
index = st.number_input("Numer pary", min_value=1, max_value=len(pairs),
                        step=1, key=number_key)
st.session_state[index_key] = index - 1
row = pairs[index - 1]
key = pair_key(row)
existing = reviews.get(key)

left, right = st.columns(2)
left.markdown("**Zapytanie**" if expert else f"**Zapytanie #{row['query_file_id']}**  \n"
              f"{row.get('query_manufacturer') or 'Brak producenta'} · "
              f"{row.get('query_catalogue_number') or 'Brak numeru katalogowego'}")
right.markdown("**Kandydat**" if expert else f"**Kandydat #{row['candidate_file_id']}**  \n"
               f"{row.get('candidate_manufacturer') or 'Brak producenta'} · "
               f"{row.get('candidate_catalogue_number') or 'Brak numeru katalogowego'}")
rotation = st.slider("Obrót kandydata wokół osi C [°]", 0, 350, 0, 10,
                     help="Służy tylko do oglądania. Ocena dotyczy kształtu także po dopasowaniu orientacji.")

try:
    file_ids = (int(row['query_file_id']), int(row['candidate_file_id']))
    if expert:
        with psycopg.connect(database_url(os.environ.get('PHOTOLAB_REVIEW_ENV_FILE', '.env')),
                             connect_timeout=5, options='-c default_transaction_read_only=on -c statement_timeout=30000') as connection:
            items = load_verified_pair(connection, file_ids, snapshot)
    else:
        items = load_two(file_ids)
    query = items[int(row["query_file_id"])]
    candidate = items[int(row["candidate_file_id"])]
    query_matrix = shape_matrix(query)
    candidate_matrix = np.roll(shape_matrix(candidate), rotation // 10, axis=0)
    with left:
        st.plotly_chart(polar_figure(query_matrix, "Zapytanie"), width="stretch")
    with right:
        st.plotly_chart(polar_figure(candidate_matrix, "Kandydat"), width="stretch")
    with st.expander("Pełna mapa C × γ", expanded=False):
        map_left, map_right = st.columns(2)
        with map_left:
            st.plotly_chart(heatmap_figure(query_matrix, "Zapytanie"), width="stretch")
        with map_right:
            st.plotly_chart(heatmap_figure(candidate_matrix, "Kandydat"), width="stretch")
except (KeyError, ValueError, OSError, psycopg.Error) as error:
    st.error(f"Nie można wyświetlić fotometrii tej pary: {error}")
    st.stop()

st.caption("Linie pokazują przekroje C=0°, 90°, 180° i 270° w zakresie γ=0–90°. "
           "Pełna mapa C × γ pozwala obejrzeć asymetrię pomiędzy tymi przekrojami.")

with st.form("rating_form"):
    rating = st.radio("Ocena podobieństwa kształtu", key=f"rating_{dataset}_{reviewer}_{index}", options=list(SCALE),
                      index=int(existing["human_shape_rating"]) if existing else None,
                      format_func=lambda value: SCALE[value], horizontal=True)
    notes = st.text_area("Uwagi (opcjonalnie)", key=f"notes_{dataset}_{reviewer}_{index}", value=existing["review_notes"] if existing else "",
                         help="Zapisz wątpliwości dotyczące orientacji, asymetrii lub jakości danych.")
    submitted = st.form_submit_button("Zapisz ocenę i przejdź dalej", type="primary")
if submitted:
    if rating is None:
        st.warning("Wybierz ocenę 0–3.")
    else:
        try:
            if expert:
                REVIEWS_PATH = save_expert_review(PAIRS_PATH.parent, reviewer, pairs, row, rating, notes)
            else:
                save_review(REVIEWS_PATH, pairs, row, rating, notes)
        except (OSError, ValueError) as error:
            st.error(f"Nie udało się zapisać oceny: {error}")
        else:
            updated = load_reviews(REVIEWS_PATH, pairs)
            st.session_state[pending_key] = next(
                (i for i, item in enumerate(pairs) if pair_key(item) not in updated),
                min(index, len(pairs) - 1),
            )
            st.rerun()

if REVIEWS_PATH.exists():
    st.download_button("Pobierz zapisane oceny CSV", data=REVIEWS_PATH.read_bytes(),
                       file_name=REVIEWS_PATH.name, mime="text/csv")
