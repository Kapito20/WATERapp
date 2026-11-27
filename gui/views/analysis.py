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
from plotly.subplots import make_subplots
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
# Skala macierzy średniego BER z palety motywu (gui.md §9): niski BER – ciemny niebieski (kontrast ≥ 6,4:1 z białym
# tekstem, WCAG AA), odczyt losowy – tło kafelka (#334155, kontrast 9,9:1).
BER_MATRIX_COLOR_SCALE: tuple[tuple[float, str], ...] = ((0.0, "#1D4ED8"), (1.0, "#334155"))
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
CHART_HEIGHT: int = 390
DEGRADATION_SWEEP_HEIGHT: int = 430
HOVER_FONT_SIZE: int = 24
LARGE_POINT_SIZE: int = 14
SWEEP_POINT_SIZE: int = 10
DENSE_POINT_SIZE: int = 8
REFERENCE_POINT_SIZE: int = 14
APPROXIMATION_LINE_WIDTH: float = 2.8
GUIDE_LINE_COLOR: str = "rgba(148, 163, 184, 0.55)"
WHISKER_COLOR: str = "rgba(203, 213, 225, 0.65)"
RIBBON_ALPHA: float = 0.16
REFERENCE_BAND_ALPHA: float = 0.12
POINT_BORDER_COLOR: str = "#0f172a"
REFERENCE_BORDER_COLOR: str = "#f8fafc"
BER_MATRIX_ROW_HEIGHT: int = 26
BER_MATRIX_PADDING: int = 120
BER_MATRIX_SCROLL_ROWS: int = 18
BER_MATRIX_VIEWPORT_HEIGHT: int = 580
MARKS_PAGE_KEY_PREFIX: str = "analysis-marks-page"
COMPARISON_DODGE_OFFSET: float = 0.14
COMPARISON_SYMBOLS: tuple[str, str] = ("circle", "diamond")
COMPARISON_COLORS: tuple[str, str] = ("#3B82F6", "#F59E0B")
HOVER_TEXT_COLUMN: str = "_hover_text"
BAR_TEXT_COLUMN: str = "_bar_text"
SWEEP_TICK_COLUMN: str = "_sweep_tick"
CHART_MARGIN: Mapping[str, int] = {"l": 8, "r": 8, "t": 36, "b": 12}
CHART_CONFIG: Mapping[str, Any] = {"scrollZoom": False}
DEGRADATION_SWEEP_LINE_COLOR: str = "rgba(148, 163, 184, 0.55)"
DEGRADATION_LEGEND_MARKER_COLOR: str = "#cbd5e1"
DEGRADATION_MARKER_BORDER_COLOR: str = "#0f172a"
APPROXIMATION_CAPTION: str = (
    f"Linia aproksymacji: {report_mgr.APPROXIMATION_METHOD_LABEL}; "
    "półprzezroczyste pasmo lub wąsy – zakres min–max po obrazach (szczegóły i 95% CI w dymku oraz tabeli)."
)
DENSE_WHISKER_CAPTION: str = (
    "Dla dużej liczby punktów gęste wąsy ukryto na wykresie dla czytelności – pełny zakres min–max i 95% CI "
    "są dostępne w dymku po najechaniu kursorem oraz w „Tabeli scenariusza”."
)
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
                ui.PLUGIN_COLUMN: overview["plugin"],
                "params": overview["params"],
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
    """Zestawienie sesji: duże punkty z linią aproksymacji LOESS (dla przebiegu) albo odcinkiem Δ (dla algorytmów)."""
    y_column = f"{metric}{report_mgr.MEAN_SUFFIX}"
    sessions = list(dict.fromkeys(frame[SESSION_COLUMN]))
    sweeps = report_mgr.plugin_numeric_sweeps(frame)
    shared_param = _shared_sweep_param(sweeps)
    figure = go.Figure()
    thresholds = report_mgr.ATTACKED_BER_THRESHOLDS if metric == BER_METRIC else None

    if shared_param is not None:
        all_x: list[float] = []
        for session_index, session_label in enumerate(sessions):
            session_rows = frame[frame[SESSION_COLUMN] == session_label]
            color = COMPARISON_COLORS[session_index % len(COMPARISON_COLORS)]
            symbol = COMPARISON_SYMBOLS[session_index % len(COMPARISON_SYMBOLS)]
            for plugin, sweep in sweeps.items():
                sub = session_rows[session_rows[ui.PLUGIN_COLUMN] == plugin].dropna(subset=[y_column])
                if sub.empty:
                    continue
                ordered = sub.assign(_param_value=sub["params"].map(sweep.values_by_params)).sort_values("_param_value", kind="stable")
                x_vals = ordered["_param_value"].to_numpy(dtype=float)
                y_vals = ordered[y_column].to_numpy(dtype=float)
                ci_low = ordered[f"{metric}{report_mgr.CI_LOW_SUFFIX}"].to_numpy(dtype=float)
                ci_high = ordered[f"{metric}{report_mgr.CI_HIGH_SUFFIX}"].to_numpy(dtype=float)
                all_x.extend(x_vals.tolist())
                _add_uncertainty_ribbon(figure, x_vals, ci_low, ci_high, color, RIBBON_ALPHA)
                gx, gy = report_mgr.approximation_curve(x_vals, y_vals, metric=metric)
                figure.add_trace(
                    go.Scatter(
                        x=gx,
                        y=gy,
                        mode="lines",
                        line={"color": color, "width": APPROXIMATION_LINE_WIDTH},
                        name=f"{session_label} · {sweep.plugin_name}",
                        legendgroup=f"{session_label}-{plugin}",
                        hoverinfo="skip",
                    )
                )
                hover_texts = [_comparison_hover_text(row, metric) for row in ordered.to_dict("records")]
                figure.add_trace(
                    go.Scatter(
                        x=x_vals,
                        y=y_vals,
                        mode="markers",
                        marker={
                            "size": LARGE_POINT_SIZE if len(x_vals) <= report_mgr.BAR_LABEL_MAX_ITEMS else SWEEP_POINT_SIZE,
                            "symbol": symbol,
                            "color": color,
                            "line": {"color": POINT_BORDER_COLOR, "width": 1.1},
                        },
                        name=f"{session_label} · {sweep.plugin_name}",
                        legendgroup=f"{session_label}-{plugin}",
                        showlegend=False,
                        customdata=hover_texts,
                        hovertemplate="%{customdata}<extra></extra>",
                    )
                )
        x_min, x_max = (min(all_x), max(all_x)) if all_x else (0.0, 1.0)
        for session_index, session_label in enumerate(sessions):
            session_rows = frame[(frame[SESSION_COLUMN] == session_label) & (~frame[ui.PLUGIN_COLUMN].isin(sweeps))].dropna(subset=[y_column])
            color = COMPARISON_COLORS[session_index % len(COMPARISON_COLORS)]
            symbol = COMPARISON_SYMBOLS[session_index % len(COMPARISON_SYMBOLS)]
            for row in session_rows.to_dict("records"):
                mean_val = float(row[y_column])
                hover = _comparison_hover_text(row, metric)
                _add_reference_line(
                    figure,
                    x_min,
                    x_max,
                    mean_val,
                    row.get(f"{metric}{report_mgr.CI_LOW_SUFFIX}"),
                    row.get(f"{metric}{report_mgr.CI_HIGH_SUFFIX}"),
                    color,
                    symbol,
                    f"{session_label} · {row[SERIES_COLUMN]} ({ui.format_metric(metric, mean_val)})",
                    hover,
                )
        x_title = f"{next(iter(sweeps.values())).plugin_name}: {shared_param}" if len(sweeps) == 1 else shared_param
    else:
        categories = list(dict.fromkeys(frame[SERIES_COLUMN]))
        index_of = {label: index for index, label in enumerate(categories)}
        dense = len(categories) > report_mgr.BAR_LABEL_MAX_ITEMS
        if len(sessions) == 2 and not dense:
            first_map = (
                frame[frame[SESSION_COLUMN] == sessions[0]]
                .set_index(SERIES_COLUMN)[y_column]
                .to_dict()
            )
            second_map = (
                frame[frame[SESSION_COLUMN] == sessions[1]]
                .set_index(SERIES_COLUMN)[y_column]
                .to_dict()
            )
            for label, pos in index_of.items():
                v1, v2 = first_map.get(label), second_map.get(label)
                if pd.notna(v1) and pd.notna(v2):
                    figure.add_trace(
                        go.Scatter(
                            x=[pos - COMPARISON_DODGE_OFFSET, pos + COMPARISON_DODGE_OFFSET],
                            y=[float(v1), float(v2)],
                            mode="lines",
                            line={"color": GUIDE_LINE_COLOR, "width": 2.0, "dash": "dot"},
                            hoverinfo="skip",
                            showlegend=False,
                        )
                    )
        label_positions_x: list[float] = []
        label_positions_y: list[float] = []
        label_texts: list[str] = []
        for session_index, session_label in enumerate(sessions):
            sub = frame[frame[SESSION_COLUMN] == session_label].dropna(subset=[y_column])
            if sub.empty:
                continue
            color = COMPARISON_COLORS[session_index % len(COMPARISON_COLORS)]
            symbol = COMPARISON_SYMBOLS[session_index % len(COMPARISON_SYMBOLS)]
            offset = 0.0 if dense or len(sessions) == 1 else (-COMPARISON_DODGE_OFFSET if session_index == 0 else COMPARISON_DODGE_OFFSET)
            x_vals = np.array([index_of[str(item)] + offset for item in sub[SERIES_COLUMN]], dtype=float)
            y_vals = sub[y_column].to_numpy(dtype=float)
            ci_plus = sub[f"{metric}{CI_PLUS_SUFFIX}"].to_numpy(dtype=float)
            ci_minus = sub[f"{metric}{CI_MINUS_SUFFIX}"].to_numpy(dtype=float)
            hover_texts = [_comparison_hover_text(row, metric) for row in sub.to_dict("records")]
            if dense:
                gx, gy = report_mgr.approximation_curve(x_vals, y_vals, metric=metric)
                figure.add_trace(
                    go.Scatter(
                        x=gx,
                        y=gy,
                        mode="lines",
                        line={"color": color, "width": APPROXIMATION_LINE_WIDTH},
                        name=session_label,
                        legendgroup=session_label,
                        hoverinfo="skip",
                    )
                )
            else:
                figure.add_trace(
                    go.Scatter(
                        x=x_vals,
                        y=y_vals,
                        mode="markers",
                        marker={"size": 1, "opacity": 0.0, "color": color},
                        error_y={
                            "type": "data",
                            "symmetric": False,
                            "array": ci_plus,
                            "arrayminus": ci_minus,
                            "color": report_mgr.rgba_color(color, 0.7),
                            "thickness": 2.0,
                            "width": 6,
                        },
                        hoverinfo="skip",
                        showlegend=False,
                    )
                )
            figure.add_trace(
                go.Scatter(
                    x=x_vals,
                    y=y_vals,
                    mode="markers",
                    marker={
                        "size": LARGE_POINT_SIZE if not dense else DENSE_POINT_SIZE,
                        "symbol": symbol,
                        "color": color,
                        "line": {"color": POINT_BORDER_COLOR, "width": 1.3},
                    },
                    name=session_label,
                    legendgroup=session_label,
                    showlegend=not dense,
                    customdata=hover_texts,
                    hovertemplate="%{customdata}<extra></extra>",
                )
            )
            if not dense:
                for x_val, y_val, up in zip(x_vals, y_vals, ci_plus):
                    label_positions_x.append(float(x_val))
                    label_positions_y.append(float(y_val) + (float(up) if np.isfinite(up) else 0.0))
                    label_texts.append(ui.format_metric(metric, y_val))
        if label_texts:
            figure.add_trace(
                go.Scatter(
                    x=label_positions_x,
                    y=label_positions_y,
                    mode="text",
                    text=label_texts,
                    textposition="top center",
                    textfont={"size": 11},
                    hoverinfo="skip",
                    showlegend=False,
                )
            )
        step = max(1, int(np.ceil(len(categories) / report_mgr.BAR_LABEL_MAX_ITEMS)))
        figure.update_xaxes(
            tickmode="array",
            tickvals=list(range(0, len(categories), step)),
            ticktext=categories[::step],
            range=[-0.5, max(0.5, len(categories) - 0.5)],
        )
        x_title = SERIES_AXIS_TITLE

    figure.update_layout(
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "left", "x": 0.0, "title": {"text": "Sesja: "}},
    )
    _show_chart(
        figure,
        x_title,
        metric,
        key,
        y_title=y_title,
        thresholds=thresholds,
        zero_floor=metric == BER_METRIC,
        top_padding=True,
        alt=f"Zestawienie sesji dla metryki {y_title or report_mgr.METRIC_AXIS_TITLES.get(metric, metric)}",
    )


