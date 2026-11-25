"""Testy poprawności metryk PSNR, SSIM, BER i NCC."""

import math

import numpy as np
import pandas as pd
import pytest

from core import metrics

PROFILE_A_BITS = 1024
PROFILE_B_BITS = 4096


@pytest.fixture(scope="module")
def random_rgb() -> np.ndarray:
    """Losowy obraz RGB 512x512 z zakresu ``[1, 254]``, aby przesunięcie o ±1 nie wymagało przycięcia."""
    return np.random.default_rng(0).integers(1, 255, (512, 512, 3), dtype=np.uint8)


@pytest.fixture(scope="module")
def random_bits() -> np.ndarray:
    return np.random.default_rng(1).integers(0, 2, PROFILE_B_BITS, dtype=np.uint8)


def test_identical_images_give_infinite_psnr_and_unit_ssim(random_rgb: np.ndarray) -> None:
    assert metrics.psnr(random_rgb, random_rgb.copy()) == math.inf
    assert metrics.ssim(random_rgb, random_rgb.copy()) == pytest.approx(1.0)


def test_unit_error_on_every_pixel_gives_psnr_of_unit_mse(random_rgb: np.ndarray) -> None:
    shifted = random_rgb + np.uint8(1)

    assert metrics.psnr(random_rgb, shifted) == pytest.approx(20.0 * math.log10(255.0))
    assert metrics.ssim(random_rgb, shifted) < 1.0


@pytest.mark.parametrize(
    "metric", [metrics.psnr, metrics.ssim, metrics.difference_map], ids=["psnr", "ssim", "difference_map"]
)
def test_image_metrics_reject_non_rgb_input(metric, random_rgb: np.ndarray) -> None:
    gray = random_rgb[:, :, 0]

    with pytest.raises(ValueError):
        metric(gray, gray)
    with pytest.raises(ValueError):
        metric(random_rgb, random_rgb[:256])
    with pytest.raises(TypeError):
        metric(random_rgb.astype(np.float64), random_rgb)


def test_difference_map_of_identical_images_is_all_zeros(random_rgb: np.ndarray) -> None:
    difference = metrics.difference_map(random_rgb, random_rgb.copy())

    assert difference.shape == random_rgb.shape[:2]
    assert difference.dtype == np.uint8
    assert not difference.any()


def test_difference_map_of_unit_change_is_all_ones(random_rgb: np.ndarray) -> None:
    signs = np.random.default_rng(2).choice(np.array([-1, 1], dtype=np.int16), random_rgb.shape)
    changed = (random_rgb.astype(np.int16) + signs).astype(np.uint8)
    all_ones = np.ones(random_rgb.shape[:2], dtype=np.uint8)

    assert np.array_equal(metrics.difference_map(random_rgb, changed), all_ones)
    assert np.array_equal(metrics.difference_map(changed, random_rgb), all_ones)


def test_difference_map_takes_largest_channel_difference() -> None:
    reference = np.full((4, 4, 3), 100, dtype=np.uint8)
    changed = reference.copy()
    changed[1, 2] = (101, 93, 100)
    expected = np.zeros((4, 4), dtype=np.uint8)
    expected[1, 2] = 7

    assert np.array_equal(metrics.difference_map(reference, changed), expected)


@pytest.mark.parametrize("length", [PROFILE_A_BITS, PROFILE_B_BITS])
def test_identical_bits_give_zero_ber_and_unit_ncc(length: int, random_bits: np.ndarray) -> None:
    bits = random_bits[:length]

    assert metrics.ber(bits, bits.copy()) == 0.0
    assert metrics.ncc(bits, bits.copy()) == pytest.approx(1.0)


@pytest.mark.parametrize("length", [PROFILE_A_BITS, PROFILE_B_BITS])
def test_inverted_bits_give_unit_ber_and_zero_ncc(length: int, random_bits: np.ndarray) -> None:
    bits = random_bits[:length]

    assert metrics.ber(bits, 1 - bits) == 1.0
    assert metrics.ncc(bits, 1 - bits) == 0.0


def test_all_zero_bits_give_zero_ncc_for_zero_denominator() -> None:
    zeros = np.zeros(PROFILE_A_BITS, dtype=np.uint8)
    ones = np.ones(PROFILE_A_BITS, dtype=np.uint8)

    assert metrics.ncc(zeros, zeros) == 0.0
    assert metrics.ncc(ones, zeros) == 0.0
    assert metrics.ncc(zeros, ones) == 0.0
    assert metrics.ber(zeros, zeros) == 0.0
    assert metrics.ber(zeros, ones) == 1.0


