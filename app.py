"""Local Streamlit UI for reproducible photometric file comparisons."""
from __future__ import annotations

import numpy as np
import pandas as pd
import hashlib
import logging
import plotly.graph_objects as go
import streamlit as st
from dataclasses import replace
import os
DEMO_MODE = os.environ.get('PHOTOLAB_DEMO_MODE', '').lower() in ('1', 'true', 'yes')
import json
from collections import OrderedDict
from pathlib import Path, PureWindowsPath
from photolab.artifacts import artifact_root, read_source, ArtifactError
from photolab.database import list_sources

from photolab.analysis import (C_GRID, GAMMA_GRID,
                               estimated_downward_lumens, find_similar,
                               shape_matrix)
from photolab.database import DatabaseError, database_url, register_file_import
from photolab.cache_control import (cached_catalogue_read, catalogue_revision_or_none,
                                    read_with_catalogue_revision)
from photolab.cache_control import REVISION_UNSET
from photolab.database import list_catalogue, load_stored_photometries
from photolab.indexing import rank_catalogue
from photolab.ml_pipeline import HybridIndex, load_index
from photolab.ml_deployment import (DEFAULT_BUNDLE, ModelBundleError, load_bundle_cached,
                                    bundle_artifact_state_signature, predict_items,
                                    verify_representative_records)
from photolab.identifiers import identify_file
from photolab.parsers import PhotometryError, load_photometry
from photolab.quality import assess_quality, rejected_file_report
from photolab.product_labels import product_label
from photolab.catalogue_controls import (BRAND_LIMIT, MAX_COMPARISON_FILES, add_to_comparison,
                                         CatalogueCache, get_page, selection_identity,
                                         update_pending_selection,
                                         catalogue_cache_revision, get_brands, get_count,
                                         invalidate_catalogue_cache, select_page)
from photolab.ui_cache import session_table_payload
from photolab.ml_presentation import pca_figure, prediction_table, score_figure
from photolab.representatives_ui import VIEW_VERSION, representative_polar, render_representatives


APP_VERSION = "0.1"
_LOGGER = logging.getLogger(__name__)
_fragment = getattr(st, 'fragment', lambda function: function)


def _photometry_signature(item, source_sha256=None):
    digest = hashlib.sha256()
    for array in (item.c_angles, item.gamma_angles, item.intensity):
        value = np.ascontiguousarray(array)
        digest.update(str(value.dtype).encode('ascii'))
        digest.update(np.asarray(value.shape, dtype='<i8').tobytes())
        digest.update(value.tobytes())
    for value in (item.filename, item.format, item.manufacturer, item.luminaire,
                  item.symmetry, item.unit, item.to_cd, item.catalogue_number, source_sha256):
        digest.update(repr(value).encode('utf-8'))
        digest.update(b'\0')
    return digest.hexdigest()


def _session_cached(namespace, key, build, maxsize=16):
    """Bounded per-session memoization for immutable calculation results."""
    cache = session_state.setdefault(namespace, OrderedDict())
    if key in cache:
        cache.move_to_end(key)
        return cache[key]
    value = build()
    cache[key] = value
    while len(cache) > maxsize:
        cache.popitem(last=False)
    return value


def _catalogue_session_read(namespace, url, key_parts, reader, maxsize=8):
    """Use a session value only across a stable, known catalogue revision."""
    cache = session_state.setdefault(namespace, OrderedDict())
    revision_override = _catalogue_revision_for_render.get(url, REVISION_UNSET)
    value, revision = cached_catalogue_read(
        cache, url, key_parts, reader,
        invalidation=catalogue_cache_revision(), maxsize=maxsize,
        revision_override=revision_override,
    )
    _catalogue_revision_for_render[url] = revision
    return value, revision


def _browser_cache():
    return session_state.setdefault('_catalogue_browser_cache', CatalogueCache())


def _commit_catalogue_selection(url, ids):
    identity = selection_identity(url)
    if selection_identity(database_url()) != identity:
        raise ValueError('The catalogue database changed. Refresh the catalogue first.')
    if (selected_catalogue and
            session_state.get('_comparison_database', identity) != identity):
        raise ValueError('Clear the comparison set before changing its database.')
    if not ids:
        raise ValueError('Choose at least one saved luminaire first.')
    new_ids = list(dict.fromkeys(key for key in ids if key not in selected_catalogue))
    if not new_ids:
        return 0
    fresh, _ = read_with_catalogue_revision(
        url, lambda: list_catalogue(url, file_ids=new_ids, limit=MAX_COMPARISON_FILES))
    added = add_to_comparison(selected_catalogue, new_ids,
                              {row['file_id']: row for row in fresh})
    session_state['_comparison_database'] = identity
    session_state['select_catalogue_reference'] = new_ids[0]
    return added


@_fragment
def _render_catalogue_selection(namespace, url, rows, *, sidebar=False):
    """Edit a displayed snapshot without SQL or rerunning the browser/analysis.

    Draft IDs survive filters/pages. Applying new IDs re-reads their current
    metadata before the full app loads and quality-checks their photometry.
    """
    choices = {row['file_id']: row for row in rows}
    identity = selection_identity(url)
    draft_key = f'_{namespace}_catalogue_draft'
    draft = session_state.setdefault(draft_key, {})
    binding_key = draft_key + '_database'
    if session_state.get(binding_key) != identity:
        draft.clear()
        session_state[binding_key] = identity
    widget_key = namespace + '_select_page'
    session_state[widget_key] = [file_id for file_id in choices if file_id in draft]
    error_key = draft_key + '_error'

    def remember():
        try:
            update_pending_selection(draft, session_state[widget_key], choices,
                                     selected_catalogue)
        except ValueError as error:
            session_state[widget_key] = [key for key in choices if key in draft]
            session_state[error_key] = str(error)

    def label(file_id):
        row = choices[file_id]
        name = row.get('catalogue_number') or row['model'] or 'Unavailable'
        return (f"{row['manufacturer']} · {name} · #{file_id}" if sidebar else
                f"#{file_id} · {row['manufacturer']} · {name}")

    st.multiselect('Choose saved luminaires on this page' if sidebar else
                   'Choose saved luminaires on this catalogue page', list(choices),
                   key=widget_key, format_func=label, on_change=remember)
    if session_state.get(error_key):
        st.warning(session_state.pop(error_key))
    if st.button('Add selected to comparison' if sidebar else
                 'Add selected catalogue files to comparison',
                 key='add_catalogue_selection' if sidebar else 'main_add_catalogue'):
        try:
            added = _commit_catalogue_selection(url, list(draft))
            if added:
                draft.clear()
                session_state['main_catalogue_message'] = f'{added} saved file(s) added to the comparison set.'
                st.rerun(scope='app')
            else:
                st.success('0 saved file(s) added to the comparison set.')
        except (DatabaseError, ValueError) as error:
            st.warning(str(error))

st.set_page_config(page_title="PhotometryLab | Photometric Analysis", page_icon="💡", layout="wide")
session_state = getattr(st, 'session_state', {})
_catalogue_revision_for_render = {}

st.title("💡 PhotometryLab")
st.caption("Research version 0.1 · IES and LDT comparison · All calculations run locally")
st.write("PhotometryLab is a local research tool for inspecting IES/LDT photometry and comparing "
         "luminous intensity distributions. It helps identify similar distribution shapes and "
         "examine where luminaires differ.")