def _comparison_hover_text(row: Mapping[str, Any], metric: str) -> str:
    capacity = row.get("capacity_bits")
    capacity_text = f"Pojemność: {int(capacity)} bitów" if pd.notna(capacity) else ""
    parts = [
        f"<b>{row[SERIES_COLUMN]}</b>",
        f"Sesja: {row[SESSION_COLUMN]}",
        _metric_hover_lines(row, metric, include_minmax=False),
        capacity_text,
    ]
    return "<br>".join(part for part in parts if part)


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
    _series_comparison_pair(frame, QUALITY_METRICS, context.key)


def _timing_chart(frame: pd.DataFrame, scenario: report_mgr.Scenario, context: ChartContext) -> None:
    _series_comparison_pair(frame, TIMING_METRICS, context.key)


def _shared_sweep_param(sweeps: Mapping[str, report_mgr.DegradationNumericSweep]) -> str | None:
    """Nazwa parametru liczbowego, gdy wszystkie wtyczki z przebiegiem zmieniają ten sam parametr; inaczej ``None``."""
    if not sweeps:
        return None
    names = {sweep.param_name for sweep in sweeps.values()}
    return next(iter(names)) if len(names) == 1 else None


def _add_uncertainty_ribbon(
    figure: go.Figure,
    x_values: np.ndarray,
    low_values: np.ndarray,
    high_values: np.ndarray,
    color: str,
    alpha: float,
    row: int | None = None,
    col: int | None = None,
) -> None:
    """Półprzezroczyste pasmo rozrzutu (min–max albo 95% CI) zamiast gęstych nakładających się wąsów."""
    valid = np.isfinite(x_values) & np.isfinite(low_values) & np.isfinite(high_values)
    if np.count_nonzero(valid) < 2:
        return
    xv, lv, hv = x_values[valid], low_values[valid], high_values[valid]
    if float(np.max(hv - lv)) <= 1e-12:
        return
    trace = go.Scatter(
        x=np.concatenate([xv, xv[::-1]]),
        y=np.concatenate([hv, lv[::-1]]),
        fill="toself",
        fillcolor=report_mgr.rgba_color(color, alpha),
        line={"width": 0},
        hoverinfo="skip",
        showlegend=False,
    )
    if row is not None and col is not None:
        figure.add_trace(trace, row=row, col=col)
    else:
        figure.add_trace(trace)


def _add_reference_line(
    figure: go.Figure,
    x_min: float,
    x_max: float,
    mean_val: float,
    low_val: Any,
    high_val: Any,
    color: str,
    symbol: str,
    label: str,
    hover_text: str,
    showlegend: bool = True,
    row: int | None = None,
    col: int | None = None,
) -> None:
    """Pozioma linia odniesienia wtyczki pojedynczej (np. DCT-RDH obok przebiegu 50 wartości DCT-STDM)."""
    if not np.isfinite(mean_val):
        return
    xs = np.array([x_min, 0.5 * (x_min + x_max), x_max], dtype=float)
    ys = np.full(3, mean_val, dtype=float)
    if pd.notna(low_val) and pd.notna(high_val) and np.isfinite(float(low_val)) and np.isfinite(float(high_val)):
        _add_uncertainty_ribbon(
            figure,
            np.array([x_min, x_max], dtype=float),
            np.array([float(low_val), float(low_val)], dtype=float),
            np.array([float(high_val), float(high_val)], dtype=float),
            color,
            REFERENCE_BAND_ALPHA,
            row=row,
            col=col,
        )
    trace = go.Scatter(
        x=xs,
        y=ys,
        mode="lines+markers",
        line={"color": color, "width": 2.4, "dash": "dashdot"},
        marker={
            "size": [REFERENCE_POINT_SIZE, 0, REFERENCE_POINT_SIZE],
            "symbol": symbol,
            "color": color,
            "line": {"color": REFERENCE_BORDER_COLOR, "width": 1.6},
        },
        name=label,
        legendgroup=label,
        showlegend=showlegend,
        customdata=[hover_text, hover_text, hover_text],
        hovertemplate="%{customdata}<extra></extra>",
    )
    if row is not None and col is not None:
        figure.add_trace(trace, row=row, col=col)
    else:
        figure.add_trace(trace)


def _series_comparison_pair(frame: pd.DataFrame, value_metrics: Sequence[str], key: str) -> None:
    """Dwa wykresy porównawcze obok siebie: duże punkty + linia aproksymacji LOESS (bez zasłaniających słupków)."""
    used_approximation = False
    for column, value_metric in zip(st.columns(len(value_metrics)), value_metrics, strict=True):
        figure, x_title, approx_used = _single_metric_comparison_figure(frame, value_metric, include_attack=False)
        used_approximation = used_approximation or approx_used
        with column:
            _show_chart(
                figure,
                x_title,
                value_metric,
                f"{key}-{value_metric}",
                zero_floor=value_metric == BER_METRIC,
                top_padding=True,
                alt=f"Porównanie algorytmów dla metryki {report_mgr.METRIC_AXIS_TITLES.get(value_metric, value_metric)}",
            )
    if used_approximation:
        st.caption(APPROXIMATION_CAPTION)


