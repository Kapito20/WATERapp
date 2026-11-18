"""Zakładka Attacks: etap attack – obrazy z 1_embedded/ × ataki i kaskady → 2_attacked/.

Odpowiednik CLI: ``attack`` (także ``attack --file``; ``02_ARCHITECTURE.md`` §4), funkcja silnika
``engine.attack()``. Zamknięta lista 8 ataków: ``01_PROJECT_ASSUMPTIONS.md`` §4.3.
Układ: ``agents/prompts/gui.md`` §7.3.
"""

from collections.abc import Sequence
from pathlib import Path

import streamlit as st

from core import attack_mgr, engine, storage_mgr
from gui import views as ui

DRAFT_KEY: str = "attacks-cascade-draft"
CASCADES_KEY: str = "attacks-cascades"
STEP_KEY: str = "attacks-cascade-step"


def render() -> None:
    """Układ studia: kreator ataków (1/3) | podgląd degradacji (2/3)."""
    ui.page_header(
        "Attacks – Studio degradacji i ataków",
        "Etap attack poddaje każdy obraz z 1_embedded/ każdemu atakowi lub kaskadzie z listy i zapisuje wyniki "
        "w 2_attacked/.",
    )
    st.session_state.setdefault(DRAFT_KEY, [])
    st.session_state.setdefault(CASCADES_KEY, [])
    config_column, preview_column = st.columns([1, 2])
    with config_column:
        _render_builder()
    with preview_column:
        if _render_preview():
            st.page_link("views/extraction.py", label="Przejdź do zakładki Extraction", icon=":material/arrow_forward:")


def _render_builder() -> None:
    with st.container(border=True):
        st.subheader("Kreator ataków")
        singles = st.multiselect("Ataki pojedyncze", attack_mgr.attack_names(), key="attacks-singles")
        entries = [[name] for name in singles] + [list(cascade) for cascade in st.session_state[CASCADES_KEY]]
        _render_cascade_builder()

        with st.form("attacks_form"):
            cascades = ui.cascade_queue_controls(entries, "attacks")
            submitted = st.form_submit_button("Wykonaj ataki", type="primary", width="stretch")
        if submitted:
            with ui.input_errors(), ui.progress_bar() as on_progress:
                report = engine.attack(cascades, on_progress=on_progress)
                st.success(f"Etap attack zakończony: {len(report.outputs)} plików w {storage_mgr.ATTACKED_STAGE}/.")
                ui.stage_errors(report.errors)

        with st.expander("Atak na pojedynczy plik"):
            _render_file_attack(entries)


def _render_cascade_builder() -> None:
    draft: list[str] = st.session_state[DRAFT_KEY]
    step_column, add_column = st.columns([2, 1], vertical_alignment="bottom")
    with step_column:
        st.selectbox("Krok kaskady", attack_mgr.attack_names(), key=STEP_KEY)
    with add_column:
        st.button("Dodaj krok kaskady", type="secondary", width="stretch", on_click=_add_cascade_step)
    pending = f" {storage_mgr.CASCADE_SEPARATOR} ".join(draft) if draft else "brak kroków"
    st.caption(f"Kaskada w budowie (kroki wykonywane po kolei): {pending}")
    commit_column, reset_column = st.columns(2)
    with commit_column:
        st.button("Zatwierdź kaskadę", type="secondary", width="stretch", disabled=not draft, on_click=_commit_cascade)
    with reset_column:
        st.button(
            "Wyczyść kaskady",
            type="secondary",
            width="stretch",
            disabled=not (draft or st.session_state[CASCADES_KEY]),
            on_click=_reset_cascades,
        )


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
        submitted = st.form_submit_button("Wykonaj ataki na pliku", type="primary", width="stretch")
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


def _add_cascade_step() -> None:
    st.session_state[DRAFT_KEY] = [*st.session_state[DRAFT_KEY], st.session_state[STEP_KEY]]


def _commit_cascade() -> None:
    st.session_state[CASCADES_KEY] = [*st.session_state[CASCADES_KEY], st.session_state[DRAFT_KEY]]
    st.session_state[DRAFT_KEY] = []


def _reset_cascades() -> None:
    st.session_state[DRAFT_KEY] = []
    st.session_state[CASCADES_KEY] = []


render()
