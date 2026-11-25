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
    assert scenarios[6].title == "BER, NCC i PSNR po ataku w funkcji jpeg.quality – DCT"
    assert report_mgr.scenario_title(scenarios[6], "ncc") == "NCC i PSNR po ataku w funkcji jpeg.quality – DCT"
    assert report_mgr.scenario_title(scenarios[1], "ncc") == scenarios[1].title
    assert scenarios[8].title == "PSNR, SSIM, BER i NCC w funkcji quant_scale – DCT (seed=42)"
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
        "DCT (quant_scale=0.5)",
        "DCT (quant_scale=1.0)",
        "DCT (quant_scale=1.5)",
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

    assert list(table[report_mgr.PLUGIN_LABEL_COLUMN]) == ["DCT (quant_scale=0.5)", "DCT (quant_scale=1.0)", "DCT (quant_scale=1.5)", "LSB"]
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
        "DCT (quant_scale=0.5)",
        "DCT (quant_scale=1.0)",
        "DCT (quant_scale=1.5)",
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
    assert "03_TOOLS_AND_ENV.md §3.1" in note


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
    assert report_mgr.plugin_name("dct") == "DCT"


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
