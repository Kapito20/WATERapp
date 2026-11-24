"""Zakładka Lab: analiza pojedyncza – jeden obraz × kolejka algorytmów × ataki w jednym przebiegu.

Odpowiednik CLI: ``run`` (``02_ARCHITECTURE.md`` §4), funkcja silnika ``engine.run()``
(``embed`` → ``attack`` → ``extract`` z oceną). Układ: ``agents/prompts/gui.md`` §7.5; lista kaskad,
edytor kroku ataku i kontrolka zakresu to wspólne komponenty (§6).
"""

import json
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import streamlit as st

from core import engine, metrics, storage_mgr
from gui import views as ui

QUEUE_KEY: str = "lab"
ATTACK_LIST_KEY: str = "lab"
RANGE_KEY: str = "lab-range"
COVER_IMPORT_KEY: str = "lab-import"
COVER_KEY: str = "lab-cover"
PREVIEW_IMAGE_KEY: str = "lab-preview-image"


def render() -> None:
    """Konfiguracja analizy (góra) | macierz wizualna etapów (środek) | tabela metryk (dół)."""
    ui.page_header(
        "Lab – Analiza pojedyncza",
        "Analiza pojedyncza wykonuje w jednym przebiegu embed → attack → extract z oceną dla jednego obrazu, "
        "kolejki algorytmów i listy ataków; nowa analiza przenosi bieżącą sesję do workspace/previous/.",
    )
    _render_configuration()
    manifest = ui.current_manifest()
    results = ui.current_results()
    _render_stage_grid(manifest, results)
    if results is not None:
        with ui.tile(ui.TILE_NEUTRAL, "lab-results"):
            st.subheader("Tabela metryk (results.csv)")
            ui.results_table(results)


def _render_configuration() -> None:
    with ui.tile(ui.TILE_INPUT, "lab-configuration"):
        st.subheader("Konfiguracja analizy pojedynczej")
        image_column, payload_column, plugin_column, attack_column = st.columns(4)
        with image_column:
            st.markdown("**Obraz nośny**")
            image = _cover_control()
        with payload_column:
            st.markdown("**Profil i ładunek**")
            logo = ui.logo_control("lab-logo")
            ui.logo_preview(logo)
        with plugin_column:
            st.markdown("**Kolejka algorytmów**")
            plugins = engine.discover_plugins()
            queue = ui.plugin_queue_editor(plugins, QUEUE_KEY)
        with attack_column:
            st.markdown("**Ataki i kaskady**")
            cascades = ui.attack_list_control(ATTACK_LIST_KEY, ui.PreviewSource(image, ui.ROLE_ORIGINAL))
            range_enabled, range_target = ui.attack_range_target_control(cascades, RANGE_KEY)

        with st.form("lab_form"):
            image_column, payload_column, plugin_column, attack_column = st.columns(4)
            with image_column:
                _render_source_preview(image)
            with payload_column:
                payload = ui.payload_controls("lab")
            with plugin_column:
                st.caption("Parametry wpisów kolejki – kafelki pod wierszem.")
            with attack_column:
                range_text = ui.attack_range_bounds_control(range_target, RANGE_KEY) if range_target else None
                st.caption(ui.NONE_VARIANT_NOTE)
            requests = ui.plugin_queue_tiles(queue, plugins, QUEUE_KEY)
            ready = ui.action_ready(_missing_choices(queue, range_enabled, range_target))
            distinct = ui.queue_distinct(requests)
            submitted = st.form_submit_button("Uruchom analizę", type="primary", width="stretch", disabled=not ready)
        if submitted and distinct:
            attacks = ui.with_attack_range(cascades, range_target, range_text) if range_target and range_text else cascades
            _run_analysis(image, requests, attacks, payload, logo)


def _missing_choices(
    queue: Sequence[ui.QueueEntry], range_enabled: bool, range_target: ui.RangeTarget | None
) -> list[str]:
    missing = [] if queue else ["algorytmu (kolejka algorytmów)"]
    if range_enabled and range_target is None:
        missing.append("parametru zakresu (lista ataków nie ma parametru liczbowego)")
    return missing


def _cover_control() -> Path:
    """Obraz nośny jak w Embedding (``gui.md`` §7.5): ``src/example.png``, ``workspace/datasets/``, ``uploads/``."""
    imported = ui.image_import_control(COVER_IMPORT_KEY)
    if imported:
        st.session_state[COVER_KEY] = ui.display_path(imported[0])
    return ui.choice_control("Obraz", ui.cover_source_choices(include_folders=False), COVER_KEY)


