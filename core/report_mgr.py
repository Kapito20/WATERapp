"""Scenariusze analizy wyników i raport PDF sesji.

Specyfikacja: ``02_ARCHITECTURE.md`` §3 (raport zbiorczy, raport PDF) oraz ``agents/prompts/gui.md`` §8
(scenariusze). ``select_results`` zawęża wyniki do wybranej konfiguracji wykresów (warianty wtyczek
i ataki), ``detect_scenarios`` wykrywa scenariusze w ``results.csv``, ``scenario_table`` podaje
wartości wykresu według reguły grupowania raportu zbiorczego (``metrics.summarize_results`` ze
statystykami min i max), ``fpr_tables`` – wartości kafelka planu analizy FPR z ``fpr_results.csv``
(cel 9), a ``export_pdf`` składa raport PDF dowolnego slotu sesji (``matplotlib`` bez ``pyplot``).
Moduł wyłącznie czyta sesję.

Koszt czasowy liczony jest z wierszy ``attack = none``: każde osadzenie występuje w nich
dokładnie raz, a w wierszach z atakiem ten sam czas ``embed()`` jest powtórzony. Wąsy wykresów
obejmują zakres min–max po obrazach: BER nie schodzi poniżej 0, więc wąsy ±σ wychodziłyby
poza dziedzinę metryki.
"""

import io
import json
import math
import textwrap
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

import matplotlib
import numpy as np
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from core import attack_mgr, engine, image_mgr, metrics, payload_mgr, storage_mgr
from core.metrics import METRIC_DECIMALS, NO_ATTACK, SUMMARY_COUNT_COLUMN, SUMMARY_GROUP_COLUMNS, SUMMARY_VALUE_COLUMNS

SCENARIO_QUALITY: str = "quality"
SCENARIO_ROBUSTNESS: str = "robustness"
SCENARIO_DEGRADATION: str = "degradation"
SCENARIO_TRADEOFF: str = "tradeoff"
SCENARIO_ATTACK_PARAM: str = "attack_param"
SCENARIO_PLUGIN_PARAM: str = "plugin_param"
SCENARIO_BER_MATRIX: str = "ber_matrix"
SCENARIO_MARKS: str = "marks"
SCENARIO_TIMING: str = "timing"

PLUGIN_SWEEP_QUALITY_METRICS: tuple[str, ...] = ("psnr", "ssim")
PLUGIN_SWEEP_ROBUSTNESS_METRICS: tuple[str, ...] = ("ber", "ncc")
RANDOM_GUESS_METRIC: str = "ber"

SCENARIO_METRICS: Mapping[str, tuple[str, ...]] = MappingProxyType(
    {
        SCENARIO_QUALITY: ("psnr", "ssim"),
        SCENARIO_ROBUSTNESS: ("ber", "ncc"),
        SCENARIO_DEGRADATION: ("attack_psnr", "ber", "ncc"),
        SCENARIO_TRADEOFF: ("psnr", "ber"),
        SCENARIO_ATTACK_PARAM: ("ber", "ncc", "attack_psnr"),
        SCENARIO_PLUGIN_PARAM: (*PLUGIN_SWEEP_QUALITY_METRICS, *PLUGIN_SWEEP_ROBUSTNESS_METRICS),
        SCENARIO_BER_MATRIX: ("ber",),
        SCENARIO_MARKS: ("ber", "ncc"),
        SCENARIO_TIMING: ("embed_time_s", "extract_time_s"),
    }
)
"""Metryki prezentowane w scenariuszu (kolumny ``<metryka>_mean``, ``_std``, ``_min`` i ``_max`` tabeli;
w macierzy znaków odzyskanych – wartości wiersza ``results.csv`` bez grupowania)."""

TITLE_QUALITY: str = "Niewidoczność wtyczek: PSNR i SSIM"
TITLE_DEGRADATION: str = "Odporność a degradacja obrazu po ataku"
TITLE_TRADEOFF: str = "Kompromis niewidoczność–odporność"
TITLE_BER_MATRIX: str = "Średni BER: algorytm × atak"
TITLE_MARKS: str = "Znaki odzyskane: algorytm × atak"
TITLE_TIMING: str = "Koszt obliczeniowy wtyczek"
TITLE_FPR: str = "Fałszywe alarmy (FPR) na obrazach nieznakowanych"
TITLE_FPR_TABLE: str = "Fałszywe alarmy (FPR): empiryczny FPR i referencja dwumianowa"
TITLE_TPR_AT_FPR: str = "TPR@FPR: wykrycie znaku przy docelowym FPR"

MIN_SWEEP_VALUES: int = 3
VALUE_COLUMN: str = "value"
PASSED_SHARE_COLUMN: str = "passed_share"
PLUGIN_LABEL_COLUMN: str = "plugin_label"
ATTACK_LABEL_COLUMN: str = "attack_label"
IMAGE_COLUMN: str = "image"
MEAN_SUFFIX: str = "_mean"
STD_SUFFIX: str = "_std"
MIN_SUFFIX: str = "_min"
MAX_SUFFIX: str = "_max"
STATISTIC_SUFFIXES: tuple[str, ...] = (MEAN_SUFFIX, STD_SUFFIX, MIN_SUFFIX, MAX_SUFFIX)
SCENARIO_STATISTICS: tuple[str, ...] = (*metrics.SUMMARY_STATISTICS, *metrics.RANGE_STATISTICS)
SERIES_COLUMNS: tuple[str, ...] = ("plugin", "params", "profile", "payload")
"""Kolumny grupujące bez ataku: wariant wtyczki w sesji (profil i ładunek są stałe w sesji)."""
POOLED_ATTACK: str = "*"
MISSING_VALUE: str = "—"

FPR_TAU_COLUMN: str = "tau"
BINOMIAL_FPR_COLUMN: str = "binomial_fpr"
BER_RANGE_COLUMN: str = "ber_range"
RATE_DECIMALS: int = 3
TAU_DECIMALS: int = 2
BINOMIAL_TAU_DECIMALS: int = 4
FPR_TEXT_COLUMNS: tuple[str, ...] = (
    "plugin",
    "params",
    SUMMARY_COUNT_COLUMN,
    "capacity_bits",
    metrics.FALSE_POSITIVES_COLUMN,
    metrics.FPR_COLUMN,
    "ber",
    BER_RANGE_COLUMN,
    "ncc",
    metrics.TAU_AT_TARGET_COLUMN,
    BINOMIAL_FPR_COLUMN,
    metrics.BINOMIAL_TAU_COLUMN,
)
TPR_TEXT_COLUMNS: tuple[str, ...] = (
    "plugin",
    "params",
    "attack",
    "attack_params",
    SUMMARY_COUNT_COLUMN,
    metrics.NEGATIVE_COUNT_COLUMN,
    metrics.FPR_COLUMN,
    metrics.TPR_COLUMN,
    metrics.TAU_AT_TARGET_COLUMN,
    metrics.TPR_AT_TARGET_COLUMN,
)
FPR_LEGEND: str = (
    f"fpr – udział obrazów nieznakowanych z BER ≤ τ = {metrics.BER_MAX_ATTACKED}; tau_at_target – największy próg "
    f"siatki z empirycznym FPR ≤ α = {metrics.FPR_TARGET:.1%}; binomial_fpr – teoretyczny FPR losowej ekstrakcji "
    "K = capacity_bits bitów przy τ (Macq i in. 2004); binomial_tau – próg τ, przy którym ten FPR nie przekracza α. "
    "Wtyczka nieślepa: obrazem referencyjnym jest sąsiedni nośnik (kolumna reference_image fpr_results.csv)."
)
TPR_LEGEND: str = (
    f"tpr, fpr – udział obrazów ze znakiem (results.csv) i nieznakowanych (fpr_results.csv) z BER ≤ τ = "
    f"{metrics.BER_MAX_ATTACKED}; tau_at_target – największy próg siatki z FPR ≤ α = {metrics.FPR_TARGET:.1%} na obrazach "
    "nieznakowanych wariantu; tpr_at_target – TPR@FPR przy tym progu (0, gdy żaden próg nie spełnia α)."
)

SeriesKey = tuple[str, str]
"""Wariant wtyczki: klucz i ``params`` w postaci JSON z ``results.csv``."""

PLUGIN_PALETTE: tuple[str, ...] = (
    "#4e79a7",
    "#f28e2b",
    "#e15759",
    "#76b7b2",
    "#59a14f",
    "#edc948",
    "#b07aa1",
    "#ff9da7",
    "#9c755f",
    "#bab0ac",
)
"""Paleta wtyczek: kolor przypisany według kolejności rejestru (``engine.plugin_keys``)."""

VARIANT_HATCHES: tuple[str, ...] = ("", "//", "..", "xx", "\\\\")
VARIANT_MARKERS: tuple[str, ...] = ("o", "s", "^", "D", "v")
ATTACK_MARKERS: tuple[str, ...] = ("o", "s", "^", "D", "v", "P", "X", "*", "h", "<")
THRESHOLD_LINE_STYLE: Mapping[str, Any] = MappingProxyType({"linestyle": "--", "color": "gray", "linewidth": 0.8})
RANDOM_GUESS_LINE_STYLE: Mapping[str, Any] = MappingProxyType({"linestyle": ":", "color": "dimgray", "linewidth": 1.2})
RANDOM_GUESS_LABEL: str = f"odczyt losowy (BER = {metrics.RANDOM_GUESS_BER})"

METRIC_AXIS_TITLES: Mapping[str, str] = MappingProxyType(
    {
        "psnr": "PSNR [dB]",
        "ssim": "SSIM",
        "attack_psnr": "PSNR po ataku [dB]",
        "attack_ssim": "SSIM po ataku",
        "ber": "BER",
        "ncc": "NCC",
        "embed_time_s": "Czas embed() [s]",
        "extract_time_s": "Czas extract() [s]",
    }
)
METRIC_THRESHOLDS: Mapping[str, tuple[float, ...]] = MappingProxyType(
    {
        "psnr": (metrics.PSNR_MIN_DB,),
        "ssim": (metrics.SSIM_MIN,),
        "ber": (metrics.BER_MAX_ATTACKED, metrics.BER_MAX_UNATTACKED),
        "ncc": (metrics.NCC_MIN,),
    }
)