def _single_metric_comparison_figure(
    frame: pd.DataFrame,
    metric: str,
    include_attack: bool = False,
) -> tuple[go.Figure, str, bool]:
    """Jednolity wykres porównawczy 1-D: duże punkty + linia aproksymacji (przebiegi, odniesienia i algorytmy).

    Returns:
        ``(figure, x_title, used_approximation)`` – gotowa figura Plotly, tytuł osi X i flaga krzywej LOESS.
    """
    y_column = f"{metric}{report_mgr.MEAN_SUFFIX}"
    sweeps = report_mgr.plugin_numeric_sweeps(frame)
    shared_param = _shared_sweep_param(sweeps)

    if shared_param is not None:
        figure = go.Figure()
        single_plugin = frame[ui.PLUGIN_COLUMN].nunique() == 1
        all_x: list[float] = []
        plugin_list = report_mgr.plugin_order(frame[ui.PLUGIN_COLUMN])
        for plugin_index, (plugin, sweep) in enumerate(sweeps.items()):
            sub = frame[frame[ui.PLUGIN_COLUMN] == plugin]
            ordered = sub.assign(_param_value=sub["params"].map(sweep.values_by_params)).sort_values("_param_value", kind="stable")
            x_vals = ordered["_param_value"].to_numpy(dtype=float)
            y_vals = ordered[y_column].to_numpy(dtype=float)
            y_low = ordered[f"{metric}{report_mgr.MIN_SUFFIX}"].to_numpy(dtype=float)
            y_high = ordered[f"{metric}{report_mgr.MAX_SUFFIX}"].to_numpy(dtype=float)
            all_x.extend(x_vals.tolist())
            color = report_mgr.plugin_color(plugin)
            _add_uncertainty_ribbon(figure, x_vals, y_low, y_high, color, RIBBON_ALPHA)
            gx, gy = report_mgr.approximation_curve(x_vals, y_vals, metric=metric)
            figure.add_trace(
                go.Scatter(
                    x=gx,
                    y=gy,
                    mode="lines",
                    line={"color": DEGRADATION_SWEEP_LINE_COLOR if single_plugin else color, "width": APPROXIMATION_LINE_WIDTH},
                    name=f"{sweep.plugin_name} – aproksymacja",
                    legendgroup=plugin,
                    showlegend=not single_plugin or len(plugin_list) > 1,
                    hoverinfo="skip",
                )
            )
            hover_texts = [_series_hover_text(row, metric, include_attack=include_attack) for row in ordered.to_dict("records")]
            marker: dict[str, Any] = {
                "size": LARGE_POINT_SIZE if len(x_vals) <= report_mgr.BAR_LABEL_MAX_ITEMS else SWEEP_POINT_SIZE,
                "symbol": VARIANT_SYMBOLS[plugin_index % len(VARIANT_SYMBOLS)],
                "line": {"color": POINT_BORDER_COLOR, "width": 1.1},
            }
            if single_plugin:
                marker.update(
                    {
                        "color": x_vals,
                        "colorscale": report_mgr.DEGRADATION_COLOR_SCALE,
                        "cmin": sweep.min_value,
                        "cmax": sweep.max_value,
                    }
                )
            else:
                marker["color"] = color
            figure.add_trace(
                go.Scatter(
                    x=x_vals,
                    y=y_vals,
                    mode="markers",
                    marker=marker,
                    name=sweep.plugin_name,
                    legendgroup=plugin,
                    showlegend=False,
                    customdata=hover_texts,
                    hovertemplate="%{customdata}<extra></extra>",
                )
            )
        x_min, x_max = (min(all_x), max(all_x)) if all_x else (0.0, 1.0)
        ref_count = 0
        for plugin in plugin_list:
            if plugin in sweeps:
                continue
            ref_rows = frame[frame[ui.PLUGIN_COLUMN] == plugin]
            color = report_mgr.plugin_color(plugin)
            for row in ref_rows.to_dict("records"):
                mean_val = float(row[y_column])
                ref_label = f"{row[SERIES_COLUMN]} (odniesienie: {ui.format_metric(metric, mean_val)})"
                _add_reference_line(
                    figure,
                    x_min,
                    x_max,
                    mean_val,
                    row.get(f"{metric}{report_mgr.MIN_SUFFIX}"),
                    row.get(f"{metric}{report_mgr.MAX_SUFFIX}"),
                    color,
                    VARIANT_SYMBOLS[(len(sweeps) + ref_count) % len(VARIANT_SYMBOLS)],
                    ref_label,
                    _series_hover_text(row, metric, include_attack=include_attack),
                )
                ref_count += 1
        if len(plugin_list) > 1:
            figure.update_layout(
                legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "left", "x": 0.0},
            )
        else:
            figure.update_layout(showlegend=False)
        x_title = f"{next(iter(sweeps.values())).plugin_name}: {shared_param}" if len(sweeps) == 1 else shared_param
        return figure, x_title, True

    if len(sweeps) > 1:
        swept_items = list(sweeps.items())
        figure = make_subplots(
            rows=1,
            cols=len(swept_items),
            shared_yaxes=True,
            horizontal_spacing=0.05,
            subplot_titles=[f"{sweep.plugin_name}: {sweep.param_name}" for _, sweep in swept_items],
        )
        ref_plugins = [plugin for plugin in report_mgr.plugin_order(frame[ui.PLUGIN_COLUMN]) if plugin not in sweeps]
        for col_index, (plugin, sweep) in enumerate(swept_items, start=1):
            sub = frame[frame[ui.PLUGIN_COLUMN] == plugin]
            ordered = sub.assign(_param_value=sub["params"].map(sweep.values_by_params)).sort_values("_param_value", kind="stable")
            x_vals = ordered["_param_value"].to_numpy(dtype=float)
            y_vals = ordered[y_column].to_numpy(dtype=float)
            y_low = ordered[f"{metric}{report_mgr.MIN_SUFFIX}"].to_numpy(dtype=float)
            y_high = ordered[f"{metric}{report_mgr.MAX_SUFFIX}"].to_numpy(dtype=float)
            color = report_mgr.plugin_color(plugin)
            _add_uncertainty_ribbon(figure, x_vals, y_low, y_high, color, RIBBON_ALPHA, row=1, col=col_index)
            gx, gy = report_mgr.approximation_curve(x_vals, y_vals, metric=metric)
            figure.add_trace(
                go.Scatter(
                    x=gx,
                    y=gy,
                    mode="lines",
                    line={"color": color, "width": APPROXIMATION_LINE_WIDTH},
                    name=f"{sweep.plugin_name} – aproksymacja",
                    legendgroup=plugin,
                    hoverinfo="skip",
                ),
                row=1,
                col=col_index,
            )
            hover_texts = [_series_hover_text(row, metric, include_attack=include_attack) for row in ordered.to_dict("records")]
            figure.add_trace(
                go.Scatter(
                    x=x_vals,
                    y=y_vals,
                    mode="markers",
                    marker={
                        "size": LARGE_POINT_SIZE if len(x_vals) <= report_mgr.BAR_LABEL_MAX_ITEMS else SWEEP_POINT_SIZE,
                        "symbol": VARIANT_SYMBOLS[(col_index - 1) % len(VARIANT_SYMBOLS)],
                        "color": color,
                        "line": {"color": POINT_BORDER_COLOR, "width": 1.1},
                    },
                    name=sweep.plugin_name,
                    legendgroup=plugin,
                    showlegend=False,
                    customdata=hover_texts,
                    hovertemplate="%{customdata}<extra></extra>",
                ),
                row=1,
                col=col_index,
            )
            x_min, x_max = float(np.min(x_vals)), float(np.max(x_vals))
            for ref_index, ref_plugin in enumerate(ref_plugins):
                ref_color = report_mgr.plugin_color(ref_plugin)
                for row in frame[frame[ui.PLUGIN_COLUMN] == ref_plugin].to_dict("records"):
                    mean_val = float(row[y_column])
                    _add_reference_line(
                        figure,
                        x_min,
                        x_max,
                        mean_val,
                        row.get(f"{metric}{report_mgr.MIN_SUFFIX}"),
                        row.get(f"{metric}{report_mgr.MAX_SUFFIX}"),
                        ref_color,
                        VARIANT_SYMBOLS[(len(swept_items) + ref_index) % len(VARIANT_SYMBOLS)],
                        f"{row[SERIES_COLUMN]} (odniesienie: {ui.format_metric(metric, mean_val)})",
                        _series_hover_text(row, metric, include_attack=include_attack),
                        showlegend=col_index == 1,
                        row=1,
                        col=col_index,
                    )
        figure.update_layout(legend={"orientation": "h", "yanchor": "bottom", "y": 1.08, "xanchor": "left", "x": 0.0})
        return figure, "", True

    return _discrete_points_figure(frame, metric, include_attack=include_attack), SERIES_AXIS_TITLE, len(frame) >= 3


def _discrete_points_figure(frame: pd.DataFrame, metric: str, include_attack: bool = False) -> go.Figure:
    """Porównanie dyskretnych algorytmów: duże punkty, linia aproksymacji/trendu i etykiety ponad górnym wąsem."""
    y_column = f"{metric}{report_mgr.MEAN_SUFFIX}"
    colors = report_mgr.series_variant_colors(frame, label_column=SERIES_COLUMN)
    labels = list(frame[SERIES_COLUMN])
    positions = np.arange(len(labels), dtype=float)
    y_vals = frame[y_column].to_numpy(dtype=float)
    whisker_plus = frame[f"{metric}{WHISKER_PLUS_SUFFIX}"].to_numpy(dtype=float)
    whisker_minus = frame[f"{metric}{WHISKER_MINUS_SUFFIX}"].to_numpy(dtype=float)
    dense = len(labels) > report_mgr.BAR_LABEL_MAX_ITEMS
    hover_texts = [_series_hover_text(row, metric, include_attack=include_attack) for row in frame.to_dict("records")]

    figure = go.Figure()
    if len(positions) >= 3:
        gx, gy = report_mgr.approximation_curve(positions, y_vals, metric=metric)
        figure.add_trace(
            go.Scatter(
                x=gx,
                y=gy,
                mode="lines",
                line={"color": GUIDE_LINE_COLOR, "width": 2.4, "dash": "solid"},
                name="Linia aproksymacji",
                hoverinfo="skip",
                showlegend=False,
            )
        )
    elif len(positions) == 2:
        figure.add_trace(
            go.Scatter(
                x=positions,
                y=y_vals,
                mode="lines",
                line={"color": GUIDE_LINE_COLOR, "width": 2.2},
                hoverinfo="skip",
                showlegend=False,
            )
        )

    if dense:
        y_low = frame[f"{metric}{report_mgr.MIN_SUFFIX}"].to_numpy(dtype=float)
        y_high = frame[f"{metric}{report_mgr.MAX_SUFFIX}"].to_numpy(dtype=float)
        _add_uncertainty_ribbon(figure, positions, y_low, y_high, "#94a3b8", RIBBON_ALPHA)
    else:
        figure.add_trace(
            go.Scatter(
                x=positions,
                y=y_vals,
                mode="markers",
                marker={"size": 1, "opacity": 0.0},
                error_y={
                    "type": "data",
                    "symmetric": False,
                    "array": whisker_plus,
                    "arrayminus": whisker_minus,
                    "color": WHISKER_COLOR,
                    "thickness": 2.0,
                    "width": 7,
                },
                hoverinfo="skip",
                showlegend=False,
            )
        )

    plugin_ranks = {plugin: idx for idx, plugin in enumerate(report_mgr.plugin_order(frame[ui.PLUGIN_COLUMN]))}
    symbols = [VARIANT_SYMBOLS[plugin_ranks.get(str(plugin), 0) % len(VARIANT_SYMBOLS)] for plugin in frame[ui.PLUGIN_COLUMN]]
    point_colors = [colors[label] for label in labels]
    figure.add_trace(
        go.Scatter(
            x=positions,
            y=y_vals,
            mode="markers",
            marker={
                "size": LARGE_POINT_SIZE if not dense else SWEEP_POINT_SIZE,
                "symbol": symbols,
                "color": point_colors,
                "line": {"color": POINT_BORDER_COLOR, "width": 1.4},
            },
            customdata=hover_texts,
            hovertemplate="%{customdata}<extra></extra>",
            showlegend=False,
        )
    )
    if not dense:
        label_y = y_vals + np.where(np.isfinite(whisker_plus), whisker_plus, 0.0)
        figure.add_trace(
            go.Scatter(
                x=positions,
                y=label_y,
                mode="text",
                text=_bar_value_labels(frame[y_column], metric),
                textposition="top center",
                textfont={"size": 12},
                hoverinfo="skip",
                showlegend=False,
            )
        )
    step = max(1, int(np.ceil(len(labels) / report_mgr.BAR_LABEL_MAX_ITEMS)))
    figure.update_xaxes(
        tickmode="array",
        tickvals=list(range(0, len(labels), step)),
        ticktext=labels[::step],
        range=[-0.5, max(0.5, len(labels) - 0.5)],
    )
    figure.update_layout(showlegend=False)
    return figure


