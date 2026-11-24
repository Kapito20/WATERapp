"""Zakładka Analysis (dawny Dashboard): analiza statystyczna (benchmark), raport zbiorczy i wykresy z results.csv.

Odpowiedniki CLI: ``benchmark`` i ``report`` (``02_ARCHITECTURE.md`` §4), funkcje ``engine.benchmark()``
i ``metrics.summarize_results()``. Źródłem wyników jest ``results.csv`` bieżącej lub zapisanej sesji.
Układ: ``agents/prompts/gui.md`` §7.6, wykresy §8. Wykresy prezentują wyłącznie średnie,
odchylenia i liczebności z raportu zbiorczego; GUI nie liczy nowych statystyk.
"""

import json
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from core import engine, metrics, storage_mgr
from gui import views as ui

SOURCE_KEY: str = "dashboard-source"
QUEUE_KEY: str = "dashboard"
PLUGIN_FILTER_KEY: str = "dashboard-chart-plugins"
ATTACK_FILTER_KEY: str = "dashboard-chart-attacks"

ATTACK_LABEL_COLUMN: str = "attack_label"
SERIES_COLUMN: str = "series"
PLUGIN_COLUMN: str = "plugin"
MEAN_SUFFIX: str = "_mean"
STD_SUFFIX: str = "_std"

# Paleta kategoryczna: te same odcienie w stopniach dla tła jasnego i ciemnego, przypisane
# do wtyczek w stałej kolejności (bez cyklicznego powtarzania; nadmiarowe wtyczki – szary).
PLUGIN_PALETTE_LIGHT: tuple[str, ...] = ("#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948")
PLUGIN_PALETTE_DARK: tuple[str, ...] = ("#3987e5", "#d95926", "#199e70", "#c98500", "#d55181", "#0ca30c", "#9085e9", "#e66767")
OVERFLOW_COLOR: str = "#8a8984"
LIGHT_THEME: str = "light"
VARIANT_PATTERNS: tuple[str, ...] = ("", "/", "\\", "x", ".", "+")

CHART_HEIGHT: int = 420
THRESHOLD_LINE_DASH: str = "dash"
THRESHOLD_LINE_COLOR: str = "gray"

ROBUSTNESS_METRICS: Mapping[str, str] = {"ber": "BER", "ncc": "NCC"}
QUALITY_VARIANT: str = "Jakość obrazu"
COST_VARIANT: str = "Koszt obliczeniowy"
VARIANT_CHARTS: Mapping[str, tuple[tuple[str, str], ...]] = {
    QUALITY_VARIANT: (("psnr", "PSNR [dB]"), ("ssim", "SSIM")),
    COST_VARIANT: (("embed_time_s", "embed_time_s [s]"), ("extract_time_s", "extract_time_s [s]")),
}
THRESHOLDS: Mapping[str, tuple[tuple[float, str], ...]] = {
    "psnr": ((metrics.PSNR_MIN_DB, f"PSNR ≥ {metrics.PSNR_MIN_DB} dB"),),
    "ssim": ((metrics.SSIM_MIN, f"SSIM ≥ {metrics.SSIM_MIN}"),),
    "ber": (
        (metrics.BER_MAX_ATTACKED, f"BER ≤ {metrics.BER_MAX_ATTACKED} (po ataku)"),
        (metrics.BER_MAX_UNATTACKED, f"BER ≤ {metrics.BER_MAX_UNATTACKED} ({metrics.NO_ATTACK})"),
    ),
    "ncc": ((metrics.NCC_MIN, f"NCC ≥ {metrics.NCC_MIN}"),),
}


def render() -> None:
    """Źródło wyników, generator benchmarku, pasek KPI, raport zbiorczy i wykresy."""
    ui.page_header(
        "Analysis – Analiza statystyczna",
        "Benchmark przetwarza folder obrazów × kolejkę wtyczek × listę ataków; raport zbiorczy "
        "(średnia ± odchylenie, n) i wykresy pochodzą z results.csv bieżącej lub zapisanej sesji.",
    )
    session = _render_source()
    has_results = storage_mgr.results_path(session).is_file()
    with st.expander("Konfiguracja nowego benchmarku statystycznego", expanded=not has_results):
        _render_benchmark_generator()
    results = ui.session_results(session)
    summary = ui.session_summary(session)
    if results is None or summary is None:
        with st.container(border=True):
            st.subheader("Raport zbiorczy")
            st.info(
                "Brak results.csv w wybranej sesji. Uruchom benchmark w konfiguracji powyżej (zakładka Analysis) "
                "albo analizę pojedynczą w zakładce Lab."
            )
        return
    _render_kpis(results)
    _render_summary(summary)
    _render_charts(summary, results)