st.write("**How to use this page**\n\n"
         "1. **[Catalogue and file selection](#1-catalogue-and-file-selection):** upload IES/LDT files or add saved luminaires to the comparison set.\n"
         "2. **[Data quality](#2-data-quality):** choose one luminaire and check its data and limitations.\n"
         "3. **[Photometric diagnostics](#3-photometric-diagnostics):** inspect its distribution, beam width and estimated on-axis illuminance.\n"
         "4. **[Comparison and ranking](#4-comparison-and-ranking):** compare the selected luminaire with another and inspect the plots.\n"
         "5. **[ML exploration](#5-ml-exploration-experimental):** optionally explore clusters and unusual distributions in the selected set.")
st.header('1. Catalogue and file selection')
files = st.file_uploader("Upload .ies and .ldt files", type=["ies", "ldt"], accept_multiple_files=True,
                         help="Maximum size: 5 MB per file. Files are not sent to an external AI API.")
if DEMO_MODE:
    from photolab.demo_limits import validate_upload_sizes
    try:
        validate_upload_sizes(upload.size for upload in files or [])
    except ValueError as error:
        st.error(str(error))
        files = []

with st.sidebar:
    st.header("Analysis settings")
    allow_rotation = st.checkbox("Align C rotation (10° steps)", value=True,
                                 help="Aligns different manufacturer orientations of photometric coordinate systems.")
    st.divider()
    st.caption("Supported: IES LM-63 Type C with TILT=NONE and selected EULUMDAT LDT variants. Unsupported files are explicitly rejected.")

payload: dict[str, bytes] = {}
reference_hashes: dict[str, str] = {}
uploaded_records: dict[str, tuple[str, bytes]] = {}
for upload in files or []:
    original_name = upload.name
    name = original_name
    if name in payload:
        stem, suffix = name.rsplit(".", 1)
        counter = 2
        while f"{stem} ({counter}).{suffix}" in payload:
            counter += 1
        name = f"{stem} ({counter}).{suffix}"
    content = upload.getvalue()
    payload[name] = content
    reference_hashes[name] = identify_file(content).sha256
    uploaded_records[name] = (original_name, content)

parsed = []
quality_reports = []
parse_cache = session_state.setdefault('_photometry_parse_cache', OrderedDict())
for name, content in payload.items():
    cache_key = (name, reference_hashes[name])
    cached = parse_cache.get(cache_key)
    if cached is None:
        try:
            item = load_photometry(name, content)
            cached = (item, assess_quality(item))
        except PhotometryError as error:
            cached = (None, rejected_file_report(name, str(error)))
        parse_cache[cache_key] = cached
    else:
        parse_cache.move_to_end(cache_key)
    item, report = cached
    if item is not None:
        parsed.append(item)
    quality_reports.append(report)
while len(parse_cache) > 16:
    parse_cache.popitem(last=False)

selected_catalogue = session_state.setdefault('selected_catalogue_files', {})

@_fragment
def _render_sidebar_catalogue():
    browse_catalogue = st.checkbox("Browse saved catalogue", value=False, key="browse_catalogue")
    if browse_catalogue:
        try:
            if st.button('Refresh catalogue', key='refresh_catalogue'):
                invalidate_catalogue_cache()
                session_state.pop('_sidebar_catalogue_draft', None)
            catalogue_url = database_url()
            brand_search = st.text_input("Find manufacturer", key="sidebar_brand_search")
            brands = get_brands(catalogue_url, brand_search)
            if len(brands) == BRAND_LIMIT:
                st.caption('Showing the first 500 manufacturers. Refine the search to find others.')
            manufacturer_filter = st.selectbox("Manufacturer", [None, *brands], key='sidebar_brand',
                format_func=lambda brand: brand if brand is not None else 'All manufacturers')
            model_filter = st.text_input("Catalogue number or model contains", key='sidebar_model')
            total = get_count(catalogue_url, manufacturer_filter or '', model_filter, cache=_browser_cache())
            st.caption(f'{total:,} matching photometry file(s).')
            page = select_page(st, total, key=f'sidebar_page_{manufacturer_filter}_{model_filter}')
            catalogue_rows, _ = get_page(catalogue_url, manufacturer_filter or '',
                                         model_filter, offset=(int(page) - 1) * 50,
                                         cache=_browser_cache())
            if not catalogue_rows:
                st.info("No saved photometry on this page. Earlier metadata-only imports must be uploaded and saved again.")
            else:
                _render_catalogue_selection('sidebar', catalogue_url, catalogue_rows,
                                            sidebar=True)
                st.caption('Choose entries, then press Add selected. Saved choices persist when changing page or filters.')
                st.caption('Older entries may show the source description in place of a catalogue number.')
                with st.expander('Show current page table'):
                    st.dataframe(pd.DataFrame([{
                        'ID': row['file_id'], 'Brand': row['manufacturer'],
                        'Catalogue / model': row.get('catalogue_number') or row['model'] or 'Unavailable',
                    } for row in catalogue_rows]), hide_index=True, width='stretch')
        except DatabaseError as error:
            st.error(str(error))

    if selected_catalogue:
        st.caption(f"Saved files in comparison: {len(selected_catalogue)} / {MAX_COMPARISON_FILES}")
        for record in selected_catalogue.values():
            st.caption(record['label'])
        if st.button('Clear saved comparison set', key='clear_catalogue_selection'):
            selected_catalogue.clear()
            session_state.pop('select_catalogue_reference', None)
            st.rerun(scope='app')

    st.divider()
    if not DEMO_MODE and st.checkbox('Import and save ZIP files', value=False, key='open_bulk'):
        from photolab.bulk_ui import render_bulk_import
        render_bulk_import(APP_VERSION)

with st.sidebar:
    _render_sidebar_catalogue()

if selected_catalogue:
    try:
        catalogue_url = database_url()
        if session_state.get('_comparison_database', selection_identity(catalogue_url)) != selection_identity(catalogue_url):
            raise DatabaseError('Clear the comparison set before changing its database.')
        selected_ids = tuple(selected_catalogue)
        def load_selected_items():
            loaded = load_stored_photometries(catalogue_url, list(selected_ids))
            reports = {file_id: assess_quality(item) for file_id, item in loaded.items()}
            return loaded, reports
        saved_items, saved_reports = _catalogue_session_read(
            '_saved_photometry_cache', catalogue_url,
            (selected_ids,), load_selected_items, maxsize=4,
        )[0]
        loaded_hashes = {identify_file(content).sha256 for content in payload.values()}
        used_names = set(payload)
        for file_id, record in selected_catalogue.items():
            saved = saved_items.get(file_id)
            if saved is None:
                st.warning(f'#{file_id}: stored photometry is missing or invalid; it was not added.')
                continue
            if record['sha256'] in loaded_hashes:
                st.info(f'#{file_id}: identical file already in the comparison set.')
                continue
            name = f'[DB {file_id}] {saved.filename}'
            while name in used_names:
                name = '[DB] ' + name
            used_names.add(name)
            saved = replace(saved, filename=name)
            reference_hashes[name] = record['sha256']
            parsed.append(saved)
            quality_reports.append(replace(saved_reports[file_id], filename=name))
            loaded_hashes.add(record['sha256'])
    except DatabaseError as error:
        st.error(str(error))