def _robustness_chart(frame: pd.DataFrame, scenario: report_mgr.Scenario, context: ChartContext) -> None:
    """Odporność na atak: duże punkty z linią aproksymacji LOESS (bez zasłaniających słupków) dla 1 i wielu wariantów."""
    attack_variants = list(dict.fromkeys(frame[ATTACK_COLUMN]))
    thresholds = report_mgr.ATTACKED_BER_THRESHOLDS if context.metric == BER_METRIC else None
    if len(attack_variants) == 1:
        st.caption(f"Wariant ataku: `{attack_variants[0]}`")
        figure, x_title, approx_used = _single_metric_comparison_figure(frame, context.metric, include_attack=True)
        _show_chart(
            figure,
            x_title,
            context.metric,
            context.key,
            thresholds=thresholds,
            zero_floor=context.metric == BER_METRIC,
            top_padding=True,
            alt=f"Odporność na {scenario.attack or 'atak'} dla metryki {report_mgr.METRIC_AXIS_TITLES.get(context.metric, context.metric)}",
        )
        if approx_used:
            st.caption(APPROXIMATION_CAPTION)
        return
    colors = report_mgr.series_variant_colors(frame, label_column=SERIES_COLUMN)
    figure, dense_hidden = _robustness_multi_attack_figure(frame, context.metric, colors)
    _show_chart(
        figure,
        ATTACK_AXIS_TITLE,
        context.metric,
        context.key,
        thresholds=thresholds,
        zero_floor=context.metric == BER_METRIC,
        top_padding=True,
        alt=f"Odporność na warianty ataku {scenario.attack or ''} dla metryki {report_mgr.METRIC_AXIS_TITLES.get(context.metric, context.metric)}",
    )
    if dense_hidden:
        st.caption(f"{APPROXIMATION_CAPTION} {DENSE_WHISKER_CAPTION}")
    else:
        st.caption(APPROXIMATION_CAPTION)


def _robustness_sweep_line(frame: pd.DataFrame, metric: str, sweep: report_mgr.DegradationNumericSweep) -> go.Figure:
    """Przebieg jednego parametru liczbowego jednej wtyczki dla 1 wariantu ataku: punkty plasma + linia aproksymacji."""
    figure, _, _ = _single_metric_comparison_figure(frame, metric, include_attack=True)
    return figure


def _robustness_multi_attack_figure(
    frame: pd.DataFrame, metric: str, colors: Mapping[str, str]
) -> tuple[go.Figure, bool]:
    """Wielowariantowa odporność na atak: duże punkty + linia aproksymacji LOESS zamiast zgrupowanych słupków."""
    y_column = f"{metric}{report_mgr.MEAN_SUFFIX}"
    categories = list(dict.fromkeys(frame[ATTACK_COLUMN]))
    index_of = {label: index for index, label in enumerate(categories)}
    series_list = list(colors)
    dense_series = len(series_list) > report_mgr.ROBUSTNESS_DENSE_GROUP_MAX
    show_whiskers = len(frame) <= report_mgr.DEGRADATION_WHISKER_MAX_POINTS and not dense_series
    figure = go.Figure()
    legend_plugins: set[str] = set()
    plugin_ranks = {plugin: idx for idx, plugin in enumerate(report_mgr.plugin_order(frame[ui.PLUGIN_COLUMN]))}

    for series_index, label in enumerate(series_list):
        sub = frame[frame[SERIES_COLUMN] == label]
        if sub.empty:
            continue
        plugin = str(sub[ui.PLUGIN_COLUMN].iloc[0])
        positions = np.array([index_of[str(attack)] for attack in sub[ATTACK_COLUMN]], dtype=float)
        order = np.argsort(positions, kind="stable")
        ordered = sub.iloc[order]
        x_vals = positions[order]
        y_vals = ordered[y_column].to_numpy(dtype=float)
        color = report_mgr.plugin_color(plugin) if dense_series else colors[label]
        symbol = VARIANT_SYMBOLS[(plugin_ranks.get(plugin, 0) if dense_series else series_index) % len(VARIANT_SYMBOLS)]
        hover_texts = [_series_hover_text(row, metric, include_attack=True) for row in ordered.to_dict("records")]
        legend_name = ui.plugin_label(plugin) if dense_series else label
        show_legend = (plugin not in legend_plugins) if dense_series else True
        legend_group = plugin if dense_series else label
        legend_plugins.add(plugin)

        if len(x_vals) >= 3:
            gx, gy = report_mgr.approximation_curve(x_vals, y_vals, metric=metric)
        else:
            gx, gy = x_vals, y_vals
        figure.add_trace(
            go.Scatter(
                x=gx,
                y=gy,
                mode="lines",
                line={"color": color, "width": 1.8 if dense_series else APPROXIMATION_LINE_WIDTH},
                opacity=0.65 if dense_series else 0.95,
                name=legend_name,
                legendgroup=legend_group,
                showlegend=show_legend,
                hoverinfo="skip",
            )
        )
        figure.add_trace(
            go.Scatter(
                x=x_vals,
                y=y_vals,
                error_y=_trace_whiskers(ordered, metric) if show_whiskers else None,
                mode="markers",
                marker={
                    "size": DENSE_POINT_SIZE if dense_series else 12,
                    "symbol": symbol,
                    "color": color,
                    "line": {"color": POINT_BORDER_COLOR, "width": 1.0},
                },
                name=legend_name,
                legendgroup=legend_group,
                showlegend=False,
                customdata=hover_texts,
                hovertemplate="%{customdata}<extra></extra>",
            )
        )
    figure.update_xaxes(
        tickmode="array",
        tickvals=list(range(len(categories))),
        ticktext=categories,
        range=[-0.4, max(0.4, len(categories) - 0.6)],
    )
    figure.update_layout(
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "left", "x": 0.0, "title": {"text": f"{SERIES_AXIS_TITLE}: "}},
    )
    return figure, not show_whiskers


def _degradation_chart(frame: pd.DataFrame, scenario: report_mgr.Scenario, context: ChartContext) -> None:
    """Metryka odporności w funkcji PSNR po ataku: osobne panele sygnałowe/DL i geometryczne, kompaktowa legenda."""
    groups = report_mgr.degradation_groups(frame)
    if not groups:
        return
    sweeps = report_mgr.plugin_numeric_sweeps(frame)
    single_sweep = next(iter(sweeps.items())) if len(sweeps) == 1 else None
    series_colors = report_mgr.series_variant_colors(frame, label_column=SERIES_COLUMN)
    symbols = {
        attack: ATTACK_SYMBOLS[index % len(ATTACK_SYMBOLS)] for index, attack in enumerate(report_mgr.attack_names(frame))
    }
    columns = st.columns(len(groups)) if len(groups) > 1 else [st.container()]
    whiskers_hidden = False
    for index, (column, (group_title, group_frame)) in enumerate(zip(columns, groups, strict=True)):
        with column:
            if len(groups) > 1:
                st.caption(f"**{group_title}**")
            if single_sweep is not None:
                figure, hidden = _degradation_sweep_figure(group_frame, context.metric, single_sweep[0], single_sweep[1], symbols)
            else:
                figure, hidden = _degradation_series_figure(group_frame, context.metric, series_colors, symbols)
            whiskers_hidden = whiskers_hidden or hidden
            attacked_only = report_mgr.ATTACKED_BER_THRESHOLDS if context.metric == BER_METRIC else None
            _show_chart(
                figure,
                report_mgr.METRIC_AXIS_TITLES[ATTACK_QUALITY_METRIC],
                context.metric,
                f"{context.key}-{index}",
                thresholds=attacked_only,
                height=DEGRADATION_SWEEP_HEIGHT,
                zero_floor=context.metric == BER_METRIC,
                alt=f"Odporność ({report_mgr.METRIC_AXIS_TITLES.get(context.metric, context.metric)}) względem PSNR po ataku – {group_title}",
            )
    if single_sweep is not None:
        st.caption(report_mgr.degradation_sweep_note(single_sweep[1]))
    if whiskers_hidden:
        st.caption(DENSE_WHISKER_CAPTION)
    note = report_mgr.geometric_note(frame["attack"])
    if note:
        st.caption(note)


def _degradation_series_figure(
    frame: pd.DataFrame,
    metric: str,
    colors: Mapping[str, str],
    symbols: Mapping[str, str],
) -> tuple[go.Figure, bool]:
    """Panel degradacji: przy dużej liczbie wariantów legenda zwinięta do nazw algorytmów + linia aproksymacji."""
    x_column = f"{ATTACK_QUALITY_METRIC}{report_mgr.MEAN_SUFFIX}"
    y_column = f"{metric}{report_mgr.MEAN_SUFFIX}"
    figure = go.Figure()
    compact_legend = len(colors) > report_mgr.BAR_LABEL_MAX_ITEMS
    show_whiskers = len(frame) <= report_mgr.DEGRADATION_WHISKER_MAX_POINTS
    legend_shown: set[str] = set()
    group_cols = [ui.PLUGIN_COLUMN, "attack"] if compact_legend else [SERIES_COLUMN, "attack"]

    for (group_key, attack), points in frame.groupby(group_cols, sort=False):
        ordered = points.sort_values(x_column)
        x_vals = ordered[x_column].to_numpy(dtype=float)
        y_vals = ordered[y_column].to_numpy(dtype=float)
        color = report_mgr.plugin_color(str(group_key)) if compact_legend else colors[str(group_key)]
        display_name = ui.plugin_label(str(group_key)) if compact_legend else str(group_key)
        hover_texts = [_degradation_hover_text(row, metric) for row in ordered.to_dict("records")]
        if len(ordered) >= 3:
            gx, gy = report_mgr.approximation_curve(x_vals, y_vals, metric=metric)
            figure.add_trace(
                go.Scatter(
                    x=gx,
                    y=gy,
                    mode="lines",
                    line={"color": color, "width": 2.0},
                    opacity=0.8,
                    legendgroup=display_name,
                    showlegend=False,
                    hoverinfo="skip",
                )
            )
        elif len(ordered) == 2:
            figure.add_trace(
                go.Scatter(
                    x=x_vals,
                    y=y_vals,
                    mode="lines",
                    line={"color": color, "width": 2.0},
                    opacity=0.8,
                    legendgroup=display_name,
                    showlegend=False,
                    hoverinfo="skip",
                )
            )
        figure.add_trace(
            go.Scatter(
                x=x_vals,
                y=y_vals,
                error_y=_trace_whiskers(ordered, metric) if show_whiskers else None,
                mode="markers",
                marker={
                    "symbol": symbols[str(attack)],
                    "color": color,
                    "size": 12 if show_whiskers else 9,
                    "line": {"color": POINT_BORDER_COLOR, "width": 1.0},
                },
                name=display_name,
                legendgroup=display_name,
                showlegend=display_name not in legend_shown,
                customdata=hover_texts,
                hovertemplate="%{customdata}<extra></extra>",
            )
        )
        legend_shown.add(display_name)
    for attack in report_mgr.attack_names(frame):
        figure.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="markers",
                marker={"symbol": symbols[attack], "color": DEGRADATION_LEGEND_MARKER_COLOR, "size": 10},
                name=attack,
                legendgroup=ATTACK_LEGEND_TITLE,
            )
        )
    figure.update_layout(
        legend={
            "orientation": "h",
            "yanchor": "top",
            "y": -0.24,
            "xanchor": "left",
            "x": 0.0,
        }
    )
    return figure, not show_whiskers


