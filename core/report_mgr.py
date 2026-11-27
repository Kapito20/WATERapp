"""Scenariusze analizy wyników i raport PDF sesji.

Specyfikacja: ``02_ARCHITECTURE.md`` §3 (raport zbiorczy, zestawienie dwóch sesji, raport PDF) oraz
``agents/prompts/gui.md`` §8 (scenariusze). ``select_results`` zawęża wyniki do wybranej konfiguracji
wykresów (warianty wtyczek i ataki), ``detect_scenarios`` wykrywa scenariusze w ``results.csv``,
``scenario_table`` podaje wartości wykresu według reguły grupowania raportu zbiorczego
(``metrics.summarize_results`` z 95% CI oraz statystykami min i max), ``fpr_tables`` – wartości kafelka
planu analizy FPR z ``fpr_results.csv`` (cel 9), ``compare_sessions`` – zestawienie dwóch sesji
(np. Profil A vs B), a ``export_pdf`` składa raport PDF dowolnego slotu sesji (``matplotlib`` bez
``pyplot``; strony jako figury – ``report_pages``). Moduł jest jedynym źródłem progów, kolejności ataków,
nazw algorytmów, etykiet i formatowania liczb dla CLI, PDF i zakładki Analysis. Moduł wyłącznie czyta sesję.

Kolejność, kolory i nazwy wtyczek wynikają z rejestru wtyczek katalogu roboczego (argument ``workspace``,
domyślnie ``workspace/`` repozytorium): wtyczka użytkownika z ``workspace/plugins/`` ma w raporcie PDF
sesji izolowanej ten sam kolor, kolejność i nazwę co w rejestrze tego katalogu.

Koszt czasowy liczony jest z wierszy ``attack = none``: każde osadzenie występuje w nich
dokładnie raz, a w wierszach z atakiem ten sam czas ``embed()`` jest powtórzony. Wąsy wykresów
obejmują zakres min–max po obrazach: BER nie schodzi poniżej 0, więc wąsy ±σ wychodziłyby
poza dziedzinę metryki. Wyjątkiem jest kompromis niewidoczność–odporność: wąsy to 95% CI
po obrazach, a BER jest równo ważony po kategoriach ataków (decyzja użytkownika 2026-11-25)
osobno w każdej rodzinie ataków (``attack_mgr.attack_family``, etap 10.2): kolumny bez przedrostka
obejmują wyłącznie ataki klasyczne, kolumny ``dl_`` – ataki DL.
"""

import colorsys
import functools
import io
import json
import math
import textwrap
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, NamedTuple

import matplotlib
import numpy as np
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.cm import ScalarMappable
from matplotlib.colors import Normalize, to_hex
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from scipy.interpolate import PchipInterpolator

from core import attack_mgr, engine, image_mgr, metrics, payload_mgr, storage_mgr
from core.metrics import METRIC_DECIMALS, NO_ATTACK, SUMMARY_COUNT_COLUMN, SUMMARY_GROUP_COLUMNS, SUMMARY_VALUE_COLUMNS
from core.storage_mgr import WORKSPACE_DIR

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
CI_LOW_SUFFIX: str = f"_{metrics.CI_LOW}"
CI_HIGH_SUFFIX: str = f"_{metrics.CI_HIGH}"
MIN_SUFFIX: str = "_min"
MAX_SUFFIX: str = "_max"
STATISTIC_SUFFIXES: tuple[str, ...] = (MEAN_SUFFIX, STD_SUFFIX, CI_LOW_SUFFIX, CI_HIGH_SUFFIX, MIN_SUFFIX, MAX_SUFFIX)
SCENARIO_STATISTICS: tuple[str, ...] = (*metrics.SUMMARY_STATISTICS, *metrics.RANGE_STATISTICS)
ATTACK_STD_SUFFIX: str = "_attack_std"
ATTACK_MIN_SUFFIX: str = "_attack_min"
ATTACK_MAX_SUFFIX: str = "_attack_max"
ATTACK_SPREAD_SUFFIXES: tuple[str, ...] = (ATTACK_STD_SUFFIX, ATTACK_MIN_SUFFIX, ATTACK_MAX_SUFFIX)
"""Rozrzut średnich kategorii ataków w tabeli kompromisu (odchylenie, najlepsza i najgorsza kategoria)."""
ATTACK_COUNT_COLUMN: str = "n_attacks"
FAMILIES: tuple[str, ...] = (attack_mgr.FAMILY_CLASSICAL, attack_mgr.FAMILY_DL)
FAMILY_LABELS: Mapping[str, str] = MappingProxyType({attack_mgr.FAMILY_CLASSICAL: "ataki klasyczne", attack_mgr.FAMILY_DL: "ataki DL"})
DL_COLUMN_PREFIX: str = "dl_"
FAMILY_COLUMN_PREFIXES: Mapping[str, str] = MappingProxyType({attack_mgr.FAMILY_CLASSICAL: "", attack_mgr.FAMILY_DL: DL_COLUMN_PREFIX})
"""Przedrostek kolumn agregatu rodziny ataków (tabela kompromisu, zestawienie sesji). Kolumny ataków klasycznych
zachowują nazwy i definicję sprzed rodziny DL, więc ich wyniki są porównywalne z sesjami bez ataków DL."""
FAMILY_COLUMN: str = "family"
FAMILY_LABEL_COLUMN: str = "family_label"
FAMILY_PLOT_STYLES: Mapping[str, Mapping[str, str]] = MappingProxyType(
    {
        attack_mgr.FAMILY_CLASSICAL: MappingProxyType({"marker": "o", "linestyle": "-"}),
        attack_mgr.FAMILY_DL: MappingProxyType({"marker": "s", "linestyle": "--"}),
    }
)
"""Znacznik i linia serii rodziny ataków na wykresie kompromisu w PDF (kolor – wtyczka)."""
SERIES_COLUMNS: tuple[str, ...] = ("plugin", "params", "profile", "payload")
"""Kolumny grupujące bez ataku: wariant wtyczki w sesji (profil i ładunek są stałe w sesji)."""
MISSING_VALUE: str = "—"
CELL_LINE_SEPARATOR: str = "\n"
"""Druga linia komórki tekstowej (95% CI raportu zbiorczego, różnica zestawienia sesji) w CLI i PDF."""

ROBUSTNESS_METRIC_NAMES: Mapping[str, str] = MappingProxyType({"ber": "BER", "ncc": "NCC"})
GEOMETRIC_ATTACKS: tuple[str, ...] = ("rotation", "scaling", "cropping")
"""Ataki geometryczne: ich ``attack_psnr`` obejmuje przesunięcie treści (``03_TOOLS_AND_ENV.md`` §3.1)."""

COMPARISON_KEY_COLUMNS: tuple[str, ...] = ("plugin", "params")
"""Wariant wtyczki zestawienia dwóch sesji: profil i ładunek należą do sesji, więc nie łączą wierszy."""
FIRST_SUFFIX: str = "_1"
SECOND_SUFFIX: str = "_2"
DELTA_SUFFIX: str = "_delta"
COMPARISON_OVERVIEW_METRICS: tuple[str, ...] = ("capacity_bits", "bpp", "psnr_mean", "ber_mean", f"{DL_COLUMN_PREFIX}ber_mean")
COMPARISON_INTERVAL_METRICS: tuple[str, ...] = ("psnr", "ber")
COMPARISON_ATTACK_METRICS: tuple[str, ...] = ("ber_mean", "ncc_mean")
COMPARISON_DECIMALS: Mapping[str, int] = MappingProxyType(
    {
        "capacity_bits": 0,
        "bpp": METRIC_DECIMALS["bpp"],
        **{f"{metric}{MEAN_SUFFIX}": METRIC_DECIMALS[metric] for metric in ("psnr", "ber", "ncc")},
        f"{DL_COLUMN_PREFIX}ber{MEAN_SUFFIX}": METRIC_DECIMALS["ber"],
    }
)
COMPARISON_LEGEND: str = (
    "W komórkach: sesja 1 → sesja 2 i w drugiej linii Δ = sesja 2 − sesja 1; „—” bez linii Δ – wariant albo atak tylko w jednej sesji. "
    "psnr_mean – PSNR osadzenia (none); ber_mean w tabeli algorytmów – BER po atakach klasycznych równo ważony po kategoriach "
    "ataków (jak na wykresie kompromisu), dl_ber_mean – to samo dla ataków DL (kolumna tylko przy atakach DL w którejś sesji), "
    "w tabeli ataków – średni BER wariantu ataku; n – liczba obrazów."
)
TITLE_COMPARISON: str = "Zestawienie sesji"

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
"""Paleta wtyczek: kolor przypisany według kolejności rejestru (``engine.plugin_keys(workspace)``)."""

DEGRADATION_COLOR_SCALE: str = "plasma"
"""Ciągła paleta kolorów dla przebiegu jednego parametru liczbowego wtyczki (Plotly i PDF)."""

APPROXIMATION_METHOD_LABEL: str = "LOESS (lokalna regresja wielomianowa)"
APPROXIMATION_FRAC: float = 0.28
APPROXIMATION_GRID_POINTS: int = 120
ROBUSTNESS_DENSE_GROUP_MAX: int = 8
BAR_LABEL_MAX_ITEMS: int = 12
DENSE_WHISKER_MAX: int = 12
DEGRADATION_WHISKER_MAX_POINTS: int = 25
TRADEOFF_ANNOTATE_MAX: int = 6
BER_MATRIX_PDF_MAX_ROWS: int = 24
MAX_MARK_SERIES_PAGE: int = 10
ZERO_FLOOR_MARGIN: float = -0.025
APPROXIMATION_FLOOR_ZERO_METRICS: frozenset[str] = frozenset({"psnr", "attack_psnr", "embed_time_s", "extract_time_s"})

DEGRADATION_SIGNAL_TITLE: str = "Ataki sygnałowe"
DEGRADATION_SIGNAL_DL_TITLE: str = "Ataki sygnałowe i DL"
DEGRADATION_GEOMETRIC_TITLE: str = "Ataki geometryczne"

VARIANT_HATCHES: tuple[str, ...] = ("", "//", "..", "xx", "\\\\")
VARIANT_MARKERS: tuple[str, ...] = ("o", "s", "^", "D", "v")
ATTACK_MARKERS: tuple[str, ...] = ("o", "s", "^", "D", "v", "P", "X", "*", "h", "<")
THRESHOLD_LINE_STYLE: Mapping[str, Any] = MappingProxyType({"linestyle": "--", "color": "gray", "linewidth": 0.8})
RANDOM_GUESS_LINE_STYLE: Mapping[str, Any] = MappingProxyType({"linestyle": ":", "color": "dimgray", "linewidth": 1.2})
RANDOM_GUESS_LABEL: str = f"odczyt losowy (BER = {metrics.RANDOM_GUESS_BER})"
SERIES_AXIS_TITLE: str = "Algorytm"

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


class Threshold(NamedTuple):
    """Próg ``passed`` na wykresie (``gui.md`` §8): wartość ze stałych ``core.metrics`` i opis linii."""

    value: float
    label: str


METRIC_THRESHOLDS: Mapping[str, tuple[Threshold, ...]] = MappingProxyType(
    {
        "psnr": (Threshold(metrics.PSNR_MIN_DB, f"PSNR ≥ {metrics.PSNR_MIN_DB} dB"),),
        "ssim": (Threshold(metrics.SSIM_MIN, f"SSIM ≥ {metrics.SSIM_MIN}"),),
        "ber": (
            Threshold(metrics.BER_MAX_ATTACKED, f"BER ≤ {metrics.BER_MAX_ATTACKED} (po ataku)"),
            Threshold(metrics.BER_MAX_UNATTACKED, f"BER ≤ {metrics.BER_MAX_UNATTACKED} ({NO_ATTACK})"),
        ),
        "ncc": (Threshold(metrics.NCC_MIN, f"NCC ≥ {metrics.NCC_MIN}"),),
    }
)
"""Linie progów wykresów raportu PDF i zakładki Analysis (te same wartości i opisy)."""
ATTACKED_BER_THRESHOLDS: tuple[Threshold, ...] = METRIC_THRESHOLDS["ber"][:1]
"""Próg BER po ataku – jedyny próg BER wykresów z samymi wierszami z atakiem (degradacja, kompromis, FPR)."""
THRESHOLD_LABEL_SIZE: float = 6.0

A4_PORTRAIT: tuple[float, float] = (8.27, 11.69)
A4_LANDSCAPE: tuple[float, float] = (11.69, 8.27)
POINTS_PER_INCH: float = 72.0
PDF_RC_PARAMS: Mapping[str, Any] = MappingProxyType(
    {"font.family": "DejaVu Sans", "font.size": 8, "pdf.fonttype": 42, "axes.unicode_minus": True}
)
FOOTER_HEIGHT: float = 0.03
NOTE_HEIGHT: float = 0.05
NOTE_WRAP: int = 160

TEXT_MARGIN: float = 0.07
TEXT_TOP: float = 0.93
TEXT_LINE_STEP: float = 0.016
TEXT_HEADING_STEP: float = 0.024
TEXT_SECTION_GAP: float = 0.012
TEXT_FIRST_LINE: float = TEXT_TOP - TEXT_HEADING_STEP
TEXT_BOTTOM: float = 0.06
"""Najniższa linia tekstu strony A4: nad stopką (``FOOTER_HEIGHT``), na wysokości dolnej krawędzi tabel."""
TEXT_WRAP: int = 95
TEXT_TITLE_SIZE: float = 15.0
TEXT_HEADING_SIZE: float = 10.5
TEXT_LINE_SIZE: float = 8.5
CONTINUED_SUFFIX: str = " (cd.)"
"""Dopisek tytułu strony i nagłówka sekcji kontynuowanej na kolejnej stronie A4."""

STAGE_BRANCHES_PER_PAGE: int = 4
MAX_STAGE_BRANCHES: int = 8
STAGE_COLUMN_TITLES: tuple[str, ...] = ("Nośnik", "Obraz ze znakiem", "Mapa osadzenia |Δ|", "Znak odzyskany (none)")
STAGE_LABEL_WRAP: int = 28

SUMMARY_LINES_PER_PAGE: int = 54
SUMMARY_ROW_PADDING: float = 0.35
SUMMARY_FONT_SIZE: float = 5.5
SUMMARY_CHAR_WIDTH_PT: float = 3.5
SUMMARY_TABLE_BOX: tuple[float, float, float, float] = (0.03, 0.06, 0.94, 0.86)
SUMMARY_COLUMN_WIDTHS: Mapping[str, float] = MappingProxyType(
    {
        "plugin": 0.05,
        "params": 0.1,
        "profile": 0.03,
        "payload": 0.065,
        "attack": 0.06,
        "attack_params": 0.083,
        SUMMARY_COUNT_COLUMN: 0.02,
        "psnr": 0.074,
        "ssim": 0.074,
        "attack_psnr": 0.074,
        "attack_ssim": 0.074,
        "ber": 0.074,
        "ncc": 0.074,
        "embed_time_s": 0.074,
        "extract_time_s": 0.074,
    }
)
"""Szerokość kolumny tabeli raportu zbiorczego jako ułamek szerokości tabeli (suma 1); kolumna metryki mieści
w jednej linii przedział ``[0.0000; 0.1371]``."""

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

REGISTRY_CACHE_SIZE: int = 8
"""Najwięcej rejestrów nazw wtyczek w pamięci (``workspace/`` aplikacji i katalogi izolowane testów)."""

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


