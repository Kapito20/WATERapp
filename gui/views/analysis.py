"""Zakładka Analysis: planer badania, kafelki scenariuszy i raport zbiorczy z ``results.csv`` slotu sesji.

Odpowiedniki CLI: ``benchmark``, ``report`` i ``report --pdf`` (``02_ARCHITECTURE.md`` §4), funkcje
``engine.benchmark()``, ``report_mgr.detect_scenarios()``, ``report_mgr.scenario_table()``,
``report_mgr.export_pdf()`` i ``metrics.summarize_results()``. Źródłem wyników jest slot
``current``, ``previous`` albo sesja zapisana. Układ: ``agents/prompts/gui.md`` §7.6, kafelki
scenariuszy i wykresy §8. Planer korzysta z konfiguracji wspólnej z Embedding, Attack i Lab
(W23), a podgląd pokazuje ją obok konfiguracji wybranej sesji. Wykresy prezentują wyłącznie
wartości ``scenario_table`` (średnia, odchylenie, ``n``); GUI nie liczy statystyk.
"""

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from core import engine, metrics, report_mgr, storage_mgr
from gui import views as ui

VIEW_KEY: str = "analysis"
SOURCE_KEY: str = "analysis-source"
PANEL_KEY: str = "analysis-planner"
TEMPLATE_KEY: str = "analysis-template"
METRIC_KEY: str = "analysis-metric"

SESSION_QUERY: str = "session"
PLAN_QUERY: str = "plan"
PLAN_OPEN: str = "1"

TEMPLATE_COMPARE: str = "Porównanie algorytmów"
TEMPLATE_ATTACK_SWEEP: str = "Odporność w funkcji parametru ataku"
TEMPLATE_PLUGIN_SWEEP: str = "Kompromis parametr wtyczki – jakość"
TEMPLATES: tuple[str, ...] = (TEMPLATE_COMPARE, TEMPLATE_ATTACK_SWEEP, TEMPLATE_PLUGIN_SWEEP)
TEMPLATE_DESCRIPTIONS: Mapping[str, str] = {
    TEMPLATE_COMPARE: (
        "Każdy algorytm z listy (także ten sam algorytm z innymi parametrami) przetwarza ten sam folder i tę samą "
        "listę ataków; lista startuje od 8 ataków z parametrami domyślnymi."
    ),
    TEMPLATE_ATTACK_SWEEP: (
        "Algorytmy z listy i lista ataków, w której jeden parametr ataku przyjmuje wartości z zakresu "
        "start..stop..step („Zakres parametru ataku”): kafelek porównawczy dla ataku i osobny kafelek przebiegu "
        "dla każdego algorytmu (co najmniej 3 wartości)."
    ),
    TEMPLATE_PLUGIN_SWEEP: (
        "Algorytm z listy z zakresem jednego parametru („Zakres parametru algorytmu”): PSNR i SSIM (wariant none) "
        "oraz BER na liście ataków w funkcji wartości parametru (co najmniej 3 wartości)."
    ),
}
COMPARE_MIN_PLUGINS: int = 2
PLANNER_GRID_COLUMNS: int = 4

ROBUSTNESS_METRICS: Mapping[str, str] = {"ber": "BER", "ncc": "NCC"}
QUALITY_METRICS: tuple[str, ...] = ("psnr", "ssim")
TIMING_METRICS: tuple[str, ...] = ("embed_time_s", "extract_time_s")
PLUGIN_SWEEP_QUALITY_METRIC: str = "psnr"
PLUGIN_SWEEP_ROBUSTNESS_METRIC: str = "ber"
SERIES_COLUMN: str = "series"
ATTACK_COLUMN: str = "attack_display"
SERIES_AXIS_TITLE: str = "Algorytm"
ATTACK_AXIS_TITLE: str = "Wariant ataku"
PASSED_SHARE_TITLE: str = f"Udział {ui.PASSED_COLUMN} = {ui.YES}"
PASSED_SHARE_DECIMALS: int = 2
# Skala macierzy zaliczeń z palety motywu (gui.md §9): obie barwy krańcowe są ciemne,
# więc jasne adnotacje udziałów pozostają czytelne w każdej komórce.
PASS_MATRIX_COLOR_SCALE: tuple[tuple[float, str], ...] = ((0.0, "#334155"), (1.0, "#3B82F6"))
COUNT_HELP: str = (
    f"Liczba wierszy {storage_mgr.RESULTS_NAME} (obrazów) na punkt wykresu – reguła grupowania raportu zbiorczego."
)
SCENARIO_CACHE_ENTRIES: int = 8

