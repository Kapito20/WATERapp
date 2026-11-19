"""Scenariusze analizy wyników i raport PDF sesji.

Specyfikacja: ``02_ARCHITECTURE.md`` §3 (raport zbiorczy, raport PDF) oraz ``agents/prompts/gui.md`` §8
(scenariusze). ``detect_scenarios`` wykrywa scenariusze w ``results.csv``, ``scenario_table`` podaje
wartości wykresu według reguły grupowania raportu zbiorczego (``metrics.summarize_results``),
a ``export_pdf`` składa raport PDF dowolnego slotu sesji (``matplotlib`` bez ``pyplot``).
Moduł wyłącznie czyta sesję.

Koszt czasowy liczony jest z wierszy ``attack = none``: każde osadzenie występuje w nich
dokładnie raz, a w wierszach z atakiem ten sam czas ``embed()`` jest powtórzony.
"""

import io
import json
import textwrap
from collections.abc import Callable, Iterable, Mapping, Sequence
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
from matplotlib.patches import Patch

from core import attack_mgr, engine, image_mgr, metrics, payload_mgr, storage_mgr
from core.metrics import METRIC_DECIMALS, NO_ATTACK, SUMMARY_COUNT_COLUMN, SUMMARY_GROUP_COLUMNS, SUMMARY_VALUE_COLUMNS

SCENARIO_QUALITY: str = "quality"
SCENARIO_ROBUSTNESS: str = "robustness"
SCENARIO_ATTACK_PARAM: str = "attack_param"
SCENARIO_PLUGIN_PARAM: str = "plugin_param"
SCENARIO_TIMING: str = "timing"
SCENARIO_PASS_MATRIX: str = "pass_matrix"

SCENARIO_METRICS: Mapping[str, tuple[str, ...]] = MappingProxyType(
    {
        SCENARIO_QUALITY: ("psnr", "ssim"),
        SCENARIO_ROBUSTNESS: ("ber", "ncc"),
        SCENARIO_ATTACK_PARAM: ("ber", "ncc"),
        SCENARIO_PLUGIN_PARAM: ("psnr", "ssim", "ber", "ncc"),
        SCENARIO_TIMING: ("embed_time_s", "extract_time_s"),
        SCENARIO_PASS_MATRIX: ("passed",),
    }
)
"""Metryki prezentowane w scenariuszu (kolumny ``<metryka>_mean`` i ``<metryka>_std`` tabeli)."""

MIN_SWEEP_VALUES: int = 3
VALUE_COLUMN: str = "value"
PASSED_SHARE_COLUMN: str = "passed_share"
PLUGIN_LABEL_COLUMN: str = "plugin_label"
ATTACK_LABEL_COLUMN: str = "attack_label"
MEAN_SUFFIX: str = "_mean"
STD_SUFFIX: str = "_std"
MISSING_VALUE: str = "—"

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
THRESHOLD_LINE_STYLE: Mapping[str, Any] = MappingProxyType({"linestyle": "--", "color": "gray", "linewidth": 0.8})

