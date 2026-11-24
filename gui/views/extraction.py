"""Zakładka Extraction: etap extract z oceną – znak odzyskany i results.csv bieżącej sesji.

Odpowiedniki CLI: ``extract``, ``extract --file`` i ``report --pdf`` (``02_ARCHITECTURE.md`` §4), funkcje
``engine.extract()``, ``engine.extract_file()`` i ``report_mgr.export_pdf()``. Układ: ``agents/prompts/gui.md`` §7.4.
Plik własny jest przetwarzany jako funkcja bez zmiany sesji; ostatni wynik funkcji pozostaje w stanie widoku.
"""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from core import engine, metrics, storage_mgr
from gui import views as ui

PANEL_KEY: str = "extraction-panel"
SOURCE_KEY: str = "extraction-source"
OWN_IMAGE_IMPORT_KEY: str = "extraction-own-import"
OWN_IMAGE_KEY: str = "extraction-own-image"
OWN_PLUGIN_KEY: str = "extraction-own-plugin"
OWN_PROFILE_KEY: str = "extraction-own-profile"
OWN_COVER_IMPORT_KEY: str = "extraction-own-cover-import"
OWN_COVER_KEY: str = "extraction-own-cover"
OWN_LOGO_IMPORT_KEY: str = "extraction-own-logo-import"
OWN_LOGO_KEY: str = "extraction-own-logo"
OWN_OUTPUT_KEY: str = "extraction-own-output"
OWN_RESULT_KEY: str = "extraction-own-result"
FILTER_PLUGINS_KEY: str = "extraction-filter-plugins"
FILTER_ATTACKS_KEY: str = "extraction-filter-attacks"
FILTER_IMAGE_KEY: str = "extraction-filter-image"
NO_LOGO_LABEL: str = "(brak – bez BER i NCC)"
ANALYSIS_PAGE: str = "views/analysis.py"
SESSION_QUERY: str = "session"
PDF_NAME: str = f"raport_{storage_mgr.CURRENT_DIR_NAME}.pdf"
MAX_RESULT_TILES: int = 30
ROW_COLUMNS: int = 3


@dataclass(frozen=True)
class OwnFileRequest:
    """Argumenty ``engine.extract_file()`` z kroków panelu i formularza."""

    source: Path
    plugin: ui.PluginRequest
    profile: str
    cover: Path | None
    logo: Path | None
    output: Path


@dataclass(frozen=True)
class OwnFileResult:
    """Wynik ``engine.extract_file()`` z plikami wejściowymi (stan widoku między przebiegami skryptu)."""

    extraction: engine.FileExtraction
    source: Path
    logo: Path | None


def render() -> None:
    """Nagłówek z przyciskami, panel sterowania (źródło, akcja) i wyniki sesji albo wynik funkcji na pliku własnym."""
    actions = ui.page_header(
        "Extraction – Studio ekstrakcji i weryfikacji",
        "Etap extract odczytuje znak z obrazów ze znakiem i po ataku, a ocena porównuje go ze znakiem wzorcowym "
        "(BER, NCC, passed).",
    )
    _apply_image_query()
    notices = st.container()
    has_results = storage_mgr.results_path(storage_mgr.current_dir()).is_file()
    with ui.panel("Sterowanie ekstrakcją", PANEL_KEY, expanded=not has_results):
        own_file = ui.source_control(SOURCE_KEY) == ui.SOURCE_OWN_FILE
        own_request = _render_own_file_controls() if own_file else None
        extract_session = False if own_file else _render_session_controls()

    if own_file:
        if own_request is not None:
            _run_own_file_extraction(own_request)
        _render_own_file_result()
    else:
        if extract_session:
            _run_session_extraction()
        _render_session_results()

    # Przyciski nagłówka powstają po akcji, więc ich stan odpowiada results.csv po ekstrakcji.
    results_ready = storage_mgr.results_path(storage_mgr.current_dir()).is_file()
    with actions:
        analysis_clicked = st.button("Analiza statystyczna", type="secondary", disabled=not results_ready)
        export_clicked = st.button("Eksport PDF", type="secondary", disabled=not results_ready)
    if analysis_clicked:
        st.switch_page(ANALYSIS_PAGE, query_params={SESSION_QUERY: storage_mgr.CURRENT_DIR_NAME})
    if export_clicked:
        with notices:
            ui.export_pdf_report(storage_mgr.current_dir(), PDF_NAME)