A4_PORTRAIT: tuple[float, float] = (8.27, 11.69)
A4_LANDSCAPE: tuple[float, float] = (11.69, 8.27)
POINTS_PER_INCH: float = 72.0
PDF_RC_PARAMS: Mapping[str, Any] = MappingProxyType(
    {"font.family": "DejaVu Sans", "font.size": 8, "pdf.fonttype": 42, "axes.unicode_minus": True}
)
FOOTER_HEIGHT: float = 0.03

TEXT_MARGIN: float = 0.07
TEXT_TOP: float = 0.93
TEXT_LINE_STEP: float = 0.016
TEXT_HEADING_STEP: float = 0.024
TEXT_SECTION_GAP: float = 0.012
TEXT_WRAP: int = 95
METADATA_LIST_LIMIT: int = 6

STAGE_BRANCHES_PER_PAGE: int = 4
MAX_STAGE_BRANCHES: int = 8
STAGE_COLUMN_TITLES: tuple[str, ...] = ("Nośnik", "Obraz ze znakiem", "Mapa osadzenia |Δ|", "Znak odzyskany (none)")

SUMMARY_LINES_PER_PAGE: int = 54
SUMMARY_ROW_PADDING: float = 0.35
SUMMARY_FONT_SIZE: float = 5.5
SUMMARY_CHAR_WIDTH_PT: float = 3.5
SUMMARY_TABLE_BOX: tuple[float, float, float, float] = (0.03, 0.06, 0.94, 0.86)
SUMMARY_COLUMN_WIDTHS: Mapping[str, float] = MappingProxyType(
    {
        "plugin": 0.045,
        "params": 0.12,
        "profile": 0.03,
        "payload": 0.065,
        "attack": 0.06,
        "attack_params": 0.1,
        SUMMARY_COUNT_COLUMN: 0.02,
        "psnr": 0.07,
        "ssim": 0.07,
        "attack_psnr": 0.07,
        "attack_ssim": 0.07,
        "ber": 0.07,
        "ncc": 0.07,
        "embed_time_s": 0.07,
        "extract_time_s": 0.07,
    }
)
"""Szerokość kolumny tabeli raportu zbiorczego jako ułamek szerokości tabeli (suma 1)."""

FPR_COLUMN_WIDTHS: Mapping[str, float] = MappingProxyType(
    {
        "plugin": 0.06,
        "params": 0.14,
        SUMMARY_COUNT_COLUMN: 0.03,
        "capacity_bits": 0.07,
        metrics.FALSE_POSITIVES_COLUMN: 0.08,
        metrics.FPR_COLUMN: 0.05,
        "ber": 0.1,
        BER_RANGE_COLUMN: 0.1,
        "ncc": 0.1,
        metrics.TAU_AT_TARGET_COLUMN: 0.08,
        BINOMIAL_FPR_COLUMN: 0.09,
        metrics.BINOMIAL_TAU_COLUMN: 0.1,
    }
)
TPR_COLUMN_WIDTHS: Mapping[str, float] = MappingProxyType(
    {
        "plugin": 0.08,
        "params": 0.2,
        "attack": 0.1,
        "attack_params": 0.2,
        SUMMARY_COUNT_COLUMN: 0.05,
        metrics.NEGATIVE_COUNT_COLUMN: 0.07,
        metrics.FPR_COLUMN: 0.07,
        metrics.TPR_COLUMN: 0.07,
        metrics.TAU_AT_TARGET_COLUMN: 0.08,
        metrics.TPR_AT_TARGET_COLUMN: 0.08,
    }
)
"""Szerokości kolumn tabel planu FPR na stronie PDF (ułamek szerokości tabeli, suma 1)."""
FPR_TEXT_LEFT_COLUMNS: frozenset[str] = frozenset({"plugin", "params", "attack", "attack_params"})
FPR_JITTER_WIDTH: float = 0.25
FPR_AXIS_MARGIN: float = 0.05
TABLE_LEGEND_TOP: float = 0.05

MAX_MARK_ROWS: int = 10
MAX_MARK_COLUMNS: int = 12
"""Najwięcej wariantów wtyczek (wierszy) i wariantów ataku (kolumn) macierzy znaków na stronie PDF."""


@dataclass(frozen=True)
class Scenario:
    """Scenariusz analizy wykryty w ``results.csv`` (``gui.md`` §8).

    ``fixed_params`` to ``canonical_json`` pozostałych parametrów ataku lub wtyczki,
    stałych w przebiegu parametru ``param``.
    """

    kind: str
    title: str
    plugin: str | None = None
    attack: str | None = None
    param: str | None = None
    fixed_params: str = "{}"

    @property
    def metrics(self) -> tuple[str, ...]:
        """Metryki prezentowane w scenariuszu."""
        return SCENARIO_METRICS[self.kind]


@dataclass(frozen=True)
class FprTables:
    """Wartości kafelka planu analizy FPR (``gui.md`` §8) w kolejności rejestru wtyczek.

    ``rows`` – wiersze ``fpr_results.csv`` (rozkład BER bez osadzenia), ``summary`` – ``metrics.summarize_fpr``,
    ``curve`` – krzywa ``FPR(τ)`` z referencją dwumianową na siatce ``metrics.FPR_THRESHOLDS``, ``tpr`` –
    ``metrics.summarize_tpr_at_fpr`` (pusta bez ``results.csv``). Każda tabela ma kolumnę ``plugin_label``.
    """

    rows: pd.DataFrame
    summary: pd.DataFrame
    curve: pd.DataFrame
    tpr: pd.DataFrame


def detect_scenarios(results: pd.DataFrame) -> list[Scenario]:
    """Scenariusze analizy w kolejności tabeli ``gui.md`` §8.

    Jakość osadzenia i koszt czasowy wymagają wierszy ``none``; odporność – jeden scenariusz
    na nazwę ataku (kaskada to jedna nazwa z ``+``); degradacja obrazu po ataku – wiersz
    z atakiem z określonym ``attack_psnr`` (sesje sprzed tej kolumny go nie mają); kompromis
    niewidoczność–odporność – wiersze ``none`` i wiersze z atakiem; przebieg parametru
    ataku – trójka wtyczka × atak pojedynczy × parametr z co najmniej ``MIN_SWEEP_VALUES``
    wartościami przy stałych pozostałych parametrach ataku; przebieg parametru wtyczki –
    para wtyczka × parametr z co najmniej ``MIN_SWEEP_VALUES`` wartościami przy stałych
    pozostałych parametrach; macierz średniego BER – co najmniej jeden atak poza ``none``;
    macierz znaków odzyskanych – dowolne wiersze.
    """
    if results.empty:
        return []
    attacks = _ordered_attacks(results["attack"].unique())
    attacked = [attack for attack in attacks if attack != NO_ATTACK]
    has_baseline = NO_ATTACK in attacks
    scenarios: list[Scenario] = []
    if has_baseline:
        scenarios.append(Scenario(SCENARIO_QUALITY, TITLE_QUALITY))
    scenarios.extend(Scenario(SCENARIO_ROBUSTNESS, f"Wpływ algorytmu na odporność na {attack}", attack=attack) for attack in attacked)
    if _has_attack_quality(results):
        scenarios.append(Scenario(SCENARIO_DEGRADATION, TITLE_DEGRADATION))
    if has_baseline and attacked:
        scenarios.append(Scenario(SCENARIO_TRADEOFF, TITLE_TRADEOFF))
    scenarios.extend(_attack_param_scenarios(results, attacked))
    scenarios.extend(_plugin_param_scenarios(results))
    if attacked:
        scenarios.append(Scenario(SCENARIO_BER_MATRIX, TITLE_BER_MATRIX))
    scenarios.append(Scenario(SCENARIO_MARKS, TITLE_MARKS))
    if has_baseline:
        scenarios.append(Scenario(SCENARIO_TIMING, TITLE_TIMING))
    return scenarios


def scenario_table(results: pd.DataFrame, scenario: Scenario) -> pd.DataFrame:
    """Wartości wykresu scenariusza: grupy raportu zbiorczego z etykietami wtyczki i ataku.

    Grupowanie po ``plugin, params, profile, payload, attack, attack_params``
    (``02_ARCHITECTURE.md`` §3); dla każdej metryki scenariusza średnia (``_mean``),
    odchylenie próbkowe (``_std``), minimum (``_min``), maksimum (``_max``) i liczebność
    ``n``. Przebiegi parametru mają kolumnę ``value``; macierz średniego BER –
    ``passed_share`` (udział ``passed = tak``). Kompromis grupuje po wariancie wtyczki
    (``SERIES_COLUMNS``): PSNR z wierszy ``none``, BER ze wszystkich wierszy z atakiem
    (``n`` – ich liczba). Macierz znaków odzyskanych to wiersze ``results.csv`` bez
    grupowania (kolumna ``image``, BER i NCC wiersza).

    Raises:
        ValueError: Nieznany rodzaj scenariusza.
    """
    builders: Mapping[str, Callable[[pd.DataFrame, Scenario], pd.DataFrame]] = {
        SCENARIO_QUALITY: _baseline_table,
        SCENARIO_ROBUSTNESS: _robustness_table,
        SCENARIO_DEGRADATION: _degradation_table,
        SCENARIO_TRADEOFF: _tradeoff_table,
        SCENARIO_ATTACK_PARAM: _attack_param_table,
        SCENARIO_PLUGIN_PARAM: _plugin_param_table,
        SCENARIO_BER_MATRIX: _ber_matrix_table,
        SCENARIO_MARKS: _marks_table,
        SCENARIO_TIMING: _baseline_table,
    }
    if scenario.kind not in builders:
        raise ValueError(f"Nieznany rodzaj scenariusza {scenario.kind!r}; dozwolone: {sorted(builders)}.")
    return builders[scenario.kind](results, scenario)


def select_results(
    results: pd.DataFrame, series: Collection[SeriesKey] | None = None, attacks: Collection[str] | None = None
) -> pd.DataFrame:
    """Wiersze wybranej konfiguracji wykresów (``gui.md`` §8): warianty wtyczek i nazwy ataków.

    Args:
        results: Wiersze ``results.csv``.
        series: Warianty wtyczek (klucz, ``params`` JSON); ``None`` – wszystkie.
        attacks: Nazwy ataków (kaskada – nazwa z ``+``); ``None`` – wszystkie. Wiersze ``none``
            wybranych wariantów zostają zawsze: są odniesieniem jakości osadzenia i kompromisu.
    """
    mask = pd.Series(True, index=results.index)
    if series is not None:
        chosen = set(series)
        in_series = [(plugin, params) in chosen for plugin, params in zip(results["plugin"], results["params"])]
        mask &= pd.Series(in_series, index=results.index, dtype=bool)
    if attacks is not None:
        mask &= results["attack"].isin([*attacks, NO_ATTACK])
    return results[mask].reset_index(drop=True)