def _degradation_sweep_figure(
    frame: pd.DataFrame,
    metric: str,
    swept_plugin: str,
    sweep: report_mgr.DegradationNumericSweep,
    symbols: Mapping[str, str],
) -> tuple[go.Figure, bool]:
    """Panel degradacji dla przebiegu 1 parametru (+ opcjonalne wtyczki odniesienia): pasek kolorów + kompaktowa legenda."""
    x_column = f"{ATTACK_QUALITY_METRIC}{report_mgr.MEAN_SUFFIX}"
    y_column = f"{metric}{report_mgr.MEAN_SUFFIX}"
    figure = go.Figure()
    swept_rows = frame[frame[ui.PLUGIN_COLUMN] == swept_plugin]
    ref_rows = frame[frame[ui.PLUGIN_COLUMN] != swept_plugin]
    show_whiskers = len(swept_rows) <= report_mgr.DEGRADATION_WHISKER_MAX_POINTS
    colorbar_shown = False

    for (attack, _attack_display), points in swept_rows.groupby(["attack", ATTACK_COLUMN], sort=False):
        ordered = points.assign(_param_value=points["params"].map(sweep.values_by_params)).sort_values("_param_value", kind="stable")
        x_vals = ordered[x_column].to_numpy(dtype=float)
        y_vals = ordered[y_column].to_numpy(dtype=float)
        if len(ordered) >= 3:
            gx, gy = report_mgr.approximation_curve(x_vals, y_vals, metric=metric)
            figure.add_trace(
                go.Scatter(
                    x=gx,
                    y=gy,
                    mode="lines",
                    line={"color": DEGRADATION_SWEEP_LINE_COLOR, "width": 1.8},
                    legendgroup=str(attack),
                    showlegend=False,
                    hoverinfo="skip",
                )
            )
        elif len(ordered) == 2:
            figure.add_trace(
                go.Scatter(
                    x=x_vals,
                    y=y_vals,
                    mode="lines",
                    line={"color": DEGRADATION_SWEEP_LINE_COLOR, "width": 1.8},
                    legendgroup=str(attack),
                    showlegend=False,
                    hoverinfo="skip",
                )
            )
        marker: dict[str, Any] = {
            "symbol": symbols[str(attack)],
            "size": 10 if show_whiskers else 9,
            "color": ordered["_param_value"],
            "colorscale": report_mgr.DEGRADATION_COLOR_SCALE,
            "cmin": sweep.min_value,
            "cmax": sweep.max_value,
            "showscale": not colorbar_shown,
            "line": {"color": DEGRADATION_MARKER_BORDER_COLOR, "width": 0.8},
        }
        if not colorbar_shown:
            marker["colorbar"] = {"title": {"text": f"{sweep.plugin_name}: {sweep.param_name}"}, "thickness": 14, "x": 1.02}
            colorbar_shown = True
        hover_texts = [_degradation_hover_text(row, metric) for row in ordered.to_dict("records")]
        figure.add_trace(
            go.Scatter(
                x=x_vals,
                y=y_vals,
                error_y=_trace_whiskers(ordered, metric) if show_whiskers else None,
                mode="markers",
                marker=marker,
                name=str(attack),
                legendgroup=str(attack),
                showlegend=False,
                customdata=hover_texts,
                hovertemplate="%{customdata}<extra></extra>",
            )
        )

    ref_legend_shown: set[str] = set()
    for (plugin, attack), points in ref_rows.groupby([ui.PLUGIN_COLUMN, "attack"], sort=False):
        plugin_key = str(plugin)
        color = report_mgr.plugin_color(plugin_key)
        ref_name = f"{ui.plugin_label(plugin_key)} (odniesienie)"
        hover_texts = [_degradation_hover_text(row, metric) for row in points.to_dict("records")]
        figure.add_trace(
            go.Scatter(
                x=points[x_column],
                y=points[y_column],
                error_y=_trace_whiskers(points, metric) if len(points) <= 6 else None,
                mode="markers",
                marker={
                    "symbol": symbols[str(attack)],
                    "color": color,
                    "size": REFERENCE_POINT_SIZE,
                    "line": {"color": REFERENCE_BORDER_COLOR, "width": 1.8},
                },
                name=ref_name,
                legendgroup=ref_name,
                showlegend=ref_name not in ref_legend_shown,
                customdata=hover_texts,
                hovertemplate="%{customdata}<extra></extra>",
            )
        )
        ref_legend_shown.add(ref_name)

    for attack in report_mgr.attack_names(frame):
        figure.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="markers",
                marker={"symbol": symbols[attack], "color": DEGRADATION_LEGEND_MARKER_COLOR, "size": 10},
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
    return figure, not show_whiskers


def _tradeoff_chart(frame: pd.DataFrame, scenario: report_mgr.Scenario, context: ChartContext) -> None:
    """BER po atakach (równe ważenie kategorii w obrębie rodziny) w funkcji PSNR osadzenia: duże punkty + krzywa LOESS."""
    quality_metric, robustness_metric = scenario.metrics
    x_column = f"{quality_metric}{report_mgr.MEAN_SUFFIX}"
    y_column = f"{robustness_metric}{report_mgr.MEAN_SUFFIX}"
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
    figure = go.Figure()
    used_approximation = False
    direct_x: list[float] = []
    direct_y: list[float] = []
    direct_labels: list[str] = []

    for series_name, points in ordered.groupby(FAMILY_SERIES_COLUMN, sort=False):
        plugin = str(points[ui.PLUGIN_COLUMN].iloc[0])
        family = str(points[report_mgr.FAMILY_COLUMN].iloc[0])
        color = report_mgr.plugin_color(plugin)
        symbol = FAMILY_SYMBOLS[family]
        dash = FAMILY_LINE_DASHES[family]
        x_vals = points[x_column].to_numpy(dtype=float)
        y_vals = points[y_column].to_numpy(dtype=float)
        hover_texts = [_tradeoff_hover_text(row, quality_metric, robustness_metric) for row in points.to_dict("records")]
        dense = len(points) > report_mgr.TRADEOFF_ANNOTATE_MAX

        if dense:
            ci_low = points[f"{robustness_metric}{report_mgr.CI_LOW_SUFFIX}"].to_numpy(dtype=float)
            ci_high = points[f"{robustness_metric}{report_mgr.CI_HIGH_SUFFIX}"].to_numpy(dtype=float)
            _add_uncertainty_ribbon(figure, x_vals, ci_low, ci_high, color, RIBBON_ALPHA)
        if len(points) >= 3:
            gx, gy = report_mgr.approximation_curve(x_vals, y_vals, metric=robustness_metric)
            used_approximation = True
            figure.add_trace(
                go.Scatter(
                    x=gx,
                    y=gy,
                    mode="lines",
                    line={"color": color, "width": APPROXIMATION_LINE_WIDTH, "dash": dash},
                    name=str(series_name),
                    legendgroup=str(series_name),
                    hoverinfo="skip",
                )
            )
        elif len(points) == 2:
            figure.add_trace(
                go.Scatter(
                    x=x_vals,
                    y=y_vals,
                    mode="lines",
                    line={"color": color, "width": APPROXIMATION_LINE_WIDTH, "dash": dash},
                    name=str(series_name),
                    legendgroup=str(series_name),
                    hoverinfo="skip",
                )
            )

        error_x = (
            None
            if dense
            else {
                "type": "data",
                "symmetric": False,
                "array": points[f"{quality_metric}{CI_PLUS_SUFFIX}"],
                "arrayminus": points[f"{quality_metric}{CI_MINUS_SUFFIX}"],
                "color": report_mgr.rgba_color(color, 0.7),
                "thickness": 1.8,
            }
        )
        error_y = (
            None
            if dense
            else {
                "type": "data",
                "symmetric": False,
                "array": points[f"{robustness_metric}{CI_PLUS_SUFFIX}"],
                "arrayminus": points[f"{robustness_metric}{CI_MINUS_SUFFIX}"],
                "color": report_mgr.rgba_color(color, 0.7),
                "thickness": 1.8,
            }
        )
        figure.add_trace(
            go.Scatter(
                x=x_vals,
                y=y_vals,
                error_x=error_x,
                error_y=error_y,
                mode="markers",
                marker={
                    "size": SWEEP_POINT_SIZE if dense else LARGE_POINT_SIZE,
                    "symbol": symbol,
                    "color": color,
                    "line": {"color": REFERENCE_BORDER_COLOR if len(points) == 1 else POINT_BORDER_COLOR, "width": 1.6 if len(points) == 1 else 1.1},
                },
                name=str(series_name),
                legendgroup=str(series_name),
                showlegend=len(points) < 2,
                customdata=hover_texts,
                hovertemplate="%{customdata}<extra></extra>",
            )
        )
        if len(points) == 1:
            ci_up = float(points[f"{robustness_metric}{CI_PLUS_SUFFIX}"].iloc[0])
            direct_x.append(float(x_vals[0]))
            direct_y.append(float(y_vals[0]) + (ci_up if np.isfinite(ci_up) else 0.0))
            direct_labels.append(str(points[SERIES_COLUMN].iloc[0]))

    if direct_labels:
        figure.add_trace(
            go.Scatter(
                x=direct_x,
                y=direct_y,
                mode="text",
                text=direct_labels,
                textposition="top center",
                textfont={"size": 12},
                hoverinfo="skip",
                showlegend=False,
            )
        )

    figure.update_layout(
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "left", "x": 0.0, "title": {"text": f"{FAMILY_LEGEND_TITLE}: "}},
    )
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
        zero_floor=True,
        top_padding=True,
        alt="Kompromis niewidoczność (PSNR) a odporność (średni BER) dla wybranych algorytmów",
    )
    if used_approximation:
        st.caption(
            f"Krzywa kompromisu: {report_mgr.APPROXIMATION_METHOD_LABEL}; pasmo lub wąsy – 95% CI po obrazach."
        )