def _render_source() -> Path:
    with st.container(border=True):
        st.subheader("Źródło wyników")
        sessions = ui.session_choices()
        if st.session_state.get(SOURCE_KEY) not in sessions:
            st.session_state.pop(SOURCE_KEY, None)
        session = sessions[st.selectbox("Sesja (results.csv)", list(sessions), key=SOURCE_KEY)]
        st.caption(_session_description(session))
    return session


def _session_description(session: Path) -> str:
    location = ui.display_path(storage_mgr.results_path(session))
    if not storage_mgr.manifest_path(session).is_file():
        return f"{location} · brak manifest.json"
    manifest = storage_mgr.read_manifest(session)
    return (
        f"{location} · tryb: {manifest['mode']} · profil: {manifest['profile']} · "
        f"ładunek: {ui.format_payload(manifest['payload'])} · obrazy: {len(manifest['images'])}"
    )


def _render_benchmark_generator() -> None:
    folder_column, payload_column, plugin_column, attack_column = st.columns(4)
    with folder_column:
        st.markdown("**Zbiór obrazów**")
        folder = ui.dataset_folder_control("dashboard-folder")
    with payload_column:
        st.markdown("**Profil i ładunek**")
        logo = ui.logo_control("dashboard-logo")
    with plugin_column:
        st.markdown("**Kolejka algorytmów**")
        plugins = engine.discover_plugins()
        queue = ui.plugin_queue_editor(plugins, QUEUE_KEY)
    with attack_column:
        st.markdown("**Ataki i kaskady**")
        entries = ui.attack_entries_control("dashboard")

    with st.form("dashboard_form"):
        folder_column, payload_column, plugin_column, attack_column = st.columns(4)
        with folder_column:
            _render_folder_summary(folder)
        with payload_column:
            payload = ui.payload_controls("dashboard", default_mode=engine.PAYLOAD_RANDOM)
        with plugin_column:
            st.caption("Parametry wpisów kolejki – kafelki pod wierszem.")
        with attack_column:
            cascades = ui.cascade_queue_controls(entries, "dashboard")
            st.caption(ui.NONE_VARIANT_NOTE)
        requests = ui.plugin_queue_tiles(queue, plugins, QUEUE_KEY)
        missing = [] if folder is not None else ["folderu obrazów"]
        if not queue:
            missing.append("algorytmu (kolejka algorytmów)")
        ready = ui.action_ready(missing)
        distinct = ui.queue_distinct(requests)
        submitted = st.form_submit_button(
            "Uruchom benchmark",
            type="primary",
            width="stretch",
            disabled=not ready,
            on_click=_show_current_session,
            args=(plugins,),
        )
    if submitted and distinct and folder is not None:
        _run_benchmark(folder, requests, cascades, payload, logo)


def _render_folder_summary(folder: Path | None) -> None:
    if folder is None:
        st.caption("Brak folderu obrazów.")
        return
    st.caption(f"{ui.display_path(folder)}: {len(ui.image_files(folder))} obrazów (bez podkatalogów).")


def _show_current_session(plugins: Mapping[str, engine.PluginInfo]) -> None:
    """Wyniki benchmarku trafiają do bieżącej sesji, więc po kliknięciu źródłem wyników staje się ``current``.

    Kolejka z powtórzonym wpisem nie uruchamia benchmarku, więc źródło zostaje bez zmian.
    """
    if ui.queue_state_distinct(QUEUE_KEY, plugins):
        st.session_state[SOURCE_KEY] = ui.CURRENT_SESSION_LABEL


def _run_benchmark(
    folder: Path,
    requests: list[ui.PluginRequest],
    cascades: list[ui.AttackCascade],
    payload: ui.PayloadSettings,
    logo: Path,
) -> None:
    with ui.input_errors(), ui.progress_bar() as on_progress:
        report = engine.benchmark(
            folder,
            requests,
            cascades,
            profile=payload.profile,
            payload_mode=payload.mode,
            logo=logo,
            seed=payload.seed,
            on_progress=on_progress,
        )
        st.success(
            f"Benchmark zakończony: {len(report.results)} wierszy w {storage_mgr.RESULTS_NAME} bieżącej sesji."
        )
        ui.stage_errors(report.errors)


def _render_kpis(results: pd.DataFrame) -> None:
    passed_rows = int(results[ui.PASSED_COLUMN].map(ui.yes_no).eq(ui.YES).sum())
    counts = (
        ("Wiersze results.csv", len(results)),
        ("Obrazy", results["image"].nunique()),
        ("Wtyczki", results[PLUGIN_COLUMN].nunique()),
        (f"Wiersze {ui.PASSED_COLUMN} = {ui.YES}", passed_rows),
    )
    for column, (label, value) in zip(st.columns(len(counts)), counts, strict=True):
        column.metric(label, value, border=True)