VARIANT_PATTERNS: tuple[str, ...] = ("", "/", "\\", "x", ".", "+")
VARIANT_SYMBOLS: tuple[str, ...] = ("circle", "square", "diamond", "triangle-up", "x", "cross")
CHART_HEIGHT: int = 380
CHART_MARGIN: Mapping[str, int] = {"l": 0, "r": 0, "t": 24, "b": 0}
THRESHOLD_LINE_DASH: str = "dash"
THRESHOLD_LINE_COLOR: str = "gray"
THRESHOLDS: Mapping[str, tuple[tuple[float, str], ...]] = {
    "psnr": ((metrics.PSNR_MIN_DB, f"PSNR ≥ {metrics.PSNR_MIN_DB} dB"),),
    "ssim": ((metrics.SSIM_MIN, f"SSIM ≥ {metrics.SSIM_MIN}"),),
    "ber": (
        (metrics.BER_MAX_ATTACKED, f"BER ≤ {metrics.BER_MAX_ATTACKED} (po ataku)"),
        (metrics.BER_MAX_UNATTACKED, f"BER ≤ {metrics.BER_MAX_UNATTACKED} ({metrics.NO_ATTACK})"),
    ),
    "ncc": ((metrics.NCC_MIN, f"NCC ≥ {metrics.NCC_MIN}"),),
}

SeriesStyles = tuple[dict[str, str], dict[str, int]]


@dataclass(frozen=True)
class Study:
    """Argumenty ``engine.benchmark()`` z konfiguracji wspólnej po kliknięciu „Uruchom badanie”."""

    folder: Path
    plugins: list[ui.PluginRequest]
    attacks: list[ui.AttackCascade]
    payload: ui.PayloadSettings
    logo: Path


def render() -> None:
    """Źródło wyników, podgląd konfiguracji, planer badania, pasek KPI, kafelki scenariuszy i raport zbiorczy."""
    actions = ui.page_header(
        "Analysis – Analiza statystyczna",
        "Badanie statystyczne przetwarza folder obrazów × algorytmy × ataki; kafelki scenariuszy i raport "
        "zbiorczy (średnia ± odchylenie, n) pochodzą z results.csv wybranej sesji.",
    )
    plan_requested = _apply_queries()
    session = _render_source()
    preview = st.container()
    expanded = plan_requested or not storage_mgr.results_path(session).is_file()
    plugins = engine.discover_plugins()
    with ui.panel("Planer badania", PANEL_KEY, expanded=expanded):
        study = _render_planner(plugins)
    with preview:
        ui.configuration_preview(ui.shared_configuration(plugins), session)
    notices = st.container()
    if study is not None:
        with notices:
            _run_study(study)

    results = ui.session_results(session)
    if results is None:
        with ui.tile(ui.TILE_NEUTRAL, "analysis-empty"):
            st.info(
                "Brak results.csv w wybranej sesji – uruchom badanie w planerze powyżej (zakładka Analysis) "
                "albo analizę pojedynczą w zakładce Lab."
            )
    else:
        _render_kpis(results)
        _render_scenarios(session)
        _render_summary(session, results)

    # Przycisk nagłówka powstaje po akcji, więc jego stan odpowiada sesji po badaniu.
    with actions:
        export_clicked = st.button(
            "Eksport PDF",
            type="secondary",
            disabled=not storage_mgr.manifest_path(session).is_file(),
            help="Raport PDF wybranej sesji (report_mgr.export_pdf), jak CLI report --pdf.",
        )
    if export_clicked:
        with notices:
            ui.export_pdf_report(session, f"raport_{session.name}.pdf")


