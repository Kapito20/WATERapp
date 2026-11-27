"""Testy raportów: scenariusze analizy, tabele scenariuszy i raport PDF sesji."""

import functools
import json
import logging
import math
import re
import shutil
import warnings
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
from matplotlib.colors import to_hex
from matplotlib.figure import Figure
from scipy import stats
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
        (report_mgr.SCENARIO_ATTACK_PARAM, "dct", "jpeg", "quality"),
        (report_mgr.SCENARIO_ATTACK_PARAM, "lsb", "jpeg", "quality"),
        (report_mgr.SCENARIO_PLUGIN_PARAM, "dct", None, "quant_scale"),
        (report_mgr.SCENARIO_BER_MATRIX, None, None, None),
        (report_mgr.SCENARIO_MARKS, None, None, None),
        (report_mgr.SCENARIO_TIMING, None, None, None),
    ]
    assert scenarios[1].title == "Wpływ algorytmu na odporność na jpeg"
    assert scenarios[4].title == "Odporność a degradacja obrazu po ataku"
    assert scenarios[5].title == "Kompromis niewidoczność–odporność"
    assert scenarios[6].title == "BER, NCC i PSNR po ataku w funkcji jpeg.quality – DCT-RDH"
    assert report_mgr.scenario_title(scenarios[6], "ncc") == "NCC i PSNR po ataku w funkcji jpeg.quality – DCT-RDH"
    assert report_mgr.scenario_title(scenarios[1], "ncc") == scenarios[1].title
    assert scenarios[8].title == "PSNR, SSIM, BER i NCC w funkcji quant_scale – DCT-RDH (seed=42)"
    assert scenarios[8].fixed_params == '{"seed": 42}'
    assert scenarios[9].title == "Średni BER: algorytm × atak"
    assert scenarios[10].title == "Znaki odzyskane: algorytm × atak"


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


