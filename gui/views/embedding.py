"""Zakładka Embedding: etap embed – nowa analiza, nośniki w 0_cover/ i obrazy ze znakiem w 1_embedded/.

Odpowiedniki CLI: ``embed`` i ``import`` (``02_ARCHITECTURE.md`` §4), funkcja silnika ``engine.embed()``.
Układ: ``agents/prompts/gui.md`` §7.2. Kilka algorytmów to niezależne gałęzie tego samego nośnika
(``02_ARCHITECTURE.md`` §2), więc porównanie ma jeden kafelek na gałąź.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import streamlit as st

from core import engine, payload_mgr, storage_mgr
from gui import views as ui

PANEL_KEY: str = "embedding-panel"
COVER_IMPORT_KEY: str = "embedding-import"
COVER_KEY: str = "embedding-cover"
PROFILE_KEY: str = "embedding-profile"
PAYLOAD_MODE_KEY: str = "embedding-payload"
LOGO_IMPORT_KEY: str = "embedding-logo-import"
LOGO_KEY: str = "embedding-logo"
PLUGINS_KEY: str = "embedding-plugins"
SEED_KEY: str = "embedding-seed"
COMPARISON_IMAGE_KEY: str = "embedding-comparison-image"
DISTORTION_PAGE: str = "views/distortion.py"
EXTRACTION_PAGE: str = "views/extraction.py"


@dataclass(frozen=True)
class EmbeddingRequest:
    """Argumenty ``engine.embed()`` z kroków konfiguracji i formularza."""

    source: Path
    plugins: list[ui.PluginRequest]
    profile: str
    payload_mode: str
    logo: Path | None
    seed: int


def render() -> None:
    """Nagłówek, panel konfiguracji (wiersz trzech kroków i formularz), wynik etapu i porównanie gałęzi."""
    ui.page_header(
        "Embedding – Studio osadzania znaku wodnego",
        "Etap embed rozpoczyna nową analizę: bieżąca sesja przechodzi do previous/, a każdy wybrany algorytm "
        "osadza znak w tym samym nośniku 512x512 jako osobna gałąź.",
    )
    with ui.panel("Konfiguracja osadzania", PANEL_KEY, expanded=not _has_branches()):
        request = _render_configuration()
    if request is not None:
        _run_embedding(request)
    _render_comparison()


def _has_branches() -> bool:
    return ui.current_manifest() is not None and bool(storage_mgr.list_stage_images(storage_mgr.EMBEDDED_STAGE))


def _render_configuration() -> EmbeddingRequest | None:
    plugins = engine.discover_plugins()
    cover_column, payload_column, plugins_column = st.columns(3)
    with cover_column, ui.tile(ui.TILE_INPUT, "embedding-step-cover", fill_row=True):
        source = _render_cover_step()
    with payload_column, ui.tile(ui.TILE_INPUT, "embedding-step-payload", fill_row=True):
        profile, payload_mode, logo = _render_payload_step()
    with plugins_column, ui.tile(ui.TILE_INPUT, "embedding-step-plugins", fill_row=True):
        selected = _render_plugins_step(plugins)

    with st.form("embedding-form", border=False):
        _, seed_column, params_column = st.columns(3)
        with seed_column:
            seed = _render_seed(payload_mode)
        with params_column, ui.tile(ui.TILE_INPUT, "embedding-params"):
            requests = ui.plugin_queue_controls(selected, plugins, "embedding")
        ready = ui.action_ready([] if selected else ["algorytmu (krok 3. Algorytmy)"])
        submitted = st.form_submit_button(
            "Uruchom osadzanie",
            type="primary",
            width="stretch",
            disabled=not ready,
            on_click=ui.collapse_panel,
            args=(PANEL_KEY,),
        )
    if not submitted:
        return None
    return EmbeddingRequest(source, requests, profile, payload_mode, logo, seed)


def _render_cover_step() -> Path:
    st.markdown("**1. Obraz nośny**")
    imported = ui.image_import_control(COVER_IMPORT_KEY)
    if imported:
        st.session_state[COVER_KEY] = ui.display_path(imported[0])
    source = ui.choice_control(
        "Obraz lub folder",
        ui.cover_source_choices(),
        COVER_KEY,
        help_text="Folder (zakończony /) daje analizę wieloobrazową; obrazy dużych zbiorów są dostępne wyłącznie jako folder.",
    )
    _render_cover_preview(source)
    return source


def _render_cover_preview(source: Path) -> None:
    images = ui.image_files(source) if source.is_dir() else [source]
    if source.is_dir():
        st.caption(f"Folder: `{len(images)}` obrazów; podgląd pierwszego.")
    if not images:
        return
    with ui.input_errors():
        st.image(ui.source_image(images[0]), width="stretch")
        st.caption(ui.ROLE_ORIGINAL, help=ui.display_path(images[0]))
        ui.details(
            [
                f"{ui.ROLE_ORIGINAL} → `{ui.display_path(images[0])}`",
                f"Reguła 512x512: `{ui.cover_description(images[0])}`",
            ]
        )


def _render_payload_step() -> tuple[str, str, Path | None]:
    st.markdown("**2. Ładunek**")
    profile = ui.profile_control(PROFILE_KEY)
    payload_mode = st.radio("Tryb ładunku", ui.PAYLOAD_MODES, horizontal=True, key=PAYLOAD_MODE_KEY)
    if payload_mode == engine.PAYLOAD_RANDOM:
        st.caption("Bity losowe zależą od ziarna (pole pod krokami) i nazwy obrazu nośnego.")
        return profile, payload_mode, None
    imported = ui.image_import_control(LOGO_IMPORT_KEY, logo=True, label="Wczytaj logo…")
    if imported:
        st.session_state[LOGO_KEY] = ui.display_path(imported[0])
    logo = ui.choice_control("Plik logo", {ui.display_path(path): path for path in ui.logo_files()}, LOGO_KEY)
    side = payload_mgr.PROFILES[profile].side
    with ui.input_errors():
        st.image(ui.payload_logo(logo, profile), width="stretch")
        st.caption(ui.ROLE_REFERENCE_MARK, help=ui.display_path(logo))
        ui.details(
            [
                f"{ui.ROLE_REFERENCE_MARK} → `{ui.display_path(logo)}`",
                f"Ładunek profilu {profile}: logo `{side}x{side}` px po binaryzacji Otsu",
            ]
        )
    return profile, payload_mode, logo


def _render_plugins_step(plugins: Mapping[str, engine.PluginInfo]) -> list[str]:
    st.markdown("**3. Algorytmy**")
    if not plugins:
        st.info("Nie wykryto żadnej wtyczki; szczegóły w workspace/logs/app_errors.jsonl.")
        return []
    selected = st.multiselect(
        "Algorytmy (gałęzie)",
        list(plugins),
        key=PLUGINS_KEY,
        help="Każdy algorytm osadza znak w tym samym nośniku, nigdy w wyniku poprzedniego algorytmu.",
    )
    for key in selected:
        info = plugins[key]
        st.caption(
            f"`{key}` · {info.config['name']} · pojemność `{info.max_capacity_bits}` bit · "
            f"ślepa `{ui.yes_no(info.is_blind)}`"
        )
    return selected


def _render_seed(payload_mode: str) -> int:
    if payload_mode != engine.PAYLOAD_RANDOM:
        return payload_mgr.DEFAULT_RANDOM_SEED
    with ui.tile(ui.TILE_INPUT, "embedding-seed"):
        seed = st.number_input(
            "Ziarno ładunku random (seed)", min_value=0, value=payload_mgr.DEFAULT_RANDOM_SEED, step=1, key=SEED_KEY
        )
    return int(seed)


def _run_embedding(request: EmbeddingRequest) -> None:
    with ui.input_errors(), ui.progress_bar() as on_progress:
        report = engine.embed(
            request.source,
            request.plugins,
            profile=request.profile,
            payload_mode=request.payload_mode,
            logo=request.logo,
            seed=request.seed,
            on_progress=on_progress,
        )
        st.success(f"Etap embed zakończony: {len(report.outputs)} obrazów ze znakiem.")
        ui.stage_errors(report.errors)


def _render_comparison() -> None:
    st.subheader("Porównanie gałęzi")
    manifest = ui.current_manifest()
    if manifest is None or not storage_mgr.list_stage_images(storage_mgr.EMBEDDED_STAGE):
        st.info(
            "Brak obrazów ze znakiem w bieżącej sesji – ustaw kroki konfiguracji w zakładce Embedding "
            "i kliknij „Uruchom osadzanie”."
        )
        return
    ui.session_caption(manifest)
    image_name = ui.preview_image_name(manifest, key=COMPARISON_IMAGE_KEY, label="Obraz do porównania")
    cover = ui.cover_file(image_name)
    with ui.input_errors():
        for plugin_key, params in ui.manifest_plugins(manifest):
            _render_branch(manifest, image_name, cover, plugin_key, params)
    st.page_link(DISTORTION_PAGE, label="Przejdź do zakładki Distortion")
    st.page_link(
        EXTRACTION_PAGE,
        label="Pomiń ataki – przejdź do zakładki Extraction",
        query_params={ui.IMAGE_QUERY: image_name},
        help=f"Ekstrakcja bez ataków (wariant none) z obrazów ze znakiem; wyniki zawężone do obrazu `{image_name}`.",
    )


def _render_branch(
    manifest: Mapping[str, Any], image_name: str, cover: Path, plugin_key: str, params: Mapping[str, Any]
) -> None:
    embedded = ui.embedded_file(image_name, plugin_key, params)
    identifier = f"embedding-branch-{embedded.stem}"
    with ui.tile(ui.TILE_NEUTRAL, identifier):
        st.markdown(f"**Gałąź `{plugin_key}`**")
        ui.image_row(
            [
                ui.ImageCell(ui.TILE_INPUT, ui.ROLE_ORIGINAL, cover),
                ui.ImageCell(ui.TILE_RESULT, ui.ROLE_EMBEDDED, embedded),
                ui.difference_cell(cover, embedded, ui.ROLE_EMBEDDING_MAP),
            ],
            key=identifier,
        )
        ui.badge_row([(plugin_key, "blue"), (ui.format_params(params), "gray"), *_quality_badges(cover, embedded)])
        ui.details(
            [
                f"Obraz źródłowy analizy → `{_source_path(manifest, image_name)}`",
                f"{ui.ROLE_ORIGINAL} → `{ui.display_path(cover)}`",
                f"{ui.ROLE_EMBEDDED} → `{ui.display_path(embedded)}`",
                f"{ui.ROLE_EMBEDDING_MAP}: `metrics.difference_map` pary powyżej",
                f"Wtyczka `{plugin_key}` · params `{ui.format_params(params)}` · profil `{manifest['profile']}` · "
                f"ładunek `{ui.format_payload(manifest['payload'])}`",
            ]
        )


def _quality_badges(cover: Path, embedded: Path) -> list[ui.Badge]:
    quality = ui.embedding_quality(cover, embedded)
    if quality is None:
        return []
    psnr, ssim = quality
    return [(f"PSNR {ui.format_metric('psnr', psnr)} dB", "gray"), (f"SSIM {ui.format_metric('ssim', ssim)}", "gray")]


def _source_path(manifest: Mapping[str, Any], image_name: str) -> str:
    return next((str(image) for image in manifest["images"] if Path(image).name == image_name), image_name)


render()