def _apply_queries() -> bool:
    """Parametry przejścia z innej zakładki, stosowane jednorazowo i usuwane z adresu.

    ``session`` (z ``Extraction``) wybiera slot sesji, ``plan=1`` (z ``Home``) otwiera planer.

    Returns:
        Czy przejście prosi o otwarty planer.
    """
    slot = st.query_params.get(SESSION_QUERY)
    if slot is not None:
        del st.query_params[SESSION_QUERY]
        st.session_state[SOURCE_KEY] = ui.session_slot_label(slot)
    plan = st.query_params.get(PLAN_QUERY)
    if plan is None:
        return False
    del st.query_params[PLAN_QUERY]
    if plan != PLAN_OPEN:
        return False
    st.session_state[PANEL_KEY] = True
    return True


def _render_source() -> Path:
    with ui.tile(ui.TILE_NEUTRAL, "analysis-source"):
        st.subheader("Źródło wyników")
        session = ui.choice_control(
            "Sesja (results.csv)",
            ui.session_choices(),
            SOURCE_KEY,
            help_text="Slot sesji: current (bieżąca), previous (poprzednia) albo saved/<nazwa> (zapisana w Session).",
        )
        st.caption(_session_description(session))
    return session


def _session_description(session: Path) -> str:
    location = ui.display_path(storage_mgr.results_path(session))
    if not storage_mgr.manifest_path(session).is_file():
        return f"{location} · brak manifest.json"
    manifest = storage_mgr.read_manifest(session)
    created = str(manifest.get("created", "")).replace("T", " ")
    plugins = ", ".join(dict.fromkeys(ui.plugin_label(ui.manifest_plugin_key(plugin)) for plugin in manifest["plugins"]))
    return (
        f"{location} · utworzona {created} · tryb: {manifest['mode']} · profil: {manifest['profile']} · "
        f"ładunek: {ui.format_payload(manifest['payload'])} · obrazy: {len(manifest['images'])} · "
        f"algorytmy: {plugins or ui.MISSING_VALUE}"
    )


def _render_planner(plugins: Mapping[str, engine.PluginInfo]) -> Study | None:
    """Szablon, wspólne kroki konfiguracji i przycisk „Uruchom badanie” (``gui.md`` §7.6).

    Szablon nie zmienia kontrolek: określa wymagania wobec konfiguracji wspólnej (gotowość W17).
    Kafelki listy ataków i wpisów listy algorytmów leżą w wierszach pod wierszem wyboru.
    """
    template = st.segmented_control(
        "Szablon badania", TEMPLATES, default=TEMPLATE_COMPARE, required=True, key=TEMPLATE_KEY
    )
    st.caption(TEMPLATE_DESCRIPTIONS[template])
    folder_column, payload_column, plugin_column, attack_column = st.columns(PLANNER_GRID_COLUMNS)
    with folder_column:
        st.markdown("**Zbiór obrazów**")
        folder = ui.image_source_step(VIEW_KEY, (ui.SOURCE_KIND_FOLDER,))
        _render_folder_summary(folder)
    with payload_column:
        st.markdown("**Profil i ładunek**")
        ui.payload_step(VIEW_KEY)
    with plugin_column:
        st.markdown("**Algorytmy**")
        plugin_choice = ui.plugin_steps(plugins)
    attack_grid = st.container()
    with attack_column:
        st.markdown("**Ataki**")
        attack_choice = ui.attack_steps(_preview_source(folder), grid=attack_grid)
        st.caption(ui.NONE_VARIANT_NOTE)
    ui.plugin_queue_tiles(plugin_choice.entries, plugins, ui.CONFIG_PREFIX, plugin_choice.range_target)

    config = ui.shared_configuration(plugins)
    distinct = ui.queue_distinct(config.plugins)
    ready = ui.action_ready(_missing_choices(template, folder, plugin_choice, attack_choice))
    clicked = st.button(
        "Uruchom badanie",
        type="primary",
        width="stretch",
        disabled=not (ready and distinct),
        on_click=_show_study_results,
    )
    if not clicked or config.folder is None:
        return None
    return Study(config.folder, config.plugins, config.attacks, config.payload, config.logo)


def _preview_source(folder: Path | None) -> ui.PreviewSource | None:
    """Pierwszy obraz folderu jako podgląd edytora kroku ataku; bez obrazu edytor jest niedostępny."""
    images = ui.image_files(folder) if folder is not None else []
    return ui.PreviewSource(images[0], ui.ROLE_ORIGINAL) if images else None