def _attack_param_chart(frame: pd.DataFrame, scenario: report_mgr.Scenario, context: ChartContext) -> None:
    """Dwa wykresy w funkcji parametru ataku: duże punkty + krzywa aproksymacji LOESS dla metryki odporności i PSNR po ataku."""
    axis_title = ui.attack_param_texts(str(scenario.attack), str(scenario.param))[0]
    robustness_column, quality_column = st.columns(2)
    thresholds = report_mgr.ATTACKED_BER_THRESHOLDS if context.metric == BER_METRIC else None
    dense_hidden = False
    with robustness_column:
        fig_rob, hidden_rob = _series_line(frame, context.metric, axis_title)
        dense_hidden = dense_hidden or hidden_rob
        _show_chart(
            fig_rob,
            axis_title,
            context.metric,
            f"{context.key}-robustness",
            thresholds=thresholds,
            zero_floor=context.metric == BER_METRIC,
            alt=f"{report_mgr.METRIC_AXIS_TITLES.get(context.metric, context.metric)} w funkcji {axis_title}",
        )
    with quality_column:
        if report_mgr.has_values(frame, f"{ATTACK_QUALITY_METRIC}{report_mgr.MEAN_SUFFIX}"):
            fig_qual, hidden_qual = _series_line(frame, ATTACK_QUALITY_METRIC, axis_title)
            dense_hidden = dense_hidden or hidden_qual
            _show_chart(
                fig_qual,
                axis_title,
                ATTACK_QUALITY_METRIC,
                f"{context.key}-attack-quality",
                alt=f"PSNR po ataku w funkcji {axis_title}",
            )
        else:
            st.caption(
                f"Brak {ATTACK_QUALITY_METRIC} w {storage_mgr.RESULTS_NAME} – sesja zapisana przed dodaniem kolumny "
                "(wiersze starszych sesji mają wartość pustą)."
            )
    st.caption(f"{APPROXIMATION_CAPTION} {DENSE_WHISKER_CAPTION}" if dense_hidden else APPROXIMATION_CAPTION)


def _plugin_param_chart(frame: pd.DataFrame, scenario: report_mgr.Scenario, context: ChartContext) -> None:
    """PSNR i SSIM (``none``) oraz BER i NCC (warianty ataku) w funkcji parametru: punkty + krzywa aproksymacji LOESS."""
    axis_title = ui.plugin_param_title(str(scenario.plugin), str(scenario.param))
    unattacked = frame[frame["attack"] == metrics.NO_ATTACK]
    plugin_key = str(scenario.plugin)
    plugin_clr = report_mgr.plugin_color(plugin_key)
    numeric_values = all(
        isinstance(value, int | float) and not isinstance(value, bool) for value in frame[report_mgr.VALUE_COLUMN].unique()
    )
    n_values = frame[report_mgr.VALUE_COLUMN].nunique()
    dense_points = n_values > report_mgr.DENSE_WHISKER_MAX

    for column, metric in zip(st.columns(2), report_mgr.PLUGIN_SWEEP_QUALITY_METRICS, strict=True):
        ordered = unattacked.sort_values(report_mgr.VALUE_COLUMN, kind="stable")
        y_col = f"{metric}{report_mgr.MEAN_SUFFIX}"
        hover_texts = [_series_hover_text(row, metric) for row in ordered.to_dict("records")]
        figure = go.Figure()
        if numeric_values and not ordered.empty:
            x_vals = ordered[report_mgr.VALUE_COLUMN].to_numpy(dtype=float)
            y_vals = ordered[y_col].to_numpy(dtype=float)
            y_low = ordered[f"{metric}{report_mgr.MIN_SUFFIX}"].to_numpy(dtype=float)
            y_high = ordered[f"{metric}{report_mgr.MAX_SUFFIX}"].to_numpy(dtype=float)
            _add_uncertainty_ribbon(figure, x_vals, y_low, y_high, plugin_clr, RIBBON_ALPHA)
            gx, gy = report_mgr.approximation_curve(x_vals, y_vals, metric=metric)
            figure.add_trace(
                go.Scatter(
                    x=gx,
                    y=gy,
                    mode="lines",
                    line={"color": plugin_clr, "width": APPROXIMATION_LINE_WIDTH},
                    name=ui.plugin_label(plugin_key),
                    hoverinfo="skip",
                )
            )
            figure.add_trace(
                go.Scatter(
                    x=x_vals,
                    y=y_vals,
                    mode="markers",
                    marker={
                        "size": SWEEP_POINT_SIZE if dense_points else LARGE_POINT_SIZE,
                        "color": plugin_clr,
                        "line": {"color": POINT_BORDER_COLOR, "width": 1.0},
                    },
                    showlegend=False,
                    customdata=hover_texts,
                    hovertemplate="%{customdata}<extra></extra>",
                )
            )
        else:
            figure.add_trace(
                go.Scatter(
                    x=ordered[report_mgr.VALUE_COLUMN].astype(str),
                    y=ordered[y_col],
                    error_y=_trace_whiskers(ordered, metric),
                    mode="lines+markers",
                    line={"color": plugin_clr, "width": APPROXIMATION_LINE_WIDTH},
                    marker={"size": LARGE_POINT_SIZE, "color": plugin_clr, "line": {"color": POINT_BORDER_COLOR, "width": 1.1}},
                    name=ui.plugin_label(plugin_key),
                    customdata=hover_texts,
                    hovertemplate="%{customdata}<extra></extra>",
                )
            )
        figure.update_layout(showlegend=False)
        with column:
            _show_chart(
                figure,
                axis_title,
                metric,
                f"{context.key}-{metric}",
                alt=f"{report_mgr.METRIC_AXIS_TITLES.get(metric, metric)} w funkcji {axis_title}",
            )

    attack_variants = list(dict.fromkeys(frame[ATTACK_COLUMN]))
    attack_symbols = {
        attack: ATTACK_SYMBOLS[index % len(ATTACK_SYMBOLS)] for index, attack in enumerate(report_mgr.ordered_attacks(frame["attack"].unique()))
    }
    show_multi_whiskers = not (dense_points and len(attack_variants) > 2)

    for column, metric in zip(st.columns(2), report_mgr.PLUGIN_SWEEP_ROBUSTNESS_METRICS, strict=True):
        y_col = f"{metric}{report_mgr.MEAN_SUFFIX}"
        figure = go.Figure()
        for index, attack_variant in enumerate(attack_variants):
            sub = frame[frame[ATTACK_COLUMN] == attack_variant].sort_values(report_mgr.VALUE_COLUMN, kind="stable")
            if sub.empty:
                continue
            attack_name = str(sub["attack"].iloc[0])
            color = report_mgr.PLUGIN_PALETTE[index % len(report_mgr.PLUGIN_PALETTE)]
            symbol = attack_symbols.get(attack_name, "circle")
            hover_texts = [_series_hover_text(row, metric, include_attack=True) for row in sub.to_dict("records")]
            if numeric_values:
                x_vals = sub[report_mgr.VALUE_COLUMN].to_numpy(dtype=float)
                y_vals = sub[y_col].to_numpy(dtype=float)
                if len(attack_variants) <= 2 and dense_points:
                    _add_uncertainty_ribbon(
                        figure,
                        x_vals,
                        sub[f"{metric}{report_mgr.MIN_SUFFIX}"].to_numpy(dtype=float),
                        sub[f"{metric}{report_mgr.MAX_SUFFIX}"].to_numpy(dtype=float),
                        color,
                        RIBBON_ALPHA,
                    )
                gx, gy = report_mgr.approximation_curve(x_vals, y_vals, metric=metric)
                figure.add_trace(
                    go.Scatter(
                        x=gx,
                        y=gy,
                        mode="lines",
                        line={"color": color, "width": 2.4},
                        name=attack_variant,
                        legendgroup=attack_variant,
                        hoverinfo="skip",
                    )
                )
                figure.add_trace(
                    go.Scatter(
                        x=x_vals,
                        y=y_vals,
                        error_y=_trace_whiskers(sub, metric) if (show_multi_whiskers and not dense_points) else None,
                        mode="markers",
                        marker={
                            "size": DENSE_POINT_SIZE if dense_points else 11,
                            "symbol": symbol,
                            "color": color,
                            "line": {"color": POINT_BORDER_COLOR, "width": 0.9},
                        },
                        name=attack_variant,
                        legendgroup=attack_variant,
                        showlegend=False,
                        customdata=hover_texts,
                        hovertemplate="%{customdata}<extra></extra>",
                    )
                )
            else:
                figure.add_trace(
                    go.Scatter(
                        x=sub[report_mgr.VALUE_COLUMN].astype(str),
                        y=sub[y_col],
                        error_y=_trace_whiskers(sub, metric) if show_multi_whiskers else None,
                        mode="lines+markers",
                        line={"color": color, "width": 2.4},
                        marker={"size": 11, "symbol": symbol, "color": color, "line": {"color": POINT_BORDER_COLOR, "width": 1.0}},
                        name=attack_variant,
                        customdata=hover_texts,
                        hovertemplate="%{customdata}<extra></extra>",
                    )
                )
        figure.update_layout(legend_title_text=ATTACK_AXIS_TITLE)
        with column:
            _show_chart(
                figure,
                axis_title,
                metric,
                f"{context.key}-{metric}",
                zero_floor=metric == BER_METRIC,
                alt=f"{report_mgr.METRIC_AXIS_TITLES.get(metric, metric)} w funkcji {axis_title} dla wariantów ataku",
            )
    if numeric_values:
        st.caption(f"{APPROXIMATION_CAPTION} {DENSE_WHISKER_CAPTION}" if not show_multi_whiskers else APPROXIMATION_CAPTION)


def _ber_matrix_chart(frame: pd.DataFrame, scenario: report_mgr.Scenario, context: ChartContext) -> None:
    """Mapa ciepła średniego BER: wiersze algorytmy, kolumny warianty ataku (z ``none``), przewijana dla > 18 wariantów."""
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
            textfont={"color": "#F8FAFC", "size": 11},
            customdata=np.dstack([shares.to_numpy(dtype=float), counts.to_numpy(dtype=float)]),
            hovertemplate=(
                f"<b>%{{y}}</b><br>%{{x}}<br><b>Średni BER:</b> %{{z:.{decimals}f}}"
                f"<br>{PASSED_SHARE_TITLE}: %{{customdata[0]:.{PASSED_SHARE_DECIMALS}f}}"
                f"<br>{metrics.SUMMARY_COUNT_COLUMN}: %{{customdata[1]:.0f}}<extra></extra>"
            ),
            colorbar={"title": {"text": f"Średni BER (0 – {metrics.RANDOM_GUESS_BER})"}},
        )
    )
    figure.update_yaxes(autorange="reversed", dtick=1, automargin=True)
    figure.update_xaxes(automargin=True)
    matrix_height = max(CHART_HEIGHT, BER_MATRIX_ROW_HEIGHT * len(series) + BER_MATRIX_PADDING)
    if len(series) > BER_MATRIX_SCROLL_ROWS:
        st.caption(
            f"Macierz obejmuje {len(series)} wariantów algorytmów × {len(attacks)} wariantów ataku – przewiń okno poniżej, "
            "aby obejrzeć wszystkie wiersze."
        )
        with st.container(height=BER_MATRIX_VIEWPORT_HEIGHT, border=False):
            _show_chart(
                figure,
                ATTACK_AXIS_TITLE,
                None,
                context.key,
                y_title=SERIES_AXIS_TITLE,
                height=matrix_height,
                alt=f"Mapa ciepła średniego BER dla {len(series)} wariantów algorytmów i {len(attacks)} wariantów ataku",
            )
        return
    _show_chart(
        figure,
        ATTACK_AXIS_TITLE,
        None,
        context.key,
        y_title=SERIES_AXIS_TITLE,
        height=matrix_height,
        alt=f"Mapa ciepła średniego BER dla {len(series)} wariantów algorytmów i {len(attacks)} wariantów ataku",
    )


