"""Zakładka Lab: planowanie i uruchamianie analiz – analiza pojedyncza albo badanie statystyczne folderu.

Odpowiedniki CLI: ``run``, ``benchmark``, ``benchmark --fpr`` i ``fpr`` (``02_ARCHITECTURE.md`` §4),
funkcje silnika ``engine.run()``, ``engine.benchmark()`` i ``engine.evaluate_fpr()``. Układ:
``agents/prompts/gui.md`` §7.5. „Plan analizy” wyznacza funkcję silnika, nośnik (obraz albo folder)
i wymagania gotowości (W17) wobec konfiguracji wspólnej z Osadzanie i Atak (W23, §6): obrazu lub
folderu, ładunku, listy algorytmów i listy ataków z zakresami parametrów. Wyniki badania
statystycznego prezentuje zakładka Analiza; pod panelem Lab pokazuje macierz wizualną etapów
bieżącej sesji.
"""

import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import streamlit as st

from core import engine, metrics, report_mgr, storage_mgr
from gui import views as ui

VIEW_KEY: str = "lab"
PANEL_KEY: str = "lab-panel"
PREVIEW_IMAGE_KEY: str = "lab-preview-image"
FPR_BENCHMARK_KEY: str = "lab-fpr-benchmark"
NO_ATTACK_PLACEHOLDER: str = f"Bez ataku (wariant {metrics.NO_ATTACK})"
ANALYSIS_PAGE: str = "views/analysis.py"
SESSION_QUERY: str = "session"
PLAN_QUERY: str = "plan"
PLAN_OPEN: str = "1"
CONFIGURATION_COLUMNS: int = 4

PLAN_SINGLE: str = "Analiza pojedyncza"
PLAN_COMPARE: str = "Porównanie algorytmów"
PLAN_ATTACK_SWEEP: str = "Odporność w funkcji parametru ataku"
PLAN_PLUGIN_SWEEP: str = "Kompromis parametr wtyczki – jakość"
PLAN_FPR: str = "Analiza FPR (obrazy nieznakowane)"
PLANS: tuple[str, ...] = (PLAN_SINGLE, PLAN_COMPARE, PLAN_ATTACK_SWEEP, PLAN_PLUGIN_SWEEP, PLAN_FPR)
PLAN_DESCRIPTIONS: Mapping[str, str] = {
    PLAN_SINGLE: (
        "Jeden obraz nośny, algorytmy z listy i lista ataków w jednym przebiegu embed → attack → extract z oceną: "
        "macierz wizualna etapów poniżej i results.csv bieżącej sesji."
    ),
    PLAN_COMPARE: (
        "Każdy algorytm z listy (także ten sam algorytm z innymi parametrami) przetwarza ten sam folder i tę samą "
        "listę ataków; lista startuje od 8 ataków z parametrami domyślnymi."
    ),
    PLAN_ATTACK_SWEEP: (
        f"Algorytmy z listy i lista ataków, w której jeden parametr ataku pojedynczego (nie kroku kaskady) przyjmuje "
        f"co najmniej {report_mgr.MIN_SWEEP_VALUES} wartości z zakresu start..stop..step („Zakres parametru ataku”): "
        "kafelek porównawczy dla ataku i osobny kafelek przebiegu dla każdego algorytmu."
    ),
    PLAN_PLUGIN_SWEEP: (
        f"Co najmniej jeden algorytm z listy z włączonym zakresem parametru („Zakres parametru” w kafelku algorytmu, "
        f"co najmniej {report_mgr.MIN_SWEEP_VALUES} wartości): PSNR i SSIM (wariant none) oraz BER na liście ataków "
        "w funkcji wartości parametru. Zakresy można ustawiać niezależnie na wielu kafelkach (także dla drugiego "
        "parametru tego samego algorytmu)."
    ),
    PLAN_FPR: (
        "Odczyt ładunku każdym algorytmem z listy z nieznakowanych obrazów folderu (bez osadzania i ataków): "
        "fałszywe alarmy BER ≤ τ, krzywa FPR(τ) i referencja dwumianowa w fpr_results.csv. Przełącznik dołącza "
        "benchmark z listą ataków na tych samych obrazach – zestawienie TPR@FPR."
    ),
}
PLAN_HELP: str = (
    "Analiza pojedyncza – jeden obraz (CLI run); pozostałe plany – badanie statystyczne folderu obrazów "
    "(CLI benchmark albo fpr) z wykresami w zakładce Analiza."
)
ACTION_SINGLE: str = "Uruchom analizę"
ACTION_STUDY: str = "Uruchom badanie"
FPR_ONLY_ATTACKS_NOTE: str = (
    "Plan FPR odczytuje znak z obrazów nieznakowanych bez ataków: lista ataków nie jest używana, "
    "dopóki przełącznik „Dołącz benchmark z listą ataków (TPR@FPR)” jest wyłączony."
)
COMPARE_MIN_PLUGINS: int = 2