def _render_summary(summary: pd.DataFrame) -> None:
    with st.container(border=True):
        st.subheader("Raport zbiorczy")
        st.caption(
            f"Grupowanie po {', '.join(metrics.SUMMARY_GROUP_COLUMNS)}; w komórkach metryk średnia ± odchylenie "
            f"standardowe próbkowe, {metrics.SUMMARY_COUNT_COLUMN} – liczba wierszy grupy (obrazów)."
        )
        column_config = {
            metric: st.column_config.TextColumn(metric, help="średnia ± odchylenie standardowe")
            for metric in metrics.SUMMARY_VALUE_COLUMNS
        }
        st.dataframe(_summary_table(summary), hide_index=True, column_config=column_config)


def _summary_table(summary: pd.DataFrame) -> pd.DataFrame:
    table = summary[[*metrics.SUMMARY_GROUP_COLUMNS, metrics.SUMMARY_COUNT_COLUMN]].copy()
    table[PLUGIN_COLUMN] = ui.plugin_labels(table[PLUGIN_COLUMN])
    for metric in metrics.SUMMARY_VALUE_COLUMNS:
        means, deviations = summary[f"{metric}{MEAN_SUFFIX}"], summary[f"{metric}{STD_SUFFIX}"]
        table[metric] = [_format_mean_std(metric, mean, std) for mean, std in zip(means, deviations, strict=True)]
    return table


def _format_mean_std(metric: str, mean: Any, std: Any) -> str:
    return f"{ui.format_metric(metric, mean)} ± {ui.format_metric(metric, std)}"


def _render_charts(summary: pd.DataFrame, results: pd.DataFrame) -> None:
    frame = _chart_frame(summary)
    with st.container(border=True):
        st.subheader("Wykresy porównawcze")
        plugin_column, attack_column = st.columns(2)
        with plugin_column:
            plugins = _view_filter(
                "Algorytmy na wykresach",
                list(dict.fromkeys(frame[PLUGIN_COLUMN])),
                PLUGIN_FILTER_KEY,
                format_func=ui.plugin_label,
            )
        with attack_column:
            attack_order = _attack_order(results)
            attacks = _view_filter("Ataki na wykresie odporności", attack_order, ATTACK_FILTER_KEY)
        visible = frame[frame[PLUGIN_COLUMN].isin(plugins)]
        styles = _series_styles(frame)

        st.markdown("**Odporność na ataki**")
        metric = st.radio(
            "Metryka odporności",
            tuple(ROBUSTNESS_METRICS),
            format_func=ROBUSTNESS_METRICS.get,
            horizontal=True,
            key="dashboard-robustness-metric",
        )
        robustness = visible[visible[ATTACK_LABEL_COLUMN].isin(attacks)]
        _robustness_chart(robustness, metric, [label for label in attack_order if label in attacks], styles)

        st.markdown("**Niewidoczność i wydajność**")
        variant = st.radio("Wariant porównania", tuple(VARIANT_CHARTS), horizontal=True, key="dashboard-variant")
        st.caption(
            f"Wiersze {metrics.NO_ATTACK}: psnr i ssim porównują 0_cover z 1_embedded, więc nie zależą od ataku; "
            "słupki błędów – odchylenie standardowe po obrazach."
        )
        unattacked = visible[visible["attack"] == metrics.NO_ATTACK]
        for column, (value_column, axis_title) in zip(st.columns(2), VARIANT_CHARTS[variant], strict=True):
            with column:
                _plugin_chart(unattacked, value_column, axis_title, styles)

        with st.expander(f"Surowe dane pomiarowe ({storage_mgr.RESULTS_NAME})"):
            ui.results_table(results)


def _chart_frame(summary: pd.DataFrame) -> pd.DataFrame:
    """Raport zbiorczy z etykietą ataku (``ui.attack_label``) i etykietą serii (nazwa algorytmu lub nazwa · params)."""
    frame = summary.copy()
    frame[ATTACK_LABEL_COLUMN] = [ui.attack_label(row) for row in frame[["attack", "attack_params"]].to_dict("records")]
    variants = frame.groupby(PLUGIN_COLUMN)["params"].transform("nunique")
    names = ui.plugin_labels(frame[PLUGIN_COLUMN])
    params_text = pd.Series(
        [
            ui.format_plugin_params(plugin, json.loads(text))
            for plugin, text in zip(frame[PLUGIN_COLUMN], frame["params"], strict=True)
        ],
        index=frame.index,
    )
    frame[SERIES_COLUMN] = names.where(variants == 1, names + " · " + params_text)
    return frame


def _attack_order(results: pd.DataFrame) -> list[str]:
    """Etykiety ataków w kolejności z ``manifest.json`` (pierwsze wystąpienie w ``results.csv``)."""
    attacks = results[["attack", "attack_params"]].drop_duplicates().to_dict("records")
    return list(dict.fromkeys(ui.attack_label(row) for row in attacks))