def _render_source_preview(image: Path) -> None:
    with ui.input_errors():
        st.image(ui.source_image(image), width="stretch")
        ui.role_caption(ui.ROLE_ORIGINAL, image)
        ui.details(
            [
                f"{ui.ROLE_ORIGINAL} → `{ui.display_path(image)}`",
                f"Reguła 512x512: `{ui.cover_description(image)}`",
            ]
        )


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
    with ui.tile(ui.TILE_NEUTRAL, "lab-grid"):
        st.subheader("Macierz wizualna etapów")
        if manifest is None or results is None:
            st.info(
                "Brak results.csv w bieżącej sesji. Analizę pojedynczą rozpoczyna zakładka Lab: wybierz obraz, "
                "algorytmy i ataki, a następnie kliknij „Uruchom analizę”."
            )
            return
        ui.session_caption(manifest)
        image_name = ui.preview_image_name(manifest, key=PREVIEW_IMAGE_KEY)
        rows = results[results["image"] == image_name].to_dict(orient="records")
        cover = ui.cover_file(image_name)
        embedded_files = dict.fromkeys(ui.row_embedded_file(row) for row in rows)
        shared_zmax = _shared_scale_max(ui.cached_difference_map(cover, embedded) for embedded in embedded_files)
        with ui.input_errors():
            for row in rows:
                _render_combination(row, cover, shared_zmax)


def _shared_scale_max(maps: Iterable[np.ndarray | None]) -> int | None:
    """Wspólny górny kraniec skali map osadzenia w siatce (gui.md §7.5); ``None`` bez zmian w obrazie."""
    peaks = [int(difference.max()) for difference in maps if difference is not None]
    return max(peaks, default=0) or None


def _render_combination(row: Mapping[str, Any], cover: Path, shared_zmax: int | None) -> None:
    """Kafelek kombinacji wtyczka × atak: Obraz oryginalny | Obraz ze znakiem | mapa | Obraz po ataku | Znak odzyskany."""
    embedded = ui.row_embedded_file(row)
    attacked = ui.row_attacked_file(row)
    extracted = ui.extracted_file(row)
    no_attack = row["attack"] == metrics.NO_ATTACK
    verified_role = ui.ROLE_EMBEDDED if no_attack else ui.ROLE_ATTACKED
    plugin_params = json.loads(row["params"])
    params = ui.format_plugin_params(row["plugin"], plugin_params)
    attack = ui.attack_label(row)
    passed = ui.yes_no(row[ui.PASSED_COLUMN])
    recovered = ui.session_logo(extracted) if extracted.is_file() else None
    identifier = f"lab-{extracted.stem}"
    with ui.tile(ui.TILE_NEUTRAL, identifier):
        ui.badge_row(
            [
                *ui.plugin_badges(row["plugin"], plugin_params),
                ui.attack_chip(ui.row_cascade(row)),
                (f"BER {ui.format_metric('ber', row['ber'])}", "gray"),
                (f"passed: {passed}", "green" if passed == ui.YES else "red"),
            ]
        )
        ui.image_row(
            [
                ui.ImageCell(ui.TILE_INPUT, ui.ROLE_ORIGINAL, cover),
                ui.ImageCell(ui.TILE_NEUTRAL, ui.ROLE_EMBEDDED, embedded),
                ui.difference_cell(cover, embedded, ui.ROLE_EMBEDDING_MAP, zmax=shared_zmax),
                ui.ImageCell(ui.TILE_NEUTRAL, verified_role, attacked),
                ui.ImageCell(ui.TILE_RESULT, ui.ROLE_RECOVERED_MARK, recovered, ui.display_path(extracted)),
            ],
            key=identifier,
        )
        if no_attack:
            st.caption("Wariant none: ekstrakcja z obrazu ze znakiem.")
        ui.details(
            [
                f"{ui.ROLE_ORIGINAL} → `{ui.display_path(cover)}`",
                f"{ui.ROLE_EMBEDDED} → `{ui.display_path(embedded)}`",
                f"{verified_role} → `{ui.display_path(attacked)}`",
                f"{ui.ROLE_RECOVERED_MARK} → `{ui.display_path(extracted)}`",
                f"Algorytm {ui.plugin_label(row['plugin'])} · params `{params}` · atak `{attack}` · "
                f"profil `{row['profile']}`",
            ]
        )


render()