def detect_scenarios(results: pd.DataFrame, workspace: Path = WORKSPACE_DIR) -> list[Scenario]:
    """Scenariusze analizy w kolejności tabeli ``gui.md`` §8 (przebiegi w kolejności rejestru wtyczek ``workspace``).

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
    attacks = ordered_attacks(results["attack"].unique())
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
    scenarios.extend(_attack_param_scenarios(results, attacked, workspace))
    scenarios.extend(_plugin_param_scenarios(results, workspace))
    if attacked:
        scenarios.append(Scenario(SCENARIO_BER_MATRIX, TITLE_BER_MATRIX))
    scenarios.append(Scenario(SCENARIO_MARKS, TITLE_MARKS))
    if has_baseline:
        scenarios.append(Scenario(SCENARIO_TIMING, TITLE_TIMING))
    return scenarios


def scenario_table(results: pd.DataFrame, scenario: Scenario, workspace: Path = WORKSPACE_DIR) -> pd.DataFrame:
    """Wartości wykresu scenariusza: grupy raportu zbiorczego z etykietami wtyczki i ataku.

    Wiersze w kolejności rejestru wtyczek ``workspace``, etykiety z nazwami algorytmów tego rejestru.

    Grupowanie po ``plugin, params, profile, payload, attack, attack_params``
    (``02_ARCHITECTURE.md`` §3); dla każdej metryki scenariusza średnia (``_mean``),
    odchylenie próbkowe (``_std``), minimum (``_min``), maksimum (``_max``) i liczebność
    ``n``. Przebiegi parametru mają kolumnę ``value``; macierz średniego BER –
    ``passed_share`` (udział ``passed = tak``). Kompromis grupuje po wariancie wtyczki
    (``SERIES_COLUMNS``): PSNR z wierszy ``none``, BER równo ważony po kategoriach ataków
    osobno dla ataków klasycznych (kolumny bez przedrostka) i DL (``dl_``; postać długa –
    ``tradeoff_families``). Macierz znaków odzyskanych to wiersze ``results.csv`` bez
    grupowania (kolumna ``image``, BER i NCC wiersza).

    Raises:
        ValueError: Nieznany rodzaj scenariusza.
    """
    builders: Mapping[str, Callable[[pd.DataFrame, Scenario, Path], pd.DataFrame]] = {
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
    return builders[scenario.kind](results, scenario, workspace)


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


def series_keys(results: pd.DataFrame, workspace: Path = WORKSPACE_DIR) -> list[SeriesKey]:
    """Warianty wtyczek wyników w kolejności rejestru ``workspace`` i wartości ``params``."""
    pairs = results[["plugin", "params"]].drop_duplicates()
    return [(str(plugin), str(params)) for plugin, params in _sorted(pairs, ("plugin", "params"), workspace).itertuples(index=False)]


def series_labels(results: pd.DataFrame, workspace: Path = WORKSPACE_DIR) -> dict[SeriesKey, str]:
    """Etykieta wariantu wtyczki: nazwa algorytmu, a przy kilku wariantach także parametry różniące warianty."""
    return _plugin_labels(results, workspace)


def attack_names(results: pd.DataFrame) -> list[str]:
    """Nazwy ataków wyników poza ``none`` w kolejności rejestru (kaskady na końcu)."""
    return [attack for attack in ordered_attacks(results["attack"].unique()) if attack != NO_ATTACK]


def ordered_attacks(attacks: Iterable[str]) -> list[str]:
    """Nazwy ataków bez powtórzeń: ``none``, potem kolejność rejestru ``attack_mgr``; kaskady i nieznane na końcu, alfabetycznie."""
    names = [NO_ATTACK, *attack_mgr.attack_names()]
    return sorted(set(attacks), key=lambda attack: (names.index(attack), "") if attack in names else (len(names), attack))


def attack_rank(column: pd.Series) -> pd.Series:
    """Ranga nazwy ataku według ``ordered_attacks`` – klucz ``sort_values(key=…)`` kolumny ``attack``."""
    ranks = {attack: rank for rank, attack in enumerate(ordered_attacks(column.unique()))}
    return column.map(ranks)


def row_cascade(row: Mapping[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """Kaskada ataków wiersza ``results.csv`` (kolumny ``attack`` i ``attack_params``); pusta dla ``none``."""
    return _cascade(str(row["attack"]), str(row["attack_params"]))


def plugin_name(key: str, workspace: Path = WORKSPACE_DIR) -> str:
    """Nazwa algorytmu do wyświetlenia (``gui.md`` §4): ``PluginInfo.display_name`` z rejestru ``workspace``;
    wtyczka spoza rejestru – klucz wielkimi literami."""
    return _registry_names(Path(workspace), engine.plugin_registry_signature(workspace)).get(key, key.upper())


def refresh_plugin_names() -> None:
    """Czyści pamięć nazw algorytmów (po wczytaniu, zastąpieniu lub usunięciu wtyczki użytkownika)."""
    _registry_names.cache_clear()


def scenario_title(scenario: Scenario, robustness_metric: str | None = None, workspace: Path = WORKSPACE_DIR) -> str:
    """Tytuł kafelka scenariusza; przebieg parametru ataku nazywa wybraną metrykę odporności (``None`` – BER i NCC jak w PDF)."""
    if scenario.kind != SCENARIO_ATTACK_PARAM or robustness_metric is None:
        return scenario.title
    return _attack_param_title(
        str(scenario.plugin), str(scenario.attack), str(scenario.param), scenario.fixed_params, (robustness_metric,), workspace
    )


@dataclass(frozen=True)
class DegradationNumericSweep:
    """Przebieg jednego parametru liczbowego pojedynczej wtyczki na wykresie degradacji (ciągła skala kolorów)."""

    plugin_name: str
    param_name: str
    min_value: float
    max_value: float
    values_by_params: Mapping[str, float]


def is_geometric_attack(attack: str) -> bool:
    """Czy atak (lub którykolwiek krok kaskady) jest atakiem geometrycznym (``GEOMETRIC_ATTACKS``)."""
    return any(step in GEOMETRIC_ATTACKS for step in str(attack).split(storage_mgr.CASCADE_SEPARATOR))


def degradation_groups(table: pd.DataFrame) -> list[tuple[str, pd.DataFrame]]:
    """Podział tabeli degradacji na niepuste grupy: ataki sygnałowe (z DL) oraz ataki geometryczne."""
    if table.empty:
        return []
    geometric_mask = table["attack"].map(is_geometric_attack)
    groups: list[tuple[str, pd.DataFrame]] = []
    signal = table[~geometric_mask]
    if not signal.empty:
        has_dl = any(_attack_family(str(name)) == attack_mgr.FAMILY_DL for name in signal["attack"].unique())
        groups.append((DEGRADATION_SIGNAL_DL_TITLE if has_dl else DEGRADATION_SIGNAL_TITLE, signal))
    geometric = table[geometric_mask]
    if not geometric.empty:
        groups.append((DEGRADATION_GEOMETRIC_TITLE, geometric))
    return groups


def _single_plugin_numeric_sweep(table: pd.DataFrame, workspace: Path = WORKSPACE_DIR) -> DegradationNumericSweep | None:
    """Przebieg jednego parametru liczbowego dla ramki obejmującej dokładnie jedną wtyczkę."""
    unique_params = list(dict.fromkeys(table["params"]))
    if len(unique_params) < 2:
        return None
    parsed = [(params, json.loads(params)) for params in unique_params]
    keys = list(dict.fromkeys(key for _, mapping in parsed for key in mapping))
    varying = [key for key in keys if len({storage_mgr.canonical_json(mapping.get(key)) for _, mapping in parsed}) > 1]
    if len(varying) != 1 or not all(varying[0] in mapping for _, mapping in parsed):
        return None
    param_name = varying[0]
    raw_values = [mapping[param_name] for _, mapping in parsed]
    if not all(isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(float(value)) for value in raw_values):
        return None
    values_by_params = {params: float(mapping[param_name]) for params, mapping in parsed}
    min_value = min(values_by_params.values())
    max_value = max(values_by_params.values())
    if min_value >= max_value:
        return None
    return DegradationNumericSweep(
        plugin_name=plugin_name(str(table["plugin"].iloc[0]), workspace),
        param_name=param_name,
        min_value=min_value,
        max_value=max_value,
        values_by_params=MappingProxyType(values_by_params),
    )


def degradation_numeric_sweep(table: pd.DataFrame, workspace: Path = WORKSPACE_DIR) -> DegradationNumericSweep | None:
    """Dane ciągłej skali kolorów, gdy tabela degradacji obejmuje 1 wtyczkę i co najmniej 2 wartości jednego parametru liczbowego."""
    if table.empty or table["plugin"].nunique() != 1:
        return None
    return _single_plugin_numeric_sweep(table, workspace)


def plugin_numeric_sweeps(table: pd.DataFrame, workspace: Path = WORKSPACE_DIR) -> dict[str, DegradationNumericSweep]:
    """Przebiegi jednego parametru liczbowego dla każdej wtyczki obecnej w tabeli (także przy wielu wtyczkach).

    Wtyczki o pojedynczym wariancie lub zmiennym parametrze nieliczbowym są pomijane – wykresy
    porównawcze prezentują je jako odniesienia obok wtyczek z przebiegiem parametru.
    """
    if table.empty or "plugin" not in table.columns or "params" not in table.columns:
        return {}
    sweeps: dict[str, DegradationNumericSweep] = {}
    for plugin in plugin_order(table["plugin"], workspace):
        subset = table[table["plugin"] == plugin]
        sweep = _single_plugin_numeric_sweep(subset, workspace)
        if sweep is not None:
            sweeps[plugin] = sweep
    return sweeps


def metric_bounds(metric: str | None) -> tuple[float | None, float | None]:
    """Granice dziedziny metryki dla przycinania krzywej aproksymacji (brak wartości ujemnych dla BER/czasów/PSNR)."""
    if metric is None:
        return None, None
    if metric in metrics.METRIC_DOMAINS:
        low, high = metrics.METRIC_DOMAINS[metric]
        return low, high
    if metric in APPROXIMATION_FLOOR_ZERO_METRICS:
        return 0.0, None
    return None, None


def approximation_curve(
    x_values: Sequence[float] | np.ndarray | pd.Series,
    y_values: Sequence[float] | np.ndarray | pd.Series,
    metric: str | None = None,
    frac: float = APPROXIMATION_FRAC,
    grid_points: int = APPROXIMATION_GRID_POINTS,
) -> tuple[np.ndarray, np.ndarray]:
    """Gładka linia aproksymacji LOESS (lokalna regresja wielomianowa z wagami trój sześciennymi) w zakresie danych.

    Krzywa nie ekstrapoluje poza ``[min(x), max(x)]``, obsługuje powtarzające się wartości ``x`` i przycina
    wynik do dziedziny metryki (``metric_bounds``). Dla mniej niż 3 różnych wartości ``x`` zwraca posortowane
    punkty (lub średnie po powtórzonych ``x``).
    """
    raw_x = np.asarray(x_values, dtype=float)
    raw_y = np.asarray(y_values, dtype=float)
    valid = np.isfinite(raw_x) & np.isfinite(raw_y)
    x = raw_x[valid]
    y = raw_y[valid]
    if len(x) < 2:
        return x, y
    order = np.argsort(x, kind="stable")
    x, y = x[order], y[order]
    if math.isclose(float(x[0]), float(x[-1]), rel_tol=0.0, abs_tol=1e-12):
        return np.array([float(x[0])]), np.array([float(np.mean(y))])
    unique_x = np.unique(x)
    if len(unique_x) == 2:
        means = np.array([float(np.mean(y[x == value])) for value in unique_x])
        return unique_x, means

    n = len(x)
    n_grid = max(32, min(grid_points, n * 4))
    grid = np.linspace(float(x[0]), float(x[-1]), n_grid)
    if len(unique_x) <= 6:
        grouped_y = np.array([float(np.mean(y[x == value])) for value in unique_x], dtype=float)
        smoothed = np.asarray(PchipInterpolator(unique_x, grouped_y)(grid), dtype=float)
    else:
        span = max(frac, min(0.65, 7.0 / n))
        neighbors = min(n, max(7, int(math.ceil(span * n))))
        smoothed = np.empty_like(grid)
        for index, x0 in enumerate(grid):
            distances = np.abs(x - x0)
            bandwidth = float(np.partition(distances, neighbors - 1)[neighbors - 1])
            if bandwidth <= 1e-12:
                smoothed[index] = float(np.mean(y[distances <= 1e-12]))
                continue
            scaled = np.clip(distances / (bandwidth * 1.0001), 0.0, 1.0)
            weights = (1.0 - scaled**3) ** 3
            active = weights > 0.0
            active_unique = len(np.unique(x[active]))
            degree = 2 if active_unique >= 4 else 1
            dx = (x[active] - x0) / bandwidth
            design = np.vstack([dx**power for power in range(degree + 1)]).T
            sqrt_w = np.sqrt(weights[active])
            try:
                coeffs, *_ = np.linalg.lstsq(design * sqrt_w[:, None], y[active] * sqrt_w, rcond=None)
                smoothed[index] = float(coeffs[0])
            except np.linalg.LinAlgError:
                smoothed[index] = float(np.average(y[active], weights=weights[active]))
    low, high = metric_bounds(metric)
    if low is not None:
        smoothed = np.maximum(smoothed, low)
    if high is not None:
        smoothed = np.minimum(smoothed, high)
    return grid, smoothed


def rgba_color(hex_color: str, alpha: float) -> str:
    """Konwersja koloru ``#rrggbb`` na zapis ``rgba(r, g, b, alpha)`` dla półprzezroczystych pasm niepewności."""
    cleaned = hex_color.lstrip("#")
    if len(cleaned) != 6:
        return hex_color
    red, green, blue = (int(cleaned[offset : offset + 2], 16) for offset in (0, 2, 4))
    return f"rgba({red}, {green}, {blue}, {alpha:.3f})"


def representative_series(
    table: pd.DataFrame,
    label_column: str = PLUGIN_LABEL_COLUMN,
    max_items: int = MAX_MARK_SERIES_PAGE,
    workspace: Path = WORKSPACE_DIR,
) -> list[str]:
    """Próbka przekrojowa wariantów dla dużej sesji: wszystkie wtyczki pojedyncze + równomierne punkty przebiegów.

    Gwarantuje obecność wtyczek odniesienia oraz krańców i środka każdego przebiegu bez przekraczania ``max_items``
    (chyba że samych wtyczek jest więcej niż ``max_items``, wtedy po 1 wariancie na wtyczkę).
    """
    all_labels = list(dict.fromkeys(table[label_column]))
    if len(all_labels) <= max_items:
        return all_labels
    by_plugin: list[tuple[str, list[str]]] = []
    for plugin in plugin_order(table["plugin"], workspace):
        labels = list(dict.fromkeys(table.loc[table["plugin"] == plugin, label_column]))
        if labels:
            by_plugin.append((plugin, labels))
    fixed_count = sum(1 for _, labels in by_plugin if len(labels) == 1)
    swept = [(plugin, labels) for plugin, labels in by_plugin if len(labels) > 1]
    remaining = max(len(swept), max_items - fixed_count)
    selected: list[str] = []
    swept_used = 0
    for plugin, labels in by_plugin:
        if len(labels) == 1:
            selected.append(labels[0])
            continue
        swept_left = len(swept) - swept_used
        quota = max(2, round(remaining / max(1, swept_left))) if remaining >= 2 else 1
        quota = min(quota, len(labels))
        indices = sorted({int(round(pos)) for pos in np.linspace(0, len(labels) - 1, quota)})
        selected.extend(labels[index] for index in indices)
        remaining = max(0, remaining - len(indices))
        swept_used += 1
    return selected


def degradation_sweep_note(sweep: DegradationNumericSweep) -> str:
    """Podpis ciągłej skali kolorów dla przebiegu jednego parametru wtyczki na wykresie degradacji (GUI i PDF)."""
    return (
        f"Skala kolorów: {sweep.plugin_name} ({sweep.param_name} od {sweep.min_value:g} do {sweep.max_value:g}); "
        "linia łączy punkty jednego wariantu ataku w kolejności parametru."
    )


def variant_color(base_hex: str, variant: int, total: int) -> str:
    """Odcień koloru bazowego dla wariantu (``0..total-1``); przy pojedynczym wariancie zwraca ``base_hex`` bez zmian."""
    if total <= 1:
        return base_hex
    red = int(base_hex[1:3], 16) / 255.0
    green = int(base_hex[3:5], 16) / 255.0
    blue = int(base_hex[5:7], 16) / 255.0
    hue, lightness, saturation = colorsys.rgb_to_hls(red, green, blue)
    low = max(0.30, lightness - 0.16)
    high = min(0.76, lightness + 0.16)
    shifted = low + (high - low) * (variant / (total - 1))
    out_r, out_g, out_b = colorsys.hls_to_rgb(hue, shifted, saturation)
    return f"#{round(out_r * 255):02x}{round(out_g * 255):02x}{round(out_b * 255):02x}"