eligible = []
excluded = []
reports_by_filename = {report.filename: report for report in quality_reports}
for item in parsed:
    report = reports_by_filename[item.filename]
    if report.comparison_ready:
        eligible.append(item)
    else:
        excluded.append((item.filename, " | ".join(report.issues)))

m1, m2, m3 = st.columns(3)
m1.metric("Files read", len(parsed))
m2.metric("Luminaires ready to compare", len(eligible))
m3.metric("Limited or rejected", len(quality_reports)-len(eligible))
if excluded:
    with st.expander("Files read but excluded from comparison"):
        for name, message in excluded:
            st.write(f"**{name}**: {message}")

st.warning("**Interpretation:** The ranking compares primarily the **distribution shape**, not full luminaire equivalence. "
           "Selecting a replacement also requires checking flux, power, colour, geometry, protection class, and lighting calculations.")

t0 = st.container()
requested_reference = session_state.pop('select_catalogue_reference', None)
report_names = [report.filename for report in quality_reports]
if requested_reference is not None:
    prefix = f'[DB {requested_reference}] '
    match = next((name for name in report_names if name.startswith(prefix)), None)
    if match is not None:
        session_state['ref_file'] = match
items_by_filename = {item.filename: item for item in parsed}
tquality, t4, t1, t3 = (st.container() for _ in range(4))
selected = None
with tquality:
    st.divider()
    st.header('2. Data quality')
    if report_names:
        selected = st.selectbox('Selected luminaire / comparison reference', report_names,
                                help='Used for the data quality report (2), photometric diagnostics (3), and as the comparison and catalogue search reference (4).',
                                key='ref_file', format_func=lambda name: product_label(items_by_filename[name])
                                if name in items_by_filename else name)
selected_item = items_by_filename.get(selected)
selected_report = reports_by_filename.get(selected)
ref = selected_item if any(item is selected_item for item in eligible) else None

@_fragment
def _render_main_catalogue():
    st.subheader('Saved photometry catalogue')
    st.caption('Choose a saved luminaire and add it to your set to use it in all analyses. No upload is required.')
    if not DEMO_MODE and st.checkbox('Show folder import progress', value=False, key='show_import_progress'):
        from photolab.import_monitor_ui import render_import_monitor
        render_import_monitor(st)
    if selected_catalogue:
        st.subheader(f'Saved comparison set ({len(selected_catalogue)} / {MAX_COMPARISON_FILES})')
        st.caption('Selection belongs to this browser session. Uploaded files are managed separately.')
        remove_ids = st.multiselect('Remove saved files from comparison', list(selected_catalogue),
            format_func=lambda file_id: selected_catalogue[file_id]['label'], key='main_remove_selection')
        if st.button('Remove selected from comparison', key='main_remove_catalogue'):
            if not remove_ids:
                st.info('Choose one or more saved files to remove.')
            elif any(file_id in selected_catalogue for file_id in remove_ids):
                for file_id in remove_ids:
                    selected_catalogue.pop(file_id, None)
                    if str(session_state.get('ref_file', '')).startswith(f'[DB {file_id}] '):
                        session_state.pop('ref_file', None)
                session_state.pop('select_catalogue_reference', None)
                st.rerun()
    saved_message = session_state.pop('main_catalogue_message', None)
    if saved_message:
        st.success(saved_message)
    if st.checkbox('Browse saved luminaires', value=False, key='main_catalogue_browser'):
        with st.container():
            try:
                if st.button('Refresh saved catalogue', key='main_refresh_catalogue'):
                    invalidate_catalogue_cache()
                    session_state.pop('_main_catalogue_draft', None)
                main_url = database_url()
                main_brand_search = st.text_input('Find manufacturer in catalogue', key='main_brand_search')
                main_brands = get_brands(main_url, main_brand_search)
                if len(main_brands) == BRAND_LIMIT:
                    st.caption('Showing the first 500 manufacturers. Refine the search to find others.')
                if main_brand_search.strip() and not main_brands:
                    st.info('No manufacturers match the search. Clear it to see the full list.')
                main_brand = st.selectbox('Catalogue manufacturer', [None, *main_brands],
                    key='main_catalogue_brand', format_func=lambda brand: brand if brand is not None else 'All manufacturers')
                main_model = st.text_input('Catalogue number or model', key='main_catalogue_model')
                main_total = get_count(main_url, main_brand or '', main_model, cache=_browser_cache())
                st.caption(f'{main_total:,} matching photometry file(s).')
                catalogue_page_main = select_page(st, main_total, key=f'main_page_{main_brand}_{main_model}')
                main_rows, _ = get_page(main_url, main_brand or '', main_model,
                                        offset=(int(catalogue_page_main) - 1) * 50,
                                        cache=_browser_cache())
                if main_rows:
                    st.dataframe(pd.DataFrame([{
                        'ID': row['file_id'], 'Brand': row['manufacturer'],
                        'Catalogue / model': row.get('catalogue_number') or row['model'] or 'Unavailable',
                        'Format': row['format'],
                    } for row in main_rows]), width='stretch', hide_index=True)
                    main_choices = {row['file_id']: row for row in main_rows}
                    _render_catalogue_selection('main', main_url, main_rows)
                    st.caption('Select up to 20 saved photometry files. Selection persists across pages and sidebar filters. '
                               'Only files that pass quality checks are available for comparison. '
                               'Each IES and LDT remains a separate entry.')
                    main_file = st.selectbox('Saved photometry details', list(main_choices),
                        format_func=lambda key: f"#{key} · {main_choices[key]['manufacturer']} · "
                                                f"{main_choices[key].get('catalogue_number') or main_choices[key]['model'] or 'Unavailable'}",
                        key='catalogue_main_file')
                    st.caption(f"Original filename: {main_choices[main_file]['filename']}")
                    if st.button('Add this luminaire to analysis', key='main_add_displayed'):
                        try:
                            added = _commit_catalogue_selection(main_url, [main_file])
                            if not added:
                                st.success('Luminaire is already in your analysis set.')
                            if added:
                                session_state['main_catalogue_message'] = 'Luminaire added to your analysis set.'
                                st.rerun(scope='app')
                        except (DatabaseError, ValueError) as error:
                            st.warning(str(error))
                    if st.checkbox('Show associated ZIP assets', key='catalogue_assets'):
                        from photolab.zip_products import list_related_bundles, load_bundle, preview_image
                        try:
                            bundles = list_related_bundles(database_url(), main_file)
                            if not bundles:
                                st.info('No ZIP bundle is linked to this file. Older imports remain accessible as photometry.')
                            else:
                                bundle_names = dict(bundles)
                                selected_bundle = st.selectbox('Import bundle', list(bundle_names),
                                    format_func=lambda key: f"#{key} · {bundle_names[key]}")
                                metadata, assets = load_bundle(database_url(), selected_bundle)
                                st.dataframe(pd.DataFrame(assets).drop(columns=['sha256']), width='stretch', hide_index=True)
                                if metadata is not None:
                                    with st.expander('Original JSON metadata'):
                                        st.json(metadata)
                                pictures = [asset for asset in assets if asset['kind'] in ('jpg', 'png')]
                                if pictures:
                                    photo_by_name = {asset['filename']: asset for asset in pictures}
                                    photo = st.selectbox('Product image', list(photo_by_name))
                                    st.image(preview_image(artifact_root(), photo_by_name[photo]), caption=photo)
                                st.caption('ZIP group is based on archive path and filename; '
                                           'it does not prove that IES and LDT describe identical photometry.')
                        except (DatabaseError, ArtifactError, OSError, ValueError) as error:
                            st.warning(str(error))
                else:
                    st.info('No saved photometry matches these filters on this page.')
            except DatabaseError as error:
                st.info(f'Catalogue unavailable: {error}')