def _view_filter(label: str, options: Sequence[str], key: str, format_func: Callable[[str], str] = str) -> list[str]:
    """Filtr widoku wykresów: domyślnie wszystkie opcje; pozycje spoza opcji (po zmianie sesji) są pomijane."""
    stored = st.session_state.get(key)
    st.session_state[key] = list(options) if stored is None else [value for value in stored if value in options]
    return st.multiselect(label, options, format_func=format_func, key=key)


def _series_styles(frame: pd.DataFrame) -> tuple[dict[str, str], dict[str, str]]:
    """Kolor serii = kolor jej wtyczki; warianty ``params`` tej samej wtyczki różni wzór wypełnienia."""
    plugin_colors = _plugin_colors(frame[PLUGIN_COLUMN])
    colors: dict[str, str] = {}
    patterns: dict[str, str] = {}
    for plugin, series in frame.groupby(PLUGIN_COLUMN, sort=False)[SERIES_COLUMN]:
        for index, label in enumerate(dict.fromkeys(series)):
            colors[label] = plugin_colors[plugin]
            patterns[label] = VARIANT_PATTERNS[index % len(VARIANT_PATTERNS)]
    return colors, patterns


def _plugin_colors(plugins: pd.Series) -> dict[str, str]:
    """Kolor wtyczki według kolejności rejestru wtyczek, niezależnie od filtrów i wybranej sesji."""
    palette = PLUGIN_PALETTE_LIGHT if st.context.theme.type == LIGHT_THEME else PLUGIN_PALETTE_DARK
    registry = list(engine.discover_plugins())
    order = registry + sorted(set(plugins) - set(registry))
    return {plugin: palette[index] if index < len(palette) else OVERFLOW_COLOR for index, plugin in enumerate(order)}


def _robustness_chart(
    frame: pd.DataFrame, metric: str, attack_order: list[str], styles: tuple[dict[str, str], dict[str, str]]
) -> None:
    if frame.empty:
        st.caption("Brak wierszy dla wybranych wtyczek i ataków.")
        return
    colors, patterns = styles
    figure = px.bar(
        frame,
        x=ATTACK_LABEL_COLUMN,
        y=f"{metric}{MEAN_SUFFIX}",
        error_y=f"{metric}{STD_SUFFIX}",
        color=SERIES_COLUMN,
        pattern_shape=SERIES_COLUMN,
        color_discrete_map=colors,
        pattern_shape_map=patterns,
        barmode="group",
        category_orders={ATTACK_LABEL_COLUMN: attack_order, SERIES_COLUMN: list(colors)},
        hover_data={metrics.SUMMARY_COUNT_COLUMN: True},
    )
    figure.update_xaxes(title_text="Atak (parametry)")
    figure.update_yaxes(title_text=f"{ROBUSTNESS_METRICS[metric]} – średnia")
    figure.update_layout(legend_title_text=PLUGIN_COLUMN)
    _finish_chart(figure, metric, key="dashboard-robustness-chart")


def _plugin_chart(
    frame: pd.DataFrame, value_column: str, axis_title: str, styles: tuple[dict[str, str], dict[str, str]]
) -> None:
    if frame.empty:
        st.caption("Brak wierszy none dla wybranych wtyczek.")
        return
    colors, patterns = styles
    figure = px.bar(
        frame,
        x=SERIES_COLUMN,
        y=f"{value_column}{MEAN_SUFFIX}",
        error_y=f"{value_column}{STD_SUFFIX}",
        color=SERIES_COLUMN,
        pattern_shape=SERIES_COLUMN,
        color_discrete_map=colors,
        pattern_shape_map=patterns,
        category_orders={SERIES_COLUMN: list(colors)},
        hover_data={metrics.SUMMARY_COUNT_COLUMN: True},
    )
    figure.update_xaxes(title_text=PLUGIN_COLUMN)
    figure.update_yaxes(title_text=f"{axis_title} – średnia")
    figure.update_layout(showlegend=False)
    _finish_chart(figure, value_column, key=f"dashboard-{value_column}-chart")


def _finish_chart(figure: go.Figure, metric: str, key: str) -> None:
    """Linie progów z ``03_TOOLS_AND_ENV.md`` §3.2 (stałe ``core.metrics``) i wspólny wygląd wykresu."""
    for value, text in THRESHOLDS.get(metric, ()):
        figure.add_hline(
            y=value,
            line_dash=THRESHOLD_LINE_DASH,
            line_color=THRESHOLD_LINE_COLOR,
            annotation_text=text,
            annotation_position="top left",
        )
    figure.update_layout(height=CHART_HEIGHT, margin={"l": 0, "r": 0, "t": 24, "b": 0})
    st.plotly_chart(figure, theme="streamlit", key=key)


render()