def _matrix(frame: pd.DataFrame, values: str, rows: Sequence[str], columns: Sequence[str]) -> pd.DataFrame:
    pivot = frame.pivot_table(index=SERIES_COLUMN, columns=ATTACK_COLUMN, values=values, aggfunc="first")
    return pivot.reindex(index=list(rows), columns=list(columns))


def _marks_chart(frame: pd.DataFrame, scenario: report_mgr.Scenario, context: ChartContext) -> None:
    """Siatka znaków odzyskanych: przy > 10 wariantach próbka przekrojowa lub stronicowanie dla zachowania czytelności."""
    images = list(dict.fromkeys(frame[report_mgr.IMAGE_COLUMN]))
    image = context.image if context.image in images else images[0]
    rows = frame[frame[report_mgr.IMAGE_COLUMN] == image]
    all_series = list(dict.fromkeys(rows[SERIES_COLUMN]))
    selected_series = _select_marks_series(rows, all_series, context.key)
    visible = rows[rows[SERIES_COLUMN].isin(selected_series)]
    grid_columns = _mark_grid_columns(visible)
    _reference_mark_row(context.session, image, grid_columns)
    for series, points in visible.groupby(SERIES_COLUMN, sort=False):
        ui.badge_row([(str(series), "blue")])
        records = points.sort_values("attack", key=report_mgr.attack_rank, kind="stable").to_dict("records")
        for start in range(0, len(records), grid_columns):
            for column, row in zip(st.columns(grid_columns), records[start : start + grid_columns]):
                with column:
                    _recovered_mark_cell(context.session, row)


def _select_marks_series(rows: pd.DataFrame, all_series: Sequence[str], key_prefix: str) -> list[str]:
    """Dla dużych sesji (> 10 wariantów) daje wybór próbki przekrojowej albo kolejnych stron bez przeciążania widoku."""
    page_size = report_mgr.MAX_MARK_SERIES_PAGE
    if len(all_series) <= page_size:
        return list(all_series)
    sample = report_mgr.representative_series(rows, label_column=SERIES_COLUMN, max_items=page_size)
    options: dict[str, list[str]] = {
        f"Próbka przekrojowa ({len(sample)} z {len(all_series)} wariantów)": sample,
    }
    total_pages = int(np.ceil(len(all_series) / page_size))
    for page in range(total_pages):
        start = page * page_size
        chunk = list(all_series[start : start + page_size])
        options[f"Strona {page + 1}/{total_pages} (warianty {start + 1}–{start + len(chunk)})"] = chunk
    option_labels = list(options)
    choice = st.selectbox(
        "Zakres wariantów siatki znaków",
        option_labels,
        key=ui.options_key(f"{MARKS_PAGE_KEY_PREFIX}-{key_prefix}", tuple(all_series)),
        help="Próbka przekrojowa pokazuje wtyczki odniesienia oraz równomiernie wybrane punkty przebiegu; strony dają pełną listę.",
    )
    return options[choice]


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


def _series_line(frame: pd.DataFrame, value_metric: str, param_label: str) -> tuple[go.Figure, bool]:
    """Przebieg parametru ataku: duże punkty + linia aproksymacji LOESS i półprzezroczyste pasmo dla gęstych serii."""
    colors, variants = _series_styles(frame)
    y_col = f"{value_metric}{report_mgr.MEAN_SUFFIX}"
    numeric_values = all(
        isinstance(value, int | float) and not isinstance(value, bool) for value in frame[report_mgr.VALUE_COLUMN].unique()
    )
    n_values = frame[report_mgr.VALUE_COLUMN].nunique()
    dense_series = len(colors) > report_mgr.BAR_LABEL_MAX_ITEMS
    dense_points = n_values > report_mgr.DENSE_WHISKER_MAX
    show_whiskers = not dense_series and not (dense_points and len(colors) > 2)
    figure = go.Figure()
    legend_plugins: set[str] = set()

    for label in colors:
        sub = frame[frame[SERIES_COLUMN] == label].sort_values(report_mgr.VALUE_COLUMN, kind="stable")
        if sub.empty:
            continue
        plugin = str(sub[ui.PLUGIN_COLUMN].iloc[0])
        color = report_mgr.plugin_color(plugin) if dense_series else colors[label]
        symbol = VARIANT_SYMBOLS[variants.get(label, 0) % len(VARIANT_SYMBOLS)]
        legend_name = ui.plugin_label(plugin) if dense_series else label
        show_legend = (plugin not in legend_plugins) if dense_series else True
        legend_group = plugin if dense_series else label
        legend_plugins.add(plugin)
        hover_texts = [
            _series_hover_text(row, value_metric, extra_line=f"{param_label}: {row[report_mgr.VALUE_COLUMN]}")
            for row in sub.to_dict("records")
        ]
        if numeric_values:
            x_vals = sub[report_mgr.VALUE_COLUMN].to_numpy(dtype=float)
            y_vals = sub[y_col].to_numpy(dtype=float)
            if dense_points and len(colors) <= 2:
                _add_uncertainty_ribbon(
                    figure,
                    x_vals,
                    sub[f"{value_metric}{report_mgr.MIN_SUFFIX}"].to_numpy(dtype=float),
                    sub[f"{value_metric}{report_mgr.MAX_SUFFIX}"].to_numpy(dtype=float),
                    color,
                    RIBBON_ALPHA,
                )
            gx, gy = report_mgr.approximation_curve(x_vals, y_vals, metric=value_metric)
            figure.add_trace(
                go.Scatter(
                    x=gx,
                    y=gy,
                    mode="lines",
                    line={"color": color, "width": 1.8 if dense_series else APPROXIMATION_LINE_WIDTH},
                    opacity=0.65 if dense_series else 0.95,
                    name=legend_name,
                    legendgroup=legend_group,
                    showlegend=show_legend,
                    hoverinfo="skip",
                )
            )
            figure.add_trace(
                go.Scatter(
                    x=x_vals,
                    y=y_vals,
                    error_y=_trace_whiskers(sub, value_metric) if (show_whiskers and not dense_points) else None,
                    mode="markers",
                    marker={
                        "size": DENSE_POINT_SIZE if (dense_points or dense_series) else 11,
                        "symbol": symbol,
                        "color": color,
                        "line": {"color": POINT_BORDER_COLOR, "width": 0.9},
                    },
                    name=legend_name,
                    legendgroup=legend_group,
                    showlegend=False,
                    customdata=hover_texts,
                    hovertemplate="%{customdata}<extra></extra>",
                )
            )
        else:
            figure.add_trace(
                go.Scatter(
                    x=sub[report_mgr.VALUE_COLUMN].astype(str),
                    y=sub[y_col],
                    error_y=_trace_whiskers(sub, value_metric) if show_whiskers else None,
                    mode="lines+markers",
                    line={"color": color, "width": APPROXIMATION_LINE_WIDTH},
                    marker={"size": 11, "symbol": symbol, "color": color, "line": {"color": POINT_BORDER_COLOR, "width": 1.0}},
                    name=legend_name,
                    legendgroup=legend_group,
                    showlegend=show_legend,
                    customdata=hover_texts,
                    hovertemplate="%{customdata}<extra></extra>",
                )
            )
    figure.update_layout(legend_title_text=SERIES_AXIS_TITLE)
    return figure, not show_whiskers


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


def _bar_value_labels(values: pd.Series, metric: str) -> list[str]:
    """Podpisy wartości liczbowych nad słupkami; ``NaN`` (brak wtyczki w jednej z sesji) daje pusty napis."""
    return ["" if pd.isna(value) else ui.format_metric(metric, value) for value in values]


def _metric_hover_lines(row: Mapping[str, Any], metric: str, include_minmax: bool = True, include_count: bool = True) -> str:
    """Czytelne wiersze dymku metryki bez surowego ``NaN`` (dla ``n = 1`` nie wyświetla nieistniejącego 95% CI)."""
    title = report_mgr.METRIC_AXIS_TITLES.get(metric, metric)
    mean_value = row.get(f"{metric}{report_mgr.MEAN_SUFFIX}")
    lines = [f"<b>{title}:</b> {ui.format_metric(metric, mean_value)}"]
    count = int(row.get(metrics.SUMMARY_COUNT_COLUMN, 0)) if pd.notna(row.get(metrics.SUMMARY_COUNT_COLUMN)) else 0
    if count >= 2:
        ci_low = row.get(f"{metric}{report_mgr.CI_LOW_SUFFIX}")
        ci_high = row.get(f"{metric}{report_mgr.CI_HIGH_SUFFIX}")
        if pd.notna(ci_low) and pd.notna(ci_high):
            lines.append(f"95% CI: [{ui.format_metric(metric, ci_low)}; {ui.format_metric(metric, ci_high)}]")
        val_min = row.get(f"{metric}{report_mgr.MIN_SUFFIX}")
        val_max = row.get(f"{metric}{report_mgr.MAX_SUFFIX}")
        if include_minmax and pd.notna(val_min) and pd.notna(val_max):
            lines.append(f"Zakres min–max: [{ui.format_metric(metric, val_min)}; {ui.format_metric(metric, val_max)}]")
        if include_count:
            lines.append(f"n = {count} obrazów")
    elif include_count:
        lines.append("n = 1 (brak 95% CI dla 1 obrazu)")
    return "<br>".join(lines)


def _series_hover_text(
    row: Mapping[str, Any], metric: str, include_attack: bool = False, extra_line: str = ""
) -> str:
    parts = [f"<b>{row[SERIES_COLUMN]}</b>"]
    if include_attack and ATTACK_COLUMN in row:
        parts.append(str(row[ATTACK_COLUMN]))
    if extra_line:
        parts.append(extra_line)
    parts.append(_metric_hover_lines(row, metric))
    return "<br>".join(parts)


def _degradation_hover_text(row: Mapping[str, Any], metric: str) -> str:
    attack_psnr = ui.format_metric(ATTACK_QUALITY_METRIC, row.get(f"{ATTACK_QUALITY_METRIC}{report_mgr.MEAN_SUFFIX}"))
    parts = [
        f"<b>{row[SERIES_COLUMN]}</b>",
        str(row[ATTACK_COLUMN]),
        f"<b>{report_mgr.METRIC_AXIS_TITLES[ATTACK_QUALITY_METRIC]}:</b> {attack_psnr}",
        _metric_hover_lines(row, metric),
    ]
    return "<br>".join(parts)