def test_half_bits_wrong_gives_known_ber_and_ncc() -> None:
    reference = np.ones(PROFILE_A_BITS, dtype=np.uint8)
    extracted = reference.copy()
    extracted[: PROFILE_A_BITS // 2] = 0

    assert metrics.ber(reference, extracted) == 0.5
    assert metrics.ncc(reference, extracted) == pytest.approx(1.0 / math.sqrt(2.0))


def test_independent_random_bits_give_ber_and_ncc_near_half(random_bits: np.ndarray) -> None:
    independent = np.random.default_rng(2).integers(0, 2, PROFILE_B_BITS, dtype=np.uint8)

    assert metrics.ber(random_bits, independent) == pytest.approx(0.5, abs=0.03)
    assert metrics.ncc(random_bits, independent) == pytest.approx(0.5, abs=0.03)


@pytest.mark.parametrize("metric", [metrics.ber, metrics.ncc], ids=["ber", "ncc"])
def test_bit_metrics_reject_invalid_vectors(metric) -> None:
    bits = np.zeros(8, dtype=np.uint8)

    with pytest.raises(ValueError):
        metric(bits, bits[:4])
    with pytest.raises(ValueError):
        metric(bits, np.full(8, 2, dtype=np.uint8))
    with pytest.raises(ValueError):
        metric(bits[:0], bits[:0])


def test_thresholds_pass_exactly_at_boundaries() -> None:
    result = metrics.evaluate_thresholds(38.0, 0.95, 0.15, 0.85, attack="jpeg")

    assert result.passed


@pytest.mark.parametrize(
    ("psnr_db", "ssim_value", "ber_value", "ncc_value", "failed_field"),
    [
        (37.99, 0.99, 0.0, 1.0, "psnr_ok"),
        (40.0, 0.949, 0.0, 1.0, "ssim_ok"),
        (40.0, 0.99, 0.151, 1.0, "ber_ok"),
        (40.0, 0.99, 0.0, 0.849, "ncc_ok"),
    ],
)
def test_thresholds_fail_on_single_violation(
    psnr_db: float, ssim_value: float, ber_value: float, ncc_value: float, failed_field: str
) -> None:
    result = metrics.evaluate_thresholds(psnr_db, ssim_value, ber_value, ncc_value, attack="jpeg")

    assert not getattr(result, failed_field)
    assert not result.passed


def test_unattacked_variant_requires_ber_at_most_one_percent() -> None:
    assert metrics.evaluate_thresholds(40.0, 0.99, 0.01, 1.0, attack="none").passed
    assert not metrics.evaluate_thresholds(40.0, 0.99, 0.02, 1.0, attack="none").passed
    assert metrics.evaluate_thresholds(40.0, 0.99, 0.02, 1.0, attack="jpeg").passed


def test_infinite_psnr_passes_threshold() -> None:
    assert metrics.evaluate_thresholds(math.inf, 1.0, 0.0, 1.0, attack="none").passed


def _results_row(image: str, attack: str, psnr_db: float, ber_value: float) -> dict[str, object]:
    attacked = attack != metrics.NO_ATTACK
    return {
        "image": image,
        "plugin": "lsb_plugin",
        "params": "{}",
        "profile": "A",
        "payload": "random",
        "attack": attack,
        "attack_params": "{}",
        "psnr": psnr_db,
        "ssim": 0.99,
        "attack_psnr": psnr_db - 10.0 if attacked else math.nan,
        "attack_ssim": 0.9 if attacked else math.nan,
        "ber": ber_value,
        "ncc": 1.0 - ber_value,
        "embed_time_s": 0.01,
        "extract_time_s": 0.02,
    }


def test_summary_reports_mean_std_and_count_per_group() -> None:
    results = pd.DataFrame(
        [
            _results_row("1.png", "none", 50.0, 0.0),
            _results_row("2.png", "none", 52.0, 0.0),
            _results_row("3.png", "none", 54.0, 0.0),
            _results_row("1.png", "jpeg", 50.0, 0.25),
        ]
    )

    summary = metrics.summarize_results(results).set_index("attack")

    assert summary.loc["none", "n"] == 3
    assert summary.loc["none", "psnr_mean"] == pytest.approx(52.0)
    assert summary.loc["none", "psnr_std"] == pytest.approx(2.0)
    assert summary.loc["none", "ssim_std"] == pytest.approx(0.0)
    assert summary.loc["jpeg", "n"] == 1
    assert summary.loc["jpeg", "ber_mean"] == pytest.approx(0.25)
    assert math.isnan(summary.loc["jpeg", "ber_std"])
    for metric in metrics.SUMMARY_VALUE_COLUMNS:
        assert f"{metric}_mean" in summary.columns
        assert f"{metric}_std" in summary.columns
    assert summary.loc["jpeg", "attack_psnr_mean"] == pytest.approx(40.0)
    assert math.isnan(summary.loc["none", "attack_psnr_mean"])
    assert math.isnan(summary.loc["none", "attack_ssim_std"])


def test_summary_with_range_statistics_reports_min_and_max() -> None:
    results = pd.DataFrame([_results_row(f"{index}.png", "none", psnr_db, 0.0) for index, psnr_db in enumerate((50.0, 53.0, 51.0))])

    summary = metrics.summarize_results(results, (*metrics.SUMMARY_STATISTICS, *metrics.RANGE_STATISTICS)).iloc[0]

    assert summary["psnr_min"] == pytest.approx(50.0)
    assert summary["psnr_max"] == pytest.approx(53.0)
    assert summary["psnr_mean"] == pytest.approx(51.333, abs=1e-3)
    assert math.isnan(summary["attack_psnr_min"])


def test_attack_quality_columns_and_decimals() -> None:
    assert metrics.SUMMARY_VALUE_COLUMNS.index("attack_psnr") == metrics.SUMMARY_VALUE_COLUMNS.index("ssim") + 1
    assert metrics.METRIC_DECIMALS["attack_psnr"] == metrics.METRIC_DECIMALS["psnr"]
    assert metrics.METRIC_DECIMALS["attack_ssim"] == metrics.METRIC_DECIMALS["ssim"]


def test_random_extraction_ber_is_near_random_guess_level(random_bits: np.ndarray) -> None:
    guessed = np.random.default_rng(7).integers(0, 2, random_bits.size, dtype=np.uint8)

    assert metrics.RANDOM_GUESS_BER == 0.5
    assert metrics.ber(random_bits, guessed) == pytest.approx(metrics.RANDOM_GUESS_BER, abs=0.03)


def test_summary_rejects_missing_columns() -> None:
    results = pd.DataFrame([_results_row("1.png", "none", 50.0, 0.0)]).drop(columns=["ncc"])

    with pytest.raises(ValueError, match="ncc"):
        metrics.summarize_results(results)