@dataclass(frozen=True)
class AnalysisRequest:
    """Plan i argumenty silnika z konfiguracji wspólnej po kliknięciu przycisku akcji.

    Analiza pojedyncza – ``engine.run()`` na obrazie ``source``; pozostałe plany –
    ``engine.benchmark()`` na folderze ``source`` (plan FPR z ``with_attacks`` – z ``fpr=True``),
    a plan FPR bez ``with_attacks`` – wyłącznie ``engine.evaluate_fpr()``.
    """

    plan: str
    source: Path
    config: ui.SharedConfiguration
    with_attacks: bool


def render() -> None:
    """Konfiguracja analizy z planem (panel zwijany) | macierz wizualna etapów | tabela metryk | przejście do Analiza."""
    ui.page_header(
        "Lab – Planer analiz",
        "Lab planuje i uruchamia analizę: pojedynczą (jeden obraz) albo badanie statystyczne folderu (porównanie "
        "algorytmów, przebieg parametru ataku lub algorytmu, FPR); nowa analiza przenosi bieżącą sesję do "
        "workspace/previous/.",
    )
    _apply_queries()
    plugins = engine.discover_plugins()
    with ui.panel("Konfiguracja analizy", PANEL_KEY, expanded=not _has_session_results(storage_mgr.current_dir())):
        request = _render_configuration(plugins)
    if request is not None:
        _run(request)
    manifest = ui.current_manifest()
    results = ui.current_results()
    _render_stage_grid(manifest, results)
    if results is not None:
        with ui.tile(ui.TILE_NEUTRAL, "lab-results"):
            st.subheader("Tabela metryk (results.csv)")
            ui.results_table(results)
    if _has_session_results(storage_mgr.current_dir()):
        ui.stage_links(
            [
                ui.StageLink(
                    ANALYSIS_PAGE,
                    "Przejdź do zakładki Analiza",
                    {SESSION_QUERY: ui.CURRENT_SESSION_LABEL},
                    "Kafelki scenariuszy, kafelek FPR i raport zbiorczy bieżącej sesji.",
                )
            ]
        )


def _apply_queries() -> None:
    """Parametr ``plan=1`` (przycisk „Zaplanuj badanie” w ``Menu``) otwiera panel; stosowany jednorazowo."""
    plan = st.query_params.get(PLAN_QUERY)
    if plan is None:
        return
    del st.query_params[PLAN_QUERY]
    if plan == PLAN_OPEN:
        st.session_state[PANEL_KEY] = True


def _has_session_results(session: Path) -> bool:
    return storage_mgr.results_path(session).is_file() or storage_mgr.fpr_results_path(session).is_file()