def _tradeoff_hover_text(row: Mapping[str, Any], quality_metric: str, robustness_metric: str) -> str:
    parts = [
        f"<b>{row[SERIES_COLUMN]}</b>",
        str(row[report_mgr.FAMILY_LABEL_COLUMN]),
        _metric_hover_lines(row, quality_metric, include_minmax=False, include_count=False),
        _metric_hover_lines(row, robustness_metric, include_minmax=False, include_count=True),
    ]
    n_attacks = row.get(report_mgr.ATTACK_COUNT_COLUMN)
    atk_min = row.get(f"{robustness_metric}{report_mgr.ATTACK_MIN_SUFFIX}")
    atk_max = row.get(f"{robustness_metric}{report_mgr.ATTACK_MAX_SUFFIX}")
    if pd.notna(n_attacks):
        line = f"Kategorie ataków: {int(n_attacks)}"
        if pd.notna(atk_min) and pd.notna(atk_max):
            line += f" (zakres [{ui.format_metric(robustness_metric, atk_min)}; {ui.format_metric(robustness_metric, atk_max)}])"
        parts.append(line)
    return "<br>".join(parts)


def _plugin_name_rank(frame: pd.DataFrame) -> Callable[[pd.Series], pd.Series]:
    """Klucz sortowania: nazwa algorytmu według kolejności rejestru, pozostałe kolumny bez zmian."""
    order = {ui.plugin_label(plugin): rank for rank, plugin in enumerate(report_mgr.plugin_order(frame[ui.PLUGIN_COLUMN]))}
    return lambda column: column.map(order) if column.name == PLUGIN_NAME_COLUMN else column


def _series_styles(frame: pd.DataFrame) -> SeriesStyles:
    """Kolory z jednolitej palety ``report_mgr.series_variant_colors`` oraz numer wariantu ``params``."""
    colors = report_mgr.series_variant_colors(frame, label_column=SERIES_COLUMN)
    variants: dict[str, int] = {}
    for _, labels in frame.groupby(ui.PLUGIN_COLUMN, sort=False)[SERIES_COLUMN]:
        for position, label in enumerate(dict.fromkeys(labels)):
            variants[str(label)] = position
    return colors, variants


def _apply_y_padding(
    figure: go.Figure,
    metric: str | None,
    zero_floor: bool,
    top_padding: bool,
    threshold_values: Sequence[float] = (),
) -> None:
    """Margines dolny dla BER (0.000 nie ucięte ramką) i górny luz osi Y z zachowaniem widoczności progów."""
    y_values: list[float] = []
    lower_values: list[float] = []
    upper_values: list[float] = []
    for trace in figure.data:
        raw_y = getattr(trace, "y", None)
        if raw_y is None:
            continue
        err_y = getattr(trace, "error_y", None)
        plus_array = getattr(err_y, "array", None) if err_y is not None else None
        minus_array = getattr(err_y, "arrayminus", None) if err_y is not None else None
        for index, item in enumerate(raw_y):
            if item is None:
                continue
            value = float(item)
            if not np.isfinite(value):
                continue
            y_values.append(value)
            upper = value
            lower = value
            if plus_array is not None and index < len(plus_array) and plus_array[index] is not None:
                delta = float(plus_array[index])
                if np.isfinite(delta):
                    upper = value + delta
            if minus_array is not None and index < len(minus_array) and minus_array[index] is not None:
                delta = float(minus_array[index])
                if np.isfinite(delta):
                    lower = value - delta
            lower_values.append(lower)
            upper_values.append(upper)
    if not y_values:
        return
    if zero_floor and metric == BER_METRIC and min(y_values) >= -1e-6:
        highest = max(max(upper_values), metrics.RANDOM_GUESS_BER, *(float(v) for v in threshold_values))
        figure.update_yaxes(range=[report_mgr.ZERO_FLOOR_MARGIN, highest * 1.12])
        return
    if not top_padding:
        return
    finite_thresholds = [float(v) for v in threshold_values if np.isfinite(float(v))]
    low = min([*lower_values, *finite_thresholds])
    high = max([*upper_values, *finite_thresholds])
    span = high - low
    pad = span * 0.16 if span > 1e-9 else max(abs(high) * 0.12, 0.05)
    bottom = low - pad * 0.55
    top = high + pad
    if metric in (BER_METRIC, "embed_time_s", "extract_time_s") and low >= 0.0:
        bottom = max(bottom, -pad * 0.18)
    figure.update_yaxes(range=[bottom, top])


def _apply_zero_floor(figure: go.Figure, metric: str | None) -> None:
    """Niewielki dolny margines osi Y dla BER na wykresach punktowo-liniowych, by 0.000 nie było ucięte ramką."""
    _apply_y_padding(figure, metric, zero_floor=True, top_padding=False)


def _show_chart(
    figure: go.Figure,
    x_title: str,
    metric: str | None,
    key: str,
    y_title: str | None = None,
    thresholds: Sequence[report_mgr.Threshold] | None = None,
    height: int = CHART_HEIGHT,
    zero_floor: bool = False,
    top_padding: bool = False,
    alt: str | None = None,
) -> None:
    """Tytuły osi z metryką i jednostką, linie progów z ``core.metrics`` (``gui.md`` §8), dymek 2× i ``theme="streamlit"``.

    Progi i opisy pochodzą z ``report_mgr.METRIC_THRESHOLDS`` (te same co w raporcie PDF). Dla BER dochodzi
    kropkowana linia odczytu losowego ``report_mgr.RANDOM_GUESS_LABEL``; ``thresholds`` zastępuje domyślne
    progi metryki (odporność na atak, przebieg parametru ataku, degradacja, kompromis, FPR – tylko próg po ataku).
    """
    active_thresholds = report_mgr.METRIC_THRESHOLDS.get(metric or "", ()) if thresholds is None else thresholds
    for value, text in active_thresholds:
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
    if zero_floor or top_padding:
        _apply_y_padding(
            figure,
            metric,
            zero_floor=zero_floor,
            top_padding=top_padding,
            threshold_values=[threshold.value for threshold in active_thresholds],
        )
    resolved_y_title = y_title or report_mgr.METRIC_AXIS_TITLES.get(metric or "", "")
    if x_title:
        figure.update_xaxes(title_text=x_title)
    if resolved_y_title:
        figure.update_yaxes(title_text=resolved_y_title, col=1) if getattr(figure, "_grid_ref", None) else figure.update_yaxes(
            title_text=resolved_y_title
        )
    figure.update_layout(
        height=height,
        margin=CHART_MARGIN,
        hoverlabel={"font": {"size": HOVER_FONT_SIZE}},
    )
    alt_text = (alt or f"{resolved_y_title or 'Wykres'} względem {x_title or SERIES_AXIS_TITLE}").strip()
    st.plotly_chart(figure, theme="streamlit", key=key, config=dict(CHART_CONFIG), alt=alt_text)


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
    """Rozkład BER bez osadzenia: pudełko i punkty obrazów (albo podsumowanie punktowe przy > 12 wariantach)."""
    colors, _ = _series_styles(rows)
    dense = len(colors) > report_mgr.BAR_LABEL_MAX_ITEMS
    figure = px.box(
        rows,
        x=SERIES_COLUMN,
        y=BER_METRIC,
        color=SERIES_COLUMN,
        color_discrete_map=colors,
        points=False if dense else "all",
        category_orders={SERIES_COLUMN: list(colors)},
        hover_data={report_mgr.IMAGE_COLUMN: True, "reference_image": True, "ncc": ":.4f"},
    )
    figure.update_layout(showlegend=False)
    figure.update_yaxes(range=[0.0, max(float(rows[BER_METRIC].max()), metrics.RANDOM_GUESS_BER) + FPR_AXIS_MARGIN])
    _show_chart(
        figure,
        SERIES_AXIS_TITLE,
        BER_METRIC,
        "analysis-fpr-distribution",
        thresholds=report_mgr.ATTACKED_BER_THRESHOLDS,
        alt="Rozkład BER na obrazach nieznakowanych (plan FPR)",
    )


def _fpr_curve_chart(curve: pd.DataFrame, summary: pd.DataFrame) -> None:
    """Empiryczna krzywa FPR(τ) wariantów i referencja dwumianowa dla każdej pojemności ``K`` (linia kropkowana)."""
    colors, _ = _series_styles(curve)
    dense = len(colors) > report_mgr.BAR_LABEL_MAX_ITEMS
    figure = px.line(
        curve,
        x=report_mgr.FPR_TAU_COLUMN,
        y=metrics.FPR_COLUMN,
        color=SERIES_COLUMN,
        color_discrete_map=colors,
        markers=not dense,
        category_orders={SERIES_COLUMN: list(colors)},
    )
    figure.update_traces(
        marker={"size": 9},
        hovertemplate="<b>%{fullData.name}</b><br>Próg τ: %{x:.2f}<br><b>FPR:</b> %{y:.3f}<extra></extra>",
    )
    if dense:
        figure.update_layout(showlegend=False)
    for capacity in sorted(summary["capacity_bits"].astype(int).unique()):
        figure.add_trace(
            go.Scatter(
                x=metrics.FPR_THRESHOLDS,
                y=[metrics.binomial_fpr(int(capacity), tau) for tau in metrics.FPR_THRESHOLDS],
                mode="lines",
                line={"dash": RANDOM_GUESS_LINE_DASH, "color": BINOMIAL_LINE_COLOR},
                name=f"referencja dwumianowa (K = {capacity})",
                hovertemplate=f"<b>referencja dwumianowa (K = {capacity})</b><br>Próg τ: %{{x:.2f}}<br>FPR: %{{y:.3e}}<extra></extra>",
            )
        )
    figure.add_vline(
        x=metrics.BER_MAX_ATTACKED,
        line_dash=THRESHOLD_LINE_DASH,
        line_color=THRESHOLD_LINE_COLOR,
        annotation_text=FPR_TAU_TEXT,
        annotation_position="top left",
    )
    figure.update_yaxes(range=[-0.02, 1.02])
    figure.update_layout(legend_title_text=SERIES_AXIS_TITLE)
    _show_chart(
        figure,
        FPR_TAU_AXIS_TITLE,
        None,
        "analysis-fpr-curve",
        y_title=FPR_AXIS_TITLE,
        alt="Empiryczna krzywa FPR w funkcji progu BER oraz referencja dwumianowa",
    )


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
