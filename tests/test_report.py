"""Testy raportów: scenariusze analizy, tabele scenariuszy i raport PDF sesji."""

import ast
import functools
import itertools
import json
import logging
import math
import re
import shutil
import sys
import textwrap
import warnings
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.backend_bases import RendererBase
from matplotlib.collections import PolyCollection
from matplotlib.colors import to_hex, to_rgb
from matplotlib.figure import Figure
from matplotlib.text import Annotation, Text
from scipy import stats
from skimage.color import deltaE_ciede2000, rgb2lab
from typer.testing import CliRunner

from cli import cli_app
from core import engine, metrics, payload_mgr, report_mgr, storage_mgr

PROJECT_ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_IMAGE = PROJECT_ROOT / "src" / "example.png"
POLISH_SESSION_NAME = "zażółć_gęślą_jaźń"
PAGE_PATTERN = re.compile(rb"/Type\s*/Page[^s]")

IMAGES: tuple[str, ...] = ("img1.png", "img2.png")
PLUGIN_VARIANTS: list[tuple[str, dict[str, Any], float]] = [
    ("dct", {"quant_scale": 0.5, "seed": 42}, 0.03),
    ("dct", {"quant_scale": 1.0, "seed": 42}, 0.02),
    ("dct", {"quant_scale": 1.5, "seed": 42}, 0.01),
    ("lsb", {"step": 5}, 0.0),
]
ATTACK_VARIANTS: list[tuple[str, list[dict[str, Any]], float]] = [
    ("none", [], 0.0),
    ("jpeg", [{"quality": 30}], 0.30),
    ("jpeg", [{"quality": 50}], 0.20),
    ("jpeg", [{"quality": 70}], 0.125),
    ("gaussian_noise", [{"seed": 42, "sigma": 5.0}], 0.05),
    ("jpeg+gaussian_noise", [{"quality": 50}, {"seed": 42, "sigma": 5.0}], 0.40),
]


def _result_row(image_index: int, plugin: str, params: dict[str, Any], plugin_offset: float, attack: str, attack_params: list[dict[str, Any]], level: float) -> dict[str, Any]:
    """Wiersz ``results.csv``: obraz o indeksie 1 ma PSNR wyższy o 1 dB i BER wyższy o 0,02.

    PSNR po ataku maleje z siłą ataku (``level``); dla ``none`` jest pusty. ``passed`` wiersza
    z atakiem uwzględnia status wiersza ``none`` tej samej gałęzi, jak w ``engine.evaluate()``.
    """
    psnr = (50.0 if plugin == "lsb" else 40.0 + 10.0 * params["quant_scale"]) + image_index
    ssim = 0.99 - 0.01 * image_index
    ber = level + plugin_offset + 0.02 * image_index
    ncc = 1.0 - ber
    attacked = attack != metrics.NO_ATTACK
    baseline_passed = (
        _result_row(image_index, plugin, params, plugin_offset, *ATTACK_VARIANTS[0])["passed"] if attacked else None
    )
    return {
        "image": IMAGES[image_index],
        "plugin": plugin,
        "params": storage_mgr.canonical_json(params),
        "profile": "A",
        "payload": "random:seed=42",
        "attack": attack,
        "attack_params": storage_mgr.canonical_json(attack_params),
        "capacity_bits": 1024,
        "bpp": 1024 / 512**2,
        "psnr": psnr,
        "ssim": ssim,
        "attack_psnr": 45.0 - 50.0 * level + image_index if attacked else math.nan,
        "attack_ssim": 0.95 - level if attacked else math.nan,
        "ber": ber,
        "ncc": ncc,
        "embed_time_s": 0.01 + 0.002 * image_index,
        "extract_time_s": 0.005,
        "passed": metrics.evaluate_thresholds(psnr, ssim, ber, ncc, attack, baseline_passed).passed,
    }


def _synthetic_results() -> pd.DataFrame:
    rows = [
        _result_row(image_index, plugin, params, offset, attack, attack_params, level)
        for image_index in range(len(IMAGES))
        for plugin, params, offset in PLUGIN_VARIANTS
        for attack, attack_params, level in ATTACK_VARIANTS
    ]
    return pd.DataFrame(rows, columns=list(storage_mgr.RESULT_COLUMNS))


@pytest.fixture(scope="module")
def results() -> pd.DataFrame:
    """Syntetyczny ``results.csv``: 2 obrazy × 4 warianty wtyczek × 6 wariantów ataku."""
    return _synthetic_results()


def _scenario(results: pd.DataFrame, kind: str, **identity: Any) -> report_mgr.Scenario:
    matches = [
        scenario
        for scenario in report_mgr.detect_scenarios(results)
        if scenario.kind == kind and all(getattr(scenario, name) == value for name, value in identity.items())
    ]
    assert len(matches) == 1
    return matches[0]


def _row(table: pd.DataFrame, **values: Any) -> pd.Series:
    mask = np.logical_and.reduce([table[column] == value for column, value in values.items()])
    assert mask.sum() == 1
    return table[mask].iloc[0]


def test_detect_scenarios_in_table_order(results: pd.DataFrame) -> None:
    scenarios = report_mgr.detect_scenarios(results)

    assert [(scenario.kind, scenario.plugin, scenario.attack, scenario.param) for scenario in scenarios] == [
        (report_mgr.SCENARIO_QUALITY, None, None, None),
        (report_mgr.SCENARIO_ROBUSTNESS, None, "jpeg", None),
        (report_mgr.SCENARIO_ROBUSTNESS, None, "gaussian_noise", None),
        (report_mgr.SCENARIO_ROBUSTNESS, None, "jpeg+gaussian_noise", None),
        (report_mgr.SCENARIO_DEGRADATION, None, None, None),
        (report_mgr.SCENARIO_TRADEOFF, None, None, None),
        (report_mgr.SCENARIO_ATTACK_PARAM, None, "jpeg", "quality"),
        (report_mgr.SCENARIO_ATTACK_PARAM, "dct", "jpeg", "quality"),
        (report_mgr.SCENARIO_ATTACK_PARAM, "lsb", "jpeg", "quality"),
        (report_mgr.SCENARIO_PLUGIN_PARAM, "dct", None, "quant_scale"),
        (report_mgr.SCENARIO_BER_MATRIX, None, None, None),
        (report_mgr.SCENARIO_MARKS, None, None, None),
        (report_mgr.SCENARIO_TIMING, None, None, None),
    ]
    assert scenarios[1].title == "Odporność znakowania na jpeg"
    assert scenarios[4].title == "Odporność a degradacja obrazu po ataku"
    assert scenarios[5].title == "Kompromis niewidoczność–odporność"
    assert scenarios[6].title == "Wpływ parametru jpeg.quality na BER i NCC wszystkich algorytmów"
    assert scenarios[7].title == "BER, NCC i PSNR po ataku w funkcji jpeg.quality – DCT-RDH"
    assert report_mgr.scenario_title(scenarios[7], "ncc") == "NCC i PSNR po ataku w funkcji jpeg.quality – DCT-RDH"
    assert report_mgr.scenario_title(scenarios[1], "ncc") == scenarios[1].title
    assert scenarios[9].title == "PSNR, SSIM, BER i NCC w funkcji quant_scale – DCT-RDH (seed=42)"
    assert scenarios[9].fixed_params == '{"seed": 42}'
    assert scenarios[10].title == "Średni BER: algorytm × atak"
    assert scenarios[11].title == "Znaki odzyskane: algorytm × atak"


def test_degradation_requires_attack_quality_values(results: pd.DataFrame) -> None:
    older_session = results.assign(attack_psnr=math.nan, attack_ssim=math.nan)

    kinds = {scenario.kind for scenario in report_mgr.detect_scenarios(older_session)}

    assert report_mgr.SCENARIO_DEGRADATION not in kinds
    assert report_mgr.SCENARIO_TRADEOFF in kinds


def test_sweeps_require_three_values(results: pd.DataFrame) -> None:
    reduced = results[~results["attack_params"].str.contains('"quality": 70') & ~results["params"].str.contains('"quant_scale": 1.5')]

    kinds = {scenario.kind for scenario in report_mgr.detect_scenarios(reduced)}

    assert report_mgr.SCENARIO_ATTACK_PARAM not in kinds
    assert report_mgr.SCENARIO_PLUGIN_PARAM not in kinds


def test_attack_sweep_requires_constant_other_params() -> None:
    rows = [
        _result_row(image_index, "lsb", {"step": 5}, 0.0, "gaussian_noise", [{"seed": seed, "sigma": sigma}], 0.05)
        for image_index in range(len(IMAGES))
        for seed, sigma in ((1, 1.0), (2, 2.0), (3, 3.0))
    ]
    varying_seed = pd.DataFrame(rows, columns=list(storage_mgr.RESULT_COLUMNS))

    kinds = [scenario.kind for scenario in report_mgr.detect_scenarios(varying_seed)]

    assert report_mgr.SCENARIO_ATTACK_PARAM not in kinds


def test_no_scenarios_for_empty_results() -> None:
    assert report_mgr.detect_scenarios(pd.DataFrame(columns=list(storage_mgr.RESULT_COLUMNS))) == []


def test_quality_table_has_one_row_per_plugin_variant(results: pd.DataFrame) -> None:
    table = report_mgr.scenario_table(results, _scenario(results, report_mgr.SCENARIO_QUALITY))

    assert list(table[report_mgr.PLUGIN_LABEL_COLUMN]) == [
        "DCT-RDH (quant_scale=0.5)",
        "DCT-RDH (quant_scale=1.0)",
        "DCT-RDH (quant_scale=1.5)",
        "LSB",
    ]
    lsb = _row(table, plugin="lsb")
    assert lsb["psnr_mean"] == pytest.approx(50.5)
    assert lsb["psnr_std"] == pytest.approx(np.std([50.0, 51.0], ddof=1))
    assert (lsb["psnr_ci_low"], lsb["psnr_ci_high"]) == pytest.approx(stats.t.interval(0.95, 1, loc=50.5, scale=0.5))
    assert lsb["n"] == 2


def test_robustness_table_groups_attack_variants(results: pd.DataFrame) -> None:
    table = report_mgr.scenario_table(results, _scenario(results, report_mgr.SCENARIO_ROBUSTNESS, attack="jpeg"))

    assert len(table) == 12
    lsb_variants = table[table["plugin"] == "lsb"]
    assert list(lsb_variants[report_mgr.ATTACK_LABEL_COLUMN]) == ["jpeg(quality=30)", "jpeg(quality=50)", "jpeg(quality=70)"]
    row = _row(table, plugin="lsb", attack_params='[{"quality": 30}]')
    assert row["ber_mean"] == pytest.approx(0.31)
    assert row["ber_std"] == pytest.approx(np.std([0.30, 0.32], ddof=1))
    assert row["ber_min"] == pytest.approx(0.30)
    assert row["ber_max"] == pytest.approx(0.32)
    assert row["ncc_mean"] == pytest.approx(0.69)
    assert row["ncc_min"] == pytest.approx(0.68)
    assert row["n"] == 2


def test_whiskers_span_min_to_max_around_mean(results: pd.DataFrame) -> None:
    table = report_mgr.scenario_table(results, _scenario(results, report_mgr.SCENARIO_ROBUSTNESS, attack="jpeg"))
    row = _row(table, plugin="lsb", attack_params='[{"quality": 30}]')

    lower, upper = report_mgr.whiskers(table, "ber")

    assert lower[row.name] == pytest.approx(row["ber_mean"] - row["ber_min"])
    assert upper[row.name] == pytest.approx(row["ber_max"] - row["ber_mean"])
    assert (lower >= 0).all() and (upper >= 0).all()


def test_degradation_table_pairs_attack_psnr_with_ber(results: pd.DataFrame) -> None:
    table = report_mgr.scenario_table(results, _scenario(results, report_mgr.SCENARIO_DEGRADATION))

    assert len(table) == len(PLUGIN_VARIANTS) * (len(ATTACK_VARIANTS) - 1)
    assert set(table["attack"]) == {"jpeg", "gaussian_noise", "jpeg+gaussian_noise"}
    row = _row(table, plugin="lsb", attack_params='[{"quality": 30}]')
    assert row["attack_psnr_mean"] == pytest.approx(30.5)
    assert row["attack_psnr_min"] == pytest.approx(30.0)
    assert row["ber_mean"] == pytest.approx(0.31)
    assert row["ncc_max"] == pytest.approx(0.70)


def _category_levels() -> dict[str, list[float]]:
    levels: dict[str, list[float]] = {}
    for attack, _, level in ATTACK_VARIANTS:
        if attack != "none":
            levels.setdefault(attack, []).append(level)
    return levels


def test_tradeoff_table_weights_attack_categories_equally(results: pd.DataFrame) -> None:
    table = report_mgr.scenario_table(results, _scenario(results, report_mgr.SCENARIO_TRADEOFF))

    assert list(table[report_mgr.PLUGIN_LABEL_COLUMN]) == ["DCT-RDH (quant_scale=0.5)", "DCT-RDH (quant_scale=1.0)", "DCT-RDH (quant_scale=1.5)", "LSB"]
    lsb = _row(table, plugin="lsb")
    category_means = [np.mean(levels) + 0.01 for levels in _category_levels().values()]
    image_scores = [np.mean([np.mean(levels) + 0.02 * index for levels in _category_levels().values()]) for index in range(len(IMAGES))]
    pooled = np.mean([level for levels in _category_levels().values() for level in levels]) + 0.01
    assert lsb["psnr_mean"] == pytest.approx(50.5)
    assert lsb["psnr_min"] == pytest.approx(50.0)
    assert lsb["ber_mean"] == pytest.approx(np.mean(category_means))
    assert lsb["ber_mean"] != pytest.approx(pooled)
    assert lsb["ber_std"] == pytest.approx(np.std(image_scores, ddof=1))
    assert (lsb["ber_min"], lsb["ber_max"]) == pytest.approx((min(image_scores), max(image_scores)))
    assert (lsb["ber_attack_min"], lsb["ber_attack_max"]) == pytest.approx((min(category_means), max(category_means)))
    assert lsb["ber_attack_std"] == pytest.approx(np.std(category_means, ddof=1))
    assert lsb["n"] == len(IMAGES)
    assert lsb[report_mgr.ATTACK_COUNT_COLUMN] == len(category_means)
    half_width = stats.t.ppf(0.975, len(IMAGES) - 1) * np.std(image_scores, ddof=1) / np.sqrt(len(IMAGES))
    assert (lsb["ber_ci_low"], lsb["ber_ci_high"]) == pytest.approx((lsb["ber_mean"] - half_width, lsb["ber_mean"] + half_width))


def test_tradeoff_mean_is_not_dominated_by_many_variants_of_one_attack() -> None:
    jpeg_variants = [("jpeg", [{"quality": quality}], 0.40) for quality in range(10, 101, 10)]
    rows = [
        _result_row(image_index, "lsb", {"step": 5}, 0.0, attack, attack_params, level)
        for image_index in range(len(IMAGES))
        for attack, attack_params, level in [ATTACK_VARIANTS[0], *jpeg_variants, ("median", [{"kernel": 3}], 0.0)]
    ]
    unbalanced = pd.DataFrame(rows, columns=list(storage_mgr.RESULT_COLUMNS))

    lsb = report_mgr.scenario_table(unbalanced, _scenario(unbalanced, report_mgr.SCENARIO_TRADEOFF)).iloc[0]

    assert lsb["ber_mean"] == pytest.approx((0.40 + 0.0) / 2 + 0.01)
    assert unbalanced.loc[unbalanced["attack"] != "none", "ber"].mean() == pytest.approx(10 * 0.40 / 11 + 0.01)
    assert (lsb["ber_attack_min"], lsb["ber_attack_max"]) == pytest.approx((0.01, 0.41))
    assert lsb[report_mgr.ATTACK_COUNT_COLUMN] == 2
    assert lsb["n"] == len(IMAGES)


DL_ATTACK_VARIANTS: list[tuple[str, list[dict[str, Any]], float]] = [
    ("dl_regen", [{"quality": 1}], 0.45),
    ("dl_regen", [{"quality": 6}], 0.15),
    ("jpeg+dl_regen", [{"quality": 50}, {"quality": 3}], 0.35),
]


def _with_dl_rows(results: pd.DataFrame) -> pd.DataFrame:
    """Sesja ``results`` uzupełniona o ataki DL: dwa warianty ``dl_regen`` i kaskadę mieszaną ``jpeg+dl_regen``."""
    rows = [
        _result_row(image_index, plugin, params, offset, attack, attack_params, level)
        for image_index in range(len(IMAGES))
        for plugin, params, offset in PLUGIN_VARIANTS
        for attack, attack_params, level in DL_ATTACK_VARIANTS
    ]
    return pd.concat([results, pd.DataFrame(rows, columns=list(storage_mgr.RESULT_COLUMNS))], ignore_index=True)


def _classical_columns(table: pd.DataFrame) -> list[str]:
    return [column for column in table.columns if not column.startswith(report_mgr.DL_COLUMN_PREFIX)]


def test_tradeoff_classical_aggregate_equals_session_without_dl_rows(results: pd.DataFrame) -> None:
    with_dl = _with_dl_rows(results)
    scenario = _scenario(with_dl, report_mgr.SCENARIO_TRADEOFF)

    table = report_mgr.scenario_table(with_dl, scenario)
    classical_only = report_mgr.scenario_table(results, scenario)

    pd.testing.assert_frame_equal(table[_classical_columns(classical_only)], classical_only[_classical_columns(classical_only)])
    assert (classical_only[f"{report_mgr.DL_COLUMN_PREFIX}{report_mgr.ATTACK_COUNT_COLUMN}"] == 0).all()
    assert classical_only[f"{report_mgr.DL_COLUMN_PREFIX}ber_mean"].isna().all()
    assert _row(table, plugin="lsb")[report_mgr.ATTACK_COUNT_COLUMN] == len(_category_levels())


def test_tradeoff_dl_family_has_own_columns_and_takes_mixed_cascade(results: pd.DataFrame) -> None:
    with_dl = _with_dl_rows(results)

    lsb = _row(report_mgr.scenario_table(with_dl, _scenario(with_dl, report_mgr.SCENARIO_TRADEOFF)), plugin="lsb")

    mean_image_offset = 0.01
    category_means = [np.mean([0.45, 0.15]) + mean_image_offset, 0.35 + mean_image_offset]
    image_scores = [np.mean([np.mean([0.45, 0.15]), 0.35]) + 0.02 * index for index in range(len(IMAGES))]
    assert lsb["dl_ber_mean"] == pytest.approx(np.mean(category_means))
    assert lsb["dl_n_attacks"] == 2
    assert lsb["dl_n"] == len(IMAGES)
    assert (lsb["dl_ber_attack_min"], lsb["dl_ber_attack_max"]) == pytest.approx((min(category_means), max(category_means)))
    assert lsb["dl_ber_std"] == pytest.approx(np.std(image_scores, ddof=1))
    assert lsb["dl_ber_ci_low"] < lsb["dl_ber_mean"] < lsb["dl_ber_ci_high"]
    assert report_mgr.metric_of_column("dl_ber_attack_std") == "ber"


def test_tradeoff_families_give_one_row_per_variant_and_present_family(results: pd.DataFrame) -> None:
    with_dl = _with_dl_rows(results)
    table = report_mgr.scenario_table(with_dl, _scenario(with_dl, report_mgr.SCENARIO_TRADEOFF))

    families = report_mgr.tradeoff_families(table)
    classical_only = report_mgr.tradeoff_families(report_mgr.scenario_table(results, _scenario(results, report_mgr.SCENARIO_TRADEOFF)))

    assert list(families[report_mgr.FAMILY_COLUMN]) == ["classical"] * len(PLUGIN_VARIANTS) + ["dl"] * len(PLUGIN_VARIANTS)
    dl_lsb = _row(families, plugin="lsb", family="dl")
    assert dl_lsb["ber_mean"] == pytest.approx(_row(table, plugin="lsb")["dl_ber_mean"])
    assert dl_lsb[report_mgr.ATTACK_COUNT_COLUMN] == 2 and dl_lsb[report_mgr.FAMILY_LABEL_COLUMN] == "ataki DL"
    assert dl_lsb["psnr_mean"] == pytest.approx(_row(table, plugin="lsb")["psnr_mean"])
    assert not [column for column in families.columns if column.startswith(report_mgr.DL_COLUMN_PREFIX)]
    assert report_mgr.family_category_chips(families) == ["kategorie (ataki klasyczne) = 3", "kategorie (ataki DL) = 2"]
    assert set(classical_only[report_mgr.FAMILY_COLUMN]) == {"classical"}
    assert report_mgr.family_series_label("LSB", "dl") == "LSB · ataki DL"


def test_dl_only_session_has_tradeoff_with_dl_family_only(results: pd.DataFrame) -> None:
    dl_only = _with_dl_rows(results[results["attack"] == metrics.NO_ATTACK])

    table = report_mgr.scenario_table(dl_only, _scenario(dl_only, report_mgr.SCENARIO_TRADEOFF))

    assert len(table) == len(PLUGIN_VARIANTS)
    assert (table[report_mgr.ATTACK_COUNT_COLUMN] == 0).all() and table["ber_mean"].isna().all()
    assert set(report_mgr.tradeoff_families(table)[report_mgr.FAMILY_COLUMN]) == {"dl"}


def test_unknown_attack_name_stays_outside_family_aggregates(results: pd.DataFrame) -> None:
    unknown = results[results["attack"] == "gaussian_noise"].assign(attack="atak_spoza_rejestru", ber=0.5)
    extended = pd.concat([results, unknown], ignore_index=True)
    scenario = _scenario(extended, report_mgr.SCENARIO_TRADEOFF)

    table = report_mgr.scenario_table(extended, scenario)

    pd.testing.assert_frame_equal(table, report_mgr.scenario_table(results, scenario))
    assert "atak_spoza_rejestru" in {scenario.attack for scenario in report_mgr.detect_scenarios(extended)}


def test_cascade_label_joins_steps(results: pd.DataFrame) -> None:
    table = report_mgr.scenario_table(results, _scenario(results, report_mgr.SCENARIO_ROBUSTNESS, attack="jpeg+gaussian_noise"))

    assert set(table[report_mgr.ATTACK_LABEL_COLUMN]) == {"jpeg(quality=50) + gaussian_noise(seed=42, sigma=5.0)"}


def test_attack_param_table_has_values_per_plugin_variant(results: pd.DataFrame) -> None:
    table = report_mgr.scenario_table(results, _scenario(results, report_mgr.SCENARIO_ATTACK_PARAM, plugin="dct"))

    assert list(table[report_mgr.VALUE_COLUMN]) == [30, 50, 70] * 3
    row = _row(table, params='{"quant_scale": 1.0, "seed": 42}', value=50)
    assert row["ber_mean"] == pytest.approx(0.23)
    assert row["n"] == 2


def test_attack_param_table_has_attack_psnr(results: pd.DataFrame) -> None:
    table = report_mgr.scenario_table(results, _scenario(results, report_mgr.SCENARIO_ATTACK_PARAM, plugin="lsb"))

    assert list(table[report_mgr.VALUE_COLUMN]) == [30, 50, 70]
    assert list(table["attack_psnr_mean"]) == pytest.approx([30.5, 35.5, 39.25])


def test_plugin_param_table_has_psnr_ssim_ber_and_ncc_per_attack(results: pd.DataFrame) -> None:
    table = report_mgr.scenario_table(results, _scenario(results, report_mgr.SCENARIO_PLUGIN_PARAM, plugin="dct"))

    assert len(table) == 3 * len(ATTACK_VARIANTS)
    assert list(table[report_mgr.VALUE_COLUMN].drop_duplicates()) == [0.5, 1.0, 1.5]
    for metric in ("psnr", "ssim", "ber", "ncc"):
        assert {f"{metric}_mean", f"{metric}_min", f"{metric}_max"} <= set(table.columns)
    baseline = _row(table, value=1.0, attack="none")
    assert baseline["psnr_mean"] == pytest.approx(50.5)
    assert baseline["ssim_min"] == pytest.approx(0.98)
    jpeg = _row(table, value=1.5, attack_params='[{"quality": 30}]')
    assert jpeg["ber_mean"] == pytest.approx(0.32)
    assert jpeg["ncc_mean"] == pytest.approx(0.68)


def test_timing_table_uses_rows_without_attack(results: pd.DataFrame) -> None:
    table = report_mgr.scenario_table(results, _scenario(results, report_mgr.SCENARIO_TIMING))

    assert len(table) == len(PLUGIN_VARIANTS)
    lsb = _row(table, plugin="lsb")
    assert lsb["embed_time_s_mean"] == pytest.approx(0.011)
    assert lsb["extract_time_s_mean"] == pytest.approx(0.005)
    assert lsb["n"] == 2


def test_ber_matrix_table_has_mean_ber_and_passed_share(results: pd.DataFrame) -> None:
    table = report_mgr.scenario_table(results, _scenario(results, report_mgr.SCENARIO_BER_MATRIX))

    assert len(table) == len(PLUGIN_VARIANTS) * len(ATTACK_VARIANTS)
    lsb = _row(table, plugin="lsb", attack_params='[{"quality": 70}]')
    assert lsb["ber_mean"] == pytest.approx(0.135)
    assert lsb["ber_max"] == pytest.approx(0.145)
    assert _row(table, plugin="lsb", attack="none")["passed_share"] == pytest.approx(0.5)
    assert lsb["passed_share"] == pytest.approx(0.5)
    weak = _row(table, params='{"quant_scale": 1.5, "seed": 42}', attack_params='[{"quality": 70}]')
    assert weak["ber_mean"] == pytest.approx(0.145)
    assert weak["ber_max"] == pytest.approx(0.155)
    assert weak["passed_share"] == pytest.approx(0.5)
    assert weak["n"] == 2
    assert _row(table, plugin="lsb", attack="none")["ber_mean"] == pytest.approx(0.01)


def test_ber_matrix_passed_share_reads_csv_flags(results: pd.DataFrame) -> None:
    """Komórka ``passed`` jako tekst CSV (``true``/``False``) lub pusta (``NaN``) – pusta to ``nie``."""
    flags = results.copy()
    flags["passed"] = flags["passed"].astype(object)
    lsb_none = (flags["plugin"] == "lsb") & (flags["attack"] == metrics.NO_ATTACK)
    flags.loc[lsb_none, "passed"] = [" true ", math.nan]
    dct_none = (flags["params"] == '{"quant_scale": 1.5, "seed": 42}') & (flags["attack"] == metrics.NO_ATTACK)
    flags.loc[dct_none, "passed"] = ["TRUE", "False"]

    table = report_mgr.scenario_table(flags, _scenario(flags, report_mgr.SCENARIO_BER_MATRIX))

    assert _row(table, plugin="lsb", attack="none")["passed_share"] == pytest.approx(0.5)
    assert _row(table, params='{"quant_scale": 1.5, "seed": 42}', attack="none")["passed_share"] == pytest.approx(0.5)


def test_marks_table_has_one_row_per_result(results: pd.DataFrame) -> None:
    table = report_mgr.scenario_table(results, _scenario(results, report_mgr.SCENARIO_MARKS))

    assert len(table) == len(results)
    assert list(table["image"].drop_duplicates()) == list(IMAGES)
    row = _row(table, image="img2.png", plugin="lsb", attack_params='[{"quality": 30}]')
    assert row["ber"] == pytest.approx(0.32)
    assert row[report_mgr.ATTACK_LABEL_COLUMN] == "jpeg(quality=30)"


def test_select_results_keeps_none_rows_of_chosen_variants(results: pd.DataFrame) -> None:
    lsb = ("lsb", storage_mgr.canonical_json({"step": 5}))

    selected = report_mgr.select_results(results, [lsb], ["jpeg"])
    kinds = [(scenario.kind, scenario.attack) for scenario in report_mgr.detect_scenarios(selected)]

    assert len(selected) == len(IMAGES) * 4
    assert set(selected["plugin"]) == {"lsb"}
    assert set(selected["attack"]) == {"none", "jpeg"}
    assert (report_mgr.SCENARIO_ROBUSTNESS, "gaussian_noise") not in kinds
    assert (report_mgr.SCENARIO_QUALITY, None) in kinds
    assert report_mgr.select_results(results).equals(results)
    assert set(report_mgr.select_results(results, attacks=[])["attack"]) == {"none"}