def series_keys(results: pd.DataFrame) -> list[SeriesKey]:
    """Warianty wtyczek wyników w kolejności rejestru i wartości ``params``."""
    pairs = results[["plugin", "params"]].drop_duplicates()
    return [(str(plugin), str(params)) for plugin, params in _sorted(pairs, ("plugin", "params")).itertuples(index=False)]


def series_labels(results: pd.DataFrame) -> dict[SeriesKey, str]:
    """Etykieta wariantu wtyczki: klucz, a przy kilku wariantach także parametry różniące warianty."""
    return _plugin_labels(results)


def attack_names(results: pd.DataFrame) -> list[str]:
    """Nazwy ataków wyników poza ``none`` w kolejności rejestru (kaskady na końcu)."""
    return [attack for attack in _ordered_attacks(results["attack"].unique()) if attack != NO_ATTACK]


def whiskers(table: pd.DataFrame, metric: str) -> tuple[pd.Series, pd.Series]:
    """Długości wąsów min–max metryki tabeli scenariusza: (średnia − min, max − średnia); brak wartości → 0."""
    mean = table[f"{metric}{MEAN_SUFFIX}"].astype(float)
    lower = (mean - table[f"{metric}{MIN_SUFFIX}"].astype(float)).fillna(0.0)
    upper = (table[f"{metric}{MAX_SUFFIX}"].astype(float) - mean).fillna(0.0)
    return lower, upper


def has_values(table: pd.DataFrame, column: str) -> bool:
    """Czy kolumna tabeli ma choć jedną wartość skończoną (np. ``attack_psnr_mean`` starszej sesji – nie)."""
    if column not in table.columns:
        return False
    return bool(np.isfinite(pd.to_numeric(table[column], errors="coerce").to_numpy(dtype=float)).any())


def recovered_mark_path(session: Path, row: Mapping[str, Any]) -> Path:
    """Odzyskane logo ``3_extracted/`` sesji ``session`` dla wiersza ``results.csv`` (albo tabeli znaków)."""
    embedded = storage_mgr.embedded_stem(row["image"], row["plugin"], json.loads(row["params"]))
    stem = storage_mgr.attacked_stem(embedded, _row_cascade(row["attack"], row["attack_params"]))
    return Path(session) / storage_mgr.EXTRACTED_STAGE / f"{stem}{storage_mgr.IMAGE_SUFFIX}"


def fpr_tables(fpr_results: pd.DataFrame, results: pd.DataFrame | None = None) -> FprTables:
    """Wartości kafelka planu FPR z ``fpr_results.csv`` i opcjonalnie ``results.csv`` tej samej sesji.

    Args:
        fpr_results: Wiersze ``fpr_results.csv`` (obrazy nieznakowane).
        results: Wiersze ``results.csv`` (obrazy ze znakiem) – zestawienie ``TPR@FPR``; ``None`` albo
            pusta ramka – tabela ``tpr`` pusta.
    """
    labels = _plugin_labels(fpr_results) if not fpr_results.empty else {}
    rows = _sorted(fpr_results, ("plugin", "params", IMAGE_COLUMN)) if not fpr_results.empty else fpr_results
    rows = rows.assign(**{PLUGIN_LABEL_COLUMN: [labels[key] for key in zip(rows["plugin"], rows["params"])]})
    summary = metrics.summarize_fpr(fpr_results)
    if not summary.empty:
        summary = _sorted(summary, ("plugin", "params"))
    summary = summary.assign(**{PLUGIN_LABEL_COLUMN: [labels[key] for key in zip(summary["plugin"], summary["params"])]})
    tpr = pd.DataFrame(columns=[*metrics.TPR_SUMMARY_COLUMNS, PLUGIN_LABEL_COLUMN, ATTACK_LABEL_COLUMN])
    if results is not None and not results.empty and not fpr_results.empty:
        paired = metrics.summarize_tpr_at_fpr(results, fpr_results)
        if not paired.empty:
            tpr = _sorted(_with_labels(paired, results), ("plugin", "params", "attack", "attack_params"))
    return FprTables(rows, summary, _fpr_curve(fpr_results, summary), tpr)


def format_fpr_summary(summary: pd.DataFrame) -> pd.DataFrame:
    """Podsumowanie planu FPR jako tekst (CLI, PDF i GUI): kolumny ``FPR_TEXT_COLUMNS``."""
    ber_decimals = METRIC_DECIMALS["ber"]
    text = pd.DataFrame(
        {
            "plugin": summary["plugin"].astype(str),
            "params": summary["params"].astype(str),
            SUMMARY_COUNT_COLUMN: summary[SUMMARY_COUNT_COLUMN].astype(int).astype(str),
            "capacity_bits": summary["capacity_bits"].astype(int).astype(str),
            metrics.FALSE_POSITIVES_COLUMN: summary[metrics.FALSE_POSITIVES_COLUMN].astype(int).astype(str),
            metrics.FPR_COLUMN: [format_number(value, RATE_DECIMALS) for value in summary[metrics.FPR_COLUMN]],
            "ber": [format_mean_std("ber", mean, std) for mean, std in zip(summary["ber_mean"], summary["ber_std"])],
            BER_RANGE_COLUMN: [
                f"{format_number(low, ber_decimals)} – {format_number(high, ber_decimals)}"
                for low, high in zip(summary["ber_min"], summary["ber_max"])
            ],
            "ncc": [format_mean_std("ncc", mean, std) for mean, std in zip(summary["ncc_mean"], summary["ncc_std"])],
            metrics.TAU_AT_TARGET_COLUMN: [format_number(value, TAU_DECIMALS) for value in summary[metrics.TAU_AT_TARGET_COLUMN]],
            BINOMIAL_FPR_COLUMN: [format_log10_probability(value) for value in summary[metrics.BINOMIAL_FPR_LOG10_COLUMN]],
            metrics.BINOMIAL_TAU_COLUMN: [
                format_number(value, BINOMIAL_TAU_DECIMALS) for value in summary[metrics.BINOMIAL_TAU_COLUMN]
            ],
        },
        columns=list(FPR_TEXT_COLUMNS),
    )
    return text.reset_index(drop=True)


def format_tpr_summary(tpr: pd.DataFrame) -> pd.DataFrame:
    """Zestawienie ``TPR@FPR`` jako tekst (CLI, PDF i GUI): kolumny ``TPR_TEXT_COLUMNS``."""
    text = tpr[["plugin", "params", "attack", "attack_params"]].astype(str)
    for column in (SUMMARY_COUNT_COLUMN, metrics.NEGATIVE_COUNT_COLUMN):
        text[column] = tpr[column].astype(int).astype(str)
    for column in (metrics.FPR_COLUMN, metrics.TPR_COLUMN, metrics.TPR_AT_TARGET_COLUMN):
        text[column] = [format_number(value, RATE_DECIMALS) for value in tpr[column]]
    text[metrics.TAU_AT_TARGET_COLUMN] = [format_number(value, TAU_DECIMALS) for value in tpr[metrics.TAU_AT_TARGET_COLUMN]]
    return text[list(TPR_TEXT_COLUMNS)].reset_index(drop=True)


def format_log10_probability(value: Any) -> str:
    """Prawdopodobieństwo zapisane logarytmem dziesiętnym jako ``m.me±w`` (np. ``8.1e-123``); ``−∞`` → ``0``."""
    number = float(value)
    if math.isnan(number):
        return MISSING_VALUE
    if math.isinf(number):
        return "0" if number < 0 else "∞"
    exponent = math.floor(number)
    mantissa = 10.0 ** (number - exponent)
    if round(mantissa, 1) >= 10.0:
        mantissa /= 10.0
        exponent += 1
    return f"{mantissa:.1f}e{exponent:+03d}"


def export_pdf(session: str | Path) -> bytes:
    """Raport PDF sesji (dowolny slot) jako bajty; sesja pozostaje bez zmian.

    Strony A4: metadane i środowisko, progi ``passed``, obrazy etapów pierwszego obrazu
    (do ``MAX_STAGE_BRANCHES`` gałęzi), raport zbiorczy, wykres każdego scenariusza oraz – gdy
    sesja zawiera ``fpr_results.csv`` – sekcja planu FPR (wykresy, tabela FPR i ``TPR@FPR``).

    Raises:
        FileNotFoundError: Sesja nie ma ``manifest.json``.
    """
    session_dir = Path(session)
    manifest = storage_mgr.read_manifest(session_dir)
    results = _read_optional_results(session_dir)
    fpr_results = _read_optional_fpr_results(session_dir)
    buffer = io.BytesIO()
    with matplotlib.rc_context(dict(PDF_RC_PARAMS)):
        pages = [
            _metadata_page(session_dir, manifest),
            _thresholds_page(),
            *_stage_pages(session_dir, manifest),
            *_summary_pages(results),
            *(_scenario_page(results, scenario, session_dir, manifest) for scenario in detect_scenarios(results)),
            *_fpr_pages(fpr_results, results),
        ]
        _add_footers(pages, session_dir.name)
        with PdfPages(buffer, metadata={"Title": f"Raport sesji {session_dir.name}", "Creator": "WATERapp"}) as pdf:
            for page in pages:
                pdf.savefig(page)
    return buffer.getvalue()


def format_summary(summary: pd.DataFrame) -> pd.DataFrame:
    """Raport zbiorczy jako tekst (CLI i PDF): kolumny grupujące, ``n`` i „średnia ± odchylenie” metryk."""
    text = summary[list(SUMMARY_GROUP_COLUMNS)].astype(str)
    text[SUMMARY_COUNT_COLUMN] = summary[SUMMARY_COUNT_COLUMN].astype(str)
    for metric in SUMMARY_VALUE_COLUMNS:
        pairs = zip(summary[f"{metric}{MEAN_SUFFIX}"], summary[f"{metric}{STD_SUFFIX}"])
        text[metric] = [format_mean_std(metric, mean, std) for mean, std in pairs]
    return text.reset_index(drop=True)


def format_mean_std(metric: str, mean: Any, std: Any) -> str:
    """Komórka „średnia ± odchylenie” z liczbą miejsc po przecinku z ``METRIC_DECIMALS``."""
    decimals = METRIC_DECIMALS[metric]
    return f"{format_number(mean, decimals)} ± {format_number(std, decimals)}"