def _render_configuration(plugins: Mapping[str, engine.PluginInfo]) -> AnalysisRequest | None:
    """Plan analizy, wiersz wyboru w 4 kolumnach, siatki kafelków ataków i wpisów, przycisk akcji i odpowiednik CLI.

    Plan nie zmienia kontrolek konfiguracji wspólnej: wybiera nośnik (obraz albo folder) i określa
    wymagania gotowości (W17). Plan FPR bez przełącznika nie używa listy ataków, więc jej siatka znika.

    Returns:
        Żądanie analizy po kliknięciu przycisku akcji (przycisk zwija panel), inaczej ``None``.
    """
    plan = ui.plan_control(PLANS, PLAN_DESCRIPTIONS, PLAN_HELP)
    with_attacks = plan != PLAN_FPR or st.toggle(
        "Dołącz benchmark z listą ataków (TPR@FPR)",
        key=FPR_BENCHMARK_KEY,
        help=(
            "Wyłączony: wyłącznie odczyt z nieznakowanych obrazów (engine.evaluate_fpr, CLI fpr; lista ataków nieużywana). "
            "Włączony: osadzenie, lista ataków i ekstrakcja, a potem plan FPR na tych samych nośnikach "
            "(engine.benchmark z fpr=True, CLI benchmark --fpr)."
        ),
    )
    source_column, payload_column, plugin_column, attack_column = st.columns(CONFIGURATION_COLUMNS)
    with source_column:
        source = _render_source_step(plan)
    with payload_column:
        st.markdown("**Profil i ładunek**")
        ui.payload_step(VIEW_KEY)
    with plugin_column:
        st.markdown("**Algorytmy**")
        plugin_entries = ui.plugin_steps(plugins)
    attack_grid = st.container()
    with attack_column:
        st.markdown("**Ataki i kaskady**")
        if with_attacks:
            attack_choice = ui.attack_steps(_preview_source(plan, source), grid=attack_grid)
            st.caption(ui.NONE_VARIANT_NOTE)
        else:
            attack_choice = ui.AttackChoice([], False, None)
            st.caption(FPR_ONLY_ATTACKS_NOTE)
    plugin_choice = ui.plugin_queue_tiles(plugin_entries, plugins, ui.CONFIG_PREFIX)

    config = ui.shared_configuration(plugins)
    engine_source = _plan_source(plan, config)
    distinct = ui.queue_distinct(config.plugins)
    ready = ui.action_ready(_missing_choices(plan, engine_source, plugin_choice, attack_choice, config, plugins))
    clicked = st.button(
        ACTION_SINGLE if plan == PLAN_SINGLE else ACTION_STUDY,
        type="primary",
        width="stretch",
        disabled=not (ready and distinct),
        on_click=ui.collapse_panel,
        args=(PANEL_KEY,),
    )
    if engine_source is not None and config.plugins:
        st.caption(f"Odpowiednik CLI: `{_cli_command(plan, engine_source, config, with_attacks)}`")
    if not clicked or engine_source is None:
        return None
    return AnalysisRequest(plan, engine_source, config, with_attacks)


def _render_source_step(plan: str) -> Path | None:
    """Kolumna 1: obraz nośny z podglądem (analiza pojedyncza) albo folder obrazów (plany badania)."""
    if plan == PLAN_SINGLE:
        st.markdown("**Obraz nośny**")
        image = ui.image_source_step(VIEW_KEY, (ui.SOURCE_KIND_IMAGE,))
        if image is not None:
            ui.cover_preview(image)
        return image
    st.markdown("**Zbiór obrazów**")
    folder = ui.image_source_step(VIEW_KEY, (ui.SOURCE_KIND_FOLDER,))
    _render_folder_summary(folder)
    return folder


def _render_folder_summary(folder: Path | None) -> None:
    if folder is None:
        st.caption("Brak folderu obrazów.")
        return
    st.caption(f"{ui.display_path(folder)}: {len(ui.image_files(folder))} obrazów (bez podkatalogów).")


def _preview_source(plan: str, source: Path | None) -> ui.PreviewSource | None:
    """Obraz podglądu edytora kroku ataku: obraz nośny albo pierwszy obraz folderu; bez obrazu edytor jest niedostępny."""
    if source is None:
        return None
    if plan == PLAN_SINGLE:
        return ui.PreviewSource(source, ui.ROLE_ORIGINAL)
    images = ui.image_files(source)
    return ui.PreviewSource(images[0], ui.ROLE_ORIGINAL) if images else None