def _apply_image_query() -> None:
    """Obraz z przejścia ``Embedding`` z pominięciem ataków ustawia filtr wyników jednorazowo.

    Parametr jest usuwany z adresu, więc późniejsza zmiana filtru nie jest nadpisywana przy kolejnym przebiegu.
    """
    image_name = st.query_params.get(ui.IMAGE_QUERY)
    if image_name is None:
        return
    del st.query_params[ui.IMAGE_QUERY]
    st.session_state[FILTER_IMAGE_KEY] = image_name


def _render_session_controls() -> bool:
    manifest = ui.current_manifest()
    if manifest is None:
        st.info("Brak aktywnej sesji – zacznij od zakładki Embedding.")
        return False
    embedded = len(storage_mgr.list_stage_images(storage_mgr.EMBEDDED_STAGE))
    attacked = len(storage_mgr.list_stage_images(storage_mgr.ATTACKED_STAGE))
    with ui.tile(ui.TILE_INPUT, "extraction-session-input"):
        st.markdown("**Bieżąca sesja**")
        ui.badge_row(
            [
                (f"profil {manifest['profile']}", "gray"),
                (ui.format_payload(manifest["payload"]), "gray"),
                (f"{embedded} obrazów ze znakiem", "gray"),
                (f"{attacked} obrazów po ataku", "gray"),
            ]
        )
        st.caption("Wtyczki z params i profil pochodzą z manifestu sesji; wtyczki nieślepe otrzymują obraz oryginalny.")
        with st.form("extraction-form", border=False):
            ready = ui.action_ready([] if embedded else ["obrazów ze znakiem w bieżącej sesji (zakładka Embedding)"])
            submitted = st.form_submit_button(
                "Wyodrębnij i oceń",
                type="primary",
                width="stretch",
                disabled=not ready,
                on_click=ui.collapse_panel,
                args=(PANEL_KEY,),
            )
    return submitted


def _run_session_extraction() -> None:
    with ui.input_errors(), ui.progress_bar() as on_progress:
        report = engine.extract(on_progress=on_progress)
        rows = 0 if report.results is None else len(report.results)
        st.success(f"Etap extract zakończony: {len(report.outputs)} znaków odzyskanych, {rows} wierszy wyników.")
        ui.stage_errors(report.errors)


def _render_session_results() -> None:
    st.subheader("Wyniki ekstrakcji")
    manifest = ui.current_manifest()
    results = ui.session_results(storage_mgr.current_dir())
    if manifest is None:
        st.info("Brak aktywnej sesji – zacznij od zakładki Embedding.")
        return
    if results is None or results.empty:
        st.info(
            "Brak wyników oceny – kliknij „Wyodrębnij i oceń” w panelu sterowania; obrazy ze znakiem tworzy "
            "zakładka Embedding, a obrazy po ataku – zakładka Attack."
        )
        return
    ui.session_caption(manifest)
    rows = _filtered_rows(manifest, results)
    if not rows:
        st.info("Nie wybrano żadnej kombinacji: filtr wtyczek i ataków jest pusty albo nic go nie spełnia.")
    with ui.input_errors():
        for row in rows[:MAX_RESULT_TILES]:
            _render_result_tile(manifest, row)
    if len(rows) > MAX_RESULT_TILES:
        st.caption(f"Wyświetlono {MAX_RESULT_TILES} z {len(rows)} kombinacji – zawęź filtr wtyczek i ataków.")
    with st.expander("Tabela wyników (results.csv)"):
        ui.results_table(results)