with t0:
    _render_main_catalogue()

@_fragment
def _render_diagnostics_tab():
    st.header('3. Photometric diagnostics')
    from photolab.diagnostics_ui import render_diagnostics
    diagnostic_scope = (_photometry_signature(selected_item, reference_hashes.get(selected_item.filename))
                        if selected_item is not None else None)
    render_diagnostics(
        st, [selected_item] if selected_item is not None else [], selected=selected,
        cache=lambda key, build: _session_cached(
            '_diagnostics_figure_cache', (diagnostic_scope, key), build, maxsize=32),
    )

with t4:
    _render_diagnostics_tab()

@_fragment
def _render_ranking_tab():
    st.header('4. Comparison and ranking')
    if ref is not None:
        eligible_by_filename = {i.filename: i for i in eligible}
        st.caption(f'Reference: {product_label(ref)}')
    st.subheader('4.1 Local comparison')
    st.caption('Compare the reference with the other valid luminaires in the current analysis set. '
               'This local comparison does not search the catalogue. The Align C rotation setting applies to its ranking.')
    if ref is None or len(eligible) < 2:
        st.info("Local comparison requires at least two valid luminaires with γ = 0–90° data.")
    else:
        eligible_signature = tuple(
            (item.filename, _photometry_signature(item, reference_hashes.get(item.filename)))
            for item in eligible
        )
        ranking_key = (_photometry_signature(ref, reference_hashes.get(ref.filename)),
                       eligible_signature, allow_rotation)
        results = _session_cached('_local_ranking_cache', ranking_key,
                                  lambda: find_similar(ref, eligible, allow_rotation), maxsize=8)
        result_df, csv_data = session_table_payload(
            session_state, '_local_result_table_cache',
            (ranking_key, tuple((r.filename, r.manufacturer, r.catalogue_number,
                                 r.cosine, r.rmse, r.rotation_deg) for r in results)),
            lambda: [{
                "Rank": no + 1, "Candidate": r.filename,
                "Brand": r.manufacturer or "unavailable", "Catalogue number": r.catalogue_number or "unavailable",
                "Cosine (1 = identical)": round(r.cosine, 5), "RMSE (0 = identical)": round(r.rmse, 5),
                "Rotation [°]": r.rotation_deg,
            } for no, r in enumerate(results)], maxsize=8)
        st.markdown('#### Most similar distributions')
        st.dataframe(result_df, width='stretch', hide_index=True, column_config={
            'Rank': st.column_config.NumberColumn(width=45),
            'Candidate': st.column_config.TextColumn(width=150),
            'Brand': st.column_config.TextColumn(width=130),
            'Catalogue number': st.column_config.TextColumn(width=130),
            'Cosine (1 = identical)': st.column_config.NumberColumn('Cosine', width=90,
                help='Cosine similarity: 1 = identical. Full names are available in the candidate selector and details below.'),
            'RMSE (0 = identical)': st.column_config.NumberColumn('RMSE', width=90,
                help='Weighted RMSE: 0 = identical.'),
            'Rotation [°]': st.column_config.NumberColumn(width=90),
        })
        st.download_button("Download local comparison CSV", csv_data, file_name="photometry_ranking.csv",
                           mime="text/csv")
        candidate_name = st.selectbox("Compare with candidate", result_df["Candidate"].tolist(),
                                      format_func=lambda name: product_label(eligible_by_filename[name]))
        cand = next(i for i in eligible if i.filename == candidate_name)
        st.caption(f'Candidate details: {cand.manufacturer or "unavailable"} · '
                   f'{cand.catalogue_number or "unavailable"} · File: {cand.filename}')
        score = next(result for result in results if result.filename == candidate_name)
        col_a, col_b, col_c = st.columns(3)
        col_a.metric("Cosine similarity", f"{score.cosine:.4f}")
        col_b.metric("Weighted RMSE", f"{score.rmse:.4f}")
        col_c.metric("Aligned rotation", f"{score.rotation_deg}°")
        with st.expander('Local comparison plots and details', expanded=False):
            from photolab.comparison_ui import polar_comparison
            comparison_signature = (
                _photometry_signature(ref, reference_hashes.get(ref.filename)),
                _photometry_signature(cand, reference_hashes.get(cand.filename)),
            )
            polar_results, polar_figures = _session_cached(
                '_comparison_polar_cache', comparison_signature,
                lambda: polar_comparison(ref, cand), maxsize=8)
            for column, label, result, figure in zip(st.columns(2), ('Reference', 'Candidate'),
                                                      polar_results, polar_figures):
                column.subheader(label)
                column.metric('Sampled maximum', f'{result.peak:.4g} {result.unit}')
                column.metric('Peak direction C / γ', f'{result.peak_c:g}° / {result.peak_gamma:g}°')
                column.metric('On-axis [cd]', '—' if result.axis_cd is None else f'{result.axis_cd:.4g}')
                column.plotly_chart(figure, width='stretch', theme=None,
                                    key=f'comparison_polar_{label.lower()}')
            st.caption('Two native C0–C180 and C90–C270 polar views with the same radial scale. '
                       'They show each file in its original C orientation; the ranking alignment is shown below. '
                       'Both plots use cd when both files support it, otherwise each uses its native-maximum '
                       'normalization. Peak direction is C / γ; on-axis intensity always uses cd when available.')
            from photolab.diagnostics import distance_rows
            from photolab.diagnostics_ui import beam_cone_figure
            st.subheader('Beam projection at matching distances')
            comparison_distance = st.slider('Maximum comparison distance [m]', min_value=1.0,
                                            max_value=50.0, value=10.0, step=1.0,
                                            key='comparison_distance')
            comparison_plane = st.selectbox('Section for comparison beam diagrams', [0, 90],
                                            format_func=lambda plane: f'C{plane}–C{plane + 180}',
                                            key='comparison_beam_plane')
            comparison_rows = _session_cached(
                '_comparison_distance_cache', (*comparison_signature, float(comparison_distance)),
                lambda: [distance_rows(result, np.linspace(comparison_distance / 5,
                                comparison_distance, 5)) for result in polar_results], maxsize=12)
            beam_label = f'C{comparison_plane}-C{comparison_plane + 180}'
            transverse_limit = max((abs(row[key]) for rows in comparison_rows for row in rows
                                    for key in (f'{beam_label} left [m]', f'{beam_label} right [m]')
                                    if row[key] is not None), default=1.0)
            for column, label, rows, item in zip(st.columns(2), ('Reference', 'Candidate'),
                                                 comparison_rows, (ref, cand)):
                column.subheader(label)
                beam_figure = _session_cached(
                    '_comparison_beam_cache',
                    (*comparison_signature, float(comparison_distance), comparison_plane,
                     label, item.symmetry == 'radial', transverse_limit),
                    lambda rows=rows, item=item: beam_cone_figure(
                        rows, comparison_plane, item.symmetry == 'radial', transverse_limit), maxsize=24)
                column.plotly_chart(beam_figure,
                                   width='stretch', theme=None,
                                   key=f'comparison_beam_{label.lower()}')
            st.caption('Both diagrams use the same distance and transverse scale. Widths project the '
                       'half-intensity boundaries of the selected native C section; ellipses are schematic '
                       'and appear only for radial symmetry. On-axis lux uses a far-field point-source '
                       'estimate (I at γ=0 divided by distance squared), not average illuminance. '
                       'Unavailable values are not estimated from missing data.')
            ref_a = _session_cached('_shape_matrix_cache', comparison_signature[0],
                                    lambda: shape_matrix(ref), maxsize=8)
            from photolab.comparison_ui import (section_comparison, difference_map,
                                                angular_error_profile, zonal_flux_comparison)
            section_figure = _session_cached(
                '_section_comparison_cache', (*comparison_signature, score.rotation_deg),
                lambda: section_comparison(ref, cand, score.rotation_deg), maxsize=12)
            st.plotly_chart(section_figure, width='stretch')
            st.caption('Reference (blue) and candidate (orange) after C rotation alignment. Negative γ denotes '
                       'the opposite C direction. Diamonds mark section maxima; crosses mark half-maximum '
                       'boundaries where a single FWHM exists. Each file is independently normalized to its '
                       'maximum on the interpolated comparison grid (C every 10°, γ = 0–90° every 5°). '
                       'FWHM here is computed on that grid, so it may differ from native-grid diagnostics.')
            def make_reference_map():
                figure = go.Figure(data=go.Heatmap(x=GAMMA_GRID, y=C_GRID, z=ref_a,
                                                   colorbar=dict(title="I / Imax"), colorscale="Viridis"))
                figure.update_layout(title=f"Distribution map · {ref.filename}", height=360,
                                     xaxis_title="γ [°]", yaxis_title="C [°]",
                                     margin=dict(l=20, r=20, t=50, b=20))
                return figure
            h = _session_cached('_reference_map_cache', comparison_signature[0],
                                make_reference_map, maxsize=8)
            st.plotly_chart(h, width='stretch')
            difference_modes = ['Normalized shape']
            if ref.to_cd is not None and cand.to_cd is not None:
                difference_modes.append('Absolute intensity [cd]')
            difference_mode = st.selectbox('Difference map scale', difference_modes,
                                           key='difference_map_scale')
            absolute_difference = difference_mode == 'Absolute intensity [cd]'
            diff_figure = _session_cached(
                '_difference_map_cache', (*comparison_signature, score.rotation_deg, absolute_difference),
                lambda: difference_map(ref, cand, score.rotation_deg, absolute=absolute_difference),
                maxsize=16)
            st.plotly_chart(diff_figure, width='stretch')
            st.caption('Candidate minus reference after C rotation alignment. Red means higher candidate intensity; '
                       'blue means higher reference intensity. Both maps use the interpolated C/γ comparison grid '
                       '(C every 10°, γ = 0–90° every 5°). Normalized shape scales each luminaire independently '
                       'to its maximum; absolute intensity is available only when both files support cd conversion.')
            error_figure = _session_cached(
                '_angular_error_cache', (*comparison_signature, score.rotation_deg),
                lambda: angular_error_profile(ref, cand, score.rotation_deg), maxsize=12)
            st.plotly_chart(error_figure, width='stretch')
            st.caption('At each γ angle, RMS summarizes the normalized intensity differences across all 36 C planes '
                       'after rotation alignment. This profile uses equal C-plane weights and does not apply the '
                       'sin(γ) weighting used by the overall ranking RMSE. The angular grid is interpolated.')
            if ref.to_cd is not None and cand.to_cd is not None:
                flux_figure = _session_cached('_zonal_flux_cache', comparison_signature,
                                              lambda: zonal_flux_comparison(ref, cand), maxsize=8)
                st.plotly_chart(flux_figure, width='stretch')
                st.caption('Estimated flux in 30° gamma zones, integrated from intensity in cd over the full C circle. '
                           'Upper-hemisphere zones appear only when both files cover γ = 0–180°. Values are numerical '
                           'estimates from interpolated photometry, not manufacturer-declared luminaire flux. '
                           'C rotation does not change a full-circle zonal integral.')
            else:
                st.info('Zonal flux comparison is unavailable: both files need reliable conversion to cd.')

    st.divider()
    st.subheader('4.2 Catalogue similarity search')
    st.caption('Search the indexed catalogue for candidates similar to the reference. '
               'This search is separate from the local analysis set and runs only when requested. '
               'Similarity does not establish luminaire interchangeability.')
    if ref is None:
        session_state.pop('indexed_catalogue_search', None)
        session_state['indexed_catalogue_status'] = {'scope': None, 'state': 'not_searched'}
        st.info('Catalogue similarity search requires at least one valid reference luminaire.')
    else:
        catalogue_method = st.selectbox('Catalogue search method', ['LSH', 'Fourier-PCA-32 (experimental)'], key='catalogue_method')
        if catalogue_method == 'LSH':
            st.caption('Method: LSH. Candidate selection uses the feature index, followed by exact ranking '
                       'of the retrieved photometry using cosine similarity and weighted RMSE. '
                       'The Align C rotation setting applies. Index size is not provided by this method.')
        if catalogue_method != 'LSH':
            st.caption('Method: Fourier-PCA-32 (experimental). Candidate selection uses the saved Fourier-PCA-32 index, '
                       'followed by exact ranking of the retrieved photometry using cosine similarity and weighted RMSE.')
            if DEMO_MODE:
                fourier_index_path = os.environ.get('PHOTOLAB_FOURIER_INDEX_DIR', '')
                fourier_model_path = os.environ.get('PHOTOLAB_FOURIER_MODEL_DIR', '')
                if not fourier_index_path or not fourier_model_path:
                    session_state.pop('indexed_catalogue_search', None)
                    session_state['indexed_catalogue_status'] = {
                        'scope': (catalogue_method,
                                  _photometry_signature(ref, reference_hashes.get(ref.filename)),
                                  allow_rotation, fourier_index_path, fourier_model_path),
                        'state': 'unavailable',
                        'message': 'Catalogue search artifacts are unavailable. Contact the operator.',
                    }
                    st.error('Unavailable index: catalogue search artifacts are unavailable. Contact the operator.')
                    return
            else:
                fourier_index_path = st.text_input('Fourier index directory', key='fourier_catalogue_index')
                fourier_model_path = st.text_input('Fourier model directory', key='fourier_catalogue_model')
            st.caption('Fixed pool: 2000 candidates. Results cover the saved export, which may be incomplete or out of date. Rotation is enabled.')
        search_requested = st.button("Search indexed catalogue", key="search_indexed_catalogue")
        cached_search = session_state.get('indexed_catalogue_search')
        request_scope = (
            catalogue_method, _photometry_signature(ref, reference_hashes.get(ref.filename)),
            allow_rotation,
            fourier_index_path if catalogue_method != 'LSH' else None,
            fourier_model_path if catalogue_method != 'LSH' else None,
        )
        previous_status = session_state.get('indexed_catalogue_status')
        status = previous_status or {'scope': request_scope, 'state': 'not_searched'}
        if (status['scope'] != request_scope or
                (cached_search is None and status['state'] in ('results_available', 'no_matches'))):
            state = 'outdated' if status['state'] in ('results_available', 'no_matches', 'outdated') else 'not_searched'
            status = {'scope': request_scope, 'state': state}
        request_error = False
        cache_key = None
        search_url = None
        data_revision = None
        if cached_search is not None or search_requested:
            try:
                search_url = database_url()
                data_revision = catalogue_revision_or_none(search_url)
                index_signature = None
                if catalogue_method != 'LSH':
                    from photolab.ml_catalogue_search import artifact_state_signature
                    index_signature = artifact_state_signature(
                        Path(fourier_index_path) if fourier_index_path.strip() else Path('.missing-index'),
                        Path(fourier_model_path) if fourier_model_path.strip() else Path('.missing-model'),
                    )
                cache_key_base = (
                    catalogue_method,
                    _photometry_signature(ref, reference_hashes.get(ref.filename)),
                    allow_rotation,
                    hashlib.sha256(search_url.encode('utf-8')).hexdigest(),
                    catalogue_cache_revision(),
                    fourier_index_path if catalogue_method != 'LSH' else None,
                    fourier_model_path if catalogue_method != 'LSH' else None,
                    index_signature,
                )
                if data_revision is not None:
                    cache_key = (*cache_key_base, data_revision)
            except (DatabaseError, OSError, ValueError) as error:
                message = ('The catalogue search could not be completed. Try again or contact the operator.'
                           if DEMO_MODE else str(error))
                status = {'scope': request_scope, 'state': 'unavailable', 'message': message}
                request_error = True
                session_state.pop('indexed_catalogue_search', None)
                cached_search = None
        if cached_search is not None and (cache_key is None or cache_key != cached_search['key']):
            session_state.pop('indexed_catalogue_search', None)
            cached_search = None
            status = {'scope': request_scope, 'state': 'outdated'}
        if search_requested and search_url is not None and not request_error:
            try:
                def run_indexed_search():
                    if catalogue_method == 'LSH':
                        return (rank_catalogue(search_url, ref, allow_rotation=allow_rotation,
                                               reference_sha256=reference_hashes.get(ref.filename)), None)
                    from photolab.ml_catalogue_search import search as search_fourier_catalogue
                    if not fourier_index_path.strip() or not fourier_model_path.strip():
                        raise ValueError('Provide the Fourier index and model directories.')
                    return search_fourier_catalogue(
                        search_url, ref, Path(fourier_index_path), Path(fourier_model_path),
                        reference_sha256=reference_hashes.get(ref.filename))

                from photolab.demo_limits import search_slot
                with search_slot(DEMO_MODE):
                    (catalogue_search, index_manifest), stable_revision = read_with_catalogue_revision(
                        search_url, run_indexed_search)
                stable_artifacts = index_signature is None
                if index_signature is not None:
                    from photolab.ml_catalogue_search import artifact_state_signature
                    stable_artifacts = artifact_state_signature(
                        Path(fourier_index_path), Path(fourier_model_path)) == index_signature
                if stable_revision is not None and stable_artifacts:
                    cache_key = (*cache_key_base, stable_revision)
                    cached_search = {'key': cache_key, 'result': catalogue_search,
                                     'manifest': index_manifest, 'fresh': True}
                    session_state['indexed_catalogue_search'] = cached_search
                else:
                    cached_search = {'key': None, 'result': catalogue_search,
                                     'manifest': index_manifest, 'fresh': True}
                    session_state.pop('indexed_catalogue_search', None)
            except (DatabaseError, OSError, ValueError) as error:
                session_state.pop('indexed_catalogue_search', None)
                message = ('The catalogue search could not be completed. Try again or contact the operator.'
                           if DEMO_MODE else str(error))
                status = {'scope': request_scope, 'state': 'unavailable', 'message': message}
                cached_search = None
        if (cached_search is not None and
                (cache_key == cached_search['key'] or cached_search.get('fresh'))):
            catalogue_search = cached_search['result']
            index_manifest = cached_search['manifest']
            status = {'scope': request_scope,
                      'state': 'results_available' if catalogue_search.results else 'no_matches'}
            if index_manifest is not None:
                st.caption(f"Saved export: {index_manifest['shapes']} unique shapes (index size). Product metadata may be incomplete; similarity does not establish interchangeability.")
            st.caption(f'Candidate pool examined: {catalogue_search.candidates_examined}. '
                       'Exact ranking covers retrieved candidates, not an exhaustive scan of the full catalogue.')
            indexed_df, indexed_csv = session_table_payload(
                session_state, '_indexed_result_table_cache',
                (cached_search['key'], tuple(
                    (file_id, score.filename, score.manufacturer, score.catalogue_number,
                     score.cosine, score.rmse, score.rotation_deg)
                    for file_id, score in catalogue_search.results)),
                lambda: [{
                    "Catalogue ID": file_id,
                    "Candidate": score.filename,
                    "Brand": score.manufacturer or "unavailable",
                    "Catalogue number": score.catalogue_number or "unavailable",
                    "Cosine (1 = identical)": round(score.cosine, 5),
                    "RMSE (0 = identical)": round(score.rmse, 5),
                    "Rotation [°]": score.rotation_deg,
                } for file_id, score in catalogue_search.results], maxsize=8)
            if indexed_df.empty:
                st.info('No matches. No indexed candidates were found for this reference.')
            else:
                st.caption('Results available for the current reference and settings.')
                st.subheader("Indexed catalogue candidates")
                st.dataframe(indexed_df, width='stretch', hide_index=True)
                st.download_button("Download catalogue search CSV", indexed_csv,
                                   file_name="catalogue_ranking.csv", mime="text/csv")
        session_state['indexed_catalogue_status'] = status
        if status['state'] == 'not_searched':
            st.info('Not searched. Choose a method and click Search indexed catalogue to run the search.')
        elif status['state'] == 'outdated':
            st.info('Outdated results. The reference, settings, catalogue or index state changed, '
                    'or freshness could not be verified. Search again to refresh the results.')
        elif status['state'] == 'unavailable':
            st.error(f"Catalogue search unavailable (index/error): {status['message']}")