def _plan_source(plan: str, config: ui.SharedConfiguration) -> Path | None:
    """Nośnik planu z konfiguracji wspólnej: obraz analizy pojedynczej albo folder badania statystycznego."""
    return config.image if plan == PLAN_SINGLE else config.folder


def _missing_choices(
    plan: str,
    source: Path | None,
    plugin_choice: ui.PluginChoice,
    attack_choice: ui.AttackChoice,
    config: ui.SharedConfiguration,
    registry: Mapping[str, engine.PluginInfo],
) -> list[str]:
    """Brakujące wybory planu (W17): nośnik, liczba wpisów i zakres wymagany przez plan przebiegu parametru."""
    missing = [] if source is not None else ["obrazu nośnego" if plan == PLAN_SINGLE else "folderu obrazów"]
    entries = len(plugin_choice.entries)
    if plan == PLAN_COMPARE and entries < COMPARE_MIN_PLUGINS:
        missing.append(f"co najmniej {COMPARE_MIN_PLUGINS} algorytmów („Dodaj do analizy”)")
    if plan != PLAN_COMPARE and not entries:
        missing.append("algorytmu („Dodaj do analizy”)")
    if plan == PLAN_ATTACK_SWEEP:
        missing.extend(_attack_sweep_missing(attack_choice, config.attacks))
    if plan == PLAN_PLUGIN_SWEEP and entries:
        missing.extend(_plugin_sweep_missing(plugin_choice, config.plugins, registry))
    return missing + ui.range_missing(attack_choice)


def _attack_sweep_missing(attack_choice: ui.AttackChoice, attacks: Iterable[ui.AttackCascade]) -> list[str]:
    """Wymagania planu przebiegu parametru ataku wobec zakresu parametru ataku.

    Kafelek przebiegu (``report_mgr.detect_scenarios``) powstaje dla ataku pojedynczego, którego
    parametr ma co najmniej ``report_mgr.MIN_SWEEP_VALUES`` wartości przy stałych pozostałych
    parametrach; zakres na kroku kaskady albo krótszy zakres dałby badanie bez kafelka przebiegu.
    """
    if not attack_choice.range_enabled:
        return ["zakresu parametru ataku („Zakres parametru ataku” pod listą ataków)"]
    target = attack_choice.range_target
    if target is None:
        return []
    if len(attack_choice.cascades[target.cascade]) > 1:
        return [
            f"zakresu parametru ataku pojedynczego (pozycja {target.cascade + 1} listy ataków to kaskada – przebieg "
            "parametru obejmuje wyłącznie ataki jednoetapowe)"
        ]
    values = (value for cascade in attacks for _, params in cascade for value in params.values())
    return _sweep_count_missing("parametru ataku", values)


def _plugin_sweep_missing(
    plugin_choice: ui.PluginChoice,
    plugins: Sequence[ui.PluginRequest],
    registry: Mapping[str, engine.PluginInfo],
) -> list[str]:
    """Wymagania planu przebiegu parametru algorytmu: co najmniej jeden włączony zakres, każdy ≥ ``MIN_SWEEP_VALUES``."""
    if not any(
        entry.plugin in registry and ui.plugin_range_params(registry[entry.plugin])
        for entry in plugin_choice.entries
    ):
        return ["parametru zakresu algorytmu (lista algorytmów nie ma parametru liczbowego z granicami)"]
    if not plugin_choice.range_enabled:
        return ["zakresu parametru algorytmu („Zakres parametru” w kafelku algorytmu)"]
    missing: list[str] = []
    for target in plugin_choice.range_targets:
        params = plugins[target.number - 1][1] if target.number <= len(plugins) else {}
        count = ui.range_value_count(params.get(target.param))
        if count < report_mgr.MIN_SWEEP_VALUES:
            missing.append(
                f"zakresu {target.label} z co najmniej {report_mgr.MIN_SWEEP_VALUES} wartościami "
                f"(start..stop..step; obecnie {count}, limit {engine.MAX_RANGE_VALUES})"
            )
    return missing


