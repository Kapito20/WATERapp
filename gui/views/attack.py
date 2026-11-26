"""Zakładka Atak: etap attack – obrazy ze znakiem × lista ataków i kaskad → 2_attacked/.

Odpowiedniki CLI: ``attack`` i ``attack --file … --output`` (``02_ARCHITECTURE.md`` §4), funkcje silnika
``engine.attack()`` i ``engine.attack_file()``. Zamknięta lista ataków – 8 klasycznych i rodzina DL
(``attack_mgr.dl_attack_names()``, dostępna przez „Dodaj atak”): ``01_PROJECT_ASSUMPTIONS.md`` §4.3.
Układ: ``agents/prompts/gui.md`` §7.3; lista kaskad z zakresem parametru i edytor kroku ataku to wspólny
komponent (§6), a lista należy do konfiguracji wspólnej z Osadzanie, Lab i Analiza (W23), więc kontrolki
leżą poza ``st.form``, a silnik uruchamia wyłącznie przycisk akcji ``st.button`` (``gui.md`` §3).
Plik własny jest przetwarzany jako funkcja bez zmiany sesji; ostatni wynik funkcji pozostaje w stanie widoku.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import streamlit as st

from core import engine, storage_mgr
from gui import views as ui

PANEL_KEY: str = "attack-panel"
SOURCE_KEY: str = "attack-source"
PREVIEW_SOURCE_KEY: str = "attack-preview-source"
RESULT_SOURCE_KEY: str = "attack-result-source"
OWN_IMPORT_KEY: str = "attack-own-import"
OWN_IMAGE_KEY: str = "attack-own-image"
OWN_OUTPUT_KEY: str = "attack-own-output"
OWN_RESULT_KEY: str = "attack-own-result"
EXTRACTION_PAGE: str = "views/extraction.py"
MIN_ROW_COLUMNS: int = 3


@dataclass(frozen=True)
class EmbeddedBranch:
    """Obraz ze znakiem bieżącej sesji z gałęzią wtyczki (klucz i ``params``)."""

    path: Path
    image_name: str
    plugin: str
    params: Mapping[str, Any]

    @property
    def badges(self) -> list[ui.Badge]:
        """Chipy algorytmu i jego parametrów z opisami w dymku (``gui.md`` §4)."""
        return ui.plugin_badges(self.plugin, self.params)


@dataclass(frozen=True)
class OwnFileRequest:
    """Argumenty ``engine.attack_file()`` z kroków kreatora."""

    source: Path
    cascades: list[ui.AttackCascade]
    output: Path


@dataclass(frozen=True)
class OwnFileResult:
    """Wynik ``engine.attack_file()``: plik źródłowy, folder zapisu i kaskady z kompletem parametrów."""

    source: Path
    output: Path
    cascades: list[ui.AttackCascade]


def render() -> None:
    """Nagłówek, kreator ataków (panel zwijany: źródło, lista kaskad, akcja) i kafelki łańcuchów ataku."""
    ui.page_header(
        "Studio ataków",
        "Etap attack poddaje każdy obraz ze znakiem każdemu atakowi lub kaskadzie z listy i zapisuje obrazy po ataku "
        "w 2_attacked/.",
    )
    has_results = bool(storage_mgr.list_stage_images(storage_mgr.ATTACKED_STAGE))
    with ui.panel("Kreator ataków", PANEL_KEY, expanded=not has_results):
        own_file = ui.source_control(SOURCE_KEY) == ui.SOURCE_OWN_FILE
        own_request = _render_own_file_builder() if own_file else None
        session_cascades = None if own_file else _render_session_builder()

    if own_file:
        if own_request is not None:
            _run_own_file_attack(own_request)
        _render_own_file_result()
        return
    if session_cascades is not None:
        _run_session_attack(session_cascades)
    if _render_session_results():
        ui.stage_links([ui.StageLink(EXTRACTION_PAGE, "Przejdź do zakładki Ekstrakcja")])


def _render_session_builder() -> list[ui.AttackCascade] | None:
    """Krok 1: obraz do podglądu w edytorze; krok 2: lista ataków; przycisk „Wykonaj ataki”.

    Kafelki listy kaskad leżą w siatce pod wierszem kroków (``gui.md`` §7.3), nie w kolumnie kroku 2.

    Returns:
        Lista kaskad po kliknięciu przycisku akcji, inaczej ``None``.
    """
    manifest = ui.current_manifest()
    branches = _embedded_branches(manifest) if manifest is not None else {}
    source_column, attacks_column = st.columns([1, 2])
    attack_grid = st.container()
    with source_column, ui.tile(ui.TILE_INPUT, "attack-session-source", fill_row=True):
        st.markdown("**1. Obraz do podglądu**")
        branch = _preview_branch_control(branches)
    with attacks_column, ui.tile(ui.TILE_INPUT, "attack-session-attacks", fill_row=True):
        st.markdown("**2. Lista ataków i kaskad**")
        preview = ui.PreviewSource(branch.path, ui.ROLE_EMBEDDED) if branch is not None else None
        choice = ui.attack_steps(preview, grid=attack_grid)

    cascades = ui.shared_configuration(engine.discover_plugins()).attacks
    missing = [] if cascades else ["ataku ani kaskady (krok 2)"]
    missing.extend(ui.range_missing(None, choice))
    # Brak obrazów ze znakiem zgłasza jeden komunikat stanu pustego w sekcji wyników (gui.md §6).
    clicked = st.button(
        "Wykonaj ataki",
        type="primary",
        width="stretch",
        disabled=not (ui.action_ready(missing) and branches),
        on_click=ui.collapse_panel,
        args=(PANEL_KEY,),
    )
    return cascades if clicked else None


def _preview_branch_control(branches: Mapping[Path, EmbeddedBranch]) -> EmbeddedBranch | None:
    if not branches:
        st.caption("Bieżąca sesja nie ma obrazów ze znakiem.")
        return None
    branch = _branch_control(branches, PREVIEW_SOURCE_KEY, RESULT_SOURCE_KEY)
    st.image(str(branch.path), width="stretch")
    ui.role_caption(ui.ROLE_EMBEDDED, branch.path)
    ui.badge_row(branch.badges)
    st.caption(
        "Podgląd w edytorze kroku dotyczy tego obrazu (ten sam wybór co w wynikach); „Wykonaj ataki” obejmuje "
        "wszystkie obrazy ze znakiem."
    )
    return branch


def _run_session_attack(cascades: list[ui.AttackCascade]) -> None:
    with ui.input_errors(), ui.progress_bar() as on_progress:
        report = engine.attack(cascades, on_progress=on_progress)
        st.success(f"Etap attack zakończony: {len(report.outputs)} obrazów po ataku w {storage_mgr.ATTACKED_STAGE}/.")
        ui.stage_errors(report.errors)


def _render_session_results() -> bool:
    """Kafelek łańcucha ataku dla każdej kaskady sesji na wybranym obrazie ze znakiem (``gui.md`` §7.3)."""
    st.subheader("Łańcuchy ataków")
    manifest = ui.current_manifest()
    branches = _embedded_branches(manifest) if manifest is not None else {}
    if not branches:
        st.info("Brak obrazów ze znakiem – zacznij od zakładki Osadzanie.")
        return False
    cascades = ui.manifest_cascades(manifest)
    if not cascades or not storage_mgr.list_stage_images(storage_mgr.ATTACKED_STAGE):
        st.info("Brak obrazów po ataku – dodaj ataki w kreatorze zakładki Atak i kliknij „Wykonaj ataki”.")
        return False
    ui.session_caption(manifest)
    branch = _branch_control(branches, RESULT_SOURCE_KEY, PREVIEW_SOURCE_KEY)
    columns = _row_columns(cascades)
    with ui.input_errors():
        for cascade in cascades:
            attacked = ui.attacked_file(branch.path, cascade)
            _render_chain_tile(branch.path, ui.ROLE_EMBEDDED, branch.badges, cascade, attacked, columns)
    return True


def _render_own_file_builder() -> OwnFileRequest | None:
    """Krok 1: obraz własny; krok 2: lista ataków; krok 3: folder zapisu; siatka kaskad pod wierszem; „Wykonaj i zapisz”."""
    image_column, attacks_column, output_column = st.columns([1, 2, 1])
    attack_grid = st.container()
    with image_column, ui.tile(ui.TILE_INPUT, "attack-own-image", fill_row=True):
        source = ui.own_image_step(
            "1. Obraz własny", OWN_IMPORT_KEY, OWN_IMAGE_KEY, "Wczytaj obraz przyciskiem „Wczytaj z dysku…”."
        )
    with attacks_column, ui.tile(ui.TILE_INPUT, "attack-own-attacks", fill_row=True):
        st.markdown("**2. Lista ataków i kaskad**")
        preview = ui.PreviewSource(source, ui.ROLE_OWN_IMAGE) if source is not None else None
        choice = ui.attack_steps(preview, grid=attack_grid)
    with output_column, ui.tile(ui.TILE_INPUT, "attack-own-output", fill_row=True):
        output = _render_own_output_step()

    cascades = ui.shared_configuration(engine.discover_plugins()).attacks
    clicked = st.button(
        "Wykonaj i zapisz",
        type="primary",
        width="stretch",
        disabled=not ui.action_ready(_own_file_missing(source, cascades, output) + ui.range_missing(None, choice)),
        on_click=ui.collapse_panel,
        args=(PANEL_KEY,),
    )
    if not clicked or source is None or output is None:
        return None
    return OwnFileRequest(source, cascades, output)


def _own_file_missing(source: Path | None, cascades: Sequence[ui.AttackCascade], output: Path | None) -> list[str]:
    missing = [] if source is not None else ["obrazu własnego (krok 1)"]
    if not cascades:
        missing.append("ataku ani kaskady (krok 2)")
    if output is None:
        missing.append("folderu zapisu obrazów po ataku (krok 3)")
    return missing


def _render_own_output_step() -> Path | None:
    st.markdown("**3. Zapis**")
    output = ui.folder_choice_control(OWN_OUTPUT_KEY, "Folder zapisu obrazów po ataku")
    st.text_input("Folder zapisu obrazów po ataku", value=str(output) if output else "", disabled=True)
    st.caption("Bez PSNR, SSIM i results.csv; bieżąca sesja pozostaje bez zmian.")
    return output


def _run_own_file_attack(request: OwnFileRequest) -> None:
    with ui.input_errors(), st.spinner("Atak na pliku własnym"):
        report = engine.attack_file(request.source, request.cascades, request.output)
        cascades = [list(cascade) for cascade in engine.resolve_cascades(request.cascades)]
        st.session_state[OWN_RESULT_KEY] = OwnFileResult(request.source, request.output, cascades)
        st.success(f"Zapisano {len(report.outputs)} obrazów po ataku w `{request.output}`.")
        ui.stage_errors(report.errors)


def _render_own_file_result() -> None:
    st.subheader("Wynik ataku na pliku własnym")
    result = st.session_state.get(OWN_RESULT_KEY)
    if result is None:
        st.info(
            "Brak wyniku – wybierz obraz, ataki i folder zapisu w kreatorze zakładki Atak "
            "i kliknij „Wykonaj i zapisz”."
        )
        return
    columns = _row_columns(result.cascades)
    with ui.input_errors():
        for cascade in result.cascades:
            saved = result.output / f"{storage_mgr.attacked_stem(result.source.stem, cascade)}{storage_mgr.IMAGE_SUFFIX}"
            _render_chain_tile(result.source, ui.ROLE_OWN_IMAGE, [], cascade, saved, columns)
    st.caption(f"Folder zapisu: `{result.output}`")


def _render_chain_tile(
    source: Path,
    source_role: str,
    badges: Sequence[ui.Badge],
    cascade: ui.AttackCascade,
    attacked: Path,
    columns: int,
) -> None:
    """Kafelek łańcucha: opis ról → wiersz obraz źródłowy | obrazy kroków pośrednich | obraz po ataku | mapa ataku.

    Obrazy kroków pośrednich pochodzą z ``attack_mgr.cascade_steps`` (podgląd w RAM, ``gui.md`` §3);
    ostatni krok jest równy plikowi wyniku, więc wiersz pokazuje w jego miejscu zapisany obraz po ataku.
    """
    identifier = f"attack-{attacked.stem}"
    chain = ui.cascade_chain(source, cascade)
    cells = [ui.ImageCell(ui.TILE_INPUT, source_role, source)]
    for position, (name, _) in enumerate(cascade[:-1], start=1):
        cells.append(ui.ImageCell(ui.TILE_NEUTRAL, ui.step_role(position, name), chain[position], _chain_help(source, position)))
    cells.append(ui.ImageCell(ui.TILE_RESULT, ui.ROLE_ATTACKED, attacked))
    cells.append(ui.difference_cell(source, attacked, ui.ROLE_ATTACK_MAP))
    with ui.tile(ui.TILE_NEUTRAL, identifier):
        if badges:
            ui.badge_row(badges)
        st.markdown(_chain_description(source_role, cascade))
        ui.image_row(cells, key=identifier, columns=columns)
        ui.details(
            [
                f"{source_role} → `{ui.display_path(source)}`",
                *(
                    f"{ui.step_role(position, name)} · `{ui.format_params(params)}`"
                    for position, (name, params) in enumerate(cascade, start=1)
                ),
                f"{ui.ROLE_ATTACKED} → `{ui.display_path(attacked)}`",
                f"Atak w składni CLI → `{engine.format_attack_spec(cascade)}`",
            ]
        )


def _chain_description(source_role: str, cascade: ui.AttackCascade) -> str:
    steps = [
        f"{ui.step_role(position, name)} `{ui.format_params(params)}`"
        for position, (name, params) in enumerate(cascade, start=1)
    ]
    return " → ".join([source_role, *steps, ui.ROLE_ATTACKED])


def _chain_help(source: Path, position: int) -> str:
    return f"Podgląd w RAM: {ui.display_path(source)} po krokach 1–{position}"


def _row_columns(cascades: Sequence[ui.AttackCascade]) -> int:
    """Wspólna liczba kolumn wierszy obrazów widoku: obrazy wszystkich kafelków mają tę samą wielkość."""
    longest = max((len(cascade) for cascade in cascades), default=1)
    return min(max(longest + 2, MIN_ROW_COLUMNS), ui.IMAGE_ROW_MAX)


def _embedded_branches(manifest: Mapping[str, Any]) -> dict[Path, EmbeddedBranch]:
    """Istniejące obrazy ``1_embedded/`` sesji: obraz źródłowy × gałąź wtyczki z manifestu."""
    branches: dict[Path, EmbeddedBranch] = {}
    plugins = ui.manifest_plugins(manifest)
    for image_name in ui.manifest_image_names(manifest):
        for plugin, params in plugins:
            path = ui.embedded_file(image_name, plugin, params)
            if path.is_file():
                branches[path] = EmbeddedBranch(path, image_name, plugin, params)
    return branches


def _branch_control(branches: Mapping[Path, EmbeddedBranch], key: str, linked_key: str) -> EmbeddedBranch:
    """Wybór obrazu ze znakiem zsynchronizowany między podglądem kreatora a wynikami (``gui.md`` §7.3)."""
    choices = {_branch_label(branch): path for path, branch in branches.items()}
    return branches[ui.choice_control("Obraz ze znakiem", choices, key, linked_key=linked_key)]


def _branch_label(branch: EmbeddedBranch) -> str:
    return f"{branch.image_name} · {ui.plugin_label(branch.plugin)} · {ui.format_plugin_params(branch.plugin, branch.params)}"


render()