def _render_folder_summary(folder: Path | None) -> None:
    if folder is None:
        st.caption("Brak folderu obrazów.")
        return
    st.caption(f"{ui.display_path(folder)}: {len(ui.image_files(folder))} obrazów (bez podkatalogów).")


def _missing_choices(
    template: str, folder: Path | None, plugin_choice: ui.PluginChoice, attack_choice: ui.AttackChoice
) -> list[str]:
    """Brakujące wybory szablonu (W17): folder, liczba wpisów i zakres wymagany przez szablon."""
    missing = [] if folder is not None else ["folderu obrazów"]
    entries = len(plugin_choice.entries)
    if template == TEMPLATE_COMPARE and entries < COMPARE_MIN_PLUGINS:
        missing.append(f"co najmniej {COMPARE_MIN_PLUGINS} algorytmów („Dodaj do analizy”)")
    if template != TEMPLATE_COMPARE and not entries:
        missing.append("algorytmu („Dodaj do analizy”)")
    if template == TEMPLATE_ATTACK_SWEEP and not attack_choice.range_enabled:
        missing.append("zakresu parametru ataku („Zakres parametru ataku” pod listą ataków)")
    if template == TEMPLATE_PLUGIN_SWEEP and entries and not plugin_choice.range_enabled:
        missing.append("zakresu parametru algorytmu („Zakres parametru algorytmu” pod listą algorytmów)")
    return missing + ui.range_missing(plugin_choice, attack_choice)


def _show_study_results() -> None:
    """Funkcja zwrotna „Uruchom badanie”: wyniki trafią do ``current``, więc źródłem staje się ``current``, a planer się zwija."""
    st.session_state[SOURCE_KEY] = ui.CURRENT_SESSION_LABEL
    ui.collapse_panel(PANEL_KEY)


def _run_study(study: Study) -> None:
    with ui.input_errors(), ui.progress_bar() as on_progress:
        report = engine.benchmark(
            study.folder,
            study.plugins,
            study.attacks,
            profile=study.payload.profile,
            payload_mode=study.payload.mode,
            logo=study.logo,
            seed=study.payload.seed,
            on_progress=on_progress,
        )
        st.success(
            f"Badanie zakończone: {len(report.results)} wierszy w {storage_mgr.RESULTS_NAME} bieżącej sesji "
            f"(źródło wyników: {ui.CURRENT_SESSION_LABEL})."
        )
        ui.stage_errors(report.errors)


def _render_kpis(results: pd.DataFrame) -> None:
    passed_rows = int(results[ui.PASSED_COLUMN].map(ui.yes_no).eq(ui.YES).sum())
    counts = (
        (f"Wiersze {storage_mgr.RESULTS_NAME}", len(results)),
        ("Obrazy", results["image"].nunique()),
        ("Wtyczki", results[ui.PLUGIN_COLUMN].nunique()),
        (f"Wiersze {ui.PASSED_COLUMN} = {ui.YES}", passed_rows),
    )
    for column, (label, value) in zip(st.columns(len(counts)), counts, strict=True):
        column.metric(label, value, border=True)


def _render_scenarios(session: Path) -> None:
    """Przełącznik metryki odporności i kafelek każdego scenariusza w kolejności tabeli ``gui.md`` §8."""
    scenarios = _session_scenarios(session)
    with ui.tile(ui.TILE_NEUTRAL, "analysis-scenarios"):
        st.subheader("Scenariusze analizy")
        st.caption(
            f"Scenariusze wykryte w {storage_mgr.RESULTS_NAME} ({len(scenarios)}); ten sam zestaw wykresów zawiera "
            "raport PDF. Punkty i słupki – średnia, słupki błędów – odchylenie standardowe próbkowe po obrazach."
        )
        metric = st.segmented_control(
            "Metryka odporności",
            tuple(ROBUSTNESS_METRICS),
            format_func=ROBUSTNESS_METRICS.get,
            default=next(iter(ROBUSTNESS_METRICS)),
            required=True,
            key=METRIC_KEY,
            help="Wspólna dla kafelków odporności na atak i przebiegu parametru ataku.",
        )
    for index, (scenario, table) in enumerate(scenarios):
        _render_scenario(index, scenario, table, metric)