def _sweep_count_missing(domain: str, values: Iterable[Any]) -> list[str]:
    """Zakres konfiguracji wspólnej (jedyna wartość ``start..stop..step``) krótszy niż ``MIN_SWEEP_VALUES``."""
    count = max((ui.range_value_count(value) for value in values), default=0)
    if count >= report_mgr.MIN_SWEEP_VALUES:
        return []
    return [
        f"zakresu {domain} z co najmniej {report_mgr.MIN_SWEEP_VALUES} wartościami (start..stop..step; "
        f"obecnie {count}, limit {engine.MAX_RANGE_VALUES})"
    ]


def _cli_command(plan: str, source: Path, config: ui.SharedConfiguration, with_attacks: bool) -> str:
    """Komenda CLI uruchamiająca ten sam plan (``02_ARCHITECTURE.md`` §4): ``run``, ``benchmark`` (z ``--fpr``) albo ``fpr``.

    Zakresy ``start..stop..step`` trafiają do opcji ``--plugin`` i ``--attack`` w tej samej składni,
    a profil i ładunek są podane jawnie, bo domyślny ładunek CLI ``benchmark`` i ``fpr`` (``random``)
    różni się od GUI (``logo``).
    """
    payload = config.payload
    payload_source = (
        ["--logo", _cli_argument(ui.display_path(config.logo))]
        if payload.mode == engine.PAYLOAD_LOGO
        else ["--seed", str(payload.seed)]
    )
    command = "run" if plan == PLAN_SINGLE else "benchmark" if with_attacks else "fpr"
    parts = [
        ui.CLI_PREFIX,
        command,
        _cli_argument(ui.display_path(source)),
        *(f"-p {_cli_argument(engine.format_plugin_spec(*request))}" for request in config.plugins),
        *(f"-a {_cli_argument(engine.format_attack_spec(cascade))}" for cascade in (config.attacks if with_attacks else [])),
        f"--profile {payload.profile} --payload {payload.mode}",
        *payload_source,
        "--fpr" if plan == PLAN_FPR and with_attacks else "",
    ]
    return " ".join(part for part in parts if part)


def _cli_argument(text: str) -> str:
    return f'"{text}"' if " " in text else text


def _run(request: AnalysisRequest) -> None:
    """Funkcja silnika planu: ``engine.run`` (``st.spinner``), ``engine.evaluate_fpr`` albo ``engine.benchmark`` (pasek postępu)."""
    if request.plan == PLAN_SINGLE:
        _run_single(request.source, request.config)
    elif request.with_attacks:
        _run_benchmark(request.source, request.config, fpr=request.plan == PLAN_FPR)
    else:
        _run_fpr(request.source, request.config)


def _run_single(image: Path, config: ui.SharedConfiguration) -> None:
    with ui.input_errors(), st.spinner("Potok embed → attack → extract…"):
        report = engine.run(
            image,
            config.plugins,
            config.attacks,
            profile=config.payload.profile,
            payload_mode=config.payload.mode,
            logo=config.logo,
            seed=config.payload.seed,
        )
        st.success(f"Analiza zakończona: {len(report.results)} wierszy w {storage_mgr.RESULTS_NAME}.")
        ui.stage_errors(report.errors)


def _run_benchmark(folder: Path, config: ui.SharedConfiguration, fpr: bool) -> None:
    with ui.input_errors(), ui.progress_bar() as on_progress:
        report = engine.benchmark(
            folder,
            config.plugins,
            config.attacks,
            profile=config.payload.profile,
            payload_mode=config.payload.mode,
            logo=config.logo,
            seed=config.payload.seed,
            on_progress=on_progress,
            fpr=fpr,
        )
        fpr_text = f" i {_row_count(report.fpr_results)} wierszy w {storage_mgr.FPR_RESULTS_NAME}" if fpr else ""
        st.success(
            f"Badanie zakończone: {len(report.results)} wierszy w {storage_mgr.RESULTS_NAME}{fpr_text} bieżącej sesji "
            "– wykresy w zakładce Analiza."
        )
        ui.stage_errors(report.errors)