def _filtered_rows(manifest: Mapping[str, Any], results: pd.DataFrame) -> list[dict[str, Any]]:
    plugins = list(dict.fromkeys(results["plugin"]))
    attacks = list(dict.fromkeys(results["attack"]))
    with ui.tile(ui.TILE_NEUTRAL, "extraction-filter"):
        plugin_column, attack_column, image_column = st.columns(3)
        with plugin_column:
            chosen_plugins = st.multiselect(
                "Algorytmy",
                plugins,
                default=plugins,
                format_func=ui.plugin_label,
                key=_options_key(FILTER_PLUGINS_KEY, plugins),
            )
        with attack_column:
            chosen_attacks = st.multiselect("Ataki", attacks, default=attacks, key=_options_key(FILTER_ATTACKS_KEY, attacks))
        with image_column:
            image_name = ui.preview_image_name(manifest, key=FILTER_IMAGE_KEY, label="Obraz")
    mask = results["plugin"].isin(chosen_plugins) & results["attack"].isin(chosen_attacks)
    if len(ui.manifest_image_names(manifest)) > 1:
        mask &= results["image"] == image_name
    return results[mask].to_dict(orient="records")


def _options_key(prefix: str, options: Sequence[str]) -> str:
    """Klucz filtra zależny od listy opcji: nowa lista (inna sesja) zaczyna od wszystkich pozycji."""
    return f"{prefix}-{storage_mgr.params_hash(list(options))}"


def _render_result_tile(manifest: Mapping[str, Any], row: Mapping[str, Any]) -> None:
    verified = ui.row_attacked_file(row)
    extracted = ui.extracted_file(row)
    verified_role = ui.ROLE_EMBEDDED if row["attack"] == metrics.NO_ATTACK else ui.ROLE_ATTACKED
    mark, mark_source = ui.reference_mark(manifest, row["image"])
    recovered = ui.session_logo(extracted) if extracted.is_file() else None
    plugin_params = json.loads(row["params"])
    params = ui.format_plugin_params(row["plugin"], plugin_params)
    attack = ui.attack_label(row)
    passed = ui.yes_no(row[ui.PASSED_COLUMN])
    identifier = f"extraction-{extracted.stem}"
    with ui.tile(ui.TILE_NEUTRAL, identifier):
        ui.badge_row([*ui.plugin_badges(row["plugin"], plugin_params), ui.attack_chip(ui.row_cascade(row))])
        ui.image_row(
            [
                ui.ImageCell(ui.TILE_INPUT, verified_role, verified),
                ui.ImageCell(ui.TILE_RESULT, ui.ROLE_RECOVERED_MARK, recovered, ui.display_path(extracted)),
                ui.ImageCell(ui.TILE_REFERENCE, ui.ROLE_REFERENCE_MARK, mark, mark_source),
            ],
            key=identifier,
        )
        ui.badge_row(
            [
                (f"BER {ui.format_metric('ber', row['ber'])}", "gray"),
                (f"NCC {ui.format_metric('ncc', row['ncc'])}", "gray"),
                (f"passed: {passed}", "green" if passed == ui.YES else "red"),
            ]
        )
        ui.details(
            [
                f"{verified_role} → `{ui.display_path(verified)}`",
                f"{ui.ROLE_RECOVERED_MARK} → `{ui.display_path(extracted)}`",
                f"{ui.ROLE_REFERENCE_MARK} → `{mark_source}`",
                f"Algorytm {ui.plugin_label(row['plugin'])} · params `{params}` · profil `{row['profile']}`",
                f"Atak `{attack}` · obraz źródłowy `{row['image']}`",
            ]
        )