def geometric_note(attacks: Iterable[str]) -> str:
    """Zastrzeżenie wykresu odporności a degradacji obrazu po ataku; pusty napis, gdy wśród ataków nie ma geometrycznych.

    Ataki geometryczne (``GEOMETRIC_ATTACKS``, także jako krok kaskady) przesuwają treść obrazu, więc ich PSNR
    po ataku nie jest porównywalny z PSNR po ataku sygnałowym (``03_TOOLS_AND_ENV.md`` §3.1).
    """
    steps = {step for attack in attacks for step in str(attack).split(storage_mgr.CASCADE_SEPARATOR)}
    present = [attack for attack in GEOMETRIC_ATTACKS if attack in steps]
    if not present:
        return ""
    return (
        f"Zastrzeżenie: PSNR po ataku geometrycznym ({', '.join(present)}) porównuje piksele w tych samych współrzędnych, "
        "więc obejmuje także przesunięcie treści (utratę synchronizacji), a nie tylko degradację widoczną dla oka. "
        "Porównuj punkty w obrębie jednego rodzaju ataku, nie między atakami geometrycznymi i sygnałowymi."
    )


def whiskers(table: pd.DataFrame, metric: str) -> tuple[pd.Series, pd.Series]:
    """Długości wąsów min–max metryki tabeli scenariusza: (średnia − min, max − średnia); brak wartości → 0."""
    return _whisker_lengths(table, metric, MIN_SUFFIX, MAX_SUFFIX)


def confidence_whiskers(table: pd.DataFrame, metric: str) -> tuple[pd.Series, pd.Series]:
    """Długości wąsów 95% CI (wykres kompromisu): (średnia − dolna granica, górna granica − średnia); brak CI → 0."""
    return _whisker_lengths(table, metric, CI_LOW_SUFFIX, CI_HIGH_SUFFIX)


def metric_of_column(column: str) -> str:
    """Metryka kolumny tabeli scenariusza (``ber_ci_low`` → ``ber``, ``ber_attack_std`` → ``ber``, ``dl_ber_mean`` → ``ber``);
    inna kolumna – bez zmian (poza przedrostkiem rodziny DL)."""
    unprefixed = column.removeprefix(DL_COLUMN_PREFIX)
    for suffix in (*ATTACK_SPREAD_SUFFIXES, *STATISTIC_SUFFIXES):
        if unprefixed.endswith(suffix):
            return unprefixed.removesuffix(suffix)
    return unprefixed


def tradeoff_families(table: pd.DataFrame) -> pd.DataFrame:
    """Tabela kompromisu w postaci długiej: wiersz na wariant wtyczki × rodzinę ataków z co najmniej jedną kategorią.

    Kolumny agregatu rodziny DL (``dl_…``) przyjmują nazwy kolumn rodziny klasycznej, więc wykres i dymek
    czytają jedną parę kolumn ``<metryka>_mean``, ``n_attacks``; pozostałe kolumny (PSNR osadzenia, etykiety)
    są wspólne. ``family`` – rodzina (``attack_mgr.FAMILY_*``), ``family_label`` – jej opis. Rodziny
    w kolejności ``FAMILIES``.
    """
    robustness_metric = SCENARIO_METRICS[SCENARIO_TRADEOFF][1]
    columns = _family_columns(robustness_metric)
    family_columns = {family: _prefixed(columns, family) for family in FAMILIES}
    parts = []
    for family in FAMILIES:
        others = [column for other in FAMILIES if other != family for column in family_columns[other] if column in table.columns]
        part = table.drop(columns=others).rename(columns=dict(zip(family_columns[family], columns, strict=True)))
        parts.append(
            part[pd.to_numeric(part[ATTACK_COUNT_COLUMN]) > 0].assign(
                **{FAMILY_COLUMN: family, FAMILY_LABEL_COLUMN: FAMILY_LABELS[family]}
            )
        )
    return pd.concat(parts, ignore_index=True)[list(parts[0].columns)]


def family_series_label(name: str, family: str) -> str:
    """Etykieta serii algorytmu w rodzinie ataków (wykres kompromisu): „LSB · ataki klasyczne”, „LSB · ataki DL”."""
    return f"{name} · {FAMILY_LABELS[family]}"


def family_category_chips(families: pd.DataFrame) -> list[str]:
    """Chipy liczby kategorii ataków każdej rodziny obecnej w ``tradeoff_families``: „kategorie (ataki DL) = 2”."""
    return [
        f"kategorie ({FAMILY_LABELS[family]}) = {format_count_range(rows[ATTACK_COUNT_COLUMN])}"
        for family, rows in families.groupby(FAMILY_COLUMN, sort=False)
    ]


def format_count_range(counts: pd.Series) -> str:
    """Liczebność chipu: jedna wartość albo zakres „min–max”."""
    low, high = int(counts.min()), int(counts.max())
    return f"{low}" if low == high else f"{low}–{high}"


