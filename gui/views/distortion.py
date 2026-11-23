"""Zakładka Distortion (dawne Attacks): etap attack – obrazy z 1_embedded/ × ataki i kaskady → 2_attacked/.

Odpowiednik CLI: ``attack`` (także ``attack --file``; ``02_ARCHITECTURE.md`` §4), funkcja silnika
``engine.attack()``. Zamknięta lista 8 ataków: ``01_PROJECT_ASSUMPTIONS.md`` §4.3.
Układ: ``agents/prompts/gui.md`` §7.3.
"""

from collections.abc import Sequence
from pathlib import Path

import streamlit as st

from core import engine, storage_mgr
from gui import views as ui


def render() -> None:
    """Układ studia: kreator ataków (1/3) | podgląd degradacji (2/3)."""
    ui.page_header(
        "Distortion – Studio ataków i zniekształceń",
        "Etap attack poddaje każdy obraz z 1_embedded/ każdemu atakowi lub kaskadzie z listy i zapisuje wyniki "
        "w 2_attacked/.",
    )
    config_column, preview_column = st.columns([1, 2])
    with config_column:
        _render_builder()
    with preview_column:
        if _render_preview():
            st.page_link("views/extraction.py", label="Przejdź do zakładki Extraction")


def _render_builder() -> None:
    with st.container(border=True):
        st.subheader("Kreator ataków")
        entries = ui.attack_entries_control("attacks")

        has_embedded = bool(storage_mgr.list_stage_images(storage_mgr.EMBEDDED_STAGE))
        missing = [] if entries else ["ataku ani kaskady"]
        if not has_embedded:
            missing.append("obrazów ze znakiem w bieżącej sesji (zakładka Embedding)")
        with st.form("attacks_form"):
            cascades = ui.cascade_queue_controls(entries, "attacks")
            ready = ui.action_ready(missing)
            submitted = st.form_submit_button("Wykonaj ataki", type="primary", width="stretch", disabled=not ready)
        if submitted:
            with ui.input_errors(), ui.progress_bar() as on_progress:
                report = engine.attack(cascades, on_progress=on_progress)
                st.success(f"Etap attack zakończony: {len(report.outputs)} plików w {storage_mgr.ATTACKED_STAGE}/.")
                ui.stage_errors(report.errors)

        with st.expander("Atak na pojedynczy plik"):
            _render_file_attack(entries)


def _render_file_attack(entries: Sequence[Sequence[str]]) -> None:
    st.caption("Odpowiednik attack --file: atakowany jest jeden plik, a wyniki trafiają do 2_attacked/ bieżącej sesji.")
    sessions = ui.session_choices()
    session = sessions[st.selectbox("Sesja źródłowa", list(sessions), key="attacks-file-session")]
    files = {path.name: path for path in ui.session_stage_images(session, [storage_mgr.EMBEDDED_STAGE])}
    if not files:
        st.caption("Brak obrazów w 1_embedded/ wybranej sesji.")
        return
    with st.form("attacks_file_form"):
        chosen = st.selectbox("Plik obrazu ze znakiem", list(files), key="attacks-file-image")
        cascades = ui.cascade_queue_controls(entries, "attacks-file")
        ready = ui.action_ready([] if entries else ["ataku ani kaskady"])
        submitted = st.form_submit_button("Wykonaj ataki na pliku", type="primary", width="stretch", disabled=not ready)
    if submitted:
        with ui.input_errors(), ui.progress_bar() as on_progress:
            report = engine.attack(cascades, source=files[chosen], on_progress=on_progress)
            st.success(f"Etap attack zakończony: {len(report.outputs)} plików w {storage_mgr.ATTACKED_STAGE}/.")
            for cell, output in zip(ui.grid_cells(len(report.outputs)), report.outputs, strict=True):
                with cell:
                    ui.stage_image(output)
            ui.stage_errors(report.errors)


def _render_preview() -> bool:
    with st.container(border=True):
        st.subheader("Podgląd degradacji")
        manifest = ui.current_manifest()
        embedded_files = {path.name: path for path in storage_mgr.list_stage_images(storage_mgr.EMBEDDED_STAGE)}
        if manifest is None or not embedded_files:
            st.info("Brak obrazów w 1_embedded/. Rozpocznij potok w zakładce Embedding.")
            return False
        ui.session_caption(manifest)
        cascades = ui.manifest_cascades(manifest)
        if not cascades or not storage_mgr.list_stage_images(storage_mgr.ATTACKED_STAGE):
            st.info("Brak obrazów w 2_attacked/. Zdefiniuj ataki w kreatorze i kliknij Wykonaj ataki.")
            return False
        embedded = embedded_files[st.selectbox("Obraz ze znakiem do podglądu", list(embedded_files), key="attacks-preview")]
        for cascade in cascades:
            _render_attack_row(embedded, cascade)
    return True


def _render_attack_row(embedded: Path, cascade: ui.AttackCascade) -> None:
    attacked = ui.attacked_file(embedded, cascade)
    st.markdown(f"**{storage_mgr.cascade_label(cascade)}** · `{storage_mgr.cascade_params_json(cascade)}`")
    before_column, after_column, map_column = st.columns(3)
    with before_column:
        ui.stage_image(embedded)
    with after_column:
        ui.stage_image(attacked)
    with map_column:
        ui.difference_chart(ui.cached_difference_map(embedded, attacked), key=f"attacks-map-{attacked.name}")
        st.caption("Mapa ataku: 1_embedded → 2_attacked")


render()