METRIC_AXIS_TITLES: Mapping[str, str] = MappingProxyType(
    {
        "psnr": "PSNR [dB]",
        "ssim": "SSIM",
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
SUMMARY_FONT_SIZE: float = 6.0
SUMMARY_CHAR_WIDTH_PT: float = 3.8
SUMMARY_TABLE_BOX: tuple[float, float, float, float] = (0.03, 0.06, 0.94, 0.86)
SUMMARY_COLUMN_WIDTHS: Mapping[str, float] = MappingProxyType(
    {
        "plugin": 0.05,
        "params": 0.16,
        "profile": 0.03,
        "payload": 0.075,
        "attack": 0.07,
        "attack_params": 0.12,
        SUMMARY_COUNT_COLUMN: 0.025,
        "psnr": 0.078,
        "ssim": 0.078,
        "ber": 0.078,
        "ncc": 0.078,
        "embed_time_s": 0.079,
        "extract_time_s": 0.079,
    }
)
"""Szerokość kolumny tabeli raportu zbiorczego jako ułamek szerokości tabeli (suma 1)."""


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


def detect_scenarios(results: pd.DataFrame) -> list[Scenario]:
    """Scenariusze analizy w kolejności tabeli ``gui.md`` §8.

    Jakość osadzenia i koszt czasowy wymagają wierszy ``none``; odporność – jeden scenariusz
    na nazwę ataku (kaskada to jedna nazwa z ``+``); przebieg parametru ataku – trójka
    wtyczka × atak pojedynczy × parametr z co najmniej ``MIN_SWEEP_VALUES`` wartościami
    przy stałych pozostałych parametrach ataku; przebieg parametru wtyczki – para
    wtyczka × parametr z co najmniej ``MIN_SWEEP_VALUES`` wartościami przy stałych
    pozostałych parametrach; macierz zaliczeń – co najmniej jeden atak poza ``none``.
    """
    if results.empty:
        return []
    attacks = _ordered_attacks(results["attack"].unique())
    attacked = [attack for attack in attacks if attack != NO_ATTACK]
    has_baseline = NO_ATTACK in attacks
    scenarios: list[Scenario] = []
    if has_baseline:
        scenarios.append(Scenario(SCENARIO_QUALITY, "Niewidoczność wtyczek: PSNR i SSIM"))
    scenarios.extend(Scenario(SCENARIO_ROBUSTNESS, f"Wpływ algorytmu na odporność na {attack}", attack=attack) for attack in attacked)
    scenarios.extend(_attack_param_scenarios(results, attacked))
    scenarios.extend(_plugin_param_scenarios(results))
    if has_baseline:
        scenarios.append(Scenario(SCENARIO_TIMING, "Koszt obliczeniowy wtyczek"))
    if attacked:
        scenarios.append(Scenario(SCENARIO_PASS_MATRIX, "Zaliczenia: wtyczka × atak"))
    return scenarios


def scenario_table(results: pd.DataFrame, scenario: Scenario) -> pd.DataFrame:
    """Wartości wykresu scenariusza: grupy raportu zbiorczego z etykietami wtyczki i ataku.

    Grupowanie po ``plugin, params, profile, payload, attack, attack_params``
    (``02_ARCHITECTURE.md`` §3); dla każdej metryki scenariusza średnia (``_mean``),
    odchylenie próbkowe (``_std``) i liczebność ``n``. Przebiegi parametru mają kolumnę
    ``value``, a macierz zaliczeń – ``passed_share`` (udział ``passed = tak``).

    Raises:
        ValueError: Nieznany rodzaj scenariusza.
    """
    builders: Mapping[str, Callable[[pd.DataFrame, Scenario], pd.DataFrame]] = {
        SCENARIO_QUALITY: _baseline_table,
        SCENARIO_ROBUSTNESS: _robustness_table,
        SCENARIO_ATTACK_PARAM: _attack_param_table,
        SCENARIO_PLUGIN_PARAM: _plugin_param_table,
        SCENARIO_TIMING: _baseline_table,
        SCENARIO_PASS_MATRIX: _pass_matrix_table,
    }
    if scenario.kind not in builders:
        raise ValueError(f"Nieznany rodzaj scenariusza {scenario.kind!r}; dozwolone: {sorted(builders)}.")
    return builders[scenario.kind](results, scenario)


def export_pdf(session: str | Path) -> bytes:
    """Raport PDF sesji (dowolny slot) jako bajty; sesja pozostaje bez zmian.

    Strony A4: metadane i środowisko, progi ``passed``, obrazy etapów pierwszego obrazu
    (do ``MAX_STAGE_BRANCHES`` gałęzi), raport zbiorczy i wykres każdego scenariusza.

    Raises:
        FileNotFoundError: Sesja nie ma ``manifest.json``.
    """
    session_dir = Path(session)
    manifest = storage_mgr.read_manifest(session_dir)
    results = _read_optional_results(session_dir)
    buffer = io.BytesIO()
    with matplotlib.rc_context(dict(PDF_RC_PARAMS)):
        pages = [
            _metadata_page(session_dir, manifest),
            _thresholds_page(),
            *_stage_pages(session_dir, manifest),
            *_summary_pages(results),
            *(_scenario_page(results, scenario) for scenario in detect_scenarios(results)),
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
    names = attack.split(storage_mgr.CASCADE_SEPARATOR)
    steps = json.loads(attack_params)
    return " + ".join(f"{name}({_format_params(params)})" for name, params in zip(names, steps))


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
                title = f"PSNR i BER w funkcji {plugin}.{param}{_fixed_suffix(fixed)}"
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


def _baseline_table(results: pd.DataFrame, scenario: Scenario) -> pd.DataFrame:
    return _summary_table(results, results["attack"] == NO_ATTACK, scenario)


def _robustness_table(results: pd.DataFrame, scenario: Scenario) -> pd.DataFrame:
    return _summary_table(results, results["attack"] == scenario.attack, scenario)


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


def _pass_matrix_table(results: pd.DataFrame, scenario: Scenario) -> pd.DataFrame:
    passed = results.assign(passed=results["passed"].map(_is_true))
    grouped = passed.groupby(list(SUMMARY_GROUP_COLUMNS), sort=True, dropna=False)["passed"]
    table = pd.DataFrame({PASSED_SHARE_COLUMN: grouped.mean(), SUMMARY_COUNT_COLUMN: grouped.size()}).reset_index()
    labelled = _with_labels(table, results)
    columns = [*SUMMARY_GROUP_COLUMNS, PLUGIN_LABEL_COLUMN, ATTACK_LABEL_COLUMN, PASSED_SHARE_COLUMN, SUMMARY_COUNT_COLUMN]
    return _sorted(labelled, ("plugin", "params", "attack", "attack_params"))[columns]


def _summary_table(
    results: pd.DataFrame,
    mask: pd.Series,
    scenario: Scenario,
    value_of: Callable[[pd.Series], Any] | None = None,
    sort_order: Sequence[str] = ("plugin", "params", "attack", "attack_params"),
) -> pd.DataFrame:
    metric_columns = [f"{metric}{suffix}" for metric in scenario.metrics for suffix in (MEAN_SUFFIX, STD_SUFFIX)]
    value_columns = [VALUE_COLUMN] if value_of is not None else []
    columns = [*SUMMARY_GROUP_COLUMNS, PLUGIN_LABEL_COLUMN, ATTACK_LABEL_COLUMN, *value_columns, *metric_columns, SUMMARY_COUNT_COLUMN]
    rows = results[mask]
    if rows.empty:
        return pd.DataFrame(columns=columns)
    table = _with_labels(metrics.summarize_results(rows), results)
    if value_of is not None:
        table[VALUE_COLUMN] = table.apply(value_of, axis=1)
    return _sorted(table, sort_order)[columns]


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
                f"„{MISSING_VALUE}” – odchylenie nieokreślone dla n = 1.",
                "Wykresy scenariuszy: słupki błędów = odchylenie standardowe; linie przerywane = progi.",
                "Koszt czasowy liczony z wierszy none (każde osadzenie mierzone raz).",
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
    header = list(text.columns)
    rows = [[_wrap_cell(column, value) for column, value in zip(header, row)] for row in text.itertuples(index=False)]
    chunks = _paginate(rows)
    return [
        _table_page(f"Raport zbiorczy: średnia ± odchylenie standardowe (n) – część {index + 1}/{len(chunks)}", header, chunk)
        for index, chunk in enumerate(chunks)
    ]


def _wrap_cell(column: str, value: str) -> list[str]:
    table_width_pt = A4_LANDSCAPE[0] * POINTS_PER_INCH * SUMMARY_TABLE_BOX[2]
    characters = int(SUMMARY_COLUMN_WIDTHS[column] * table_width_pt / SUMMARY_CHAR_WIDTH_PT)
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


def _table_page(title: str, header: Sequence[str], rows: Sequence[Sequence[Sequence[str]]]) -> Figure:
    figure = Figure(figsize=A4_LANDSCAPE)
    figure.text(0.03, 0.95, title, fontsize=12, weight="bold")
    axis = figure.add_axes(SUMMARY_TABLE_BOX)
    axis.set_axis_off()
    axis.set_xlim(0, 1)
    axis.set_ylim(0, 1)
    line_height = 1.0 / (SUMMARY_LINES_PER_PAGE + 2 + SUMMARY_ROW_PADDING)
    lefts = np.cumsum([0.0, *(SUMMARY_COLUMN_WIDTHS[column] for column in header)])
    top = 1.0
    _draw_table_row(axis, header, [[column] for column in header], lefts, top, line_height, weight="bold")
    top -= (1 + SUMMARY_ROW_PADDING) * line_height
    axis.plot([0, 1], [top, top], color="black", linewidth=0.6)
    for index, row in enumerate(rows):
        height = _row_lines(row) * line_height
        if index % 2:
            axis.fill_between([0, 1], top - height, top, color="#eeeeee", linewidth=0)
        _draw_table_row(axis, header, row, lefts, top, line_height)
        top -= height
    return figure


def _draw_table_row(
    axis: Axes,
    header: Sequence[str],
    cells: Sequence[Sequence[str]],
    lefts: np.ndarray,
    top: float,
    line_height: float,
    weight: str = "normal",
) -> None:
    for index, (column, lines) in enumerate(zip(header, cells)):
        numeric = column == SUMMARY_COUNT_COLUMN or column in SUMMARY_VALUE_COLUMNS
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


def _scenario_page(results: pd.DataFrame, scenario: Scenario) -> Figure:
    table = scenario_table(results, scenario)
    figure = _chart_figure(A4_LANDSCAPE)
    figure.suptitle(f"{scenario.title}\n{_scenario_chips(scenario, table)}", fontsize=12, x=0.02, ha="left")
    drawers: Mapping[str, Callable[[Figure, pd.DataFrame, Scenario], None]] = {
        SCENARIO_QUALITY: _draw_quality,
        SCENARIO_ROBUSTNESS: _draw_robustness,
        SCENARIO_ATTACK_PARAM: _draw_attack_param,
        SCENARIO_PLUGIN_PARAM: _draw_plugin_param,
        SCENARIO_TIMING: _draw_timing,
        SCENARIO_PASS_MATRIX: _draw_pass_matrix,
    }
    drawers[scenario.kind](figure, table, scenario)
    return figure


def _chart_figure(size: tuple[float, float]) -> Figure:
    figure = Figure(figsize=size, layout="constrained")
    figure.get_layout_engine().set(rect=(0, FOOTER_HEIGHT, 1, 1 - FOOTER_HEIGHT))
    return figure


def _scenario_chips(scenario: Scenario, table: pd.DataFrame) -> str:
    metric_names = ", ".join(METRIC_AXIS_TITLES.get(metric, metric) for metric in scenario.metrics)
    plugins = ", ".join(plugin_order(table["plugin"]))
    counts = table[SUMMARY_COUNT_COLUMN].astype(int)
    count_text = f"{counts.min()}" if counts.min() == counts.max() else f"{counts.min()}–{counts.max()}"
    return f"Metryki: {metric_names} · Wtyczki: {plugins} · n = {count_text}"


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


def _draw_quality(figure: Figure, table: pd.DataFrame, scenario: Scenario) -> None:
    styles = _series_styles(table)
    labels = list(table[PLUGIN_LABEL_COLUMN])
    for axis, metric in zip(figure.subplots(1, 2), scenario.metrics):
        axis.bar(
            labels,
            table[f"{metric}{MEAN_SUFFIX}"],
            yerr=table[f"{metric}{STD_SUFFIX}"].fillna(0),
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
            yerr=series[f"{metric}{STD_SUFFIX}"].fillna(0),
            color=style["color"],
            hatch=style["hatch"],
            capsize=2,
            label=label,
        )
    axis.set_xticks(range(len(categories)), categories, rotation=30, ha="right")


def _draw_attack_param(figure: Figure, table: pd.DataFrame, scenario: Scenario) -> None:
    styles = _series_styles(table)
    for axis, metric in zip(figure.subplots(1, 2), scenario.metrics):
        for label, style in styles.items():
            series = table[table[PLUGIN_LABEL_COLUMN] == label]
            _line(axis, series, metric, label, color=style["color"], marker=style["marker"])
        _finish_axis(axis, metric, f"{scenario.attack}.{scenario.param}")
    figure.axes[0].legend(fontsize=7)


def _draw_plugin_param(figure: Figure, table: pd.DataFrame, scenario: Scenario) -> None:
    quality_axis, robustness_axis = figure.subplots(1, 2)
    baseline = table[table["attack"] == NO_ATTACK]
    _line(quality_axis, baseline, "psnr", NO_ATTACK, color=plugin_color(str(scenario.plugin)), marker="o")
    _finish_axis(quality_axis, "psnr", f"{scenario.plugin}.{scenario.param}")
    for label in dict.fromkeys(table[ATTACK_LABEL_COLUMN]):
        _line(robustness_axis, table[table[ATTACK_LABEL_COLUMN] == label], "ber", label, marker="o")
    _finish_axis(robustness_axis, "ber", f"{scenario.plugin}.{scenario.param}")
    robustness_axis.legend(fontsize=7)


def _line(axis: Axes, series: pd.DataFrame, metric: str, label: str, **style: Any) -> None:
    values = list(series[VALUE_COLUMN])
    positions = values if all(isinstance(value, int | float) and not isinstance(value, bool) for value in values) else [str(value) for value in values]
    axis.errorbar(
        positions,
        series[f"{metric}{MEAN_SUFFIX}"],
        yerr=series[f"{metric}{STD_SUFFIX}"].fillna(0),
        capsize=3,
        label=label,
        **style,
    )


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
            yerr=table[f"{metric}{STD_SUFFIX}"].fillna(0),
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


def _draw_pass_matrix(figure: Figure, table: pd.DataFrame, scenario: Scenario) -> None:
    axis = figure.subplots()
    rows = list(dict.fromkeys(table[PLUGIN_LABEL_COLUMN]))
    columns = list(dict.fromkeys(table.sort_values(["attack"], key=_attack_rank_key, kind="stable")[ATTACK_LABEL_COLUMN]))
    matrix = table.pivot_table(index=PLUGIN_LABEL_COLUMN, columns=ATTACK_LABEL_COLUMN, values=PASSED_SHARE_COLUMN).reindex(
        index=rows, columns=columns
    )
    image = axis.imshow(matrix.to_numpy(dtype=float), cmap="RdYlGn", vmin=0.0, vmax=1.0, aspect="auto")
    for row_index, column_index in np.ndindex(matrix.shape):
        value = matrix.iat[row_index, column_index]
        axis.text(column_index, row_index, MISSING_VALUE if pd.isna(value) else f"{value:.2f}", ha="center", va="center", fontsize=7)
    axis.set_xticks(range(len(columns)), columns, rotation=30, ha="right")
    axis.set_yticks(range(len(rows)), rows)
    axis.set_xlabel("Wariant ataku")
    axis.set_ylabel("Wtyczka")
    figure.colorbar(image, ax=axis, label="Udział passed = tak")


def _attack_rank_key(column: pd.Series) -> pd.Series:
    ranks = {attack: rank for rank, attack in enumerate(_ordered_attacks(column.unique()))}
    return column.map(ranks)


def _finish_axis(axis: Axes, metric: str, x_title: str) -> None:
    for threshold in METRIC_THRESHOLDS.get(metric, ()):
        axis.axhline(threshold, **THRESHOLD_LINE_STYLE)
    axis.set_ylabel(METRIC_AXIS_TITLES[metric])
    axis.set_xlabel(x_title)


def _add_footers(pages: Sequence[Figure], session_name: str) -> None:
    for number, page in enumerate(pages, start=1):
        page.text(0.98, 0.01, f"WATERapp · sesja {session_name} · strona {number}/{len(pages)}", ha="right", fontsize=7, color="gray")