def enlarge_logo(logo: np.ndarray, size: int) -> np.ndarray:
    """Logo binarne powiększone całkowitą krotnością (``np.repeat``) do około ``size`` px, bez interpolacji (``gui.md`` §6)."""
    factor = max(1, size // logo.shape[0])
    return np.repeat(np.repeat(logo, factor, axis=0), factor, axis=1)


def reference_logo(manifest: Mapping[str, Any], image_name: str) -> np.ndarray:
    """Znak wzorcowy obrazu sesji w rozmiarze profilu: logo po binaryzacji albo bity trybu ``random`` jako obraz.

    Raises:
        OSError: Brak pliku logo z manifestu.
        ValueError: Uszkodzone logo albo nieznany profil lub tryb ładunku.
    """
    profile = payload_mgr.get_profile(str(manifest["profile"]))
    bits = engine.PayloadSpec(**manifest["payload"]).bits(image_name, profile)
    return payload_mgr.bits_to_logo(bits, profile)


def has_values(table: pd.DataFrame, column: str) -> bool:
    """Czy kolumna tabeli ma choć jedną wartość skończoną (np. ``attack_psnr_mean`` starszej sesji – nie)."""
    if column not in table.columns:
        return False
    return bool(np.isfinite(pd.to_numeric(table[column], errors="coerce").to_numpy(dtype=float)).any())


def recovered_mark_path(session: Path, row: Mapping[str, Any]) -> Path:
    """Odzyskane logo ``3_extracted/`` sesji ``session`` dla wiersza ``results.csv`` (albo tabeli znaków)."""
    embedded = storage_mgr.embedded_stem(row["image"], row["plugin"], json.loads(row["params"]))
    stem = storage_mgr.attacked_stem(embedded, row_cascade(row))
    return Path(session) / storage_mgr.EXTRACTED_STAGE / f"{stem}{storage_mgr.IMAGE_SUFFIX}"


@dataclass(frozen=True)
class SessionComparison:
    """Zestawienie dwóch sesji (zakładka Analiza, ``report --compare``; ``02_ARCHITECTURE.md`` §3).

    ``overview`` – wiersz na wariant wtyczki (``COMPARISON_KEY_COLUMNS``): ``capacity_bits``, ``bpp``,
    ``psnr_mean`` osadzenia i ``ber_mean`` po atakach równo ważony po kategoriach (jak wykres kompromisu),
    z granicami 95% CI PSNR i BER oraz ``n``; ``attacks`` – wiersz na wariant wtyczki × wariant ataku
    (z ``none``): ``ber_mean``, ``ncc_mean`` i ``n``. Kolumna ``<miara>_1`` należy do sesji 1, ``_2`` –
    do sesji 2, ``_delta`` = sesja 2 − sesja 1; wariant obecny tylko w jednej sesji ma ``NaN`` po drugiej stronie.
    """

    overview: pd.DataFrame
    attacks: pd.DataFrame


def compare_sessions(first: pd.DataFrame, second: pd.DataFrame, workspace: Path = WORKSPACE_DIR) -> SessionComparison:
    """Zestawienie wyników dwóch sesji o tym samym zbiorze obrazów, np. Profil A vs Profil B.

    Args:
        first: Wiersze ``results.csv`` sesji 1.
        second: Wiersze ``results.csv`` sesji 2.
        workspace: Katalog roboczy rejestru wtyczek (kolejność wierszy i nazwy algorytmów).

    Raises:
        ValueError: Pusta sesja albo różne zbiory obrazów (zestawienie porównuje te same nośniki).
    """
    if first.empty or second.empty:
        raise ValueError("Zestawienie wymaga wyników (results.csv) w obu sesjach.")
    first_images, second_images = set(first[IMAGE_COLUMN]), set(second[IMAGE_COLUMN])
    if first_images != second_images:
        raise ValueError(
            "Sesje mają różne zbiory obrazów – zestawienie porównuje te same nośniki: "
            f"tylko w sesji 1: {sorted(first_images - second_images) or MISSING_VALUE}; "
            f"tylko w sesji 2: {sorted(second_images - first_images) or MISSING_VALUE}."
        )
    labels = _plugin_labels(pd.concat([first, second], ignore_index=True), workspace)
    overview = _paired(
        _comparison_overview(first), _comparison_overview(second), COMPARISON_KEY_COLUMNS, COMPARISON_OVERVIEW_METRICS
    )
    attack_keys = (*COMPARISON_KEY_COLUMNS, "attack", "attack_params")
    attacks = _paired(_comparison_attacks(first), _comparison_attacks(second), attack_keys, COMPARISON_ATTACK_METRICS)
    overview[PLUGIN_LABEL_COLUMN] = [labels[key] for key in zip(overview["plugin"], overview["params"])]
    attacks[PLUGIN_LABEL_COLUMN] = [labels[key] for key in zip(attacks["plugin"], attacks["params"])]
    attacks[ATTACK_LABEL_COLUMN] = [attack_label(attack, params) for attack, params in zip(attacks["attack"], attacks["attack_params"])]
    return SessionComparison(_sorted(overview, COMPARISON_KEY_COLUMNS, workspace), _sorted(attacks, attack_keys, workspace))


def format_comparison(table: pd.DataFrame, measures: Sequence[str], line_separator: str = CELL_LINE_SEPARATOR) -> pd.DataFrame:
    """Tabela zestawienia jako tekst (CLI i GUI): kolumny kluczy, ``n`` i miary w postaci „sesja 1 → sesja 2” + „Δ …”.

    Miara rodziny ataków DL (przedrostek ``dl_``) bez wartości w obu sesjach jest pomijana, więc zestawienie
    sesji bez ataków DL ma te same kolumny co przed wprowadzeniem rodziny DL.

    Args:
        table: ``SessionComparison.overview`` albo ``SessionComparison.attacks``.
        measures: Miary tabeli (``COMPARISON_OVERVIEW_METRICS`` albo ``COMPARISON_ATTACK_METRICS``).
        line_separator: Separator linii komórki: nowa linia w CLI, spacja w GUI.
    """
    keys = [column for column in (*COMPARISON_KEY_COLUMNS, "attack", "attack_params") if column in table.columns]
    text = table[keys].astype(str)
    text[SUMMARY_COUNT_COLUMN] = [
        f"{_format_count(first)} → {_format_count(second)}"
        for first, second in zip(table[f"{SUMMARY_COUNT_COLUMN}{FIRST_SUFFIX}"], table[f"{SUMMARY_COUNT_COLUMN}{SECOND_SUFFIX}"])
    ]
    for measure in measures:
        if measure.startswith(DL_COLUMN_PREFIX) and not any(
            has_values(table, f"{measure}{suffix}") for suffix in (FIRST_SUFFIX, SECOND_SUFFIX)
        ):
            continue
        decimals = COMPARISON_DECIMALS[measure]
        cells = zip(table[f"{measure}{FIRST_SUFFIX}"], table[f"{measure}{SECOND_SUFFIX}"], table[f"{measure}{DELTA_SUFFIX}"])
        text[measure] = [
            _with_second_line(
                f"{format_number(first, decimals)} → {format_number(second, decimals)}",
                "" if pd.isna(delta) else f"Δ {_format_signed(delta, decimals)}",
                line_separator,
            )
            for first, second, delta in cells
        ]
    return text.reset_index(drop=True)


def fpr_tables(fpr_results: pd.DataFrame, results: pd.DataFrame | None = None, workspace: Path = WORKSPACE_DIR) -> FprTables:
    """Wartości kafelka planu FPR z ``fpr_results.csv`` i opcjonalnie ``results.csv`` tej samej sesji.

    Args:
        fpr_results: Wiersze ``fpr_results.csv`` (obrazy nieznakowane).
        results: Wiersze ``results.csv`` (obrazy ze znakiem) – zestawienie ``TPR@FPR``; ``None`` albo
            pusta ramka – tabela ``tpr`` pusta.
        workspace: Katalog roboczy rejestru wtyczek (kolejność wierszy i nazwy algorytmów).
    """
    labels = _plugin_labels(fpr_results, workspace) if not fpr_results.empty else {}
    rows = _sorted(fpr_results, ("plugin", "params", IMAGE_COLUMN), workspace) if not fpr_results.empty else fpr_results
    rows = rows.assign(**{PLUGIN_LABEL_COLUMN: [labels[key] for key in zip(rows["plugin"], rows["params"])]})
    summary = metrics.summarize_fpr(fpr_results)
    if not summary.empty:
        summary = _sorted(summary, ("plugin", "params"), workspace)
    summary = summary.assign(**{PLUGIN_LABEL_COLUMN: [labels[key] for key in zip(summary["plugin"], summary["params"])]})
    tpr = pd.DataFrame(columns=[*metrics.TPR_SUMMARY_COLUMNS, PLUGIN_LABEL_COLUMN, ATTACK_LABEL_COLUMN])
    if results is not None and not results.empty and not fpr_results.empty:
        paired = metrics.summarize_tpr_at_fpr(results, fpr_results)
        if not paired.empty:
            tpr = _sorted(_with_labels(paired, results, workspace), ("plugin", "params", "attack", "attack_params"), workspace)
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


def export_pdf(session: str | Path, workspace: Path = WORKSPACE_DIR) -> bytes:
    """Raport PDF sesji (dowolny slot) jako bajty; sesja pozostaje bez zmian.

    Strony ``report_pages``; ``workspace`` – katalog roboczy, którego rejestr wtyczek ustala
    kolejność, kolory i nazwy algorytmów (wtyczki użytkownika z ``workspace/plugins/``).

    Raises:
        FileNotFoundError: Sesja nie ma ``manifest.json``.
    """
    session_dir = Path(session)
    buffer = io.BytesIO()
    with matplotlib.rc_context(dict(PDF_RC_PARAMS)):
        pages = report_pages(session_dir, workspace)
        with PdfPages(buffer, metadata={"Title": f"Raport sesji {session_dir.name}", "Creator": "WATERapp"}) as pdf:
            for page in pages:
                pdf.savefig(page)
    return buffer.getvalue()


def report_pages(session: str | Path, workspace: Path = WORKSPACE_DIR) -> list[Figure]:
    """Strony A4 raportu PDF sesji jako figury ``matplotlib`` ze stopką numeru strony, bez zapisu.

    Kolejno: metadane i środowisko (pełne listy obrazów, algorytmów i ataków, dzielone na strony),
    progi ``passed``, obrazy etapów pierwszego obrazu (gałęzie wtyczek z ``manifest.json``, do
    ``MAX_STAGE_BRANCHES``), raport zbiorczy, wykres każdego scenariusza oraz – gdy sesja zawiera
    ``fpr_results.csv`` – sekcja planu FPR (wykresy, tabela FPR i ``TPR@FPR``).

    Raises:
        FileNotFoundError: Sesja nie ma ``manifest.json``.
    """
    session_dir = Path(session)
    manifest = storage_mgr.read_manifest(session_dir)
    results = _read_optional_results(session_dir)
    fpr_results = _read_optional_fpr_results(session_dir)
    with matplotlib.rc_context(dict(PDF_RC_PARAMS)):
        pages = [
            *_metadata_pages(session_dir, manifest, workspace),
            *_thresholds_pages(),
            *_stage_pages(session_dir, manifest, workspace),
            *_summary_pages(results, workspace),
            *(
                page
                for scenario in detect_scenarios(results, workspace)
                for page in _scenario_pages(results, scenario, session_dir, manifest, workspace)
            ),
            *_fpr_pages(fpr_results, results, workspace),
        ]
        _add_footers(pages, session_dir.name)
    return pages


def format_summary(summary: pd.DataFrame, line_separator: str = CELL_LINE_SEPARATOR) -> pd.DataFrame:
    """Raport zbiorczy jako tekst (CLI, PDF i GUI): kolumny grupujące, ``n`` i komórka metryki.

    Komórka metryki to „średnia ± odchylenie”, a po ``line_separator`` (nowa linia w CLI i PDF,
    spacja w GUI) 95% CI „[dolna; górna]”; bez przedziału (``n = 1``, metryka pusta) – sama pierwsza linia.
    """
    text = summary[list(SUMMARY_GROUP_COLUMNS)].astype(str)
    text[SUMMARY_COUNT_COLUMN] = summary[SUMMARY_COUNT_COLUMN].astype(str)
    for metric in SUMMARY_VALUE_COLUMNS:
        cells = zip(
            summary[f"{metric}{MEAN_SUFFIX}"],
            summary[f"{metric}{STD_SUFFIX}"],
            summary[f"{metric}{CI_LOW_SUFFIX}"],
            summary[f"{metric}{CI_HIGH_SUFFIX}"],
        )
        text[metric] = [
            _with_second_line(format_mean_std(metric, mean, std), format_confidence_interval(metric, low, high), line_separator)
            for mean, std, low, high in cells
        ]
    return text.reset_index(drop=True)


def with_plugin_names(table: pd.DataFrame, workspace: Path = WORKSPACE_DIR) -> pd.DataFrame:
    """Kopia tabeli do wyświetlenia z nazwą algorytmu (``plugin_name``) w kolumnie ``plugin`` – PDF i GUI.

    CLI pokazuje klucze, bo klucz to składnia opcji ``--plugin`` (``gui.md`` §4).
    """
    return table.assign(plugin=[plugin_name(str(key), workspace) for key in table["plugin"]])


def format_mean_std(metric: str, mean: Any, std: Any) -> str:
    """Komórka „średnia ± odchylenie” z liczbą miejsc po przecinku z ``METRIC_DECIMALS``."""
    decimals = METRIC_DECIMALS[metric]
    return f"{format_number(mean, decimals)} ± {format_number(std, decimals)}"


def format_confidence_interval(metric: str, low: Any, high: Any) -> str:
    """95% CI „[dolna; górna]” z liczbą miejsc z ``METRIC_DECIMALS``; brak przedziału (``NaN``) – pusty napis."""
    if pd.isna(low) or pd.isna(high):
        return ""
    decimals = METRIC_DECIMALS[metric]
    return f"[{format_number(low, decimals)}; {format_number(high, decimals)}]"


def format_metric(metric: str, value: Any) -> str:
    """Wartość metryki z liczbą miejsc po przecinku z ``METRIC_DECIMALS`` (CLI, PDF i GUI)."""
    return format_number(value, METRIC_DECIMALS[metric])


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
    return " + ".join(f"{name}({_format_params(params)})" for name, params in _cascade(attack, attack_params))


def plugin_order(plugins: Iterable[str], workspace: Path = WORKSPACE_DIR) -> list[str]:
    """Klucze wtyczek w kolejności rejestru ``workspace`` (bazowe, potem użytkownika); nieznane na końcu, alfabetycznie."""
    registry = engine.plugin_keys(workspace)
    return sorted(set(plugins), key=lambda key: (registry.index(key), "") if key in registry else (len(registry), key))


def plugin_color(plugin: str, workspace: Path = WORKSPACE_DIR) -> str:
    """Stały kolor wtyczki we wszystkich wykresach: ``PLUGIN_PALETTE`` według pozycji w rejestrze ``workspace``.

    Wtyczka spoza rejestru (np. usunięta po analizie) dostaje kolor z sumy kodów znaków klucza – ten sam
    przy każdym wywołaniu dla tego samego rejestru.
    """
    registry = engine.plugin_keys(workspace)
    index = registry.index(plugin) if plugin in registry else len(registry) + sum(map(ord, plugin))
    return PLUGIN_PALETTE[index % len(PLUGIN_PALETTE)]


def _attack_param_scenarios(results: pd.DataFrame, attacked: Sequence[str], workspace: Path) -> list[Scenario]:
    scenarios: list[Scenario] = []
    for attack in attacked:
        if attack not in attack_mgr.ATTACKS:
            continue
        rows = results[results["attack"] == attack]
        step_params = rows["attack_params"].map(_single_step_params)
        for param in attack_mgr.ATTACKS[attack].defaults:
            for plugin in plugin_order(rows["plugin"], workspace):
                for fixed in _sweep_groups(step_params[rows["plugin"] == plugin], param):
                    title = _attack_param_title(plugin, attack, param, fixed, tuple(ROBUSTNESS_METRIC_NAMES), workspace)
                    scenarios.append(Scenario(SCENARIO_ATTACK_PARAM, title, plugin, attack, param, fixed))
    return scenarios


def _plugin_param_scenarios(results: pd.DataFrame, workspace: Path) -> list[Scenario]:
    scenarios: list[Scenario] = []
    for plugin in plugin_order(results["plugin"], workspace):
        variants = results.loc[results["plugin"] == plugin, "params"].drop_duplicates().map(json.loads)
        param_names = list(dict.fromkeys(name for params in variants for name in params))
        for param in param_names:
            for fixed in _sweep_groups(variants, param):
                title = f"PSNR, SSIM, BER i NCC w funkcji {param} – {plugin_name(plugin, workspace)}{_fixed_suffix(fixed)}"
                scenarios.append(Scenario(SCENARIO_PLUGIN_PARAM, title, plugin, None, param, fixed))
    return scenarios


def _attack_param_title(
    plugin: str, attack: str, param: str, fixed: str, robustness_metrics: Sequence[str], workspace: Path
) -> str:
    """Tytuł przebiegu parametru ataku (``gui.md`` §8): metryki odporności, PSNR po ataku i nazwa algorytmu."""
    names = [ROBUSTNESS_METRIC_NAMES[metric] for metric in robustness_metrics]
    return f"{', '.join(names)} i PSNR po ataku w funkcji {attack}.{param} – {plugin_name(plugin, workspace)}{_fixed_suffix(fixed)}"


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


def _cascade(attack: str, attack_params: str) -> list[tuple[str, dict[str, Any]]]:
    if attack == NO_ATTACK:
        return []
    return list(zip(attack.split(storage_mgr.CASCADE_SEPARATOR), json.loads(attack_params), strict=True))


def _baseline_table(results: pd.DataFrame, scenario: Scenario, workspace: Path) -> pd.DataFrame:
    return _summary_table(results, results["attack"] == NO_ATTACK, scenario, workspace)


def _robustness_table(results: pd.DataFrame, scenario: Scenario, workspace: Path) -> pd.DataFrame:
    return _summary_table(results, results["attack"] == scenario.attack, scenario, workspace)


def _degradation_table(results: pd.DataFrame, scenario: Scenario, workspace: Path) -> pd.DataFrame:
    return _summary_table(results, results["attack"] != NO_ATTACK, scenario, workspace)


def _tradeoff_table(results: pd.DataFrame, scenario: Scenario, workspace: Path) -> pd.DataFrame:
    """PSNR osadzenia (wiersze ``none``) i BER po atakach równo ważony po kategoriach ataków w obrębie rodziny.

    Jeden wiersz na wariant wtyczki (``SERIES_COLUMNS``) z wierszami ``none`` i wierszami co najmniej jednej
    rodziny ataków. Kolumny PSNR to statystyki po obrazach wierszy ``none``, kolumny BER –
    ``_family_robustness``: bez przedrostka – ataki klasyczne, ``dl_`` – ataki DL; ``n`` to liczba obrazów,
    ``n_attacks`` – liczba kategorii ataków rodziny (0 – rodzina nieobecna, statystyki ``NaN``).
    """
    quality_metric, robustness_metric = scenario.metrics
    columns = [
        *SERIES_COLUMNS,
        PLUGIN_LABEL_COLUMN,
        *_metric_columns((quality_metric,)),
        *(column for family in FAMILIES for column in _prefixed(_family_columns(robustness_metric), family)),
    ]
    baseline = results[results["attack"] == NO_ATTACK]
    attacked = results[results["attack"] != NO_ATTACK]
    if baseline.empty or attacked.empty:
        return pd.DataFrame(columns=columns)
    quality = metrics.summarize_results(baseline, SCENARIO_STATISTICS)[[*SERIES_COLUMNS, *_metric_columns((quality_metric,))]]
    table = quality.merge(_family_robustness(attacked, robustness_metric), on=list(SERIES_COLUMNS), how="inner")
    if table.empty:
        return pd.DataFrame(columns=columns)
    labels = _plugin_labels(results, workspace)
    table[PLUGIN_LABEL_COLUMN] = [labels[(plugin, params)] for plugin, params in zip(table["plugin"], table["params"])]
    return _sorted(table, ("plugin", "params"), workspace)[columns]


def _family_robustness(attacked: pd.DataFrame, metric: str) -> pd.DataFrame:
    """``_equal_weight_robustness`` osobno w każdej rodzinie ataków (``attack_mgr.attack_family``; etap 10.2).

    Wiersz na wariant wtyczki z wierszami co najmniej jednej rodziny. Kolumny ataków klasycznych mają nazwy
    bez przedrostka (definicja sprzed rodziny DL, wynik równy sesji bez wierszy DL), kolumny ataków DL –
    przedrostek ``dl_``. Rodzina bez wierszy wariantu ma statystyki ``NaN`` i liczebności 0. Uzasadnienie
    rozdzielenia: WAVES (An i in., 2024) raportuje rodziny ataków oddzielnie, a jedna średnia z silnymi
    atakami DL zmieniałaby ranking metod zależnie od składu sesji. Nazwa spoza rejestru ataków (sesja
    z innym zestawem ataków) nie należy do żadnej rodziny: zostaje w scenariuszach pojedynczych ataków,
    ale nie wchodzi do agregatów rodzin.
    """
    families = attacked["attack"].map(_attack_family)
    columns = _family_columns(metric)
    keys = list(SERIES_COLUMNS)
    table = pd.DataFrame(columns=keys)
    for family in FAMILIES:
        rows = attacked[families == family]
        if rows.empty:
            continue
        part = _equal_weight_robustness(rows, metric).rename(columns=dict(zip(columns, _prefixed(columns, family), strict=True)))
        table = part if table.empty else table.merge(part, on=keys, how="outer")
    table = table.reindex(columns=[*keys, *(column for family in FAMILIES for column in _prefixed(columns, family))])
    counts = [column for family in FAMILIES for column in _prefixed([SUMMARY_COUNT_COLUMN, ATTACK_COUNT_COLUMN], family)]
    table[counts] = table[counts].fillna(0).astype(int)
    return table


def _attack_family(attack: str) -> str | None:
    try:
        return attack_mgr.attack_family(attack)
    except KeyError:
        return None


def _family_columns(metric: str) -> list[str]:
    """Kolumny agregatu rodziny ataków (``_equal_weight_robustness``) w nazwach rodziny klasycznej."""
    return [*_metric_columns((metric,)), *_attack_spread_columns(metric), SUMMARY_COUNT_COLUMN, ATTACK_COUNT_COLUMN]


def _prefixed(columns: Sequence[str], family: str) -> list[str]:
    return [f"{FAMILY_COLUMN_PREFIXES[family]}{column}" for column in columns]


def _equal_weight_robustness(attacked: pd.DataFrame, metric: str) -> pd.DataFrame:
    """Metryka odporności wariantu wtyczki z równym ważeniem kategorii ataków (``02_ARCHITECTURE.md`` §3).

    Kategoria to nazwa ataku (kaskada – jedna nazwa z ``+``), więc 10 wariantów ``jpeg.quality``
    waży tyle co jeden wariant ``median``. ``<metryka>_mean`` – średnia po kategoriach średnich
    kategorii ``m_c`` (po obrazach i wariantach ataku). Dyspersja międzyobrazowa (``_std``, 95% CI,
    ``_min``, ``_max``, ``n``) dotyczy wyniku obrazu ``B_i`` – średniej po kategoriach średnich obrazu
    w obrębie kategorii; przy komplecie wariantów dla każdego obrazu średnia ``B_i`` równa się
    ``<metryka>_mean``. Dyspersja międzyatakowa (``_attack_std``, ``_attack_min``, ``_attack_max``,
    ``n_attacks``) dotyczy średnich kategorii ``m_c``.
    """
    series = list(SERIES_COLUMNS)
    image_categories = attacked.groupby([*series, IMAGE_COLUMN, "attack"], sort=False, dropna=False)[metric].mean()
    image_scores = image_categories.groupby(level=[*series, IMAGE_COLUMN], sort=False, dropna=False).mean()
    category_means = attacked.groupby([*series, "attack"], sort=False, dropna=False)[metric].mean()
    over_images = image_scores.groupby(level=series, sort=False, dropna=False).agg(["std", "min", "max", "count"])
    over_attacks = category_means.groupby(level=series, sort=False, dropna=False).agg(["mean", "std", "min", "max", "count"])
    over_images = over_images.reindex(over_attacks.index)
    low, high = metrics.confidence_bounds(
        over_attacks["mean"], over_images["std"], over_images["count"], metrics.METRIC_DOMAINS[metric]
    )
    table = pd.DataFrame(
        {
            f"{metric}{MEAN_SUFFIX}": over_attacks["mean"],
            f"{metric}{STD_SUFFIX}": over_images["std"],
            f"{metric}{CI_LOW_SUFFIX}": low,
            f"{metric}{CI_HIGH_SUFFIX}": high,
            f"{metric}{MIN_SUFFIX}": over_images["min"],
            f"{metric}{MAX_SUFFIX}": over_images["max"],
            f"{metric}{ATTACK_STD_SUFFIX}": over_attacks["std"],
            f"{metric}{ATTACK_MIN_SUFFIX}": over_attacks["min"],
            f"{metric}{ATTACK_MAX_SUFFIX}": over_attacks["max"],
            SUMMARY_COUNT_COLUMN: over_images["count"].astype(int),
            ATTACK_COUNT_COLUMN: over_attacks["count"].astype(int),
        },
        index=over_attacks.index,
    )
    return table.reset_index()


def _attack_spread_columns(metric: str) -> list[str]:
    return [f"{metric}{suffix}" for suffix in ATTACK_SPREAD_SUFFIXES]


def _attack_param_table(results: pd.DataFrame, scenario: Scenario, workspace: Path) -> pd.DataFrame:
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
        workspace,
        value_of=lambda row: _single_step_params(row["attack_params"])[scenario.param],
        sort_order=("plugin", "params", VALUE_COLUMN),
    )


def _plugin_param_table(results: pd.DataFrame, scenario: Scenario, workspace: Path) -> pd.DataFrame:
    plugin_params = results["params"].map(json.loads)
    mask = (results["plugin"] == scenario.plugin) & plugin_params.map(lambda params: _in_sweep(params, scenario))
    return _summary_table(
        results,
        mask,
        scenario,
        workspace,
        value_of=lambda row: json.loads(row["params"])[scenario.param],
        sort_order=("plugin", VALUE_COLUMN, "attack", "attack_params"),
    )


def _ber_matrix_table(results: pd.DataFrame, scenario: Scenario, workspace: Path) -> pd.DataFrame:
    """Średni BER każdej pary wariant wtyczki × wariant ataku (z ``none``) i udział ``passed = tak``."""
    table = _summary_table(results, pd.Series(True, index=results.index), scenario, workspace)
    columns = [*table.columns.drop(SUMMARY_COUNT_COLUMN), PASSED_SHARE_COLUMN, SUMMARY_COUNT_COLUMN]
    if table.empty:
        return pd.DataFrame(columns=columns)
    passed = results.assign(passed=results["passed"].map(storage_mgr.as_bool))
    shares = passed.groupby(list(SUMMARY_GROUP_COLUMNS), sort=False, dropna=False)["passed"].mean().rename(PASSED_SHARE_COLUMN)
    return table.merge(shares.reset_index(), on=list(SUMMARY_GROUP_COLUMNS), how="left")[columns]


