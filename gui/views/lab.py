"""Zakładka Lab: analiza pojedyncza – jeden obraz × lista algorytmów × ataki w jednym przebiegu.

Odpowiednik CLI: ``run`` (``02_ARCHITECTURE.md`` §4), funkcja silnika ``engine.run()``
(``embed`` → ``attack`` → ``extract`` z oceną). Układ: ``agents/prompts/gui.md`` §7.5; obraz,
ładunek, lista algorytmów i lista ataków (z zakresami parametrów) należą do konfiguracji wspólnej
z Embedding, Attack i Analysis (W23, §6).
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

VIEW_KEY: str = "lab"
PREVIEW_IMAGE_KEY: str = "lab-preview-image"


def render() -> None:
    """Konfiguracja analizy (góra) | macierz wizualna etapów (środek) | tabela metryk (dół)."""
    ui.page_header(
        "Lab – Analiza pojedyncza",
        "Analiza pojedyncza wykonuje w jednym przebiegu embed → attack → extract z oceną dla jednego obrazu, "
        "algorytmów dodanych do analizy i listy ataków; nowa analiza przenosi bieżącą sesję do workspace/previous/.",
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
    """Wiersz wyboru w 4 kolumnach, pod nim siatka kafelków ataków i kafelków wpisów oraz „Uruchom analizę”."""
    plugins = engine.discover_plugins()
    with ui.tile(ui.TILE_INPUT, "lab-configuration"):
        st.subheader("Konfiguracja analizy pojedynczej")
        image_column, payload_column, plugin_column, attack_column = st.columns(4)
        with image_column:
            st.markdown("**Obraz nośny**")
            image = ui.image_source_step(VIEW_KEY, (ui.SOURCE_KIND_IMAGE,))
            if image is not None:
                _render_source_preview(image)
        with payload_column:
            st.markdown("**Profil i ładunek**")
            ui.payload_step(VIEW_KEY)
        with plugin_column:
            st.markdown("**Algorytmy**")
            plugin_choice = ui.plugin_steps(plugins)
        attack_grid = st.container()
        with attack_column:
            st.markdown("**Ataki i kaskady**")
            preview = ui.PreviewSource(image, ui.ROLE_ORIGINAL) if image is not None else None
            attack_choice = ui.attack_steps(preview, grid=attack_grid)
            st.caption(ui.NONE_VARIANT_NOTE)
        ui.plugin_queue_tiles(plugin_choice.entries, plugins, ui.CONFIG_PREFIX, plugin_choice.range_target)
        config = ui.shared_configuration(plugins)
        distinct = ui.queue_distinct(config.plugins)
        ready = ui.action_ready(_missing_choices(plugin_choice, attack_choice))
        clicked = st.button("Uruchom analizę", type="primary", width="stretch", disabled=not (ready and distinct))
    if clicked and config.image is not None:
        _run_analysis(config)


def _missing_choices(plugin_choice: ui.PluginChoice, attack_choice: ui.AttackChoice) -> list[str]:
    missing = [] if plugin_choice.entries else ["algorytmu („Dodaj do analizy”)"]
    return missing + ui.range_missing(plugin_choice, attack_choice)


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


def _run_analysis(config: ui.SharedConfiguration) -> None:
    with ui.input_errors(), st.spinner("Potok embed → attack → extract…"):
        report = engine.run(
            config.image,
            config.plugins,
            config.attacks,
            profile=config.payload.profile,
            payload_mode=config.payload.mode,
            logo=config.logo,
            seed=config.payload.seed,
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