def test_series_keys_and_attack_names_follow_registry_order(results: pd.DataFrame) -> None:
    quality = report_mgr.scenario_table(results, _scenario(results, report_mgr.SCENARIO_QUALITY))

    assert report_mgr.series_keys(results) == list(zip(quality["plugin"], quality["params"]))
    assert report_mgr.attack_names(results) == ["jpeg", "gaussian_noise", "jpeg+gaussian_noise"]
    assert report_mgr.series_labels(results)[("lsb", '{"step": 5}')] == "LSB"


def test_read_results_of_older_session_fills_attack_quality_with_nan(tmp_path: Path) -> None:
    older_columns = [column for column in storage_mgr.RESULT_COLUMNS if column not in ("attack_psnr", "attack_ssim")]
    _synthetic_results()[older_columns].to_csv(storage_mgr.results_path(tmp_path), index=False)

    results = storage_mgr.read_results(tmp_path)
    kinds = {scenario.kind for scenario in report_mgr.detect_scenarios(results)}

    assert tuple(results.columns) == storage_mgr.RESULT_COLUMNS
    assert results["attack_psnr"].isna().all()
    assert results["attack_ssim"].isna().all()
    assert report_mgr.SCENARIO_DEGRADATION not in kinds
    assert not metrics.summarize_results(results).empty


def test_format_summary_matches_metric_decimals(results: pd.DataFrame) -> None:
    text = report_mgr.format_summary(metrics.summarize_results(results))

    lsb_none = _row(text, plugin="lsb", attack="none")
    assert lsb_none["psnr"] == "50.50 ± 0.71\n[44.15; 56.85]"
    assert lsb_none["attack_psnr"] == "— ± —"
    assert lsb_none["ber"] == "0.0100 ± 0.0141\n[0.0000; 0.1371]"
    assert lsb_none["n"] == "2"
    lsb_jpeg = _row(text, plugin="lsb", attack_params='[{"quality": 30}]')
    assert lsb_jpeg["attack_psnr"] == "30.50 ± 0.71\n[24.15; 36.85]"
    one_line = report_mgr.format_summary(metrics.summarize_results(results), line_separator=" ")
    assert _row(one_line, plugin="lsb", attack="none")["psnr"] == "50.50 ± 0.71 [44.15; 56.85]"
    single = report_mgr.format_summary(metrics.summarize_results(results[results["image"] == IMAGES[0]]))
    assert _row(single, plugin="lsb", attack="none")["psnr"] == "50.00 ± —"


def _page_count(document: bytes) -> int:
    return len(PAGE_PATTERN.findall(document))


def _session_bytes(session: Path) -> dict[str, bytes]:
    return {path.relative_to(session).as_posix(): path.read_bytes() for path in sorted(session.rglob("*")) if path.is_file()}


def _export_without_glyph_warnings(
    session: Path,
    caplog: pytest.LogCaptureFixture,
    *,
    workspace: Path = storage_mgr.WORKSPACE_DIR,
    heatmap_colorscale: str = report_mgr.DEFAULT_HEATMAP_COLORSCALE,
    compare_session: Path | None = None,
) -> bytes:
    with warnings.catch_warnings(record=True) as caught, caplog.at_level(logging.WARNING):
        warnings.simplefilter("always")
        document = report_mgr.export_pdf(
            session,
            workspace=workspace,
            heatmap_colorscale=heatmap_colorscale,
            compare_session=compare_session,
        )
    messages = [str(warning.message) for warning in caught] + [record.getMessage() for record in caplog.records]
    assert not [message for message in messages if "Glyph" in message or "glyph" in message]
    assert not [message for message in messages if "constrained_layout" in message]
    return document