def _marks_table(results: pd.DataFrame, scenario: Scenario, workspace: Path) -> pd.DataFrame:
    columns = [IMAGE_COLUMN, *SUMMARY_GROUP_COLUMNS, PLUGIN_LABEL_COLUMN, ATTACK_LABEL_COLUMN, *scenario.metrics]
    if results.empty:
        return pd.DataFrame(columns=columns)
    table = _with_labels(results, results, workspace)
    return _sorted(table, (IMAGE_COLUMN, "plugin", "params", "attack", "attack_params"), workspace)[columns]


def _summary_table(
    results: pd.DataFrame,
    mask: pd.Series,
    scenario: Scenario,
    workspace: Path,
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
    table = _with_labels(metrics.summarize_results(rows, SCENARIO_STATISTICS), results, workspace)
    if value_of is not None:
        table[VALUE_COLUMN] = table.apply(value_of, axis=1)
    return _sorted(table, sort_order, workspace)[columns]


def _metric_columns(metric_names: Sequence[str]) -> list[str]:
    return [f"{metric}{suffix}" for metric in metric_names for suffix in STATISTIC_SUFFIXES]


def _with_labels(table: pd.DataFrame, results: pd.DataFrame, workspace: Path) -> pd.DataFrame:
    plugin_labels = _plugin_labels(results, workspace)
    labelled = table.copy()
    labelled[PLUGIN_LABEL_COLUMN] = [plugin_labels[(plugin, params)] for plugin, params in zip(table["plugin"], table["params"])]
    labelled[ATTACK_LABEL_COLUMN] = [attack_label(attack, params) for attack, params in zip(table["attack"], table["attack_params"])]
    return labelled


def _plugin_labels(results: pd.DataFrame, workspace: Path) -> dict[tuple[str, str], str]:
    labels: dict[tuple[str, str], str] = {}
    for plugin, params_column in results.groupby("plugin")["params"]:
        name = plugin_name(str(plugin), workspace)
        variants = {params: json.loads(params) for params in params_column.unique()}
        param_names = list(dict.fromkeys(param for parsed in variants.values() for param in parsed))
        varying = [
            param for param in param_names if len({storage_mgr.canonical_json(parsed.get(param)) for parsed in variants.values()}) > 1
        ]
        for params, parsed in variants.items():
            labels[(plugin, params)] = f"{name} ({_format_params({param: parsed.get(param) for param in varying})})" if varying else name
    return labels


@functools.lru_cache(maxsize=REGISTRY_CACHE_SIZE)
def _registry_names(workspace: Path, signature: tuple[tuple[str, int, int], ...]) -> Mapping[str, str]:
    """Nazwy ``PluginInfo.display_name`` rejestru ``workspace`` (z rozwiązanymi kolizjami ``name``);
    ``signature`` (klucze, czasy modyfikacji i rozmiary plików) wymusza ponowny odczyt przy dodaniu,
    aktualizacji lub usunięciu wtyczki bez importu modułów przy każdej etykiecie."""
    return MappingProxyType({key: info.display_name for key, info in engine.discover_plugins(workspace).items()})


def _whisker_lengths(table: pd.DataFrame, metric: str, low_suffix: str, high_suffix: str) -> tuple[pd.Series, pd.Series]:
    mean = table[f"{metric}{MEAN_SUFFIX}"].astype(float)
    lower = (mean - table[f"{metric}{low_suffix}"].astype(float)).fillna(0.0)
    upper = (table[f"{metric}{high_suffix}"].astype(float) - mean).fillna(0.0)
    return lower, upper


def _comparison_overview(results: pd.DataFrame) -> pd.DataFrame:
    """Wiersz zestawienia na wariant wtyczki jednej sesji: pojemność, PSNR osadzenia i BER kompromisu z 95% CI
    osobno dla ataków klasycznych (``ber_…``) i DL (``dl_ber_…``)."""
    keys = list(COMPARISON_KEY_COLUMNS)
    grouped = results.groupby(keys, sort=False)
    overview = grouped[["capacity_bits", "bpp"]].first()
    overview[SUMMARY_COUNT_COLUMN] = grouped[IMAGE_COLUMN].nunique()
    quality_metric, robustness_metric = COMPARISON_INTERVAL_METRICS
    robustness_columns = [column for family in FAMILIES for column in _prefixed(_interval_columns(robustness_metric), family)]
    baseline = results[results["attack"] == NO_ATTACK]
    attacked = results[results["attack"] != NO_ATTACK]
    if not baseline.empty:
        overview = overview.join(metrics.summarize_results(baseline).set_index(keys)[_interval_columns(quality_metric)])
    if not attacked.empty:
        overview = overview.join(_family_robustness(attacked, robustness_metric).set_index(keys)[robustness_columns])
    for column in (*_interval_columns(quality_metric), *robustness_columns):
        if column not in overview.columns:
            overview[column] = math.nan
    return overview.reset_index()


def _interval_columns(metric: str) -> list[str]:
    return [f"{metric}{suffix}" for suffix in (MEAN_SUFFIX, CI_LOW_SUFFIX, CI_HIGH_SUFFIX)]


def _comparison_attacks(results: pd.DataFrame) -> pd.DataFrame:
    """Wiersz zestawienia na wariant wtyczki × wariant ataku jednej sesji: średni BER, NCC i liczba obrazów."""
    keys = [*COMPARISON_KEY_COLUMNS, "attack", "attack_params"]
    grouped = results.groupby(keys, sort=False)
    table = grouped[["ber", "ncc"]].mean().add_suffix(MEAN_SUFFIX)
    table[SUMMARY_COUNT_COLUMN] = grouped.size()
    return table.reset_index()


def _paired(first: pd.DataFrame, second: pd.DataFrame, keys: Sequence[str], measures: Sequence[str]) -> pd.DataFrame:
    """Złączenie zewnętrzne tabel obu sesji po ``keys`` z różnicą ``<miara>_delta`` = sesja 2 − sesja 1."""
    paired = first.merge(second, on=list(keys), how="outer", suffixes=(FIRST_SUFFIX, SECOND_SUFFIX))
    for measure in measures:
        paired[f"{measure}{DELTA_SUFFIX}"] = paired[f"{measure}{SECOND_SUFFIX}"].astype(float) - paired[f"{measure}{FIRST_SUFFIX}"].astype(float)
    return paired


def _with_second_line(first: str, second: str, line_separator: str) -> str:
    return f"{first}{line_separator}{second}" if second else first


def _format_count(value: Any) -> str:
    return MISSING_VALUE if pd.isna(value) else str(int(value))


def _format_signed(value: Any, decimals: int) -> str:
    """Różnica ze znakiem: ``+0.0123``, ``-1.20``."""
    return f"{float(value):+.{decimals}f}"


def _sorted(table: pd.DataFrame, order: Sequence[str], workspace: Path) -> pd.DataFrame:
    rank_builders: Mapping[str, Callable[[pd.Series], pd.Series]] = {
        IMAGE_COLUMN: _value_rank,
        "plugin": lambda column: column.map({key: rank for rank, key in enumerate(plugin_order(column, workspace))}),
        "attack": lambda column: column.map({key: rank for rank, key in enumerate(ordered_attacks(column.unique()))}),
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


def _single_step_params(attack_params: str) -> dict[str, Any]:
    steps = json.loads(attack_params)
    return dict(steps[0]) if len(steps) == 1 else {}


def _in_sweep(params: Mapping[str, Any], scenario: Scenario) -> bool:
    return scenario.param in params and _fixed_key(params, scenario.param) == scenario.fixed_params


def _format_params(params: Mapping[str, Any]) -> str:
    return ", ".join(f"{name}={value}" for name, value in params.items())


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


def _metadata_pages(session: Path, manifest: Mapping[str, Any], workspace: Path) -> list[Figure]:
    """Metadane ``manifest.json`` i środowisko z pełnymi listami obrazów, algorytmów i ataków (``_text_pages``)."""
    profile = payload_mgr.PROFILES.get(str(manifest.get("profile")))
    profile_text = f"{profile.name} ({profile.n_bits} bitów, logo {profile.side}x{profile.side})" if profile else str(manifest.get("profile"))
    plugins = [f"{plugin_name(key, workspace)}: {_format_params(params)}" for key, params in _manifest_plugins(manifest)]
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
                f"Ładunek: {payload_text(manifest.get('payload', {}))}",
                f"Etapy wykonane: {', '.join(manifest.get('stages_done', [])) or MISSING_VALUE}",
            ],
        ),
        (f"Obrazy ({len(images)})", images),
        (f"Algorytmy ({len(plugins)})", plugins),
        (f"Ataki ({len(attacks)}; none oceniany zawsze)", attacks or ["brak (tylko none)"]),
        ("Środowisko", [f"{name}: {value}" for name, value in manifest.get("environment", {}).items()]),
    ]
    return _text_pages("Raport sesji WATERapp", sections)