with t1:
    _render_ranking_tab()

with tquality:
    st.caption('This report describes the selected luminaire.')
    table_rows = []
    items_by_filename = {item.filename: item for item in parsed}
    for report in [selected_report] if selected_report is not None else []:
        item = items_by_filename.get(report.filename)
        down = estimated_downward_lumens(item) if item is not None else None
        table_rows.append({
            "File": report.filename, "Quality status": report.status,
            "Ready to compare": "yes" if report.comparison_ready else "no",
            "Format": item.format if item is not None else "unavailable — file rejected",
            "Manufacturer": item.manufacturer if item is not None else "unavailable",
            "Catalogue number": item.catalogue_number or "unavailable" if item is not None else "unavailable",
            "Model": item.luminaire if item is not None else "unavailable",
            "C planes": len(item.c_angles) if item is not None else None,
            "Gamma angles": len(item.gamma_angles) if item is not None else None,
            "Symmetry": item.symmetry if item is not None else "unavailable",
            "Source unit": item.unit if item is not None else "unavailable",
            "Power [W]": round(item.power_w, 2) if item is not None and item.power_w is not None else None,
            "Header flux [lm]": round(item.source_flux_lm, 1) if item is not None and item.source_flux_lm is not None else None,
            "Calculated downward flux [lm]": round(down, 1) if down is not None else None,
            "Covers γ 0–90°": "yes" if item is not None and item.covers_downward else "no",
            "Reasons / warnings": " | ".join(report.issues) or "none",
        })
    quality_df = pd.DataFrame(table_rows)
    if not quality_df.empty:
        quality_df = quality_df.astype({
            'C planes': 'Int64', 'Gamma angles': 'Int64',
            'Power [W]': 'Float64', 'Header flux [lm]': 'Float64',
            'Calculated downward flux [lm]': 'Float64',
        })
    if quality_df.empty:
        st.info('Your analysis set is empty. Choose a saved luminaire above and click '
                '“Add this luminaire to analysis”, or upload a photometry file in the sidebar.')
    else:
        st.dataframe(quality_df, width='stretch', hide_index=True)
        st.caption('Missing numeric values are shown as empty cells and exported as empty CSV fields; they are not zero.')
        st.download_button("Download quality report CSV", quality_df.to_csv(index=False, sep=";").encode("utf-8-sig"),
                           file_name="import_quality_report.csv", mime="text/csv")
    st.caption("Downward flux is a numerical estimate from the intensity distribution in cd; the header value may have a different meaning. "
               "Neither value is a measurement result or a manufacturer-declared luminaire efficacy.")
    with st.expander("File warnings and limitations"):
        for report in [selected_report] if selected_report is not None else []:
            if report.issues:
                st.write(f"**{report.filename}** ({report.status})")
                for note in report.issues:
                    st.caption("• " + note)
            else:
                st.caption(f"{report.filename}: no additional parser warnings.")

    st.divider()
    st.subheader('Source archive' if DEMO_MODE else 'Local PostgreSQL catalogue')
    if DEMO_MODE:
        st.info('The catalogue is read-only in this demonstration. Saving uploaded files is unavailable. '
                'Existing archived sources can be browsed below.')
    else:
        st.caption("Only files uploaded in this session can be saved. "
                   "Original bytes are archived locally; PostgreSQL stores photometry, quality reports and source references.")
    if not DEMO_MODE and not uploaded_records:
        st.info("Upload at least one IES or LDT file to save it to the local catalogue.")
    elif not DEMO_MODE and st.button("Save uploaded files to PostgreSQL", type="primary"):
        saved_new = 0
        saved_duplicates = 0
        catalogue_changed = False
        save_errors = []
        try:
            url = database_url()
        except DatabaseError as error:
            save_errors.append(str(error))
        else:
            for display_name, (original_name, content) in uploaded_records.items():
                item = items_by_filename.get(display_name)
                try:
                    stored = register_file_import(
                        url,
                        original_filename=original_name,
                        content=content,
                        format_name=item.format if item is not None else None,
                        quality_report=reports_by_filename[display_name],
                        application_version=APP_VERSION,
                        photometry=item,
                        source_root=artifact_root(),
                        source_description="Streamlit upload",
                    )
                    catalogue_changed = True
                except (DatabaseError, ValueError, OSError) as error:
                    save_errors.append(f"{original_name}: {error}")
                    continue
                if stored.duplicate:
                    saved_duplicates += 1
                else:
                    saved_new += 1
        if catalogue_changed:
            invalidate_catalogue_cache()
        if saved_new:
            st.success(f"Added {saved_new} new file(s) to the catalogue.")
        if saved_duplicates:
            st.info(f"Detected {saved_duplicates} duplicate(s); added an import alias instead.")
        for message in save_errors:
            st.error(message)

    if st.checkbox("Browse source archive", value=False, key="browse_sources"):
        try:
            source_page = st.number_input('Source archive page', min_value=1, value=1, step=1)
            source_rows = list_sources(database_url(), offset=(int(source_page) - 1) * 50)
            if not source_rows:
                st.info('No source records on this page.')
            else:
                sources = {row['file_id']: row for row in source_rows}
                chosen = st.selectbox('Source file', list(sources),
                                      format_func=lambda key: f"#{key} · {sources[key]['filename']} · {sources[key]['status']}")
                source = sources[chosen]
                if not source['path']:
                    st.info('This legacy record has no archived source. Upload and save the original again.')
                else:
                    content = read_source(artifact_root(), source['sha256'], source['size_bytes'])
                    filename = PureWindowsPath(source['filename'] or 'source.ies').name
                    st.success('Source integrity verified: SHA-256 and size match.')
                    st.download_button('Download original source', content, file_name=filename,
                                       mime='application/octet-stream', key=f'source_download_{chosen}')
                    if st.button('Reparse source and preview quality', key=f'reparse_{chosen}'):
                        try:
                            reparsed = load_photometry(filename, content)
                            report = assess_quality(reparsed)
                        except PhotometryError as error:
                            report = rejected_file_report(filename, str(error))
                        st.write({'status': report.status, 'comparison_ready': report.comparison_ready,
                                  'downward_flux_ready': report.downward_flux_ready, 'issues': list(report.issues)})
                        st.caption('Preview uses the current parser. Stored photometry is unchanged.')
        except (DatabaseError, ArtifactError, OSError) as error:
            st.error(str(error))