def _render_own_file_controls() -> OwnFileRequest | None:
    plugins = engine.discover_plugins()
    if not plugins:
        st.info("Nie wykryto żadnej wtyczki; szczegóły w workspace/logs/app_errors.jsonl.")
        return None
    image_column, plugin_column, output_column = st.columns(3)
    with image_column, ui.tile(ui.TILE_INPUT, "extraction-own-image", fill_row=True):
        source = _render_own_image_step()
    with plugin_column, ui.tile(ui.TILE_INPUT, "extraction-own-plugin", fill_row=True):
        info, profile, cover = _render_own_plugin_step(plugins)
    with output_column, ui.tile(ui.TILE_INPUT, "extraction-own-output", fill_row=True):
        logo, output = _render_own_output_step(profile)

    with st.form("extraction-own-form", border=False):
        _, params_column, _ = st.columns(3)
        with params_column, ui.tile(ui.TILE_INPUT, "extraction-own-params"):
            st.markdown(f"**{ui.plugin_title(info)}**")
            if not info.config["params"]:
                st.caption("Wtyczka nie ma hiperparametrów.")
            params = ui.plugin_params_controls(info, f"extraction-own-{info.key}")
        ready = ui.action_ready(_own_file_missing(source, info, cover, output))
        submitted = st.form_submit_button(
            "Odczytaj znak",
            type="primary",
            width="stretch",
            disabled=not ready,
            on_click=ui.collapse_panel,
            args=(PANEL_KEY,),
        )
    if not submitted or source is None or output is None:
        return None
    return OwnFileRequest(source, (info.key, params), profile, cover, logo, output)


def _own_file_missing(
    source: Path | None, info: engine.PluginInfo, cover: Path | None, output: Path | None
) -> list[str]:
    missing = [] if source is not None else ["obrazu ze znakiem (krok 1)"]
    if not info.is_blind and cover is None:
        missing.append("obrazu oryginalnego dla wtyczki nieślepej (krok 2)")
    if output is None:
        missing.append("folderu zapisu znaku odzyskanego (krok 3)")
    return missing


def _render_own_image_step() -> Path | None:
    st.markdown("**1. Obraz ze znakiem**")
    imported = ui.image_import_control(OWN_IMAGE_IMPORT_KEY)
    if imported:
        st.session_state[OWN_IMAGE_KEY] = ui.display_path(imported[0])
    uploads = {ui.display_path(path): path for path in ui.image_files(ui.UPLOADS_DIR)}
    source = ui.choice_control("Obraz własny (wczytane pliki)", uploads, OWN_IMAGE_KEY)
    if source is None:
        st.caption("Wczytaj obraz ze znakiem przyciskiem „Wczytaj z dysku…”.")
        return None
    with ui.input_errors():
        st.image(ui.source_image(source), width="stretch")
        st.caption(ui.ROLE_OWN_IMAGE, help=ui.display_path(source))
        ui.details([f"{ui.ROLE_OWN_IMAGE} → `{ui.display_path(source)}`"])
    return source


def _render_own_plugin_step(plugins: Mapping[str, engine.PluginInfo]) -> tuple[engine.PluginInfo, str, Path | None]:
    st.markdown("**2. Algorytm i profil**")
    info = plugins[st.selectbox("Algorytm", list(plugins), format_func=ui.plugin_label, key=OWN_PLUGIN_KEY)]
    profile = ui.profile_control(OWN_PROFILE_KEY)
    ui.badge_row([ui.plugin_chip(info.key), (f"ekstrakcja {ui.extraction_kind(info)}", "gray")])
    if info.is_blind:
        return info, profile, None
    st.caption("Wtyczka nieślepa: odczyt wymaga obrazu oryginalnego.")
    imported = ui.image_import_control(OWN_COVER_IMPORT_KEY, label="Wczytaj obraz oryginalny…")
    if imported:
        st.session_state[OWN_COVER_KEY] = ui.display_path(imported[0])
    cover = ui.choice_control("Obraz oryginalny", ui.cover_source_choices(include_folders=False), OWN_COVER_KEY)
    if cover is not None:
        with ui.input_errors():
            st.image(ui.source_image(cover), width="stretch")
            st.caption(ui.ROLE_ORIGINAL, help=ui.display_path(cover))
            ui.details([f"{ui.ROLE_ORIGINAL} → `{ui.display_path(cover)}`"])
    return info, profile, cover


