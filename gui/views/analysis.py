"""Zakładka Analiza: podgląd wyników sesji – konfiguracja, kafelki scenariuszy i raport zbiorczy z ``results.csv``.

Odpowiedniki CLI: ``report``, ``report --pdf`` i ``report --compare`` (``02_ARCHITECTURE.md`` §4),
funkcje ``report_mgr.detect_scenarios()``, ``report_mgr.scenario_table()``, ``report_mgr.fpr_tables()``,
``report_mgr.compare_sessions()``, ``report_mgr.export_pdf()`` i ``metrics.summarize_results()``. Źródłem
wyników jest slot ``current``, ``previous`` albo sesja zapisana; widok nie wywołuje silnika – badania
planuje i uruchamia zakładka Lab. Układ: ``agents/prompts/gui.md`` §7.6, kafelki scenariuszy i wykresy
§8. „Źródło wyników” pokazuje konfigurację sesji z ``manifest.json`` i opcjonalne zestawienie z drugą
sesją (``report_mgr.compare_sessions``). „Konfiguracja wykresów” (W24) wybiera widok (porównanie
algorytmów albo wpływ parametru), warianty algorytmów i ataki (``report_mgr.select_results``). Wykresy
prezentują wyłącznie wartości ``scenario_table`` (średnia, 95% CI, min, max, ``n``), wąsy
``report_mgr.whiskers`` albo ``report_mgr.confidence_whiskers`` oraz progi, kolejność ataków i nazwy
algorytmów z ``report_mgr``; GUI nie liczy statystyk. Kafelek planu analizy FPR prezentuje
``report_mgr.fpr_tables`` z ``fpr_results.csv``.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from core import metrics, report_mgr, storage_mgr
from gui import views as ui

SOURCE_KEY: str = "analysis-source"
METRIC_KEY: str = "analysis-metric"

SESSION_QUERY: str = "session"
LAB_PAGE: str = "views/lab.py"
LAB_PLAN_QUERY: Mapping[str, str] = {"plan": "1"}

COMPARE_TOGGLE_KEY: str = "analysis-compare"
COMPARE_SESSION_KEY: str = "analysis-compare-session"
SESSION_COLUMN: str = "session"
COMPARISON_ROBUSTNESS_TITLE: str = "Średni BER po atakach klasycznych (równe ważenie kategorii)"

ROBUSTNESS_METRICS: Mapping[str, str] = report_mgr.ROBUSTNESS_METRIC_NAMES
QUALITY_METRICS: tuple[str, ...] = ("psnr", "ssim")
TIMING_METRICS: tuple[str, ...] = ("embed_time_s", "extract_time_s")
ATTACK_QUALITY_METRIC: str = "attack_psnr"
BER_METRIC: str = "ber"
SERIES_COLUMN: str = "series"
PLUGIN_NAME_COLUMN: str = "plugin_name"
ATTACK_COLUMN: str = "attack_display"
WHISKER_MINUS_SUFFIX: str = "_whisker_minus"
WHISKER_PLUS_SUFFIX: str = "_whisker_plus"
CI_MINUS_SUFFIX: str = "_ci_minus"
CI_PLUS_SUFFIX: str = "_ci_plus"
SERIES_AXIS_TITLE: str = report_mgr.SERIES_AXIS_TITLE
ATTACK_AXIS_TITLE: str = "Wariant ataku"
ATTACK_LEGEND_TITLE: str = "Atak (znacznik)"
PASSED_SHARE_TITLE: str = f"Udział {ui.PASSED_COLUMN} = {ui.YES}"
PASSED_SHARE_DECIMALS: int = 2
# Skala macierzy średniego BER z palety motywu (gui.md §9): niski BER – akcent, odczyt losowy –
# tło kafelka; obie barwy krańcowe są ciemne, więc jasne adnotacje pozostają czytelne.
BER_MATRIX_COLOR_SCALE: tuple[tuple[float, str], ...] = ((0.0, "#3B82F6"), (1.0, "#334155"))
COUNT_HELP: str = (
    f"Liczba wierszy {storage_mgr.RESULTS_NAME} (obrazów) na punkt wykresu – reguła grupowania raportu zbiorczego."
)
POOLED_COUNT_HELP: str = (
    "Liczba obrazów na punkt wykresu: BER obrazu to średnia po kategoriach ataków (nazwach) średnich BER w obrębie "
    "kategorii, więc każda kategoria waży tyle samo niezależnie od liczby wariantów; wąsy – 95% CI po obrazach. "
    "Ataki klasyczne i ataki DL tworzą osobne serie."
)
ATTACK_COUNT_HELP: str = (
    "Liczba kategorii ataków (nazw; kaskada to jedna nazwa) uśrednionych z równą wagą w obrębie rodziny – ataków "
    "klasycznych albo DL (kaskada z krokiem DL należy do rodziny DL)."
)
FAMILY_SYMBOLS: Mapping[str, str] = dict(zip(report_mgr.FAMILIES, ("circle", "square"), strict=True))
FAMILY_LINE_DASHES: Mapping[str, str] = dict(zip(report_mgr.FAMILIES, ("solid", "dash"), strict=True))
FAMILY_LEGEND_TITLE: str = f"{report_mgr.SERIES_AXIS_TITLE} · rodzina ataków"
FAMILY_SERIES_COLUMN: str = "family_series"
SCENARIO_CACHE_ENTRIES: int = 16

CHART_VIEW_KEY: str = "analysis-chart-view"
CHART_SERIES_KEY: str = "analysis-chart-series"
CHART_ATTACKS_KEY: str = "analysis-chart-attacks"
CHART_IMAGE_KEY: str = "analysis-chart-image"
VIEW_COMPARE: str = "Porównanie algorytmów"
VIEW_PARAMETER: str = "Wpływ parametru"
CHART_VIEWS: tuple[str, ...] = (VIEW_COMPARE, VIEW_PARAMETER)
VIEW_DESCRIPTIONS: Mapping[str, str] = {
    VIEW_COMPARE: (
        "Algorytmy obok siebie: niewidoczność, odporność na każdy atak, odporność a degradacja obrazu po ataku, "
        "kompromis niewidoczność–odporność, macierz średniego BER, znaki odzyskane i koszt obliczeniowy."
    ),
    VIEW_PARAMETER: (
        "Przebiegi parametru ataku i parametru algorytmu (co najmniej 3 wartości przy stałych pozostałych "
        "parametrach) oraz wykresy, na których warianty parametru tworzą krzywe: odporność a degradacja obrazu "
        "po ataku i kompromis niewidoczność–odporność."
    ),
}
VIEW_HELP: str = "Porównanie algorytmów – kafelki porównujące algorytmy; Wpływ parametru – przebiegi parametru ataku i algorytmu."
VIEW_SCENARIOS: Mapping[str, tuple[str, ...]] = {
    VIEW_COMPARE: (
        report_mgr.SCENARIO_QUALITY,
        report_mgr.SCENARIO_ROBUSTNESS,
        report_mgr.SCENARIO_DEGRADATION,
        report_mgr.SCENARIO_TRADEOFF,
        report_mgr.SCENARIO_BER_MATRIX,
        report_mgr.SCENARIO_MARKS,
        report_mgr.SCENARIO_TIMING,
    ),
    VIEW_PARAMETER: (
        report_mgr.SCENARIO_DEGRADATION,
        report_mgr.SCENARIO_TRADEOFF,
        report_mgr.SCENARIO_ATTACK_PARAM,
        report_mgr.SCENARIO_PLUGIN_PARAM,
    ),
}
SWEEP_SCENARIOS: frozenset[str] = frozenset({report_mgr.SCENARIO_ATTACK_PARAM, report_mgr.SCENARIO_PLUGIN_PARAM})
MARK_GRID_COLUMNS: int = 10
MARK_GRID_SIZE: int = 128

VARIANT_PATTERNS: tuple[str, ...] = ("", "/", "\\", "x", ".", "+")
VARIANT_SYMBOLS: tuple[str, ...] = ("circle", "square", "diamond", "triangle-up", "x", "cross")
ATTACK_SYMBOLS: tuple[str, ...] = (
    "circle",
    "square",
    "diamond",
    "triangle-up",
    "triangle-down",
    "cross",
    "x",
    "star",
    "hexagon",
    "pentagon",
)
CHART_HEIGHT: int = 380
DEGRADATION_SWEEP_HEIGHT: int = 420
CHART_MARGIN: Mapping[str, int] = {"l": 8, "r": 8, "t": 28, "b": 8}
DEGRADATION_SWEEP_LINE_COLOR: str = "rgba(148, 163, 184, 0.45)"
DEGRADATION_LEGEND_MARKER_COLOR: str = "#cbd5e1"
DEGRADATION_MARKER_BORDER_COLOR: str = "#0f172a"
THRESHOLD_LINE_DASH: str = "dash"
THRESHOLD_LINE_COLOR: str = "gray"
RANDOM_GUESS_LINE_DASH: str = "dot"
FPR_TAU_TEXT: str = f"τ = {metrics.BER_MAX_ATTACKED}"
FPR_TARGET_TEXT: str = f"α = {metrics.FPR_TARGET:.1%}"
FPR_TAU_AXIS_TITLE: str = "Próg τ (BER)"
FPR_AXIS_TITLE: str = "FPR"
FPR_COUNT_HELP: str = f"Liczba obrazów nieznakowanych ({storage_mgr.FPR_RESULTS_NAME}) na wariant algorytmu."
FPR_TAU_HELP: str = "Fałszywy alarm: ekstrakcja z obrazu nieznakowanego daje BER ≤ τ (próg BER po ataku, metrics.BER_MAX_ATTACKED)."
FPR_TARGET_HELP: str = "Docelowy FPR dla TPR@FPR i progu dwumianowego (WAVES: TPR@0.1%FPR)."
FPR_NO_TPR_TEXT: str = (
    f"TPR@FPR wymaga {storage_mgr.RESULTS_NAME} w tej samej sesji: przełącznik „Dołącz benchmark z listą ataków” "
    "planu „Analiza FPR” w zakładce Lab albo CLI benchmark --fpr."
)
FPR_AXIS_MARGIN: float = 0.05
BINOMIAL_LINE_COLOR: str = "gray"

SeriesStyles = tuple[dict[str, str], dict[str, int]]


@dataclass(frozen=True)
class ChartContext:
    """Ustawienia kafelka scenariusza z „Konfiguracji wykresów”: sesja, metryka odporności, obraz macierzy znaków, klucz."""

    session: Path
    metric: str
    image: str | None
    key: str


@dataclass(frozen=True)
class ChartSelection:
    """Wybór „Konfiguracji wykresów”: widok, warianty wtyczek, nazwy ataków, metryka i obraz macierzy znaków."""

    view: str
    series: tuple[report_mgr.SeriesKey, ...]
    attacks: tuple[str, ...]
    metric: str
    image: str | None


def render() -> None:
    """Źródło wyników z konfiguracją sesji i zestawieniem z drugą sesją, pasek KPI, kafelki scenariuszy i raport zbiorczy."""
    actions = ui.page_header(
        "Analiza statystyczna",
        "Podgląd wyników wybranej sesji: konfiguracja z manifest.json, kafelki scenariuszy i raport zbiorczy "
        "(średnia ± odchylenie, 95% CI, n) z results.csv; badania planuje i uruchamia zakładka Lab.",
    )
    _apply_queries()
    notices = st.container()
    session, second = _render_source()
    if second is not None:
        _render_session_comparison(session, second)

    results = ui.session_results(session)
    has_fpr = storage_mgr.fpr_results_path(session).is_file()
    if results is None and has_fpr:
        _render_fpr(session, None)
    elif results is None:
        with ui.tile(ui.TILE_NEUTRAL, "analysis-empty"):
            st.info(
                f"Brak {storage_mgr.RESULTS_NAME} i {storage_mgr.FPR_RESULTS_NAME} w wybranej sesji – zaplanuj i uruchom "
                "analizę w zakładce Lab."
            )
            ui.stage_links([ui.StageLink(LAB_PAGE, "Przejdź do zakładki Lab", LAB_PLAN_QUERY, "Otwiera konfigurację analizy.")])
    else:
        _render_kpis(results)
        selection = _render_scenarios(session, results)
        if has_fpr and selection.view == VIEW_COMPARE and selection.series:
            _render_fpr(session, selection.series)
        _render_summary(session, results)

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


def _apply_queries() -> None:
    """Parametr ``session`` przejścia z ``Ekstrakcja`` albo ``Lab`` wybiera slot sesji; stosowany jednorazowo."""
    slot = st.query_params.get(SESSION_QUERY)
    if slot is not None:
        del st.query_params[SESSION_QUERY]
        st.session_state[SOURCE_KEY] = ui.session_slot_label(slot)


def _render_source() -> tuple[Path, Path | None]:
    """Kafelek „Źródło wyników”: slot sesji, jej konfiguracja z ``manifest.json`` i wybór sesji do zestawienia.

    Przełącznik zestawienia z drugą sesją (np. Profil A vs B, ``report --compare``) zmienia wyłącznie
    prezentację: zestawienie czyta pliki ``results.csv`` obu sesji bez wywołań silnika.

    Returns:
        Wybrana sesja oraz sesja porównywana (``None`` przy wyłączonym zestawieniu albo braku sesji 2).
    """
    with ui.tile(ui.TILE_NEUTRAL, "analysis-source"):
        st.subheader("Źródło wyników")
        session = ui.choice_control(
            "Sesja (results.csv)",
            ui.session_choices(),
            SOURCE_KEY,
            help_text="Slot sesji: current (bieżąca), previous (poprzednia) albo saved/<nazwa> (zapisana w zakładce Sesja).",
        )
        ui.session_configuration(session)
        compare = st.toggle(
            "Zestawienie z drugą sesją (np. Profil A vs B)",
            key=COMPARE_TOGGLE_KEY,
            help=(
                "Pojemność, PSNR osadzenia i BER po atakach dwóch sesji o tym samym zbiorze obrazów obok siebie, "
                "bez uruchamiania silnika (CLI report --compare)."
            ),
        )
        second = _comparison_session(session) if compare else None
    return session, second


def _comparison_session(first: Path) -> Path | None:
    """Wybór sesji 2 zestawienia (sloty z ``results.csv`` poza sesją 1); brak którejś sesji – ``st.info`` (W17)."""
    choices = {
        label: path
        for label, path in ui.session_choices().items()
        if path != first and storage_mgr.results_path(path).is_file()
    }
    second = ui.choice_control(
        "Sesja porównywana",
        choices,
        COMPARE_SESSION_KEY,
        help_text="Slot sesji z results.csv (current, previous albo saved/<nazwa>) o tym samym zbiorze obrazów co sesja 1.",
    )
    missing = [] if storage_mgr.results_path(first).is_file() else [f"sesji 1 z {storage_mgr.RESULTS_NAME} („Sesja”)"]
    if second is None:
        missing.append(f"sesji 2 z {storage_mgr.RESULTS_NAME} (zapisz sesję w zakładce Sesja)")
    if not ui.action_ready(missing):
        return None
    return second


def _render_session_comparison(first: Path, second: Path) -> None:
    """Zestawienie dwóch sesji (``gui.md`` §7.6) pod „Źródłem wyników”: odpowiednik CLI i kafelek zestawienia.

    Zestawienie czyta wyłącznie pliki ``results.csv`` obu sesji (``report_mgr.compare_sessions``);
    różne zbiory obrazów – ``st.error`` z treścią ``ValueError``.
    """
    st.caption(f"Odpowiednik CLI: `{ui.CLI_PREFIX} report --session {first.name} --compare {second.name}`")
    with ui.input_errors():
        comparison = _session_comparison(
            str(first),
            storage_mgr.results_path(first).stat().st_mtime_ns,
            str(second),
            storage_mgr.results_path(second).stat().st_mtime_ns,
        )
        _render_comparison(first, second, comparison)


def _slot_label(session: Path) -> str:
    """Etykieta slotu sesji jak na liście „Źródło wyników” (``current``, ``previous``, ``saved/<nazwa>``)."""
    return ui.session_slot_label(session.name)


@st.cache_data(show_spinner=False, max_entries=SCENARIO_CACHE_ENTRIES)
def _session_comparison(first: str, first_mtime_ns: int, second: str, second_mtime_ns: int) -> report_mgr.SessionComparison:
    """``report_mgr.compare_sessions`` dwóch sesji, buforowane po czasach modyfikacji obu ``results.csv``."""
    return report_mgr.compare_sessions(storage_mgr.read_results(Path(first)), storage_mgr.read_results(Path(second)))


def _render_comparison(first: Path, second: Path, comparison: report_mgr.SessionComparison) -> None:
    """Kafelek zestawienia: PSNR osadzenia i BER po atakach obu sesji (wąsy 95% CI) oraz tabele zestawienia."""
    labels = (_slot_label(first), _slot_label(second))
    with ui.tile(ui.TILE_NEUTRAL, "analysis-comparison"):
        st.markdown(f"**{report_mgr.TITLE_COMPARISON}: {labels[0]} vs {labels[1]}**")
        ui.badge_row([_session_badge(number, session) for number, session in enumerate((first, second), start=1)])
        frame = _comparison_frame(comparison.overview, labels)
        quality_column, robustness_column = st.columns(2)
        with quality_column:
            _comparison_chart(frame, "psnr", "analysis-comparison-psnr")
        with robustness_column:
            _comparison_chart(frame, BER_METRIC, "analysis-comparison-ber", COMPARISON_ROBUSTNESS_TITLE)
        st.markdown("**Algorytmy**")
        _comparison_dataframe(comparison.overview, report_mgr.COMPARISON_OVERVIEW_METRICS)
        st.markdown("**Warianty ataku**")
        _comparison_dataframe(comparison.attacks, report_mgr.COMPARISON_ATTACK_METRICS)
        st.caption(report_mgr.COMPARISON_LEGEND)


def _session_badge(number: int, session: Path) -> ui.Badge:
    manifest = storage_mgr.read_manifest(session)
    return (
        f"Sesja {number}: {_slot_label(session)} · profil {manifest['profile']}",
        "gray",
        f"ładunek: {ui.format_payload(manifest['payload'])}; obrazy: {len(manifest['images'])}; utworzona: {manifest['created']}",
    )


def _comparison_frame(overview: pd.DataFrame, labels: Sequence[str]) -> pd.DataFrame:
    """Postać długa ``overview``: wiersz na wariant algorytmu × sesję ze średnią i wąsami 95% CI PSNR i BER."""
    parts = []
    for suffix, label in zip((report_mgr.FIRST_SUFFIX, report_mgr.SECOND_SUFFIX), labels, strict=True):
        part = pd.DataFrame(
            {
                SERIES_COLUMN: overview[report_mgr.PLUGIN_LABEL_COLUMN],
                SESSION_COLUMN: label,
                "capacity_bits": overview[f"capacity_bits{suffix}"],
                metrics.SUMMARY_COUNT_COLUMN: overview[f"{metrics.SUMMARY_COUNT_COLUMN}{suffix}"],
            }
        )
        for metric in report_mgr.COMPARISON_INTERVAL_METRICS:
            for column_suffix in (report_mgr.MEAN_SUFFIX, report_mgr.CI_LOW_SUFFIX, report_mgr.CI_HIGH_SUFFIX):
                part[f"{metric}{column_suffix}"] = overview[f"{metric}{column_suffix}{suffix}"].astype(float)
            lower, upper = report_mgr.confidence_whiskers(part, metric)
            part[f"{metric}{CI_MINUS_SUFFIX}"] = lower
            part[f"{metric}{CI_PLUS_SUFFIX}"] = upper
        parts.append(part)
    return pd.concat(parts, ignore_index=True)


def _comparison_chart(frame: pd.DataFrame, metric: str, key: str, y_title: str | None = None) -> None:
    """Słupkowy zgrupowany: oś X algorytm, słupki – sesje, wąsy – 95% CI po obrazach."""
    figure = px.bar(
        frame,
        x=SERIES_COLUMN,
        y=f"{metric}{report_mgr.MEAN_SUFFIX}",
        color=SESSION_COLUMN,
        barmode="group",
        category_orders={SERIES_COLUMN: list(dict.fromkeys(frame[SERIES_COLUMN]))},
        error_y=f"{metric}{CI_PLUS_SUFFIX}",
        error_y_minus=f"{metric}{CI_MINUS_SUFFIX}",
        hover_data={
            "capacity_bits": True,
            metrics.SUMMARY_COUNT_COLUMN: True,
            f"{metric}{report_mgr.CI_LOW_SUFFIX}": ":.4f",
            f"{metric}{report_mgr.CI_HIGH_SUFFIX}": ":.4f",
            f"{metric}{CI_PLUS_SUFFIX}": False,
            f"{metric}{CI_MINUS_SUFFIX}": False,
        },
    )
    figure.update_layout(legend_title_text="Sesja")
    thresholds = report_mgr.ATTACKED_BER_THRESHOLDS if metric == BER_METRIC else None
    _show_chart(figure, SERIES_AXIS_TITLE, metric, key, y_title=y_title, thresholds=thresholds)


def _comparison_dataframe(table: pd.DataFrame, measures: Sequence[str]) -> None:
    """Tabela zestawienia (te same komórki co CLI ``report --compare``) z nazwami algorytmów, w jednej linii."""
    text = report_mgr.format_comparison(table, measures, line_separator=" · ")
    st.dataframe(report_mgr.with_plugin_names(text), hide_index=True)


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


def _render_chart_configuration(results: pd.DataFrame, labels: Mapping[report_mgr.SeriesKey, str]) -> ChartSelection:
    """Kafelek „Konfiguracja wykresów” (``gui.md`` §7.6): widok, filtr algorytmów i ataków, metryka, obraz macierzy znaków.

    Filtry startują od wszystkich pozycji; klucze zależą od listy opcji, więc nowa sesja albo nowe
    wyniki zaczynają od pełnego wyboru. Wiersze ``none`` wybranych algorytmów zostają zawsze.
    """
    series_options = report_mgr.series_keys(results)
    attack_options = report_mgr.attack_names(results)
    images = sorted(results["image"].unique())
    with ui.tile(ui.TILE_NEUTRAL, "analysis-chart-configuration"):
        st.subheader("Konfiguracja wykresów")
        view_column, metric_column = st.columns(2)
        with view_column:
            view = st.segmented_control(
                "Widok", CHART_VIEWS, default=VIEW_COMPARE, required=True, key=CHART_VIEW_KEY, help=VIEW_HELP
            )
            st.caption(VIEW_DESCRIPTIONS[view])
        with metric_column:
            metric = st.segmented_control(
                "Metryka odporności",
                tuple(ROBUSTNESS_METRICS),
                format_func=ROBUSTNESS_METRICS.get,
                default=next(iter(ROBUSTNESS_METRICS)),
                required=True,
                key=METRIC_KEY,
                help="Oś Y kafelków odporności na atak, degradacji obrazu po ataku i przebiegu parametru ataku.",
            )
        multi_image = len(images) > 1
        series_column, attack_column, *image_column = st.columns(3 if multi_image else 2)
        with series_column:
            series = st.multiselect(
                "Algorytmy",
                series_options,
                default=series_options,
                format_func=labels.get,
                key=ui.options_key(CHART_SERIES_KEY, series_options),
                help="Warianty algorytmów na wykresach (ten sam algorytm z innymi params to osobny wariant).",
            )
        with attack_column:
            attacks = st.multiselect(
                "Ataki",
                attack_options,
                default=attack_options,
                key=ui.options_key(CHART_ATTACKS_KEY, attack_options),
                help=f"Nazwy ataków (kaskada – nazwa z +) na wykresach; wariant {metrics.NO_ATTACK} pozostaje zawsze.",
            )
        image = images[0] if images else None
        if multi_image:
            with image_column[0]:
                image = _mark_image_control(images)
    return ChartSelection(view, tuple(series), tuple(attacks), metric, image)


def _mark_image_control(images: Sequence[str]) -> str:
    """Obraz macierzy znaków odzyskanych – lista wyboru sesji wieloobrazowej (trzecia kolumna filtrów)."""
    if st.session_state.get(CHART_IMAGE_KEY) not in images:
        st.session_state.pop(CHART_IMAGE_KEY, None)
    return st.selectbox(
        "Obraz macierzy znaków",
        images,
        key=CHART_IMAGE_KEY,
        help="Obraz źródłowy, którego znaki odzyskane (3_extracted/) pokazuje kafelek „Znaki odzyskane: algorytm × atak”.",
    )


def _render_scenarios(session: Path, results: pd.DataFrame) -> ChartSelection:
    """„Konfiguracja wykresów” i kafelek każdego scenariusza wybranego widoku w kolejności tabeli ``gui.md`` §8.

    Returns:
        Wybór „Konfiguracji wykresów” (widok i warianty algorytmów obowiązują też kafelek planu FPR).
    """
    labels = report_mgr.series_labels(results)
    selection = _render_chart_configuration(results, labels)
    if not selection.series:
        with ui.tile(ui.TILE_NEUTRAL, "analysis-no-series"):
            st.info("Brak wybranych algorytmów – zaznacz co najmniej jeden w „Konfiguracji wykresów” (pole „Algorytmy”).")
        return selection
    scenarios = [
        (scenario, table)
        for scenario, table in _session_scenarios(session, selection)
        if scenario.kind in VIEW_SCENARIOS[selection.view]
    ]
    if selection.view == VIEW_PARAMETER and not any(scenario.kind in SWEEP_SCENARIOS for scenario, _ in scenarios):
        with ui.tile(ui.TILE_NEUTRAL, "analysis-no-sweep"):
            st.info(
                f"Wybrane wyniki nie zawierają przebiegu parametru (co najmniej {report_mgr.MIN_SWEEP_VALUES} wartości "
                "parametru ataku albo algorytmu) – uruchom plan „Odporność w funkcji parametru ataku” albo „Kompromis "
                "parametr wtyczki – jakość” w zakładce Lab."
            )
    for index, (scenario, table) in enumerate(scenarios):
        context = ChartContext(session, selection.metric, selection.image, f"analysis-scenario-{index}")
        _render_scenario(scenario, table, labels, context)
    return selection


def _session_scenarios(session: Path, selection: ChartSelection) -> list[tuple[report_mgr.Scenario, pd.DataFrame]]:
    path = storage_mgr.results_path(session)
    return _scenario_tables(str(session), path.stat().st_mtime_ns, selection.series, selection.attacks)


@st.cache_data(show_spinner=False, max_entries=SCENARIO_CACHE_ENTRIES)
def _scenario_tables(
    session: str, mtime_ns: int, series: tuple[report_mgr.SeriesKey, ...], attacks: tuple[str, ...]
) -> list[tuple[report_mgr.Scenario, pd.DataFrame]]:
    """Scenariusze ``detect_scenarios`` wyników ``select_results`` z tabelami ``scenario_table``.

    Buforowane po czasie modyfikacji ``results.csv`` i wyborze wariantów wtyczek oraz ataków.
    """
    results = report_mgr.select_results(storage_mgr.read_results(Path(session)), series, attacks)
    return [(scenario, report_mgr.scenario_table(results, scenario)) for scenario in report_mgr.detect_scenarios(results)]


def _render_scenario(
    scenario: report_mgr.Scenario, table: pd.DataFrame, labels: Mapping[report_mgr.SeriesKey, str], context: ChartContext
) -> None:
    """Kafelek scenariusza (``gui.md`` §8): tytuł-zdanie, chipy, wykres Plotly i zwinięta tabela scenariusza."""
    frame = _chart_frame(table, labels)
    with ui.tile(ui.TILE_NEUTRAL, context.key):
        st.markdown(f"**{report_mgr.scenario_title(scenario, context.metric)}**")
        ui.badge_row(_scenario_badges(scenario, table, context))
        if frame.empty:
            st.caption("Brak wierszy scenariusza.")
        else:
            SCENARIO_CHARTS[scenario.kind](frame, scenario, context)
        with st.expander("Tabela scenariusza"):
            _scenario_dataframe(frame, table)


def _chart_frame(table: pd.DataFrame, labels: Mapping[report_mgr.SeriesKey, str]) -> pd.DataFrame:
    """Tabela scenariusza z etykietami do wyświetlenia i długościami wąsów min–max i 95% CI (``report_mgr``).

    Etykiety serii pochodzą z całego ``results.csv`` sesji (``report_mgr.series_labels``), więc filtr
    algorytmów nie zmienia etykiet.
    """
    frame = table.assign(
        **{
            SERIES_COLUMN: [
                labels.get((plugin, params), ui.plugin_label(plugin)) for plugin, params in zip(table["plugin"], table["params"])
            ],
            PLUGIN_NAME_COLUMN: ui.plugin_labels(table[ui.PLUGIN_COLUMN]),
        }
    )
    if "attack" in table.columns:
        frame[ATTACK_COLUMN] = [ui.attack_label(row) for row in table[["attack", "attack_params"]].to_dict("records")]
    for metric in metrics.SUMMARY_VALUE_COLUMNS:
        if f"{metric}{report_mgr.MIN_SUFFIX}" in table.columns:
            lower, upper = report_mgr.whiskers(table, metric)
            frame[f"{metric}{WHISKER_MINUS_SUFFIX}"] = lower
            frame[f"{metric}{WHISKER_PLUS_SUFFIX}"] = upper
        if f"{metric}{report_mgr.CI_LOW_SUFFIX}" in table.columns:
            lower, upper = report_mgr.confidence_whiskers(table, metric)
            frame[f"{metric}{CI_MINUS_SUFFIX}"] = lower
            frame[f"{metric}{CI_PLUS_SUFFIX}"] = upper
    return frame


def _scenario_badges(scenario: report_mgr.Scenario, table: pd.DataFrame, context: ChartContext) -> list[ui.Badge]:
    """Chipy kafelka: metryki, algorytmy (z dymkiem opisu), liczebność ``n`` albo obraz macierzy znaków."""
    shown_metrics = {
        report_mgr.SCENARIO_ROBUSTNESS: (context.metric,),
        report_mgr.SCENARIO_DEGRADATION: (ATTACK_QUALITY_METRIC, context.metric),
        report_mgr.SCENARIO_ATTACK_PARAM: (context.metric, ATTACK_QUALITY_METRIC),
        report_mgr.SCENARIO_MARKS: (BER_METRIC,),
    }.get(scenario.kind, scenario.metrics)
    badges: list[ui.Badge] = [(report_mgr.METRIC_AXIS_TITLES[name], "gray") for name in shown_metrics]
    badges.extend(ui.plugin_chip(plugin) for plugin in dict.fromkeys(table[ui.PLUGIN_COLUMN]))
    if scenario.kind == report_mgr.SCENARIO_MARKS:
        if context.image is not None:
            badges.append((f"Obraz: {context.image}", "gray"))
        return badges
    if scenario.kind == report_mgr.SCENARIO_TRADEOFF:
        if not table.empty:
            families = report_mgr.tradeoff_families(table)
            pooled = report_mgr.format_count_range(families[metrics.SUMMARY_COUNT_COLUMN])
            badges.append((f"{metrics.SUMMARY_COUNT_COLUMN} = {pooled}", "gray", POOLED_COUNT_HELP))
            badges.extend((chip, "gray", ATTACK_COUNT_HELP) for chip in report_mgr.family_category_chips(families))
        return badges
    counts = table[metrics.SUMMARY_COUNT_COLUMN]
    if not counts.empty:
        badges.append((f"{metrics.SUMMARY_COUNT_COLUMN} = {report_mgr.format_count_range(counts)}", "gray", COUNT_HELP))
    return badges


def _quality_chart(frame: pd.DataFrame, scenario: report_mgr.Scenario, context: ChartContext) -> None:
    _series_bar_pair(frame, QUALITY_METRICS, context.key)


def _timing_chart(frame: pd.DataFrame, scenario: report_mgr.Scenario, context: ChartContext) -> None:
    _series_bar_pair(frame, TIMING_METRICS, context.key)


def _series_bar_pair(frame: pd.DataFrame, value_metrics: Sequence[str], key: str) -> None:
    """Dwa wykresy słupkowe obok siebie: oś X algorytm (z parametrami wariantu), wąsy min–max."""
    colors, variants = _series_styles(frame)
    for column, value_metric in zip(st.columns(len(value_metrics)), value_metrics, strict=True):
        figure = px.bar(
            frame,
            x=SERIES_COLUMN,
            y=f"{value_metric}{report_mgr.MEAN_SUFFIX}",
            color=SERIES_COLUMN,
            color_discrete_map=colors,
            pattern_shape=SERIES_COLUMN,
            pattern_shape_map=_patterns(variants),
            category_orders={SERIES_COLUMN: list(colors)},
            hover_data=_hover_data(value_metric),
            **_whisker_arguments(value_metric),
        )
        figure.update_layout(showlegend=False)
        with column:
            _show_chart(figure, SERIES_AXIS_TITLE, value_metric, f"{key}-{value_metric}")


def _robustness_chart(frame: pd.DataFrame, scenario: report_mgr.Scenario, context: ChartContext) -> None:
    """Słupkowy zgrupowany: oś X wariant ataku, serie = algorytmy na jednym wykresie, wąsy min–max."""
    colors, variants = _series_styles(frame)
    figure = px.bar(
        frame,
        x=ATTACK_COLUMN,
        y=f"{context.metric}{report_mgr.MEAN_SUFFIX}",
        color=SERIES_COLUMN,
        color_discrete_map=colors,
        pattern_shape=SERIES_COLUMN,
        pattern_shape_map=_patterns(variants),
        barmode="group",
        category_orders={ATTACK_COLUMN: list(dict.fromkeys(frame[ATTACK_COLUMN])), SERIES_COLUMN: list(colors)},
        hover_data=_hover_data(context.metric),
        **_whisker_arguments(context.metric),
    )
    figure.update_layout(legend_title_text=SERIES_AXIS_TITLE)
    _show_chart(figure, ATTACK_AXIS_TITLE, context.metric, context.key)


def _degradation_chart(frame: pd.DataFrame, scenario: report_mgr.Scenario, context: ChartContext) -> None:
    """Metryka odporności w funkcji PSNR po ataku: osobne panele sygnałowe/DL i geometryczne, skala ciągła w sweepie."""
    groups = report_mgr.degradation_groups(frame)
    if not groups:
        return
    sweep = report_mgr.degradation_numeric_sweep(frame)
    series_colors = report_mgr.degradation_series_colors(frame, label_column=SERIES_COLUMN)
    symbols = {
        attack: ATTACK_SYMBOLS[index % len(ATTACK_SYMBOLS)] for index, attack in enumerate(report_mgr.attack_names(frame))
    }
    columns = st.columns(len(groups)) if len(groups) > 1 else [st.container()]
    for index, (column, (group_title, group_frame)) in enumerate(zip(columns, groups, strict=True)):
        with column:
            if len(groups) > 1:
                st.caption(f"**{group_title}**")
            if sweep is not None:
                figure = _degradation_sweep_figure(group_frame, context.metric, sweep, symbols)
            else:
                figure = _degradation_series_figure(group_frame, context.metric, series_colors, symbols)
            attacked_only = report_mgr.ATTACKED_BER_THRESHOLDS if context.metric == BER_METRIC else None
            _show_chart(
                figure,
                report_mgr.METRIC_AXIS_TITLES[ATTACK_QUALITY_METRIC],
                context.metric,
                f"{context.key}-{index}",
                thresholds=attacked_only,
                height=DEGRADATION_SWEEP_HEIGHT if sweep is not None else CHART_HEIGHT,
            )
    if sweep is not None:
        st.caption(report_mgr.degradation_sweep_note(sweep))
    note = report_mgr.geometric_note(frame["attack"])
    if note:
        st.caption(note)


def _degradation_series_figure(
    frame: pd.DataFrame,
    metric: str,
    colors: Mapping[str, str],
    symbols: Mapping[str, str],
) -> go.Figure:
    """Panel degradacji dla wielu wtyczek lub wariantów nieliczbowych: kolor – wariant wtyczki, znacznik – atak."""
    x_column = f"{ATTACK_QUALITY_METRIC}{report_mgr.MEAN_SUFFIX}"
    y_column = f"{metric}{report_mgr.MEAN_SUFFIX}"
    figure = go.Figure()
    legend_shown: set[str] = set()
    for (series, attack), points in frame.groupby([SERIES_COLUMN, "attack"], sort=False):
        ordered = points.sort_values(x_column)
        figure.add_trace(
            go.Scatter(
                x=ordered[x_column],
                y=ordered[y_column],
                error_y=_trace_whiskers(ordered, metric),
                mode="lines+markers" if len(ordered) > 1 else "markers",
                marker={"symbol": symbols[str(attack)], "color": colors[series], "size": 9},
                line={"color": colors[series]},
                name=series,
                legendgroup=series,
                showlegend=series not in legend_shown,
                customdata=ordered[[ATTACK_COLUMN, metrics.SUMMARY_COUNT_COLUMN]].to_numpy(),
                hovertemplate=(
                    f"{series}<br>%{{customdata[0]}}<br>{report_mgr.METRIC_AXIS_TITLES[ATTACK_QUALITY_METRIC]}: %{{x:.2f}}"
                    f"<br>{ROBUSTNESS_METRICS[metric]}: %{{y:.4f}}<br>{metrics.SUMMARY_COUNT_COLUMN}: %{{customdata[1]}}"
                    "<extra></extra>"
                ),
            )
        )
        legend_shown.add(series)
    for position, attack in enumerate(report_mgr.attack_names(frame)):
        figure.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="markers",
                marker={"symbol": symbols[attack], "color": THRESHOLD_LINE_COLOR, "size": 9},
                name=attack,
                legendgroup=ATTACK_LEGEND_TITLE,
                legendgrouptitle_text=ATTACK_LEGEND_TITLE if position == 0 else None,
            )
        )
    return figure


def _degradation_sweep_figure(
    frame: pd.DataFrame,
    metric: str,
    sweep: report_mgr.DegradationNumericSweep,
    symbols: Mapping[str, str],
) -> go.Figure:
    """Panel degradacji dla przebiegu jednego parametru liczbowego wtyczki: ciągła skala kolorów i pasek kolorów."""
    x_column = f"{ATTACK_QUALITY_METRIC}{report_mgr.MEAN_SUFFIX}"
    y_column = f"{metric}{report_mgr.MEAN_SUFFIX}"
    figure = go.Figure()
    colorbar_shown = False
    for (attack, _attack_display), points in frame.groupby(["attack", ATTACK_COLUMN], sort=False):
        ordered = points.assign(_param_value=points["params"].map(sweep.values_by_params)).sort_values("_param_value", kind="stable")
        marker: dict[str, Any] = {
            "symbol": symbols[str(attack)],
            "size": 10,
            "color": ordered["_param_value"],
            "colorscale": report_mgr.DEGRADATION_COLOR_SCALE,
            "cmin": sweep.min_value,
            "cmax": sweep.max_value,
            "showscale": not colorbar_shown,
            "line": {"color": DEGRADATION_MARKER_BORDER_COLOR, "width": 0.7},
        }
        if not colorbar_shown:
            marker["colorbar"] = {"title": {"text": sweep.param_name}, "thickness": 14, "x": 1.02}
            colorbar_shown = True
        figure.add_trace(
            go.Scatter(
                x=ordered[x_column],
                y=ordered[y_column],
                error_y=_trace_whiskers(ordered, metric),
                mode="lines+markers" if len(ordered) > 1 else "markers",
                marker=marker,
                line={"color": DEGRADATION_SWEEP_LINE_COLOR, "width": 1.3},
                name=str(attack),
                legendgroup=str(attack),
                showlegend=False,
                customdata=ordered[[SERIES_COLUMN, ATTACK_COLUMN, metrics.SUMMARY_COUNT_COLUMN]].to_numpy(),
                hovertemplate=(
                    f"%{{customdata[0]}}<br>%{{customdata[1]}}"
                    f"<br>{report_mgr.METRIC_AXIS_TITLES[ATTACK_QUALITY_METRIC]}: %{{x:.2f}}"
                    f"<br>{ROBUSTNESS_METRICS[metric]}: %{{y:.4f}}<br>{metrics.SUMMARY_COUNT_COLUMN}: %{{customdata[2]}}"
                    "<extra></extra>"
                ),
            )
        )
    for attack in report_mgr.attack_names(frame):
        figure.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="markers",
                marker={"symbol": symbols[attack], "color": DEGRADATION_LEGEND_MARKER_COLOR, "size": 9},
                name=attack,
                legendgroup=attack,
                showlegend=True,
            )
        )
    figure.update_layout(
        legend={
            "orientation": "h",
            "yanchor": "top",
            "y": -0.26,
            "xanchor": "left",
            "x": 0.0,
            "title": {"text": f"{ATTACK_LEGEND_TITLE}: "},
        }
    )
    return figure


def _tradeoff_chart(frame: pd.DataFrame, scenario: report_mgr.Scenario, context: ChartContext) -> None:
    """BER po atakach (równe ważenie kategorii w obrębie rodziny) w funkcji PSNR osadzenia; wąsy – 95% CI po obrazach.

    Seria na algorytm × rodzinę ataków (``report_mgr.tradeoff_families``): kolor – algorytm, znacznik i linia –
    rodzina (ataki klasyczne, ataki DL). Warianty jednego algorytmu w obrębie rodziny są połączone linią; dymek
    podaje też rozrzut między kategoriami ataków rodziny.
    """
    quality_metric, robustness_metric = scenario.metrics
    x_column = f"{quality_metric}{report_mgr.MEAN_SUFFIX}"
    families = report_mgr.tradeoff_families(frame)
    lower, upper = report_mgr.confidence_whiskers(families, robustness_metric)
    families = families.assign(
        **{
            f"{robustness_metric}{CI_MINUS_SUFFIX}": lower,
            f"{robustness_metric}{CI_PLUS_SUFFIX}": upper,
            FAMILY_SERIES_COLUMN: [
                report_mgr.family_series_label(name, family)
                for name, family in zip(families[PLUGIN_NAME_COLUMN], families[report_mgr.FAMILY_COLUMN])
            ],
        }
    )
    ordered = families.sort_values([PLUGIN_NAME_COLUMN, report_mgr.FAMILY_COLUMN, x_column], key=_plugin_name_rank(families), kind="stable")
    colors = dict(zip(ordered[FAMILY_SERIES_COLUMN], map(report_mgr.plugin_color, ordered[ui.PLUGIN_COLUMN])))
    family_of = dict(zip(ordered[FAMILY_SERIES_COLUMN], ordered[report_mgr.FAMILY_COLUMN]))
    spread = {
        f"{robustness_metric}{suffix}": f":.{metrics.METRIC_DECIMALS[robustness_metric]}f"
        for suffix in report_mgr.ATTACK_SPREAD_SUFFIXES
    }
    figure = px.line(
        ordered,
        x=x_column,
        y=f"{robustness_metric}{report_mgr.MEAN_SUFFIX}",
        color=FAMILY_SERIES_COLUMN,
        color_discrete_map=colors,
        markers=True,
        hover_name=SERIES_COLUMN,
        hover_data={
            **_hover_data(robustness_metric, confidence_whiskers=True),
            **_hover_data(quality_metric, confidence_whiskers=True),
            **spread,
            report_mgr.ATTACK_COUNT_COLUMN: True,
            report_mgr.FAMILY_LABEL_COLUMN: True,
            FAMILY_SERIES_COLUMN: False,
        },
        error_x=f"{quality_metric}{CI_PLUS_SUFFIX}",
        error_x_minus=f"{quality_metric}{CI_MINUS_SUFFIX}",
        error_y=f"{robustness_metric}{CI_PLUS_SUFFIX}",
        error_y_minus=f"{robustness_metric}{CI_MINUS_SUFFIX}",
    )
    figure.for_each_trace(
        lambda trace: trace.update(
            marker_symbol=FAMILY_SYMBOLS[family_of[trace.name]], line_dash=FAMILY_LINE_DASHES[family_of[trace.name]]
        )
    )
    figure.update_layout(legend_title_text=FAMILY_LEGEND_TITLE)
    psnr_threshold = report_mgr.METRIC_THRESHOLDS[quality_metric][0]
    figure.add_vline(
        x=psnr_threshold.value,
        line_dash=THRESHOLD_LINE_DASH,
        line_color=THRESHOLD_LINE_COLOR,
        annotation_text=psnr_threshold.label,
        annotation_position="top right",
    )
    _show_chart(
        figure,
        report_mgr.METRIC_AXIS_TITLES[quality_metric],
        robustness_metric,
        context.key,
        thresholds=report_mgr.ATTACKED_BER_THRESHOLDS,
    )


def _attack_param_chart(frame: pd.DataFrame, scenario: report_mgr.Scenario, context: ChartContext) -> None:
    """Dwa liniowe w funkcji parametru ataku: wybrana metryka odporności i PSNR po ataku (siła ataku)."""
    axis_title = ui.attack_param_texts(str(scenario.attack), str(scenario.param))[0]
    robustness_column, quality_column = st.columns(2)
    with robustness_column:
        _show_chart(_series_line(frame, context.metric), axis_title, context.metric, f"{context.key}-robustness")
    with quality_column:
        if report_mgr.has_values(frame, f"{ATTACK_QUALITY_METRIC}{report_mgr.MEAN_SUFFIX}"):
            figure = _series_line(frame, ATTACK_QUALITY_METRIC)
            _show_chart(figure, axis_title, ATTACK_QUALITY_METRIC, f"{context.key}-attack-quality")
        else:
            st.caption(
                f"Brak {ATTACK_QUALITY_METRIC} w {storage_mgr.RESULTS_NAME} – sesja zapisana przed dodaniem kolumny "
                "(wiersze starszych sesji mają wartość pustą)."
            )


def _plugin_param_chart(frame: pd.DataFrame, scenario: report_mgr.Scenario, context: ChartContext) -> None:
    """PSNR i SSIM (wiersze ``none``) oraz BER i NCC (seria na każdy wariant ataku) w funkcji parametru wtyczki."""
    axis_title = ui.plugin_param_title(str(scenario.plugin), str(scenario.param))
    unattacked = frame[frame["attack"] == metrics.NO_ATTACK]
    colors = {name: report_mgr.plugin_color(plugin) for plugin, name in zip(frame[ui.PLUGIN_COLUMN], frame[PLUGIN_NAME_COLUMN])}
    for column, metric in zip(st.columns(2), report_mgr.PLUGIN_SWEEP_QUALITY_METRICS, strict=True):
        # Każda wartość parametru to osobny wariant (seria), więc linię przebiegu wyznacza nazwa algorytmu.
        figure = px.line(
            unattacked,
            x=report_mgr.VALUE_COLUMN,
            y=f"{metric}{report_mgr.MEAN_SUFFIX}",
            color=PLUGIN_NAME_COLUMN,
            color_discrete_map=colors,
            markers=True,
            hover_data={**_hover_data(metric), SERIES_COLUMN: True},
            **_whisker_arguments(metric),
        )
        figure.update_layout(legend_title_text=SERIES_AXIS_TITLE)
        with column:
            _show_chart(figure, axis_title, metric, f"{context.key}-{metric}")
    for column, metric in zip(st.columns(2), report_mgr.PLUGIN_SWEEP_ROBUSTNESS_METRICS, strict=True):
        figure = px.line(
            frame,
            x=report_mgr.VALUE_COLUMN,
            y=f"{metric}{report_mgr.MEAN_SUFFIX}",
            color=ATTACK_COLUMN,
            markers=True,
            category_orders={ATTACK_COLUMN: list(dict.fromkeys(frame[ATTACK_COLUMN]))},
            hover_data={**_hover_data(metric), SERIES_COLUMN: True},
            **_whisker_arguments(metric),
        )
        figure.update_layout(legend_title_text=ATTACK_AXIS_TITLE)
        with column:
            _show_chart(figure, axis_title, metric, f"{context.key}-{metric}")


def _ber_matrix_chart(frame: pd.DataFrame, scenario: report_mgr.Scenario, context: ChartContext) -> None:
    """Mapa ciepła średniego BER: wiersze algorytmy, kolumny warianty ataku (z ``none``), skala od 0 do odczytu losowego."""
    series = list(dict.fromkeys(frame[SERIES_COLUMN]))
    attacks = list(dict.fromkeys(frame.sort_values("attack", key=report_mgr.attack_rank, kind="stable")[ATTACK_COLUMN]))
    means = _matrix(frame, f"{BER_METRIC}{report_mgr.MEAN_SUFFIX}", series, attacks)
    shares = _matrix(frame, report_mgr.PASSED_SHARE_COLUMN, series, attacks)
    counts = _matrix(frame, metrics.SUMMARY_COUNT_COLUMN, series, attacks)
    decimals = metrics.METRIC_DECIMALS[BER_METRIC]
    figure = go.Figure(
        go.Heatmap(
            z=means.to_numpy(dtype=float),
            x=attacks,
            y=series,
            zmin=0.0,
            zmax=metrics.RANDOM_GUESS_BER,
            colorscale=[list(stop) for stop in BER_MATRIX_COLOR_SCALE],
            text=means.map(lambda value: ui.format_metric(BER_METRIC, value)).to_numpy(),
            texttemplate="%{text}",
            customdata=np.dstack([shares.to_numpy(dtype=float), counts.to_numpy(dtype=float)]),
            hovertemplate=(
                f"{SERIES_AXIS_TITLE}: %{{y}}<br>{ATTACK_AXIS_TITLE}: %{{x}}<br>Średni BER: %{{z:.{decimals}f}}"
                f"<br>{PASSED_SHARE_TITLE}: %{{customdata[0]:.{PASSED_SHARE_DECIMALS}f}}"
                f"<br>{metrics.SUMMARY_COUNT_COLUMN}: %{{customdata[1]}}<extra></extra>"
            ),
            colorbar={"title": {"text": f"Średni BER (0 – {metrics.RANDOM_GUESS_BER})"}},
        )
    )
    figure.update_yaxes(autorange="reversed")
    _show_chart(figure, ATTACK_AXIS_TITLE, None, context.key, y_title=SERIES_AXIS_TITLE)


def _matrix(frame: pd.DataFrame, values: str, rows: Sequence[str], columns: Sequence[str]) -> pd.DataFrame:
    pivot = frame.pivot_table(index=SERIES_COLUMN, columns=ATTACK_COLUMN, values=values, aggfunc="first")
    return pivot.reindex(index=list(rows), columns=list(columns))


def _marks_chart(frame: pd.DataFrame, scenario: report_mgr.Scenario, context: ChartContext) -> None:
    """Siatka znaków odzyskanych obrazu z „Konfiguracji wykresów”: wiersz na algorytm, komórka na wariant ataku."""
    images = list(dict.fromkeys(frame[report_mgr.IMAGE_COLUMN]))
    image = context.image if context.image in images else images[0]
    rows = frame[frame[report_mgr.IMAGE_COLUMN] == image]
    grid_columns = _mark_grid_columns(rows)
    _reference_mark_row(context.session, image, grid_columns)
    for series, points in rows.groupby(SERIES_COLUMN, sort=False):
        ui.badge_row([(str(series), "blue")])
        records = points.sort_values("attack", key=report_mgr.attack_rank, kind="stable").to_dict("records")
        for start in range(0, len(records), grid_columns):
            for column, row in zip(st.columns(grid_columns), records[start : start + grid_columns]):
                with column:
                    _recovered_mark_cell(context.session, row)


def _mark_grid_columns(rows: pd.DataFrame) -> int:
    """Liczba kolumn siatki znaków: najwięcej wariantów ataku jednego algorytmu, najwyżej ``MARK_GRID_COLUMNS``."""
    variants = rows.groupby(SERIES_COLUMN, sort=False).size()
    return min(MARK_GRID_COLUMNS, max(1, int(variants.max()) if not variants.empty else 1))


def _reference_mark_row(session: Path, image: str, grid_columns: int) -> None:
    """Znak wzorcowy obrazu (``ui.reference_mark``) w pierwszej komórce siatki o ``grid_columns`` kolumnach."""
    with st.columns(grid_columns)[0]:
        try:
            mark, source = ui.reference_mark(storage_mgr.read_manifest(session), image)
        except (OSError, ValueError, KeyError):
            st.caption(f"{ui.ROLE_REFERENCE_MARK}: brak pliku logo")
            return
        st.image(mark, width="stretch")
        st.caption(ui.ROLE_REFERENCE_MARK, help=source)


def _recovered_mark_cell(session: Path, row: Mapping[str, Any]) -> None:
    path = report_mgr.recovered_mark_path(session, row)
    if path.is_file():
        st.image(ui.session_logo(path, MARK_GRID_SIZE), width="stretch")
    else:
        st.caption("Brak obrazu")
    caption = f"{row[ATTACK_COLUMN]} · BER {ui.format_metric(BER_METRIC, row[BER_METRIC])}"
    st.caption(caption, help=f"{ui.ROLE_RECOVERED_MARK}: {ui.display_path(path)}")


def _series_line(frame: pd.DataFrame, value_metric: str) -> go.Figure:
    colors, variants = _series_styles(frame)
    figure = px.line(
        frame,
        x=report_mgr.VALUE_COLUMN,
        y=f"{value_metric}{report_mgr.MEAN_SUFFIX}",
        color=SERIES_COLUMN,
        color_discrete_map=colors,
        symbol=SERIES_COLUMN,
        symbol_map={label: VARIANT_SYMBOLS[variant % len(VARIANT_SYMBOLS)] for label, variant in variants.items()},
        markers=True,
        category_orders={SERIES_COLUMN: list(colors)},
        hover_data=_hover_data(value_metric),
        **_whisker_arguments(value_metric),
    )
    figure.update_layout(legend_title_text=SERIES_AXIS_TITLE)
    return figure


def _whisker_arguments(metric: str) -> dict[str, str]:
    """Argumenty ``error_y`` Plotly Express: wąsy min–max zamiast odchylenia (BER nie schodzi poniżej 0)."""
    return {"error_y": f"{metric}{WHISKER_PLUS_SUFFIX}", "error_y_minus": f"{metric}{WHISKER_MINUS_SUFFIX}"}


def _trace_whiskers(frame: pd.DataFrame, metric: str) -> dict[str, Any]:
    return {
        "type": "data",
        "symmetric": False,
        "array": frame[f"{metric}{WHISKER_PLUS_SUFFIX}"],
        "arrayminus": frame[f"{metric}{WHISKER_MINUS_SUFFIX}"],
    }


def _hover_data(metric: str, confidence_whiskers: bool = False) -> dict[str, Any]:
    """Dymek punktu (``gui.md`` §8): ``n``, 95% CI, min i max metryki zamiast długości wąsów."""
    hidden = (CI_PLUS_SUFFIX, CI_MINUS_SUFFIX) if confidence_whiskers else (WHISKER_PLUS_SUFFIX, WHISKER_MINUS_SUFFIX)
    number_format = f":.{metrics.METRIC_DECIMALS[metric]}f"
    return {
        metrics.SUMMARY_COUNT_COLUMN: True,
        f"{metric}{report_mgr.CI_LOW_SUFFIX}": number_format,
        f"{metric}{report_mgr.CI_HIGH_SUFFIX}": number_format,
        f"{metric}{report_mgr.MIN_SUFFIX}": number_format,
        f"{metric}{report_mgr.MAX_SUFFIX}": number_format,
        **{f"{metric}{suffix}": False for suffix in hidden},
    }


def _plugin_name_rank(frame: pd.DataFrame) -> Callable[[pd.Series], pd.Series]:
    """Klucz sortowania: nazwa algorytmu według kolejności rejestru, pozostałe kolumny bez zmian."""
    order = {ui.plugin_label(plugin): rank for rank, plugin in enumerate(report_mgr.plugin_order(frame[ui.PLUGIN_COLUMN]))}
    return lambda column: column.map(order) if column.name == PLUGIN_NAME_COLUMN else column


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


def _show_chart(
    figure: go.Figure,
    x_title: str,
    metric: str | None,
    key: str,
    y_title: str | None = None,
    thresholds: Sequence[report_mgr.Threshold] | None = None,
    height: int = CHART_HEIGHT,
) -> None:
    """Tytuły osi z metryką i jednostką, linie progów z ``core.metrics`` (``gui.md`` §8) i ``theme="streamlit"``.

    Progi i opisy pochodzą z ``report_mgr.METRIC_THRESHOLDS`` (te same co w raporcie PDF). Dla BER dochodzi
    kropkowana linia odczytu losowego ``report_mgr.RANDOM_GUESS_LABEL``; ``thresholds`` zastępuje domyślne
    progi metryki (kompromis – tylko próg BER po ataku).
    """
    for value, text in report_mgr.METRIC_THRESHOLDS.get(metric or "", ()) if thresholds is None else thresholds:
        figure.add_hline(
            y=value,
            line_dash=THRESHOLD_LINE_DASH,
            line_color=THRESHOLD_LINE_COLOR,
            annotation_text=text,
            annotation_position="top left",
        )
    if metric == BER_METRIC:
        figure.add_hline(
            y=metrics.RANDOM_GUESS_BER,
            line_dash=RANDOM_GUESS_LINE_DASH,
            line_color=THRESHOLD_LINE_COLOR,
            annotation_text=report_mgr.RANDOM_GUESS_LABEL,
            annotation_position="top left",
        )
    figure.update_xaxes(title_text=x_title)
    figure.update_yaxes(title_text=y_title or report_mgr.METRIC_AXIS_TITLES.get(metric or "", ""))
    figure.update_layout(height=height, margin=CHART_MARGIN)
    st.plotly_chart(figure, theme="streamlit", key=key)


SCENARIO_CHARTS: Mapping[str, Callable[[pd.DataFrame, report_mgr.Scenario, ChartContext], None]] = {
    report_mgr.SCENARIO_QUALITY: _quality_chart,
    report_mgr.SCENARIO_ROBUSTNESS: _robustness_chart,
    report_mgr.SCENARIO_DEGRADATION: _degradation_chart,
    report_mgr.SCENARIO_TRADEOFF: _tradeoff_chart,
    report_mgr.SCENARIO_ATTACK_PARAM: _attack_param_chart,
    report_mgr.SCENARIO_PLUGIN_PARAM: _plugin_param_chart,
    report_mgr.SCENARIO_BER_MATRIX: _ber_matrix_chart,
    report_mgr.SCENARIO_MARKS: _marks_chart,
    report_mgr.SCENARIO_TIMING: _timing_chart,
}


def _scenario_dataframe(frame: pd.DataFrame, table: pd.DataFrame) -> None:
    """Tabela ``scenario_table`` z nazwami algorytmów i etykietami wyświetlanymi zamiast kluczy (``gui.md`` §4)."""
    labels = {
        ui.PLUGIN_COLUMN: ui.plugin_labels(table[ui.PLUGIN_COLUMN]),
        report_mgr.PLUGIN_LABEL_COLUMN: frame[SERIES_COLUMN],
    }
    if report_mgr.ATTACK_LABEL_COLUMN in table.columns:
        labels[report_mgr.ATTACK_LABEL_COLUMN] = frame[ATTACK_COLUMN]
    display = table.assign(**labels)
    column_config: dict[str, Any] = {
        column: st.column_config.NumberColumn(column, format=f"%.{metrics.METRIC_DECIMALS[report_mgr.metric_of_column(column)]}f")
        for column in table.columns
        if report_mgr.metric_of_column(column) in metrics.METRIC_DECIMALS
    }
    if report_mgr.PASSED_SHARE_COLUMN in table.columns:
        column_config[report_mgr.PASSED_SHARE_COLUMN] = st.column_config.NumberColumn(
            report_mgr.PASSED_SHARE_COLUMN, format=f"%.{PASSED_SHARE_DECIMALS}f"
        )
    st.dataframe(display, hide_index=True, column_config=column_config)


def _render_fpr(session: Path, series: tuple[report_mgr.SeriesKey, ...] | None) -> None:
    """Kafelek planu analizy FPR (``gui.md`` §8): rozkład BER bez osadzenia, krzywa FPR(τ), tabele FPR i TPR@FPR.

    ``series`` – warianty algorytmów z „Konfiguracji wykresów”; ``None`` (sesja bez ``results.csv``) – wszystkie.
    """
    tables = _session_fpr_tables(session, series)
    with ui.tile(ui.TILE_NEUTRAL, "analysis-fpr"):
        st.markdown(f"**{report_mgr.TITLE_FPR}**")
        ui.badge_row(_fpr_badges(tables))
        if tables.rows.empty:
            st.caption(f"Brak wierszy {storage_mgr.FPR_RESULTS_NAME} dla wybranych algorytmów.")
            return
        rows = _with_display_series(tables.rows)
        curve = _with_display_series(tables.curve)
        distribution_column, curve_column = st.columns(2)
        with distribution_column:
            _fpr_distribution_chart(rows)
        with curve_column:
            _fpr_curve_chart(curve, tables.summary)
        with st.expander("Tabela scenariusza"):
            _fpr_dataframe(report_mgr.format_fpr_summary(tables.summary))
            st.caption(report_mgr.FPR_LEGEND)
            if tables.tpr.empty:
                st.caption(FPR_NO_TPR_TEXT)
            else:
                st.markdown("**TPR@FPR**")
                _fpr_dataframe(report_mgr.format_tpr_summary(tables.tpr))
                st.caption(report_mgr.TPR_LEGEND)
        with st.expander(f"Surowe dane pomiarowe ({storage_mgr.FPR_RESULTS_NAME})"):
            st.dataframe(
                rows.drop(columns=[report_mgr.PLUGIN_LABEL_COLUMN, SERIES_COLUMN]).assign(
                    **{ui.PLUGIN_COLUMN: ui.plugin_labels(rows[ui.PLUGIN_COLUMN])}
                ),
                hide_index=True,
                column_config={
                    column: st.column_config.NumberColumn(column, format=f"%.{decimals}f")
                    for column, decimals in metrics.METRIC_DECIMALS.items()
                },
            )


def _session_fpr_tables(session: Path, series: tuple[report_mgr.SeriesKey, ...] | None) -> report_mgr.FprTables:
    results_path = storage_mgr.results_path(session)
    results_mtime_ns = results_path.stat().st_mtime_ns if results_path.is_file() else 0
    fpr_mtime_ns = storage_mgr.fpr_results_path(session).stat().st_mtime_ns
    return _fpr_tables(str(session), fpr_mtime_ns, results_mtime_ns, series)


@st.cache_data(show_spinner=False, max_entries=SCENARIO_CACHE_ENTRIES)
def _fpr_tables(
    session: str, fpr_mtime_ns: int, results_mtime_ns: int, series: tuple[report_mgr.SeriesKey, ...] | None
) -> report_mgr.FprTables:
    """``report_mgr.fpr_tables`` wybranych wariantów, buforowane po czasach modyfikacji obu plików wyników."""
    fpr_results = storage_mgr.read_fpr_results(Path(session))
    results = storage_mgr.read_results(Path(session)) if results_mtime_ns else None
    if series is not None:
        fpr_results = report_mgr.select_results(fpr_results, series)
        results = report_mgr.select_results(results, series) if results is not None else None
    return report_mgr.fpr_tables(fpr_results, results)


def _fpr_badges(tables: report_mgr.FprTables) -> list[ui.Badge]:
    badges: list[ui.Badge] = [(report_mgr.METRIC_AXIS_TITLES[BER_METRIC], "gray"), (FPR_AXIS_TITLE, "gray")]
    badges.extend(ui.plugin_chip(plugin) for plugin in dict.fromkeys(tables.summary[ui.PLUGIN_COLUMN]))
    counts = tables.summary[metrics.SUMMARY_COUNT_COLUMN]
    if not counts.empty:
        low, high = int(counts.min()), int(counts.max())
        badges.append((f"{metrics.SUMMARY_COUNT_COLUMN} = {low if low == high else f'{low}–{high}'}", "gray", FPR_COUNT_HELP))
    badges.append((FPR_TAU_TEXT, "gray", FPR_TAU_HELP))
    badges.append((FPR_TARGET_TEXT, "gray", FPR_TARGET_HELP))
    return badges


def _with_display_series(table: pd.DataFrame) -> pd.DataFrame:
    """Etykieta wariantu do wyświetlenia (``gui.md`` §4): ``report_mgr`` podaje nazwę algorytmu i parametry różniące warianty."""
    return table.assign(**{SERIES_COLUMN: table[report_mgr.PLUGIN_LABEL_COLUMN]})


def _fpr_distribution_chart(rows: pd.DataFrame) -> None:
    """Rozkład BER bez osadzenia: pudełko i punkty obrazów na wariant algorytmu, próg τ i odczyt losowy."""
    colors, _ = _series_styles(rows)
    figure = px.box(
        rows,
        x=SERIES_COLUMN,
        y=BER_METRIC,
        color=SERIES_COLUMN,
        color_discrete_map=colors,
        points="all",
        category_orders={SERIES_COLUMN: list(colors)},
        hover_data={report_mgr.IMAGE_COLUMN: True, "reference_image": True, "ncc": ":.4f"},
    )
    figure.update_layout(showlegend=False)
    figure.update_yaxes(range=[0.0, max(float(rows[BER_METRIC].max()), metrics.RANDOM_GUESS_BER) + FPR_AXIS_MARGIN])
    _show_chart(figure, SERIES_AXIS_TITLE, BER_METRIC, "analysis-fpr-distribution", thresholds=report_mgr.ATTACKED_BER_THRESHOLDS)


def _fpr_curve_chart(curve: pd.DataFrame, summary: pd.DataFrame) -> None:
    """Empiryczna krzywa FPR(τ) wariantów i referencja dwumianowa dla każdej pojemności ``K`` (linia kropkowana)."""
    colors, _ = _series_styles(curve)
    figure = px.line(
        curve,
        x=report_mgr.FPR_TAU_COLUMN,
        y=metrics.FPR_COLUMN,
        color=SERIES_COLUMN,
        color_discrete_map=colors,
        markers=True,
        category_orders={SERIES_COLUMN: list(colors)},
    )
    for capacity in sorted(summary["capacity_bits"].astype(int).unique()):
        figure.add_trace(
            go.Scatter(
                x=metrics.FPR_THRESHOLDS,
                y=[metrics.binomial_fpr(int(capacity), tau) for tau in metrics.FPR_THRESHOLDS],
                mode="lines",
                line={"dash": RANDOM_GUESS_LINE_DASH, "color": BINOMIAL_LINE_COLOR},
                name=f"referencja dwumianowa (K = {capacity})",
            )
        )
    figure.add_vline(
        x=metrics.BER_MAX_ATTACKED,
        line_dash=THRESHOLD_LINE_DASH,
        line_color=THRESHOLD_LINE_COLOR,
        annotation_text=FPR_TAU_TEXT,
        annotation_position="top left",
    )
    figure.update_layout(legend_title_text=SERIES_AXIS_TITLE)
    _show_chart(figure, FPR_TAU_AXIS_TITLE, None, "analysis-fpr-curve", y_title=FPR_AXIS_TITLE)


def _fpr_dataframe(text: pd.DataFrame) -> None:
    """Tabela tekstowa planu FPR (te same liczby co CLI i PDF) z nazwami algorytmów zamiast kluczy."""
    st.dataframe(report_mgr.with_plugin_names(text), hide_index=True)


def _render_summary(session: Path, results: pd.DataFrame) -> None:
    """Raport zbiorczy na samym dole widoku (decyzja użytkownika 2026-11-20) i surowe dane ``results.csv``."""
    summary = ui.session_summary(session)
    with ui.tile(ui.TILE_NEUTRAL, "analysis-summary"):
        st.subheader("Raport zbiorczy")
        st.caption(
            f"Grupowanie po {', '.join(metrics.SUMMARY_GROUP_COLUMNS)}; w komórkach metryk średnia ± odchylenie "
            f"standardowe próbkowe i {metrics.CONFIDENCE_LEVEL:.0%} przedział ufności średniej po obrazach [dolna; górna] "
            "(t-Studenta, przycięty do dziedziny metryki; brak przy n = 1), "
            f"{metrics.SUMMARY_COUNT_COLUMN} – liczba wierszy grupy (obrazów). Te same liczby podaje CLI report."
        )
        if summary is not None:
            table = report_mgr.with_plugin_names(report_mgr.format_summary(summary, line_separator=" "))
            column_config = {
                metric: st.column_config.TextColumn(
                    metric, help=f"średnia ± odchylenie standardowe [{metrics.CONFIDENCE_LEVEL:.0%} CI]"
                )
                for metric in metrics.SUMMARY_VALUE_COLUMNS
            }
            st.dataframe(table, hide_index=True, column_config=column_config)
        with st.expander(f"Surowe dane pomiarowe ({storage_mgr.RESULTS_NAME})"):
            ui.results_table(results)


render()
