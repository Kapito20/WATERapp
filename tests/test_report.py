"""Testy raportów: scenariusze analizy, tabele scenariuszy i raport PDF sesji."""

import logging
import re
import shutil
import warnings
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from core import engine, metrics, report_mgr, storage_mgr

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
    """Wiersz ``results.csv``: obraz o indeksie 1 ma PSNR wyższy o 1 dB i BER wyższy o 0,02."""
    psnr = (50.0 if plugin == "lsb" else 40.0 + 10.0 * params["quant_scale"]) + image_index
    ssim = 0.99 - 0.01 * image_index
    ber = level + plugin_offset + 0.02 * image_index
    ncc = 1.0 - ber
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
        "ber": ber,
        "ncc": ncc,
        "embed_time_s": 0.01 + 0.002 * image_index,
        "extract_time_s": 0.005,
        "passed": metrics.evaluate_thresholds(psnr, ssim, ber, ncc, attack).passed,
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
        (report_mgr.SCENARIO_ATTACK_PARAM, "dct", "jpeg", "quality"),
        (report_mgr.SCENARIO_ATTACK_PARAM, "lsb", "jpeg", "quality"),
        (report_mgr.SCENARIO_PLUGIN_PARAM, "dct", None, "quant_scale"),
        (report_mgr.SCENARIO_TIMING, None, None, None),
        (report_mgr.SCENARIO_PASS_MATRIX, None, None, None),
    ]
    assert scenarios[1].title == "Wpływ algorytmu na odporność na jpeg"
    assert scenarios[4].title == "Odporność w funkcji jpeg.quality – dct"
    assert scenarios[6].title == "PSNR i BER w funkcji dct.quant_scale (seed=42)"
    assert scenarios[6].fixed_params == '{"seed": 42}'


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
        "dct (quant_scale=0.5)",
        "dct (quant_scale=1.0)",
        "dct (quant_scale=1.5)",
        "lsb",
    ]
    lsb = _row(table, plugin="lsb")
    assert lsb["psnr_mean"] == pytest.approx(50.5)
    assert lsb["psnr_std"] == pytest.approx(np.std([50.0, 51.0], ddof=1))
    assert lsb["n"] == 2


def test_robustness_table_groups_attack_variants(results: pd.DataFrame) -> None:
    table = report_mgr.scenario_table(results, _scenario(results, report_mgr.SCENARIO_ROBUSTNESS, attack="jpeg"))

    assert len(table) == 12
    lsb_variants = table[table["plugin"] == "lsb"]
    assert list(lsb_variants[report_mgr.ATTACK_LABEL_COLUMN]) == ["jpeg(quality=30)", "jpeg(quality=50)", "jpeg(quality=70)"]
    row = _row(table, plugin="lsb", attack_params='[{"quality": 30}]')
    assert row["ber_mean"] == pytest.approx(0.31)
    assert row["ber_std"] == pytest.approx(np.std([0.30, 0.32], ddof=1))
    assert row["ncc_mean"] == pytest.approx(0.69)
    assert row["n"] == 2


def test_cascade_label_joins_steps(results: pd.DataFrame) -> None:
    table = report_mgr.scenario_table(results, _scenario(results, report_mgr.SCENARIO_ROBUSTNESS, attack="jpeg+gaussian_noise"))

    assert set(table[report_mgr.ATTACK_LABEL_COLUMN]) == {"jpeg(quality=50) + gaussian_noise(seed=42, sigma=5.0)"}


def test_attack_param_table_has_values_per_plugin_variant(results: pd.DataFrame) -> None:
    table = report_mgr.scenario_table(results, _scenario(results, report_mgr.SCENARIO_ATTACK_PARAM, plugin="dct"))

    assert list(table[report_mgr.VALUE_COLUMN]) == [30, 50, 70] * 3
    row = _row(table, params='{"quant_scale": 1.0, "seed": 42}', value=50)
    assert row["ber_mean"] == pytest.approx(0.23)
    assert row["n"] == 2


def test_plugin_param_table_has_psnr_and_ber_per_attack(results: pd.DataFrame) -> None:
    table = report_mgr.scenario_table(results, _scenario(results, report_mgr.SCENARIO_PLUGIN_PARAM, plugin="dct"))

    assert len(table) == 3 * len(ATTACK_VARIANTS)
    assert list(table[report_mgr.VALUE_COLUMN].drop_duplicates()) == [0.5, 1.0, 1.5]
    baseline = _row(table, value=1.0, attack="none")
    assert baseline["psnr_mean"] == pytest.approx(50.5)
    jpeg = _row(table, value=1.5, attack_params='[{"quality": 30}]')
    assert jpeg["ber_mean"] == pytest.approx(0.32)


def test_timing_table_uses_rows_without_attack(results: pd.DataFrame) -> None:
    table = report_mgr.scenario_table(results, _scenario(results, report_mgr.SCENARIO_TIMING))

    assert len(table) == len(PLUGIN_VARIANTS)
    lsb = _row(table, plugin="lsb")
    assert lsb["embed_time_s_mean"] == pytest.approx(0.011)
    assert lsb["extract_time_s_mean"] == pytest.approx(0.005)
    assert lsb["n"] == 2


def test_pass_matrix_table_shares(results: pd.DataFrame) -> None:
    table = report_mgr.scenario_table(results, _scenario(results, report_mgr.SCENARIO_PASS_MATRIX))

    assert len(table) == len(PLUGIN_VARIANTS) * len(ATTACK_VARIANTS)
    assert _row(table, plugin="lsb", attack_params='[{"quality": 70}]')["passed_share"] == pytest.approx(1.0)
    weak = _row(table, params='{"quant_scale": 1.5, "seed": 42}', attack_params='[{"quality": 70}]')
    assert weak["passed_share"] == pytest.approx(0.5)
    assert weak["n"] == 2


def test_format_summary_matches_metric_decimals(results: pd.DataFrame) -> None:
    text = report_mgr.format_summary(metrics.summarize_results(results))

    lsb_none = _row(text, plugin="lsb", attack="none")
    assert lsb_none["psnr"] == "50.50 ± 0.71"
    assert lsb_none["ber"] == "0.0100 ± 0.0141"
    assert lsb_none["n"] == "2"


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
    assert len(scenarios) == 4
    assert _page_count(document) == metadata_thresholds_stages_summary + len(scenarios)
    assert _session_bytes(session) == before


def test_export_pdf_without_results(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    engine.embed(EXAMPLE_IMAGE, ["lsb"], workspace=tmp_path)

    document = _export_without_glyph_warnings(storage_mgr.current_dir(tmp_path), caplog)

    assert document.startswith(b"%PDF")
    assert _page_count(document) == 4