def _session_scenarios(session: Path) -> list[tuple[report_mgr.Scenario, pd.DataFrame]]:
    path = storage_mgr.results_path(session)
    return _scenario_tables(str(session), path.stat().st_mtime_ns)


@st.cache_data(show_spinner=False, max_entries=SCENARIO_CACHE_ENTRIES)
def _scenario_tables(session: str, mtime_ns: int) -> list[tuple[report_mgr.Scenario, pd.DataFrame]]:
    """Scenariusze ``report_mgr.detect_scenarios`` z tabelami ``scenario_table``, buforowane po czasie modyfikacji."""
    results = storage_mgr.read_results(Path(session))
    return [(scenario, report_mgr.scenario_table(results, scenario)) for scenario in report_mgr.detect_scenarios(results)]


def _render_scenario(index: int, scenario: report_mgr.Scenario, table: pd.DataFrame, metric: str) -> None:
    """Kafelek scenariusza (``gui.md`` §8): tytuł-zdanie, chipy, wykres Plotly i zwinięta tabela scenariusza."""
    frame = _chart_frame(table)
    key = f"analysis-scenario-{index}"
    with ui.tile(ui.TILE_NEUTRAL, key):
        st.markdown(f"**{_scenario_title(scenario, metric)}**")
        ui.badge_row(_scenario_badges(scenario, table, metric))
        if frame.empty:
            st.caption("Brak wierszy scenariusza.")
        else:
            SCENARIO_CHARTS[scenario.kind](frame, scenario, metric, key)
        with st.expander("Tabela scenariusza"):
            _scenario_dataframe(frame, table)


def _chart_frame(table: pd.DataFrame) -> pd.DataFrame:
    """Tabela scenariusza z etykietą serii (nazwa algorytmu i parametry wariantu) i etykietą ataku do wyświetlenia."""
    series = [
        ui.plugin_label(plugin) + label.removeprefix(plugin)
        for plugin, label in zip(table[ui.PLUGIN_COLUMN], table[report_mgr.PLUGIN_LABEL_COLUMN], strict=True)
    ]
    attacks = [ui.attack_label(row) for row in table[["attack", "attack_params"]].to_dict("records")]
    return table.assign(**{SERIES_COLUMN: series, ATTACK_COLUMN: attacks})


def _scenario_title(scenario: report_mgr.Scenario, metric: str) -> str:
    """Tytuł kafelka z nazwą algorytmu (``gui.md`` §4); przebieg parametru ataku nazywa wybraną metrykę."""
    plugin = ui.plugin_label(scenario.plugin) if scenario.plugin else ""
    fixed = json.loads(scenario.fixed_params)
    suffix = f" ({ui.format_params(fixed)})" if fixed else ""
    if scenario.kind == report_mgr.SCENARIO_ATTACK_PARAM:
        return f"{ROBUSTNESS_METRICS[metric]} w funkcji {scenario.attack}.{scenario.param} – {plugin}{suffix}"
    if scenario.kind == report_mgr.SCENARIO_PLUGIN_PARAM:
        return f"PSNR i BER w funkcji {scenario.param} – {plugin}{suffix}"
    return scenario.title


def _scenario_badges(scenario: report_mgr.Scenario, table: pd.DataFrame, metric: str) -> list[ui.Badge]:
    """Chipy kafelka: metryki, algorytmy (z dymkiem opisu) i liczebność ``n`` punktu wykresu."""
    shown_metrics = {
        report_mgr.SCENARIO_ROBUSTNESS: (metric,),
        report_mgr.SCENARIO_ATTACK_PARAM: (metric,),
        report_mgr.SCENARIO_PLUGIN_PARAM: (PLUGIN_SWEEP_QUALITY_METRIC, PLUGIN_SWEEP_ROBUSTNESS_METRIC),
    }.get(scenario.kind, scenario.metrics)
    badges: list[ui.Badge] = [(_metric_title(name), "gray") for name in shown_metrics]
    badges.extend(ui.plugin_chip(plugin) for plugin in dict.fromkeys(table[ui.PLUGIN_COLUMN]))
    counts = table[metrics.SUMMARY_COUNT_COLUMN]
    if not counts.empty:
        low, high = int(counts.min()), int(counts.max())
        count_text = f"{low}" if low == high else f"{low}–{high}"
        badges.append((f"{metrics.SUMMARY_COUNT_COLUMN} = {count_text}", "gray", COUNT_HELP))
    return badges