def format_number(value: Any, decimals: int) -> str:
    """Liczba z ``decimals`` miejscami; ``NaN`` → „—”, nieskończoność → „∞”."""
    number = float(value)
    if np.isnan(number):
        return MISSING_VALUE
    if np.isinf(number):
        return "∞" if number > 0 else "-∞"
    return f"{number:.{decimals}f}"


def attack_label(attack: str, attack_params: str) -> str:
    """Etykieta wariantu ataku: ``none``, ``jpeg(quality=50)``, ``jpeg(quality=50) + median(kernel=3)``."""
    if attack == NO_ATTACK:
        return NO_ATTACK
    return " + ".join(f"{name}({_format_params(params)})" for name, params in _row_cascade(attack, attack_params))


def plugin_order(plugins: Iterable[str]) -> list[str]:
    """Klucze wtyczek w kolejności rejestru; nieznane na końcu, alfabetycznie."""
    registry = engine.plugin_keys()
    return sorted(set(plugins), key=lambda key: (registry.index(key), "") if key in registry else (len(registry), key))


def plugin_color(plugin: str) -> str:
    """Stały kolor wtyczki we wszystkich wykresach (``PLUGIN_PALETTE`` według kolejności rejestru)."""
    registry = engine.plugin_keys()
    index = registry.index(plugin) if plugin in registry else len(registry) + sum(map(ord, plugin))
    return PLUGIN_PALETTE[index % len(PLUGIN_PALETTE)]


def _attack_param_scenarios(results: pd.DataFrame, attacked: Sequence[str]) -> list[Scenario]:
    scenarios: list[Scenario] = []
    for attack in attacked:
        if attack not in attack_mgr.ATTACKS:
            continue
        rows = results[results["attack"] == attack]
        step_params = rows["attack_params"].map(_single_step_params)
        for param in attack_mgr.ATTACKS[attack].defaults:
            for plugin in plugin_order(rows["plugin"]):
                for fixed in _sweep_groups(step_params[rows["plugin"] == plugin], param):
                    title = f"Odporność w funkcji {attack}.{param} – {plugin}{_fixed_suffix(fixed)}"
                    scenarios.append(Scenario(SCENARIO_ATTACK_PARAM, title, plugin, attack, param, fixed))
    return scenarios


def _plugin_param_scenarios(results: pd.DataFrame) -> list[Scenario]:
    scenarios: list[Scenario] = []
    for plugin in plugin_order(results["plugin"]):
        variants = results.loc[results["plugin"] == plugin, "params"].drop_duplicates().map(json.loads)
        param_names = list(dict.fromkeys(name for params in variants for name in params))
        for param in param_names:
            for fixed in _sweep_groups(variants, param):
                title = f"PSNR, SSIM, BER i NCC w funkcji {plugin}.{param}{_fixed_suffix(fixed)}"
                scenarios.append(Scenario(SCENARIO_PLUGIN_PARAM, title, plugin, None, param, fixed))
    return scenarios


def _sweep_groups(param_sets: Iterable[Mapping[str, Any]], param: str) -> list[str]:
    values_by_fixed: dict[str, set[str]] = {}
    for params in param_sets:
        if param in params:
            values_by_fixed.setdefault(_fixed_key(params, param), set()).add(storage_mgr.canonical_json(params[param]))
    return sorted(fixed for fixed, values in values_by_fixed.items() if len(values) >= MIN_SWEEP_VALUES)


def _fixed_key(params: Mapping[str, Any], param: str) -> str:
    return storage_mgr.canonical_json({name: value for name, value in params.items() if name != param})


def _fixed_suffix(fixed: str) -> str:
    fixed_params = json.loads(fixed)
    return f" ({_format_params(fixed_params)})" if fixed_params else ""


def _has_attack_quality(results: pd.DataFrame) -> bool:
    if "attack_psnr" not in results.columns:
        return False
    return has_values(results[results["attack"] != NO_ATTACK], "attack_psnr")


def _row_cascade(attack: str, attack_params: str) -> list[tuple[str, dict[str, Any]]]:
    if attack == NO_ATTACK:
        return []
    return list(zip(attack.split(storage_mgr.CASCADE_SEPARATOR), json.loads(attack_params)))


def _baseline_table(results: pd.DataFrame, scenario: Scenario) -> pd.DataFrame:
    return _summary_table(results, results["attack"] == NO_ATTACK, scenario)


def _robustness_table(results: pd.DataFrame, scenario: Scenario) -> pd.DataFrame:
    return _summary_table(results, results["attack"] == scenario.attack, scenario)


def _degradation_table(results: pd.DataFrame, scenario: Scenario) -> pd.DataFrame:
    return _summary_table(results, results["attack"] != NO_ATTACK, scenario)


def _tradeoff_table(results: pd.DataFrame, scenario: Scenario) -> pd.DataFrame:
    """PSNR osadzenia (wiersze ``none``) i BER po wszystkich atakach wariantu wtyczki.

    Wiersze z atakiem dostają wspólną etykietę ataku ``POOLED_ATTACK``, więc reguła
    grupowania raportu zbiorczego łączy je w jedną grupę na wariant wtyczki.
    """
    quality_metric, robustness_metric = scenario.metrics
    columns = [*SERIES_COLUMNS, PLUGIN_LABEL_COLUMN, *_metric_columns(scenario.metrics), SUMMARY_COUNT_COLUMN]
    baseline = results[results["attack"] == NO_ATTACK]
    attacked = results[results["attack"] != NO_ATTACK]
    if baseline.empty or attacked.empty:
        return pd.DataFrame(columns=columns)
    quality = metrics.summarize_results(baseline, SCENARIO_STATISTICS)[[*SERIES_COLUMNS, *_metric_columns((quality_metric,))]]
    pooled = attacked.assign(attack=POOLED_ATTACK, attack_params=POOLED_ATTACK)
    robustness = metrics.summarize_results(pooled, SCENARIO_STATISTICS)[
        [*SERIES_COLUMNS, *_metric_columns((robustness_metric,)), SUMMARY_COUNT_COLUMN]
    ]
    table = quality.merge(robustness, on=list(SERIES_COLUMNS), how="inner")
    labels = _plugin_labels(results)
    table[PLUGIN_LABEL_COLUMN] = [labels[(plugin, params)] for plugin, params in zip(table["plugin"], table["params"])]
    return _sorted(table, ("plugin", "params"))[columns]


def _attack_param_table(results: pd.DataFrame, scenario: Scenario) -> pd.DataFrame:
    step_params = results["attack_params"].map(_single_step_params)
    mask = (
        (results["plugin"] == scenario.plugin)
        & (results["attack"] == scenario.attack)
        & step_params.map(lambda params: _in_sweep(params, scenario))
    )
    return _summary_table(
        results,
        mask,
        scenario,
        value_of=lambda row: _single_step_params(row["attack_params"])[scenario.param],
        sort_order=("plugin", "params", VALUE_COLUMN),
    )


def _plugin_param_table(results: pd.DataFrame, scenario: Scenario) -> pd.DataFrame:
    plugin_params = results["params"].map(json.loads)
    mask = (results["plugin"] == scenario.plugin) & plugin_params.map(lambda params: _in_sweep(params, scenario))
    return _summary_table(
        results,
        mask,
        scenario,
        value_of=lambda row: json.loads(row["params"])[scenario.param],
        sort_order=("plugin", VALUE_COLUMN, "attack", "attack_params"),
    )


def _ber_matrix_table(results: pd.DataFrame, scenario: Scenario) -> pd.DataFrame:
    """Średni BER każdej pary wariant wtyczki × wariant ataku (z ``none``) i udział ``passed = tak``."""
    table = _summary_table(results, pd.Series(True, index=results.index), scenario)
    columns = [*table.columns.drop(SUMMARY_COUNT_COLUMN), PASSED_SHARE_COLUMN, SUMMARY_COUNT_COLUMN]
    if table.empty:
        return pd.DataFrame(columns=columns)
    passed = results.assign(passed=results["passed"].map(_is_true))
    shares = passed.groupby(list(SUMMARY_GROUP_COLUMNS), sort=False, dropna=False)["passed"].mean().rename(PASSED_SHARE_COLUMN)
    return table.merge(shares.reset_index(), on=list(SUMMARY_GROUP_COLUMNS), how="left")[columns]


def _marks_table(results: pd.DataFrame, scenario: Scenario) -> pd.DataFrame:
    columns = [IMAGE_COLUMN, *SUMMARY_GROUP_COLUMNS, PLUGIN_LABEL_COLUMN, ATTACK_LABEL_COLUMN, *scenario.metrics]
    if results.empty:
        return pd.DataFrame(columns=columns)
    table = _with_labels(results, results)
    return _sorted(table, (IMAGE_COLUMN, "plugin", "params", "attack", "attack_params"))[columns]


def _summary_table(
    results: pd.DataFrame,
    mask: pd.Series,
    scenario: Scenario,
    value_of: Callable[[pd.Series], Any] | None = None,
    sort_order: Sequence[str] = ("plugin", "params", "attack", "attack_params"),
) -> pd.DataFrame:
    value_columns = [VALUE_COLUMN] if value_of is not None else []
    columns = [
        *SUMMARY_GROUP_COLUMNS,
        PLUGIN_LABEL_COLUMN,
        ATTACK_LABEL_COLUMN,
        *value_columns,
        *_metric_columns(scenario.metrics),
        SUMMARY_COUNT_COLUMN,
    ]
    rows = results[mask]
    if rows.empty:
        return pd.DataFrame(columns=columns)
    table = _with_labels(metrics.summarize_results(rows, SCENARIO_STATISTICS), results)
    if value_of is not None:
        table[VALUE_COLUMN] = table.apply(value_of, axis=1)
    return _sorted(table, sort_order)[columns]


def _metric_columns(metric_names: Sequence[str]) -> list[str]:
    return [f"{metric}{suffix}" for metric in metric_names for suffix in STATISTIC_SUFFIXES]


def _with_labels(table: pd.DataFrame, results: pd.DataFrame) -> pd.DataFrame:
    plugin_labels = _plugin_labels(results)
    labelled = table.copy()
    labelled[PLUGIN_LABEL_COLUMN] = [plugin_labels[(plugin, params)] for plugin, params in zip(table["plugin"], table["params"])]
    labelled[ATTACK_LABEL_COLUMN] = [attack_label(attack, params) for attack, params in zip(table["attack"], table["attack_params"])]
    return labelled