def _render_own_output_step(profile: str) -> tuple[Path | None, Path | None]:
    st.markdown("**3. Znak wzorcowy i zapis**")
    imported = ui.image_import_control(OWN_LOGO_IMPORT_KEY, logo=True, label="Wczytaj logo…")
    if imported:
        st.session_state[OWN_LOGO_KEY] = ui.display_path(imported[0])
    logos: dict[str, Path | None] = {NO_LOGO_LABEL: None}
    logos.update({ui.display_path(path): path for path in ui.logo_files()})
    logo = ui.choice_control(
        "Logo wzorcowe (opcjonalne)", logos, OWN_LOGO_KEY, help_text="Bez logo wzorcowego BER i NCC pozostają puste."
    )
    if logo is not None:
        with ui.input_errors():
            st.image(ui.payload_logo(logo, profile), width="stretch")
            st.caption(ui.ROLE_REFERENCE_MARK, help=ui.display_path(logo))
    output = ui.folder_choice_control(OWN_OUTPUT_KEY, "Folder zapisu znaku odzyskanego")
    st.text_input("Folder zapisu znaku odzyskanego", value=str(output) if output else "", disabled=True)
    ui.details(
        [
            f"{ui.ROLE_REFERENCE_MARK} → `{ui.display_path(logo) if logo else 'brak'}`",
            f"Folder zapisu → `{output if output else 'nie wskazano'}`",
        ]
    )
    return logo, output


def _run_own_file_extraction(request: OwnFileRequest) -> None:
    with ui.input_errors(), st.spinner("Odczyt znaku"):
        extraction = engine.extract_file(
            request.source, request.plugin, request.profile, request.logo, request.cover, request.output
        )
        st.session_state[OWN_RESULT_KEY] = OwnFileResult(extraction, request.source, request.logo)
        st.success(f"Odczytano znak z pliku własnego: `{extraction.output}`")


def _render_own_file_result() -> None:
    st.subheader("Wynik odczytu z pliku własnego")
    result = st.session_state.get(OWN_RESULT_KEY)
    if result is None:
        st.info(
            "Brak wyniku – wybierz obraz, algorytm i folder zapisu w panelu sterowania zakładki Extraction "
            "i kliknij „Odczytaj znak”."
        )
        return
    extraction = result.extraction
    saved = ui.display_path(extraction.output) if extraction.output else ui.ROLE_RECOVERED_MARK
    cells = [
        ui.ImageCell(ui.TILE_INPUT, ui.ROLE_OWN_IMAGE, result.source),
        ui.ImageCell(ui.TILE_RESULT, ui.ROLE_RECOVERED_MARK, ui.enlarge_logo(extraction.logo), saved),
    ]
    with ui.input_errors():
        if result.logo is not None:
            reference = ui.payload_logo(result.logo, extraction.profile)
            cells.append(ui.ImageCell(ui.TILE_REFERENCE, ui.ROLE_REFERENCE_MARK, reference, ui.display_path(result.logo)))
        params = ui.format_plugin_params(extraction.plugin, extraction.params)
        with ui.tile(ui.TILE_NEUTRAL, "extraction-own-result"):
            ui.badge_row(
                [*ui.plugin_badges(extraction.plugin, extraction.params), (f"profil {extraction.profile}", "gray")]
            )
            ui.image_row(cells, key="extraction-own-result", columns=ROW_COLUMNS)
            if extraction.ber is None:
                st.caption("BER i NCC wymagają logo wzorcowego.")
            else:
                ui.badge_row(
                    [
                        (f"BER {ui.format_metric('ber', extraction.ber)}", "gray"),
                        (f"NCC {ui.format_metric('ncc', extraction.ncc)}", "gray"),
                    ]
                )
            ui.details(
                [
                    f"{ui.ROLE_OWN_IMAGE} → `{ui.display_path(result.source)}`",
                    f"{ui.ROLE_RECOVERED_MARK} → `{saved}`",
                    f"{ui.ROLE_REFERENCE_MARK} → `{ui.display_path(result.logo) if result.logo else 'brak'}`",
                    f"Algorytm {ui.plugin_label(extraction.plugin)} · params `{params}` · "
                    f"profil `{extraction.profile}` · pojemność [bit] `{ui.format_value(extraction.capacity_bits)}`",
                ]
            )
    if extraction.output is not None:
        st.caption(f"Zapisany znak odzyskany: `{ui.display_path(extraction.output)}`")


render()