def _export_without_glyph_warnings(session: Path, caplog: pytest.LogCaptureFixture) -> bytes:
    with warnings.catch_warnings(record=True) as caught, caplog.at_level(logging.WARNING):
        warnings.simplefilter("always")
        document = report_mgr.export_pdf(session)
    glyph_messages = [str(warning.message) for warning in caught] + [record.getMessage() for record in caplog.records]
    assert not [message for message in glyph_messages if "Glyph" in message or "glyph" in message]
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

    pages = report_mgr.report_pages(session, workspace)

    assert registry[-1] == USER_PLUGIN_KEY
    assert report_mgr.plugin_order([USER_PLUGIN_KEY, "lsb", "dct"], workspace) == ["dct", "lsb", USER_PLUGIN_KEY]
    assert report_mgr.plugin_color(USER_PLUGIN_KEY, workspace) == user_color
    assert report_mgr.plugin_name(USER_PLUGIN_KEY, workspace) == USER_PLUGIN_NAME
    quality = next(page for page in pages if _page_title(page).startswith(report_mgr.TITLE_QUALITY))
    assert f"Algorytmy: LSB, {USER_PLUGIN_NAME}" in quality.get_suptitle()
    for axis in quality.axes:
        scatter_colors = [to_hex(rgba) for rgba in axis.collections[-1].get_facecolors()]
        assert scatter_colors == [report_mgr.plugin_color("lsb", workspace), user_color]
    tradeoff = next(page for page in pages if _page_title(page).startswith(report_mgr.TITLE_TRADEOFF))
    assert {series.get_label(): to_hex(series.lines[0].get_color()) for series in tradeoff.axes[0].containers} == {
        "LSB · ataki klasyczne": report_mgr.plugin_color("lsb", workspace),
        f"{USER_PLUGIN_NAME} · ataki klasyczne": user_color,
    }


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
    robustness_titles = [_page_title(page) for page in pages if _page_title(page).startswith("Wpływ algorytmu na odporność")]
    assert [title.split("\n")[0].removeprefix("Wpływ algorytmu na odporność na ") for title in robustness_titles] == [
        "jpeg",
        "gaussian_noise",
        "dl_regen",
        "jpeg+dl_regen",
        "jpeg+gaussian_noise",
    ]
    assert _page_count(document) == len(pages)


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
    assert [label.split("\n")[0] for label in _branch_labels(page)] == ["DWT", "DWT-SVD"]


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
    assert lsb[metrics.FPR_COLUMN] == "0.000" and lsb[report_mgr.BER_RANGE_COLUMN] == "0.4600 – 0.5300"
    assert lsb[report_mgr.BINOMIAL_FPR_COLUMN] == "8.1e-123"
    assert lsb[metrics.BINOMIAL_TAU_COLUMN] == f"{metrics.binomial_threshold(1024):.4f}"
    assert set(report_mgr.FPR_COLUMN_WIDTHS) == set(report_mgr.FPR_TEXT_COLUMNS)
    assert set(report_mgr.TPR_COLUMN_WIDTHS) == set(report_mgr.TPR_TEXT_COLUMNS)
    assert sum(report_mgr.FPR_COLUMN_WIDTHS.values()) == pytest.approx(1.0)
    assert sum(report_mgr.TPR_COLUMN_WIDTHS.values()) == pytest.approx(1.0)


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

    assert list(named["plugin"]) == ["DWT-SVD", "HiDDeN", "NIEZNANA"]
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
    assert math.isnan(lsb["dl_ber_mean_1"])
    assert lsb["dl_ber_mean_2"] == pytest.approx(_row(tradeoff, plugin="lsb")["dl_ber_mean"])
    assert lsb["dl_ber_ci_low_2"] == pytest.approx(_row(tradeoff, plugin="lsb")["dl_ber_ci_low"])
    text = report_mgr.format_comparison(comparison.overview, report_mgr.COMPARISON_OVERVIEW_METRICS)
    assert _row(text, plugin="lsb")["dl_ber_mean"] == f"— → {_row(tradeoff, plugin='lsb')['dl_ber_mean']:.4f}"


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
    assert "quant_scale" in report_mgr.degradation_sweep_note(sweep)
    assert ".md" not in report_mgr.degradation_sweep_note(sweep) and "§" not in report_mgr.degradation_sweep_note(sweep)

    non_numeric = dct_table.assign(params=['{"extraction_levels": "all"}' if index % 2 == 0 else '{"extraction_levels": "coarsest"}' for index in range(len(dct_table))])
    assert report_mgr.degradation_numeric_sweep(non_numeric) is None

    full_table = report_mgr.scenario_table(results, _scenario(results, report_mgr.SCENARIO_DEGRADATION))
    assert report_mgr.degradation_numeric_sweep(full_table) is None
    colors = report_mgr.degradation_series_colors(full_table)
    assert colors["LSB"] == report_mgr.plugin_color("lsb")
    dct_colors = [colors["DCT-RDH (quant_scale=0.5)"], colors["DCT-RDH (quant_scale=1.0)"], colors["DCT-RDH (quant_scale=1.5)"]]
    assert len(set(dct_colors)) == 3