def _plugin_labels(results: pd.DataFrame) -> dict[tuple[str, str], str]:
    labels: dict[tuple[str, str], str] = {}
    for plugin, params_column in results.groupby("plugin")["params"]:
        variants = {params: json.loads(params) for params in params_column.unique()}
        names = list(dict.fromkeys(name for parsed in variants.values() for name in parsed))
        varying = [name for name in names if len({storage_mgr.canonical_json(parsed.get(name)) for parsed in variants.values()}) > 1]
        for params, parsed in variants.items():
            labels[(plugin, params)] = f"{plugin} ({_format_params({name: parsed.get(name) for name in varying})})" if varying else plugin
    return labels


def _sorted(table: pd.DataFrame, order: Sequence[str]) -> pd.DataFrame:
    rank_builders: Mapping[str, Callable[[pd.Series], pd.Series]] = {
        IMAGE_COLUMN: _value_rank,
        "plugin": lambda column: column.map({key: rank for rank, key in enumerate(plugin_order(column))}),
        "attack": lambda column: column.map({key: rank for rank, key in enumerate(_ordered_attacks(column.unique()))}),
        "params": lambda column: _value_rank(column.map(json.loads)),
        "attack_params": lambda column: _value_rank(column.map(json.loads)),
        VALUE_COLUMN: _value_rank,
    }
    ranks = pd.DataFrame({f"rank_{name}": rank_builders[name](table[name]) for name in order}, index=table.index)
    ordered_index = ranks.sort_values(list(ranks.columns), kind="stable").index
    return table.loc[ordered_index].reset_index(drop=True)


def _value_rank(values: pd.Series) -> pd.Series:
    keys = [_sort_key(value) for value in values]
    distinct = sorted(set(keys))
    return pd.Series([distinct.index(key) for key in keys], index=values.index)


def _sort_key(value: Any) -> tuple[Any, ...]:
    if isinstance(value, Mapping):
        return tuple((name, _sort_key(item)) for name, item in sorted(value.items()))
    if isinstance(value, list | tuple):
        return tuple(_sort_key(item) for item in value)
    if isinstance(value, int | float) and not isinstance(value, bool):
        return (0, float(value), "")
    return (1, 0.0, str(value))


def _ordered_attacks(attacks: Iterable[str]) -> list[str]:
    names = [NO_ATTACK, *attack_mgr.attack_names()]
    return sorted(set(attacks), key=lambda attack: (names.index(attack), "") if attack in names else (len(names), attack))


def _single_step_params(attack_params: str) -> dict[str, Any]:
    steps = json.loads(attack_params)
    return dict(steps[0]) if len(steps) == 1 else {}


def _in_sweep(params: Mapping[str, Any], scenario: Scenario) -> bool:
    return scenario.param in params and _fixed_key(params, scenario.param) == scenario.fixed_params


def _format_params(params: Mapping[str, Any]) -> str:
    return ", ".join(f"{name}={value}" for name, value in params.items())


