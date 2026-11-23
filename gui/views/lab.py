"""Zakładka Lab: analiza pojedyncza – jeden obraz × kolejka algorytmów × ataki w jednym przebiegu.

Odpowiednik CLI: ``run`` (``02_ARCHITECTURE.md`` §4), funkcja silnika ``engine.run()``
(``embed`` → ``attack`` → ``extract`` z oceną). Układ: ``agents/prompts/gui.md`` §7.5.
"""

import json
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import streamlit as st

from core import engine, metrics, storage_mgr
from gui import views as ui

GRID_HEADERS: tuple[str, ...] = (
    "0_cover – nośnik",
    "1_embedded – obraz ze znakiem",
    "Mapa osadzenia: 0_cover → 1_embedded",
    "2_attacked – obraz po ataku",
    "3_extracted – odzyskane logo",
)


def render() -> None:
    """Konfiguracja analizy (góra) | macierz wizualna etapów (środek) | tabela metryk (dół)."""
    ui.page_header(
        "Lab – Laboratorium analizy pojedynczej",
        "Analiza pojedyncza wykonuje w jednym przebiegu embed → attack → extract z oceną dla jednego obrazu, "
        "kolejki wtyczek i listy ataków; nowa analiza czyści workspace/current/.",
    )
    _render_configuration()
    manifest = ui.current_manifest()
    results = ui.current_results()
    _render_stage_grid(manifest, results)
    if results is not None:
        with st.container(border=True):
            st.subheader("Tabela metryk (results.csv)")
            ui.results_table(results)


def _render_configuration() -> None:
    with st.container(border=True):
        st.subheader("Konfiguracja analizy pojedynczej")
        image_column, payload_column, plugin_column, attack_column = st.columns(4)
        with image_column:
            st.markdown("**Obraz nośny**")
            image = _image_control()
        with payload_column:
            st.markdown("**Profil i ładunek**")
            logo = ui.logo_control("lab-logo")
            ui.logo_preview(logo)
        with plugin_column:
            st.markdown("**Kolejka wtyczek**")
            plugins = engine.discover_plugins()
            selected = st.multiselect("Wtyczki", list(plugins), key="lab-plugins")
        with attack_column:
            st.markdown("**Ataki i kaskady**")
            entries = ui.attack_entries_control("lab")

        with st.form("lab_form"):
            image_column, payload_column, plugin_column, attack_column = st.columns(4)
            with image_column:
                _render_source_preview(image)
            with payload_column:
                payload = ui.payload_controls("lab")
            with plugin_column:
                requests = ui.plugin_queue_controls(selected, plugins, "lab")
            with attack_column:
                cascades = ui.cascade_queue_controls(entries, "lab")
                st.caption(ui.NONE_VARIANT_NOTE)
            ready = ui.action_ready(_missing_choices(image, selected))
            submitted = st.form_submit_button("Uruchom analizę", type="primary", width="stretch", disabled=not ready)
        if submitted and image is not None:
            _run_analysis(image, requests, cascades, payload, logo)


def _missing_choices(image: Path | None, selected: list[str]) -> list[str]:
    missing = [] if image is not None else ["obrazu nośnego"]
    if not selected:
        missing.append("wtyczki (kolejka wtyczek)")
    return missing


def _image_control() -> Path | None:
    folder = ui.dataset_folder_control("lab-folder")
    if folder is None:
        return None
    images = {image.name: image for image in ui.image_files(folder)}
    return images[st.selectbox("Obraz", list(images), key="lab-image")]


def _render_source_preview(image: Path | None) -> None:
    if image is None:
        st.caption("Brak obrazu nośnego.")
        return
    with ui.input_errors():
        st.image(ui.source_image(image), caption=f"{ui.display_path(image)} (512x512)", width="stretch")


def _run_analysis(
    image: Path,
    requests: list[ui.PluginRequest],
    cascades: list[ui.AttackCascade],
    payload: ui.PayloadSettings,
    logo: Path,
) -> None:
    with ui.input_errors(), st.spinner("Potok embed → attack → extract…"):
        report = engine.run(
            image,
            requests,
            cascades,
            profile=payload.profile,
            payload_mode=payload.mode,
            logo=logo,
            seed=payload.seed,
        )
        st.success(f"Analiza zakończona: {len(report.results)} wierszy w {storage_mgr.RESULTS_NAME}.")
        ui.stage_errors(report.errors)


def _render_stage_grid(manifest: Mapping[str, Any] | None, results: pd.DataFrame | None) -> None:
    with st.container(border=True):
        st.subheader("Macierz wizualna etapów")
        if manifest is None or results is None:
            st.info(
                "Brak results.csv w bieżącej sesji. Analizę pojedynczą rozpoczyna zakładka Lab: wybierz obraz, "
                "wtyczki i ataki, a następnie kliknij Uruchom analizę."
            )
            return
        ui.session_caption(manifest)
        image_name = ui.preview_image_name(manifest, key="lab-preview-image")
        rows = results[results["image"] == image_name].to_dict(orient="records")
        cover = ui.cover_file(image_name)
        embedding_maps = {
            embedded: ui.cached_difference_map(cover, embedded)
            for embedded in dict.fromkeys(ui.row_embedded_file(row) for row in rows)
        }
        shared_zmax = _shared_scale_max(embedding_maps.values())
        for header_column, header in zip(st.columns(len(GRID_HEADERS)), GRID_HEADERS, strict=True):
            header_column.caption(header)
        for index, row in enumerate(rows):
            _render_grid_row(index, row, cover, embedding_maps, shared_zmax)


def _shared_scale_max(maps: Iterable[np.ndarray | None]) -> int | None:
    """Wspólny górny kraniec skali map osadzenia w siatce (gui.md §7.5); ``None`` bez zmian w obrazie."""
    peaks = [int(difference.max()) for difference in maps if difference is not None]
    return max(peaks, default=0) or None


def _render_grid_row(
    index: int,
    row: Mapping[str, Any],
    cover: Path,
    embedding_maps: Mapping[Path, np.ndarray | None],
    shared_zmax: int | None,
) -> None:
    embedded = ui.row_embedded_file(row)
    attacked = ui.row_attacked_file(row)
    extracted = ui.extracted_file(row)
    params = ui.format_params(json.loads(row["params"]))
    st.markdown(f"**{row['plugin']}** · `{params}` · atak: `{ui.attack_label(row)}`")
    cover_column, embedded_column, map_column, attacked_column, extracted_column = st.columns(len(GRID_HEADERS))
    with cover_column:
        ui.stage_image(cover)
    with embedded_column:
        ui.stage_image(embedded)
    with map_column:
        ui.difference_chart(embedding_maps[embedded], key=f"lab-map-{index}-{embedded.name}", zmax=shared_zmax)
    with attacked_column:
        ui.stage_image(attacked)
        if row["attack"] == metrics.NO_ATTACK:
            st.caption("Wariant none: ekstrakcja z obrazu ze znakiem.")
    with extracted_column:
        if extracted.is_file():
            ui.logo_image(ui.session_logo(extracted), f"{extracted.name} · passed: {ui.yes_no(row['passed'])}")
        else:
            st.caption(f"Brak pliku {extracted.name}")


render()