def _metric_title(metric: str) -> str:
    if metric == report_mgr.SCENARIO_METRICS[report_mgr.SCENARIO_PASS_MATRIX][0]:
        return PASSED_SHARE_TITLE
    return report_mgr.METRIC_AXIS_TITLES[metric]


def _quality_chart(frame: pd.DataFrame, scenario: report_mgr.Scenario, metric: str, key: str) -> None:
    _series_bar_pair(frame, QUALITY_METRICS, key)


def _timing_chart(frame: pd.DataFrame, scenario: report_mgr.Scenario, metric: str, key: str) -> None:
    _series_bar_pair(frame, TIMING_METRICS, key)


def _series_bar_pair(frame: pd.DataFrame, value_metrics: Sequence[str], key: str) -> None:
    """Dwa wykresy słupkowe obok siebie: oś X algorytm (z parametrami wariantu), słupki błędów = odchylenie."""
    colors, variants = _series_styles(frame)
    for column, value_metric in zip(st.columns(len(value_metrics)), value_metrics, strict=True):
        figure = px.bar(
            frame,
            x=SERIES_COLUMN,
            y=f"{value_metric}{report_mgr.MEAN_SUFFIX}",
            error_y=f"{value_metric}{report_mgr.STD_SUFFIX}",
            color=SERIES_COLUMN,
            color_discrete_map=colors,
            pattern_shape=SERIES_COLUMN,
            pattern_shape_map=_patterns(variants),
            category_orders={SERIES_COLUMN: list(colors)},
            hover_data={metrics.SUMMARY_COUNT_COLUMN: True},
        )
        figure.update_layout(showlegend=False)
        with column:
            _show_chart(figure, SERIES_AXIS_TITLE, value_metric, f"{key}-{value_metric}")


def _robustness_chart(frame: pd.DataFrame, scenario: report_mgr.Scenario, metric: str, key: str) -> None:
    """Słupkowy zgrupowany: oś X wariant ataku, serie = algorytmy na jednym wykresie, słupki błędów = odchylenie."""
    colors, variants = _series_styles(frame)
    figure = px.bar(
        frame,
        x=ATTACK_COLUMN,
        y=f"{metric}{report_mgr.MEAN_SUFFIX}",
        error_y=f"{metric}{report_mgr.STD_SUFFIX}",
        color=SERIES_COLUMN,
        color_discrete_map=colors,
        pattern_shape=SERIES_COLUMN,
        pattern_shape_map=_patterns(variants),
        barmode="group",
        category_orders={ATTACK_COLUMN: list(dict.fromkeys(frame[ATTACK_COLUMN])), SERIES_COLUMN: list(colors)},
        hover_data={metrics.SUMMARY_COUNT_COLUMN: True},
    )
    figure.update_layout(legend_title_text=SERIES_AXIS_TITLE)
    _show_chart(figure, ATTACK_AXIS_TITLE, metric, key)


def _attack_param_chart(frame: pd.DataFrame, scenario: report_mgr.Scenario, metric: str, key: str) -> None:
    """Liniowy z punktami: oś X wartość parametru ataku, oś Y średnia metryki, słupki błędów = odchylenie."""
    figure = _series_line(frame, metric)
    axis_title = ui.attack_param_texts(str(scenario.attack), str(scenario.param))[0]
    _show_chart(figure, axis_title, metric, key)