def _is_true(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip().lower() == "true"
    return bool(value)


def _read_optional_results(session: Path) -> pd.DataFrame:
    if not storage_mgr.results_path(session).is_file():
        return pd.DataFrame(columns=list(storage_mgr.RESULT_COLUMNS))
    return storage_mgr.read_results(session)


def _read_optional_fpr_results(session: Path) -> pd.DataFrame:
    if not storage_mgr.fpr_results_path(session).is_file():
        return pd.DataFrame(columns=list(storage_mgr.FPR_RESULT_COLUMNS))
    return storage_mgr.read_fpr_results(session)


def _fpr_curve(fpr_results: pd.DataFrame, summary: pd.DataFrame) -> pd.DataFrame:
    """Krzywa ``FPR(τ)`` wariantu wtyczki i referencja dwumianowa ``P_fa(τ)`` dla ``K = capacity_bits``."""
    columns = [*SERIES_COLUMNS, PLUGIN_LABEL_COLUMN, FPR_TAU_COLUMN, metrics.FPR_COLUMN, BINOMIAL_FPR_COLUMN]
    groups = {key: group["ber"] for key, group in fpr_results.groupby(list(SERIES_COLUMNS), sort=False, dropna=False)}
    records: list[dict[str, Any]] = []
    for row in summary.to_dict("records"):
        key = tuple(row[column] for column in SERIES_COLUMNS)
        rates = metrics.detection_curve(groups[key])
        capacity = int(row["capacity_bits"])
        for tau, rate in zip(metrics.FPR_THRESHOLDS, rates):
            records.append(
                {
                    **{column: row[column] for column in SERIES_COLUMNS},
                    PLUGIN_LABEL_COLUMN: row[PLUGIN_LABEL_COLUMN],
                    FPR_TAU_COLUMN: tau,
                    metrics.FPR_COLUMN: float(rate),
                    BINOMIAL_FPR_COLUMN: metrics.binomial_fpr(capacity, tau),
                }
            )
    return pd.DataFrame(records, columns=columns)


def _metadata_page(session: Path, manifest: Mapping[str, Any]) -> Figure:
    profile = payload_mgr.PROFILES.get(str(manifest.get("profile")))
    profile_text = f"{profile.name} ({profile.n_bits} bitów, logo {profile.side}x{profile.side})" if profile else str(manifest.get("profile"))
    plugins = [
        f"{Path(plugin['path']).name.removesuffix(engine.PLUGIN_FILE_SUFFIX)}: {_format_params(plugin['params'])}"
        for plugin in manifest.get("plugins", [])
    ]
    attacks = [_cascade_text(cascade) for cascade in manifest.get("attacks", [])]
    images = [Path(image).name for image in manifest.get("images", [])]
    sections = [
        (
            "Sesja",
            [
                f"Slot: {session.name}",
                f"Utworzona: {manifest.get('created', MISSING_VALUE)}",
                f"Tryb: {manifest.get('mode', MISSING_VALUE)}",
                f"Profil: {profile_text}",
                f"Ładunek: {_payload_text(manifest.get('payload', {}))}",
                f"Etapy wykonane: {', '.join(manifest.get('stages_done', [])) or MISSING_VALUE}",
            ],
        ),
        (f"Obrazy ({len(images)})", _limited(images)),
        (f"Wtyczki ({len(plugins)})", _limited(plugins)),
        (f"Ataki ({len(attacks)}; none oceniany zawsze)", _limited(attacks) or ["brak (tylko none)"]),
        ("Środowisko", [f"{name}: {value}" for name, value in manifest.get("environment", {}).items()]),
    ]
    return _text_page("Raport sesji WATERapp", sections)


def _thresholds_page() -> Figure:
    sections = [
        (
            "Progi zaliczenia (passed, 03_TOOLS_AND_ENV.md §3.2)",
            [
                f"PSNR ≥ {metrics.PSNR_MIN_DB} dB (obraz nośny względem obrazu ze znakiem, RGB)",
                f"SSIM ≥ {metrics.SSIM_MIN}",
                f"BER ≤ {metrics.BER_MAX_ATTACKED} po ataku",
                f"BER ≤ {metrics.BER_MAX_UNATTACKED} bez ataku (none)",
                f"NCC ≥ {metrics.NCC_MIN}",
                "passed = tak, gdy spełnione są wszystkie progi naraz.",
            ],
        ),
        (
            "Raport zbiorczy i scenariusze",
            [
                f"Grupowanie po: {', '.join(SUMMARY_GROUP_COLUMNS)}.",
                "W komórkach: średnia ± odchylenie standardowe próbkowe (ddof = 1); n – liczba wierszy grupy; "
                f"„{MISSING_VALUE}” – odchylenie nieokreślone dla n = 1 albo metryka pusta "
                "(attack_psnr i attack_ssim dla none).",
                "psnr, ssim – nośnik względem obrazu ze znakiem; attack_psnr, attack_ssim – obraz ze znakiem względem "
                "obrazu po ataku (kaskada: obraz końcowy). Dla ataków geometrycznych (rotation, scaling, cropping) "
                "PSNR po ataku mierzy także przesunięcie treści, a nie tylko degradację widoczną dla oka.",
                "Wykresy scenariuszy: punkty i słupki – średnia, wąsy – zakres min–max po obrazach; linie przerywane "
                f"– progi; linia kropkowana – odczyt losowy BER = {metrics.RANDOM_GUESS_BER}.",
                "Kompromis niewidoczność–odporność: PSNR osadzenia (none) i średni BER po wszystkich atakach sesji.",
                "Koszt czasowy liczony z wierszy none (każde osadzenie mierzone raz).",
            ],
        ),
        (
            "Plan analizy FPR (fpr_results.csv, opcjonalny)",
            [
                f"Fałszywy alarm: ekstrakcja z obrazu nieznakowanego daje BER ≤ τ = {metrics.BER_MAX_ATTACKED}; "
                "FPR – udział takich obrazów, krzywa FPR(τ) na siatce progów 0–0,5.",
                f"TPR@FPR: próg τ* z empirycznym FPR ≤ α = {metrics.FPR_TARGET:.1%} (WAVES) i udział obrazów ze znakiem "
                "z BER ≤ τ*; referencja dwumianowa – FPR losowej ekstrakcji K bitów (Macq i in. 2004).",
            ],
        ),
    ]
    return _text_page("Progi i metodyka", sections)


def _text_page(title: str, sections: Sequence[tuple[str, Sequence[str]]]) -> Figure:
    figure = Figure(figsize=A4_PORTRAIT)
    figure.text(TEXT_MARGIN, TEXT_TOP + 0.02, title, fontsize=15, weight="bold")
    top = TEXT_TOP - TEXT_HEADING_STEP
    for heading, lines in sections:
        figure.text(TEXT_MARGIN, top, heading, fontsize=10.5, weight="bold")
        top -= TEXT_HEADING_STEP
        for line in lines:
            for wrapped in textwrap.wrap(line, TEXT_WRAP, break_long_words=True) or [""]:
                figure.text(TEXT_MARGIN + 0.02, top, wrapped, fontsize=8.5)
                top -= TEXT_LINE_STEP
        top -= TEXT_SECTION_GAP
    return figure


def _limited(lines: Sequence[str]) -> list[str]:
    if len(lines) <= METADATA_LIST_LIMIT:
        return list(lines)
    return [*lines[:METADATA_LIST_LIMIT], f"… i jeszcze {len(lines) - METADATA_LIST_LIMIT}"]


def _payload_text(payload: Mapping[str, Any]) -> str:
    if payload.get("mode") == engine.PAYLOAD_RANDOM:
        return f"random, ziarno {payload.get('seed')}"
    return f"logo {Path(str(payload.get('logo') or '')).name}"


def _cascade_text(cascade: Sequence[Mapping[str, Any]]) -> str:
    return " + ".join(f"{step['name']}({_format_params(step['params'])})" for step in cascade)


def _stage_pages(session: Path, manifest: Mapping[str, Any]) -> list[Figure]:
    image_names = sorted(Path(image).name for image in manifest.get("images", []))
    branches = _embedded_branches(session, image_names[0]) if image_names else []
    cover_path = session / storage_mgr.COVER_STAGE / f"{storage_mgr.cover_stem(image_names[0])}{storage_mgr.IMAGE_SUFFIX}" if image_names else None
    if not branches or cover_path is None or not cover_path.is_file():
        return [_text_page("Obrazy etapów", [("Brak obrazów", ["Sesja nie zawiera obrazów 0_cover/ i 1_embedded/."])])]
    cover = image_mgr.load_image(cover_path)
    shown = branches[:MAX_STAGE_BRANCHES]
    pages: list[Figure] = []
    for start in range(0, len(shown), STAGE_BRANCHES_PER_PAGE):
        chunk = shown[start : start + STAGE_BRANCHES_PER_PAGE]
        figure = _chart_figure(A4_PORTRAIT)
        figure.suptitle(
            f"Obrazy etapów: {image_names[0]} – gałęzie {start + 1}–{start + len(chunk)} z {len(branches)}",
            fontsize=12,
            x=0.02,
            ha="left",
        )
        axes = figure.subplots(STAGE_BRANCHES_PER_PAGE, len(STAGE_COLUMN_TITLES), squeeze=False)
        for row, branch in enumerate(chunk):
            _draw_branch(figure, axes[row], session, cover, branch)
        for row in range(len(chunk), STAGE_BRANCHES_PER_PAGE):
            for axis in axes[row]:
                axis.set_axis_off()
        for axis, title in zip(axes[0], STAGE_COLUMN_TITLES):
            axis.set_title(title, fontsize=9)
        pages.append(figure)
    return pages


def _embedded_branches(session: Path, image_name: str) -> list[Path]:
    directory = session / storage_mgr.EMBEDDED_STAGE
    if not directory.is_dir():
        return []
    prefix = f"{storage_mgr.cover_stem(image_name)}{storage_mgr.NAME_SEPARATOR}"
    return sorted(
        path
        for path in directory.iterdir()
        if path.suffix == storage_mgr.IMAGE_SUFFIX and path.name.startswith(prefix) and storage_mgr.NAME_SEPARATOR not in path.stem[len(prefix) :]
    )


def _draw_branch(figure: Figure, axes: Sequence[Axes], session: Path, cover: np.ndarray, branch: Path) -> None:
    embedded = image_mgr.load_image(branch)
    difference = metrics.difference_map(cover, embedded)
    recovered_path = session / storage_mgr.EXTRACTED_STAGE / f"{storage_mgr.attacked_stem(branch.stem, ())}{storage_mgr.IMAGE_SUFFIX}"
    for axis in axes:
        axis.set_xticks([])
        axis.set_yticks([])
    axes[0].imshow(cover)
    axes[0].set_ylabel(branch.stem.split(storage_mgr.NAME_SEPARATOR, 1)[1], fontsize=8)
    axes[1].imshow(embedded)
    difference_image = axes[2].imshow(difference, cmap="inferno", vmin=0, vmax=max(1, int(difference.max())))
    figure.colorbar(difference_image, ax=axes[2], shrink=0.8)
    if recovered_path.is_file():
        axes[3].imshow(image_mgr.load_original_rgb(recovered_path), interpolation="nearest")
    else:
        axes[3].text(0.5, 0.5, "brak 3_extracted/", ha="center", va="center", transform=axes[3].transAxes)


def _summary_pages(results: pd.DataFrame) -> list[Figure]:
    if results.empty:
        return [_text_page("Raport zbiorczy", [("Brak wyników", ["Sesja nie zawiera results.csv (etap extract nie został wykonany)."])])]
    text = format_summary(metrics.summarize_results(results))
    return _text_table_pages("Raport zbiorczy: średnia ± odchylenie standardowe (n)", text)


def _text_table_pages(
    title: str,
    text: pd.DataFrame,
    widths: Mapping[str, float] = SUMMARY_COLUMN_WIDTHS,
    left_columns: Collection[str] = SUMMARY_GROUP_COLUMNS,
    subtitle: str = "",
) -> list[Figure]:
    """Tabela tekstowa dzielona na strony A4 (raport zbiorczy, tabele planu FPR)."""
    header = list(text.columns)
    rows = [[_wrap_cell(column, value, widths) for column, value in zip(header, row)] for row in text.itertuples(index=False)]
    chunks = _paginate(rows)
    return [
        _table_page(f"{title} – część {index + 1}/{len(chunks)}", header, chunk, widths, left_columns, subtitle)
        for index, chunk in enumerate(chunks)
    ]


def _wrap_cell(column: str, value: str, widths: Mapping[str, float] = SUMMARY_COLUMN_WIDTHS) -> list[str]:
    table_width_pt = A4_LANDSCAPE[0] * POINTS_PER_INCH * SUMMARY_TABLE_BOX[2]
    characters = int(widths[column] * table_width_pt / SUMMARY_CHAR_WIDTH_PT)
    return textwrap.wrap(value, characters, break_long_words=True) or [""]


def _paginate(rows: Sequence[list[list[str]]]) -> list[list[list[list[str]]]]:
    chunks: list[list[list[list[str]]]] = [[]]
    used = 0.0
    for row in rows:
        height = _row_lines(row)
        if chunks[-1] and used + height > SUMMARY_LINES_PER_PAGE:
            chunks.append([])
            used = 0.0
        chunks[-1].append(row)
        used += height
    return chunks


def _row_lines(row: Sequence[Sequence[str]]) -> float:
    return max(len(cell) for cell in row) + SUMMARY_ROW_PADDING


def _table_page(
    title: str,
    header: Sequence[str],
    rows: Sequence[Sequence[Sequence[str]]],
    widths: Mapping[str, float] = SUMMARY_COLUMN_WIDTHS,
    left_columns: Collection[str] = SUMMARY_GROUP_COLUMNS,
    subtitle: str = "",
) -> Figure:
    """Strona tabeli: kolumny ``left_columns`` wyrównane do lewej, pozostałe (liczby) do prawej; ``subtitle`` – legenda pod tabelą."""
    figure = Figure(figsize=A4_LANDSCAPE)
    figure.text(0.03, 0.95, title, fontsize=12, weight="bold")
    if subtitle:
        figure.text(0.03, TABLE_LEGEND_TOP, textwrap.fill(subtitle, 210), fontsize=6.5, va="top")
    axis = figure.add_axes(SUMMARY_TABLE_BOX)
    axis.set_axis_off()
    axis.set_xlim(0, 1)
    axis.set_ylim(0, 1)
    line_height = 1.0 / (SUMMARY_LINES_PER_PAGE + 2 + SUMMARY_ROW_PADDING)
    lefts = np.cumsum([0.0, *(widths[column] for column in header)])
    top = 1.0
    _draw_table_row(axis, header, [[column] for column in header], lefts, top, line_height, left_columns, weight="bold")
    top -= (1 + SUMMARY_ROW_PADDING) * line_height
    axis.plot([0, 1], [top, top], color="black", linewidth=0.6)
    for index, row in enumerate(rows):
        height = _row_lines(row) * line_height
        if index % 2:
            axis.fill_between([0, 1], top - height, top, color="#eeeeee", linewidth=0)
        _draw_table_row(axis, header, row, lefts, top, line_height, left_columns)
        top -= height
    return figure


def _draw_table_row(
    axis: Axes,
    header: Sequence[str],
    cells: Sequence[Sequence[str]],
    lefts: np.ndarray,
    top: float,
    line_height: float,
    left_columns: Collection[str],
    weight: str = "normal",
) -> None:
    for index, (column, lines) in enumerate(zip(header, cells)):
        numeric = column not in left_columns
        x = lefts[index + 1] - 0.004 if numeric else lefts[index] + 0.002
        axis.text(
            x,
            top - 0.2 * line_height,
            "\n".join(lines),
            ha="right" if numeric else "left",
            va="top",
            fontsize=SUMMARY_FONT_SIZE,
            weight=weight,
            linespacing=1.15,
        )


def _scenario_page(results: pd.DataFrame, scenario: Scenario, session: Path, manifest: Mapping[str, Any]) -> Figure:
    table = scenario_table(results, scenario)
    figure = _chart_figure(A4_LANDSCAPE)
    figure.suptitle(f"{scenario.title}\n{_scenario_chips(scenario, table)}", fontsize=12, x=0.02, ha="left")
    if scenario.kind == SCENARIO_MARKS:
        _draw_marks(figure, table, session, manifest)
        return figure
    drawers: Mapping[str, Callable[[Figure, pd.DataFrame, Scenario], None]] = {
        SCENARIO_QUALITY: _draw_quality,
        SCENARIO_ROBUSTNESS: _draw_robustness,
        SCENARIO_DEGRADATION: _draw_degradation,
        SCENARIO_TRADEOFF: _draw_tradeoff,
        SCENARIO_ATTACK_PARAM: _draw_attack_param,
        SCENARIO_PLUGIN_PARAM: _draw_plugin_param,
        SCENARIO_BER_MATRIX: _draw_ber_matrix,
        SCENARIO_TIMING: _draw_timing,
    }
    drawers[scenario.kind](figure, table, scenario)
    return figure


def _chart_figure(size: tuple[float, float]) -> Figure:
    figure = Figure(figsize=size, layout="constrained")
    figure.get_layout_engine().set(rect=(0, FOOTER_HEIGHT, 1, 1 - FOOTER_HEIGHT))
    return figure


def _scenario_chips(scenario: Scenario, table: pd.DataFrame) -> str:
    metric_names = ", ".join(METRIC_AXIS_TITLES.get(metric, metric) for metric in scenario.metrics)
    chips = [f"Metryki: {metric_names}", f"Wtyczki: {', '.join(plugin_order(table['plugin']))}"]
    if scenario.kind == SCENARIO_MARKS and not table.empty:
        layout = _marks_layout(table)
        chips.append(f"Obraz: {layout.image}")
        if layout.hidden:
            chips.append(layout.hidden)
    elif SUMMARY_COUNT_COLUMN in table.columns and not table.empty:
        counts = table[SUMMARY_COUNT_COLUMN].astype(int)
        chips.append(f"n = {counts.min()}" if counts.min() == counts.max() else f"n = {counts.min()}–{counts.max()}")
    return " · ".join(chips)


def _series_styles(table: pd.DataFrame) -> dict[str, dict[str, Any]]:
    styles: dict[str, dict[str, Any]] = {}
    variant_counts: dict[str, int] = {}
    for plugin, label in dict.fromkeys(zip(table["plugin"], table[PLUGIN_LABEL_COLUMN])):
        variant = variant_counts.get(plugin, 0)
        variant_counts[plugin] = variant + 1
        styles[label] = {
            "color": plugin_color(plugin),
            "hatch": VARIANT_HATCHES[variant % len(VARIANT_HATCHES)],
            "marker": VARIANT_MARKERS[variant % len(VARIANT_MARKERS)],
        }
    return styles


def _attack_markers(table: pd.DataFrame) -> dict[str, str]:
    attacks = _ordered_attacks(table["attack"].unique())
    return {attack: ATTACK_MARKERS[index % len(ATTACK_MARKERS)] for index, attack in enumerate(attacks)}


def _yerr(table: pd.DataFrame, metric: str) -> np.ndarray:
    lower, upper = whiskers(table, metric)
    return np.vstack([lower.to_numpy(dtype=float), upper.to_numpy(dtype=float)])


def _draw_quality(figure: Figure, table: pd.DataFrame, scenario: Scenario) -> None:
    styles = _series_styles(table)
    labels = list(table[PLUGIN_LABEL_COLUMN])
    for axis, metric in zip(figure.subplots(1, 2), scenario.metrics):
        axis.bar(
            labels,
            table[f"{metric}{MEAN_SUFFIX}"],
            yerr=_yerr(table, metric),
            color=[styles[label]["color"] for label in labels],
            hatch=[styles[label]["hatch"] for label in labels],
            capsize=3,
        )
        _finish_axis(axis, metric, "Wtyczka")
        axis.tick_params(axis="x", labelrotation=30)


def _draw_robustness(figure: Figure, table: pd.DataFrame, scenario: Scenario) -> None:
    for axis, metric in zip(figure.subplots(1, 2), scenario.metrics):
        _grouped_bars(axis, table, metric, ATTACK_LABEL_COLUMN)
        _finish_axis(axis, metric, "Wariant ataku")
    figure.axes[0].legend(fontsize=7)


def _grouped_bars(axis: Axes, table: pd.DataFrame, metric: str, category_column: str) -> None:
    styles = _series_styles(table)
    categories = list(dict.fromkeys(table[category_column]))
    width = 0.8 / len(styles)
    for index, (label, style) in enumerate(styles.items()):
        series = table[table[PLUGIN_LABEL_COLUMN] == label]
        positions = [categories.index(category) + (index - (len(styles) - 1) / 2) * width for category in series[category_column]]
        axis.bar(
            positions,
            series[f"{metric}{MEAN_SUFFIX}"],
            width,
            yerr=_yerr(series, metric),
            color=style["color"],
            hatch=style["hatch"],
            capsize=2,
            label=label,
        )
    axis.set_xticks(range(len(categories)), categories, rotation=30, ha="right")


def _draw_degradation(figure: Figure, table: pd.DataFrame, scenario: Scenario) -> None:
    """Metryka odporności w funkcji PSNR po ataku: kolor – wariant wtyczki, znacznik – atak, linia – warianty ataku."""
    quality_metric, *robustness_metrics = scenario.metrics
    styles = _series_styles(table)
    markers = _attack_markers(table)
    for axis, metric in zip(figure.subplots(1, len(robustness_metrics)), robustness_metrics):
        for (label, attack), points in table.groupby([PLUGIN_LABEL_COLUMN, "attack"], sort=False):
            ordered = points.sort_values(f"{quality_metric}{MEAN_SUFFIX}")
            axis.errorbar(
                ordered[f"{quality_metric}{MEAN_SUFFIX}"],
                ordered[f"{metric}{MEAN_SUFFIX}"],
                yerr=_yerr(ordered, metric),
                color=styles[label]["color"],
                marker=markers[attack],
                linestyle="-" if len(ordered) > 1 else "none",
                capsize=2,
            )
        axis.ticklabel_format(useOffset=False)
        attacked_only = (metrics.BER_MAX_ATTACKED,) if metric == RANDOM_GUESS_METRIC else None
        _finish_axis(axis, metric, METRIC_AXIS_TITLES[quality_metric], thresholds=attacked_only)
    series_handles = [Line2D([], [], color=style["color"], label=label) for label, style in styles.items()]
    attack_handles = [Line2D([], [], color="gray", marker=marker, linestyle="none", label=attack) for attack, marker in markers.items()]
    figure.axes[0].legend(handles=[*series_handles, *attack_handles], fontsize=7)


def _draw_tradeoff(figure: Figure, table: pd.DataFrame, scenario: Scenario) -> None:
    """Średni BER po atakach w funkcji PSNR osadzenia; warianty jednej wtyczki połączone linią."""
    quality_metric, robustness_metric = scenario.metrics
    axis = figure.subplots()
    for plugin, points in table.groupby("plugin", sort=False):
        ordered = points.sort_values(f"{quality_metric}{MEAN_SUFFIX}")
        x_values = ordered[f"{quality_metric}{MEAN_SUFFIX}"]
        y_values = ordered[f"{robustness_metric}{MEAN_SUFFIX}"]
        axis.errorbar(
            x_values,
            y_values,
            xerr=_yerr(ordered, quality_metric),
            yerr=_yerr(ordered, robustness_metric),
            color=plugin_color(str(plugin)),
            marker="o",
            linestyle="-" if len(ordered) > 1 else "none",
            capsize=3,
            label=str(plugin),
        )
        if len(ordered) > 1:
            for label, x_value, y_value in zip(ordered[PLUGIN_LABEL_COLUMN], x_values, y_values):
                axis.annotate(label, (x_value, y_value), textcoords="offset points", xytext=(4, 4), fontsize=6)
    axis.axvline(metrics.PSNR_MIN_DB, **THRESHOLD_LINE_STYLE)
    axis.ticklabel_format(useOffset=False)
    _finish_axis(axis, robustness_metric, METRIC_AXIS_TITLES[quality_metric], thresholds=(metrics.BER_MAX_ATTACKED,))
    axis.legend(fontsize=7)


def _draw_attack_param(figure: Figure, table: pd.DataFrame, scenario: Scenario) -> None:
    styles = _series_styles(table)
    for axis, metric in zip(figure.subplots(1, len(scenario.metrics)), scenario.metrics):
        if not has_values(table, f"{metric}{MEAN_SUFFIX}"):
            _no_values(axis, metric)
            continue
        for label, style in styles.items():
            series = table[table[PLUGIN_LABEL_COLUMN] == label]
            _line(axis, series, metric, label, color=style["color"], marker=style["marker"])
        _finish_axis(axis, metric, f"{scenario.attack}.{scenario.param}")
    figure.axes[0].legend(fontsize=7)


def _draw_plugin_param(figure: Figure, table: pd.DataFrame, scenario: Scenario) -> None:
    """PSNR i SSIM (wiersze ``none``) oraz BER i NCC (seria na każdy wariant ataku) w funkcji parametru."""
    x_title = f"{scenario.plugin}.{scenario.param}"
    quality_axes, robustness_axes = figure.subplots(2, 2)
    baseline = table[table["attack"] == NO_ATTACK]
    for axis, metric in zip(quality_axes, PLUGIN_SWEEP_QUALITY_METRICS):
        _line(axis, baseline, metric, NO_ATTACK, color=plugin_color(str(scenario.plugin)), marker="o")
        _finish_axis(axis, metric, x_title)
    for axis, metric in zip(robustness_axes, PLUGIN_SWEEP_ROBUSTNESS_METRICS):
        for label in dict.fromkeys(table[ATTACK_LABEL_COLUMN]):
            _line(axis, table[table[ATTACK_LABEL_COLUMN] == label], metric, label, marker="o")
        _finish_axis(axis, metric, x_title)
    robustness_axes[0].legend(fontsize=6)


def _line(axis: Axes, series: pd.DataFrame, metric: str, label: str, **style: Any) -> None:
    values = list(series[VALUE_COLUMN])
    positions = values if all(isinstance(value, int | float) and not isinstance(value, bool) for value in values) else [str(value) for value in values]
    axis.errorbar(
        positions,
        series[f"{metric}{MEAN_SUFFIX}"],
        yerr=_yerr(series, metric),
        capsize=3,
        label=label,
        **style,
    )


def _no_values(axis: Axes, metric: str) -> None:
    axis.set_axis_off()
    axis.text(
        0.5,
        0.5,
        f"Brak wartości {metric} w results.csv\n(sesja sprzed dodania kolumny)",
        ha="center",
        va="center",
        transform=axis.transAxes,
    )


def _draw_ber_matrix(figure: Figure, table: pd.DataFrame, scenario: Scenario) -> None:
    """Mapa ciepła średniego BER: skala od 0 do odczytu losowego, wyższe wartości w kolorze krańcowym."""
    metric = scenario.metrics[0]
    axis = figure.subplots()
    rows = list(dict.fromkeys(table[PLUGIN_LABEL_COLUMN]))
    columns = list(dict.fromkeys(table.sort_values(["attack"], key=_attack_rank_key, kind="stable")[ATTACK_LABEL_COLUMN]))
    matrix = table.pivot_table(index=PLUGIN_LABEL_COLUMN, columns=ATTACK_LABEL_COLUMN, values=f"{metric}{MEAN_SUFFIX}").reindex(
        index=rows, columns=columns
    )
    image = axis.imshow(matrix.to_numpy(dtype=float), cmap="RdYlGn_r", vmin=0.0, vmax=metrics.RANDOM_GUESS_BER, aspect="auto")
    for row_index, column_index in np.ndindex(matrix.shape):
        value = matrix.iat[row_index, column_index]
        axis.text(column_index, row_index, format_number(value, METRIC_DECIMALS[metric]), ha="center", va="center", fontsize=6)
    axis.set_xticks(range(len(columns)), columns, rotation=30, ha="right")
    axis.set_yticks(range(len(rows)), rows)
    axis.set_xlabel("Wariant ataku")
    axis.set_ylabel("Wtyczka")
    figure.colorbar(image, ax=axis, label=f"Średni BER (skala 0 – {metrics.RANDOM_GUESS_BER}: odczyt losowy)")


@dataclass(frozen=True)
class _MarksLayout:
    image: str
    rows: pd.DataFrame
    series: list[str]
    attacks: list[str]
    hidden: str


def _marks_layout(table: pd.DataFrame) -> _MarksLayout:
    """Pierwszy obraz tabeli znaków, jego warianty wtyczek i ataku (najwyżej ``MAX_MARK_ROWS`` × ``MAX_MARK_COLUMNS``)."""
    image = str(table[IMAGE_COLUMN].iloc[0])
    rows = table[table[IMAGE_COLUMN] == image]
    series = list(dict.fromkeys(rows[PLUGIN_LABEL_COLUMN]))
    attacks = list(dict.fromkeys(rows.sort_values(["attack"], key=_attack_rank_key, kind="stable")[ATTACK_LABEL_COLUMN]))
    hidden = ""
    if len(series) > MAX_MARK_ROWS or len(attacks) > MAX_MARK_COLUMNS:
        hidden = (
            f"pokazano {min(len(series), MAX_MARK_ROWS)} z {len(series)} wariantów wtyczek "
            f"i {min(len(attacks), MAX_MARK_COLUMNS)} z {len(attacks)} wariantów ataku"
        )
    return _MarksLayout(image, rows, series[:MAX_MARK_ROWS], attacks[:MAX_MARK_COLUMNS], hidden)


def _draw_marks(figure: Figure, table: pd.DataFrame, session: Path, manifest: Mapping[str, Any]) -> None:
    """Siatka znaków odzyskanych pierwszego obrazu: wiersze – warianty wtyczek, kolumny – znak wzorcowy i warianty ataku."""
    if table.empty:
        return
    layout = _marks_layout(table)
    axes = figure.subplots(len(layout.series), len(layout.attacks) + 1, squeeze=False)
    for axis in axes.ravel():
        axis.set_xticks([])
        axis.set_yticks([])
    reference = _reference_logo(manifest, layout.image)
    _draw_mark(axes[0][0], reference, "Znak wzorcowy")
    for axis in axes[1:, 0]:
        axis.set_axis_off()
    for row_index, label in enumerate(layout.series):
        axes[row_index][1].set_ylabel(textwrap.fill(label, 22), fontsize=7)
        for column_index, attack in enumerate(layout.attacks, start=1):
            axis = axes[row_index][column_index]
            match = layout.rows[(layout.rows[PLUGIN_LABEL_COLUMN] == label) & (layout.rows[ATTACK_LABEL_COLUMN] == attack)]
            if match.empty:
                axis.set_axis_off()
                continue
            row = match.iloc[0]
            path = recovered_mark_path(session, row)
            _draw_mark(axis, payload_mgr.load_logo(path) if path.is_file() else None, f"BER {format_number(row['ber'], METRIC_DECIMALS['ber'])}")
            if row_index == 0:
                axis.set_title(textwrap.fill(attack, 18), fontsize=6)


def _draw_mark(axis: Axes, logo: np.ndarray | None, caption: str) -> None:
    if logo is None:
        axis.text(0.5, 0.5, "brak pliku", ha="center", va="center", transform=axis.transAxes, fontsize=6)
    else:
        axis.imshow(logo, cmap="gray", vmin=0, vmax=255, interpolation="nearest")
    axis.set_xlabel(caption, fontsize=6)


def _reference_logo(manifest: Mapping[str, Any], image_name: str) -> np.ndarray | None:
    """Znak wzorcowy obrazu (logo po binaryzacji profilu albo bity trybu ``random``); ``None`` bez pliku logo."""
    profile = payload_mgr.get_profile(str(manifest["profile"]))
    try:
        bits = engine.PayloadSpec(**manifest["payload"]).bits(image_name, profile)
    except (OSError, ValueError):
        return None
    return payload_mgr.bits_to_logo(bits, profile)


def _draw_timing(figure: Figure, table: pd.DataFrame, scenario: Scenario) -> None:
    axis = figure.subplots()
    styles = _series_styles(table)
    labels = list(table[PLUGIN_LABEL_COLUMN])
    width = 0.38
    for offset, metric, hatch in ((-width / 2, "embed_time_s", ""), (width / 2, "extract_time_s", "//")):
        axis.bar(
            np.arange(len(labels)) + offset,
            table[f"{metric}{MEAN_SUFFIX}"],
            width,
            yerr=_yerr(table, metric),
            color=[styles[label]["color"] for label in labels],
            hatch=hatch,
            capsize=3,
        )
    axis.set_xticks(range(len(labels)), labels, rotation=30, ha="right")
    axis.set_xlabel("Wtyczka")
    axis.set_ylabel("Czas [s]")
    axis.legend(
        handles=[Patch(facecolor="lightgray", label="embed()"), Patch(facecolor="lightgray", hatch="//", label="extract()")],
        fontsize=7,
    )


def _fpr_pages(fpr_results: pd.DataFrame, results: pd.DataFrame) -> list[Figure]:
    """Sekcja planu FPR (``gui.md`` §8): wykresy, tabela FPR z referencją dwumianową i ``TPR@FPR``."""
    if fpr_results.empty:
        return []
    tables = fpr_tables(fpr_results, results)
    pages = [
        _fpr_chart_page(tables),
        *_text_table_pages(
            TITLE_FPR_TABLE, format_fpr_summary(tables.summary), FPR_COLUMN_WIDTHS, FPR_TEXT_LEFT_COLUMNS, FPR_LEGEND
        ),
    ]
    if not tables.tpr.empty:
        pages.extend(
            _text_table_pages(
                TITLE_TPR_AT_FPR, format_tpr_summary(tables.tpr), TPR_COLUMN_WIDTHS, FPR_TEXT_LEFT_COLUMNS, TPR_LEGEND
            )
        )
    return pages


def _fpr_chart_page(tables: FprTables) -> Figure:
    figure = _chart_figure(A4_LANDSCAPE)
    counts = tables.summary[SUMMARY_COUNT_COLUMN].astype(int)
    chips = [
        "Metryki: BER, FPR",
        f"Wtyczki: {', '.join(plugin_order(tables.summary['plugin']))}",
        f"n = {counts.min()}" if counts.min() == counts.max() else f"n = {counts.min()}–{counts.max()}",
        f"τ = {metrics.BER_MAX_ATTACKED}",
        f"α = {metrics.FPR_TARGET:.1%}",
    ]
    figure.suptitle(f"{TITLE_FPR}\n{' · '.join(chips)}", fontsize=12, x=0.02, ha="left")
    distribution_axis, curve_axis = figure.subplots(1, 2)
    _draw_fpr_distribution(distribution_axis, tables)
    _draw_fpr_curve(curve_axis, tables)
    return figure


def _draw_fpr_distribution(axis: Axes, tables: FprTables) -> None:
    """Rozkład BER bez osadzenia: pudełko i punkty obrazów na wariant wtyczki, linie progu τ i odczytu losowego."""
    styles = _series_styles(tables.summary)
    labels = list(styles)
    values = [tables.rows.loc[tables.rows[PLUGIN_LABEL_COLUMN] == label, "ber"].to_numpy(dtype=float) for label in labels]
    axis.boxplot(values, positions=range(len(labels)), widths=0.5, showfliers=False, medianprops={"color": "black"})
    for position, (label, points) in enumerate(zip(labels, values)):
        offsets = np.linspace(-FPR_JITTER_WIDTH / 2, FPR_JITTER_WIDTH / 2, len(points)) if len(points) > 1 else np.zeros(1)
        axis.scatter(position + offsets, points, s=10, color=styles[label]["color"], zorder=3)
    axis.set_xticks(range(len(labels)), labels, rotation=30, ha="right")
    _finish_axis(axis, "ber", "Wtyczka", thresholds=(metrics.BER_MAX_ATTACKED,))
    axis.set_ylabel("BER (obrazy nieznakowane)")
    highest = max(float(tables.rows["ber"].max()), metrics.RANDOM_GUESS_BER)
    axis.set_ylim(0.0, highest + FPR_AXIS_MARGIN)


def _draw_fpr_curve(axis: Axes, tables: FprTables) -> None:
    """Empiryczna krzywa ``FPR(τ)`` wariantów i referencja dwumianowa dla każdej pojemności ``K``."""
    styles = _series_styles(tables.summary)
    for label, style in styles.items():
        series = tables.curve[tables.curve[PLUGIN_LABEL_COLUMN] == label]
        axis.plot(series[FPR_TAU_COLUMN], series[metrics.FPR_COLUMN], color=style["color"], marker=style["marker"], markersize=3, label=label)
    for capacity in sorted(tables.summary["capacity_bits"].astype(int).unique()):
        reference = [metrics.binomial_fpr(int(capacity), tau) for tau in metrics.FPR_THRESHOLDS]
        axis.plot(metrics.FPR_THRESHOLDS, reference, **RANDOM_GUESS_LINE_STYLE, label=f"referencja dwumianowa (K = {capacity})")
    axis.axvline(metrics.BER_MAX_ATTACKED, **THRESHOLD_LINE_STYLE)
    axis.set_xlabel("Próg τ (BER)")
    axis.set_ylabel("FPR")
    axis.set_ylim(-0.02, 1.02)
    axis.legend(fontsize=7)


def _attack_rank_key(column: pd.Series) -> pd.Series:
    ranks = {attack: rank for rank, attack in enumerate(_ordered_attacks(column.unique()))}
    return column.map(ranks)


def _finish_axis(axis: Axes, metric: str, x_title: str, thresholds: Sequence[float] | None = None) -> None:
    """Progi ``passed`` (domyślnie ``METRIC_THRESHOLDS``), linia odczytu losowego dla BER i tytuły osi."""
    for threshold in METRIC_THRESHOLDS.get(metric, ()) if thresholds is None else thresholds:
        axis.axhline(threshold, **THRESHOLD_LINE_STYLE)
    if metric == RANDOM_GUESS_METRIC:
        axis.axhline(metrics.RANDOM_GUESS_BER, **RANDOM_GUESS_LINE_STYLE)
    axis.set_ylabel(METRIC_AXIS_TITLES[metric])
    axis.set_xlabel(x_title)


def _add_footers(pages: Sequence[Figure], session_name: str) -> None:
    for number, page in enumerate(pages, start=1):
        page.text(0.98, 0.01, f"WATERapp · sesja {session_name} · strona {number}/{len(pages)}", ha="right", fontsize=7, color="gray")
