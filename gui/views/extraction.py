"""Zakładka Extraction: etap extract z oceną – 3_extracted/ i results.csv bieżącej sesji.

Odpowiednik CLI: ``extract`` oraz ``extract --file`` (``02_ARCHITECTURE.md`` §4), funkcje silnika
``engine.extract()`` i ``engine.extract_file()``. Układ: ``agents/prompts/gui.md`` §7.4.
"""

from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from core import engine, storage_mgr
from gui import views as ui

FILE_EXTRACTION_FIELDS: tuple[str, ...] = ("plugin", "params", "profile", "capacity_bits", "ber", "ncc", "extract_time_s")


def render() -> None:
    """Układ studia: sterowanie ekstrakcją (1/3) | wyniki ekstrakcji (2/3)."""
    ui.page_header(
        "Extraction – Studio ekstrakcji i weryfikacji",
        "Etap extract odczytuje znak z 1_embedded/ (wariant none) i 2_attacked/, zapisuje odzyskane logo "
        "w 3_extracted/ i ocenia wynik w results.csv.",
    )
    control_column, results_column = st.columns([1, 2])
    with control_column:
        _render_controls()
    with results_column:
        _render_results()


def _render_controls() -> None:
    with st.container(border=True):
        st.subheader("Sterowanie ekstrakcją")
        with st.form("extraction_form"):
            st.caption(
                "Wtyczka, params i profil pochodzą z manifest.json bieżącej sesji, a obraz referencyjny "
                "wtyczek nieślepych z 0_cover/."
            )
            submitted = st.form_submit_button("Wyodrębnij i oceń", type="primary", width="stretch")
        if submitted:
            with ui.input_errors(), ui.progress_bar() as on_progress:
                report = engine.extract(on_progress=on_progress)
                st.success(
                    f"Etap extract zakończony: {len(report.outputs)} plików w {storage_mgr.EXTRACTED_STAGE}/, "
                    f"{len(report.results)} wierszy w {storage_mgr.RESULTS_NAME}."
                )
                ui.stage_errors(report.errors)

        with st.expander("Ekstrakcja pliku spoza sesji"):
            _render_file_extraction()


def _render_file_extraction() -> None:
    st.caption("Odpowiednik extract --file: wynik w pamięci, bez zmiany workspace/current/.")
    plugins = engine.discover_plugins()
    if not plugins:
        st.caption("Nie wykryto żadnej wtyczki.")
        return
    sessions = ui.session_choices()
    session = sessions[st.selectbox("Sesja źródłowa", list(sessions), key="extraction-file-session")]
    info = plugins[st.selectbox("Wtyczka", list(plugins), key="extraction-file-plugin")]
    stages = [storage_mgr.EMBEDDED_STAGE, storage_mgr.ATTACKED_STAGE]
    files = {f"{path.parent.name}/{path.name}": path for path in ui.session_stage_images(session, stages)}
    if not files:
        st.caption("Brak obrazów w 1_embedded/ i 2_attacked/ wybranej sesji.")
        return
    covers = {path.name: path for path in ui.session_stage_images(session, [storage_mgr.COVER_STAGE])}
    logos = {ui.display_path(logo): logo for logo in ui.logo_files()}

    with st.form("extraction_file_form"):
        chosen_file = st.selectbox("Plik obrazu", list(files), key="extraction-file-image")
        profile = ui.profile_control("extraction-file-profile")
        chosen_logo = st.selectbox("Logo odniesienia", list(logos), key="extraction-file-logo")
        chosen_cover = None
        if not info.is_blind:
            chosen_cover = st.selectbox(
                "Oryginalny obraz nośny (cover)", list(covers), key="extraction-file-cover", help="Wymagany przez wtyczkę nieślepą."
            )
        params = ui.plugin_params_controls(info, "extraction-file")
        submitted = st.form_submit_button("Wyodrębnij z pliku", type="primary", width="stretch")
    if submitted:
        with ui.input_errors():
            extraction = engine.extract_file(
                files[chosen_file],
                (info.key, params),
                profile,
                logos[chosen_logo],
                None if chosen_cover is None else covers[chosen_cover],
            )
            st.success(f"Ekstrakcja z pliku {chosen_file} zakończona.")
            _render_file_extraction_result(extraction, logos[chosen_logo])


def _render_file_extraction_result(extraction: engine.FileExtraction, logo: Path) -> None:
    expected_column, recovered_column = st.columns(2)
    with expected_column:
        ui.logo_image(ui.payload_logo(logo, extraction.profile), "Logo oczekiwane")
    with recovered_column:
        ui.logo_image(ui.enlarge_logo(extraction.logo), "Logo odzyskane")
    values = {
        "plugin": extraction.plugin,
        "params": ui.format_params(extraction.params),
        "profile": extraction.profile,
        "capacity_bits": str(extraction.capacity_bits),
        "ber": ui.format_metric("ber", extraction.ber),
        "ncc": ui.format_metric("ncc", extraction.ncc),
        "extract_time_s": ui.format_metric("extract_time_s", extraction.extract_time_s),
    }
    table = pd.DataFrame({"pole": list(FILE_EXTRACTION_FIELDS), "wartość": [values[field] for field in FILE_EXTRACTION_FIELDS]})
    st.dataframe(table, hide_index=True)


def _render_results() -> None:
    manifest = ui.current_manifest()
    results = ui.current_results()
    with st.container(border=True):
        st.subheader("Logo oczekiwane i odzyskane")
        if manifest is None:
            st.info("Brak aktywnej sesji. Rozpocznij potok w zakładce Embedding.")
        elif results is None:
            st.info(
                "Brak results.csv w bieżącej sesji. Potok rozpoczyna zakładka Embedding; "
                "ekstrakcję uruchamia przycisk Wyodrębnij i oceń."
            )
        elif manifest["payload"]["mode"] != engine.PAYLOAD_LOGO:
            st.caption("Ładunek random: zestawienie logo dotyczy wyłącznie trybu logo.")
        else:
            _render_logo_comparison(manifest, results)
    if results is not None:
        with st.container(border=True):
            st.subheader("Wyniki oceny (results.csv)")
            ui.results_table(results)


def _render_logo_comparison(manifest: dict[str, Any], results: pd.DataFrame) -> None:
    image_name = ui.preview_image_name(manifest, key="extraction-preview-image")
    rows = results[results["image"] == image_name].to_dict(orient="records")
    with ui.input_errors():
        expected = ui.payload_logo(ui.project_path(manifest["payload"]["logo"]), manifest["profile"])
        cells = ui.grid_cells(len(rows) + 1)
        with next(cells):
            ui.logo_image(expected, f"Logo oczekiwane (profil {manifest['profile']})")
        for cell, row in zip(cells, rows, strict=True):
            extracted = ui.extracted_file(row)
            with cell:
                if extracted.is_file():
                    ui.logo_image(ui.session_logo(extracted), f"{extracted.name} · passed: {ui.yes_no(row['passed'])}")
                else:
                    st.caption(f"Brak pliku {extracted.name}")


render()