def _plugin_param_chart(frame: pd.DataFrame, scenario: report_mgr.Scenario, metric: str, key: str) -> None:
    """Dwa liniowe: PSNR (wiersze ``none``) i BER (seria na każdy wariant ataku) w funkcji parametru wtyczki."""
    axis_title = ui.plugin_param_title(str(scenario.plugin), str(scenario.param))
    quality_column, robustness_column = st.columns(2)
    with quality_column:
        unattacked = frame[frame["attack"] == metrics.NO_ATTACK]
        _show_chart(_series_line(unattacked, PLUGIN_SWEEP_QUALITY_METRIC), axis_title, PLUGIN_SWEEP_QUALITY_METRIC, f"{key}-quality")
    with robustness_column:
        figure = px.line(
            frame,
            x=report_mgr.VALUE_COLUMN,
            y=f"{PLUGIN_SWEEP_ROBUSTNESS_METRIC}{report_mgr.MEAN_SUFFIX}",
            error_y=f"{PLUGIN_SWEEP_ROBUSTNESS_METRIC}{report_mgr.STD_SUFFIX}",
            color=ATTACK_COLUMN,
            markers=True,
            category_orders={ATTACK_COLUMN: list(dict.fromkeys(frame[ATTACK_COLUMN]))},
            hover_data={metrics.SUMMARY_COUNT_COLUMN: True, SERIES_COLUMN: True},
        )
        figure.update_layout(legend_title_text=ATTACK_AXIS_TITLE)
        _show_chart(figure, axis_title, PLUGIN_SWEEP_ROBUSTNESS_METRIC, f"{key}-robustness")


def _pass_matrix_chart(frame: pd.DataFrame, scenario: report_mgr.Scenario, metric: str, key: str) -> None:
    """Mapa ciepła: wiersze algorytmy, kolumny warianty ataku, wartość = udział ``passed = tak`` z adnotacjami."""
    series = list(dict.fromkeys(frame[SERIES_COLUMN]))
    attacks = list(dict.fromkeys(frame[ATTACK_COLUMN]))
    matrix = frame.pivot_table(
        index=SERIES_COLUMN, columns=ATTACK_COLUMN, values=report_mgr.PASSED_SHARE_COLUMN, aggfunc="first"
    ).reindex(index=series, columns=attacks)
    figure = px.imshow(
        matrix,
        zmin=0,
        zmax=1,
        text_auto=f".{PASSED_SHARE_DECIMALS}f",
        color_continuous_scale=[list(stop) for stop in PASS_MATRIX_COLOR_SCALE],
        aspect="auto",
        labels={"x": ATTACK_AXIS_TITLE, "y": SERIES_AXIS_TITLE, "color": PASSED_SHARE_TITLE},
    )
    _show_chart(figure, ATTACK_AXIS_TITLE, None, key, y_title=SERIES_AXIS_TITLE)


def _series_line(frame: pd.DataFrame, value_metric: str) -> go.Figure:
    colors, variants = _series_styles(frame)
    figure = px.line(
        frame,
        x=report_mgr.VALUE_COLUMN,
        y=f"{value_metric}{report_mgr.MEAN_SUFFIX}",
        error_y=f"{value_metric}{report_mgr.STD_SUFFIX}",
        color=SERIES_COLUMN,
        color_discrete_map=colors,
        symbol=SERIES_COLUMN,
        symbol_map={label: VARIANT_SYMBOLS[variant % len(VARIANT_SYMBOLS)] for label, variant in variants.items()},
        markers=True,
        category_orders={SERIES_COLUMN: list(colors)},
        hover_data={metrics.SUMMARY_COUNT_COLUMN: True},
    )
    figure.update_layout(legend_title_text=SERIES_AXIS_TITLE)
    return figure


def _series_styles(frame: pd.DataFrame) -> SeriesStyles:
    """Kolor serii = stały kolor jej wtyczki (``report_mgr.plugin_color``, kolejność rejestru); numer wariantu ``params``."""
    colors: dict[str, str] = {}
    variants: dict[str, int] = {}
    for plugin, labels in frame.groupby(ui.PLUGIN_COLUMN, sort=False)[SERIES_COLUMN]:
        color = report_mgr.plugin_color(str(plugin))
        for position, label in enumerate(dict.fromkeys(labels)):
            colors[label] = color
            variants[label] = position
    return colors, variants


def _patterns(variants: Mapping[str, int]) -> dict[str, str]:
    return {label: VARIANT_PATTERNS[variant % len(VARIANT_PATTERNS)] for label, variant in variants.items()}