@_fragment
def _render_ml_tab():
    st.header('5. ML exploration (experimental)')
    st.caption('ML results are separate from the data quality report. Statistical unusualness does not mean a photometric error.')
    if not eligible:
        st.info('Add at least one valid luminaire or file to view its cluster and unusualness score.')
    elif not st.checkbox('Load ML predictions and representatives', value=False,
                         key='load_ml_exploration'):
        st.caption('ML inference and representative verification run when this option is selected.')
    else:
        model_root = Path(os.environ.get('PHOTOLAB_ML_MODEL_DIR', str(DEFAULT_BUNDLE)))
        try:
            bundle_state = bundle_artifact_state_signature(model_root)
            state_is_stable = not (bundle_state and bundle_state[0] in ('unreadable', 'unstable'))
            previous_bundle_state = session_state.get('_model_bundle_state')
            if not state_is_stable or previous_bundle_state != (str(model_root.resolve()), bundle_state):
                clear_bundle_cache = getattr(load_bundle_cached, 'cache_clear', None)
                if clear_bundle_cache is not None:
                    clear_bundle_cache()
            if state_is_stable:
                session_state['_model_bundle_state'] = (str(model_root.resolve()), bundle_state)
            else:
                session_state.pop('_model_bundle_state', None)
            deployment_bundle = load_bundle_cached(str(model_root.resolve()))
            ml_input_signature = tuple(
                (item.filename, _photometry_signature(item, reference_hashes.get(item.filename)))
                for item in eligible
            )
            ml_predictions = _session_cached(
                '_ml_prediction_cache',
                (deployment_bundle['bundle_pair_sha256'], ml_input_signature),
                lambda: predict_items(eligible, deployment_bundle), maxsize=4,
            )
            cluster_xy = ml_predictions['cluster_embedding']
            anomaly_values = ml_predictions['anomaly_scores']
            quality_by_name = {report.filename: report.status for report in quality_reports}
            ml_figure_key = (deployment_bundle['bundle_pair_sha256'], ml_input_signature,
                             tuple(quality_by_name.get(item.filename, 'no report') for item in eligible))
            ml_data, ml_csv = session_table_payload(
                session_state, '_ml_result_table_cache', ml_figure_key,
                lambda: [{
                    'File': item.filename,
                    'PC1': cluster_xy[index, 0], 'PC2': cluster_xy[index, 1],
                    'Cluster': f"Cluster {int(ml_predictions['cluster_labels'][index])}",
                    'Unusualness score': anomaly_values[index],
                    'Data quality': quality_by_name.get(item.filename, 'no report'),
                } for index, item in enumerate(eligible)], maxsize=4)
            def make_ml_figure():
                # Row IDs are unique within this cached input snapshot, even for
                # identical filenames/content. This projection has no background.
                point_ids = [f'input-{index + 1}' for index in range(len(ml_data))]
                return pca_figure(ml_data, point_ids=point_ids)
            figure = _session_cached('_ml_figure_cache', ('pca-3e2', ml_figure_key), make_ml_figure, maxsize=4)
            st.plotly_chart(figure, width='stretch')
            st.caption('Only the first two PCA components are shown. Distances and overlap in this projection '
                       'can hide differences in the full 32-dimensional representation; proximity does not establish luminaire equivalence.')
            tune_threshold = deployment_bundle['anomaly_manifest']['configuration'].get('selected_tune_threshold')
            display_data = prediction_table(ml_data, tune_threshold)
            st.dataframe(display_data, width='stretch', hide_index=True)
            score_chart = _session_cached(
                '_ml_score_figure_cache', ('score-3e2', ml_figure_key, tune_threshold),
                lambda: score_figure(display_data, tune_threshold), maxsize=4)
            st.plotly_chart(score_chart, width='stretch')
            st.download_button('Download ML results CSV', ml_csv,
                               'photometry_ml_results.csv', mime='text/csv')
            st.caption('Cluster ID is a group label, not a rank or quality rating. '
                       'Isolation Forest · Fourier-PCA-32: higher anomaly scores indicate greater unusualness relative to the training data.')
            st.caption('Model threshold comes from the saved model artifact and was selected using synthetic perturbations; '
                       'it does not identify errors in real data. Equality is shown as At model threshold. '
                       'Missing or non-finite scores and thresholds are unavailable for interpretation.')
            st.caption('Data quality status comes from a separate photometry check and is independent of the anomaly score. '
                       'The CSV retains its existing columns and values.')
            st.subheader('Measured cluster representatives')
            scoring_root = Path(os.environ.get('PHOTOLAB_ML_RESULTS_DIR', 'benchmark/ml-scoring-final2-20261212'))
            representative_path = scoring_root / 'representatives.json'
            report_path = scoring_root / 'report.json'
            try:
                scoring_signature = tuple(
                    hashlib.sha256(path.read_bytes()).hexdigest() for path in (representative_path, report_path)
                )
            except OSError:
                scoring_signature = None

            def load_and_verify_representatives():
                representative_record = json.loads(representative_path.read_text(encoding='utf-8'))
                if representative_record.get('models_sha256') != deployment_bundle['bundle_pair_sha256']:
                    raise ValueError('Representatives were produced by a different model version.')
                scoring_report = json.loads(report_path.read_text(encoding='utf-8'))
                if (scoring_report.get('model_manifests_sha256') != deployment_bundle['bundle_pair_sha256'] or
                        representative_record.get('source_manifest_sha256') != scoring_report.get('source_manifest_sha256')):
                    raise ValueError('Scoring report and representative file do not match.')
                records = sorted(representative_record['representatives'], key=lambda row: int(row['cluster']))
                ids = [int(row['file_id']) for row in records]
                current_url = database_url()

                def load_and_validate():
                    representatives = load_stored_photometries(current_url, ids) if ids else {}
                    if ids:
                        verify_representative_records(records, representatives, deployment_bundle)
                    return records, representatives

                return _catalogue_session_read(
                    '_representative_cache', current_url,
                    (deployment_bundle['bundle_pair_sha256'], scoring_signature),
                    load_and_validate, maxsize=2,
                )[0]

            try:
                representative_records, representatives = load_and_verify_representatives()
                current_scoring_signature = tuple(
                    hashlib.sha256(path.read_bytes()).hexdigest()
                    for path in (representative_path, report_path)
                )
                if current_scoring_signature != scoring_signature:
                    session_state.pop('_representative_cache', None)
            except (DatabaseError, ModelBundleError, OSError, ValueError, KeyError,
                    json.JSONDecodeError) as error:
                representative_records, representatives = [], {}
                _LOGGER.exception('Verified ML representatives could not be loaded')
                representative_error = '' if DEMO_MODE else str(error)
            else:
                representative_error = None
            if representative_records and representatives:
                representative_views = []
                def representative_view_cache(key, build):
                    return _session_cached('_representative_figure_cache', key, build, maxsize=16)
                for record in representative_records:
                    cluster_id = int(record['cluster'])
                    file_id = int(record['file_id'])
                    item = representatives.get(file_id)
                    if item is None:
                        continue
                    representative_signature = _photometry_signature(item)
                    view_signature = (deployment_bundle['bundle_pair_sha256'], representative_signature)
                    polar = representative_view_cache((VIEW_VERSION, 'small', view_signature),
                                                      lambda item=item: representative_polar(item))
                    representative_views.append((cluster_id, item, polar, view_signature))
                render_representatives(representative_views, representative_view_cache)
            else:
                st.info('Could not load verified representative photometry. Predictions remain available. '
                        f'{representative_error or ""}')
        except (ModelBundleError, OSError, ValueError, DatabaseError) as error:
            _LOGGER.exception('Saved ML models could not be loaded')
            st.warning('Saved ML models are unavailable or incompatible. Contact the operator.'
                       if DEMO_MODE else
                       f'Saved ML models are unavailable or incompatible: {error}. '
                       'Check PHOTOLAB_ML_MODEL_DIR and follow docs/ML_DEPLOYMENT.md.')

    with st.expander('Experimental archive — historical PCA'):
        st.caption('Historical pca32-v5 artifact. Its split may contain near duplicates across subsets; '
                   'results cover only the saved subset and are not the final result.')
        if ref is not None and st.button('Search historical PCA sample', key='offline_ml_search'):
            try:
                _, offline_arrays = load_index(Path("experiments/runs/pca32-v5"))
                offline_results = HybridIndex(offline_arrays).search(
                    ref, candidates=min(100, len(offline_arrays["file_ids"])),
                    limit=min(10, len(offline_arrays["file_ids"])))
                result_ids = [row["file_id"] for row in offline_results]
                result_items = load_stored_photometries(database_url(), result_ids)
                result_table = pd.DataFrame(offline_results)
                result_table.insert(1, "file", [product_label(result_items[file_id])
                                                if file_id in result_items else 'photometry unavailable'
                                                for file_id in result_ids])
                st.caption('RMSE compares distribution shape. Results are candidates for review, not confirmation of interchangeability.')
                st.dataframe(result_table, width="stretch", hide_index=True, column_config={
                    "rmse": st.column_config.NumberColumn(format="%.8f"),
                    "cosine": st.column_config.NumberColumn(format="%.8f"),
                })
            except (OSError, ValueError, KeyError, DatabaseError) as error:
                _LOGGER.exception('Historical PCA search failed')
                st.warning('Historical PCA index is unavailable or incompatible. Contact the operator.')

st.divider()
st.caption("PhotometryLab 0.1 · Research use / prototype")
with t3:
    _render_ml_tab()