def _manifest_plugins(manifest: Mapping[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """Pary (klucz wtyczki, ``params``) listy ``plugins`` manifestu, jak ``manifest_plugins`` zakładki Attack.

    Klucz wynika z nazwy pliku wtyczki (``<klucz>_plugin.py``), bez jej wczytywania, więc także dla
    wtyczki użytkownika usuniętej po analizie.
    """
    return [
        (Path(str(plugin["path"])).name.removesuffix(engine.PLUGIN_FILE_SUFFIX), dict(plugin.get("params", {})))
        for plugin in manifest.get("plugins", [])
    ]


def _thresholds_pages() -> list[Figure]:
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
                "W komórkach: średnia ± odchylenie standardowe próbkowe (ddof = 1), w drugiej linii "
                f"{metrics.CONFIDENCE_LEVEL:.0%} przedział ufności średniej po obrazach [dolna; górna] z rozkładu "
                "t-Studenta (n − 1 stopni swobody), przycięty do dziedziny metryki (BER [0, 1], SSIM i NCC ≤ 1); "
                f"n – liczba wierszy grupy; „{MISSING_VALUE}” i brak drugiej linii – odchylenie i przedział "
                "nieokreślone dla n = 1 albo metryka pusta (attack_psnr i attack_ssim dla none).",
                "psnr, ssim – nośnik względem obrazu ze znakiem; attack_psnr, attack_ssim – obraz ze znakiem względem "
                "obrazu po ataku (kaskada: obraz końcowy). Dla ataków geometrycznych (rotation, scaling, cropping) "
                "PSNR po ataku mierzy także przesunięcie treści, a nie tylko degradację widoczną dla oka.",
                "Wykresy scenariuszy: duże punkty – średnia, linia aproksymacji – "
                f"{APPROXIMATION_METHOD_LABEL}, wąsy lub półprzezroczyste pasmo – zakres min–max po obrazach; "
                f"linie przerywane – progi; linia kropkowana – odczyt losowy BER = {metrics.RANDOM_GUESS_BER}.",
                "Kompromis niewidoczność–odporność: PSNR osadzenia (none) i średni BER po atakach z równym ważeniem "
                "kategorii ataków (najpierw średnia w obrębie nazwy ataku, potem średnia kategorii – wiele wariantów "
                f"jednego ataku nie dominuje wyniku); wąsy – {metrics.CONFIDENCE_LEVEL:.0%} CI po obrazach, rozrzut między "
                "kategoriami ataków w osobnych kolumnach tabeli scenariusza.",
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
    return _text_pages("Progi i metodyka", sections)


def _text_pages(title: str, sections: Sequence[tuple[str, Sequence[str]]]) -> list[Figure]:
    """Sekcje tekstu na kolejnych stronach A4, bez linii poniżej ``TEXT_BOTTOM`` (nad stopką).

    Linia, która nie mieści się na stronie, otwiera nową stronę z tytułem i nagłówkiem sekcji z dopiskiem
    ``CONTINUED_SUFFIX``; nagłówek nie zostaje sam u dołu strony, więc długa lista (np. 100 obrazów
    manifestu) przechodzi na kolejne strony bez utraty linii.
    """
    continued_title = f"{title}{CONTINUED_SUFFIX}"
    pages = [_text_page(title)]
    top = TEXT_FIRST_LINE
    for heading, lines in sections:
        if top - TEXT_HEADING_STEP < TEXT_BOTTOM:
            pages.append(_text_page(continued_title))
            top = TEXT_FIRST_LINE
        top = _text_heading(pages[-1], top, heading)
        for line in _wrapped_lines(lines):
            if top < TEXT_BOTTOM:
                pages.append(_text_page(continued_title))
                top = _text_heading(pages[-1], TEXT_FIRST_LINE, f"{heading}{CONTINUED_SUFFIX}")
            pages[-1].text(TEXT_MARGIN + 0.02, top, line, fontsize=TEXT_LINE_SIZE)
            top -= TEXT_LINE_STEP
        top -= TEXT_SECTION_GAP
    return pages


def _text_page(title: str) -> Figure:
    figure = Figure(figsize=A4_PORTRAIT)
    figure.text(TEXT_MARGIN, TEXT_TOP + 0.02, title, fontsize=TEXT_TITLE_SIZE, weight="bold")
    return figure


def _text_heading(figure: Figure, top: float, heading: str) -> float:
    """Nagłówek sekcji na wysokości ``top``; zwraca wysokość pierwszej linii sekcji."""
    figure.text(TEXT_MARGIN, top, heading, fontsize=TEXT_HEADING_SIZE, weight="bold")
    return top - TEXT_HEADING_STEP


def _wrapped_lines(lines: Sequence[str]) -> list[str]:
    return [wrapped for line in lines for wrapped in textwrap.wrap(line, TEXT_WRAP, break_long_words=True) or [""]]


def payload_text(payload: Mapping[str, Any]) -> str:
    """Sekcja ``payload`` manifestu do wyświetlenia: „random, ziarno 42” albo „logo logo.png” (PDF i CLI)."""
    if payload.get("mode") == engine.PAYLOAD_RANDOM:
        return f"random, ziarno {payload.get('seed')}"
    return f"logo {Path(str(payload.get('logo') or '')).name}"


def _cascade_text(cascade: Sequence[Mapping[str, Any]]) -> str:
    return " + ".join(f"{step['name']}({_format_params(step['params'])})" for step in cascade)


class _StageBranch(NamedTuple):
    """Gałąź wtyczki obrazu sesji na stronie etapów: plik ``1_embedded/`` i etykieta wiersza."""

    path: Path
    label: str


def _stage_pages(session: Path, manifest: Mapping[str, Any], workspace: Path) -> list[Figure]:
    image_names = sorted(Path(image).name for image in manifest.get("images", []))
    branches = _embedded_branches(session, manifest, image_names[0], workspace) if image_names else []
    cover_path = session / storage_mgr.COVER_STAGE / f"{storage_mgr.cover_stem(image_names[0])}{storage_mgr.IMAGE_SUFFIX}" if image_names else None
    if not branches or cover_path is None or not cover_path.is_file():
        return _text_pages("Obrazy etapów", [("Brak obrazów", ["Sesja nie zawiera obrazów 0_cover/ i 1_embedded/."])])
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


def _embedded_branches(session: Path, manifest: Mapping[str, Any], image_name: str, workspace: Path) -> list[_StageBranch]:
    """Gałęzie wtyczek obrazu ``image_name`` w ``1_embedded/`` w kolejności manifestu.

    Plik każdej gałęzi wynika z pary (klucz, ``params``) manifestu i ``storage_mgr.embedded_stem``, jak
    w zakładce Attack, więc podkreślenia w nazwie obrazu ani klucze z podkreśleniem (``dwt``, ``dwt_svd``)
    nie mieszają gałęzi różnych obrazów. Manifest bez żadnej istniejącej gałęzi (starsza sesja, np.
    ``params`` bez wartości domyślnych, od których zależy skrót w nazwie pliku) – gałęzie z nazw plików.
    """
    directory = session / storage_mgr.EMBEDDED_STAGE
    branches = [
        _StageBranch(directory / f"{storage_mgr.embedded_stem(image_name, key, params)}{storage_mgr.IMAGE_SUFFIX}", _branch_label(key, params, workspace))
        for key, params in _manifest_plugins(manifest)
    ]
    return [branch for branch in branches if branch.path.is_file()] or _named_branches(directory, image_name)


def _branch_label(key: str, params: Mapping[str, Any], workspace: Path) -> str:
    return f"{plugin_name(key, workspace)}\n{textwrap.fill(_format_params(params), STAGE_LABEL_WRAP)}"


def _named_branches(directory: Path, image_name: str) -> list[_StageBranch]:
    """Gałęzie odczytane z nazw plików ``<obraz>__<wtyczka>-<hp>.png`` (sesja bez gałęzi w manifeście)."""
    if not directory.is_dir():
        return []
    prefix = f"{storage_mgr.cover_stem(image_name)}{storage_mgr.NAME_SEPARATOR}"
    return [
        _StageBranch(path, path.stem[len(prefix) :])
        for path in sorted(directory.iterdir())
        if path.suffix == storage_mgr.IMAGE_SUFFIX and path.name.startswith(prefix) and storage_mgr.NAME_SEPARATOR not in path.stem[len(prefix) :]
    ]


def _draw_branch(figure: Figure, axes: Sequence[Axes], session: Path, cover: np.ndarray, branch: _StageBranch) -> None:
    embedded = image_mgr.load_image(branch.path)
    difference = metrics.difference_map(cover, embedded)
    recovered_path = session / storage_mgr.EXTRACTED_STAGE / f"{storage_mgr.attacked_stem(branch.path.stem, ())}{storage_mgr.IMAGE_SUFFIX}"
    for axis in axes:
        axis.set_xticks([])
        axis.set_yticks([])
    axes[0].imshow(cover)
    axes[0].set_ylabel(branch.label, fontsize=8)
    axes[1].imshow(embedded)
    difference_image = axes[2].imshow(difference, cmap="inferno", vmin=0, vmax=max(1, int(difference.max())))
    figure.colorbar(difference_image, ax=axes[2], shrink=0.8)
    if recovered_path.is_file():
        axes[3].imshow(image_mgr.load_original_rgb(recovered_path), interpolation="nearest")
    else:
        axes[3].text(0.5, 0.5, "brak 3_extracted/", ha="center", va="center", transform=axes[3].transAxes)


def _summary_pages(results: pd.DataFrame, workspace: Path) -> list[Figure]:
    if results.empty:
        return _text_pages("Raport zbiorczy", [("Brak wyników", ["Sesja nie zawiera results.csv (etap extract nie został wykonany)."])])
    text = with_plugin_names(format_summary(metrics.summarize_results(results)), workspace)
    return _text_table_pages(f"Raport zbiorczy: średnia ± odchylenie standardowe, {metrics.CONFIDENCE_LEVEL:.0%} CI (n)", text)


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
    """Linie komórki: jawne linie (``CELL_LINE_SEPARATOR``, np. 95% CI) zawijane osobno do szerokości kolumny."""
    table_width_pt = A4_LANDSCAPE[0] * POINTS_PER_INCH * SUMMARY_TABLE_BOX[2]
    characters = int(widths[column] * table_width_pt / SUMMARY_CHAR_WIDTH_PT)
    lines = [wrapped for line in value.split(CELL_LINE_SEPARATOR) for wrapped in textwrap.wrap(line, characters, break_long_words=True)]
    return lines or [""]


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


def _scenario_pages(
    results: pd.DataFrame, scenario: Scenario, session: Path, manifest: Mapping[str, Any], workspace: Path
) -> list[Figure]:
    table = scenario_table(results, scenario, workspace)
    if scenario.kind == SCENARIO_BER_MATRIX:
        return _ber_matrix_pages(table, scenario, workspace)
    note = _scenario_page_note(scenario, table, workspace)
    figure = _chart_figure(A4_LANDSCAPE, note)
    figure.suptitle(f"{scenario.title}\n{_scenario_chips(scenario, table, workspace)}", fontsize=12, x=0.02, ha="left")
    if scenario.kind == SCENARIO_MARKS:
        _draw_marks(figure, table, session, manifest)
        return [figure]
    drawers: Mapping[str, Callable[[Figure, pd.DataFrame, Scenario, Path], None]] = {
        SCENARIO_QUALITY: _draw_quality,
        SCENARIO_ROBUSTNESS: _draw_robustness,
        SCENARIO_DEGRADATION: _draw_degradation,
        SCENARIO_TRADEOFF: _draw_tradeoff,
        SCENARIO_ATTACK_PARAM: _draw_attack_param,
        SCENARIO_PLUGIN_PARAM: _draw_plugin_param,
        SCENARIO_TIMING: _draw_timing,
    }
    drawers[scenario.kind](figure, table, scenario, workspace)
    return [figure]


def _scenario_page_note(scenario: Scenario, table: pd.DataFrame, workspace: Path) -> str:
    if scenario.kind == SCENARIO_DEGRADATION:
        return _degradation_page_note(table, workspace)
    if scenario.kind in (SCENARIO_QUALITY, SCENARIO_ROBUSTNESS, SCENARIO_TIMING) and plugin_numeric_sweeps(table, workspace):
        return f"Linia aproksymacji: {APPROXIMATION_METHOD_LABEL}; pasmo – zakres min–max po obrazach."
    return ""


def _degradation_page_note(table: pd.DataFrame, workspace: Path) -> str:
    sweeps = plugin_numeric_sweeps(table, workspace)
    single_sweep = next(iter(sweeps.values())) if len(sweeps) == 1 else None
    parts = [text for text in (degradation_sweep_note(single_sweep) if single_sweep else "", geometric_note(table["attack"])) if text]
    return " ".join(parts)


def _chart_figure(size: tuple[float, float], note: str = "") -> Figure:
    """Strona wykresu z miejscem na stopkę; ``note`` – zastrzeżenie pod wykresem (np. ``geometric_note``)."""
    figure = Figure(figsize=size, layout="constrained")
    wrapped = textwrap.fill(note, NOTE_WRAP) if note else ""
    note_height = max(NOTE_HEIGHT, 0.022 * (wrapped.count("\n") + 1) + 0.012) if wrapped else 0.0
    bottom = FOOTER_HEIGHT + note_height
    figure.get_layout_engine().set(rect=(0, bottom, 1, 1 - bottom))
    if wrapped:
        figure.text(0.02, bottom - 0.005, wrapped, fontsize=7.5, va="top", style="italic")
    return figure


def _scenario_chips(scenario: Scenario, table: pd.DataFrame, workspace: Path) -> str:
    metric_names = ", ".join(METRIC_AXIS_TITLES.get(metric, metric) for metric in scenario.metrics)
    chips = [f"Metryki: {metric_names}", f"Algorytmy: {_plugin_list(table['plugin'], workspace)}"]
    if scenario.kind == SCENARIO_MARKS and not table.empty:
        layout = _marks_layout(table)
        chips.append(f"Obraz: {layout.image}")
        if layout.hidden:
            chips.append(layout.hidden)
    elif scenario.kind == SCENARIO_TRADEOFF and not table.empty:
        families = tradeoff_families(table)
        chips.extend([f"n = {format_count_range(families[SUMMARY_COUNT_COLUMN])}", *family_category_chips(families)])
    elif SUMMARY_COUNT_COLUMN in table.columns and not table.empty:
        chips.append(f"n = {format_count_range(table[SUMMARY_COUNT_COLUMN])}")
    return " · ".join(chips)


def _series_styles(table: pd.DataFrame, workspace: Path) -> dict[str, dict[str, Any]]:
    colors = series_variant_colors(table, workspace=workspace)
    styles: dict[str, dict[str, Any]] = {}
    variant_counts: dict[str, int] = {}
    for plugin, label in dict.fromkeys(zip(table["plugin"], table[PLUGIN_LABEL_COLUMN])):
        variant = variant_counts.get(plugin, 0)
        variant_counts[plugin] = variant + 1
        styles[str(label)] = {
            "color": colors[str(label)],
            "hatch": "",
            "marker": VARIANT_MARKERS[variant % len(VARIANT_MARKERS)],
        }
    return styles


def _attack_markers(table: pd.DataFrame) -> dict[str, str]:
    attacks = ordered_attacks(table["attack"].unique())
    return {attack: ATTACK_MARKERS[index % len(ATTACK_MARKERS)] for index, attack in enumerate(attacks)}


def _yerr(table: pd.DataFrame, metric: str) -> np.ndarray:
    lower, upper = whiskers(table, metric)
    return np.vstack([lower.to_numpy(dtype=float), upper.to_numpy(dtype=float)])


def _confidence_err(table: pd.DataFrame, metric: str) -> np.ndarray:
    lower, upper = confidence_whiskers(table, metric)
    return np.vstack([lower.to_numpy(dtype=float), upper.to_numpy(dtype=float)])


def _plugin_list(plugins: Iterable[str], workspace: Path) -> str:
    return ", ".join(plugin_name(plugin, workspace) for plugin in plugin_order(plugins, workspace))


def _apply_zero_floor(axis: Axes, metric: str) -> None:
    """Niewielki dolny margines dla metryk nieujemnych na wykresach punktowo-liniowych, by 0.000 nie było ucięte."""
    if metric != RANDOM_GUESS_METRIC:
        return
    low, high = axis.get_ylim()
    if low > ZERO_FLOOR_MARGIN:
        axis.set_ylim(ZERO_FLOOR_MARGIN, high)


def _shared_numeric_sweep_param(sweeps: Mapping[str, DegradationNumericSweep]) -> str | None:
    """Nazwa parametru, gdy wszystkie wtyczki z przebiegiem zmieniają ten sam parametr liczbowy; inaczej ``None``."""
    if not sweeps:
        return None
    names = {sweep.param_name for sweep in sweeps.values()}
    return next(iter(names)) if len(names) == 1 else None


def _draw_point_comparison_axis(
    axis: Axes,
    table: pd.DataFrame,
    metric: str,
    styles: Mapping[str, Mapping[str, Any]],
    workspace: Path,
    thresholds: Sequence[Threshold] | None = None,
    title: str = "",
) -> bool:
    """Porównanie 1-D na osi Matplotlib: duże punkty + linia aproksymacji LOESS zamiast zasłaniających słupków.

    Zwraca ``True``, gdy dodano wpisy legendy (przebieg + wtyczki odniesienia).
    """
    sweeps = plugin_numeric_sweeps(table, workspace)
    shared_param = _shared_numeric_sweep_param(sweeps)
    has_legend = False
    if shared_param is not None:
        all_x: list[float] = []
        single_plugin = table["plugin"].nunique() == 1
        for plugin, sweep in sweeps.items():
            sub = table[table["plugin"] == plugin].assign(_param_value=lambda df: df["params"].map(sweep.values_by_params))
            ordered = sub.sort_values("_param_value", kind="stable")
            x_values = ordered["_param_value"].to_numpy(dtype=float)
            y_values = ordered[f"{metric}{MEAN_SUFFIX}"].to_numpy(dtype=float)
            y_low = ordered[f"{metric}{MIN_SUFFIX}"].to_numpy(dtype=float)
            y_high = ordered[f"{metric}{MAX_SUFFIX}"].to_numpy(dtype=float)
            all_x.extend(x_values.tolist())
            color = plugin_color(plugin, workspace)
            if np.isfinite(y_low).any() and np.isfinite(y_high).any() and float(np.nanmax(y_high - y_low)) > 0.0:
                axis.fill_between(x_values, y_low, y_high, color=color, alpha=0.14, linewidth=0, zorder=1)
            gx, gy = approximation_curve(x_values, y_values, metric=metric)
            axis.plot(gx, gy, color=color, linewidth=1.8, label=f"{sweep.plugin_name} (aproksymacja)", zorder=2)
            point_colors = [styles[str(label)]["color"] for label in ordered[PLUGIN_LABEL_COLUMN]] if single_plugin else color
            point_size = 46 if len(x_values) <= BAR_LABEL_MAX_ITEMS else 30
            axis.scatter(x_values, y_values, c=point_colors, s=point_size, edgecolors="#1e293b", linewidths=0.55, zorder=3)
            has_legend = True
        x_min, x_max = (min(all_x), max(all_x)) if all_x else (0.0, 1.0)
        for plugin in plugin_order(table["plugin"], workspace):
            if plugin in sweeps:
                continue
            ref_rows = table[table["plugin"] == plugin]
            color = plugin_color(plugin, workspace)
            for _, row in ref_rows.iterrows():
                mean_val = float(row[f"{metric}{MEAN_SUFFIX}"])
                min_val = float(row[f"{metric}{MIN_SUFFIX}"])
                max_val = float(row[f"{metric}{MAX_SUFFIX}"])
                label = f"{row[PLUGIN_LABEL_COLUMN]} ({format_metric(metric, mean_val)})"
                if math.isfinite(min_val) and math.isfinite(max_val) and max_val > min_val:
                    axis.axhspan(min_val, max_val, color=color, alpha=0.10, zorder=1)
                axis.axhline(mean_val, color=color, linestyle="-.", linewidth=1.6, label=label, zorder=2.5)
                axis.scatter([x_min, x_max], [mean_val, mean_val], color=color, marker="D", s=42, edgecolors="#1e293b", linewidths=0.6, zorder=3.5)
                has_legend = True
        x_title = f"{next(iter(sweeps.values())).plugin_name}: {shared_param}" if len(sweeps) == 1 else shared_param
    else:
        labels = list(table[PLUGIN_LABEL_COLUMN])
        positions = np.arange(len(labels), dtype=float)
        values = table[f"{metric}{MEAN_SUFFIX}"].to_numpy(dtype=float)
        lower, upper = whiskers(table, metric)
        point_colors = [styles[label]["color"] for label in labels]
        if len(positions) >= 3:
            gx, gy = approximation_curve(positions, values, metric=metric)
            axis.plot(gx, gy, color="#94a3b8", linestyle="--", linewidth=1.4, zorder=2)
        elif len(positions) == 2:
            axis.plot(positions, values, color="#94a3b8", linestyle="--", linewidth=1.4, zorder=2)
        if len(positions) <= DENSE_WHISKER_MAX:
            axis.errorbar(
                positions,
                values,
                yerr=np.vstack([lower.to_numpy(dtype=float), upper.to_numpy(dtype=float)]),
                fmt="none",
                ecolor="#64748b",
                elinewidth=1.1,
                capsize=3,
                zorder=2.5,
            )
        else:
            y_low = table[f"{metric}{MIN_SUFFIX}"].to_numpy(dtype=float)
            y_high = table[f"{metric}{MAX_SUFFIX}"].to_numpy(dtype=float)
            if np.isfinite(y_low).any() and np.isfinite(y_high).any():
                axis.fill_between(positions, y_low, y_high, color="#94a3b8", alpha=0.15, linewidth=0, zorder=1)
        point_size = 70 if len(positions) <= BAR_LABEL_MAX_ITEMS else 32
        axis.scatter(positions, values, c=point_colors, s=point_size, edgecolors="#1e293b", linewidths=0.65, zorder=3.5)
        if len(labels) <= BAR_LABEL_MAX_ITEMS:
            decimals = METRIC_DECIMALS[metric]
            for pos, value, up in zip(positions, values, upper.to_numpy(dtype=float)):
                if math.isfinite(value):
                    anchor = value + (up if math.isfinite(up) else 0.0)
                    axis.annotate(
                        format_number(value, decimals),
                        (pos, anchor),
                        textcoords="offset points",
                        xytext=(0, 5),
                        ha="center",
                        va="bottom",
                        fontsize=6.5,
                    )
            low_y, high_y = axis.get_ylim()
            if math.isfinite(high_y) and high_y > low_y:
                axis.set_ylim(low_y, high_y + (high_y - low_y) * 0.12)
        step = max(1, math.ceil(len(labels) / BAR_LABEL_MAX_ITEMS))
        axis.set_xticks(positions[::step], labels[::step], rotation=30, ha="right")
        x_title = SERIES_AXIS_TITLE
    if title:
        axis.set_title(title, loc="left", fontsize=8.5)
    active_thresholds = METRIC_THRESHOLDS.get(metric, ()) if thresholds is None else thresholds
    if active_thresholds:
        low_y, high_y = axis.get_ylim()
        t_values = [threshold.value for threshold in active_thresholds]
        new_low = min(low_y, *t_values)
        new_high = max(high_y, *t_values)
        if new_low < low_y or new_high > high_y:
            margin = max((new_high - new_low) * 0.06, 0.005)
            axis.set_ylim(new_low - margin if new_low < low_y else low_y, new_high + margin if new_high > high_y else high_y)
    _finish_axis(axis, metric, x_title, thresholds=thresholds)
    _apply_zero_floor(axis, metric)
    return has_legend


def _draw_quality(figure: Figure, table: pd.DataFrame, scenario: Scenario, workspace: Path) -> None:
    styles = _series_styles(table, workspace)
    axes = figure.subplots(1, 2)
    legend_added = False
    for axis, metric in zip(axes, scenario.metrics):
        legend_added = _draw_point_comparison_axis(axis, table, metric, styles, workspace) or legend_added
    if legend_added:
        axes[0].legend(fontsize=6.5)


def _draw_robustness(figure: Figure, table: pd.DataFrame, scenario: Scenario, workspace: Path) -> None:
    styles = _series_styles(table, workspace)
    attacks = list(dict.fromkeys(table[ATTACK_LABEL_COLUMN]))
    axes = figure.subplots(1, 2)
    if len(attacks) == 1:
        legend_added = False
        for axis_index, (axis, metric) in enumerate(zip(axes, scenario.metrics)):
            attacked_only = ATTACKED_BER_THRESHOLDS if metric == RANDOM_GUESS_METRIC else None
            legend_added = (
                _draw_point_comparison_axis(
                    axis,
                    table,
                    metric,
                    styles,
                    workspace,
                    thresholds=attacked_only,
                    title=str(attacks[0]) if axis_index == 0 else "",
                )
                or legend_added
            )
        if legend_added:
            axes[0].legend(fontsize=6.5)
        return
    for axis, metric in zip(axes, scenario.metrics):
        _grouped_lines(axis, table, metric, ATTACK_LABEL_COLUMN, styles)
        attacked_only = ATTACKED_BER_THRESHOLDS if metric == RANDOM_GUESS_METRIC else None
        _finish_axis(axis, metric, "Wariant ataku", thresholds=attacked_only)
        _apply_zero_floor(axis, metric)
    if len(styles) <= BAR_LABEL_MAX_ITEMS:
        axes[0].legend(fontsize=6.5)
    else:
        plugin_handles = [
            Line2D([], [], color=plugin_color(plugin, workspace), marker="o", linestyle="-", label=plugin_name(plugin, workspace))
            for plugin in plugin_order(table["plugin"], workspace)
        ]
        axes[0].legend(handles=plugin_handles, fontsize=6.5)


def _grouped_lines(
    axis: Axes, table: pd.DataFrame, metric: str, category_column: str, styles: Mapping[str, Mapping[str, Any]]
) -> None:
    categories = list(dict.fromkeys(table[category_column]))
    dense = len(styles) > ROBUSTNESS_DENSE_GROUP_MAX
    for label, style in styles.items():
        series = table[table[PLUGIN_LABEL_COLUMN] == label]
        positions = np.array([categories.index(category) for category in series[category_column]], dtype=float)
        values = series[f"{metric}{MEAN_SUFFIX}"].to_numpy(dtype=float)
        if len(positions) >= 3:
            gx, gy = approximation_curve(positions, values, metric=metric)
            axis.plot(gx, gy, color=style["color"], linewidth=1.6 if not dense else 1.0, alpha=0.85 if not dense else 0.5, zorder=2)
        else:
            axis.plot(positions, values, color=style["color"], linewidth=1.6 if not dense else 1.0, alpha=0.85 if not dense else 0.5, zorder=2)
        if not dense:
            axis.errorbar(
                positions,
                values,
                yerr=_yerr(series, metric),
                fmt="none",
                ecolor=style["color"],
                alpha=0.55,
                elinewidth=1.0,
                capsize=2,
                zorder=2.2,
            )
        axis.scatter(
            positions,
            values,
            color=style["color"],
            marker=style["marker"],
            s=48 if not dense else 24,
            edgecolors="#1e293b",
            linewidths=0.5,
            label=label if not dense else None,
            zorder=3,
        )
    axis.set_xticks(range(len(categories)), categories, rotation=30, ha="right")


def series_variant_colors(
    table: pd.DataFrame, label_column: str = PLUGIN_LABEL_COLUMN, workspace: Path = WORKSPACE_DIR
) -> dict[str, str]:
    """Jednolita paleta wariantów na wykresach: stały kolor wtyczki (1 wariant), odcienie jasności (wiele wariantów)
    albo ciągła skala ``DEGRADATION_COLOR_SCALE`` (przebieg jednego parametru liczbowego jednej wtyczki)."""
    sweep = degradation_numeric_sweep(table, workspace)
    if sweep is not None:
        cmap = matplotlib.colormaps[DEGRADATION_COLOR_SCALE]
        span = sweep.max_value - sweep.min_value
        return {
            str(label): to_hex(cmap((sweep.values_by_params[str(params)] - sweep.min_value) / span))
            for params, label in dict.fromkeys(zip(table["params"], table[label_column]))
        }
    colors: dict[str, str] = {}
    for plugin, labels in table.groupby("plugin", sort=False)[label_column]:
        unique_labels = list(dict.fromkeys(labels))
        base = plugin_color(str(plugin), workspace)
        for index, label in enumerate(unique_labels):
            colors[str(label)] = variant_color(base, index, len(unique_labels))
    return colors


def degradation_series_colors(
    table: pd.DataFrame, label_column: str = PLUGIN_LABEL_COLUMN, workspace: Path = WORKSPACE_DIR
) -> dict[str, str]:
    """Alias zgodności dla ``series_variant_colors`` na wykresie degradacji."""
    return series_variant_colors(table, label_column=label_column, workspace=workspace)


def _draw_degradation(figure: Figure, table: pd.DataFrame, scenario: Scenario, workspace: Path) -> None:
    """Metryka odporności w funkcji PSNR po ataku: osobne wiersze dla ataków sygnałowych i geometrycznych.

    Dla jednego przebiegu liczbowego (także z wtyczkami odniesienia) kolor koduje wartość parametru w skali
    ciągłej ``DEGRADATION_COLOR_SCALE`` ze wspólnym paskiem kolorów, linia aproksymacji LOESS łączy punkty
    wariantu ataku, a wtyczki odniesienia rysowane są dużymi kontrastowymi punktami. Dla pozostałych sesji
    kolor oznacza wtyczkę/wariant, a przy wielu wariantach legenda jest grupowana po wtyczce.
    """
    quality_metric, *robustness_metrics = scenario.metrics
    groups = degradation_groups(table)
    if not groups:
        return
    sweeps = plugin_numeric_sweeps(table, workspace)
    single_sweep = next(iter(sweeps.items())) if len(sweeps) == 1 else None
    series_colors = degradation_series_colors(table, workspace=workspace)
    all_markers = _attack_markers(table)
    axes_grid = np.atleast_2d(figure.subplots(len(groups), len(robustness_metrics)))
    norm = Normalize(vmin=single_sweep[1].min_value, vmax=single_sweep[1].max_value) if single_sweep is not None else None
    cmap = matplotlib.colormaps[DEGRADATION_COLOR_SCALE] if single_sweep is not None else None
    for row_index, (group_title, group_table) in enumerate(groups):
        row_axes = axes_grid[row_index]
        panel_title = group_title if len(groups) > 1 else ""
        if single_sweep is not None and norm is not None and cmap is not None:
            _draw_degradation_sweep_row(
                row_axes,
                group_table,
                quality_metric,
                robustness_metrics,
                single_sweep[0],
                single_sweep[1],
                all_markers,
                norm,
                cmap,
                panel_title,
                workspace,
            )
        else:
            _draw_degradation_series_row(
                row_axes, group_table, quality_metric, robustness_metrics, series_colors, all_markers, panel_title, workspace
            )
    if single_sweep is not None and norm is not None and cmap is not None:
        mappable = ScalarMappable(norm=norm, cmap=cmap)
        figure.colorbar(
            mappable,
            ax=axes_grid,
            location="right",
            shrink=0.85,
            pad=0.02,
            label=f"{single_sweep[1].plugin_name}: {single_sweep[1].param_name}",
        )


def _draw_degradation_series_row(
    axes: Sequence[Axes],
    table: pd.DataFrame,
    quality_metric: str,
    robustness_metrics: Sequence[str],
    series_colors: Mapping[str, str],
    all_markers: Mapping[str, str],
    panel_title: str,
    workspace: Path,
) -> None:
    present_labels = list(dict.fromkeys(table[PLUGIN_LABEL_COLUMN]))
    present_attacks = ordered_attacks(table["attack"].unique())
    show_whiskers = len(table) <= DEGRADATION_WHISKER_MAX_POINTS
    compact_legend = len(present_labels) > BAR_LABEL_MAX_ITEMS
    for axis_index, (axis, metric) in enumerate(zip(axes, robustness_metrics)):
        group_cols = ["plugin", "attack"] if compact_legend else [PLUGIN_LABEL_COLUMN, "attack"]
        for (group_key, attack), points in table.groupby(group_cols, sort=False):
            ordered = points.sort_values(f"{quality_metric}{MEAN_SUFFIX}")
            x_vals = ordered[f"{quality_metric}{MEAN_SUFFIX}"].to_numpy(dtype=float)
            y_vals = ordered[f"{metric}{MEAN_SUFFIX}"].to_numpy(dtype=float)
            color = plugin_color(str(group_key), workspace) if compact_legend else series_colors[str(group_key)]
            if len(ordered) >= 3:
                gx, gy = approximation_curve(x_vals, y_vals, metric=metric)
                axis.plot(gx, gy, color=color, linewidth=1.3, alpha=0.8, zorder=2)
            elif len(ordered) == 2:
                axis.plot(x_vals, y_vals, color=color, linewidth=1.3, alpha=0.8, zorder=2)
            if show_whiskers:
                axis.errorbar(x_vals, y_vals, yerr=_yerr(ordered, metric), fmt="none", ecolor=color, alpha=0.55, capsize=2, zorder=2.2)
            axis.scatter(
                x_vals,
                y_vals,
                color=color,
                marker=all_markers[str(attack)],
                s=44 if show_whiskers else 28,
                edgecolors="#1e293b",
                linewidths=0.45,
                zorder=3,
            )
        axis.ticklabel_format(useOffset=False)
        if panel_title and axis_index == 0:
            axis.set_title(panel_title, loc="left", fontsize=9, weight="bold")
        attacked_only = ATTACKED_BER_THRESHOLDS if metric == RANDOM_GUESS_METRIC else None
        _finish_axis(axis, metric, METRIC_AXIS_TITLES[quality_metric], thresholds=attacked_only)
        _apply_zero_floor(axis, metric)
    if compact_legend:
        series_handles = [
            Line2D([], [], color=plugin_color(plugin, workspace), linewidth=2.0, label=plugin_name(plugin, workspace))
            for plugin in plugin_order(table["plugin"], workspace)
        ]
    else:
        series_handles = [Line2D([], [], color=series_colors[label], linewidth=2.0, label=label) for label in present_labels]
    attack_handles = [
        Line2D([], [], color="gray", marker=all_markers[attack], linestyle="none", label=attack) for attack in present_attacks
    ]
    axes[0].legend(handles=[*series_handles, *attack_handles], fontsize=6.5)


def _draw_degradation_sweep_row(
    axes: Sequence[Axes],
    table: pd.DataFrame,
    quality_metric: str,
    robustness_metrics: Sequence[str],
    swept_plugin: str,
    sweep: DegradationNumericSweep,
    all_markers: Mapping[str, str],
    norm: Normalize,
    cmap: Any,
    panel_title: str,
    workspace: Path,
) -> None:
    present_attacks = ordered_attacks(table["attack"].unique())
    swept_rows = table[table["plugin"] == swept_plugin]
    ref_rows = table[table["plugin"] != swept_plugin]
    show_whiskers = len(swept_rows) <= DEGRADATION_WHISKER_MAX_POINTS
    for axis_index, (axis, metric) in enumerate(zip(axes, robustness_metrics)):
        for (attack, _attack_variant), points in swept_rows.groupby(["attack", ATTACK_LABEL_COLUMN], sort=False):
            ordered = points.assign(_param_value=points["params"].map(sweep.values_by_params)).sort_values("_param_value", kind="stable")
            x_values = ordered[f"{quality_metric}{MEAN_SUFFIX}"].to_numpy(dtype=float)
            y_values = ordered[f"{metric}{MEAN_SUFFIX}"].to_numpy(dtype=float)
            param_values = ordered["_param_value"].to_numpy(dtype=float)
            if len(ordered) >= 3:
                gx, gy = approximation_curve(x_values, y_values, metric=metric)
                axis.plot(gx, gy, color="#64748b", linewidth=1.2, alpha=0.7, zorder=2)
            elif len(ordered) == 2:
                axis.plot(x_values, y_values, color="#64748b", linewidth=1.2, alpha=0.7, zorder=2)
            if show_whiskers:
                axis.errorbar(x_values, y_values, yerr=_yerr(ordered, metric), fmt="none", ecolor="#94a3b8", alpha=0.65, capsize=2, zorder=2.1)
            axis.scatter(
                x_values,
                y_values,
                c=param_values,
                cmap=cmap,
                norm=norm,
                marker=all_markers[str(attack)],
                s=36 if show_whiskers else 26,
                edgecolors="#1e293b",
                linewidths=0.45,
                zorder=3,
            )
        for (plugin, attack), points in ref_rows.groupby(["plugin", "attack"], sort=False):
            x_values = points[f"{quality_metric}{MEAN_SUFFIX}"].to_numpy(dtype=float)
            y_values = points[f"{metric}{MEAN_SUFFIX}"].to_numpy(dtype=float)
            color = plugin_color(str(plugin), workspace)
            axis.scatter(
                x_values,
                y_values,
                color=color,
                marker=all_markers[str(attack)],
                s=76,
                edgecolors="#0f172a",
                linewidths=1.1,
                zorder=4,
            )
        axis.ticklabel_format(useOffset=False)
        if panel_title and axis_index == 0:
            axis.set_title(panel_title, loc="left", fontsize=9, weight="bold")
        attacked_only = ATTACKED_BER_THRESHOLDS if metric == RANDOM_GUESS_METRIC else None
        _finish_axis(axis, metric, METRIC_AXIS_TITLES[quality_metric], thresholds=attacked_only)
        _apply_zero_floor(axis, metric)
    ref_handles = [
        Line2D(
            [],
            [],
            color=plugin_color(plugin, workspace),
            marker="o",
            linestyle="none",
            markersize=7.0,
            markeredgecolor="#0f172a",
            label=f"{plugin_name(plugin, workspace)} (odniesienie)",
        )
        for plugin in plugin_order(ref_rows["plugin"], workspace)
    ]
    attack_handles = [
        Line2D([], [], color="#475569", marker=all_markers[attack], linestyle="none", markersize=5.5, label=attack)
        for attack in present_attacks
    ]
    axes[0].legend(handles=[*ref_handles, *attack_handles], title="Atak (znacznik)", fontsize=6.2, title_fontsize=6.2, framealpha=0.88, loc="best")


def _draw_tradeoff(figure: Figure, table: pd.DataFrame, scenario: Scenario, workspace: Path) -> None:
    """BER po atakach (równe ważenie kategorii w obrębie rodziny) w funkcji PSNR osadzenia; wąsy lub pasmo 95% CI.

    Seria na wtyczkę × rodzinę ataków (``tradeoff_families``): kolor – wtyczka, znacznik i linia – rodzina
    (``FAMILY_PLOT_STYLES``); przy gęstym przebiegu (> 6 wariantów) linia aproksymacji LOESS, półprzezroczyste
    pasmo 95% CI oraz opisy wyłącznie punktów kluczowych (krańce i środek).
    """
    quality_metric, robustness_metric = scenario.metrics
    axis = figure.subplots()
    for (family, plugin), points in tradeoff_families(table).groupby([FAMILY_COLUMN, "plugin"], sort=False):
        ordered = points.sort_values(f"{quality_metric}{MEAN_SUFFIX}")
        x_values = ordered[f"{quality_metric}{MEAN_SUFFIX}"].to_numpy(dtype=float)
        y_values = ordered[f"{robustness_metric}{MEAN_SUFFIX}"].to_numpy(dtype=float)
        style = FAMILY_PLOT_STYLES[str(family)]
        color = plugin_color(str(plugin), workspace)
        dense = len(ordered) > TRADEOFF_ANNOTATE_MAX
        if dense:
            ci_low = ordered[f"{robustness_metric}{CI_LOW_SUFFIX}"].to_numpy(dtype=float)
            ci_high = ordered[f"{robustness_metric}{CI_HIGH_SUFFIX}"].to_numpy(dtype=float)
            if np.isfinite(ci_low).any() and np.isfinite(ci_high).any():
                axis.fill_between(x_values, ci_low, ci_high, color=color, alpha=0.14, linewidth=0, zorder=1)
            gx, gy = approximation_curve(x_values, y_values, metric=robustness_metric)
            axis.plot(gx, gy, color=color, linestyle=style["linestyle"], linewidth=1.9, zorder=2)
            axis.errorbar(
                x_values,
                y_values,
                color=color,
                marker=style["marker"],
                markersize=5.5,
                markeredgecolor="#1e293b",
                markeredgewidth=0.5,
                linestyle="none",
                label=family_series_label(plugin_name(str(plugin), workspace), str(family)),
                zorder=3,
            )
            key_indices = sorted({0, len(ordered) // 2, len(ordered) - 1})
            for index in key_indices:
                label = str(ordered[PLUGIN_LABEL_COLUMN].iloc[index])
                axis.annotate(label, (x_values[index], y_values[index]), textcoords="offset points", xytext=(0, 8), ha="center", fontsize=6)
        else:
            if len(ordered) >= 3:
                gx, gy = approximation_curve(x_values, y_values, metric=robustness_metric)
                axis.plot(gx, gy, color=color, linestyle=style["linestyle"], linewidth=1.7, zorder=2)
            axis.errorbar(
                x_values,
                y_values,
                xerr=_confidence_err(ordered, quality_metric),
                yerr=_confidence_err(ordered, robustness_metric),
                color=color,
                marker=style["marker"],
                markersize=7.5 if len(ordered) == 1 else 6.0,
                markeredgecolor="#1e293b",
                markeredgewidth=0.6,
                linestyle=style["linestyle"] if len(ordered) == 2 else "none",
                capsize=3,
                label=family_series_label(plugin_name(str(plugin), workspace), str(family)),
                zorder=3,
            )
            for label, x_value, y_value in zip(ordered[PLUGIN_LABEL_COLUMN], x_values, y_values):
                axis.annotate(str(label), (x_value, y_value), textcoords="offset points", xytext=(5, 4), fontsize=6.5)
    _labelled_vline(axis, METRIC_THRESHOLDS[quality_metric][0])
    axis.ticklabel_format(useOffset=False)
    _finish_axis(axis, robustness_metric, METRIC_AXIS_TITLES[quality_metric], thresholds=ATTACKED_BER_THRESHOLDS)
    _apply_zero_floor(axis, robustness_metric)
    axis.legend(fontsize=7)


def _draw_attack_param(figure: Figure, table: pd.DataFrame, scenario: Scenario, workspace: Path) -> None:
    styles = _series_styles(table, workspace)
    dense_multi = len(styles) > 2 and table[VALUE_COLUMN].nunique() > DENSE_WHISKER_MAX
    for axis, metric in zip(figure.subplots(1, len(scenario.metrics)), scenario.metrics):
        if not has_values(table, f"{metric}{MEAN_SUFFIX}"):
            _no_values(axis, metric)
            continue
        for label, style in styles.items():
            series = table[table[PLUGIN_LABEL_COLUMN] == label]
            _line(axis, series, metric, label, color=style["color"], marker=style["marker"], suppress_whiskers=dense_multi)
        attacked_only = ATTACKED_BER_THRESHOLDS if metric == RANDOM_GUESS_METRIC else None
        _finish_axis(axis, metric, f"{scenario.attack}.{scenario.param}", thresholds=attacked_only)
        _apply_zero_floor(axis, metric)
    if len(styles) <= BAR_LABEL_MAX_ITEMS:
        figure.axes[0].legend(fontsize=7)


def _draw_plugin_param(figure: Figure, table: pd.DataFrame, scenario: Scenario, workspace: Path) -> None:
    """PSNR i SSIM (wiersze ``none``) oraz BER i NCC (seria na każdy wariant ataku) w funkcji parametru."""
    x_title = f"{plugin_name(str(scenario.plugin), workspace)}: {scenario.param}"
    quality_axes, robustness_axes = figure.subplots(2, 2)
    baseline = table[table["attack"] == NO_ATTACK]
    attack_labels = list(dict.fromkeys(table[ATTACK_LABEL_COLUMN]))
    attack_markers = _attack_markers(table)
    dense_multi = len(attack_labels) > 2 and table[VALUE_COLUMN].nunique() > DENSE_WHISKER_MAX
    for axis, metric in zip(quality_axes, PLUGIN_SWEEP_QUALITY_METRICS):
        _line(axis, baseline, metric, NO_ATTACK, color=plugin_color(str(scenario.plugin), workspace), marker="o")
        _finish_axis(axis, metric, x_title)
    for axis, metric in zip(robustness_axes, PLUGIN_SWEEP_ROBUSTNESS_METRICS):
        for index, label in enumerate(attack_labels):
            sub = table[table[ATTACK_LABEL_COLUMN] == label]
            attack_name = str(sub["attack"].iloc[0])
            _line(
                axis,
                sub,
                metric,
                label,
                color=PLUGIN_PALETTE[index % len(PLUGIN_PALETTE)],
                marker=attack_markers.get(attack_name, "o"),
                suppress_whiskers=dense_multi,
            )
        _finish_axis(axis, metric, x_title)
        _apply_zero_floor(axis, metric)
    handles, labels = robustness_axes[0].get_legend_handles_labels()
    figure.legend(handles, labels, loc="outside lower center", ncol=min(4, max(1, len(labels))), fontsize=6.2, frameon=True)


def _line(axis: Axes, series: pd.DataFrame, metric: str, label: str, suppress_whiskers: bool = False, **style: Any) -> None:
    values = list(series[VALUE_COLUMN])
    numeric = all(isinstance(value, int | float) and not isinstance(value, bool) for value in values)
    y_values = series[f"{metric}{MEAN_SUFFIX}"].to_numpy(dtype=float)
    color = style.get("color")
    marker = style.get("marker", "o")
    if numeric:
        x_values = np.asarray(values, dtype=float)
        if len(x_values) > DENSE_WHISKER_MAX:
            if not suppress_whiskers:
                y_low = series[f"{metric}{MIN_SUFFIX}"].to_numpy(dtype=float)
                y_high = series[f"{metric}{MAX_SUFFIX}"].to_numpy(dtype=float)
                if np.isfinite(y_low).any() and np.isfinite(y_high).any():
                    axis.fill_between(x_values, y_low, y_high, color=color, alpha=0.14, linewidth=0, zorder=1)
            gx, gy = approximation_curve(x_values, y_values, metric=metric)
            axis.plot(gx, gy, color=color, linewidth=1.6, label=label, zorder=2.5)
            axis.scatter(x_values, y_values, color=color, marker=marker, s=22, edgecolors="#1e293b", linewidths=0.35, zorder=3)
            return
        if len(x_values) >= 3:
            gx, gy = approximation_curve(x_values, y_values, metric=metric)
            axis.plot(gx, gy, color=color, linewidth=1.6, zorder=2)
        if not suppress_whiskers:
            axis.errorbar(
                x_values,
                y_values,
                yerr=_yerr(series, metric),
                fmt="none",
                ecolor=color,
                alpha=0.55,
                capsize=2.5,
                zorder=2.2,
            )
        axis.scatter(x_values, y_values, color=color, marker=marker, s=42, edgecolors="#1e293b", linewidths=0.45, label=label, zorder=3)
        return
    positions = [str(value) for value in values]
    axis.errorbar(
        positions,
        y_values,
        yerr=None if suppress_whiskers else _yerr(series, metric),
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


def _ber_matrix_pages(table: pd.DataFrame, scenario: Scenario, workspace: Path) -> list[Figure]:
    """Mapa ciepła średniego BER dzielona na strony A4 przy > ``BER_MATRIX_PDF_MAX_ROWS`` wariantach."""
    rows = list(dict.fromkeys(table[PLUGIN_LABEL_COLUMN]))
    chunks = [rows[start : start + BER_MATRIX_PDF_MAX_ROWS] for start in range(0, len(rows), BER_MATRIX_PDF_MAX_ROWS)] or [[]]
    pages: list[Figure] = []
    for index, chunk in enumerate(chunks):
        part = table[table[PLUGIN_LABEL_COLUMN].isin(chunk)] if chunk else table
        figure = _chart_figure(A4_LANDSCAPE)
        suffix = f" – część {index + 1}/{len(chunks)}" if len(chunks) > 1 else ""
        figure.suptitle(f"{scenario.title}{suffix}\n{_scenario_chips(scenario, part, workspace)}", fontsize=12, x=0.02, ha="left")
        _draw_ber_matrix(figure, part, scenario, workspace)
        pages.append(figure)
    return pages


def _draw_ber_matrix(figure: Figure, table: pd.DataFrame, scenario: Scenario, _workspace: Path) -> None:
    """Mapa ciepła średniego BER: skala od 0 do odczytu losowego, wyższe wartości w kolorze krańcowym.

    Sygnatura wspólna z pozostałymi wykresami scenariuszy; mapa ciepła nie używa kolorów wtyczek.
    """
    metric = scenario.metrics[0]
    axis = figure.subplots()
    rows = list(dict.fromkeys(table[PLUGIN_LABEL_COLUMN]))
    columns = list(dict.fromkeys(table.sort_values(["attack"], key=attack_rank, kind="stable")[ATTACK_LABEL_COLUMN]))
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
    axis.set_ylabel(SERIES_AXIS_TITLE)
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
    attacks = list(dict.fromkeys(rows.sort_values(["attack"], key=attack_rank, kind="stable")[ATTACK_LABEL_COLUMN]))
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
    try:
        reference: np.ndarray | None = reference_logo(manifest, layout.image)
    except (OSError, ValueError):
        reference = None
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


def _draw_timing(figure: Figure, table: pd.DataFrame, scenario: Scenario, workspace: Path) -> None:
    styles = _series_styles(table, workspace)
    axes = figure.subplots(1, 2)
    legend_added = False
    for axis, metric in zip(axes, scenario.metrics):
        legend_added = _draw_point_comparison_axis(axis, table, metric, styles, workspace) or legend_added
    if legend_added:
        axes[0].legend(fontsize=6.5)


def _fpr_pages(fpr_results: pd.DataFrame, results: pd.DataFrame, workspace: Path) -> list[Figure]:
    """Sekcja planu FPR (``gui.md`` §8): wykresy, tabela FPR z referencją dwumianową i ``TPR@FPR``."""
    if fpr_results.empty:
        return []
    tables = fpr_tables(fpr_results, results, workspace)
    pages = [
        _fpr_chart_page(tables, workspace),
        *_text_table_pages(
            TITLE_FPR_TABLE,
            with_plugin_names(format_fpr_summary(tables.summary), workspace),
            FPR_COLUMN_WIDTHS,
            FPR_TEXT_LEFT_COLUMNS,
            FPR_LEGEND,
        ),
    ]
    if not tables.tpr.empty:
        pages.extend(
            _text_table_pages(
                TITLE_TPR_AT_FPR,
                with_plugin_names(format_tpr_summary(tables.tpr), workspace),
                TPR_COLUMN_WIDTHS,
                FPR_TEXT_LEFT_COLUMNS,
                TPR_LEGEND,
            )
        )
    return pages


def _fpr_chart_page(tables: FprTables, workspace: Path) -> Figure:
    figure = _chart_figure(A4_LANDSCAPE)
    counts = tables.summary[SUMMARY_COUNT_COLUMN].astype(int)
    chips = [
        "Metryki: BER, FPR",
        f"Algorytmy: {_plugin_list(tables.summary['plugin'], workspace)}",
        f"n = {counts.min()}" if counts.min() == counts.max() else f"n = {counts.min()}–{counts.max()}",
        f"τ = {metrics.BER_MAX_ATTACKED}",
        f"α = {metrics.FPR_TARGET:.1%}",
    ]
    figure.suptitle(f"{TITLE_FPR}\n{' · '.join(chips)}", fontsize=12, x=0.02, ha="left")
    distribution_axis, curve_axis = figure.subplots(1, 2)
    styles = _series_styles(tables.summary, workspace)
    _draw_fpr_distribution(distribution_axis, tables, styles)
    _draw_fpr_curve(curve_axis, tables, styles)
    return figure


def _draw_fpr_distribution(axis: Axes, tables: FprTables, styles: Mapping[str, Mapping[str, Any]]) -> None:
    """Rozkład BER bez osadzenia: pudełko i punkty obrazów na wariant wtyczki, linie progu τ i odczytu losowego."""
    labels = list(styles)
    values = [tables.rows.loc[tables.rows[PLUGIN_LABEL_COLUMN] == label, "ber"].to_numpy(dtype=float) for label in labels]
    axis.boxplot(values, positions=range(len(labels)), widths=0.5, showfliers=False, medianprops={"color": "black"})
    for position, (label, points) in enumerate(zip(labels, values)):
        offsets = np.linspace(-FPR_JITTER_WIDTH / 2, FPR_JITTER_WIDTH / 2, len(points)) if len(points) > 1 else np.zeros(1)
        axis.scatter(position + offsets, points, s=10, color=styles[label]["color"], zorder=3)
    axis.set_xticks(range(len(labels)), labels, rotation=30, ha="right")
    _finish_axis(axis, "ber", SERIES_AXIS_TITLE, thresholds=ATTACKED_BER_THRESHOLDS)
    axis.set_ylabel("BER (obrazy nieznakowane)")
    highest = max(float(tables.rows["ber"].max()), metrics.RANDOM_GUESS_BER)
    axis.set_ylim(0.0, highest + FPR_AXIS_MARGIN)


def _draw_fpr_curve(axis: Axes, tables: FprTables, styles: Mapping[str, Mapping[str, Any]]) -> None:
    """Empiryczna krzywa ``FPR(τ)`` wariantów i referencja dwumianowa dla każdej pojemności ``K``."""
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


def _finish_axis(axis: Axes, metric: str, x_title: str, thresholds: Sequence[Threshold] | None = None) -> None:
    """Progi ``passed`` z opisami (domyślnie ``METRIC_THRESHOLDS``), linia odczytu losowego dla BER i tytuły osi."""
    for threshold in METRIC_THRESHOLDS.get(metric, ()) if thresholds is None else thresholds:
        _labelled_hline(axis, threshold.value, threshold.label, THRESHOLD_LINE_STYLE)
    if metric == RANDOM_GUESS_METRIC:
        _labelled_hline(axis, metrics.RANDOM_GUESS_BER, RANDOM_GUESS_LABEL, RANDOM_GUESS_LINE_STYLE)
    axis.set_ylabel(METRIC_AXIS_TITLES[metric])
    axis.set_xlabel(x_title)


def _labelled_hline(axis: Axes, value: float, label: str, style: Mapping[str, Any]) -> None:
    """Pozioma linia z opisem przy lewej krawędzi osi (jak adnotacja ``top left`` linii w Analysis)."""
    axis.axhline(value, **style)
    axis.annotate(
        label,
        xy=(0.0, value),
        xycoords=axis.get_yaxis_transform(),
        xytext=(2, 1),
        textcoords="offset points",
        fontsize=THRESHOLD_LABEL_SIZE,
        color=style["color"],
        va="bottom",
    )


def _labelled_vline(axis: Axes, threshold: Threshold) -> None:
    """Pionowa linia progu z opisem przy górnej krawędzi osi (próg PSNR wykresu kompromisu)."""
    axis.axvline(threshold.value, **THRESHOLD_LINE_STYLE)
    axis.annotate(
        threshold.label,
        xy=(threshold.value, 1.0),
        xycoords=axis.get_xaxis_transform(),
        xytext=(2, -2),
        textcoords="offset points",
        fontsize=THRESHOLD_LABEL_SIZE,
        color=THRESHOLD_LINE_STYLE["color"],
        va="top",
    )


def _add_footers(pages: Sequence[Figure], session_name: str) -> None:
    for number, page in enumerate(pages, start=1):
        page.text(0.98, 0.01, f"WATERapp · sesja {session_name} · strona {number}/{len(pages)}", ha="right", fontsize=7, color="gray")