def _run_fpr(folder: Path, config: ui.SharedConfiguration) -> None:
    with ui.input_errors(), ui.progress_bar() as on_progress:
        report = engine.evaluate_fpr(
            folder,
            config.plugins,
            profile=config.payload.profile,
            payload_mode=config.payload.mode,
            logo=config.logo,
            seed=config.payload.seed,
            on_progress=on_progress,
        )
        st.success(
            f"Plan FPR zakończony: {_row_count(report.fpr_results)} wierszy w {storage_mgr.FPR_RESULTS_NAME} "
            "bieżącej sesji – kafelek FPR w zakładce Analiza."
        )
        ui.stage_errors(report.errors)


def _row_count(frame: pd.DataFrame | None) -> int:
    return 0 if frame is None else len(frame)


def _render_stage_grid(manifest: Mapping[str, Any] | None, results: pd.DataFrame | None) -> None:
    with ui.tile(ui.TILE_NEUTRAL, "lab-grid"):
        st.subheader("Macierz wizualna etapów")
        if manifest is None or results is None:
            st.info(_empty_grid_text())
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


def _empty_grid_text() -> str:
    """Stan pusty macierzy: sesja z samym planem FPR (bez obrazów etapów) albo brak wyników."""
    if storage_mgr.fpr_results_path(storage_mgr.current_dir()).is_file():
        return (
            f"Bieżąca sesja zawiera wyłącznie wyniki planu FPR ({storage_mgr.FPR_RESULTS_NAME}, obrazy nieznakowane bez "
            "osadzania): macierz etapów nie powstaje, a kafelek FPR pokazuje zakładka Analiza."
        )
    return (
        f"Brak {storage_mgr.RESULTS_NAME} w bieżącej sesji. Wybierz plan analizy, obraz albo folder, algorytmy i ataki "
        "w „Konfiguracji analizy”, a następnie uruchom analizę."
    )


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
                _attacked_cell(attacked, no_attack),
                ui.ImageCell(ui.TILE_RESULT, ui.ROLE_RECOVERED_MARK, recovered, ui.display_path(extracted)),
            ],
            key=identifier,
        )
        attacked_line = [] if no_attack else [f"{ui.ROLE_ATTACKED} → `{ui.display_path(attacked)}`"]
        ui.details(
            [
                f"{ui.ROLE_ORIGINAL} → `{ui.display_path(cover)}`",
                f"{ui.ROLE_EMBEDDED} → `{ui.display_path(embedded)}`",
                *attacked_line,
                f"{ui.ROLE_RECOVERED_MARK} → `{ui.display_path(extracted)}`",
                f"Algorytm {ui.plugin_label(row['plugin'])} · params `{params}` · atak `{attack}` · "
                f"profil `{row['profile']}`",
            ]
        )


def _attacked_cell(attacked: Path, no_attack: bool) -> ui.ImageCell:
    """Czwarta komórka siatki: obraz po ataku albo komórka zastępcza wariantu ``none``.

    Wariant ``none`` nie ma osobnego obrazu po ataku (ekstrakcja z obrazu ze znakiem), więc
    komórka nie powtarza obrazu ze znakiem z kolumny 2, a wiersz zachowuje 5 kolumn.
    """
    if no_attack:
        return ui.ImageCell(ui.TILE_NEUTRAL, ui.ROLE_ATTACKED, None, ui.NO_ATTACK_HELP, placeholder=NO_ATTACK_PLACEHOLDER)
    return ui.ImageCell(ui.TILE_NEUTRAL, ui.ROLE_ATTACKED, attacked)


render()
