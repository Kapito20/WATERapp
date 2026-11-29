"""Testy poprawności metryk PSNR, SSIM, BER i NCC oraz planu analizy FPR."""

import math

import numpy as np
import pandas as pd
import pytest
from scipy import stats
from scipy.stats import binom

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
def test_inverted_bits_give_unit_ber_and_minus_one_ncc(length: int, random_bits: np.ndarray) -> None:
    bits = random_bits[:length]

    assert metrics.ber(bits, 1 - bits) == 1.0
    assert metrics.ncc(bits, 1 - bits) == pytest.approx(-1.0)


def test_constant_bit_vectors_give_zero_ncc_for_zero_denominator(random_bits: np.ndarray) -> None:
    zeros = np.zeros(PROFILE_A_BITS, dtype=np.uint8)
    ones = np.ones(PROFILE_A_BITS, dtype=np.uint8)
    bits = random_bits[:PROFILE_A_BITS]

    for first, second in [(zeros, zeros), (ones, ones), (ones, zeros), (zeros, ones), (bits, ones), (bits, zeros), (ones, bits)]:
        assert metrics.ncc(first, second) == 0.0
    assert metrics.ber(zeros, zeros) == 0.0
    assert metrics.ber(zeros, ones) == 1.0


def test_known_pattern_gives_pearson_ber_and_ncc() -> None:
    """``w = 1100``, ``w' = 1110``: średnie 0,5 i 0,75, licznik 0,5, mianownik ``sqrt(1 · 0,75)``."""
    reference = np.tile(np.array([1, 1, 0, 0], dtype=np.uint8), PROFILE_A_BITS // 4)
    extracted = np.tile(np.array([1, 1, 1, 0], dtype=np.uint8), PROFILE_A_BITS // 4)

    assert metrics.ber(reference, extracted) == 0.25
    assert metrics.ncc(reference, extracted) == pytest.approx(1.0 / math.sqrt(3.0))


def test_independent_random_bits_give_half_ber_and_zero_ncc(random_bits: np.ndarray) -> None:
    independent = np.random.default_rng(2).integers(0, 2, PROFILE_B_BITS, dtype=np.uint8)

    assert metrics.ber(random_bits, independent) == pytest.approx(0.5, abs=0.03)
    assert metrics.ncc(random_bits, independent) == pytest.approx(0.0, abs=0.05)


@pytest.mark.parametrize("ones_fraction", [0.62, 0.8, 0.95])
def test_ncc_of_random_read_is_near_zero_for_unbalanced_payload(ones_fraction: float) -> None:
    """Niecentrowane NCC dawało dla takiego ładunku ``≈ sqrt(p)`` przy odczycie losowym i stałym."""
    rng = np.random.default_rng(3)
    unbalanced = (rng.random(PROFILE_B_BITS) < ones_fraction).astype(np.uint8)
    same_proportion = (rng.random(PROFILE_B_BITS) < ones_fraction).astype(np.uint8)
    uniform = rng.integers(0, 2, PROFILE_B_BITS, dtype=np.uint8)

    assert metrics.ncc(unbalanced, same_proportion) == pytest.approx(0.0, abs=0.05)
    assert metrics.ncc(unbalanced, uniform) == pytest.approx(0.0, abs=0.05)
    assert metrics.ncc(unbalanced, np.ones_like(unbalanced)) == 0.0
    assert metrics.ncc(unbalanced, unbalanced.copy()) == pytest.approx(1.0)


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
    result = metrics.evaluate_thresholds(
        metrics.PSNR_MIN_DB,
        metrics.SSIM_MIN,
        metrics.BER_MAX_ATTACKED,
        metrics.NCC_MIN,
        attack="jpeg",
        baseline_passed=True,
    )

    assert result.passed


def test_ncc_threshold_matches_attacked_ber_threshold() -> None:
    assert metrics.NCC_MIN == pytest.approx(1.0 - 2.0 * metrics.BER_MAX_ATTACKED)
    assert metrics.NCC_MIN == pytest.approx(0.70)


def test_balanced_read_at_ber_threshold_meets_ncc_threshold() -> None:
    bit_count, flips_per_value = 1000, 75
    reference = np.repeat(np.array([0, 1], dtype=np.uint8), bit_count // 2)
    extracted = reference.copy()
    extracted[:flips_per_value] = 1
    extracted[-flips_per_value:] = 0
    ber_value = metrics.ber(reference, extracted)
    ncc_value = metrics.ncc(reference, extracted)

    assert ber_value == pytest.approx(metrics.BER_MAX_ATTACKED)
    assert ncc_value == pytest.approx(metrics.NCC_MIN)
    assert metrics.evaluate_thresholds(40.0, 0.99, ber_value, ncc_value + 1e-12, attack="jpeg", baseline_passed=True).passed


def test_ncc_just_below_threshold_fails() -> None:
    result = metrics.evaluate_thresholds(
        40.0, 0.99, 0.0, metrics.NCC_MIN - 1e-9, attack="jpeg", baseline_passed=True
    )

    assert not result.ncc_ok
    assert not result.passed


@pytest.mark.parametrize(
    ("psnr_db", "ssim_value", "ber_value", "ncc_value", "failed_field"),
    [
        (37.99, 0.99, 0.0, 1.0, "psnr_ok"),
        (40.0, 0.949, 0.0, 1.0, "ssim_ok"),
        (40.0, 0.99, 0.151, 1.0, "ber_ok"),
        (40.0, 0.99, 0.0, 0.699, "ncc_ok"),
    ],
)
def test_thresholds_fail_on_single_violation(
    psnr_db: float, ssim_value: float, ber_value: float, ncc_value: float, failed_field: str
) -> None:
    result = metrics.evaluate_thresholds(psnr_db, ssim_value, ber_value, ncc_value, attack="jpeg", baseline_passed=True)

    assert not getattr(result, failed_field)
    assert not result.passed


def test_unattacked_variant_requires_ber_at_most_one_percent() -> None:
    assert metrics.evaluate_thresholds(40.0, 0.99, 0.01, 1.0, attack="none").passed
    assert not metrics.evaluate_thresholds(40.0, 0.99, 0.02, 1.0, attack="none").passed
    assert metrics.evaluate_thresholds(40.0, 0.99, 0.02, 1.0, attack="jpeg", baseline_passed=True).passed


@pytest.mark.parametrize("attack", ["jpeg", "jpeg+gaussian_noise"])
def test_attacked_row_cannot_pass_when_baseline_none_row_failed(attack: str) -> None:
    baseline = metrics.evaluate_thresholds(40.0, 0.99, 0.02, 1.0, attack=metrics.NO_ATTACK)
    attacked = metrics.evaluate_thresholds(40.0, 0.99, 0.0, 1.0, attack=attack, baseline_passed=baseline.passed)

    assert not baseline.passed
    assert attacked.psnr_ok and attacked.ssim_ok and attacked.ber_ok and attacked.ncc_ok
    assert not attacked.baseline_ok
    assert not attacked.passed


def test_attacked_row_without_baseline_status_raises() -> None:
    with pytest.raises(ValueError, match="none"):
        metrics.evaluate_thresholds(40.0, 0.99, 0.0, 1.0, attack="jpeg")


def test_unattacked_row_ignores_baseline_status() -> None:
    result = metrics.evaluate_thresholds(40.0, 0.99, 0.0, 1.0, attack=metrics.NO_ATTACK, baseline_passed=False)

    assert result.baseline_ok
    assert result.passed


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


def test_summary_confidence_interval_matches_student_t_over_images() -> None:
    values = (50.0, 53.0, 51.0, 52.0)
    results = pd.DataFrame([_results_row(f"{index}.png", "none", psnr_db, 0.0) for index, psnr_db in enumerate(values)])

    summary = metrics.summarize_results(results, (*metrics.SUMMARY_STATISTICS, *metrics.RANGE_STATISTICS))
    row = summary.iloc[0]

    expected = stats.t.interval(0.95, len(values) - 1, loc=np.mean(values), scale=np.std(values, ddof=1) / np.sqrt(len(values)))
    assert (row["psnr_ci_low"], row["psnr_ci_high"]) == pytest.approx(expected)
    assert row["ssim_ci_low"] == row["ssim_ci_high"] == pytest.approx(0.99)
    assert math.isnan(row["attack_psnr_ci_low"])
    assert [column for column in summary.columns if column.startswith("psnr_")] == [
        "psnr_mean",
        "psnr_std",
        "psnr_ci_low",
        "psnr_ci_high",
        "psnr_min",
        "psnr_max",
    ]


def test_confidence_bounds_are_clipped_to_metric_domain() -> None:
    half_width = stats.t.ppf(0.975, 2) * 0.02 / np.sqrt(3)

    low, high = metrics.confidence_bounds([0.01, 0.99], [0.02, 0.02], [3, 3], metrics.METRIC_DOMAINS["ber"])

    assert low[0] == 0.0 and high[0] == pytest.approx(0.01 + half_width)
    assert low[1] == pytest.approx(0.99 - half_width) and high[1] == 1.0


def test_confidence_bounds_undefined_for_single_value_or_infinite_mean() -> None:
    low, high = metrics.confidence_bounds([0.5, math.inf, 0.5], [math.nan, math.nan, 0.1], [1, 3, 3])

    assert np.isnan(low[:2]).all() and np.isnan(high[:2]).all()
    assert np.isfinite([low[2], high[2]]).all()


def test_summary_without_interval_for_single_image_or_infinite_psnr() -> None:
    results = pd.DataFrame([_results_row("1.png", "none", 50.0, 0.0), _results_row("1.png", "jpeg", math.inf, 0.2)])

    summary = metrics.summarize_results(pd.concat([results, results.assign(image="2.png")], ignore_index=True)).set_index("attack")

    assert math.isnan(summary.loc["jpeg", "psnr_ci_low"]) and math.isinf(summary.loc["jpeg", "psnr_mean"])
    single = metrics.summarize_results(results).set_index("attack")
    assert math.isnan(single.loc["none", "psnr_ci_low"]) and math.isnan(single.loc["none", "psnr_ci_high"])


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


def test_detection_rate_counts_ber_at_most_tau_inclusive() -> None:
    ber_values = [0.0, 0.15, 0.1501, 0.5]

    assert metrics.detection_rate(ber_values) == pytest.approx(0.5)
    assert metrics.detection_rate(ber_values, tau=0.0) == pytest.approx(0.25)
    assert metrics.is_false_positive(metrics.BER_MAX_ATTACKED)
    assert not metrics.is_false_positive(0.1501)


def test_detection_curve_is_monotonic_and_matches_rate_on_grid() -> None:
    ber_values = np.random.default_rng(3).uniform(0.3, 0.7, 40)

    curve = metrics.detection_curve(ber_values)

    assert metrics.FPR_THRESHOLDS[0] == 0.0 and metrics.FPR_THRESHOLDS[-1] == metrics.RANDOM_GUESS_BER
    assert len(curve) == len(metrics.FPR_THRESHOLDS) == 51
    assert np.all(np.diff(curve) >= 0)
    assert curve == pytest.approx([metrics.detection_rate(ber_values, tau) for tau in metrics.FPR_THRESHOLDS])


@pytest.mark.parametrize("ber_values", [[], [0.2, math.nan], [0.2, 1.5], [-0.1]])
def test_detection_rate_rejects_empty_and_invalid_ber(ber_values: list[float]) -> None:
    with pytest.raises(ValueError):
        metrics.detection_rate(ber_values)


def test_binomial_fpr_equals_exact_sum_for_small_k() -> None:
    assert metrics.binomial_fpr(10, 0.1) == pytest.approx((1 + 10) / 2**10)
    assert metrics.binomial_fpr(10, 0.0) == pytest.approx(1 / 2**10)
    assert metrics.binomial_fpr(10, 1.0) == pytest.approx(1.0)


@pytest.mark.parametrize("n_bits", [832, PROFILE_A_BITS])
@pytest.mark.parametrize("tau", [0.15, 0.29, 0.45, 0.5])
def test_binomial_fpr_matches_binomial_cdf(n_bits: int, tau: float) -> None:
    errors = round(tau * n_bits) if math.isclose(tau * n_bits, round(tau * n_bits)) else math.floor(tau * n_bits)

    expected_log10 = binom.logcdf(errors, n_bits, 0.5) / math.log(10)

    assert metrics.binomial_fpr_log10(n_bits, tau) == pytest.approx(expected_log10, rel=1e-9)


def test_binomial_fpr_log10_stays_finite_below_float_range() -> None:
    log10_value = metrics.binomial_fpr_log10(PROFILE_B_BITS, metrics.BER_MAX_ATTACKED)

    assert math.isfinite(log10_value) and log10_value < -300
    assert metrics.binomial_fpr(PROFILE_B_BITS, metrics.BER_MAX_ATTACKED) == 0.0


def test_ber_equal_to_tau_counts_as_error_budget_despite_float_product() -> None:
    assert 0.29 * 100 < 29
    assert metrics.binomial_fpr(100, 0.29) == pytest.approx(binom.cdf(29, 100, 0.5))


@pytest.mark.parametrize("n_bits", [832, PROFILE_A_BITS, PROFILE_B_BITS])
def test_binomial_threshold_is_largest_ber_with_fpr_within_target(n_bits: int) -> None:
    tau = metrics.binomial_threshold(n_bits)

    assert tau * n_bits == pytest.approx(round(tau * n_bits))
    assert metrics.binomial_fpr(n_bits, tau) <= metrics.FPR_TARGET
    assert metrics.binomial_fpr(n_bits, tau + 1 / n_bits) > metrics.FPR_TARGET
    assert metrics.BER_MAX_ATTACKED < tau < metrics.RANDOM_GUESS_BER


def test_binomial_threshold_without_admissible_threshold_is_nan() -> None:
    assert math.isnan(metrics.binomial_threshold(8))
    with pytest.raises(ValueError):
        metrics.binomial_threshold(PROFILE_A_BITS, target=0.0)
    with pytest.raises(ValueError):
        metrics.binomial_fpr_log10(0, 0.1)


def test_threshold_at_target_and_tpr_at_fpr() -> None:
    negative = [0.3, 0.48, 0.5, 0.52]
    positive = [0.0, 0.01, 0.2, 0.35]

    assert metrics.threshold_at_target(negative) == pytest.approx(0.29)
    assert metrics.tpr_at_fpr(positive, negative) == (pytest.approx(0.29), pytest.approx(0.75))
    assert metrics.tpr_at_fpr(positive, negative, target=0.25) == (pytest.approx(0.47), pytest.approx(1.0))


def test_tpr_at_fpr_without_admissible_threshold_detects_nothing() -> None:
    tau, tpr = metrics.tpr_at_fpr([0.0, 0.1], [0.0, 0.5])

    assert math.isnan(tau)
    assert tpr == 0.0


def _fpr_row(image: str, plugin: str, ber_value: float, capacity: int = PROFILE_A_BITS) -> dict[str, object]:
    return {
        "image": image,
        "plugin": plugin,
        "params": "{}",
        "profile": "A",
        "payload": "random:seed=42",
        "reference_image": "",
        "capacity_bits": capacity,
        "ber": ber_value,
        "ncc": 0.5 - ber_value,
        "false_positive": metrics.is_false_positive(ber_value),
        "extract_time_s": 0.01,
    }


def test_summarize_fpr_reports_rates_statistics_and_binomial_reference() -> None:
    fpr_results = pd.DataFrame(
        [
            _fpr_row("1.png", "dct", 0.1),
            _fpr_row("2.png", "dct", 0.5),
            _fpr_row("3.png", "dct", 0.48),
            _fpr_row("1.png", "lsb", 0.5, capacity=832),
        ]
    )

    summary = metrics.summarize_fpr(fpr_results).set_index("plugin")

    assert list(summary.reset_index().columns) == list(metrics.FPR_SUMMARY_COLUMNS)
    assert summary.loc["dct", "n"] == 3
    assert summary.loc["dct", metrics.FALSE_POSITIVES_COLUMN] == 1
    assert summary.loc["dct", metrics.FPR_COLUMN] == pytest.approx(1 / 3)
    assert summary.loc["dct", "ber_min"] == pytest.approx(0.1)
    assert summary.loc["dct", "ber_max"] == pytest.approx(0.5)
    assert summary.loc["dct", metrics.TAU_AT_TARGET_COLUMN] == pytest.approx(0.09)
    assert summary.loc["lsb", metrics.TAU_AT_TARGET_COLUMN] == pytest.approx(0.49)
    assert math.isnan(summary.loc["lsb", "ber_std"])
    assert summary.loc["lsb", metrics.BINOMIAL_FPR_LOG10_COLUMN] == pytest.approx(metrics.binomial_fpr_log10(832))
    assert summary.loc["dct", metrics.BINOMIAL_TAU_COLUMN] == pytest.approx(metrics.binomial_threshold(PROFILE_A_BITS))


def test_summarize_tpr_at_fpr_pairs_marked_rows_with_unmarked_images_of_variant() -> None:
    results = pd.DataFrame(
        [
            {**_results_row(image, attack, 50.0, ber_value), "plugin": plugin, "payload": "random:seed=42"}
            for plugin in ("dct", "dwt")
            for image, attack, ber_value in (("1.png", "none", 0.0), ("2.png", "none", 0.01), ("1.png", "jpeg", 0.4), ("2.png", "jpeg", 0.1))
        ]
    )
    fpr_results = pd.DataFrame([_fpr_row("1.png", "dct", 0.47), _fpr_row("2.png", "dct", 0.52)])

    paired = metrics.summarize_tpr_at_fpr(results, fpr_results)
    tpr = paired.set_index("attack")

    assert list(paired.columns) == list(metrics.TPR_SUMMARY_COLUMNS)
    assert set(tpr["plugin"]) == {"dct"}
    assert tpr.loc["jpeg", "n"] == 2 and tpr.loc["jpeg", metrics.NEGATIVE_COUNT_COLUMN] == 2
    assert tpr.loc["jpeg", metrics.TPR_COLUMN] == pytest.approx(0.5)
    assert tpr.loc["jpeg", metrics.FPR_COLUMN] == 0.0
    assert tpr.loc["jpeg", metrics.TAU_AT_TARGET_COLUMN] == pytest.approx(0.46)
    assert tpr.loc["jpeg", metrics.TPR_AT_TARGET_COLUMN] == pytest.approx(1.0)
    assert tpr.loc["none", metrics.TPR_AT_TARGET_COLUMN] == pytest.approx(1.0)


@pytest.mark.parametrize("n_bits, expected_tau", [(32, 6), (64, 19), (128, 46), (256, 102)])
def test_signature_threshold_matches_binomial_threshold(n_bits: int, expected_tau: int) -> None:
    tau = metrics.signature_threshold(n_bits)

    assert tau == expected_tau
    assert tau == round(metrics.binomial_threshold(n_bits) * n_bits)
    assert binom.cdf(tau, n_bits, 0.5) <= metrics.FPR_TARGET < binom.cdf(tau + 1, n_bits, 0.5)


def test_signature_threshold_without_admissible_threshold_raises() -> None:
    with pytest.raises(ValueError):
        metrics.signature_threshold(8)


def test_verify_signature_reports_hamming_verdict_and_exact_read() -> None:
    reference = np.zeros(64, dtype=np.uint8)
    within = reference.copy()
    within[:19] = 1
    beyond = reference.copy()
    beyond[:20] = 1

    exact = metrics.verify_signature(reference, reference.copy(), tau_bits=19)
    tolerated = metrics.verify_signature(reference, within, tau_bits=19)
    rejected = metrics.verify_signature(reference, beyond, tau_bits=19)

    assert (exact.hamming, exact.signature_ber, exact.verified, exact.exact) == (0, 0.0, True, True)
    assert (tolerated.hamming, tolerated.verified, tolerated.exact) == (19, True, False)
    assert tolerated.signature_ber == pytest.approx(19 / 64)
    assert (rejected.hamming, rejected.verified) == (20, False)
    with pytest.raises(ValueError):
        metrics.verify_signature(reference, reference, tau_bits=65)
    with pytest.raises(ValueError):
        metrics.verify_signature(reference, reference[:32], tau_bits=6)


def test_repetition_error_probability_matches_darbon_table() -> None:
    assert metrics.repetition_error_probability(0.1, 3) == pytest.approx(0.028)
    assert metrics.repetition_error_probability(0.1, 1) == pytest.approx(0.1)
    assert metrics.repetition_error_probability(0.0, 7) == 0.0
    assert metrics.repetition_error_probability(1.0, 7) == 1.0
    assert metrics.repetition_error_probability(0.5, 16) == pytest.approx(0.5)


@pytest.mark.parametrize("half_copies", [1, 2, 4, 8, 16])
@pytest.mark.parametrize("p", [0.05, 0.1, 0.2, 0.3])
def test_repetition_error_probability_even_copies_equal_previous_odd(half_copies: int, p: float) -> None:
    even = metrics.repetition_error_probability(p, 2 * half_copies)
    odd = metrics.repetition_error_probability(p, 2 * half_copies - 1)

    assert even == pytest.approx(odd)


@pytest.mark.parametrize("p, copies", [(-0.1, 3), (1.5, 3), (math.nan, 3), (0.1, 0)])
def test_repetition_error_probability_rejects_invalid_input(p: float, copies: int) -> None:
    with pytest.raises(ValueError):
        metrics.repetition_error_probability(p, copies)


@pytest.mark.parametrize("n", [1, 5, 40, 1000])
def test_wilson_interval_stays_in_unit_range_for_extreme_counts(n: int) -> None:
    low_zero, high_zero = metrics.wilson_interval(0, n)
    low_full, high_full = metrics.wilson_interval(n, n)

    assert low_zero == 0.0 and 0.0 < high_zero <= 1.0
    assert high_full == 1.0 and 0.0 <= low_full < 1.0
    assert low_full == pytest.approx(1.0 - high_zero)


def test_wilson_interval_contains_proportion_and_matches_closed_form() -> None:
    low, high = metrics.wilson_interval(7, 20)
    z = stats.norm.ppf(0.975)
    p_hat, n = 0.35, 20
    center = (p_hat + z**2 / (2 * n)) / (1 + z**2 / n)
    margin = z * math.sqrt(p_hat * (1 - p_hat) / n + z**2 / (4 * n**2)) / (1 + z**2 / n)

    assert low < p_hat < high
    assert (low, high) == pytest.approx((center - margin, center + margin))
    with pytest.raises(ValueError):
        metrics.wilson_interval(21, 20)
    with pytest.raises(ValueError):
        metrics.wilson_interval(0, 0)