def test_degradation_pdf_draws_two_rows_and_colorbar_for_numeric_sweep(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    report = engine.run(
        EXAMPLE_IMAGE,
        [("dct", {"quant_scale": 0.5}), ("dct", {"quant_scale": 1.0}), ("dct", {"quant_scale": 1.5})],
        ["jpeg", "rotation"],
        workspace=tmp_path,
    )
    assert report.errors == []
    session = storage_mgr.current_dir(tmp_path)
    results_df = storage_mgr.read_results(session)
    scenarios = report_mgr.detect_scenarios(results_df)
    degradation_index = [scenario.kind for scenario in scenarios].index(report_mgr.SCENARIO_DEGRADATION)

    pages = report_mgr.report_pages(session, workspace=tmp_path)
    degradation_page = pages[4 + degradation_index]
    document = _export_without_glyph_warnings(session, caplog)

    # 2 wiersze (sygnałowe + geometryczne) × 2 metryki (BER + NCC) + 1 oś paska kolorów
    assert len(degradation_page.axes) == 5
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

    # 3. Dymek hover: 2× rozmiar (24 px), brak surowego NaN dla n = 1, poprawne 95% CI dla n >= 2.
    assert analysis.HOVER_FONT_SIZE == 24
    hover_n1 = analysis._metric_hover_lines(
        {"ncc_mean": 0.9922, "ncc_ci_low": float("nan"), "ncc_ci_high": float("nan"), "ncc_min": 0.9922, "ncc_max": 0.9922, "n": 1},
        "ncc",
    )
    assert "NaN" not in hover_n1 and "nan" not in hover_n1 and "brak 95% CI dla 1 obrazu" in hover_n1
    hover_n5 = analysis._metric_hover_lines(
        {"ncc_mean": 1.0, "ncc_ci_low": 1.0, "ncc_ci_high": 1.0, "ncc_min": 1.0, "ncc_max": 1.0, "n": 5},
        "ncc",
    )
    assert "95% CI: [1.0000; 1.0000]" in hover_n5 and "n = 5 obrazów" in hover_n5

    # 4. Etykiety słupków: 0.0000 wyraźnie widoczne, NaN (brak wtyczki w sesji) puste.
    assert analysis._bar_value_labels(pd.Series([0.0, float("nan"), 0.0047]), "ber") == ["0.0000", "", "0.0047"]

    # 5. Wykresy Plotly dla odporności: tryb linii sweepu, tryb 1 ataku dla wielu wtyczek (duże punkty + aproksymacja) i zero-floor.
    sweep_frame = analysis._chart_frame(sweep_table, report_mgr.series_labels(dct_only))
    sweep_info = report_mgr.degradation_numeric_sweep(sweep_frame)
    assert sweep_info is not None
    sweep_fig = analysis._robustness_sweep_line(sweep_frame, "ber", sweep_info)
    analysis._apply_zero_floor(sweep_fig, "ber")
    assert sweep_fig.layout.yaxis.range[0] == pytest.approx(report_mgr.ZERO_FLOOR_MARGIN)
    marker_traces = [trace for trace in sweep_fig.data if getattr(trace, "mode", "") == "markers"]
    assert marker_traces and "NaN" not in str(marker_traces[0].customdata)
    assert all(trace.type != "bar" for trace in sweep_fig.data)

    multi_table = report_mgr.scenario_table(results, _scenario(results, report_mgr.SCENARIO_ROBUSTNESS, attack="gaussian_noise"))
    multi_frame = analysis._chart_frame(multi_table, report_mgr.series_labels(results))
    comp_fig, comp_x_title, used_approx = analysis._single_metric_comparison_figure(multi_frame, "ber", include_attack=True)
    assert used_approx
    assert "quant_scale" in comp_x_title
    assert all(trace.type != "bar" for trace in comp_fig.data)
    assert any("odniesienie" in (trace.name or "") for trace in comp_fig.data)

    discrete_rows = results[(results["plugin"] == "lsb") | (results["params"] == '{"quant_scale": 1.0, "seed": 42}')]
    discrete_table = report_mgr.scenario_table(
        discrete_rows, _scenario(discrete_rows, report_mgr.SCENARIO_ROBUSTNESS, attack="gaussian_noise")
    )
    discrete_frame = analysis._chart_frame(discrete_table, report_mgr.series_labels(discrete_rows))
    discrete_fig, discrete_x_title, _ = analysis._single_metric_comparison_figure(discrete_frame, "ber", include_attack=True)
    assert discrete_x_title == analysis.SERIES_AXIS_TITLE
    assert discrete_fig.layout.showlegend is False
    assert all(trace.type != "bar" for trace in discrete_fig.data)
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


def test_approximation_curve_plugin_sweeps_and_large_session_readability(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    from gui.views import analysis

    # 1. Krzywa aproksymacji LOESS: bez ekstrapolacji, przycięta do dziedziny BER [0, 1], obsługa duplikatów X i małych n.
    x = np.linspace(8.0, 253.0, 50)
    y = np.clip(0.5 * np.exp(-0.03 * (x - 8.0)) - 0.02, 0.0, 1.0)
    gx, gy = report_mgr.approximation_curve(x, y, metric="ber")
    assert gx[0] == pytest.approx(8.0) and gx[-1] == pytest.approx(253.0)
    assert (gy >= 0.0).all() and (gy <= 1.0).all()
    assert np.mean(np.abs(np.interp(x, gx, gy) - y)) < 0.02
    dup_x, dup_y = report_mgr.approximation_curve([10.0, 10.0, 20.0, 20.0], [0.2, 0.4, 0.1, 0.3], metric="ber")
    assert len(dup_x) == 2 and list(dup_y) == pytest.approx([0.3, 0.2])

    # 2. Duża sesja mieszana (1 odniesienie + 40 wartości przebiegu = 41 serii): wykrywanie przebiegu i próbka przekrojowa.
    large = _large_mixed_session_results()
    quality_table = report_mgr.scenario_table(large, _scenario(large, report_mgr.SCENARIO_QUALITY))
    sweeps = report_mgr.plugin_numeric_sweeps(quality_table)
    assert list(sweeps) == ["dct"] and sweeps["dct"].param_name == "quant_scale"
    assert report_mgr.degradation_numeric_sweep(quality_table) is None

    sample = report_mgr.representative_series(quality_table, max_items=report_mgr.MAX_MARK_SERIES_PAGE)
    assert len(sample) == report_mgr.MAX_MARK_SERIES_PAGE
    assert "LSB" in sample
    assert "DCT-RDH (quant_scale=0.2)" in sample and "DCT-RDH (quant_scale=4.1)" in sample

    # 3. Wykresy porównawcze GUI dla 41 serii: brak słupków, linia aproksymacji LOESS, linia odniesienia LSB i kompaktowa legenda degradacji.
    labels = report_mgr.series_labels(large)
    quality_frame = analysis._chart_frame(quality_table, labels)
    q_fig, q_x_title, q_approx = analysis._single_metric_comparison_figure(quality_frame, "psnr")
    assert q_approx and "quant_scale" in q_x_title
    assert all(trace.type != "bar" for trace in q_fig.data)
    assert any("LSB (odniesienie:" in (trace.name or "") for trace in q_fig.data)

    deg_table = report_mgr.scenario_table(large, _scenario(large, report_mgr.SCENARIO_DEGRADATION))
    deg_frame = analysis._chart_frame(deg_table, labels)
    symbols = {attack: analysis.ATTACK_SYMBOLS[i] for i, attack in enumerate(report_mgr.attack_names(deg_frame))}
    deg_fig, deg_hidden = analysis._degradation_sweep_figure(deg_frame, "ber", "dct", sweeps["dct"], symbols)
    assert deg_hidden is True
    legend_entries = [trace.name for trace in deg_fig.data if trace.showlegend is not False]
    assert len(legend_entries) <= 6 and any("LSB (odniesienie)" == name for name in legend_entries)

    # 4. Raport PDF dla 41 serii: wielostronicowa macierz BER (2 strony dla 41 > 24), brak ostrzeżeń o glifach.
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

    # Kliknięcie akcji zwija panel przez collapse_panel przy tej samej sygnaturze expander.
    ui.collapse_panel("lab-panel")
    ui.panel("Konfiguracja analizy", "lab-panel", expanded=True)
    assert state["lab-panel"] is False
    assert calls[-1] == ("Konfiguracja analizy", False, "lab-panel", "rerun")

    # Pierwsze wejście na czystą sesję (brak klucza w stanie): expanded=True inicjuje stan na True przy stałym argumencie False.
    state.clear()
    ui.panel("Konfiguracja analizy", "lab-panel", expanded=True)
    assert state["lab-panel"] is True
    assert calls[-1] == ("Konfiguracja analizy", False, "lab-panel", "rerun")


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

    # Scenariusz 1: dwa różne algorytmy (DCT-RDH oraz DWT-SVD) mają jednocześnie niezależne zakresy parametrów.
    entry_dct = ui.QueueEntry(1, "dct")
    entry_svd = ui.QueueEntry(2, "dwt_svd")
    state[ui._queue_key(ui.CONFIG_PREFIX)] = [entry_dct, entry_svd]
    ui._seed(ui._entry_range_enabled_key(1), True)
    ui._seed(ui._entry_range_target_key(1), "quant_scale")
    seed_bounds(1, "dct", "quant_scale", 0.5, 1.5, 0.5)
    ui._seed(ui._entry_range_enabled_key(2), True)
    seed_bounds(2, "dwt_svd", "delta", 20.0, 60.0, 20.0)

    requests = ui._state_plugin_requests(plugins)
    assert requests[0][0] == "dct" and requests[0][1]["quant_scale"] == "0.500..1.500..0.500"
    assert requests[1][0] == "dwt_svd" and requests[1][1]["delta"] == "20.000..60.000..20.000"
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
    assert same_algo_requests[0][1]["quant_scale"] == "0.500..1.500..0.500"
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