def test_export_pdf_pages_and_polish_glyphs(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    report = engine.run(EXAMPLE_IMAGE, ["lsb", "dct"], ["jpeg"], workspace=tmp_path)
    assert report.errors == []
    session = tmp_path / POLISH_SESSION_NAME
    shutil.copytree(storage_mgr.current_dir(tmp_path), session)
    before = _session_bytes(session)
    scenarios = report_mgr.detect_scenarios(storage_mgr.read_results(session))

    document = _export_without_glyph_warnings(session, caplog)

    assert document.startswith(b"%PDF")
    metadata_thresholds_stages_summary = 4
    assert [scenario.kind for scenario in scenarios] == [
        report_mgr.SCENARIO_QUALITY,
        report_mgr.SCENARIO_ROBUSTNESS,
        report_mgr.SCENARIO_DEGRADATION,
        report_mgr.SCENARIO_TRADEOFF,
        report_mgr.SCENARIO_BER_MATRIX,
        report_mgr.SCENARIO_MARKS,
        report_mgr.SCENARIO_TIMING,
    ]
    assert _page_count(document) == metadata_thresholds_stages_summary + len(scenarios)
    assert _session_bytes(session) == before


def test_recovered_mark_path_points_to_extracted_logo_of_each_row(tmp_path: Path) -> None:
    engine.run(EXAMPLE_IMAGE, ["lsb"], ["jpeg"], workspace=tmp_path)
    session = storage_mgr.current_dir(tmp_path)
    results = storage_mgr.read_results(session)

    paths = [report_mgr.recovered_mark_path(session, row) for row in results.to_dict("records")]

    assert all(path.is_file() for path in paths)
    assert sorted(paths) == sorted(storage_mgr.list_stage_images(storage_mgr.EXTRACTED_STAGE, tmp_path))


def test_export_pdf_of_session_without_attack_quality_columns(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    engine.run(EXAMPLE_IMAGE, ["lsb"], ["jpeg"], workspace=tmp_path)
    session = storage_mgr.current_dir(tmp_path)
    results_file = storage_mgr.results_path(session)
    pd.read_csv(results_file).drop(columns=["attack_psnr", "attack_ssim"]).to_csv(results_file, index=False)
    scenarios = report_mgr.detect_scenarios(storage_mgr.read_results(session))

    document = _export_without_glyph_warnings(session, caplog)

    assert report_mgr.SCENARIO_DEGRADATION not in {scenario.kind for scenario in scenarios}
    assert _page_count(document) == 4 + len(scenarios)


def test_export_pdf_without_results(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    engine.embed(EXAMPLE_IMAGE, ["lsb"], workspace=tmp_path)

    document = _export_without_glyph_warnings(storage_mgr.current_dir(tmp_path), caplog)

    assert document.startswith(b"%PDF")
    assert _page_count(document) == 4


E3_IMAGE_COUNT = 100
METADATA_TITLE = "Raport sesji WATERapp"
STAGE_TITLE = "Obrazy etapów"
USER_PLUGIN_KEY = "demo_qim"
USER_PLUGIN_NAME = "QIM"
PLUGIN_TEMPLATE = PROJECT_ROOT / "plugins" / "plugin_template.py"


def _write_manifest(session: Path, images: list[str]) -> None:
    """``manifest.json`` analizy zbiorczej bez plików etapów (raport z samych metadanych)."""
    session.mkdir(parents=True)
    manifest = {
        "created": "2026-11-26T10:00:00",
        "mode": "benchmark",
        "images": images,
        "profile": "A",
        "payload": {"mode": engine.PAYLOAD_RANDOM, "seed": 42, "logo": None},
        "plugins": [{"path": "plugins/classic/dct_plugin.py", "params": {"quant_scale": 1.0, "seed": 42}}],
        "attacks": [[{"name": "jpeg", "params": {"quality": quality}}] for quality in range(10, 100, 10)],
        "environment": {"python": "3.12", "os": "Windows"},
        "stages_done": ["embed"],
    }
    storage_mgr.manifest_path(session).write_text(json.dumps(manifest), encoding="utf-8")


def _page_title(page: Figure) -> str:
    """Tytuł strony: nagłówek strony tekstowej albo ``suptitle`` strony z wykresem lub obrazami."""
    return page.get_suptitle() or page.texts[0].get_text()


def _footer_line(page: Figure) -> bool:
    return any(text.get_position()[1] < report_mgr.TEXT_BOTTOM and "strona" in text.get_text() for text in page.texts)


def test_metadata_of_100_images_spans_pages_without_losing_lines(tmp_path: Path) -> None:
    session = tmp_path / "sesja_e3"
    image_names = [f"obraz_{index:03d}.png" for index in range(E3_IMAGE_COUNT)]
    _write_manifest(session, [f"workspace/datasets/e3/{name}" for name in image_names])

    pages = report_mgr.report_pages(session, tmp_path)

    metadata = [page for page in pages if _page_title(page).startswith(METADATA_TITLE)]
    lines = [text.get_text() for page in metadata for text in page.texts]
    assert len(metadata) >= 2
    assert [_page_title(page) for page in metadata] == [METADATA_TITLE] + [f"{METADATA_TITLE} (cd.)"] * (len(metadata) - 1)
    assert [line for line in lines if line in set(image_names)] == image_names
    assert f"Obrazy ({E3_IMAGE_COUNT}) (cd.)" in lines
    assert not [line for line in lines if "i jeszcze" in line]
    assert "Ataki (9; none oceniany zawsze)" in lines
    assert "python: 3.12" in lines
    for page in pages:
        below_margin = [text for text in page.texts if text.get_position()[1] < report_mgr.TEXT_BOTTOM]
        assert len(below_margin) == 1 and _footer_line(page), [text.get_text() for text in below_margin]
    assert _page_count(report_mgr.export_pdf(session, tmp_path)) == len(pages)


def _install_user_plugin(workspace: Path) -> None:
    """Szablon wtyczki jako wtyczka użytkownika ``workspace/plugins/demo_qim_plugin.py`` (``PLUGIN_CONFIG["name"]`` = QIM)."""
    target = storage_mgr.plugins_dir(workspace) / f"{USER_PLUGIN_KEY}{engine.PLUGIN_FILE_SUFFIX}"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(PLUGIN_TEMPLATE, target)


def test_user_plugin_of_isolated_workspace_has_registry_color_order_and_name(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    _install_user_plugin(workspace)
    registry = engine.plugin_keys(workspace)
    report = engine.run(EXAMPLE_IMAGE, [USER_PLUGIN_KEY, "lsb"], ["jpeg"], workspace=workspace)
    assert report.errors == []
    session = storage_mgr.current_dir(workspace)
    user_color = report_mgr.PLUGIN_PALETTE[registry.index(USER_PLUGIN_KEY) % len(report_mgr.PLUGIN_PALETTE)]
    pdf_user_color = report_mgr.PDF_PLUGIN_PALETTE[registry.index(USER_PLUGIN_KEY) % len(report_mgr.PDF_PLUGIN_PALETTE)]
    pdf_lsb_color = report_mgr.plugin_color("lsb", workspace, palette=report_mgr.PDF_PLUGIN_PALETTE)

    pages = report_mgr.report_pages(session, workspace)

    assert registry[-1] == USER_PLUGIN_KEY
    assert report_mgr.plugin_order([USER_PLUGIN_KEY, "lsb", "dct"], workspace) == ["dct", "lsb", USER_PLUGIN_KEY]
    assert report_mgr.plugin_color(USER_PLUGIN_KEY, workspace) == user_color
    assert report_mgr.plugin_name(USER_PLUGIN_KEY, workspace) == USER_PLUGIN_NAME
    quality = next(page for page in pages if _page_title(page).startswith(report_mgr.TITLE_QUALITY))
    assert f"Algorytmy: LSB, {USER_PLUGIN_NAME}" in quality.get_suptitle()
    for axis in quality.axes:
        scatter_colors = [to_hex(col.get_facecolors()[0]).upper() for col in axis.collections if len(col.get_facecolors())]
        assert scatter_colors == [pdf_lsb_color.upper(), pdf_user_color.upper()]
    tradeoff = next(page for page in pages if _page_title(page).startswith(report_mgr.TITLE_TRADEOFF))
    assert {series.get_label(): to_hex(series.lines[0].get_color()).upper() for series in tradeoff.axes[0].containers} == {
        "LSB · ataki klasyczne": pdf_lsb_color.upper(),
        f"{USER_PLUGIN_NAME} · ataki klasyczne": pdf_user_color.upper(),
    }


VISIBLE_PLUGIN_KEY = "demo_visible"
VISIBLE_PLUGIN_NAME = f"{USER_PLUGIN_NAME}{report_mgr.VISIBLE_WATERMARK_SUFFIX}"


def _install_visible_user_plugin(workspace: Path) -> None:
    """Szablon wtyczki z flagą ``PLUGIN_CONFIG["visible"] = True`` jako wtyczka użytkownika ``demo_visible``."""
    gpu_flag = '    "requires_gpu": False,\n'
    source = PLUGIN_TEMPLATE.read_text(encoding="utf-8")
    assert source.count(gpu_flag) == 1
    target = storage_mgr.plugins_dir(workspace) / f"{VISIBLE_PLUGIN_KEY}{engine.PLUGIN_FILE_SUFFIX}"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(source.replace(gpu_flag, f'{gpu_flag}    "visible": True,\n'), encoding="utf-8")


def _pareto_offsets(axis: Any) -> np.ndarray:
    """Punkty (PSNR, BER) obrysów frontiery Pareto na osi wykresu kompromisu PDF."""
    offsets = [
        collection.get_offsets()
        for collection in axis.collections
        if len(collection.get_edgecolor()) and to_hex(collection.get_edgecolor()[0]).upper() == report_mgr.PDF_PARETO_COLOR.upper()
    ]
    return np.vstack(offsets) if offsets else np.empty((0, 2))


def test_visible_plugin_label_suffix_and_pdf_tradeoff_pareto_without_visible_plugin(results: pd.DataFrame, tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    _install_visible_user_plugin(workspace)
    visible_results = results.assign(plugin=results["plugin"].replace({"lsb": VISIBLE_PLUGIN_KEY}))
    session = tmp_path / "sesja_znak_widoczny"
    _write_manifest(session, list(IMAGES))
    visible_results.to_csv(storage_mgr.results_path(session), index=False)

    assert engine.get_plugin(VISIBLE_PLUGIN_KEY, workspace).is_visible is True
    assert report_mgr.visible_plugin_keys(workspace) == {VISIBLE_PLUGIN_KEY}
    assert report_mgr.plugin_name(VISIBLE_PLUGIN_KEY, workspace) == VISIBLE_PLUGIN_NAME
    assert report_mgr.plugin_name("dct", workspace) == "DCT-RDH"
    named = report_mgr.with_plugin_names(visible_results[["plugin"]].drop_duplicates(), workspace)
    assert list(named["plugin"]) == ["DCT-RDH", VISIBLE_PLUGIN_NAME]

    scenario = _scenario(visible_results, report_mgr.SCENARIO_TRADEOFF)
    families = report_mgr.tradeoff_families(report_mgr.scenario_table(visible_results, scenario, workspace))
    x_column, y_column = (f"{metric}{report_mgr.MEAN_SUFFIX}" for metric in scenario.metrics)
    ranked = report_mgr.invisible_plugin_rows(families, workspace)
    expected_frontier = report_mgr.pareto_frontier(ranked, x_column, y_column)
    assert VISIBLE_PLUGIN_KEY in set(report_mgr.pareto_frontier(families, x_column, y_column)["plugin"])
    assert set(ranked["plugin"]) == {"dct"} and set(expected_frontier["plugin"]) == {"dct"}
    assert report_mgr.has_visible_plugins(families, workspace) and not report_mgr.has_visible_plugins(ranked, workspace)

    pages = report_mgr.report_pages(session, workspace)
    tradeoff = next(page for page in pages if _page_title(page).startswith(report_mgr.TITLE_TRADEOFF))
    axis = tradeoff.axes[0]
    page_text = " ".join(" ".join(text.get_text().split()) for text in tradeoff.texts)

    assert [series.get_label() for series in axis.containers] == ["DCT-RDH · ataki klasyczne", f"{VISIBLE_PLUGIN_NAME} · ataki klasyczne"]
    assert np.allclose(_pareto_offsets(axis), expected_frontier[[x_column, y_column]].to_numpy(dtype=float))
    assert report_mgr.VISIBLE_PARETO_NOTE in page_text
    assert f"Algorytmy: DCT-RDH, {VISIBLE_PLUGIN_NAME}" in " ".join(tradeoff.get_suptitle().split())


def test_analysis_tradeoff_chart_marks_visible_plugin_and_excludes_it_from_pareto(
    results: pd.DataFrame, monkeypatch: pytest.MonkeyPatch
) -> None:
    analysis = _load_view_module("gui/views/analysis.py", "analysis_visible_tradeoff")
    registry = {"dct": engine.get_plugin("dct"), "lsb": _fake_plugin_info("lsb", "LSB", visible=True)}
    monkeypatch.setattr(report_mgr, "_registry", lambda workspace: registry)
    figures: list[Any] = []
    captions: list[str] = []
    monkeypatch.setattr(analysis, "_show_chart", lambda figure, *args, **kwargs: figures.append(figure))
    monkeypatch.setattr(analysis.st, "caption", lambda body, *args, **kwargs: captions.append(body))
    scenario = _scenario(results, report_mgr.SCENARIO_TRADEOFF)
    frame = analysis._chart_frame(report_mgr.scenario_table(results, scenario), {})
    x_column, y_column = (f"{metric}{report_mgr.MEAN_SUFFIX}" for metric in scenario.metrics)
    families = report_mgr.tradeoff_families(frame)
    expected_frontier = report_mgr.pareto_frontier(report_mgr.invisible_plugin_rows(families), x_column, y_column)

    analysis._tradeoff_chart(frame, scenario, analysis.ChartContext(session=Path("sesja"), metric="ber", image=None, key="visible"))

    traces = {trace.name: trace for trace in figures[0].data if trace.name}
    pareto = traces["Frontiera Pareto (ataki klasyczne)"]
    assert f"LSB{report_mgr.VISIBLE_WATERMARK_SUFFIX} · ataki klasyczne" in traces
    assert "lsb" in set(report_mgr.pareto_frontier(families, x_column, y_column)["plugin"])
    assert set(expected_frontier["plugin"]) == {"dct"}
    assert list(pareto.x) == pytest.approx(list(expected_frontier[x_column]))
    assert list(pareto.y) == pytest.approx(list(expected_frontier[y_column]))
    assert any(report_mgr.VISIBLE_PARETO_NOTE in caption for caption in captions)


SELECTED_VARIANT: report_mgr.SeriesKey = ("dct", storage_mgr.canonical_json({"quant_scale": 0.5, "seed": 42}))
"""Jedyny wariant wybrany w filtrze ``Analizy``; sesja ma trzy warianty tej wtyczki."""


def _variant_labels(tables: Sequence[pd.DataFrame]) -> set[str]:
    return {label for table in tables for label in table[report_mgr.PLUGIN_LABEL_COLUMN]}


def test_with_series_labels_restores_params_of_single_selected_variant(results: pd.DataFrame) -> None:
    labels = report_mgr.series_labels(results)
    selected = report_mgr.select_results(results, [SELECTED_VARIANT])
    table = report_mgr.tradeoff_subfamily_table(selected, report_mgr.available_attack_subfamilies(selected))

    relabelled = report_mgr.with_series_labels(table, labels)

    assert labels[SELECTED_VARIANT] == "DCT-RDH (quant_scale=0.5)"
    assert _variant_labels([table]) == {"DCT-RDH"} and _variant_labels([relabelled]) == {labels[SELECTED_VARIANT]}
    assert _variant_labels([report_mgr.with_series_labels(table, {})]) == {"DCT-RDH"}
    unchanged = [column for column in table.columns if column != report_mgr.PLUGIN_LABEL_COLUMN]
    pd.testing.assert_frame_equal(relabelled[unchanged], table[unchanged])


def test_analysis_tables_of_single_variant_keep_session_labels(results: pd.DataFrame, tmp_path: Path) -> None:
    analysis = _load_view_module("gui/views/analysis.py", "analysis_series_labels")
    results.to_csv(storage_mgr.results_path(tmp_path), index=False)
    _synthetic_fpr_results().to_csv(storage_mgr.fpr_results_path(tmp_path), index=False)
    attacks = tuple(report_mgr.attack_names(results))
    expected = {report_mgr.series_labels(results)[SELECTED_VARIANT]}

    scenarios = analysis._scenario_tables(str(tmp_path), 0, (SELECTED_VARIANT,), attacks)
    fpr = analysis._fpr_tables(str(tmp_path), 0, 1, (SELECTED_VARIANT,))

    assert report_mgr.SCENARIO_TRADEOFF in {scenario.kind for scenario, _ in scenarios}
    assert _variant_labels([table for _, table in scenarios]) == expected
    assert _variant_labels([fpr.rows, fpr.summary, fpr.curve, fpr.tpr]) == expected


def test_analysis_tradeoff_of_single_variant_shows_session_label(results: pd.DataFrame, monkeypatch: pytest.MonkeyPatch) -> None:
    analysis = _load_view_module("gui/views/analysis.py", "analysis_single_tradeoff")
    figures: list[Any] = []
    monkeypatch.setattr(analysis, "_show_chart", lambda figure, *args, **kwargs: figures.append(figure))
    labels = report_mgr.series_labels(results)
    selected = report_mgr.select_results(results, [SELECTED_VARIANT])
    scenario = _scenario(selected, report_mgr.SCENARIO_TRADEOFF)
    frame = analysis._chart_frame(report_mgr.scenario_table(selected, scenario), labels)

    analysis._tradeoff_chart(
        frame,
        scenario,
        analysis.ChartContext(
            session=Path("sesja"), metric="ber", image=None, key="single", filtered_results=selected, labels=labels
        ),
    )

    assert labels[SELECTED_VARIANT] in figures[0].to_json()


def test_export_pdf_of_session_with_dl_attacks_draws_family_series(
    results: pd.DataFrame, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    session = tmp_path / "sesja_dl"
    _write_manifest(session, list(IMAGES))
    _with_dl_rows(results).to_csv(storage_mgr.results_path(session), index=False)

    document = _export_without_glyph_warnings(session, caplog)
    pages = report_mgr.report_pages(session, tmp_path)

    tradeoff = next(page for page in pages if _page_title(page).startswith(report_mgr.TITLE_TRADEOFF))
    labels = [series.get_label() for series in tradeoff.axes[0].containers]
    assert labels == ["DCT-RDH · ataki klasyczne", "LSB · ataki klasyczne", "DCT-RDH · ataki DL", "LSB · ataki DL"]
    assert "n = 2 · kategorie (ataki klasyczne) = 3 · kategorie (ataki DL) = 2" in tradeoff.get_suptitle()
    robustness_titles = [_page_title(page) for page in pages if _page_title(page).startswith("Odporność znakowania na ")]
    assert [title.split("\n")[0].removeprefix("Odporność znakowania na ") for title in robustness_titles] == [
        "jpeg",
        "gaussian_noise",
        "dl_regen",
        "jpeg+dl_regen",
        "jpeg+gaussian_noise",
    ]
    assert _page_count(document) == len(pages)


def _close_tradeoff_results(results: pd.DataFrame) -> pd.DataFrame:
    """Przebieg ``quant_scale`` o PSNR różniącym się o 0,2 dB i rodzina DL o BER bliskim rodzinie klasycznej."""
    close = results.copy()
    dct = close["plugin"] == "dct"
    quant_scale = close.loc[dct, "params"].map(lambda params: json.loads(params)["quant_scale"])
    close.loc[dct, "psnr"] = 40.0 + 0.4 * quant_scale + 0.1 * close.loc[dct, "image"].eq(IMAGES[1])
    attacked = close[close["attack"] != metrics.NO_ATTACK]
    variants = list(zip(attacked["attack"], attacked["attack_params"], strict=True))
    quality = {variant: index + 1 for index, variant in enumerate(dict.fromkeys(variants))}
    dl_rows = attacked.assign(
        attack="dl_regen", attack_params=[storage_mgr.canonical_json([{"quality": quality[variant]}]) for variant in variants]
    )
    return pd.concat([close, dl_rows], ignore_index=True)


def test_tradeoff_point_labels_of_close_sweep_points_do_not_overlap(results: pd.DataFrame, tmp_path: Path) -> None:
    session = tmp_path / "sesja_kompromis"
    _write_manifest(session, list(IMAGES))
    _close_tradeoff_results(results).to_csv(storage_mgr.results_path(session), index=False)

    pages = report_mgr.report_pages(session, tmp_path)
    tradeoff = next(page for page in pages if _page_title(page).startswith(report_mgr.TITLE_TRADEOFF))
    tradeoff.canvas.draw()
    renderer = tradeoff.canvas.get_renderer()
    labels = [
        text for text in tradeoff.axes[0].texts if isinstance(text, Annotation) and text.xycoords == "data" and text.get_visible()
    ]
    boxes = [Text.get_window_extent(label, renderer) for label in labels]

    assert sorted(label.get_text() for label in labels) == ["DCT-RDH", "LSB", "quant_scale=0.5", "quant_scale=1.0", "quant_scale=1.5"]
    assert not any(first.overlaps(second) for index, first in enumerate(boxes) for second in boxes[index + 1 :])


def _scenario_page(results: pd.DataFrame, scenario: report_mgr.Scenario, workspace: Path) -> Figure:
    """Strona PDF jednego scenariusza na podstawie samej tabeli wyników."""
    return report_mgr._scenario_pages(results, scenario, workspace, {}, workspace)[0]


def _page_note(page: Figure) -> str:
    return " ".join(" ".join(text.get_text().split()) for text in page.texts)


def _draws_intervals(axis: Any) -> bool:
    """Czy na osi są przedziały niepewności: wąsy serii (``errorbar``) albo pasmo łamanej (``fill_between``)."""
    return any(container.has_xerr or container.has_yerr for container in axis.containers) or any(
        isinstance(collection, PolyCollection) for collection in axis.collections
    )


def _synthetic_session(
    plugin_variants: Sequence[tuple[str, dict[str, Any], float]], attack_variants: Sequence[tuple[str, list[dict[str, Any]], float]]
) -> pd.DataFrame:
    rows = [
        _result_row(image_index, plugin, params, offset, attack, attack_params, level)
        for image_index in range(len(IMAGES))
        for plugin, params, offset in plugin_variants
        for attack, attack_params, level in attack_variants
    ]
    return pd.DataFrame(rows, columns=list(storage_mgr.RESULT_COLUMNS))


def _many_variants_results() -> pd.DataFrame:
    """14 wariantów wtyczki bez wspólnego przebiegu (zmieniają się dwa parametry) – powyżej ``DENSE_WHISKER_MAX``."""
    variants = [("dct", {"quant_scale": 0.5 + 0.1 * index, "num_sets": index + 1}, 0.005 * index) for index in range(14)]
    return _synthetic_session(variants, ATTACK_VARIANTS)


def _dense_attack_sweep_results() -> pd.DataFrame:
    """Cztery warianty wtyczek i 14 wartości ``jpeg.quality`` – powyżej ``DENSE_WHISKER_MAX``."""
    attacks = [ATTACK_VARIANTS[0], *(("jpeg", [{"quality": 30 + 5 * index}], 0.4 - 0.02 * index) for index in range(14))]
    return _synthetic_session(PLUGIN_VARIANTS, attacks)


INTERVAL_NOTE_KINDS: frozenset[str] = frozenset(
    {
        report_mgr.SCENARIO_QUALITY,
        report_mgr.SCENARIO_ROBUSTNESS,
        report_mgr.SCENARIO_DEGRADATION,
        report_mgr.SCENARIO_TRADEOFF,
        report_mgr.SCENARIO_ATTACK_PARAM,
        report_mgr.SCENARIO_PLUGIN_PARAM,
        report_mgr.SCENARIO_TIMING,
    }
)


@pytest.mark.parametrize("size", ["few_variants", "single_image", "many_variants", "dense_attack_sweep", "dense_plugin_sweep"])
def test_pdf_page_note_names_interval_exactly_when_page_draws_it(size: str, results: pd.DataFrame, tmp_path: Path) -> None:
    table = {
        "few_variants": lambda: results,
        "single_image": lambda: results[results["image"] == IMAGES[0]],
        "many_variants": _many_variants_results,
        "dense_attack_sweep": _dense_attack_sweep_results,
        "dense_plugin_sweep": _large_mixed_session_results,
    }[size]()

    scenarios = [scenario for scenario in report_mgr.detect_scenarios(table) if scenario.kind in INTERVAL_NOTE_KINDS]
    noted, drawn = {}, {}
    for scenario in scenarios:
        page = _scenario_page(table, scenario, tmp_path)
        noted[scenario.title] = "95% CI" in _page_note(page)
        drawn[scenario.title] = any(_draws_intervals(axis) for axis in page.axes)

    assert noted == drawn
    assert any(drawn.values()) is (size != "single_image")


def test_pdf_dot_chart_keeps_intervals_above_twelve_variants(tmp_path: Path) -> None:
    table = _many_variants_results()

    page = _scenario_page(table, _scenario(table, report_mgr.SCENARIO_QUALITY), tmp_path)

    assert table["params"].nunique() > report_mgr.DENSE_WHISKER_MAX
    assert all(_draws_intervals(axis) for axis in page.axes)


def test_pdf_tradeoff_subfamily_panel_shows_every_variant_of_dense_session(tmp_path: Path) -> None:
    large = _large_mixed_session_results()
    subfamilies = [key for key in report_mgr.available_attack_subfamilies(large) if key != report_mgr.SUBFAMILY_CLASSICAL_ALL]
    expected = report_mgr.tradeoff_subfamily_table(large, subfamilies)["ber_mean"]

    page = _scenario_page(large, _scenario(large, report_mgr.SCENARIO_TRADEOFF), tmp_path)
    renderer = _drawn_renderer(page)
    panel = page.axes[1]
    drawn = np.concatenate([np.asarray(collection.get_offsets())[:, 1] for collection in panel.collections])

    assert len(expected) == len(subfamilies) * 41
    assert sorted(drawn) == pytest.approx(sorted(expected))
    assert panel.get_legend().get_window_extent(renderer).y0 >= panel.get_window_extent(renderer).y1 - 1.0
    assert "każdy punkt to jeden wariant algorytmu" in _page_note(page)


def test_pdf_degradation_legend_stands_outside_data_area(results: pd.DataFrame, tmp_path: Path) -> None:
    page = _scenario_page(results, _scenario(results, report_mgr.SCENARIO_DEGRADATION), tmp_path)
    renderer = _drawn_renderer(page)

    legends = [axis.get_legend() for axis in page.axes]
    last_axis_box = page.axes[-1].get_window_extent(renderer)
    legend_box = legends[-1].get_window_extent(renderer)
    assert legends[:-1] == [None] * (len(legends) - 1)
    assert legend_box.x0 >= last_axis_box.x1 and legend_box.x1 <= page.bbox.x1
    assert "Wąsy: 95% CI po obrazach." in _page_note(page)


def test_degradation_whisker_note_names_measure_and_panel_with_whiskers(
    results: pd.DataFrame, monkeypatch: pytest.MonkeyPatch
) -> None:
    geometric = results[results["attack"] == "gaussian_noise"].assign(attack="rotation", attack_params='[{"angle": 5.0}]')
    combined = pd.concat([results, geometric], ignore_index=True)
    table = report_mgr.scenario_table(combined, _scenario(combined, report_mgr.SCENARIO_DEGRADATION))
    sizes = [len(group) for _, group in report_mgr.degradation_groups(table)]
    single = results[results["image"] == IMAGES[0]]
    single_table = report_mgr.scenario_table(single, _scenario(single, report_mgr.SCENARIO_DEGRADATION))

    assert sizes == [5 * len(PLUGIN_VARIANTS), len(PLUGIN_VARIANTS)]
    assert report_mgr.degradation_whisker_note(table) == "Wąsy: 95% CI po obrazach."
    assert report_mgr.UNCERTAINTY_MODES["minmax"] in report_mgr.degradation_whisker_note(table, "minmax")
    assert report_mgr.degradation_whisker_note(single_table) == ""

    monkeypatch.setattr(report_mgr, "DEGRADATION_WHISKER_MAX_POINTS", sizes[1])
    assert report_mgr.degradation_whisker_note(table) == f"Wąsy (panel „{report_mgr.DEGRADATION_GEOMETRIC_TITLE}”): 95% CI po obrazach."
    monkeypatch.setattr(report_mgr, "DEGRADATION_WHISKER_MAX_POINTS", sizes[1] - 1)
    assert report_mgr.degradation_whisker_note(table) == ""


def _captured_figures(analysis: Any, monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """Wykresy przekazane do ``_show_chart`` modułu ``analysis`` zamiast wyświetlenia."""
    figures: list[Any] = []
    monkeypatch.setattr(analysis, "_show_chart", lambda figure, *args, **kwargs: figures.append(figure))
    return figures


def test_integer_plugin_parameter_has_numeric_axis_intervals_and_reference_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    analysis = _load_view_module("gui/views/analysis.py", "analysis_integer_parameter")
    figures = _captured_figures(analysis, monkeypatch)
    steps = [1, 2, 4]
    table = _synthetic_session([*(("lsb", {"step": step}, 0.01 * step) for step in steps), PLUGIN_VARIANTS[1]], ATTACK_VARIANTS)
    scenario = _scenario(table, report_mgr.SCENARIO_PLUGIN_PARAM, plugin="lsb")
    frame = report_mgr.scenario_table(table, scenario)
    assert frame[report_mgr.VALUE_COLUMN].dtype.kind == "i"

    page = _scenario_page(table, scenario, tmp_path)
    labels = report_mgr.series_labels(table)
    context = analysis.ChartContext(session=tmp_path, metric="ber", image=None, key="step", filtered_results=table, labels=labels)
    analysis._plugin_param_chart(analysis._chart_frame(frame, labels), scenario, context)

    assert all(_draws_intervals(axis) for axis in page.axes)
    assert any(list(line.get_xdata()) == steps for line in page.axes[0].lines)
    assert any("DCT-RDH (odniesienie)" in text.get_text() for text in page.axes[0].get_legend().get_texts())
    assert len(figures) == 4
    for figure in figures:
        swept = [trace for trace in figure.data if trace.mode == "lines+markers" and list(trace.x) == steps]
        assert swept
        assert any((trace.name or "").startswith("DCT-RDH (") for trace in figure.data)
        assert any(trace.mode == "lines" and len(trace.x) > len(steps) for trace in figure.data)


def test_analysis_integer_attack_parameter_has_numeric_axis(results: pd.DataFrame, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    analysis = _load_view_module("gui/views/analysis.py", "analysis_integer_attack")
    figures = _captured_figures(analysis, monkeypatch)
    scenario = _scenario(results, report_mgr.SCENARIO_ATTACK_PARAM, plugin=None)
    frame = report_mgr.scenario_table(results, scenario)
    labels = report_mgr.series_labels(results)
    assert frame[report_mgr.VALUE_COLUMN].dtype.kind == "i"

    context = analysis.ChartContext(session=tmp_path, metric="ber", image=None, key="quality", filtered_results=results, labels=labels)
    analysis._attack_param_chart(analysis._chart_frame(frame, labels), scenario, context)

    lines = [trace for figure in figures for trace in figure.data if trace.mode == "lines+markers"]
    assert lines and all(list(trace.x) == [30, 50, 70] for trace in lines)


def test_analysis_uncertainty_ribbon_has_no_point_markers() -> None:
    import plotly.graph_objects as go

    from gui.views import analysis

    figure = go.Figure()
    values = np.array([1.0, 2.0, 3.0])
    analysis._add_uncertainty_ribbon(figure, values, values - 0.1, values + 0.1, "#56B4E9", 0.2)

    assert [trace.mode for trace in figure.data] == ["lines"]


def test_analysis_tradeoff_names_algorithm_at_end_of_each_sweep_line(results: pd.DataFrame, monkeypatch: pytest.MonkeyPatch) -> None:
    analysis = _load_view_module("gui/views/analysis.py", "analysis_sweep_names")
    figures = _captured_figures(analysis, monkeypatch)
    scenario = _scenario(results, report_mgr.SCENARIO_TRADEOFF)
    table = report_mgr.scenario_table(results, scenario)

    analysis._tradeoff_chart(
        analysis._chart_frame(table, report_mgr.series_labels(results)),
        scenario,
        analysis.ChartContext(session=Path("sesja"), metric="ber", image=None, key="names"),
    )

    names = next(trace for trace in figures[0].data if trace.textposition is not None)
    line_end = table[table["plugin"] == "dct"].sort_values("psnr_mean").iloc[-1]
    assert sorted(names.text) == ["DCT-RDH", "LSB"]
    assert names.x[list(names.text).index("DCT-RDH")] == pytest.approx(line_end["psnr_mean"])
    assert names.mode == "markers+text" and names.marker.opacity == 0 and names.marker.size == analysis.LARGE_POINT_SIZE


def test_analysis_direct_labels_avoid_vertical_threshold_label() -> None:
    import plotly.graph_objects as go

    from gui.views import analysis

    figure = go.Figure()
    label = analysis.DirectLabel(text="DWT-DCT", x=39.0, y=0.025, low=0.025, high=0.025)
    points_x, points_y = np.array([39.0, 39.0, 52.0]), np.array([0.025, 0.06, 0.4])

    for references in ((), report_mgr.METRIC_THRESHOLDS["psnr"][:1]):
        analysis._add_direct_labels(figure, [label], points_x, points_y, y_references=(0.0, 0.5), x_references=references)

    assert [trace.textposition[0] for trace in figure.data] == ["bottom center", "middle right"]


def _stage_page(session: Path, workspace: Path) -> Figure:
    pages = [page for page in report_mgr.report_pages(session, workspace) if _page_title(page).startswith(STAGE_TITLE)]
    assert len(pages) == 1
    return pages[0]


def _branch_labels(page: Figure) -> list[str]:
    return [axis.get_ylabel() for axis in page.axes if axis.get_ylabel()]


def test_stage_branches_come_from_manifest_for_image_names_with_underscores(tmp_path: Path) -> None:
    folder = tmp_path / "obrazy"
    folder.mkdir()
    for name in ("kot.png", "kot_.png"):
        shutil.copyfile(EXAMPLE_IMAGE, folder / name)
    workspace = tmp_path / "workspace"
    report = engine.benchmark(folder, ["dwt", "dwt_svd"], workspace=workspace)
    assert report.errors == []
    embedded = [path.name for path in storage_mgr.list_stage_images(storage_mgr.EMBEDDED_STAGE, workspace)]
    prefix_of_first = f"kot{storage_mgr.NAME_SEPARATOR}"

    page = _stage_page(storage_mgr.current_dir(workspace), workspace)

    assert len([name for name in embedded if name.startswith(prefix_of_first)]) == 4
    assert page.get_suptitle() == f"{STAGE_TITLE}: kot.png – gałęzie 1–2 z 2"
    assert [label.split("\n")[0] for label in _branch_labels(page)] == ["DWT", "CCQ-SVD"]


def test_stage_branches_of_manifest_without_matching_files_fall_back_to_file_names(tmp_path: Path) -> None:
    engine.run(EXAMPLE_IMAGE, ["lsb", "dct"], workspace=tmp_path)
    session = storage_mgr.current_dir(tmp_path)
    manifest = storage_mgr.read_manifest(session)
    for plugin in manifest["plugins"]:
        plugin["params"] = {}
    storage_mgr.manifest_path(session).write_text(json.dumps(manifest), encoding="utf-8")

    page = _stage_page(session, tmp_path)

    assert page.get_suptitle() == f"{STAGE_TITLE}: example.png – gałęzie 1–2 z 2"
    assert [label.split("-")[0] for label in _branch_labels(page)] == ["dct", "lsb"]


def _synthetic_fpr_results() -> pd.DataFrame:
    """Syntetyczny ``fpr_results.csv``: te same warianty wtyczek co ``results``, 3 obrazy nieznakowane."""
    rows = [
        {
            "image": f"clean{image_index}.png",
            "plugin": plugin,
            "params": storage_mgr.canonical_json(params),
            "profile": "A",
            "payload": "random:seed=42",
            "reference_image": "",
            "capacity_bits": 1024,
            "ber": ber,
            "ncc": 0.0,
            "false_positive": metrics.is_false_positive(ber),
            "extract_time_s": 0.005,
        }
        for plugin, params, offset in PLUGIN_VARIANTS
        for image_index, ber in enumerate((0.46 - offset, 0.5, 0.53))
    ]
    return pd.DataFrame(rows, columns=list(storage_mgr.FPR_RESULT_COLUMNS))


def test_fpr_tables_summary_and_curve_in_registry_order() -> None:
    fpr_results = _synthetic_fpr_results()

    tables = report_mgr.fpr_tables(fpr_results)

    assert list(tables.summary["plugin"]) == ["dct", "dct", "dct", "lsb"]
    assert list(tables.summary[report_mgr.PLUGIN_LABEL_COLUMN]) == [
        "DCT-RDH (quant_scale=0.5)",
        "DCT-RDH (quant_scale=1.0)",
        "DCT-RDH (quant_scale=1.5)",
        "LSB",
    ]
    assert len(tables.rows) == len(fpr_results) and report_mgr.PLUGIN_LABEL_COLUMN in tables.rows.columns
    assert len(tables.curve) == len(PLUGIN_VARIANTS) * len(metrics.FPR_THRESHOLDS)
    lsb_curve = tables.curve[tables.curve["plugin"] == "lsb"]
    lsb_ber = fpr_results.loc[fpr_results["plugin"] == "lsb", "ber"]
    assert list(lsb_curve[report_mgr.FPR_TAU_COLUMN]) == list(metrics.FPR_THRESHOLDS)
    assert list(lsb_curve[metrics.FPR_COLUMN]) == pytest.approx(list(metrics.detection_curve(lsb_ber)))
    assert list(lsb_curve[report_mgr.BINOMIAL_FPR_COLUMN]) == pytest.approx([metrics.binomial_fpr(1024, tau) for tau in metrics.FPR_THRESHOLDS])
    assert tables.tpr.empty


def test_fpr_tables_with_results_give_tpr_at_fpr_per_attack_variant(results: pd.DataFrame) -> None:
    tables = report_mgr.fpr_tables(_synthetic_fpr_results(), results)

    lsb_jpeg_70 = _row(tables.tpr, plugin="lsb", attack="jpeg", attack_params='[{"quality": 70}]')
    assert len(tables.tpr) == len(PLUGIN_VARIANTS) * len(ATTACK_VARIANTS)
    assert lsb_jpeg_70[metrics.TAU_AT_TARGET_COLUMN] == pytest.approx(0.45)
    assert lsb_jpeg_70[metrics.TPR_COLUMN] == pytest.approx(1.0)
    assert lsb_jpeg_70[metrics.TPR_AT_TARGET_COLUMN] == pytest.approx(1.0)
    assert lsb_jpeg_70[report_mgr.ATTACK_LABEL_COLUMN] == "jpeg(quality=70)"
    assert list(dict.fromkeys(tables.tpr["plugin"])) == ["dct", "lsb"]


def test_fpr_tables_of_empty_selection_are_empty() -> None:
    fpr_results = report_mgr.select_results(_synthetic_fpr_results(), [("dwt", "{}")])

    tables = report_mgr.fpr_tables(fpr_results)

    assert tables.rows.empty and tables.summary.empty and tables.curve.empty and tables.tpr.empty


def test_format_fpr_and_tpr_summaries_as_text(results: pd.DataFrame) -> None:
    tables = report_mgr.fpr_tables(_synthetic_fpr_results(), results)

    fpr_text = report_mgr.format_fpr_summary(tables.summary)
    tpr_text = report_mgr.format_tpr_summary(tables.tpr)

    assert list(fpr_text.columns) == list(report_mgr.FPR_TEXT_COLUMNS)
    assert list(tpr_text.columns) == list(report_mgr.TPR_TEXT_COLUMNS)
    lsb = fpr_text[fpr_text["plugin"] == "lsb"].iloc[0]
    zero_of_three_upper = metrics.wilson_interval(0, 3)[1]
    assert lsb[metrics.FPR_COLUMN] == f"0.000 (≤ {zero_of_three_upper:.3f})"
    assert lsb[report_mgr.BER_RANGE_COLUMN] == "0.4600 – 0.5300"
    assert lsb[report_mgr.BINOMIAL_FPR_COLUMN] == "8.1e-123"
    assert lsb[metrics.BINOMIAL_TAU_COLUMN] == f"{metrics.binomial_threshold(1024):.4f}"
    assert set(report_mgr.FPR_COLUMN_WIDTHS) == set(report_mgr.FPR_TEXT_COLUMNS)
    assert set(report_mgr.TPR_COLUMN_WIDTHS) == set(report_mgr.TPR_TEXT_COLUMNS)
    assert sum(report_mgr.FPR_COLUMN_WIDTHS.values()) == pytest.approx(1.0)
    assert sum(report_mgr.TPR_COLUMN_WIDTHS.values()) == pytest.approx(1.0)


@pytest.mark.parametrize(
    ("false_positives", "count", "expected"),
    [(0, 100, "0.000 (≤ 0.037)"), (5, 100, "0.050 (≤ 0.112)"), (3, 3, "1.000 (≤ 1.000)"), (0, 3000, "0.000 (≤ 0.001)")],
)
def test_fpr_cell_shows_wilson_upper_bound(false_positives: int, count: int, expected: str) -> None:
    upper = metrics.wilson_interval(false_positives, count)[1]

    assert report_mgr.format_fpr_with_upper_bound(false_positives, count) == expected
    assert expected.endswith(f"(≤ {upper:.3f})")


def test_fpr_legends_state_rule_of_three() -> None:
    assert report_mgr.FPR_RULE_OF_THREE_COUNT == 3000
    assert "Wilsona" in report_mgr.FPR_LEGEND
    for legend in (report_mgr.FPR_LEGEND, report_mgr.TPR_LEGEND):
        assert "3000" in legend and "Hanley i Lippman-Hand 1983" in legend
    assert "binomial_tau" in report_mgr.FPR_UNCERTAINTY_NOTE


@pytest.mark.parametrize("legend_name", ["COMPARISON_LEGEND", "FPR_LEGEND", "TPR_LEGEND", "SIGNATURE_LEGEND"])
def test_table_legends_fit_below_table_box(legend_name: str) -> None:
    lines = textwrap.wrap(getattr(report_mgr, legend_name), report_mgr.TABLE_LEGEND_WIDTH_CHARACTERS)

    assert len(lines) <= 3


def _drawn_renderer(page: Figure) -> RendererBase:
    canvas = FigureCanvasAgg(page)
    canvas.draw()
    return canvas.get_renderer()


@pytest.mark.parametrize("legend_name", ["COMPARISON_LEGEND", "FPR_LEGEND", "TPR_LEGEND", "SIGNATURE_LEGEND"])
def test_table_legend_clears_page_footer_and_full_table(legend_name: str) -> None:
    widths = {"plugin": 0.5, "params": 0.5}
    full_table = pd.DataFrame({"plugin": ["DCT-STDM"] * 80, "params": ['{"delta": 132.0}'] * 80})
    with report_mgr.matplotlib.rc_context(dict(report_mgr.PDF_RC_PARAMS)):
        page = report_mgr._text_table_pages("Tabela", full_table, widths, {"plugin", "params"}, getattr(report_mgr, legend_name))[0]
        report_mgr._add_footers([page], "bows100_A_plugin-sweep_stdm-svd-dwtdct_logo")
        renderer = _drawn_renderer(page)
    legend_text = textwrap.fill(getattr(report_mgr, legend_name), report_mgr.TABLE_LEGEND_WIDTH_CHARACTERS)
    legend = next(text for text in page.texts if text.get_text() == legend_text).get_window_extent(renderer)
    footer = next(text for text in page.texts if text.get_text().startswith("WATERapp · sesja")).get_window_extent(renderer)
    cells = [text.get_window_extent(renderer) for text in page.axes[0].texts if text.get_text().strip()]

    assert not legend.overlaps(footer)
    assert legend.y0 > footer.y1
    assert not any(legend.overlaps(cell) for cell in cells)


def test_reference_line_label_at_axis_top_stays_inside_axes() -> None:
    page = Figure(figsize=report_mgr.A4_LANDSCAPE)
    axis = page.add_subplot()
    axis.plot([0, 1], [0.0, 0.5])
    axis.set_ylim(0.0, 0.501)
    report_mgr._finish_axis(axis, "ber", "Algorytm")
    renderer = _drawn_renderer(page)
    label = next(text for text in axis.texts if text.get_text() == report_mgr.RANDOM_GUESS_LABEL)

    assert label.get_window_extent(renderer).y1 <= axis.get_window_extent(renderer).y1


@pytest.mark.parametrize(
    ("log10_value", "expected"),
    [(-122.094, "8.1e-123"), (math.log10(0.51), "5.1e-01"), (0.0, "1.0e+00"), (-math.inf, "0"), (math.nan, report_mgr.MISSING_VALUE)],
)
def test_format_log10_probability(log10_value: float, expected: str) -> None:
    assert report_mgr.format_log10_probability(log10_value) == expected


def test_export_pdf_of_fpr_only_session_adds_fpr_pages(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    clean = tmp_path / "czyste"
    clean.mkdir()
    for index in range(2):
        shutil.copy(EXAMPLE_IMAGE, clean / f"clean{index}.png")
    report = engine.evaluate_fpr(clean, ["lsb", "dwt_dct"], workspace=tmp_path)
    assert report.errors == []

    document = _export_without_glyph_warnings(storage_mgr.current_dir(tmp_path), caplog)

    metadata_thresholds_stages_summary = 4
    fpr_chart_and_table = 2
    assert _page_count(document) == metadata_thresholds_stages_summary + fpr_chart_and_table


def test_export_pdf_of_benchmark_with_fpr_adds_tpr_page(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    clean = tmp_path / "czyste"
    clean.mkdir()
    shutil.copy(EXAMPLE_IMAGE, clean / "clean.png")
    report = engine.benchmark(clean, ["lsb"], ["jpeg"], workspace=tmp_path, fpr=True)
    assert report.errors == []
    session = storage_mgr.current_dir(tmp_path)
    scenarios = report_mgr.detect_scenarios(storage_mgr.read_results(session))

    document = _export_without_glyph_warnings(session, caplog)

    fpr_chart_table_and_tpr = 3
    assert _page_count(document) == 4 + len(scenarios) + fpr_chart_table_and_tpr


def test_scenario_tables_have_confidence_interval_over_images(results: pd.DataFrame) -> None:
    table = report_mgr.scenario_table(results, _scenario(results, report_mgr.SCENARIO_ROBUSTNESS, attack="jpeg"))
    row = _row(table, plugin="lsb", attack_params='[{"quality": 30}]')

    lower, upper = report_mgr.confidence_whiskers(table, "ber")

    assert [column for column in table.columns if column.startswith("ber_")] == [
        "ber_mean",
        "ber_std",
        "ber_ci_low",
        "ber_ci_high",
        "ber_q1",
        "ber_median",
        "ber_q3",
        "ber_min",
        "ber_max",
    ]
    expected = stats.t.interval(0.95, 1, loc=0.31, scale=np.std([0.30, 0.32], ddof=1) / np.sqrt(2))
    assert (row["ber_ci_low"], row["ber_ci_high"]) == pytest.approx(expected)
    assert lower[row.name] == pytest.approx(row["ber_mean"] - row["ber_ci_low"])
    assert upper[row.name] == pytest.approx(row["ber_ci_high"] - row["ber_mean"])


def test_metric_of_column_strips_statistic_and_attack_spread_suffixes() -> None:
    assert report_mgr.metric_of_column("ber_ci_low") == "ber"
    assert report_mgr.metric_of_column("ber_attack_std") == "ber"
    assert report_mgr.metric_of_column("attack_psnr_max") == "attack_psnr"
    assert report_mgr.metric_of_column(report_mgr.PASSED_SHARE_COLUMN) == report_mgr.PASSED_SHARE_COLUMN


def test_geometric_note_names_geometric_attacks_also_inside_cascades() -> None:
    note = report_mgr.geometric_note(["jpeg", "jpeg+rotation", "cropping"])

    assert report_mgr.geometric_note(["jpeg", "gaussian_noise", "jpeg+median"]) == ""
    assert "(rotation, cropping)" in note
    assert ".md" not in note and "§" not in note


def test_thresholds_and_random_guess_label_come_from_metrics_constants() -> None:
    ber_thresholds = report_mgr.METRIC_THRESHOLDS["ber"]

    assert [threshold.value for threshold in ber_thresholds] == [metrics.BER_MAX_ATTACKED, metrics.BER_MAX_UNATTACKED]
    assert report_mgr.ATTACKED_BER_THRESHOLDS == ber_thresholds[:1]
    assert report_mgr.METRIC_THRESHOLDS["psnr"][0] == (metrics.PSNR_MIN_DB, f"PSNR ≥ {metrics.PSNR_MIN_DB} dB")
    assert report_mgr.RANDOM_GUESS_LABEL == f"odczyt losowy (BER = {metrics.RANDOM_GUESS_BER})"


def test_attack_order_and_rank_follow_attack_registry() -> None:
    attacks = pd.Series(["jpeg+gaussian_noise", "median", "none", "jpeg", "median"])

    assert report_mgr.ordered_attacks(attacks) == ["none", "jpeg", "median", "jpeg+gaussian_noise"]
    assert list(report_mgr.attack_rank(attacks)) == [3, 2, 0, 1, 2]


def test_row_cascade_parses_steps_of_result_row(results: pd.DataFrame) -> None:
    row = _row(results, image=IMAGES[0], plugin="lsb", attack="jpeg+gaussian_noise")

    assert report_mgr.row_cascade(row) == [("jpeg", {"quality": 50}), ("gaussian_noise", {"seed": 42, "sigma": 5.0})]
    assert report_mgr.row_cascade({"attack": metrics.NO_ATTACK, "attack_params": "[]"}) == []


def test_enlarge_logo_repeats_pixels_by_integer_factor() -> None:
    logo = np.array([[0, 255], [255, 0]], dtype=np.uint8)

    enlarged = report_mgr.enlarge_logo(logo, 8)

    assert enlarged.shape == (8, 8)
    assert (enlarged[:4, :4] == 0).all() and (enlarged[:4, 4:] == 255).all()
    assert report_mgr.enlarge_logo(logo, 1).shape == logo.shape


def test_reference_logo_of_random_payload_equals_payload_bits() -> None:
    profile = payload_mgr.get_profile("A")
    manifest = {"profile": "A", "payload": {"mode": engine.PAYLOAD_RANDOM, "seed": 42, "logo": None}}

    logo = report_mgr.reference_logo(manifest, IMAGES[0])

    assert np.array_equal(logo, payload_mgr.bits_to_logo(payload_mgr.random_bits(IMAGES[0], profile, 42), profile))
    with pytest.raises((OSError, ValueError)):
        report_mgr.reference_logo({"profile": "A", "payload": {"mode": engine.PAYLOAD_LOGO, "seed": 42, "logo": "brak.png"}}, IMAGES[0])


def test_plugin_names_replace_keys_only_for_display() -> None:
    table = pd.DataFrame({"plugin": ["dwt_svd", "hidden", "nieznana"], "n": [1, 2, 3]})

    named = report_mgr.with_plugin_names(table)

    assert list(named["plugin"]) == ["CCQ-SVD", "HiDDeN", "NIEZNANA"]
    assert list(table["plugin"]) == ["dwt_svd", "hidden", "nieznana"]
    assert report_mgr.plugin_name("dct") == "DCT-RDH"


def _profile_b(results: pd.DataFrame) -> pd.DataFrame:
    """Ta sama sesja w Profilu B: 4096 bitów, PSNR niższy o 3 dB i BER wyższy o 0,05 w każdym wierszu."""
    return results.assign(profile="B", capacity_bits=4096, bpp=4096 / 512**2, psnr=results["psnr"] - 3.0, ber=results["ber"] + 0.05)


def test_compare_sessions_pairs_plugin_and_attack_variants(results: pd.DataFrame) -> None:
    comparison = report_mgr.compare_sessions(results, _profile_b(results))

    tradeoff = report_mgr.scenario_table(results, _scenario(results, report_mgr.SCENARIO_TRADEOFF))
    lsb = _row(comparison.overview, plugin="lsb")
    assert list(comparison.overview[report_mgr.PLUGIN_LABEL_COLUMN]) == list(tradeoff[report_mgr.PLUGIN_LABEL_COLUMN])
    assert (lsb["capacity_bits_1"], lsb["capacity_bits_2"], lsb["capacity_bits_delta"]) == (1024, 4096, 3072)
    assert lsb["psnr_mean_delta"] == pytest.approx(-3.0)
    assert lsb["ber_mean_1"] == pytest.approx(_row(tradeoff, plugin="lsb")["ber_mean"])
    assert lsb["ber_mean_delta"] == pytest.approx(0.05)
    assert lsb["ber_ci_low_1"] == pytest.approx(_row(tradeoff, plugin="lsb")["ber_ci_low"])
    assert (lsb["n_1"], lsb["n_2"]) == (len(IMAGES), len(IMAGES))
    jpeg = _row(comparison.attacks, plugin="lsb", attack_params='[{"quality": 30}]')
    assert (jpeg["ber_mean_1"], jpeg["ber_mean_2"]) == pytest.approx((0.31, 0.36))
    assert jpeg[report_mgr.ATTACK_LABEL_COLUMN] == "jpeg(quality=30)"
    assert len(comparison.attacks) == len(PLUGIN_VARIANTS) * len(ATTACK_VARIANTS)


def test_compare_sessions_keeps_unpaired_variants_and_rejects_other_images(results: pd.DataFrame) -> None:
    comparison = report_mgr.compare_sessions(results, results[results["plugin"] == "lsb"])

    text = report_mgr.format_comparison(comparison.overview, report_mgr.COMPARISON_OVERVIEW_METRICS)
    assert comparison.overview.loc[comparison.overview["plugin"] == "dct", "capacity_bits_2"].isna().all()
    assert text.loc[0, "capacity_bits"] == "1024 → —"
    assert _row(text, plugin="lsb")["capacity_bits"] == "1024 → 1024\nΔ +0"
    assert _row(text, plugin="lsb")["n"] == "2 → 2"
    with pytest.raises(ValueError, match="różne zbiory obrazów"):
        report_mgr.compare_sessions(results, results[results["image"] == IMAGES[0]])
    assert "dl_ber_mean" not in text.columns


def test_compare_sessions_separates_classical_and_dl_families(results: pd.DataFrame) -> None:
    with_dl = _with_dl_rows(results)

    comparison = report_mgr.compare_sessions(results, with_dl)

    tradeoff = report_mgr.scenario_table(with_dl, _scenario(with_dl, report_mgr.SCENARIO_TRADEOFF))
    lsb = _row(comparison.overview, plugin="lsb")
    assert lsb["ber_mean_1"] == pytest.approx(lsb["ber_mean_2"]) and lsb["ber_mean_delta"] == pytest.approx(0.0)
    assert math.isnan(lsb["dl_ber_mean_1"]) and math.isnan(lsb["dl_ber_mean_2"])
    assert "dl_ber_mean" not in report_mgr.format_comparison(comparison.overview, report_mgr.COMPARISON_OVERVIEW_METRICS)

    shared_dl = report_mgr.compare_sessions(with_dl, with_dl).overview
    lsb, expected = _row(shared_dl, plugin="lsb"), _row(tradeoff, plugin="lsb")
    assert lsb["dl_ber_mean_1"] == pytest.approx(expected["dl_ber_mean"])
    assert lsb["dl_ber_ci_low_2"] == pytest.approx(expected["dl_ber_ci_low"])
    text = report_mgr.format_comparison(shared_dl, report_mgr.COMPARISON_OVERVIEW_METRICS)
    assert _row(text, plugin="lsb")["dl_ber_mean"].startswith(f"{expected['dl_ber_mean']:.4f} → {expected['dl_ber_mean']:.4f}")


def _other_attack_set(results: pd.DataFrame, *, shared: bool) -> pd.DataFrame:
    """Te same osadzenia i ``jpeg(quality=30)`` (gdy ``shared``) oraz obrót, którego nie ma w ``results``."""
    kept = results[results["attack_params"].isin(['[]', '[{"quality": 30}]'] if shared else ["[]"])]
    rotation = results[results["attack"] == "gaussian_noise"].assign(attack="rotation", attack_params='[{"angle": 5.0}]', ber=0.5)
    return pd.concat([kept, rotation], ignore_index=True)


def test_compare_sessions_averages_ber_over_common_attacks_only(results: pd.DataFrame) -> None:
    comparison = report_mgr.compare_sessions(results, _other_attack_set(results, shared=True))

    shared_attack = comparison.attacks[comparison.attacks["attack_params"] == '[{"quality": 30}]'].set_index(["plugin", "params"])
    overview = comparison.overview.set_index(["plugin", "params"])
    assert (comparison.common_attacks, comparison.total_attacks) == (1, 6) and comparison.has_common_ber
    assert overview["ber_mean_1"].to_dict() == pytest.approx(shared_attack["ber_mean_1"].to_dict())
    assert overview["ber_mean_2"].to_dict() == pytest.approx(shared_attack["ber_mean_2"].to_dict())
    assert overview["ber_mean_delta"].abs().max() == pytest.approx(0.0)
    assert overview["psnr_mean_delta"].abs().max() == pytest.approx(0.0)
    assert report_mgr.comparison_scope(comparison) == (
        "Część wspólna: 4/4 wariantów algorytmów oraz 1/6 wariantów ataku (bez none). "
        "Średnie BER algorytmów obejmują wyłącznie wspólne warianty ataku."
    )


def test_pdf_comparison_titles_of_long_session_names_stay_inside_page(results: pd.DataFrame, tmp_path: Path) -> None:
    sessions = [tmp_path / f"bows100_A_{plan}-sweep_stdm-svd-dwtdct-hidden_logo" for plan in ("attack", "plugin")]
    for session in sessions:
        _write_manifest(session, list(IMAGES))
        results.to_csv(storage_mgr.results_path(session), index=False)

    pages = report_mgr.report_pages(sessions[0], workspace=tmp_path, compare_session=sessions[1])
    titles = [
        (page, text)
        for page in pages
        for text in page.findobj(Text)
        if text.get_text().startswith(report_mgr.TITLE_COMPARISON)
    ]

    assert len(titles) >= 4
    assert all(text.get_window_extent(_drawn_renderer(page)).x1 <= page.bbox.x1 for page, text in titles)
    assert all(session.name in _all_page_texts([titles[-1][0]])[0] for session in sessions)


def test_comparison_without_common_attacks_shows_note_instead_of_ber(
    results: pd.DataFrame, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    analysis = _load_view_module("gui/views/analysis.py", "analysis_disjoint_attacks")
    first, second = tmp_path / "sesja_a", tmp_path / "sesja_b"
    other = _other_attack_set(results, shared=False)
    for session, table in ((first, results), (second, other)):
        _write_manifest(session, list(IMAGES))
        table.to_csv(storage_mgr.results_path(session), index=False)
    charts: list[str] = []
    messages: list[str] = []
    monkeypatch.setattr(analysis, "_comparison_chart", lambda frame, metric, *args: charts.append(metric))
    monkeypatch.setattr(analysis.st, "info", messages.append)

    comparison = report_mgr.compare_sessions(results, other)
    analysis._render_comparison(first, second, comparison)
    pages = report_mgr.report_pages(first, workspace=tmp_path, compare_session=second)

    text = report_mgr.format_comparison(comparison.overview, report_mgr.COMPARISON_OVERVIEW_METRICS)
    assert not comparison.has_common_ber and (comparison.common_attacks, comparison.total_attacks) == (0, 6)
    assert set(text["ber_mean"]) == {"— → —"}
    assert comparison.attacks["ber_mean_delta"].notna().sum() == len(PLUGIN_VARIANTS)
    assert charts == ["psnr"] and messages == [report_mgr.COMPARISON_NO_COMMON_ATTACKS_NOTE]
    assert report_mgr.COMPARISON_NO_COMMON_ATTACKS_NOTE in analysis._comparison_overlap_caption(first, second, comparison)
    chart_page = next(page for page in pages if page.axes and page.get_suptitle().startswith(report_mgr.TITLE_COMPARISON))
    psnr_axis, ber_axis = chart_page.axes
    assert psnr_axis.collections and not ber_axis.collections
    assert " ".join(ber_axis.texts[0].get_text().split()) == report_mgr.COMPARISON_NO_COMMON_ATTACKS_NOTE


def test_cli_report_compare_prints_comparison_of_two_sessions(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    workspace = tmp_path / "workspace"
    for profile in ("A", "B"):
        assert engine.run(EXAMPLE_IMAGE, ["lsb"], ["jpeg"], profile=profile, workspace=workspace).errors == []
    monkeypatch.setattr(storage_mgr, "session_slot_dir", functools.partial(storage_mgr.session_slot_dir, workspace=workspace))
    monkeypatch.setattr(cli_app.console, "width", 200)
    runner = CliRunner()

    compared = runner.invoke(cli_app.app, ["report", "--session", "previous", "--compare", "current"])
    same = runner.invoke(cli_app.app, ["report", "--compare", "current"])

    assert compared.exit_code == 0, compared.output
    assert "Zestawienie sesji: previous → current (algorytmy)" in compared.output
    assert "1024 → 4096" in compared.output
    assert "Część wspólna: 1/1 wariantów algorytmów oraz 1/1 wariantów ataku (bez none)." in compared.output
    assert "Raport zbiorczy" not in compared.output
    assert same.exit_code != 0 and "dwóch różnych sesji" in same.output


def test_export_pdf_with_geometric_attack(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    engine.run(EXAMPLE_IMAGE, ["lsb"], ["rotation"], workspace=tmp_path)
    session = storage_mgr.current_dir(tmp_path)
    scenarios = report_mgr.detect_scenarios(storage_mgr.read_results(session))

    document = _export_without_glyph_warnings(session, caplog)

    assert report_mgr.SCENARIO_DEGRADATION in {scenario.kind for scenario in scenarios}
    assert _page_count(document) == 4 + len(scenarios)


def test_degradation_groups_split_signal_and_geometric_including_cascades(results: pd.DataFrame) -> None:
    geometric = results.iloc[:1].assign(attack="jpeg+rotation", attack_params='[{"quality": 50}, {"angle": 5.0}]')
    combined = pd.concat([results, geometric], ignore_index=True)
    table = report_mgr.scenario_table(combined, _scenario(combined, report_mgr.SCENARIO_DEGRADATION))

    groups = report_mgr.degradation_groups(table)

    assert [title for title, _ in groups] == [report_mgr.DEGRADATION_SIGNAL_TITLE, report_mgr.DEGRADATION_GEOMETRIC_TITLE]
    assert set(groups[1][1]["attack"]) == {"jpeg+rotation"}
    assert "jpeg+rotation" not in set(groups[0][1]["attack"])

    with_dl = _with_dl_rows(combined)
    dl_table = report_mgr.scenario_table(with_dl, _scenario(with_dl, report_mgr.SCENARIO_DEGRADATION))
    assert report_mgr.degradation_groups(dl_table)[0][0] == report_mgr.DEGRADATION_SIGNAL_DL_TITLE


def test_degradation_numeric_sweep_and_series_colors(results: pd.DataFrame) -> None:
    dct_series = [key for key in report_mgr.series_keys(results) if key[0] == "dct"]
    dct_only = report_mgr.select_results(results, dct_series)
    dct_table = report_mgr.scenario_table(dct_only, _scenario(dct_only, report_mgr.SCENARIO_DEGRADATION))
    sweep = report_mgr.degradation_numeric_sweep(dct_table)

    assert sweep is not None
    assert (sweep.plugin_name, sweep.param_name, sweep.min_value, sweep.max_value) == ("DCT-RDH", "quant_scale", 0.5, 1.5)

    non_numeric = dct_table.assign(params=['{"extraction_levels": "all"}' if index % 2 == 0 else '{"extraction_levels": "coarsest"}' for index in range(len(dct_table))])
    assert report_mgr.degradation_numeric_sweep(non_numeric) is None

    full_table = report_mgr.scenario_table(results, _scenario(results, report_mgr.SCENARIO_DEGRADATION))
    assert report_mgr.degradation_numeric_sweep(full_table) is None
    colors = report_mgr.series_variant_colors(full_table)
    assert colors["LSB"] == report_mgr.plugin_color("lsb")
    dct_colors = [colors["DCT-RDH (quant_scale=0.5)"], colors["DCT-RDH (quant_scale=1.0)"], colors["DCT-RDH (quant_scale=1.5)"]]
    assert len(set(dct_colors)) == 3


def test_degradation_pdf_draws_two_rows_and_suppresses_plugin_only_sweep(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    # Sesja z samym przekrojem parametru wtyczki na stałych atakach pomija SCENARIO_DEGRADATION.
    plugin_only_ws = tmp_path / "plugin_only"
    report_p = engine.run(
        EXAMPLE_IMAGE,
        [("dct", {"quant_scale": 0.5}), ("dct", {"quant_scale": 1.0}), ("dct", {"quant_scale": 1.5})],
        ["jpeg", "rotation"],
        workspace=plugin_only_ws,
    )
    assert report_p.errors == []
    plugin_only_scenarios = report_mgr.detect_scenarios(storage_mgr.read_results(storage_mgr.current_dir(plugin_only_ws)))
    assert report_mgr.SCENARIO_DEGRADATION not in {scenario.kind for scenario in plugin_only_scenarios}

    # Sesja z przebiegiem parametru ataku sygnałowego i geometrycznego generuje oba wiersze degradacji w PDF.
    attack_ws = tmp_path / "attack_sweep"
    report = engine.run(
        EXAMPLE_IMAGE,
        ["dct"],
        [[("jpeg", {"quality": "30..70..20"})], [("rotation", {"angle": "5..15..5"})]],
        workspace=attack_ws,
    )
    assert report.errors == []
    session = storage_mgr.current_dir(attack_ws)
    results_df = storage_mgr.read_results(session)
    scenarios = report_mgr.detect_scenarios(results_df)
    degradation_index = [scenario.kind for scenario in scenarios].index(report_mgr.SCENARIO_DEGRADATION)

    pages = report_mgr.report_pages(session, workspace=attack_ws)
    degradation_page = pages[4 + degradation_index]
    document = _export_without_glyph_warnings(session, caplog)

    # 2 wiersze (sygnałowe + geometryczne) × 2 metryki (BER + NCC)
    assert len(degradation_page.axes) == 4
    assert _page_count(document) == 4 + len(scenarios)


def test_session_configuration_compact_param_series_and_groups(tmp_path: Path) -> None:
    from gui import views as ui

    assert ui.format_param_series([round(0.1 + 0.2 * index, 1) for index in range(20)]) == "0.1..3.9 [krok 0.2, 20×]"
    assert ui.format_param_series([10, 20, 30, 40]) == "10..40 [krok 10, 4×]"
    assert ui.format_param_series([0.2, 0.5, 1.5, 3.0]) == "{0.2, 0.5, 1.5, 3.0}"
    assert ui.format_param_series([0.1, 0.2, 0.5, 1.0, 3.0]) == "0.1…3.0 [5×]"
    assert ui.format_param_series(["all", "coarsest"]) == "{all, coarsest}"
    assert ui.format_param_series([False, True]) == "{False, True}"

    # Przebieg 20 wartości jednej wtyczki zwija się do 1 pozycji, a benchmark 2 różnych wtyczek zostaje bez zwijania.
    sweep_requests = [("dct", {"seed": 42, "quant_scale": round(0.1 + 0.2 * index, 1), "num_sets": 4}) for index in range(20)]
    sweep_items, sweep_compacted = ui.summarize_plugin_requests(sweep_requests)
    assert sweep_compacted and len(sweep_items) == 1
    assert sweep_items[0].plugin == "dct" and "quant_scale=0.1..3.9 [krok 0.2, 20×]" in sweep_items[0].params_text

    # Dwie oddzielne grupy stałego parametru (num_sets=2 vs 4) nie mieszają się w jeden zakres.
    two_groups = [
        ("dct", {"seed": 42, "quant_scale": scale, "num_sets": num_sets})
        for num_sets in (2, 4)
        for scale in (0.5, 1.0, 1.5)
    ]
    split_items, split_compacted = ui.summarize_plugin_requests(two_groups)
    assert split_compacted and len(split_items) == 2
    assert {item.params_text for item in split_items} == {
        "quant_scale=0.5..1.5 [krok 0.5, 3×], seed=42, num_sets=2",
        "quant_scale=0.5..1.5 [krok 0.5, 3×], seed=42, num_sets=4",
    }

    # Usunięta/nieznana wtyczka użytkownika nie zgłasza błędu.
    unknown_items, unknown_compacted = ui.summarize_plugin_requests([("removed_custom", {"alpha": 1.0})])
    assert not unknown_compacted and unknown_items[0].params_text == "alpha=1.0"

    # Ataki: zakres jakości JPEG, osobna kaskada z JPEG (nie miesza się z pojedynczym JPEG) i parametr logiczny rotation.
    cascades = [
        [("jpeg", {"quality": quality})]
        for quality in (30, 50, 70)
    ] + [
        [("jpeg", {"quality": 50}), ("median", {"kernel": 3})],
        [("rotation", {"angle": 5.0, "oracle_resync": False})],
        [("rotation", {"angle": 5.0, "oracle_resync": True})],
    ]
    attack_chips, attacks_compacted = ui.summarize_attack_cascades(cascades)
    assert attacks_compacted and len(attack_chips) == 3
    labels = [chip[0] for chip in attack_chips]
    assert labels == [
        "jpeg(quality=30..70 [krok 20, 3×])",
        "jpeg(quality=50) + median(kernel=3)",
        "rotation(oracle_resync={False, True}, angle=5.0)",
    ]

    # Podpis plików sesji: wyłącznie FPR, oba pliki oraz samo results.csv.
    assert ui._session_result_locations(tmp_path, has_results=False, has_fpr=True).endswith(storage_mgr.FPR_RESULTS_NAME)
    both = ui._session_result_locations(tmp_path, has_results=True, has_fpr=True)
    assert storage_mgr.RESULTS_NAME in both and storage_mgr.FPR_RESULTS_NAME in both


def test_unified_charts_variant_colors_low_values_and_clean_hover(results: pd.DataFrame) -> None:
    from gui.views import analysis

    # 1. Jednolita paleta: 1 wariant = dokładny kolor wtyczki, sweep 1 wtyczki = plasma (3 różne kolory).
    dct_series = [key for key in report_mgr.series_keys(results) if key[0] == "dct"]
    dct_only = report_mgr.select_results(results, dct_series)
    sweep_table = report_mgr.scenario_table(dct_only, _scenario(dct_only, report_mgr.SCENARIO_ROBUSTNESS, attack="gaussian_noise"))
    sweep_colors = report_mgr.series_variant_colors(sweep_table)
    assert len(set(sweep_colors.values())) == 3

    # 2. PDF _draw_robustness: przy 1 wariancie ataku i sweepie rysuje linię + punkty bez linii progu none.
    figure = Figure(figsize=report_mgr.A4_LANDSCAPE)
    report_mgr._draw_robustness(
        figure, sweep_table, _scenario(dct_only, report_mgr.SCENARIO_ROBUSTNESS, attack="gaussian_noise"), storage_mgr.WORKSPACE_DIR
    )
    ber_axis = figure.axes[0]
    ber_annotations = [child.get_text() for child in ber_axis.texts]
    assert not any("none" in text for text in ber_annotations)
    assert ber_axis.get_ylim()[0] <= report_mgr.ZERO_FLOOR_MARGIN

    # 3. Dymek hover: 13–14 px, brak surowego NaN dla n = 1, poprawne 95% CI dla n >= 2.
    assert 13 <= analysis.HOVER_FONT_SIZE <= 14
    hover_n1 = analysis._metric_hover_lines(
        {"ncc_mean": 0.9922, "ncc_ci_low": float("nan"), "ncc_ci_high": float("nan"), "ncc_min": 0.9922, "ncc_max": 0.9922, "n": 1},
        "ncc",
    )
    assert "NaN" not in hover_n1 and "nan" not in hover_n1 and "n = 1" in hover_n1
    hover_n5 = analysis._metric_hover_lines(
        {"ncc_mean": 1.0, "ncc_ci_low": 1.0, "ncc_ci_high": 1.0, "ncc_min": 1.0, "ncc_max": 1.0, "n": 5},
        "ncc",
    )
    assert "95% CI: [1.0000; 1.0000]" in hover_n5 and "n = 5 obrazów" in hover_n5

    # 4. Etykiety punktów: 0.0000 wyraźnie widoczne, NaN (brak wtyczki w sesji) puste.
    assert analysis._bar_value_labels(pd.Series([0.0, float("nan"), 0.0047]), "ber") == ["0.0000", "", "0.0047"]

    # 5. Wykresy Plotly dla odporności: dokładna łamana dla sweepu, dot-and-interval (zero linii łączących) dla kategorii.
    sweep_frame = analysis._chart_frame(sweep_table, report_mgr.series_labels(dct_only))
    sweep_info = report_mgr.degradation_numeric_sweep(sweep_frame)
    assert sweep_info is not None
    sweep_fig = analysis._single_metric_comparison_figure(sweep_frame, "ber", include_attack=True)[0]
    analysis._apply_zero_floor(sweep_fig, "ber")
    assert sweep_fig.layout.yaxis.range[0] == pytest.approx(report_mgr.ZERO_FLOOR_MARGIN)
    line_marker_traces = [trace for trace in sweep_fig.data if getattr(trace, "mode", "") == "lines+markers"]
    assert line_marker_traces and "NaN" not in str(line_marker_traces[0].customdata)
    assert all(trace.type != "bar" for trace in sweep_fig.data)

    multi_table = report_mgr.scenario_table(results, _scenario(results, report_mgr.SCENARIO_ROBUSTNESS, attack="gaussian_noise"))
    multi_frame = analysis._chart_frame(multi_table, report_mgr.series_labels(results))
    comp_fig, comp_x_title, is_sweep = analysis._single_metric_comparison_figure(multi_frame, "ber", include_attack=True)
    assert is_sweep
    assert "quant_scale" in comp_x_title
    assert all(trace.type != "bar" for trace in comp_fig.data)
    assert any("odniesienie" in (trace.name or "") for trace in comp_fig.data)

    discrete_rows = results[(results["plugin"] == "lsb") | (results["params"] == '{"quant_scale": 1.0, "seed": 42}')]
    discrete_table = report_mgr.scenario_table(
        discrete_rows, _scenario(discrete_rows, report_mgr.SCENARIO_ROBUSTNESS, attack="gaussian_noise")
    )
    discrete_frame = analysis._chart_frame(discrete_table, report_mgr.series_labels(discrete_rows))
    discrete_fig, discrete_x_title, discrete_is_sweep = analysis._single_metric_comparison_figure(
        discrete_frame, "ber", include_attack=True
    )
    assert discrete_is_sweep is False
    assert discrete_x_title == analysis.SERIES_AXIS_TITLE
    assert discrete_fig.layout.showlegend is False
    assert all(trace.type != "bar" for trace in discrete_fig.data)
    # Brak sztucznych linii łączących między kategoriami (tylko wąsy z separatorami None, markery i etykiety).
    connecting_lines = [
        trace for trace in discrete_fig.data if getattr(trace, "mode", "") == "lines" and None not in list(trace.x)
    ]
    assert connecting_lines == []
    text_traces = [trace for trace in discrete_fig.data if getattr(trace, "mode", "") == "text"]
    assert len(text_traces) == 1 and len(text_traces[0].text) == 2


def _large_mixed_session_results() -> pd.DataFrame:
    """Syntetyczny odpowiednik sesji TEST_1: 1 wtyczka odniesienia (LSB) + 40 wariantów przebiegu (DCT-RDH)."""
    rows: list[dict[str, Any]] = []
    attacks = [
        ("none", [], 0.0),
        ("jpeg", [{"quality": 50}], 0.25),
        ("gaussian_noise", [{"seed": 42, "sigma": 5.0}], 0.18),
        ("rotation", [{"angle": 5.0, "oracle_resync": False}], 0.45),
    ]
    for image_index in range(len(IMAGES)):
        for attack, attack_params, base_level in attacks:
            rows.append(_result_row(image_index, "lsb", {"step": 5}, 0.0, attack, attack_params, base_level * 0.5))
            for step in range(40):
                scale = round(0.2 + 0.1 * step, 2)
                decay = base_level * math.exp(-0.08 * step) if attack != "none" else 0.0
                rows.append(_result_row(image_index, "dct", {"quant_scale": scale, "seed": 42}, 0.0, attack, attack_params, decay))
    return pd.DataFrame(rows, columns=list(storage_mgr.RESULT_COLUMNS))


def test_plugin_sweeps_and_large_session_readability(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    from gui.views import analysis

    # 1. Duża sesja mieszana (1 odniesienie + 40 wartości przebiegu = 41 serii): wykrywanie przebiegu i próbka przekrojowa.
    large = _large_mixed_session_results()
    quality_table = report_mgr.scenario_table(large, _scenario(large, report_mgr.SCENARIO_QUALITY))
    sweeps = report_mgr.plugin_numeric_sweeps(quality_table)
    assert list(sweeps) == ["dct"] and sweeps["dct"].param_name == "quant_scale"
    assert report_mgr.degradation_numeric_sweep(quality_table) is None

    sample = report_mgr.representative_series(quality_table, max_items=report_mgr.MAX_MARK_SERIES_PAGE)
    assert len(sample) == report_mgr.MAX_MARK_SERIES_PAGE
    assert "LSB" in sample
    assert "DCT-RDH (quant_scale=0.2)" in sample and "DCT-RDH (quant_scale=4.1)" in sample

    # 2. Wykresy porównawcze GUI dla 41 serii: brak słupków, dokładne łamane punkt-do-punktu, linia odniesienia LSB
    # oraz brak zniekształconego wykresu degradacji dla sesji z samym przebiegiem parametru wtyczki.
    labels = report_mgr.series_labels(large)
    quality_frame = analysis._chart_frame(quality_table, labels)
    q_fig, q_x_title, q_is_sweep = analysis._single_metric_comparison_figure(quality_frame, "psnr")
    assert q_is_sweep and "quant_scale" in q_x_title
    assert all(trace.type != "bar" for trace in q_fig.data)
    assert any("LSB (odniesienie:" in (trace.name or "") for trace in q_fig.data)
    assert report_mgr.SCENARIO_DEGRADATION not in {scenario.kind for scenario in report_mgr.detect_scenarios(large)}

    # 3. Raport PDF dla 41 serii: wielostronicowa macierz BER (2 strony dla 41 > 24), brak ostrzeżeń o glifach.
    session = tmp_path / "duza_sesja"
    _write_manifest(session, list(IMAGES))
    large.to_csv(storage_mgr.results_path(session), index=False)
    pages = report_mgr.report_pages(session, tmp_path)
    ber_matrix_pages = [page for page in pages if _page_title(page).startswith(report_mgr.TITLE_BER_MATRIX)]
    assert len(ber_matrix_pages) == 2
    assert _export_without_glyph_warnings(session, caplog).startswith(b"%PDF")


def test_lab_panel_keeps_open_state_across_reruns(monkeypatch: pytest.MonkeyPatch) -> None:
    import streamlit as st

    from gui import views as ui

    state: dict[str, Any] = {}
    calls: list[tuple[str, bool, str | None, str]] = []

    def fake_expander(label: str, expanded: bool = False, *, key: str | None = None, on_change: str = "ignore") -> None:
        calls.append((label, expanded, key, on_change))

    monkeypatch.setattr(st, "session_state", state)
    monkeypatch.setattr(st, "expander", fake_expander)

    # Pierwsze wejście z ?plan=1 (wyniki istnieją, więc expanded=False, ale _apply_queries ustawiło True).
    state["lab-panel"] = True
    ui.panel("Konfiguracja analizy", "lab-panel", expanded=False)
    assert state["lab-panel"] is True
    assert calls[-1] == ("Konfiguracja analizy", False, "lab-panel", "rerun")

    # Kolejny przebieg po kliknięciu „Dodaj do analizy”: warunek początkowy nadal False, element_id stały, panel otwarty.
    ui.panel("Konfiguracja analizy", "lab-panel", expanded=False)
    assert state["lab-panel"] is True
    assert calls[-1] == ("Konfiguracja analizy", False, "lab-panel", "rerun")

    # Kliknięcie długiej operacji zwija panel przez begin_operation przy tej samej sygnaturze expander i zgłasza operację.
    ui.begin_operation("lab-panel", ui.OperationSpec("Analiza pojedyncza", "Powtórz analizę."))
    ui.panel("Konfiguracja analizy", "lab-panel", expanded=True)
    assert state["lab-panel"] is False
    assert state[ui.OPERATION_KEY].status == ui.OPERATION_REQUESTED
    assert calls[-1] == ("Konfiguracja analizy", False, "lab-panel", "rerun")

    # Pierwsze wejście na czystą sesję (brak klucza w stanie): expanded=True inicjuje stan na True przy stałym argumencie False.
    state.clear()
    ui.panel("Konfiguracja analizy", "lab-panel", expanded=True)
    assert state["lab-panel"] is True
    assert calls[-1] == ("Konfiguracja analizy", False, "lab-panel", "rerun")


def _blocking_operation_script(mode: str, workspace: str) -> None:
    """Skrypt ``AppTest``: operacja z trzema kombinacjami kończona sukcesem, błędem danych albo przerwaniem po drugiej."""
    from pathlib import Path

    import streamlit as st
    from streamlit.runtime.scriptrunner_utils.exceptions import StopException

    from gui import views as ui

    ui.settle_interrupted_operation(Path(workspace), timeout_s=1.0)
    spec = ui.OperationSpec("Operacja testowa", "Powtórz operację.")
    if not st.session_state.get("started"):
        st.session_state["started"] = True
        ui.begin_operation("test-panel", spec)
        with ui.blocking_operation(spec) as operation:
            for done in (1, 2, 3):
                operation.on_progress(done, 3)
                if mode == "stop" and done == 2:
                    raise StopException()
            if mode == "error":
                raise ValueError("pusty zakres 5..1..1")
            operation.succeed("Operacja testowa zakończona.", ["img1.png: błąd kombinacji"])
    ui.operation_outcome()


@pytest.mark.parametrize("mode", ["success", "error"])
def test_blocking_operation_stores_outcome_removes_state_and_reruns(mode: str, tmp_path: Path) -> None:
    from streamlit.testing.v1 import AppTest

    from gui import views as ui

    app = AppTest.from_function(_blocking_operation_script, args=(mode, str(tmp_path)))
    app.run()

    assert not app.exception
    assert ui.OPERATION_KEY not in app.session_state
    assert ui.OPERATION_OUTCOME_KEY not in app.session_state
    assert not app.get("progress")
    if mode == "success":
        assert [element.value for element in app.success] == ["Operacja testowa zakończona."]
        assert [expander.label for expander in app.expander] == ["Błędy wykonania (1)"]
    else:
        assert not app.success
        assert app.error[0].value.startswith("ValueError: pusty zakres")


def test_interrupted_blocking_operation_keeps_state_for_next_run(tmp_path: Path) -> None:
    from streamlit.testing.v1 import AppTest

    from gui import views as ui

    app = AppTest.from_function(_blocking_operation_script, args=("stop", str(tmp_path)))
    app.run()
    operation = app.session_state[ui.OPERATION_KEY]
    assert (operation.status, operation.done, operation.total) == (ui.OPERATION_RUNNING, 2, 3)
    assert ui.OPERATION_OUTCOME_KEY not in app.session_state

    app.run()
    assert ui.OPERATION_KEY not in app.session_state
    assert [element.value for element in app.warning] == [
        "Operacja „Operacja testowa” przerwana po 2 / 3 kombinacjach. Powtórz operację."
    ]


def test_settle_interrupted_operation_waits_for_workspace_lock_release(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import contextlib
    import threading
    import time

    import streamlit as st

    from gui import views as ui

    state: dict[str, Any] = {}
    monkeypatch.setattr(st, "session_state", state)
    monkeypatch.setattr(st, "spinner", lambda *args, **kwargs: contextlib.nullcontext())
    spec = ui.OperationSpec("Atak (etap attack)", "Powtórz etap attack.")
    acquired, release = threading.Event(), threading.Event()

    def hold_lock() -> None:
        with storage_mgr.workspace_lock(tmp_path):
            acquired.set()
            release.wait(10)

    # Stary wątek kończy bieżącą kombinację: wynik powstaje dopiero po zwolnieniu blokady i obejmuje jej postęp.
    holder = threading.Thread(target=hold_lock)
    holder.start()
    assert acquired.wait(5)
    operation = ui.Operation(spec, status=ui.OPERATION_RUNNING, page="Atak", done=3, total=8)
    state[ui.OPERATION_KEY] = operation

    def finish_combination() -> None:
        operation.done = 4
        release.set()

    timer = threading.Timer(0.4, finish_combination)
    timer.start()
    started = time.monotonic()
    ui.settle_interrupted_operation(tmp_path, timeout_s=5.0)
    holder.join()
    assert time.monotonic() - started >= 0.3
    outcome = state[ui.OPERATION_OUTCOME_KEY]
    assert ui.OPERATION_KEY not in state
    assert (outcome.kind, outcome.page) == (ui.OUTCOME_INTERRUPTED, "Atak")
    assert outcome.text == "Operacja „Atak (etap attack)” przerwana po 4 / 8 kombinacjach. Powtórz etap attack."

    # Blokada zajęta dłużej niż limit: przerwanie z informacją o kombinacji kończonej w tle.
    acquired.clear()
    release.clear()
    holder = threading.Thread(target=hold_lock)
    holder.start()
    assert acquired.wait(5)
    state[ui.OPERATION_KEY] = ui.Operation(spec, status=ui.OPERATION_RUNNING, page="Atak", done=5, total=8, metrics=True)
    ui.settle_interrupted_operation(tmp_path, timeout_s=0.3)
    release.set()
    holder.join()
    text = state[ui.OPERATION_OUTCOME_KEY].text
    assert "w trakcie obliczania metryk, po 5 / 8 wierszach results.csv" in text
    assert "trwa w tle" in text

    # Silnik zakończony tuż przed przerwaniem zachowuje swój wynik; operacja zgłoszona (requested) nie jest rozstrzygana.
    finished = ui.OperationOutcome(ui.OUTCOME_SUCCESS, "Etap attack zakończony.", "Atak")
    state[ui.OPERATION_KEY] = ui.Operation(spec, status=ui.OPERATION_RUNNING, page="Atak", outcome=finished)
    ui.settle_interrupted_operation(tmp_path, timeout_s=1.0)
    assert state[ui.OPERATION_OUTCOME_KEY] is finished
    requested = ui.Operation(spec)
    state[ui.OPERATION_KEY] = requested
    ui.settle_interrupted_operation(tmp_path, timeout_s=1.0)
    assert state[ui.OPERATION_KEY] is requested


def test_per_entry_plugin_ranges_support_multiple_algorithms_and_second_param(monkeypatch: pytest.MonkeyPatch) -> None:
    import ast
    import types

    import streamlit as st

    from core import payload_mgr
    from gui import views as ui

    plugins = engine.discover_plugins()
    state: dict[str, Any] = {ui.CONFIG_REGISTRY_KEY: set()}
    monkeypatch.setattr(st, "session_state", state)

    def seed_bounds(entry_id: int, plugin_key: str, param: str, start: Any, stop: Any, step: Any) -> None:
        prefix = ui._range_key(ui.CONFIG_PLUGIN_RANGE_KEY, entry_id, plugin_key, param)
        for suffix, value in zip(ui.RANGE_BOUNDS, (start, stop, step), strict=True):
            key = ui._param_key(prefix, suffix)
            ui._seed(key, value)

    # Scenariusz 1: dwa różne algorytmy (DCT-RDH oraz CCQ-SVD) mają jednocześnie niezależne zakresy parametrów.
    entry_dct = ui.QueueEntry(1, "dct")
    entry_svd = ui.QueueEntry(2, "dwt_svd")
    state[ui._queue_key(ui.CONFIG_PREFIX)] = [entry_dct, entry_svd]
    ui._seed(ui._entry_range_enabled_key(1), True)
    ui._seed(ui._entry_range_target_key(1), "quant_scale")
    seed_bounds(1, "dct", "quant_scale", 0.5, 1.5, 0.5)
    ui._seed(ui._entry_range_enabled_key(2), True)
    seed_bounds(2, "dwt_svd", "delta", 20.0, 60.0, 20.0)

    requests = ui._state_plugin_requests(plugins)
    assert requests[0][0] == "dct" and requests[0][1]["quant_scale"] == "0.50..1.50..0.50"
    assert requests[1][0] == "dwt_svd" and requests[1][1]["delta"] == "20..60..20"
    assert ui._duplicate_groups(requests) == []
    resolved = engine.resolve_plugins(requests, payload_mgr.get_profile("A"))
    assert len(resolved) == 6
    assert sum(1 for item in resolved if item.info.key == "dct") == 3
    assert sum(1 for item in resolved if item.info.key == "dwt_svd") == 3

    # Scenariusz 2: dwa wpisy tego samego algorytmu (DCT-RDH) badające jednocześnie dwa różne parametry.
    entry_dct_second = ui.QueueEntry(3, "dct")
    state[ui._queue_key(ui.CONFIG_PREFIX)] = [entry_dct, entry_dct_second]
    ui._seed(ui._entry_range_enabled_key(3), True)
    ui._seed(ui._entry_range_target_key(3), "num_sets")
    seed_bounds(3, "dct", "num_sets", 1, 3, 1)

    same_algo_requests = ui._state_plugin_requests(plugins)
    assert same_algo_requests[0][1]["quant_scale"] == "0.50..1.50..0.50"
    assert same_algo_requests[1][1]["num_sets"] == "1..3..1"
    assert ui._duplicate_groups(same_algo_requests) == []
    same_algo_resolved = engine.resolve_plugins(same_algo_requests, payload_mgr.get_profile("A"))
    assert len(same_algo_resolved) == 6

    # Usunięcie #1 sprząta jego klucze zakresu, nie naruszając zakresu wpisu #3.
    ui._remove_queue_entry(ui.CONFIG_PREFIX, 1)
    assert ui._entry_range_enabled_key(1) not in state
    assert ui._entry_range_enabled_key(3) in state
    remaining = ui._state_plugin_requests(plugins)
    assert len(remaining) == 1 and remaining[0][1]["num_sets"] == "1..3..1"

    # Walidacja planu Kompromis parametr wtyczki – jakość (gui/views/lab.py bez uruchamiania render()).
    lab_source = Path("gui/views/lab.py").read_text(encoding="utf-8")
    tree = ast.parse(lab_source, filename="gui/views/lab.py")
    tree.body = [
        node for node in tree.body
        if not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and getattr(node.value.func, "id", "") == "render")
    ]
    lab_module = types.ModuleType("lab_under_test")
    exec(compile(tree, "gui/views/lab.py", "exec"), lab_module.__dict__)

    choice_none = ui.PluginChoice([entry_dct, entry_dct_second], ())
    assert lab_module._plugin_sweep_missing(choice_none, same_algo_requests, plugins)

    target_one = ui.PluginRangeTarget(1, 1, "dct", "quant_scale")
    target_two = ui.PluginRangeTarget(3, 2, "dct", "num_sets")
    choice_both = ui.PluginChoice([entry_dct, entry_dct_second], (target_one, target_two))
    assert lab_module._plugin_sweep_missing(choice_both, same_algo_requests, plugins) == []

    short_second = [same_algo_requests[0], ("dct", {**same_algo_requests[1][1], "num_sets": "1..2..1"})]
    missing_short = lab_module._plugin_sweep_missing(choice_both, short_second, plugins)
    assert len(missing_short) == 1 and "#2" in missing_short[0] and "num_sets" in missing_short[0]


def test_adaptive_float_spec_covers_all_plugin_and_attack_domains() -> None:
    from gui import views as ui

    alpha = ui.adaptive_float_spec(0.001, 0.9, 0.21)
    assert alpha == ui.FloatControlSpec(0.001, 3, True) and alpha.format == "%.3f"

    delta_stdm = ui.adaptive_float_spec(8.0, 255.0, 132.0)
    assert delta_stdm == ui.FloatControlSpec(1.0, 0, True) and delta_stdm.format == "%.0f"

    delta_svd = ui.adaptive_float_spec(4.0, 512.0, 52.0)
    assert delta_svd == ui.FloatControlSpec(1.0, 0, True) and delta_svd.format == "%.0f"

    quant = ui.adaptive_float_spec(0.1, 4.0, 0.7)
    assert quant == ui.FloatControlSpec(0.01, 2, True) and quant.format == "%.2f"

    sigma = ui.adaptive_float_spec(0.0, 50.0, 5.0)
    assert sigma == ui.FloatControlSpec(0.1, 1, True) and sigma.format == "%.1f"

    angle = ui.adaptive_float_spec(-180.0, 180.0, 5.0)
    assert angle == ui.FloatControlSpec(1.0, 0, True) and angle.format == "%.0f"

    fine_default = ui.adaptive_float_spec(0.0, 100.0, 0.25)
    assert fine_default == ui.FloatControlSpec(0.01, 2, True)

    huge_steps_fallback = ui.adaptive_float_spec(0.0, 1000.0, 0.005)
    assert huge_steps_fallback.use_slider is False and huge_steps_fallback.decimals == 3


def test_attack_range_targets_exclude_seed_inactive_cropping_and_cascades() -> None:
    from core import attack_mgr
    from gui import views as ui

    noise = ui.AttackEntry(1, [("gaussian_noise", attack_mgr.resolve_params("gaussian_noise"))])
    sp = ui.AttackEntry(2, [("salt_pepper", attack_mgr.resolve_params("salt_pepper"))])
    rot = ui.AttackEntry(3, [("rotation", attack_mgr.resolve_params("rotation"))])
    crop_fraction = ui.AttackEntry(4, [("cropping", attack_mgr.resolve_params("cropping"))])
    crop_region = ui.AttackEntry(
        5, [("cropping", attack_mgr.resolve_params("cropping", {"x": 50, "y": 40, "width": 200, "height": 180}))]
    )
    cascade = ui.AttackEntry(
        6,
        [
            ("jpeg", attack_mgr.resolve_params("jpeg")),
            ("median", attack_mgr.resolve_params("median")),
        ],
    )

    assert [t.param for t in ui.attack_range_targets([noise])] == ["sigma"]
    assert [t.param for t in ui.attack_range_targets([sp])] == ["amount"]
    assert [t.param for t in ui.attack_range_targets([rot])] == ["angle"]
    assert [t.param for t in ui.attack_range_targets([crop_fraction])] == ["fraction"]

    region_targets = ui.attack_range_targets([crop_region])
    assert [t.param for t in region_targets] == ["x", "y", "width", "height"]
    assert {t.param: t.low for t in region_targets}["width"] == 1
    assert {t.param: t.low for t in region_targets}["height"] == 1
    assert ui.attack_range_targets([cascade]) == []


def test_attack_entries_stable_cascade_id_and_independent_ranges(monkeypatch: pytest.MonkeyPatch) -> None:
    import streamlit as st

    from core import attack_mgr
    from gui import views as ui

    state: dict[str, Any] = {ui.CONFIG_REGISTRY_KEY: set()}
    monkeypatch.setattr(st, "session_state", state)

    entries = ui._attack_entries(ui.CONFIG_PREFIX, default=ui.default_attacks())
    assert [entry.cascade_id for entry in entries[:3]] == [1, 2, 3]
    jpeg_entry, noise_entry, sp_entry = entries[0], entries[1], entries[2]
    assert jpeg_entry.steps[0][0] == "jpeg"
    assert noise_entry.steps[0][0] == "gaussian_noise"
    assert sp_entry.steps[0][0] == "salt_pepper"

    def seed_attack_bounds(cascade_id: int, attack: str, param: str, start: Any, stop: Any, step: Any) -> None:
        prefix = ui._range_key(ui.CONFIG_ATTACK_RANGE_KEY, f"{cascade_id}-{attack}-{param}")
        for suffix, value in zip(ui.RANGE_BOUNDS, (start, stop, step), strict=True):
            ui._seed(ui._param_key(prefix, suffix), value)

    # Dwa niezależne zakresy naraz: jpeg (#1) i gaussian_noise (#2).
    ui._seed(ui._attack_range_enabled_key(jpeg_entry.cascade_id), True)
    seed_attack_bounds(jpeg_entry.cascade_id, "jpeg", "quality", 50, 90, 20)
    ui._seed(ui._attack_range_enabled_key(noise_entry.cascade_id), True)
    seed_attack_bounds(noise_entry.cascade_id, "gaussian_noise", "sigma", 2.0, 10.0, 4.0)

    attacks = ui._state_attacks()
    assert attacks[0] == [("jpeg", {"quality": "50..90..20"})]
    assert attacks[1][0][0] == "gaussian_noise" and attacks[1][0][1]["sigma"] == "2.0..10.0..4.0"
    assert attacks[2][0][0] == "salt_pepper" and attacks[2][0][1]["amount"] == 0.01
    expanded = engine.resolve_cascades(attacks)
    assert sum(1 for cascade in expanded if cascade[0][0] == "jpeg") == 3
    assert sum(1 for cascade in expanded if cascade[0][0] == "gaussian_noise") == 3

    # Usunięcie wcześniejszego ataku (#1 jpeg) sprząta jego klucze i nie przesuwa zakresu #2 na sąsiedni atak.
    ui._remove_step(ui.CONFIG_PREFIX, jpeg_entry.cascade_id, 0)
    assert ui._attack_range_enabled_key(jpeg_entry.cascade_id) not in state
    assert ui._attack_range_enabled_key(noise_entry.cascade_id) in state
    remaining_attacks = ui._state_attacks()
    assert remaining_attacks[0][0][0] == "gaussian_noise" and remaining_attacks[0][0][1]["sigma"] == "2.0..10.0..4.0"
    assert remaining_attacks[1][0][0] == "salt_pepper" and remaining_attacks[1][0][1]["amount"] == 0.01

    # Dopisanie drugiego kroku zamienia pozycję #2 w kaskadę i wyłącza/sprząta jej klucze zakresu.
    ui._store_step(
        ui.StepEditorTarget(ui.CONFIG_PREFIX, noise_entry.cascade_id, None, 1),
        ("median", attack_mgr.resolve_params("median")),
    )
    assert ui._attack_range_enabled_key(noise_entry.cascade_id) not in state
    cascade_attacks = ui._state_attacks()
    assert len(cascade_attacks[0]) == 2 and cascade_attacks[0][0][1]["sigma"] == 5.0


def test_default_range_windows_live_validation_and_lab_three_columns() -> None:
    import ast
    import types

    from core import attack_mgr
    from gui import views as ui

    # Domyślne zakresy min..max z krokiem dającym ~10 równomiernie rozłożonych punktów.
    jpeg_target = ui.step_range_targets("jpeg", attack_mgr.resolve_params("jpeg"), cascade_id=1)[0]
    assert ui._attack_range_domain(jpeg_target)[2] == (1, 100, 11)

    median_target = ui.step_range_targets("median", attack_mgr.resolve_params("median"), cascade_id=2)[0]
    assert ui._attack_range_domain(median_target)[2] == (1, 31, 4)

    plugins = engine.discover_plugins()
    dct_defaults = ui._plugin_range_domain(plugins["dct"].config["params"]["quant_scale"])[3]
    assert dct_defaults == (0.1, 4.0, 0.43)
    dwt_svd_defaults = ui._plugin_range_domain(plugins["dwt_svd"].config["params"]["delta"])[3]
    assert dwt_svd_defaults == (4.0, 512.0, 56.0)
    dwt_level_defaults = ui._plugin_range_domain(plugins["dwt"].config["params"]["level"])[3]
    assert dwt_level_defaults == (1, 4, 1)

    # Walidacja na żywo: start < stop, step > 0, ODD_PARAMS i skrócony podgląd > 8 wartości.
    ok_jpeg = ui.validate_range("60..90..5", is_int=True, low=1, high=100)
    assert ok_jpeg.valid and ok_jpeg.values == (60, 65, 70, 75, 80, 85, 90)
    assert ui.validate_range("90..60..5", is_int=True, low=1, high=100).valid is False
    assert ui.validate_range("60..60..5", is_int=True, low=1, high=100).valid is False
    assert ui.validate_range("60..90..0", is_int=True, low=1, high=100).valid is False
    assert ui.validate_range("1..13..2", is_int=True, low=1, high=31, odd_only=True).valid is True
    assert ui.validate_range("1..13..1", is_int=True, low=1, high=31, odd_only=True).valid is False
    assert ui.validate_range("2..14..2", is_int=True, low=1, high=31, odd_only=True).valid is False
    assert ui.format_range_values((1, 2, 3, 4, 5, 6, 7, 8, 9, 10)) == "1, 2, 3, …, 10"

    # Lab: kreator 3-kolumnowy i walidacja wielozakresowa w _attack_sweep_missing.
    lab_source = Path("gui/views/lab.py").read_text(encoding="utf-8")
    tree = ast.parse(lab_source, filename="gui/views/lab.py")
    tree.body = [
        node for node in tree.body
        if not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and getattr(node.value.func, "id", "") == "render")
    ]
    lab_module = types.ModuleType("lab_g2_test")
    exec(compile(tree, "gui/views/lab.py", "exec"), lab_module.__dict__)

    assert lab_module.CONFIGURATION_COLUMNS == 3
    jpeg_entry = ui.AttackEntry(1, [("jpeg", attack_mgr.resolve_params("jpeg"))])
    median_entry = ui.AttackEntry(2, [("median", attack_mgr.resolve_params("median"))])
    assert lab_module._attack_sweep_missing(ui.AttackChoice([jpeg_entry], ())) != []
    short_val = ui.validate_range("60..70..10", is_int=True, low=1, high=100)
    short_choice = ui.AttackChoice([jpeg_entry], (ui.AttackRange(jpeg_target, "60..70..10", short_val),))
    assert len(lab_module._attack_sweep_missing(short_choice)) == 1
    ok_median = ui.validate_range("1..13..2", is_int=True, low=1, high=31, odd_only=True)
    both_ok = ui.AttackChoice(
        [jpeg_entry, median_entry],
        (ui.AttackRange(jpeg_target, "60..90..5", ok_jpeg), ui.AttackRange(median_target, "1..13..2", ok_median)),
    )
    assert lab_module._attack_sweep_missing(both_ok) == []
    assert ui.range_missing(both_ok) == []
    bad_val = ui.validate_range("1..13..1", is_int=True, low=1, high=31, odd_only=True)
    bad_choice = ui.AttackChoice([median_entry], (ui.AttackRange(median_target, "1..13..1", bad_val),))
    assert len(ui.range_missing(bad_choice)) == 1


def test_lab_stage_grid_plugin_and_attack_filters(monkeypatch: pytest.MonkeyPatch) -> None:
    import streamlit as st

    from gui import views as ui

    lab_module = _load_lab_module("lab_plugin_filter_test")
    state: dict[str, Any] = {}
    shown: list[list[str]] = []

    def fake_selectbox(label: str, options: Sequence[str], *, key: str, format_func: Any) -> str:
        shown.append([format_func(option) for option in options])
        return state.get(key, options[0])

    monkeypatch.setattr(st, "session_state", state)
    monkeypatch.setattr(st, "selectbox", fake_selectbox)

    all_option = ui.ALL_OPTION
    plugin_key = lab_module.PREVIEW_PLUGIN_KEY
    attack_key = lab_module.PREVIEW_ATTACK_KEY

    def preview(key: str, values: Sequence[str]) -> str:
        return ui.all_or_one_choice("Filtr", key, values, str.upper)

    assert preview(plugin_key, ["lsb"]) == all_option
    assert shown == []

    keys = ["lsb", "dct"]
    assert preview(plugin_key, keys) == all_option
    assert shown[-1] == [all_option, "LSB", "DCT"]

    state[plugin_key] = "dct"
    assert preview(plugin_key, keys) == "dct"

    state[plugin_key] = "dwt_svd"
    assert preview(plugin_key, keys) == all_option
    assert plugin_key not in state

    rows = pd.DataFrame({"plugin": ["lsb", "lsb", "dct", "dct"], "attack": ["none", "jpeg", "none", "jpeg+median"]})
    state[plugin_key] = "dct"
    state[attack_key] = "jpeg+median"
    selected_attack = preview(attack_key, report_mgr.ordered_attacks(rows["attack"]))
    mask = ui.all_or_one_mask(rows["plugin"], preview(plugin_key, keys)) & ui.all_or_one_mask(rows["attack"], selected_attack)
    assert rows[mask].index.tolist() == [3]
    assert ui.all_or_one_mask(rows["attack"], all_option).all()
    assert ui.attack_option_label("jpeg+median") == "jpeg + median"


def _load_lab_module(name: str = "lab_g3_test") -> Any:
    """Wczytuje moduł ``gui/views/lab.py`` bez wywołania końcowego ``render()`` (testy jednostkowe reguł)."""
    return _load_view_module("gui/views/lab.py", name)


def _load_view_module(script: str, name: str) -> Any:
    """Wczytuje skrypt strony GUI ``script`` bez wywołania końcowego ``render()`` (testy jednostkowe reguł)."""
    import ast
    import types

    source = Path(script).read_text(encoding="utf-8")
    tree = ast.parse(source, filename=script)
    tree.body = [
        node
        for node in tree.body
        if not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and getattr(node.value.func, "id", "") == "render")
    ]
    module = types.ModuleType(name)
    exec(compile(tree, script, "exec"), module.__dict__)
    return module


def _fake_plugin_info(
    key: str,
    name: str,
    *,
    summary: str = "algorytm testowy",
    title: str = "Test algorithm",
    profiles: Sequence[str] = ("Profile_A", "Profile_B"),
    is_blind: bool = True,
    visible: bool = False,
) -> engine.PluginInfo:
    from plugins.base_plugin import BasePlugin

    class _DummyPlugin(BasePlugin):
        def embed(self, image: np.ndarray, payload_bits: np.ndarray) -> np.ndarray:
            return image

        def extract(
            self,
            watermarked_image: np.ndarray,
            expected_length: int = 1024,
            reference_image: np.ndarray | None = None,
        ) -> np.ndarray:
            return np.zeros(expected_length, dtype=np.uint8)

    config: dict[str, Any] = {
        "name": name,
        "version": "1.0.0",
        "summary": summary,
        "source": {"title": title, "authors": ["A. Autor"], "year": 2024, "venue": "Test", "identifier": "DOI 0"},
        "domain": "DWT",
        "supported_colorspaces": ["Grayscale"],
        "supported_profiles": list(profiles),
        "max_capacity_bits": 4096 if "Profile_B" in profiles else 1024,
        "is_blind": is_blind,
        "requires_gpu": False,
        "params": {
            "strength": {
                "default": 1.0,
                "type": "float",
                "min": 0.1,
                "max": 5.0,
                "tunable": True,
                "symbol": "α",
                "description": "Siła testowa.",
            }
        },
    }
    if visible:
        config[engine.VISIBLE_CONFIG_KEY] = True
    return engine.PluginInfo(key=key, path=f"workspace/plugins/{key}_plugin.py", config=config, plugin_class=_DummyPlugin, user=True)


def test_plan_range_isolation_prevents_leaks_across_all_five_plans(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import streamlit as st

    from gui import views as ui

    lab = _load_lab_module("lab_g3_isolation")
    plugins = {key: engine.get_plugin(key) for key in ("dct", "lsb")}
    state: dict[str, Any] = {ui.CONFIG_REGISTRY_KEY: set()}
    monkeypatch.setattr(st, "session_state", state)

    entry_dct = ui.QueueEntry(1, "dct")
    entry_lsb = ui.QueueEntry(2, "lsb")
    state[ui._queue_key(ui.CONFIG_PREFIX)] = [entry_dct, entry_lsb]
    ui._seed(ui._entry_range_enabled_key(1), True)
    ui._seed(ui._entry_range_target_key(1), "quant_scale")
    plugin_prefix = ui._range_key(ui.CONFIG_PLUGIN_RANGE_KEY, 1, "dct", "quant_scale")
    for suffix, value in zip(ui.RANGE_BOUNDS, (0.5, 1.5, 0.5), strict=True):
        ui._seed(ui._param_key(plugin_prefix, suffix), value)

    attack_entries = ui._attack_entries(ui.CONFIG_PREFIX, default=ui.default_attacks())
    jpeg_entry = attack_entries[0]
    ui._seed(ui._attack_range_enabled_key(jpeg_entry.cascade_id), True)
    attack_prefix = ui._range_key(ui.CONFIG_ATTACK_RANGE_KEY, f"{jpeg_entry.cascade_id}-jpeg-quality")
    for suffix, value in zip(ui.RANGE_BOUNDS, (50, 90, 20), strict=True):
        ui._seed(ui._param_key(attack_prefix, suffix), value)

    # Domyślne shared_configuration zachowuje oba zakresy (dla zakładek Osadzanie / Atak).
    unfiltered = ui.shared_configuration(plugins)
    assert unfiltered.plugins[0][1]["quant_scale"] == "0.50..1.50..0.50"
    assert unfiltered.attacks[0] == [("jpeg", {"quality": "50..90..20"})]

    folder = tmp_path / "obrazy"
    folder.mkdir()
    shutil.copy(EXAMPLE_IMAGE, folder / "a.png")
    shutil.copy(EXAMPLE_IMAGE, folder / "b.png")

    for plan in lab.PLANS:
        contract = lab.PLAN_CONTRACTS[plan]
        config = ui.shared_configuration(
            plugins,
            allow_plugin_ranges=contract.allow_plugin_ranges,
            allow_attack_ranges=contract.allow_attack_ranges,
        )
        source = EXAMPLE_IMAGE if not contract.uses_folder else folder
        with_attacks = not contract.is_fpr
        cli = lab._cli_command(plan, source, config, with_attacks)

        if contract.allow_plugin_ranges:
            assert config.plugins[0][1]["quant_scale"] == "0.50..1.50..0.50"
            assert "0.50..1.50..0.50" in cli
        else:
            assert not engine.is_range(config.plugins[0][1]["quant_scale"])
            assert "0.50..1.50..0.50" not in cli

        if contract.allow_attack_ranges:
            assert config.attacks[0] == [("jpeg", {"quality": "50..90..20"})]
            assert "jpeg:quality=50..90..20" in cli
        else:
            assert not engine.is_range(config.attacks[0][0][1]["quality"])
            assert "50..90..20" not in cli

        if not contract.allow_plugin_ranges and not contract.allow_attack_ranges:
            assert ".." not in cli

    # Błędny zakres ukryty w innym planie nie blokuje Planu 2 ani Planu 4.
    bad_plugin_val = ui.validate_range("2.0..1.0..0.5", is_int=False, low=0.1, high=4.0)
    bad_plugin_range = ui.PluginRange(ui.PluginRangeTarget(1, 1, "dct", "quant_scale"), "2.0..1.0..0.5", bad_plugin_val)
    bad_attack_val = ui.validate_range("90..50..10", is_int=True, low=1, high=100)
    jpeg_target = ui.step_range_targets("jpeg", jpeg_entry.steps[0][1], cascade_id=jpeg_entry.cascade_id, number=1)[0]
    bad_attack_range = ui.AttackRange(jpeg_target, "90..50..10", bad_attack_val)

    compare_config = ui.shared_configuration(plugins, allow_plugin_ranges=False, allow_attack_ranges=False)
    assert (
        lab._missing_choices(
            lab.PLAN_COMPARE,
            folder,
            ui.PluginChoice([entry_dct, entry_lsb], (bad_plugin_range.target,), (bad_plugin_range,)),
            ui.AttackChoice(attack_entries, (bad_attack_range,)),
            compare_config,
            plugins,
        )
        == []
    )


def test_plan_guardrails_readiness_profile_b_fpr_and_study_size(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import streamlit as st

    from core import attack_mgr
    from gui import views as ui

    lab = _load_lab_module("lab_g3_guardrails")
    dct_info = engine.get_plugin("dct")
    lsb_info = engine.get_plugin("lsb")
    dwt_dct_info = engine.get_plugin("dwt_dct")
    hidden_like = _fake_plugin_info("hidden", "HiDDeN", profiles=("Profile_A",), is_blind=True)
    registry = {"dct": dct_info, "lsb": lsb_info, "dwt_dct": dwt_dct_info, "hidden": hidden_like}

    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    one_dir = tmp_path / "one"
    one_dir.mkdir()
    shutil.copy(EXAMPLE_IMAGE, one_dir / "img1.png")
    two_dir = tmp_path / "two"
    two_dir.mkdir()
    shutil.copy(EXAMPLE_IMAGE, two_dir / "img1.png")
    shutil.copy(EXAMPLE_IMAGE, two_dir / "img2.png")

    jpeg_entry = ui.AttackEntry(1, [("jpeg", attack_mgr.resolve_params("jpeg"))])
    median_entry = ui.AttackEntry(2, [("median", attack_mgr.resolve_params("median"))])
    jpeg_target = ui.step_range_targets("jpeg", jpeg_entry.steps[0][1], cascade_id=1, number=1)[0]
    median_target = ui.step_range_targets("median", median_entry.steps[0][1], cascade_id=2, number=2)[0]

    def make_config(
        *,
        profile: str = "A",
        mode: str = engine.PAYLOAD_LOGO,
        plugins_req: list[ui.PluginRequest] | None = None,
        attacks_req: list[ui.AttackCascade] | None = None,
        folder: Path | None = two_dir,
    ) -> ui.SharedConfiguration:
        return ui.SharedConfiguration(
            source_kind=ui.SOURCE_KIND_FOLDER,
            image=EXAMPLE_IMAGE,
            folder=folder,
            payload=ui.PayloadSettings(profile, mode, payload_mgr.DEFAULT_RANDOM_SEED),
            logo=engine.DEFAULT_LOGO,
            plugins=plugins_req if plugins_req is not None else [("dct", dct_info.default_params())],
            attacks=attacks_req if attacks_req is not None else [list(jpeg_entry.steps), list(median_entry.steps)],
        )

    entry_dct = ui.QueueEntry(1, "dct")
    entry_lsb = ui.QueueEntry(2, "lsb")
    entry_hidden = ui.QueueEntry(3, "hidden")
    entry_non_blind = ui.QueueEntry(4, "dwt_dct")
    fixed_attacks = ui.AttackChoice([jpeg_entry, median_entry], ())

    # Plan 1: pojedynczy obraz, zgodność profilu (HiDDeN w Profilu B zablokowany).
    assert lab._missing_choices(lab.PLAN_SINGLE, EXAMPLE_IMAGE, ui.PluginChoice([entry_dct]), fixed_attacks, make_config(), registry) == []
    assert any("obrazu nośnego" in item for item in lab._missing_choices(lab.PLAN_SINGLE, None, ui.PluginChoice([entry_dct]), fixed_attacks, make_config(), registry))
    hidden_b_missing = lab._missing_choices(
        lab.PLAN_SINGLE,
        EXAMPLE_IMAGE,
        ui.PluginChoice([entry_hidden]),
        fixed_attacks,
        make_config(profile="B", plugins_req=[("hidden", hidden_like.default_params())]),
        registry,
    )
    assert len(hidden_b_missing) == 1 and "HiDDeN" in hidden_b_missing[0] and "obsługuje: A" in hidden_b_missing[0]
    assert lab._missing_choices(
        lab.PLAN_SINGLE,
        EXAMPLE_IMAGE,
        ui.PluginChoice([entry_hidden]),
        fixed_attacks,
        make_config(profile="A", plugins_req=[("hidden", hidden_like.default_params())]),
        registry,
    ) == []

    # Plan 2: >= 2 algorytmy, pusty folder blokuje, Profil B + HiDDeN blokuje.
    assert any("co najmniej 2 algorytmów" in item for item in lab._missing_choices(lab.PLAN_COMPARE, two_dir, ui.PluginChoice([entry_dct]), fixed_attacks, make_config(), registry))
    assert any("co najmniej 1 obrazem" in item for item in lab._missing_choices(lab.PLAN_COMPARE, empty_dir, ui.PluginChoice([entry_dct, entry_lsb]), fixed_attacks, make_config(), registry))
    assert lab._missing_choices(
        lab.PLAN_COMPARE,
        two_dir,
        ui.PluginChoice([entry_dct, entry_lsb]),
        fixed_attacks,
        make_config(plugins_req=[("dct", dct_info.default_params()), ("lsb", lsb_info.default_params())]),
        registry,
    ) == []

    # Plan 3: poprawny zakres >= 3 wartości, błąd ODD_PARAMS, podgląd rozmiaru badania.
    ok_jpeg_val = ui.validate_range("60..90..5", is_int=True, low=1, high=100, min_values=report_mgr.MIN_SWEEP_VALUES)
    ok_attack_choice = ui.AttackChoice([jpeg_entry, median_entry], (ui.AttackRange(jpeg_target, "60..90..5", ok_jpeg_val),))
    sweep_attack_cfg = make_config(
        plugins_req=[("dct", dct_info.default_params()), ("lsb", lsb_info.default_params())],
        attacks_req=[[("jpeg", {"quality": "60..90..5"})], list(median_entry.steps)],
    )
    assert lab._missing_choices(lab.PLAN_ATTACK_SWEEP, two_dir, ui.PluginChoice([entry_dct, entry_lsb]), ok_attack_choice, sweep_attack_cfg, registry) == []
    size_p3 = lab._study_size(lab.PLAN_ATTACK_SWEEP, two_dir, ui.PluginChoice([entry_dct, entry_lsb]), ok_attack_choice, sweep_attack_cfg, registry, with_attacks=True)
    assert size_p3 == lab.StudySize(images=2, plugin_variants=2, attack_variants=9)
    assert size_p3.rows == 36
    assert "2 obrazy × 2 warianty algorytmów × 9 wariantów ataków (8 + none) = 36 wierszy results.csv." in lab._format_study_size(size_p3)

    bad_odd = ui.validate_range("1..13..1", is_int=True, low=1, high=31, odd_only=True, min_values=report_mgr.MIN_SWEEP_VALUES)
    bad_odd_choice = ui.AttackChoice([median_entry], (ui.AttackRange(median_target, "1..13..1", bad_odd),))
    assert any("parzystego kroku" in item for item in lab._missing_choices(lab.PLAN_ATTACK_SWEEP, two_dir, ui.PluginChoice([entry_dct]), bad_odd_choice, make_config(), registry))

    short_jpeg = ui.validate_range("60..70..10", is_int=True, low=1, high=100, min_values=report_mgr.MIN_SWEEP_VALUES)
    assert short_jpeg.valid is False and "wymagane co najmniej 3" in (short_jpeg.error or "")

    # Plan 4: zakres wtyczki >= 3 wartości + stała wtyczka referencyjna + rozmiar badania.
    dct_target = ui.PluginRangeTarget(1, 1, "dct", "quant_scale")
    ok_dct_val = ui.validate_plugin_range(dct_info, "quant_scale", "0.5..1.5..0.5", min_values=report_mgr.MIN_SWEEP_VALUES)
    p4_choice = ui.PluginChoice([entry_dct, entry_lsb], (dct_target,), (ui.PluginRange(dct_target, "0.5..1.5..0.5", ok_dct_val),))
    p4_cfg = make_config(
        plugins_req=[("dct", {**dct_info.default_params(), "quant_scale": "0.5..1.5..0.5"}), ("lsb", lsb_info.default_params())],
        attacks_req=[list(jpeg_entry.steps)],
    )
    assert lab._missing_choices(lab.PLAN_PLUGIN_SWEEP, two_dir, p4_choice, ui.AttackChoice([jpeg_entry]), p4_cfg, registry) == []
    size_p4 = lab._study_size(lab.PLAN_PLUGIN_SWEEP, two_dir, p4_choice, ui.AttackChoice([jpeg_entry]), p4_cfg, registry, with_attacks=True)
    assert size_p4 == lab.StudySize(images=2, plugin_variants=4, attack_variants=2)
    assert size_p4.rows == 16

    # Plan 5 (FPR): nieślepa wtyczka wymaga >= 2 obrazów; ślepa działa na 1 obrazie; ostrzeżenie dla logo i przełączenie na random(42).
    fpr_non_blind_one = lab._missing_choices(
        lab.PLAN_FPR,
        one_dir,
        ui.PluginChoice([entry_non_blind]),
        ui.AttackChoice([]),
        make_config(mode=engine.PAYLOAD_RANDOM, plugins_req=[("dwt_dct", dwt_dct_info.default_params())], folder=one_dir),
        registry,
    )
    assert len(fpr_non_blind_one) == 1 and "co najmniej 2 obrazami" in fpr_non_blind_one[0] and "DWT-DCT" in fpr_non_blind_one[0]
    assert lab._missing_choices(
        lab.PLAN_FPR,
        two_dir,
        ui.PluginChoice([entry_non_blind]),
        ui.AttackChoice([]),
        make_config(mode=engine.PAYLOAD_RANDOM, plugins_req=[("dwt_dct", dwt_dct_info.default_params())], folder=two_dir),
        registry,
    ) == []
    assert lab._missing_choices(
        lab.PLAN_FPR,
        one_dir,
        ui.PluginChoice([entry_lsb]),
        ui.AttackChoice([]),
        make_config(mode=engine.PAYLOAD_RANDOM, plugins_req=[("lsb", lsb_info.default_params())], folder=one_dir),
        registry,
    ) == []

    fpr_logo_warnings = lab._plan_warnings(
        lab.PLAN_FPR,
        ui.PluginChoice([entry_lsb]),
        ui.AttackChoice([]),
        make_config(mode=engine.PAYLOAD_LOGO, plugins_req=[("lsb", lsb_info.default_params())]),
        registry,
    )
    assert any("Bin(K, 1/2)" in msg for msg in fpr_logo_warnings)
    assert lab._plan_warnings(
        lab.PLAN_FPR,
        ui.PluginChoice([entry_lsb]),
        ui.AttackChoice([]),
        make_config(mode=engine.PAYLOAD_RANDOM, plugins_req=[("lsb", lsb_info.default_params())]),
        registry,
    ) == []

    state: dict[str, Any] = {ui.CONFIG_PAYLOAD_KEY: engine.PAYLOAD_LOGO, ui.CONFIG_SEED_KEY: 7, ui.CONFIG_REGISTRY_KEY: set()}
    monkeypatch.setattr(st, "session_state", state)
    lab._switch_to_fpr_random()
    assert state[ui.CONFIG_PAYLOAD_KEY] == engine.PAYLOAD_RANDOM
    assert state[ui.CONFIG_SEED_KEY] == payload_mgr.DEFAULT_RANDOM_SEED
    assert {ui.CONFIG_PAYLOAD_KEY, ui.CONFIG_SEED_KEY} <= state[ui.CONFIG_REGISTRY_KEY]


def test_plan_warnings_density_and_visible_plugins() -> None:
    from core import attack_mgr
    from gui import views as ui

    lab = _load_lab_module("lab_g3_warnings")
    lsb_info = engine.get_plugin("lsb")
    dct_info = engine.get_plugin("dct")
    visible_info = _fake_plugin_info("cocoa_demo", "COCOA", is_blind=False, visible=True)
    described_visible_info = _fake_plugin_info(
        "described_demo",
        "DESC",
        summary="widoczne znakowanie adaptacyjne w 5-poziomowej DWT 9/7",
        title="A visible watermarking algorithm based on COCOA",
    )
    registry = {"lsb": lsb_info, "dct": dct_info, "cocoa_demo": visible_info}

    assert ui.is_visible_watermark_plugin(visible_info) is True
    assert ui.is_visible_watermark_plugin(described_visible_info) is False
    assert ui.is_visible_watermark_plugin(lsb_info) is False
    assert ui.is_visible_watermark_plugin(dct_info) is False

    base_config = ui.SharedConfiguration(
        source_kind=ui.SOURCE_KIND_IMAGE,
        image=EXAMPLE_IMAGE,
        folder=None,
        payload=ui.PayloadSettings("A", engine.PAYLOAD_RANDOM, 42),
        logo=engine.DEFAULT_LOGO,
        plugins=[("cocoa_demo", visible_info.default_params())],
        attacks=[],
    )

    # Widoczna wtyczka solo (Plan 1) vs mieszana z niewidoczną (Plan 2), obie nieblokujące.
    solo_visible = lab._plan_warnings(lab.PLAN_SINGLE, ui.PluginChoice([ui.QueueEntry(1, "cocoa_demo")]), ui.AttackChoice([]), base_config, registry)
    assert len(solo_visible) == 1 and "spoza klasy znakowania niewidocznego" in solo_visible[0] and "COCOA" in solo_visible[0]

    mixed_visible = lab._plan_warnings(
        lab.PLAN_COMPARE,
        ui.PluginChoice([ui.QueueEntry(1, "cocoa_demo"), ui.QueueEntry(2, "lsb")]),
        ui.AttackChoice([]),
        base_config,
        registry,
    )
    assert len(mixed_visible) == 1 and "Mieszanie znakowania widocznego" in mixed_visible[0] and "COCOA" in mixed_visible[0]

    # Ostrzeżenie gęstości zakresu (> 15 wartości) pojawia się wyłącznie w planie, który ten zakres dopuszcza.
    jpeg_entry = ui.AttackEntry(1, [("jpeg", attack_mgr.resolve_params("jpeg"))])
    jpeg_target = ui.step_range_targets("jpeg", jpeg_entry.steps[0][1], cascade_id=1, number=1)[0]
    dense_attack_val = ui.validate_range("10..100..5", is_int=True, low=1, high=100, min_values=report_mgr.MIN_SWEEP_VALUES)
    dense_attack_choice = ui.AttackChoice([jpeg_entry], (ui.AttackRange(jpeg_target, "10..100..5", dense_attack_val),))
    assert any("19 wartości" in msg for msg in lab._plan_warnings(lab.PLAN_ATTACK_SWEEP, ui.PluginChoice([ui.QueueEntry(1, "lsb")]), dense_attack_choice, base_config, registry))
    assert lab._plan_warnings(lab.PLAN_COMPARE, ui.PluginChoice([ui.QueueEntry(1, "lsb")]), dense_attack_choice, base_config, registry) == []

    dct_target = ui.PluginRangeTarget(1, 1, "dct", "quant_scale")
    dense_plugin_val = ui.validate_plugin_range(dct_info, "quant_scale", "0.1..3.5..0.2", min_values=report_mgr.MIN_SWEEP_VALUES)
    dense_plugin_choice = ui.PluginChoice([ui.QueueEntry(1, "dct")], (dct_target,), (ui.PluginRange(dct_target, "0.1..3.5..0.2", dense_plugin_val),))
    assert any("18 wartości" in msg for msg in lab._plan_warnings(lab.PLAN_PLUGIN_SWEEP, dense_plugin_choice, ui.AttackChoice([]), base_config, registry))
    assert lab._plan_warnings(lab.PLAN_COMPARE, dense_plugin_choice, ui.AttackChoice([]), base_config, registry) == []


def test_session_plugins_caption_summarizes_sweeps_and_multiple_plugins() -> None:
    from gui import views as ui

    sweep_manifest = {
        "plugins": [
            {"path": "plugins/classic/dwt_svd_plugin.py", "params": {"delta": float(value), "seed": 42}}
            for value in (4, 60, 116, 172, 228)
        ]
    }
    sweep_caption = ui.session_plugins_caption(sweep_manifest)
    assert sweep_caption.startswith("algorytm: CCQ-SVD (")
    assert sweep_caption.count("CCQ-SVD") == 1
    assert "delta=4.0..228.0 [krok 56, 5×]" in sweep_caption

    single_manifest = {
        "plugins": [{"path": "plugins/classic/dct_plugin.py", "params": {"quant_scale": 1.0, "num_sets": 2, "seed": 42}}]
    }
    single_caption = ui.session_plugins_caption(single_manifest)
    assert single_caption.startswith("algorytm: DCT-RDH (")
    assert "quant_scale=1.0" in single_caption

    multi_manifest = {
        "plugins": [
            {"path": "plugins/classic/lsb_plugin.py", "params": {"step": 1, "lower_bit_plane": 0, "seed": 42}},
            {"path": "plugins/classic/dct_plugin.py", "params": {"quant_scale": 1.0, "num_sets": 2, "seed": 42}},
        ]
    }
    assert ui.session_plugins_caption(multi_manifest) == "algorytmy: LSB, DCT-RDH"

    mixed_manifest = {
        "plugins": [
            *sweep_manifest["plugins"],
            {"path": "plugins/classic/dct_plugin.py", "params": {"quant_scale": 1.0, "num_sets": 2, "seed": 42}},
        ]
    }
    mixed_caption = ui.session_plugins_caption(mixed_manifest)
    assert mixed_caption.startswith("algorytmy: CCQ-SVD (delta=4.0..228.0 [krok 56, 5×]")
    assert mixed_caption.endswith(", DCT-RDH")
    assert mixed_caption.count("CCQ-SVD") == 1


MIN_PALETTE_COLOR_DISTANCE: float = 10.0
"""Najmniejsza dopuszczalna różnica CIEDE2000 dwóch kolorów algorytmów na wspólnym wykresie GUI."""


def test_g4_wcag_palettes_contrast_heatmap_colorscales_and_redundant_encodings() -> None:
    import matplotlib
    from matplotlib.colors import to_hex as mpl_to_hex

    # 1. Paleta ciemnego GUI (WCAG >= 3.0 na tle kafelka z gui/theme.css) i PDF (WCAG >= 3.0 na #FFFFFF).
    css = (PROJECT_ROOT / "gui" / "theme.css").read_text(encoding="utf-8")
    neutral_tile = css.split('[class*="st-key-tile-neutral-"] {')[1].split("}")[0]
    assert f"background-color: {report_mgr.GUI_BACKGROUND_HEX};" in neutral_tile
    assert len(report_mgr.GUI_PLUGIN_PALETTE) == 10
    assert len(report_mgr.PDF_PLUGIN_PALETTE) == 10
    for color in report_mgr.GUI_PLUGIN_PALETTE:
        assert report_mgr.wcag_contrast_ratio(color, report_mgr.GUI_BACKGROUND_HEX) >= 3.0, color
    for color in report_mgr.PDF_PLUGIN_PALETTE:
        assert report_mgr.wcag_contrast_ratio(color, report_mgr.PDF_BACKGROUND_HEX) >= 3.0, color
    for color in report_mgr.GUI_PLUGIN_PALETTE:
        shades = [report_mgr.variant_color(color, index, 8, dark_theme=True) for index in range(8)]
        assert min(report_mgr.wcag_contrast_ratio(shade, report_mgr.GUI_BACKGROUND_HEX) for shade in shades) >= 3.0, color
    lab_colors = [rgb2lab([[to_rgb(color)]])[0, 0] for color in report_mgr.GUI_PLUGIN_PALETTE]
    assert min(deltaE_ciede2000(*pair) for pair in itertools.combinations(lab_colors, 2)) > MIN_PALETTE_COLOR_DISTANCE
    for color in report_mgr.GUI_COMPARISON_COLORS:
        assert report_mgr.wcag_contrast_ratio(color, report_mgr.GUI_BACKGROUND_HEX) >= 3.0
    for color in report_mgr.PDF_COMPARISON_COLORS:
        assert report_mgr.wcag_contrast_ratio(color, report_mgr.PDF_BACKGROUND_HEX) >= 3.0

    # 2. Percepcyjne skale map ciepła i automatyczny kontrast tekstu >= 4.5:1 w każdym punkcie skali.
    assert report_mgr.DEFAULT_HEATMAP_COLORSCALE == "inferno"
    assert report_mgr.HEATMAP_COLORSCALES == ("inferno", "cividis", "viridis", "YlGnBu")
    with pytest.raises(ValueError, match="Nieznana skala"):
        report_mgr.resolve_heatmap_colorscale("RdYlGn_r")
    for cs in report_mgr.HEATMAP_COLORSCALES:
        assert report_mgr.resolve_heatmap_colorscale(cs) == cs
        cmap = matplotlib.colormaps[cs]
        for value in (0.0, 0.125, 0.25, 0.375, 0.5):
            text_color = report_mgr.heatmap_cell_text_color(value, 0.0, 0.5, cs)
            cell_hex = mpl_to_hex(cmap(value / 0.5)[:3])
            assert report_mgr.wcag_contrast_ratio(text_color, cell_hex) >= 4.5

    # 3. Redundantne pary (marker, styl linii) dla Plotly i PDF.
    plotly_pairs = [report_mgr.series_encoding(idx, backend="plotly") for idx in range(8)]
    pdf_pairs = [report_mgr.series_encoding(idx, backend="pdf") for idx in range(8)]
    assert len(set(plotly_pairs)) == 8
    assert len(set(pdf_pairs)) == 8


def test_g4_pareto_frontier_subfamilies_uncertainty_and_waves_strength(results: pd.DataFrame) -> None:
    # 1. Empiryczna frontiera Pareto (wyższy PSNR, niższy BER).
    points = pd.DataFrame(
        {
            "label": ["A", "B_dom", "C", "D_dom", "E"],
            "psnr_mean": [38.0, 39.0, 42.0, 41.0, 45.0],
            "ber_mean": [0.02, 0.05, 0.04, 0.06, 0.10],
        }
    )
    frontier = report_mgr.pareto_frontier(points, "psnr_mean", "ber_mean")
    assert list(frontier["label"]) == ["A", "C", "E"]

    # 2. Podrodziny ataków (Wszystkie klasyczne, Sygnałowe, Geometryczne, Kaskady, Ataki DL) i podsumowanie.
    geom = results[results["attack"] == "gaussian_noise"].assign(attack="rotation", attack_params='[{"angle": 5.0}]')
    rich = _with_dl_rows(pd.concat([results, geom], ignore_index=True))
    available = report_mgr.available_attack_subfamilies(rich)
    assert available == [
        report_mgr.SUBFAMILY_CLASSICAL_ALL,
        report_mgr.SUBFAMILY_SIGNAL,
        report_mgr.SUBFAMILY_GEOMETRIC,
        report_mgr.SUBFAMILY_CASCADES,
        report_mgr.SUBFAMILY_DL,
    ]
    sub_table = report_mgr.tradeoff_subfamily_table(rich, available)
    assert set(sub_table[report_mgr.SUBFAMILY_COLUMN]) == set(available)
    summary_table = report_mgr.subfamily_summary_table(rich)
    assert not summary_table.empty
    assert "BER: Sygnałowe" in summary_table.columns and "BER: Geometryczne" in summary_table.columns
    assert "BER: Kaskady" in summary_table.columns and "BER: Ataki DL" in summary_table.columns

    # 3. Niepewność: 95% CI, IQR [Q1–Q3] i min–max; przy n = 1 wszystkie granice to NaN.
    quality = report_mgr.scenario_table(results, _scenario(results, report_mgr.SCENARIO_QUALITY))
    for mode in report_mgr.UNCERTAINTY_MODES:
        lo, hi = report_mgr.uncertainty_bounds(quality, "psnr", mode)
        assert lo.notna().all() and hi.notna().all() and (lo <= hi).all()
    single = report_mgr.scenario_table(
        results[results["image"] == IMAGES[0]],
        _scenario(results[results["image"] == IMAGES[0]], report_mgr.SCENARIO_QUALITY),
    )
    for mode in report_mgr.UNCERTAINTY_MODES:
        lo, hi = report_mgr.uncertainty_bounds(single, "psnr", mode)
        assert lo.isna().all() and hi.isna().all()

    # 4. WAVES Degradation: wykrywanie parametru siły ataku, tabela PSNR@BER=0.15 / SSIM@BER=0.15 i złączenie TPR@0.1%FPR.
    deg_table = report_mgr.scenario_table(results, _scenario(results, report_mgr.SCENARIO_DEGRADATION))
    lsb_jpeg = deg_table[(deg_table["plugin"] == "lsb") & (deg_table["attack"] == "jpeg")]
    sweep_info = report_mgr.attack_strength_param(lsb_jpeg)
    assert sweep_info is not None and sweep_info[0] == "quality"
    assert report_mgr.attack_strength_param(deg_table[deg_table["attack"] == "jpeg+gaussian_noise"]) is None

    psnr_strength = report_mgr.attack_strength_table(deg_table, x_metric="attack_psnr")
    ssim_strength = report_mgr.attack_strength_table(deg_table, x_metric="attack_ssim")
    assert not psnr_strength.empty and "PSNR@BER=0.15 [dB]" in psnr_strength.columns
    assert not ssim_strength.empty and "SSIM@BER=0.15" in ssim_strength.columns
    lsb_crossing = float(psnr_strength[psnr_strength[report_mgr.SERIES_AXIS_TITLE] == "LSB"]["PSNR@BER=0.15 [dB]"].iloc[0])
    assert 35.5 < lsb_crossing < 39.25

    fpr_data = report_mgr.fpr_tables(_synthetic_fpr_results(), results)
    deg_tpr = report_mgr.degradation_with_tpr(deg_table, fpr_data.tpr)
    assert f"{report_mgr.TPR_AT_FPR_METRIC}{report_mgr.MEAN_SUFFIX}" in deg_tpr.columns
    assert deg_tpr[f"{report_mgr.TPR_AT_FPR_METRIC}{report_mgr.MEAN_SUFFIX}"].notna().all()


def test_g4_analysis_no_loess_ber_inversion_refs_and_timing_log(results: pd.DataFrame) -> None:
    from gui.views import analysis

    # 1. Brak wygładzania (LOESS, splajny, dopasowanie wielomianu) w kodzie wykresów GUI.
    assert _smoothing_uses(PROJECT_ROOT / "gui" / "views" / "analysis.py") == []

    # 2. Wspólny wykres wieloalgorytmiczny SCENARIO_ATTACK_PARAM (plugin=None) zawiera oba algorytmy.
    overview = _scenario(results, report_mgr.SCENARIO_ATTACK_PARAM, plugin=None, attack="jpeg", param="quality")
    overview_table = report_mgr.scenario_table(results, overview)
    assert set(overview_table["plugin"]) == {"dct", "lsb"}

    # 3. Stałe wtyczki referencyjne dla SCENARIO_PLUGIN_PARAM.
    plugin_sweep = _scenario(results, report_mgr.SCENARIO_PLUGIN_PARAM, plugin="dct", param="quant_scale")
    refs = report_mgr.plugin_param_references(results, plugin_sweep)
    assert set(refs["plugin"]) == {"lsb"}

    # 4. Macierz BER: percepcyjna skala barw + jawne wyróżnienie inwersji bitów (BER > 0.5).
    inverted = results.copy()
    inverted.loc[(inverted["plugin"] == "lsb") & (inverted["attack"] == "gaussian_noise"), "ber"] = 0.62
    ber_table = report_mgr.scenario_table(inverted, _scenario(inverted, report_mgr.SCENARIO_BER_MATRIX))
    ber_frame = analysis._chart_frame(ber_table, report_mgr.series_labels(inverted))
    matrix = analysis._ber_matrix_figure(ber_frame, colorscale="cividis")
    fig = matrix.figure
    assert matrix.has_inversion is True
    assert len(fig.layout.shapes) == 1
    assert any("0.6200*" in str(ann.text) for ann in fig.layout.annotations)
    assert "Inwersja bitów" in str(fig.data[0].customdata)

    # 5. Skala log10 w Timing dla rozpiętości >= 2 rzędów wielkości.
    timing_small = pd.DataFrame({"embed_time_s_mean": [0.01, 0.05], "extract_time_s_mean": [0.005, 0.02]})
    timing_wide = pd.DataFrame({"embed_time_s_mean": [0.001, 0.5], "extract_time_s_mean": [0.002, 0.01]})
    assert report_mgr.should_use_log_timing(timing_small) is False
    assert report_mgr.should_use_log_timing(timing_wide) is True


CROP_FRACTION_PARAMS: str = storage_mgr.canonical_json(
    [{"x": 0, "y": 0, "width": 0, "height": 0, "oracle_resync": False, "fraction": 0.1}]
)
CROP_REGION_PARAMS: str = storage_mgr.canonical_json(
    [{"x": 10, "y": 20, "width": 100, "height": 50, "oracle_resync": True, "fraction": 0.1}]
)


def _attack_variants(attacks: Sequence[tuple[str, list[dict[str, Any]]]]) -> pd.DataFrame:
    from gui.views import analysis

    frame = pd.DataFrame(
        {"attack": [name for name, _ in attacks], "attack_params": [storage_mgr.canonical_json(params) for _, params in attacks]}
    )
    frame[analysis.ATTACK_COLUMN] = [analysis.ui.attack_label(row) for row in frame.to_dict("records")]
    return frame


def test_analysis_short_attack_labels_drop_inactive_params() -> None:
    from gui.views import analysis

    assert analysis._short_attack_label("cropping", CROP_FRACTION_PARAMS) == "cropping(fraction=0.1)"
    assert (
        analysis._short_attack_label("cropping", CROP_REGION_PARAMS)
        == "cropping(height=50, oracle_resync=True, width=100, x=10, y=20)"
    )
    rotation = storage_mgr.canonical_json([{"angle": 5.0, "oracle_resync": False}])
    assert analysis._short_attack_label("rotation", rotation) == "rotation(angle=5.0)"
    noise = storage_mgr.canonical_json([{"seed": 42, "sigma": 5.0}])
    assert analysis._short_attack_label("gaussian_noise", noise) == "gaussian_noise(sigma=5.0)"
    cascade = storage_mgr.canonical_json([{"quality": 50}, {"seed": 42, "sigma": 5.0}])
    assert analysis._short_attack_label("jpeg+gaussian_noise", cascade) == "jpeg(quality=50) + gaussian_noise(sigma=5.0)"
    assert analysis._short_attack_label(metrics.NO_ATTACK, "[]") == metrics.NO_ATTACK
    breakable = analysis._breakable_attack_label("gaussian_noise(sigma=5.0)")
    assert breakable == f"gaussian_noise{analysis.ZERO_WIDTH_SPACE}(sigma=5.0)"
    assert breakable.replace(analysis.ZERO_WIDTH_SPACE, "") == "gaussian_noise(sigma=5.0)"

    full_crop = analysis.ui.attack_label({"attack": "cropping", "attack_params": CROP_FRACTION_PARAMS})
    assert len(full_crop) > 60
    assert len(analysis._short_attack_label("cropping", CROP_FRACTION_PARAMS)) < 25

    # Warianty różniące się wyłącznie ziarnem zachowują pełne etykiety, aby kolumny mapy ciepła się nie scaliły.
    variants = _attack_variants(
        [
            ("gaussian_noise", [{"seed": 1, "sigma": 5.0}]),
            ("gaussian_noise", [{"seed": 2, "sigma": 5.0}]),
            ("cropping", json.loads(CROP_FRACTION_PARAMS)),
        ]
    )
    labels = analysis._attack_axis_labels(variants)
    assert labels["gaussian_noise(seed=1, sigma=5.0)"] == "gaussian_noise(seed=1, sigma=5.0)"
    assert labels["gaussian_noise(seed=2, sigma=5.0)"] == "gaussian_noise(seed=2, sigma=5.0)"
    assert labels[full_crop] == "cropping(fraction=0.1)"
    assert len(set(labels.values())) == len(labels)


def test_analysis_matrix_heights_short_ticks_colorbar_and_missing_cells(results: pd.DataFrame) -> None:
    from gui.views import analysis

    assert 40 <= analysis.BER_MATRIX_ROW_HEIGHT <= 44
    assert -40 <= analysis.BER_MATRIX_TICK_ANGLE <= -35
    short_ticks = ["none", "cropping(fraction=0.1)"]
    long_ticks = ["none", "cropping(height=50, oracle_resync=True, width=100, x=10, y=20)"]
    reserve = analysis._tick_label_reserve(short_ticks)
    assert analysis._matrix_height(6, short_ticks) == 6 * analysis.BER_MATRIX_ROW_HEIGHT + analysis.CHART_MARGIN["t"] + reserve
    assert analysis._matrix_height(10, short_ticks) - analysis._matrix_height(6, short_ticks) == 4 * analysis.BER_MATRIX_ROW_HEIGHT
    assert analysis._matrix_height(1, short_ticks) == analysis.BER_MATRIX_MIN_PLOT_HEIGHT + analysis.CHART_MARGIN["t"] + reserve
    assert analysis._matrix_height(6, long_ticks) > analysis._matrix_height(6, short_ticks)

    ber_table = report_mgr.scenario_table(results, _scenario(results, report_mgr.SCENARIO_BER_MATRIX))
    frame = analysis._chart_frame(ber_table, report_mgr.series_labels(results))
    gap = frame[~((frame["plugin"] == "lsb") & (frame["attack"] == "jpeg+gaussian_noise"))]
    ber = analysis._ber_matrix_figure(gap)
    ber_ticks = list(ber.figure.layout.xaxis.ticktext)
    assert ber.figure.layout.xaxis.tickangle == analysis.BER_MATRIX_TICK_ANGLE
    assert "gaussian_noise(sigma=5.0)" in ber_ticks
    assert not any("seed" in tick for tick in ber_ticks)
    assert "gaussian_noise(seed=42, sigma=5.0)" in str(ber.figure.data[0].customdata)
    assert ber.height == analysis._matrix_height(ber.n_series, ber_ticks)
    colorbar = ber.figure.data[0].colorbar
    assert colorbar.title.text == analysis.BER_COLORBAR_TITLE
    assert tuple(colorbar.tickvals) == analysis.BER_COLORBAR_TICKS
    assert ber.has_missing is True
    assert any(annotation.text == report_mgr.MISSING_VALUE for annotation in ber.figure.layout.annotations)

    tpr = report_mgr.fpr_tables(_synthetic_fpr_results(), results).tpr
    tpr_gap = tpr[~((tpr["plugin"] == "lsb") & (tpr["attack"] == "jpeg"))]
    tpr_matrix = analysis._tpr_matrix_figure(tpr_gap, "inferno")
    tpr_ticks = list(tpr_matrix.figure.layout.xaxis.ticktext)
    assert tpr_matrix.figure.layout.xaxis.tickangle == analysis.BER_MATRIX_TICK_ANGLE
    assert not any("seed" in tick for tick in tpr_ticks)
    assert tpr_matrix.height == analysis._matrix_height(tpr_matrix.n_series, tpr_ticks)
    assert tuple(tpr_matrix.figure.data[0].colorbar.tickvals) == analysis.TPR_COLORBAR_TICKS
    assert tpr_matrix.has_missing is True
    assert any(annotation.text == report_mgr.MISSING_VALUE for annotation in tpr_matrix.figure.layout.annotations)


def test_analysis_mark_grid_one_column_per_attack_and_grid_size() -> None:
    from gui.views import analysis

    assert analysis.MARK_GRID_SIZE == 128
    assert analysis.MARK_COLUMN_WIDTH >= analysis.MARK_GRID_SIZE
    assert analysis.MARK_GRID_MAX_COLUMNS == 24

    rows = pd.DataFrame(
        [
            ("LSB", "jpeg", "jpeg:quality=50"),
            ("LSB", "none", "none"),
            ("DCT", "none", "none"),
            ("DCT", "rotation", "rotation:angle=5.0"),
            ("DCT", "jpeg", "jpeg:quality=50"),
            ("DCT", "jpeg", "jpeg:quality=90"),
        ],
        columns=[analysis.SERIES_COLUMN, "attack", analysis.ATTACK_COLUMN],
    )
    attacks = analysis._mark_attacks(rows)
    assert attacks[:3] == ["none", "jpeg:quality=50", "jpeg:quality=90"]
    assert sorted(attacks) == sorted(set(rows[analysis.ATTACK_COLUMN]))

    for count in (1, 11, 18, 24, 25, 49):
        labels = [f"A{index}" for index in range(count)]
        pages = analysis._mark_attack_pages(labels)
        assert [label for page in pages for label in page] == labels
        assert len(pages) == math.ceil(count / analysis.MARK_GRID_MAX_COLUMNS)
        assert max(len(page) for page in pages) <= analysis.MARK_GRID_MAX_COLUMNS
    assert analysis._mark_grid_width(1) == analysis.MARK_COLUMN_WIDTH
    assert analysis._mark_grid_width(11) == 11 * analysis.MARK_COLUMN_WIDTH + 10 * analysis.MARK_COLUMN_GAP

    for side in (32, 64):
        logo = (np.indices((side, side)).sum(axis=0) % 2 * 255).astype(np.uint8)
        enlarged = report_mgr.enlarge_logo(logo, analysis.MARK_GRID_SIZE)
        factor = analysis.MARK_GRID_SIZE // side
        assert enlarged.shape == (analysis.MARK_GRID_SIZE, analysis.MARK_GRID_SIZE)
        assert np.array_equal(enlarged[::factor, ::factor], logo)
        assert set(np.unique(enlarged)) <= {0, 255}


def test_analysis_degradation_legends_clear_of_x_axis_title(results: pd.DataFrame) -> None:
    import plotly.graph_objects as go

    from gui import views as ui
    from gui.views import analysis

    table = report_mgr.scenario_table(results, _scenario(results, report_mgr.SCENARIO_DEGRADATION))
    frame = analysis._chart_frame(table, report_mgr.series_labels(results))
    colors = analysis._gui_variant_colors(frame)
    attacks = report_mgr.attack_names(frame)
    symbols = {attack: analysis.ATTACK_SYMBOLS[index % len(analysis.ATTACK_SYMBOLS)] for index, attack in enumerate(attacks)}
    figure = analysis._degradation_series_figure(frame, "attack_psnr", "ber", colors, symbols)

    series_legend = figure.layout.legend
    assert series_legend.orientation == "h" and series_legend.yanchor == "bottom" and series_legend.y > 1.0
    assert series_legend.title.text.startswith(analysis.SERIES_AXIS_TITLE)
    marker_legend = figure.layout[analysis.ATTACK_MARKER_LEGEND]
    assert marker_legend.orientation == "v" and marker_legend.xanchor == "left" and marker_legend.x > 1.0
    assert marker_legend.title.text == analysis.ATTACK_LEGEND_TITLE
    assert marker_legend.itemclick is False and marker_legend.itemdoubleclick is False
    marker_names = [trace.name for trace in figure.data if trace.legend == analysis.ATTACK_MARKER_LEGEND]
    assert marker_names == list(attacks)
    series_names = {trace.name for trace in figure.data if trace.showlegend is not False and trace.legend is None}
    assert series_names and not series_names & set(attacks)

    analysis._apply_font_scale(figure, ui.FONT_SCALES[ui.FONT_SIZE_LARGE], analysis.DEGRADATION_SWEEP_HEIGHT)
    assert figure.layout.legend.font.size == figure.layout[analysis.ATTACK_MARKER_LEGEND].font.size
    assert figure.layout[analysis.ATTACK_MARKER_LEGEND].font.size > analysis.CHART_FONT_SIZE
    assert analysis._legend_names(go.Figure()) == ["legend"]


def _all_page_texts(pages: Sequence[Figure]) -> list[str]:
    texts: list[str] = []
    for page in pages:
        if page.get_suptitle():
            texts.append(page.get_suptitle())
        texts.extend(item.get_text() for item in page.texts)
        for axis in page.axes:
            if axis.get_title():
                texts.append(axis.get_title())
            if axis.get_xlabel():
                texts.append(axis.get_xlabel())
            if axis.get_ylabel():
                texts.append(axis.get_ylabel())
            texts.extend(item.get_text() for item in axis.texts)
            legend = axis.get_legend()
            if legend is not None:
                texts.extend(item.get_text() for item in legend.get_texts())
    return texts


SMOOTHING_MODULES: tuple[str, ...] = ("scipy.interpolate", "statsmodels")
SMOOTHING_NAMES: frozenset[str] = frozenset(
    {"lowess", "savgol_filter", "polyfit", "UnivariateSpline", "make_interp_spline", "CubicSpline", "interp1d", "gaussian_filter1d"}
)


def _smoothing_uses(path: Path) -> list[str]:
    """Importy i nazwy wygładzania (LOESS, splajny, dopasowanie wielomianu, linia ``spline`` Plotly) w kodzie modułu."""
    uses: list[str] = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and (node.module or "").startswith(SMOOTHING_MODULES):
            uses.append(str(node.module))
        elif isinstance(node, ast.Import):
            uses.extend(alias.name for alias in node.names if alias.name.startswith(SMOOTHING_MODULES))
        elif isinstance(node, ast.Name) and node.id in SMOOTHING_NAMES:
            uses.append(node.id)
        elif isinstance(node, ast.Attribute) and node.attr in SMOOTHING_NAMES:
            uses.append(node.attr)
        elif isinstance(node, ast.Constant) and node.value == "spline":
            uses.append("spline")
        elif isinstance(node, ast.keyword) and node.arg == "trendline":
            uses.append("trendline")
    return uses


def _longest_plotted_line(pages: Sequence[Figure]) -> int:
    """Najwięcej wierzchołków jednej linii wykresu na stronach PDF; krzywa wygładzona miała ich co najmniej 32."""
    return max((len(line.get_xdata()) for page in pages for axis in page.axes for line in axis.get_lines()), default=0)


def _series_points_limit(table: pd.DataFrame) -> int:
    """Najwięcej punktów jednej serii: seria zmienia wariant ataku albo wariant algorytmu, więc większa z tych liczb."""
    return max(len(table.drop_duplicates(["plugin", "params"])), len(table.drop_duplicates(["attack", "attack_params"])))


def test_g5_pdf_hygiene_no_loess_no_md_no_rdylgn_and_single_plugin_layout(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    # 1. Zakaz czerwono-zielonej skali RdYlGn_r w kodzie generatora PDF.
    report_source = Path("core/report_mgr.py").read_text(encoding="utf-8")
    assert "RdYlGn_r" not in report_source

    # 2. Brak wygładzania w kodzie generatora PDF: linie łączą wyłącznie punkty pomiarowe.
    assert _smoothing_uses(PROJECT_ROOT / "core" / "report_mgr.py") == []

    # 3. Regresja z pkt 14.8: sesja z 1 wtyczką i 14 wariantami ataków bez ostrzeżeń constrained_layout ani glifów.
    single_session = tmp_path / "single_plugin_14"
    _write_manifest(single_session, list(IMAGES))
    attacks_14 = [
        ("none", [], 0.0),
        ("jpeg", [{"quality": 35}], 0.40),
        ("jpeg", [{"quality": 75}], 0.20),
        ("gaussian_noise", [{"seed": 42, "sigma": 2.0}], 0.10),
        ("gaussian_noise", [{"seed": 42, "sigma": 5.0}], 0.18),
        ("gaussian_noise", [{"seed": 42, "sigma": 10.0}], 0.35),
        ("salt_pepper", [{"amount": 0.01, "seed": 42}], 0.15),
        ("gaussian_blur", [{"kernel": 3, "sigma": 1.0}], 0.20),
        ("median", [{"kernel": 3}], 0.20),
        ("rotation", [{"angle": 5.0, "oracle_resync": False}], 0.45),
        ("scaling", [{"factor": 0.5}], 0.30),
        ("cropping", [{"fraction": 0.1, "height": 0, "oracle_resync": False, "width": 0, "x": 0, "y": 0}], 0.30),
        ("dl_regen", [{"quality": 3}], 0.47),
        ("dl_adv", [{"epsilon": 4.0}], 0.15),
    ]
    rows_14 = [_result_row(i, "lsb", {"step": 5}, 0.0, a, ap, lvl) for i in range(2) for a, ap, lvl in attacks_14]
    pd.DataFrame(rows_14, columns=list(storage_mgr.RESULT_COLUMNS)).to_csv(storage_mgr.results_path(single_session), index=False)

    pages = report_mgr.report_pages(single_session, workspace=tmp_path)
    document = _export_without_glyph_warnings(single_session, caplog, workspace=tmp_path)
    assert document.startswith(b"%PDF")
    assert _page_count(document) == len(pages)
    assert _longest_plotted_line(pages) <= len(attacks_14)

    # 4. Zero wycieków .md / § / LOESS na żadnej stronie PDF (w tym _thresholds_pages).
    all_texts = _all_page_texts(pages)
    assert not [text for text in all_texts if ".md" in text or "§" in text or "LOESS" in text]


def test_g5_pdf_ber_matrix_colorscales_and_ber_inversion(
    results: pd.DataFrame, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    inverted = results.copy()
    inverted.loc[(inverted["plugin"] == "lsb") & (inverted["attack"] == "gaussian_noise"), "ber"] = 0.62
    session = tmp_path / "ber_inversion"
    _write_manifest(session, list(IMAGES))
    inverted.to_csv(storage_mgr.results_path(session), index=False)

    for scale in ("inferno", "cividis"):
        pages = report_mgr.report_pages(session, workspace=tmp_path, heatmap_colorscale=scale)
        ber_page = next(page for page in pages if _page_title(page).startswith(report_mgr.TITLE_BER_MATRIX))
        axis = ber_page.axes[0]
        image = axis.images[0]
        assert image.get_cmap().name == scale
        assert to_hex(image.get_cmap().get_over()[:3]).upper() == report_mgr.BER_INVERSION_OVER_COLOR.upper()
        assert any("0.6200*" in text.get_text() for text in axis.texts)
        assert len(axis.patches) >= 1
        assert any("inwersję bitów (BER > 0.5" in " ".join(text.get_text().split()) for text in ber_page.texts)
        document = _export_without_glyph_warnings(session, caplog, workspace=tmp_path, heatmap_colorscale=scale)
        assert document.startswith(b"%PDF")


def test_g5_pdf_all_five_plans_pareto_subfamilies_refs_marks_and_timing_log(
    results: pd.DataFrame, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    # Plan 1 (n=1) + Plan 2/3/4 (wiele podrodzin, przebieg ataku, przebieg wtyczki + wtyczka referencyjna, szeroki Timing).
    geom = results[results["attack"] == "gaussian_noise"].assign(attack="rotation", attack_params='[{"angle": 5.0}]')
    rich = _with_dl_rows(pd.concat([results, geom], ignore_index=True))
    rich.loc[rich["plugin"] == "dct", "embed_time_s"] = 1.2
    rich.loc[rich["plugin"] == "lsb", "embed_time_s"] = 0.002

    session_rich = tmp_path / "rich_all"
    _write_manifest(session_rich, list(IMAGES))
    rich.to_csv(storage_mgr.results_path(session_rich), index=False)
    pages_rich = report_mgr.report_pages(session_rich, workspace=tmp_path)
    doc_rich = _export_without_glyph_warnings(session_rich, caplog, workspace=tmp_path)
    assert doc_rich.startswith(b"%PDF") and _page_count(doc_rich) == len(pages_rich)
    assert _longest_plotted_line(pages_rich) <= _series_points_limit(rich)

    # Tradeoff: 2 panele (kompromis + podrodziny ataków) i frontiera Pareto.
    tradeoff_page = next(page for page in pages_rich if _page_title(page).startswith(report_mgr.TITLE_TRADEOFF))
    assert len(tradeoff_page.axes) == 2
    legend_labels = [text.get_text() for text in tradeoff_page.axes[0].get_legend().get_texts()]
    assert any("Frontiera Pareto" in label for label in legend_labels)
    assert tradeoff_page.axes[1].get_title(loc="left") == "Odporność według podrodzin ataków"

    # Wspólny wieloalgorytmiczny wykres attack_param (2 panele BER + NCC) oraz szczegóły (3 panele).
    overview_ap = next(
        page for page in pages_rich if _page_title(page).startswith("Wpływ parametru jpeg.quality na BER i NCC wszystkich algorytmów")
    )
    assert len(overview_ap.axes) == 2
    detail_ap = next(
        page for page in pages_rich if _page_title(page).startswith("BER, NCC i PSNR po ataku w funkcji jpeg.quality – DCT-RDH")
    )
    assert len(detail_ap.axes) == 3

    # Przebieg parametru wtyczki: pozioma linia referencyjna stałej wtyczki LSB.
    plugin_param_page = next(
        page for page in pages_rich if _page_title(page).startswith("PSNR, SSIM, BER i NCC w funkcji quant_scale")
    )
    quality_legend = [text.get_text() for text in plugin_param_page.axes[0].get_legend().get_texts()]
    assert any("LSB (odniesienie)" in label for label in quality_legend)

    # Timing: rozpiętość >= 100x przełącza oś Y na skalę log10 z opisem osi.
    timing_page = next(page for page in pages_rich if _page_title(page).startswith(report_mgr.TITLE_TIMING))
    assert timing_page.axes[0].get_yscale() == "log"
    assert "skala log10" in timing_page.axes[0].get_ylabel()

    # Plan 1 (n=1): adnotacja n = 1, brak błędów.
    single_n = results[results["image"] == IMAGES[0]].copy()
    session_n1 = tmp_path / "plan1_n1"
    _write_manifest(session_n1, [IMAGES[0]])
    single_n.to_csv(storage_mgr.results_path(session_n1), index=False)
    pages_n1 = report_mgr.report_pages(session_n1, workspace=tmp_path)
    assert _longest_plotted_line(pages_n1) <= _series_points_limit(single_n)
    quality_n1 = next(page for page in pages_n1 if _page_title(page).startswith(report_mgr.TITLE_QUALITY))
    assert any(report_mgr.SINGLE_IMAGE_NOTE in " ".join(text.get_text().split()) for text in quality_n1.texts)
    assert _export_without_glyph_warnings(session_n1, caplog, workspace=tmp_path).startswith(b"%PDF")

    # Plan 4 (duża sesja 41 serii): _draw_marks używa representative_series() zamiast naiwnego series[:10].
    large = _large_mixed_session_results()
    session_large = tmp_path / "large_marks"
    _write_manifest(session_large, list(IMAGES))
    large.to_csv(storage_mgr.results_path(session_large), index=False)
    pages_large = report_mgr.report_pages(session_large, workspace=tmp_path)
    assert _longest_plotted_line(pages_large) <= _series_points_limit(large)
    marks_page = next(page for page in pages_large if _page_title(page).startswith(report_mgr.TITLE_MARKS))
    row_labels = [axis.get_ylabel().replace("\n", " ") for axis in marks_page.axes if axis.get_ylabel()]
    assert "LSB" in row_labels
    assert any("4.1" in label for label in row_labels)
    assert "próbka przekrojowa" in marks_page.get_suptitle()
    assert not [text for text in _all_page_texts(pages_large) if ".md" in text or "§" in text or "LOESS" in text]

    # Plan 5 (FPR + TPR@FPR): PDF bez ostrzeżeń i bez .md/§.
    session_fpr = tmp_path / "plan5_fpr"
    _write_manifest(session_fpr, list(IMAGES))
    results.to_csv(storage_mgr.results_path(session_fpr), index=False)
    _synthetic_fpr_results().to_csv(storage_mgr.fpr_results_path(session_fpr), index=False)
    pages_fpr = report_mgr.report_pages(session_fpr, workspace=tmp_path)
    assert not [text for text in _all_page_texts(pages_fpr) if ".md" in text or "§" in text or "LOESS" in text]
    assert _export_without_glyph_warnings(session_fpr, caplog, workspace=tmp_path).startswith(b"%PDF")


def test_g5_pdf_session_comparison_colors_cli_and_hygiene(
    results: pd.DataFrame, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    # 1. Porównanie dyskretne (Profil A vs Profil B) używa kontrastowej pary #0072B2 vs #D55E00.
    discrete_a = results[(results["plugin"] == "lsb") | (results["params"] == '{"quant_scale": 1.0, "seed": 42}')]
    discrete_b = _profile_b(discrete_a)
    s1 = tmp_path / "sesja_a"
    s2 = tmp_path / "sesja_b"
    _write_manifest(s1, list(IMAGES))
    _write_manifest(s2, list(IMAGES))
    discrete_a.to_csv(storage_mgr.results_path(s1), index=False)
    discrete_b.to_csv(storage_mgr.results_path(s2), index=False)

    pages = report_mgr.report_pages(s1, workspace=tmp_path, compare_session=s2)
    doc = _export_without_glyph_warnings(s1, caplog, workspace=tmp_path, compare_session=s2)
    assert doc.startswith(b"%PDF") and _page_count(doc) == len(pages)
    assert not [text for text in _all_page_texts(pages) if ".md" in text or "§" in text or "LOESS" in text]
    assert _longest_plotted_line(pages) <= _series_points_limit(discrete_a)

    chart_page = next(page for page in pages if page.axes and page.get_suptitle().startswith(report_mgr.TITLE_COMPARISON))
    scatter_colors = [
        to_hex(col.get_facecolors()[0]).upper()
        for col in chart_page.axes[0].collections
        if len(col.get_facecolors())
    ]
    assert scatter_colors == [color.upper() for color in report_mgr.PDF_COMPARISON_COLORS]

    # 2. Porównanie przez CLI: report --session previous --compare current --pdf <plik>.
    workspace = tmp_path / "cli_ws"
    for profile in ("A", "B"):
        assert engine.run(EXAMPLE_IMAGE, ["lsb", "dct"], ["jpeg"], profile=profile, workspace=workspace).errors == []
    monkeypatch.setattr(storage_mgr, "session_slot_dir", functools.partial(storage_mgr.session_slot_dir, workspace=workspace))
    pdf_out = tmp_path / "compare_report.pdf"
    result = CliRunner().invoke(cli_app.app, ["report", "--session", "previous", "--compare", "current", "--pdf", str(pdf_out)])
    assert result.exit_code == 0, result.output
    assert pdf_out.is_file() and pdf_out.read_bytes().startswith(b"%PDF")


def _delete_forms_script(kind: str) -> None:
    """Skrypt ``AppTest``: formularz usuwania sesji zapisanych albo presetów z listą z bieżącego przebiegu."""
    from session_delete_forms import _render_delete, _render_preset_delete

    from core import storage_mgr

    if kind == "session":
        _render_delete(storage_mgr.list_saved_sessions())
    else:
        _render_preset_delete(storage_mgr.list_presets())


@pytest.mark.parametrize("kind", ["session", "preset"])
def test_delete_confirmation_does_not_carry_over_to_another_item(kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from streamlit.testing.v1 import AppTest

    names = ["pierwszy", "drugi"]
    if kind == "session":
        engine.run(EXAMPLE_IMAGE, ["lsb"], workspace=tmp_path)
        for name in names:
            storage_mgr.save_session(name, tmp_path)
        listed = functools.partial(storage_mgr.list_saved_sessions, tmp_path)
    else:
        preset = storage_mgr.load_preset(storage_mgr.list_presets()[0])
        for name in names:
            storage_mgr.save_preset(name, {**preset, "name": name}, workspace=tmp_path)
        listed = functools.partial(storage_mgr.list_presets, tmp_path)
    for function in ("list_saved_sessions", "delete_saved_session", "list_presets", "load_preset", "delete_preset"):
        monkeypatch.setattr(storage_mgr, function, functools.partial(getattr(storage_mgr, function), workspace=tmp_path))
    monkeypatch.setitem(sys.modules, "session_delete_forms", _load_view_module("gui/views/session.py", "session_delete_forms"))
    app = AppTest.from_function(_delete_forms_script, args=(kind,), default_timeout=30).run()

    app.selectbox[0].set_value("pierwszy").run()
    app.checkbox[0].check().run()
    assert app.checkbox[0].value and not app.button[0].disabled
    app.selectbox[0].set_value("drugi").run()
    assert not app.checkbox[0].value and app.button[0].disabled
    assert sorted(listed()) == sorted(names)

    app.checkbox[0].check().run()
    app.button[0].click().run()
    assert not app.exception and "drugi" in app.success[0].value
    assert listed() == ["pierwszy"]
    assert not app.checkbox[0].value and app.button[0].disabled


def _magic_printed_expressions(tree: ast.Module) -> list[ast.Expr]:
    """Samodzielne wyrażenia, które „magic” Streamlit wyświetla: wszystko poza wywołaniem i docstringiem.

    Napis jest docstringiem wyłącznie jako pierwsza instrukcja ciała modułu, klasy lub funkcji; ten sam
    napis w dalszej instrukcji (np. „docstring atrybutu” pod stałą) Streamlit renderuje na stronie.
    """
    docstring_nodes = {
        id(owner.body[0])
        for owner in ast.walk(tree)
        if isinstance(owner, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef) and owner.body
    }
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Expr)
        and not isinstance(node.value, ast.Call)
        and not (
            id(node) in docstring_nodes and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)
        )
    ]


def test_magic_expression_scan_allows_only_leading_docstrings() -> None:
    source = textwrap.dedent(
        '''
        """Docstring modułu."""
        LIMIT = 24
        """Napis pod stałą."""


        class Widok:
            """Docstring klasy."""

            def rysuj(self) -> None:
                """Docstring metody."""
                "napis w ciele"
                ...
        '''
    )
    printed = [node.lineno for node in _magic_printed_expressions(ast.parse(source))]
    assert printed == [4, 12, 13]


def test_gui_page_scripts_have_no_bare_expressions_printed_by_streamlit_magic() -> None:
    pages = [PROJECT_ROOT / "gui" / "app.py", *sorted((PROJECT_ROOT / "gui" / "views").glob("*.py"))]
    printed = [
        f"{path.name}:{node.lineno}"
        for path in pages
        if path.name != "__init__.py"
        for node in _magic_printed_expressions(ast.parse(path.read_text(encoding="utf-8")))
    ]
    assert printed == []


def test_gui_config_disables_streamlit_magic() -> None:
    import tomllib

    config_text = (PROJECT_ROOT / "gui" / ".streamlit" / "config.toml").read_text(encoding="utf-8")
    assert tomllib.loads(config_text)["runner"]["magicEnabled"] is False


def _unbounded_image_caches(tree: ast.Module) -> list[str]:
    """Funkcje ``@st.cache_data`` z ``np.ndarray`` w adnotacji wyniku bez limitu ``max_entries``."""
    unbounded: list[str] = []
    for function in ast.walk(tree):
        if not isinstance(function, ast.FunctionDef) or function.returns is None:
            continue
        if "np.ndarray" not in ast.unparse(function.returns):
            continue
        for decorator in function.decorator_list:
            call = decorator if isinstance(decorator, ast.Call) else None
            if ast.unparse(call.func if call else decorator) != "st.cache_data":
                continue
            if call is None or "max_entries" not in {keyword.arg for keyword in call.keywords}:
                unbounded.append(function.name)
    return unbounded


def test_unbounded_image_cache_scan_flags_only_array_caches_without_limit() -> None:
    source = textwrap.dedent(
        """
        @st.cache_data(show_spinner=False)
        def obraz(path: str) -> np.ndarray: ...

        @st.cache_data
        def para(path: str) -> tuple[np.ndarray, int]: ...

        @st.cache_data(show_spinner=False, max_entries=LIMIT)
        def ograniczony(path: str) -> np.ndarray: ...

        @st.cache_data(show_spinner=False)
        def opis(path: str) -> str: ...
        """
    )
    assert _unbounded_image_caches(ast.parse(source)) == ["obraz", "para"]


def test_gui_image_caches_have_entry_limits() -> None:
    unbounded = [
        f"{path.relative_to(PROJECT_ROOT).as_posix()}:{name}"
        for path in sorted((PROJECT_ROOT / "gui").rglob("*.py"))
        for name in _unbounded_image_caches(ast.parse(path.read_text(encoding="utf-8")))
    ]
    assert unbounded == []


def test_session_logo_reads_file_once_for_every_preview_size(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import cv2

    from gui import views as ui

    logo = np.kron(np.eye(4, dtype=np.uint8) * 255, np.ones((8, 8), dtype=np.uint8))
    path = tmp_path / "znak.png"
    assert cv2.imwrite(str(path), logo)
    reads: list[str] = []
    load_logo = payload_mgr.load_logo

    def counted_load_logo(source: str | Path) -> np.ndarray:
        reads.append(str(source))
        return load_logo(source)

    monkeypatch.setattr(payload_mgr, "load_logo", counted_load_logo)

    actual = ui.session_logo(path, size=None)
    grid = ui.session_logo(path, size=128)
    display = ui.session_logo(path)

    assert reads == [str(path)]
    assert np.array_equal(actual, logo)
    assert np.array_equal(grid, report_mgr.enlarge_logo(logo, 128))
    assert display.shape == (ui.MARK_DISPLAY_SIZE, ui.MARK_DISPLAY_SIZE)


def _streamlit_dom_hooks(css: str) -> set[str]:
    """Znaczniki wewnętrznego DOM Streamlit w arkuszu: ``data-testid``, klasy ``st[A-Z]…`` i atrybuty ``data-*``.

    Dla ``[data-testid^="…"]`` znacznikiem jest prefiks do pierwszego ``-`` włącznie: Streamlit składa
    identyfikator szablonem (``stBaseButton-${kind}``), więc pełnej wartości nie ma w pakiecie frontendu.
    """
    rules = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
    hooks: set[str] = set()
    for match in re.finditer(r'data-testid(?P<operator>\^?=)"(?P<value>[^"]+)"', rules):
        head, dash, _tail = match["value"].partition("-")
        hooks.add(match["value"] if match["operator"] == "=" else head + dash)
    hooks |= set(re.findall(r"\.(st[A-Z]\w*)", rules))
    hooks |= set(re.findall(r"\[(data-(?!testid)[a-z-]+)", rules))
    return hooks


def _bundle_contains_hook(bundle: str, hook: str) -> bool:
    """Znacznik jako cały napis pakietu frontendu, a prefiks ``…-`` jako początek napisu (``stTopNav`` ≠ ``stTopNavLink``)."""
    quote = "[`'\"]"
    closing = "" if hook.endswith("-") else quote
    return re.search(quote + re.escape(hook) + closing, bundle) is not None


def _missing_dom_hooks(css: str, bundle: str) -> list[str]:
    """Znaczniki arkusza nieobecne w pakiecie frontendu, posortowane."""
    return sorted(hook for hook in _streamlit_dom_hooks(css) if not _bundle_contains_hook(bundle, hook))


def test_streamlit_dom_hook_check_reports_hooks_missing_from_bundle() -> None:
    css = (
        '/* .stIgnored [data-testid="stComment"] */ .stAppHeader [data-testid="stTopNav"] '
        'button[data-testid^="stBaseButton-primary"], [data-stale="true"], [data-testid="stRemoved"] { color: red; }'
    )
    bundle = 'e:`stAppHeader`,x:`stTopNav`,y:`stTopNavLink`,"data-stale":n,"data-testid":t??`stBaseButton-${C}`'

    assert _streamlit_dom_hooks(css) == {"stAppHeader", "stTopNav", "stBaseButton-", "data-stale", "stRemoved"}
    assert _missing_dom_hooks(css, bundle) == ["stRemoved"]
    assert _missing_dom_hooks(css, bundle.replace("x:`stTopNav`,", "")) == ["stRemoved", "stTopNav"]


def test_gui_theme_css_uses_only_dom_hooks_present_in_installed_streamlit() -> None:
    """Pasek nawigacji, przyciski usuwania i blokada ``data-stale`` opierają się na wewnętrznym DOM Streamlit.

    Brakujący znacznik po aktualizacji Streamlit oznacza ponowne sprawdzenie tych reguł w przeglądarce.
    """
    import streamlit

    bundle_dir = Path(streamlit.__file__).parent / "static" / "static" / "js"
    bundle = "\n".join(path.read_text(encoding="utf-8", errors="replace") for path in sorted(bundle_dir.glob("*.js")))
    css = (PROJECT_ROOT / "gui" / "theme.css").read_text(encoding="utf-8")

    assert _streamlit_dom_hooks(css) >= {"stTopNav", "stAppToolbar", "stBaseButton-", "data-stale"}
    missing = _missing_dom_hooks(css, bundle)
    assert missing == [], f"Streamlit {streamlit.__version__}: brak znaczników {missing} używanych w gui/theme.css"


def test_gui_style_settings_css_is_one_closed_rule(monkeypatch: pytest.MonkeyPatch) -> None:
    import streamlit as st

    from gui import views as ui

    monkeypatch.setattr(st, "session_state", {})
    css = ui.style_settings_css()

    assert css.startswith("html:root {") and css.endswith("}")
    assert css.count("{") == css.count("}") == 1


def test_gui_polish_count_inflects_cascade_steps() -> None:
    from gui import views as ui

    counted = [ui.polish_count(count, *ui.CASCADE_STEP_FORMS) for count in (1, 2, 4, 5, 12, 22, 25)]

    assert counted == [
        "1 krok wykonywany",
        "2 kroki wykonywane",
        "4 kroki wykonywane",
        "5 kroków wykonywanych",
        "12 kroków wykonywanych",
        "22 kroki wykonywane",
        "25 kroków wykonywanych",
    ]


def test_analysis_chart_background_switches_theme_and_palette(monkeypatch: pytest.MonkeyPatch) -> None:
    import plotly.graph_objects as go

    from gui.views import analysis

    shown: list[tuple[go.Figure, str | None]] = []
    monkeypatch.setattr(
        analysis.st, "plotly_chart", lambda figure, theme, **_kwargs: shown.append((figure, theme))
    )
    for light in (False, True):
        monkeypatch.setattr(analysis.ui, "light_chart_background", lambda light=light: light)
        analysis._show_chart(go.Figure(go.Scatter(y=[0.0, 0.1])), "x", "ber", "chart")
        palette = report_mgr.PDF_PLUGIN_PALETTE if light else report_mgr.GUI_PLUGIN_PALETTE
        assert analysis._gui_plugin_color("lsb") == report_mgr.plugin_color("lsb", palette=palette)

    (dark_figure, dark_theme), (light_figure, light_theme) = shown
    assert dark_theme == "streamlit" and dark_figure.layout.paper_bgcolor is None
    assert light_theme is None and light_figure.layout.paper_bgcolor == report_mgr.PDF_BACKGROUND_HEX
    assert light_figure.layout.font.color == report_mgr.DARK_TEXT_HEX


def test_explorer_window_without_tkinter_shows_install_command_without_processes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import subprocess
    from types import ModuleType

    from gui import views as ui

    events: list[str] = []
    errors: list[str] = []

    def missing_tkinter() -> ModuleType:
        events.append("import")
        raise ModuleNotFoundError("No module named 'tkinter'")

    def forbidden_process(*args: object, **_kwargs: object) -> None:
        raise AssertionError(f"GUI uruchomiło proces: {args}")

    monkeypatch.setattr(ui, "_import_tkinter", missing_tkinter)
    monkeypatch.setattr(ui.importlib, "invalidate_caches", lambda: events.append("invalidate"))
    monkeypatch.setattr(subprocess, "Popen", forbidden_process)
    monkeypatch.setattr(ui.st, "error", errors.append)

    with ui._explorer_window() as window:
        assert window is None
    assert events == ["import", "invalidate", "import"]
    assert errors == [ui._tkinter_missing_message()]
    assert not hasattr(ui, "subprocess")


def test_explorer_window_while_another_is_open_warns_and_keeps_lock(monkeypatch: pytest.MonkeyPatch) -> None:
    from gui import views as ui

    shown: list[str] = []
    monkeypatch.setattr(ui.st, "warning", shown.append)
    monkeypatch.setattr(ui, "_load_tkinter", lambda: pytest.fail("drugie okno przy zajętej blokadzie"))

    assert ui.EXPLORER_LOCK.acquire(blocking=False)
    try:
        with ui._explorer_window() as window:
            assert window is None
        assert ui.EXPLORER_LOCK.locked()
    finally:
        ui.EXPLORER_LOCK.release()
    assert shown == [ui.EXPLORER_BUSY_MESSAGE]


def test_tkinter_installed_while_server_runs_loads_after_import_cache_invalidation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import ModuleType

    from gui import views as ui

    installed = ModuleType("tkinter")
    invalidations: list[int] = []

    def tkinter_visible_after_invalidation() -> ModuleType:
        if not invalidations:
            raise ModuleNotFoundError("No module named 'tkinter'")
        return installed

    monkeypatch.setattr(ui, "_import_tkinter", tkinter_visible_after_invalidation)
    monkeypatch.setattr(ui.importlib, "invalidate_caches", lambda: invalidations.append(1))

    assert ui._load_tkinter() is installed
    assert invalidations == [1]


@pytest.mark.parametrize("system_python_is_server_python", [True, False])
def test_tkinter_missing_message_on_debian_system_python_gives_apt_command(
    monkeypatch: pytest.MonkeyPatch, system_python_is_server_python: bool
) -> None:
    import sys

    from gui import views as ui

    server_python = f"python{sys.version_info.major}.{sys.version_info.minor}"
    system_python = server_python if system_python_is_server_python else "python3.99"
    expected_package = ui.TKINTER_APT_PACKAGE if system_python_is_server_python else f"{server_python}-tk"
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(sys, "base_prefix", "/usr")
    monkeypatch.setattr(ui.shutil, "which", lambda command: f"/usr/bin/{command}")
    monkeypatch.setattr(ui, "SYSTEM_PYTHON", Path("/usr/bin") / system_python)

    message = ui._tkinter_missing_message()

    assert f"`sudo apt install {expected_package}`" in message
    assert "kliknij przycisk ponownie" in message and "bez restartu" in message


@pytest.mark.parametrize(
    ("platform", "base_prefix", "apt"),
    [
        ("win32", "C:/Python312", None),
        ("linux", "/home/user/.pyenv/versions/3.12.8", "/usr/bin/apt"),
        ("linux", "/usr", None),
    ],
    ids=["windows", "pyenv", "linux-bez-apt"],
)
def test_tkinter_missing_message_outside_debian_system_python_gives_tcl_tk_guidance(
    monkeypatch: pytest.MonkeyPatch, platform: str, base_prefix: str, apt: str | None
) -> None:
    import sys

    from gui import views as ui

    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setattr(sys, "base_prefix", base_prefix)
    monkeypatch.setattr(ui.shutil, "which", lambda _command: apt)

    message = ui._tkinter_missing_message()

    assert "„tcl/tk and IDLE”" in message
    assert "sudo apt install" not in message
    assert "kliknij przycisk ponownie" in message and "bez restartu" in message


SIGNATURE_TEXT = "WATERapp 2026"


@pytest.fixture(scope="module")
def signature_workspace(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Sesja podpisu (L = 32): 2 obrazy × lsb, dct × none i przebieg jpeg.quality, z planem FPR (wiersze nieznakowane)."""
    root = tmp_path_factory.mktemp("podpis")
    folder = root / "obrazy"
    folder.mkdir()
    shutil.copy(EXAMPLE_IMAGE, folder / "a.png")
    shutil.copy(PROJECT_ROOT / "src" / "lena_color.png", folder / "b.png")
    workspace = root / "workspace"
    report = engine.benchmark(
        folder,
        ["lsb", "dct"],
        ["jpeg:quality=30..70..20"],
        payload_mode=engine.PAYLOAD_SIGNATURE,
        text=SIGNATURE_TEXT,
        signature_bits=32,
        workspace=workspace,
        fpr=True,
    )
    assert report.errors == []
    return workspace


def _signature_session(workspace: Path) -> Path:
    return storage_mgr.current_dir(workspace)


def test_signature_session_has_signature_scenarios_and_no_marks(signature_workspace: Path) -> None:
    session = _signature_session(signature_workspace)
    signature_results = storage_mgr.read_signature_results(session)
    results = storage_mgr.read_results(session)

    kinds = [scenario.kind for scenario in report_mgr.detect_signature_scenarios(signature_results, signature_workspace)]
    result_kinds = {scenario.kind for scenario in report_mgr.detect_scenarios(results, signature_workspace)}

    assert kinds == [
        report_mgr.SCENARIO_SIGNATURE_MATRIX,
        report_mgr.SCENARIO_SIGNATURE_GAIN,
        report_mgr.SCENARIO_SIGNATURE_HAMMING,
        report_mgr.SCENARIO_SIGNATURE_PARAM,
        report_mgr.SCENARIO_SIGNATURE_FALSE,
    ]
    assert report_mgr.SCENARIO_MARKS not in result_kinds
    assert {report_mgr.SCENARIO_QUALITY, report_mgr.SCENARIO_ROBUSTNESS, report_mgr.SCENARIO_TRADEOFF} <= result_kinds
    assert report_mgr.is_signature_session(storage_mgr.read_manifest(session))
    assert report_mgr.is_signature_results(results)


def test_logo_and_random_sessions_keep_marks_scenario(results: pd.DataFrame) -> None:
    random_kinds = [scenario.kind for scenario in report_mgr.detect_scenarios(results)]
    logo_kinds = [scenario.kind for scenario in report_mgr.detect_scenarios(results.assign(payload="logo:logo.png"))]

    assert report_mgr.SCENARIO_MARKS in random_kinds
    assert logo_kinds == random_kinds
    assert not report_mgr.is_signature_results(results)
    assert not report_mgr.detect_signature_scenarios(storage_mgr.read_signature_results(Path("brak_sesji")))


def test_signature_summary_shares_use_wilson_interval(signature_workspace: Path) -> None:
    signature_results = storage_mgr.read_signature_results(_signature_session(signature_workspace))

    summary = report_mgr.signature_summary(signature_results, signature_workspace)

    assert list(summary.columns) == list(report_mgr.SIGNATURE_SUMMARY_COLUMNS)
    assert summary["marked"].tolist() == sorted(summary["marked"].tolist(), reverse=True)
    assert (~summary["marked"]).sum() == 2 and summary["marked"].sum() == 2 * 4
    for row in summary.to_dict("records"):
        for flag in report_mgr.SIGNATURE_FLAGS:
            successes = int(row[f"{flag}_count"])
            low, high = metrics.wilson_interval(successes, int(row["n"]))
            assert row[f"{flag}_share"] == pytest.approx(successes / row["n"])
            assert (row[f"{flag}_share_ci_low"], row[f"{flag}_share_ci_high"]) == pytest.approx((low, high))
            assert 0.0 <= row[f"{flag}_share_ci_low"] <= row[f"{flag}_share"] <= row[f"{flag}_share_ci_high"] <= 1.0
    baseline = summary[summary["marked"] & (summary["attack"] == metrics.NO_ATTACK)]
    assert (baseline["exact_share"] == 1.0).all() and (baseline["copies"] == 1024 // 32).all()


def test_repetition_curve_matches_metrics_and_hamming_reference_is_binomial() -> None:
    curve = report_mgr.repetition_curve(16)
    reference = report_mgr.hamming_reference(64)

    expected = [metrics.repetition_error_probability(p, 16) for p in curve[report_mgr.SIGNATURE_CHANNEL_COLUMN]]
    assert curve[report_mgr.SIGNATURE_THEORY_COLUMN].tolist() == pytest.approx(expected)
    assert curve[report_mgr.SIGNATURE_CHANNEL_COLUMN].iloc[-1] == metrics.RANDOM_GUESS_BER
    assert reference[report_mgr.SIGNATURE_PROBABILITY_COLUMN].sum() == pytest.approx(1.0)
    assert reference[report_mgr.SIGNATURE_PROBABILITY_COLUMN].tolist() == pytest.approx(stats.binom.pmf(range(65), 64, 0.5))


def test_signature_scenario_tables(signature_workspace: Path) -> None:
    signature_results = storage_mgr.read_signature_results(_signature_session(signature_workspace))
    scenarios = {scenario.kind: scenario for scenario in report_mgr.detect_signature_scenarios(signature_results, signature_workspace)}

    hamming = report_mgr.signature_scenario_table(signature_results, scenarios[report_mgr.SCENARIO_SIGNATURE_HAMMING], signature_workspace)
    sweep = report_mgr.signature_scenario_table(signature_results, scenarios[report_mgr.SCENARIO_SIGNATURE_PARAM], signature_workspace)
    false = report_mgr.signature_scenario_table(signature_results, scenarios[report_mgr.SCENARIO_SIGNATURE_FALSE], signature_workspace)

    groups = hamming[report_mgr.SIGNATURE_HAMMING_GROUP_COLUMN].value_counts().to_dict()
    assert groups == {
        report_mgr.SIGNATURE_HAMMING_ATTACKED: 2 * 2 * 3,
        report_mgr.SIGNATURE_HAMMING_BASELINE: 2 * 2,
        report_mgr.SIGNATURE_HAMMING_UNMARKED: 2 * 2,
    }
    assert sorted(sweep[report_mgr.VALUE_COLUMN].unique()) == [30, 50, 70] and len(sweep) == 2 * 3
    assert not false["marked"].any()
    assert false[report_mgr.P_FA_COLUMN].tolist() == pytest.approx([stats.binom.cdf(6, 32, 0.5)] * 2)
    with pytest.raises(ValueError):
        report_mgr.signature_scenario_table(signature_results, report_mgr.Scenario(report_mgr.SCENARIO_MARKS, "x"))


def test_analysis_signature_tables_of_single_variant_keep_session_labels(signature_workspace: Path, tmp_path: Path) -> None:
    analysis = _load_view_module("gui/views/analysis.py", "analysis_signature_labels")
    rows = storage_mgr.read_signature_results(_signature_session(signature_workspace))
    dct_rows = rows[rows["plugin"] == "dct"]
    stronger = storage_mgr.canonical_json({**json.loads(dct_rows["params"].iloc[0]), "quant_scale": 1.5})
    session_rows = pd.concat([rows, dct_rows.assign(params=stronger)], ignore_index=True)
    session_rows.to_csv(storage_mgr.signature_results_path(tmp_path), index=False)

    scenarios = analysis._signature_scenario_tables(str(tmp_path), 0, (("dct", stronger),), None)

    assert len(scenarios) == len(report_mgr.SIGNATURE_SCENARIO_KINDS)
    assert _variant_labels([table for _, table in scenarios]) == {"DCT-RDH (quant_scale=1.5)"}


def test_payload_text_and_signature_readout_of_extracted_carrier(signature_workspace: Path) -> None:
    session = _signature_session(signature_workspace)
    manifest = storage_mgr.read_manifest(session)
    signature_results = storage_mgr.read_signature_results(session)
    row = signature_results[signature_results["marked"] & (signature_results["attack"] == "jpeg")].iloc[0].to_dict()

    readout = report_mgr.signature_readout(report_mgr.recovered_mark_path(session, row), manifest, row["capacity_bits"])

    assert report_mgr.payload_text(manifest["payload"], manifest["profile"]) == f"podpis SHA3-256, L = 32, r = 32, „{SIGNATURE_TEXT}”"
    assert report_mgr.payload_text({"mode": "random", "seed": 7}) == "random, ziarno 7"
    assert readout is not None
    assert (readout.hamming, readout.ties, readout.copies) == (row["hamming"], row["ties"], row["copies"])
    assert readout.raw_ber == pytest.approx(row["raw_ber"]) and readout.verified == row["verified"]
    assert readout.expected_digest == manifest["payload"]["digest"]
    assert sum(readout.differing_digits) <= readout.hamming
    assert report_mgr.differing_digits("ab12", "ab32") == (False, False, True, False)
    assert report_mgr.signature_readout(session / "brak.png", manifest) is None


def test_export_pdf_of_signature_session_draws_signature_panel_instead_of_marks(
    signature_workspace: Path, caplog: pytest.LogCaptureFixture
) -> None:
    session = _signature_session(signature_workspace)
    results = storage_mgr.read_results(session)
    signature_results = storage_mgr.read_signature_results(session)
    scenarios = report_mgr.detect_scenarios(results, signature_workspace)
    signature_scenarios = report_mgr.detect_signature_scenarios(signature_results, signature_workspace)

    document = _export_without_glyph_warnings(session, caplog, workspace=signature_workspace)
    pages = report_mgr.report_pages(session, signature_workspace)
    stage = _stage_page(session, signature_workspace)

    signature_table_and_fpr_chart_table_tpr = 1 + 3
    assert _page_count(document) == 4 + len(scenarios) + len(signature_scenarios) + signature_table_and_fpr_chart_table_tpr
    titles = [_page_title(page) for page in pages]
    assert not [title for title in titles if title.startswith(report_mgr.TITLE_MARKS)]
    assert any(title.startswith(report_mgr.TITLE_SIGNATURE_SUMMARY) for title in titles)
    panel_axes = [axis for axis in stage.axes if axis.get_title() == report_mgr.STAGE_SIGNATURE_COLUMN_TITLE]
    texts = [text.get_text() for axis in stage.axes for text in axis.texts]
    assert panel_axes and not panel_axes[0].images
    assert sum("HD/L = 0/32" in text and "podpis potwierdzony: tak" in text for text in texts) == 2


def test_cli_report_prints_signature_summary(signature_workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(storage_mgr, "session_slot_dir", functools.partial(storage_mgr.session_slot_dir, workspace=signature_workspace))
    monkeypatch.setattr(cli_app, "console", cli_app.Console(width=300))

    report = CliRunner().invoke(cli_app.app, ["report"])

    assert report.exit_code == 0, report.output
    assert "Weryfikacja podpisu: current" in report.output
    assert "signature:sha3-256:L=32:" in report.output
    assert "nieznakowany" in report.output and "podpisany" in report.output