def _show_chart(figure: go.Figure, x_title: str, metric: str | None, key: str, y_title: str | None = None) -> None:
    """Tytuły osi z metryką i jednostką, linie progów z ``core.metrics`` (``gui.md`` §8) i ``theme="streamlit"``."""
    for value, text in THRESHOLDS.get(metric or "", ()):
        figure.add_hline(
            y=value,
            line_dash=THRESHOLD_LINE_DASH,
            line_color=THRESHOLD_LINE_COLOR,
            annotation_text=text,
            annotation_position="top left",
        )
    figure.update_xaxes(title_text=x_title)
    figure.update_yaxes(title_text=y_title or report_mgr.METRIC_AXIS_TITLES.get(metric or "", ""))
    figure.update_layout(height=CHART_HEIGHT, margin=CHART_MARGIN)
    st.plotly_chart(figure, theme="streamlit", key=key)


SCENARIO_CHARTS: Mapping[str, Callable[[pd.DataFrame, report_mgr.Scenario, str, str], None]] = {
    report_mgr.SCENARIO_QUALITY: _quality_chart,
    report_mgr.SCENARIO_ROBUSTNESS: _robustness_chart,
    report_mgr.SCENARIO_ATTACK_PARAM: _attack_param_chart,
    report_mgr.SCENARIO_PLUGIN_PARAM: _plugin_param_chart,
    report_mgr.SCENARIO_TIMING: _timing_chart,
    report_mgr.SCENARIO_PASS_MATRIX: _pass_matrix_chart,
}


def _scenario_dataframe(frame: pd.DataFrame, table: pd.DataFrame) -> None:
    """Tabela ``scenario_table`` z nazwami algorytmów i etykietami wyświetlanymi zamiast kluczy (``gui.md`` §4)."""
    display = table.assign(
        **{
            ui.PLUGIN_COLUMN: ui.plugin_labels(table[ui.PLUGIN_COLUMN]),
            report_mgr.PLUGIN_LABEL_COLUMN: frame[SERIES_COLUMN],
            report_mgr.ATTACK_LABEL_COLUMN: frame[ATTACK_COLUMN],
        }
    )
    column_config: dict[str, Any] = {
        f"{metric}{suffix}": st.column_config.NumberColumn(f"{metric}{suffix}", format=f"%.{decimals}f")
        for metric, decimals in metrics.METRIC_DECIMALS.items()
        for suffix in (report_mgr.MEAN_SUFFIX, report_mgr.STD_SUFFIX)
        if f"{metric}{suffix}" in table.columns
    }
    if report_mgr.PASSED_SHARE_COLUMN in table.columns:
        column_config[report_mgr.PASSED_SHARE_COLUMN] = st.column_config.NumberColumn(
            report_mgr.PASSED_SHARE_COLUMN, format=f"%.{PASSED_SHARE_DECIMALS}f"
        )
    st.dataframe(display, hide_index=True, column_config=column_config)


def _render_summary(session: Path, results: pd.DataFrame) -> None:
    """Raport zbiorczy na samym dole widoku (decyzja użytkownika 2026-11-20) i surowe dane ``results.csv``."""
    summary = ui.session_summary(session)
    with ui.tile(ui.TILE_NEUTRAL, "analysis-summary"):
        st.subheader("Raport zbiorczy")
        st.caption(
            f"Grupowanie po {', '.join(metrics.SUMMARY_GROUP_COLUMNS)}; w komórkach metryk średnia ± odchylenie "
            f"standardowe próbkowe, {metrics.SUMMARY_COUNT_COLUMN} – liczba wierszy grupy (obrazów). "
            "Te same liczby podaje CLI report."
        )
        if summary is not None:
            table = report_mgr.format_summary(summary)
            table[ui.PLUGIN_COLUMN] = ui.plugin_labels(table[ui.PLUGIN_COLUMN])
            column_config = {
                metric: st.column_config.TextColumn(metric, help="średnia ± odchylenie standardowe")
                for metric in metrics.SUMMARY_VALUE_COLUMNS
            }
            st.dataframe(table, hide_index=True, column_config=column_config)
        with st.expander(f"Surowe dane pomiarowe ({storage_mgr.RESULTS_NAME})"):
            ui.results_table(results)


render()
