"""Testy ataku adwersarialnego: odpowiedniki ekstraktorów i środowisko treningowe.

Moduł jest pomijany bez ``torch``. Testy zgodności bitów, podziału danych i przebiegu dymnego wymagają
zbioru ``workspace/datasets/BOWS2/cover/`` (poza Gitem), a wtyczka DCT-STDM – pliku
``workspace/plugins/dct_stdm_plugin.py``; bez nich odpowiednie testy są pomijane z komunikatem.
"""

import math
import re
import shutil
import signal
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
import pywt
from scipy import stats
from scipy.fft import dctn

from core import attack_mgr, engine, image_mgr, metrics

torch = pytest.importorskip("torch")
surrogate_extractors = pytest.importorskip("training.surrogate_extractors")
adversarial_env = pytest.importorskip("training.adversarial_env")
dl_attacks = pytest.importorskip("core.dl_attacks")

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BOWS2_COVER_DIR = PROJECT_ROOT / "workspace" / "datasets" / "BOWS2" / "cover"
VALIDATION_POSITIONS = range(100, 500, 20)
"""Co 20. obraz walidacji (pozycje 100–499 listy ``sorted()`` nazw BOWS2) – 20 obrazów."""
KEYS: tuple[int, ...] = (42, 1_234_567, 2_000_000_011)
PAYLOAD_LENGTH = 1024
AGREEMENT_THRESHOLD = 0.99
TRANSFORM_TOLERANCE = 1e-4
ORACLE_PLUGIN_KEYS: tuple[str, ...] = ("dwt", "dwt_dct", "dwt_svd", "dct_stdm")
CONDITIONS: Mapping[str, tuple[str, dict[str, Any]] | None] = {
    "watermarked": None,
    "gaussian_noise": ("gaussian_noise", {"sigma": 2.0}),
    "jpeg": ("jpeg", {"quality": 90}),
}
NON_ORACLE_PLUGIN_KEY = "lsb"


def _random_image(shape: tuple[int, ...], seed: int = 0) -> np.ndarray:
    return np.random.default_rng(seed).integers(0, 256, shape, dtype=np.uint8)


def _oracle_info(key: str) -> engine.PluginInfo:
    try:
        return engine.get_plugin(key)
    except KeyError:
        pytest.skip(f"Brak wtyczki wyroczni {key!r} (wtyczki użytkownika leżą w workspace/plugins/, poza Gitem).")


@pytest.fixture(scope="module")
def validation_covers() -> list[tuple[np.ndarray, np.ndarray]]:
    """Kanał Y i nośnik RGB 20 obrazów walidacyjnych po regule 512x512 (jak ``engine.embed``)."""
    if not BOWS2_COVER_DIR.is_dir():
        pytest.skip(f"Brak zbioru walidacyjnego: {BOWS2_COVER_DIR}.")
    names = sorted(path.name for path in BOWS2_COVER_DIR.iterdir() if image_mgr.is_image_name(path.name))
    if len(names) <= VALIDATION_POSITIONS[-1]:
        pytest.skip(f"Zbiór {BOWS2_COVER_DIR} ma {len(names)} obrazów, potrzeba co najmniej {VALIDATION_POSITIONS[-1] + 1}.")
    return [_luminance_and_cover(image_mgr.load_image(BOWS2_COVER_DIR / names[position])) for position in VALIDATION_POSITIONS]


def _luminance_and_cover(cover_rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    return image_mgr.split_luminance(cover_rgb)[0], cover_rgb


def _attacked_luminance(
    plugin: Any, cover: tuple[np.ndarray, np.ndarray], bits: np.ndarray, condition: tuple[str, dict[str, Any]] | None
) -> np.ndarray:
    """Potok silnika: osadzanie w Y, zastąpienie Y nośnika RGB, atak na RGB i ponowny pomost RGB → Y."""
    luminance, cover_rgb = cover
    watermarked = image_mgr.replace_luminance(cover_rgb, plugin.embed(luminance, bits))
    if condition is not None:
        name, params = condition
        watermarked = attack_mgr.apply_attack(watermarked, name, params)
    return image_mgr.split_luminance(watermarked)[0]


@pytest.fixture(scope="module", params=ORACLE_PLUGIN_KEYS)
def oracle_agreement(
    request: pytest.FixtureRequest, validation_covers: list[tuple[np.ndarray, np.ndarray]]
) -> dict[str, tuple[float, float]]:
    """Zgodność twardych bitów odpowiednika z ``plugin.extract()``: warunek → (średnia, najgorszy obraz)."""
    info = _oracle_info(request.param)
    surrogate = surrogate_extractors.surrogate_for(info, PAYLOAD_LENGTH)
    agreement: dict[str, tuple[float, float]] = {}
    for condition_name, condition in CONDITIONS.items():
        per_image: list[np.ndarray] = []
        for seed in KEYS:
            plugin = surrogate.keyed_plugin(seed)
            rng = np.random.default_rng(seed)
            attacked, expected, materials = [], [], []
            for cover in validation_covers:
                bits = rng.integers(0, 2, PAYLOAD_LENGTH, dtype=np.uint8)
                luminance = _attacked_luminance(plugin, cover, bits, condition)
                reference = None if info.is_blind else cover[0]
                attacked.append(luminance)
                expected.append(plugin.extract(luminance, PAYLOAD_LENGTH, reference_image=reference))
                materials.append(surrogate.key_material(seed, reference))
            margins = surrogate.margins(
                torch.as_tensor(np.stack(attacked), dtype=torch.float32),
                surrogate_extractors.stack_key_material(materials),
            )
            per_image.append((surrogate_extractors.hard_bits(margins).numpy() == np.stack(expected)).mean(axis=1))
        scores = np.concatenate(per_image)
        agreement[condition_name] = (float(scores.mean()), float(scores.min()))
    return agreement


@pytest.mark.parametrize("condition", list(CONDITIONS))
def test_surrogate_bits_agree_with_plugin_extract(oracle_agreement: dict[str, tuple[float, float]], condition: str) -> None:
    mean_agreement, worst_image = oracle_agreement[condition]
    assert mean_agreement >= AGREEMENT_THRESHOLD, f"zgodność {mean_agreement:.4f} (najgorszy obraz {worst_image:.4f})"


@pytest.mark.parametrize(("wavelet", "level"), [("db5", 3), ("db5", 4), ("haar", 1)])
def test_wavedec2_matches_pywt_periodization(wavelet: str, level: int) -> None:
    image = _random_image((512, 512)).astype(np.float64)
    expected = pywt.wavedec2(image, wavelet, mode="periodization", level=level)
    actual = surrogate_extractors.wavedec2(torch.as_tensor(image[None]), wavelet, level)

    np.testing.assert_allclose(actual[0][0].numpy(), expected[0], atol=TRANSFORM_TOLERANCE, rtol=0)
    for actual_bands, expected_bands in zip(actual[1:], expected[1:], strict=True):
        for actual_band, expected_band in zip(actual_bands, expected_bands, strict=True):
            np.testing.assert_allclose(actual_band[0].numpy(), expected_band, atol=TRANSFORM_TOLERANCE, rtol=0)


def test_block_dct_matches_scipy_dctn() -> None:
    image = _random_image((2, 256, 256)).astype(np.float64)
    blocks = image.reshape(2, 32, 8, 32, 8).swapaxes(2, 3).reshape(2, -1, 8, 8)
    expected = dctn(blocks, axes=(2, 3), norm="ortho")

    actual = surrogate_extractors.block_dct(surrogate_extractors.split_blocks(torch.as_tensor(image), 8))

    np.testing.assert_allclose(actual.numpy(), expected, atol=TRANSFORM_TOLERANCE, rtol=0)


def test_block_singular_values_match_numpy_svd() -> None:
    subband = np.random.default_rng(1).normal(0.0, 40.0, (1, 256, 256))
    blocks = surrogate_extractors.split_blocks(torch.as_tensor(subband), 4)
    expected = np.linalg.svd(blocks.numpy(), compute_uv=False)

    np.testing.assert_allclose(torch.linalg.svdvals(blocks).numpy(), expected, atol=TRANSFORM_TOLERANCE, rtol=0)


def test_rgb_to_luminance_ste_matches_split_luminance_and_passes_bt601_gradient() -> None:
    rgb = _random_image((512, 512, 3), seed=3)
    pixels = torch.as_tensor(rgb, dtype=torch.float32).permute(2, 0, 1)[None].requires_grad_(True)

    luminance = surrogate_extractors.rgb_to_luminance_ste(pixels)
    luminance.sum().backward()

    np.testing.assert_array_equal(luminance[0].detach().numpy(), image_mgr.split_luminance(rgb)[0])
    channel_gradients = pixels.grad[0].mean(dim=(1, 2)).numpy()
    np.testing.assert_allclose(channel_gradients, surrogate_extractors.BT601_LUMA_WEIGHTS, rtol=1e-6)


def test_round_ste_quantizes_forward_and_passes_gradient_inside_range() -> None:
    pixels = torch.tensor([-3.2, 0.4, 127.5, 128.6, 254.7, 260.0], requires_grad=True)

    quantized = surrogate_extractors.round_ste(pixels)
    quantized.sum().backward()

    np.testing.assert_array_equal(quantized.detach().numpy(), np.clip(np.round(pixels.detach().numpy()), 0, 255))
    np.testing.assert_array_equal(pixels.grad.numpy(), [0.0, 1.0, 1.0, 1.0, 1.0, 0.0])


@pytest.mark.parametrize("plugin_key", ORACLE_PLUGIN_KEYS)
def test_soft_bit_error_rate_gradient_is_finite_and_nonzero(plugin_key: str) -> None:
    info = _oracle_info(plugin_key)
    surrogate = surrogate_extractors.surrogate_for(info, PAYLOAD_LENGTH)
    cover = _luminance_and_cover(image_mgr.load_image(PROJECT_ROOT / "src" / "example.png"))
    bits = np.random.default_rng(0).integers(0, 2, PAYLOAD_LENGTH, dtype=np.uint8)
    plugin = surrogate.keyed_plugin(KEYS[0])
    watermarked = _attacked_luminance(plugin, cover, bits, CONDITIONS["gaussian_noise"])
    reference = None if info.is_blind else cover[0]
    key = surrogate_extractors.stack_key_material([surrogate.key_material(KEYS[0], reference)])
    luminance = torch.as_tensor(watermarked[None], dtype=torch.float32).requires_grad_(True)

    margins = surrogate.margins(surrogate_extractors.round_ste(luminance), key)
    soft_ber = surrogate_extractors.soft_bit_error_rate(margins, torch.as_tensor(bits[None]), surrogate.temperature)
    soft_ber.sum().backward()

    assert luminance.grad.dtype == torch.float32
    assert torch.isfinite(luminance.grad).all()
    assert luminance.grad.abs().sum() > 0


def test_kundur_ties_follow_plugin_tie_break() -> None:
    surrogate = surrogate_extractors.surrogate_for(_oracle_info("dwt"), PAYLOAD_LENGTH)
    plugin = surrogate.keyed_plugin(KEYS[0])
    flat = np.full((512, 512), 128, dtype=np.uint8)
    key = surrogate_extractors.stack_key_material([surrogate.key_material(KEYS[0])])

    margins = surrogate.margins(torch.as_tensor(flat[None], dtype=torch.float64), key)

    np.testing.assert_array_equal(surrogate_extractors.hard_bits(margins)[0].numpy(), plugin.extract(flat, PAYLOAD_LENGTH))


@pytest.mark.parametrize(
    ("factory", "error"),
    [
        (lambda: surrogate_extractors.surrogate_for(engine.get_plugin(NON_ORACLE_PLUGIN_KEY), PAYLOAD_LENGTH), KeyError),
        (lambda: surrogate_extractors.surrogate_for(engine.get_plugin("dwt_svd"), 8193), ValueError),
        (lambda: surrogate_extractors.surrogate_for(engine.get_plugin("dwt_dct"), PAYLOAD_LENGTH).key_material(42), ValueError),
    ],
    ids=["plugin-outside-oracle", "payload-over-capacity", "non-blind-without-reference"],
)
def test_surrogate_rejects_invalid_requests(factory: Callable[[], Any], error: type[Exception]) -> None:
    with pytest.raises(error):
        factory()


def test_surrogate_rejects_plugin_version_it_does_not_reproduce() -> None:
    info = engine.get_plugin("dwt")
    changed = engine.PluginInfo(
        key=info.key, path=info.path, config={**info.config, "version": "9.9.9"}, plugin_class=info.plugin_class
    )

    with pytest.raises(ValueError, match="9.9.9"):
        surrogate_extractors.surrogate_for(changed, PAYLOAD_LENGTH)


def test_margins_reject_luminance_of_wrong_shape() -> None:
    surrogate = surrogate_extractors.surrogate_for(engine.get_plugin("dwt_svd"), PAYLOAD_LENGTH)
    key = surrogate_extractors.stack_key_material([surrogate.key_material(42)])

    with pytest.raises(ValueError, match="512"):
        surrogate.margins(torch.zeros(1, 256, 256), key)


def _bows2_or_skip() -> None:
    if not BOWS2_COVER_DIR.is_dir():
        pytest.skip(f"Brak zbioru źródłowego podziału danych: {BOWS2_COVER_DIR}.")


def _random_generator(seed: int = 0) -> Any:
    torch.manual_seed(seed)
    generator = dl_attacks.AdversarialGenerator()
    torch.nn.init.normal_(generator.output.weight, std=50.0)
    return generator.eval()


@pytest.mark.parametrize("attack", ["gaussian_noise", "jpeg", "identity"])
def test_ssim_per_image_matches_core_metrics_ssim(attack: str) -> None:
    watermarked = image_mgr.load_image(PROJECT_ROOT / "src" / "example.png")
    attacked = {
        "gaussian_noise": lambda: attack_mgr.apply_attack(watermarked, "gaussian_noise", {"sigma": 2.0}),
        "jpeg": lambda: attack_mgr.apply_attack(watermarked, "jpeg", {"quality": 50}),
        "identity": lambda: watermarked.copy(),
    }[attack]()
    as_batch = lambda image: torch.as_tensor(image, dtype=torch.float32).permute(2, 0, 1)[None]  # noqa: E731

    actual = adversarial_env.ssim_per_image(as_batch(watermarked), as_batch(attacked))

    assert abs(actual.item() - metrics.ssim(watermarked, attacked)) <= 1e-3


def test_soft_normalized_correlation_is_pearson_correlation() -> None:
    rng = np.random.default_rng(5)
    bits = rng.integers(0, 2, (3, 1024), dtype=np.uint8)
    margins = rng.normal(0.0, 1.0, (3, 1024)) + 0.7 * bits

    actual = adversarial_env.soft_normalized_correlation(torch.as_tensor(margins), torch.as_tensor(bits))

    expected = [np.corrcoef(bits[row], margins[row])[0, 1] for row in range(3)]
    np.testing.assert_allclose(actual.numpy(), expected, rtol=1e-9)


def test_generator_starts_as_identity_attack() -> None:
    generator = dl_attacks.AdversarialGenerator().eval()
    luminance = torch.as_tensor(_random_image((2, 512, 512)), dtype=torch.float32)

    with torch.no_grad():
        delta = generator(luminance, torch.tensor([4.0, 8.0]))

    assert torch.count_nonzero(delta) == 0


def test_generator_initialization_keeps_activation_scale_before_output_layer() -> None:
    torch.manual_seed(0)
    generator = dl_attacks.AdversarialGenerator().eval()
    captured: list[Any] = []
    generator.output.register_forward_hook(lambda module, inputs, output: captured.append(inputs[0]))
    luminance = torch.as_tensor(image_mgr.split_luminance(image_mgr.load_image(PROJECT_ROOT / "src" / "example.png"))[0])

    with torch.no_grad():
        generator(luminance[None].float(), torch.tensor([4.0]))

    assert captured[0].pow(2).mean().sqrt().item() >= 0.1


@pytest.mark.parametrize("epsilon", [0.0, 0.5, 2.0, 4.0, 6.5, 8.0])
def test_generator_perturbation_stays_within_epsilon(epsilon: float) -> None:
    generator = _random_generator()
    images = np.stack([_random_image((512, 512, 3), seed=1), image_mgr.load_image(PROJECT_ROOT / "src" / "example.png")])

    with torch.no_grad():
        delta = generator(torch.as_tensor(images[:, :, :, 0], dtype=torch.float32), torch.full((2,), epsilon))
    attacked = adversarial_env.attack_images(generator, images, epsilon, torch.device("cpu"))

    assert delta.abs().max().item() <= epsilon
    assert delta.abs().max().item() >= 0.9 * epsilon
    assert np.abs(attacked.astype(np.int16) - images.astype(np.int16)).max() <= math.ceil(epsilon)


def test_attack_images_with_zero_epsilon_returns_input() -> None:
    images = _random_image((1, 512, 512, 3), seed=2)

    attacked = adversarial_env.attack_images(_random_generator(), images, 0.0, torch.device("cpu"))

    np.testing.assert_array_equal(attacked, images)


def test_attack_images_is_deterministic_on_cpu() -> None:
    images = _random_image((2, 512, 512, 3), seed=4)
    generator = _random_generator(seed=3)

    first = adversarial_env.attack_images(generator, images, 4.0, torch.device("cpu"))
    second = adversarial_env.attack_images(generator, images, 4.0, torch.device("cpu"))

    np.testing.assert_array_equal(first, second)


def test_draw_training_key_skips_benchmark_key() -> None:
    class FixedRng:
        def __init__(self, value: int) -> None:
            self.value = value

        def integers(self, low: int, high: int) -> int:
            assert (low, high) == (adversarial_env.KEY_LOW, adversarial_env.KEY_HIGH)
            return self.value

    shifted = [adversarial_env.draw_training_key(FixedRng(value)) for value in (0, 41, 42, 2**31 - 2)]
    keys = {adversarial_env.draw_training_key(np.random.default_rng(seed)) for seed in range(2000)}

    assert shifted == [0, 41, 43, 2**31 - 1]
    assert adversarial_env.BENCHMARK_KEY not in keys
    assert min(keys) >= adversarial_env.KEY_LOW and max(keys) <= adversarial_env.KEY_HIGH


@pytest.mark.parametrize("mode", adversarial_env.EPSILON_MODES)
def test_draw_epsilons_follow_training_range(mode: str) -> None:
    epsilons = adversarial_env.draw_epsilons(np.random.default_rng(0), 4000, mode)

    assert epsilons.min() > 0.0 and epsilons.max() <= dl_attacks.EPSILON_MAX
    if mode == adversarial_env.EPSILON_DISCRETE:
        assert set(epsilons.tolist()) == set(adversarial_env.EPSILON_GRID)


def test_balanced_batch_sampler_balances_domains_and_plugins_deterministically() -> None:
    sampler = adversarial_env.BalancedBatchSampler([10, 6], plugin_count=4, batch_size=4, epsilon_mode="discrete", seed=7)
    sampler.set_epoch(3)

    batches = list(sampler)
    repeated = list(sampler)
    sampler.set_epoch(4)

    files = [sample.file_index for batch in batches for sample in batch]
    assert batches == repeated
    assert list(sampler) != batches
    assert len(batches) == len(sampler) == 3
    assert sum(index < 10 for index in files) == sum(index >= 10 for index in files) == 6
    assert len(set(files)) == len(files)
    assert all(sorted(sample.plugin_index for sample in batch) == [0, 1, 2, 3] for batch in batches)


def test_balanced_batch_sampler_resumes_mid_epoch_with_identical_batches() -> None:
    sampler = adversarial_env.BalancedBatchSampler([10, 6], plugin_count=4, batch_size=4, epsilon_mode="discrete", seed=7)
    sampler.set_epoch(3)
    full_epoch = list(sampler)

    sampler.set_epoch(3, start_batch=2)

    assert list(sampler) == full_epoch[2:]
    assert len(sampler) == len(full_epoch)


def test_stop_request_reacts_to_interrupt_and_stop_file(tmp_path: Path) -> None:
    stop_file = tmp_path / "dl_adv.stop"
    stop_file.touch()
    handler_before = signal.getsignal(signal.SIGINT)

    with adversarial_env.StopRequest(stop_file) as stop:
        stale_file_removed = not stop.requested
        stop_file.touch()
        file_requested = stop.requested
        stop_file.unlink()
        signal.raise_signal(signal.SIGINT)
        interrupt_requested = stop.interrupted and stop.requested
        with pytest.raises(KeyboardInterrupt):
            signal.raise_signal(signal.SIGINT)
        stop_file.touch()

    assert stale_file_removed and file_requested and interrupt_requested
    assert not stop_file.exists()
    assert signal.getsignal(signal.SIGINT) is handler_before


def test_stopped_run_resumes_mid_epoch_like_uninterrupted_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _bows2_or_skip()
    for key in adversarial_env.evaluation_plugin_keys():
        _oracle_info(key)
    settings = {"max_images": 8, "val_count": 1, "save_every": 1000}
    reference_output = tmp_path / "reference" / "dl_adv.pt"
    output = tmp_path / "stopped" / "dl_adv.pt"
    output.parent.mkdir()
    reference = adversarial_env.run(_smoke_config(reference_output, epochs=1, resume=False, **settings))
    original_step = adversarial_env.train_step

    def step_then_request_stop(trainer: Any, batch: Any) -> dict[str, float]:
        values = original_step(trainer, batch)
        adversarial_env.training_stop_path(output).touch()
        return values

    monkeypatch.setattr(adversarial_env, "train_step", step_then_request_stop)
    with pytest.raises(adversarial_env.TrainingStopped, match="kroku 1/2 epoki 1"):
        adversarial_env.run(_smoke_config(output, epochs=1, resume=False, **settings))
    monkeypatch.undo()
    state = torch.load(adversarial_env.training_state_path(output), weights_only=True)
    stopped_files = (output.exists(), adversarial_env.training_stop_path(output).exists())
    resumed = adversarial_env.run(_smoke_config(output, epochs=1, resume=True, **settings))

    assert (state["epoch"], state["step"]) == (0, 1) and stopped_files == (False, False)
    reference_weights = torch.load(reference_output, weights_only=True)["state_dict"]
    resumed_weights = torch.load(output, weights_only=True)["state_dict"]
    assert all(torch.equal(reference_weights[name], resumed_weights[name]) for name in reference_weights)
    assert resumed[0]["train"] == reference[0]["train"]
    pd.testing.assert_frame_equal(
        pd.DataFrame(resumed[0]["validation"]), pd.DataFrame(reference[0]["validation"]), check_exact=True
    )


@pytest.mark.parametrize("baseline", adversarial_env.NOISE_BASELINES, ids=lambda baseline: baseline.prefix)
def test_matched_noise_hits_target_attack_psnr(baseline: Any) -> None:
    watermarked = image_mgr.load_image(PROJECT_ROOT / "src" / "example.png")

    for target in (32.0, 38.5, 45.0):
        noisy, sigma = adversarial_env.matched_noise(watermarked, target, baseline.add_noise)

        assert abs(metrics.psnr(watermarked, noisy) - target) <= adversarial_env.NOISE_PSNR_TOLERANCE_DB
        np.testing.assert_array_equal(noisy, baseline.add_noise(watermarked, sigma))
    unchanged, zero_sigma = adversarial_env.matched_noise(watermarked, float("inf"), baseline.add_noise)
    np.testing.assert_array_equal(unchanged, watermarked)
    assert zero_sigma == 0.0


def test_rgb_reference_noise_is_gaussian_noise_attack_with_benchmark_seed() -> None:
    watermarked = image_mgr.load_image(PROJECT_ROOT / "src" / "example.png")

    np.testing.assert_array_equal(
        adversarial_env.rgb_reference_noise(watermarked, 3.7),
        attack_mgr.apply_attack(watermarked, "gaussian_noise", {"sigma": 3.7}),
    )


def test_matched_luminance_noise_is_achromatic_without_clipping() -> None:
    gray = np.full((512, 512, 3), 128, dtype=np.uint8)

    noisy, sigma = adversarial_env.matched_noise(gray, 38.0, adversarial_env.luminance_reference_noise)

    difference = noisy.astype(np.int16) - gray
    assert sigma > 0.0 and np.abs(difference).max() < 127
    np.testing.assert_array_equal(difference[:, :, 0], difference[:, :, 1])
    np.testing.assert_array_equal(difference[:, :, 0], difference[:, :, 2])
    np.testing.assert_array_equal(image_mgr.split_luminance(noisy)[1], image_mgr.split_luminance(gray)[1])


def test_independent_rgb_noise_carries_bt601_fraction_of_achromatic_luminance_energy() -> None:
    gray = np.full((512, 512, 3), 128, dtype=np.uint8)
    weights = np.asarray(image_mgr.BT601_LUMA_WEIGHTS)

    def luminance_mse(noisy: np.ndarray) -> float:
        return float(np.mean(((noisy.astype(np.float64) - gray) @ weights) ** 2))

    ratio = luminance_mse(adversarial_env.rgb_reference_noise(gray, 6.0)) / luminance_mse(
        adversarial_env.luminance_reference_noise(gray, 6.0)
    )

    assert float(np.sum(weights**2)) == pytest.approx(0.447, abs=5e-4)
    assert ratio == pytest.approx(float(np.sum(weights**2)), abs=0.01)


def test_evaluate_attacked_reports_both_noise_baselines_and_keeps_rgb_columns() -> None:
    cover_path = PROJECT_ROOT / "src" / "example.png"
    watermarked = adversarial_env.embed_validation_image(("dwt", cover_path))
    attacked = adversarial_env.luminance_reference_noise(watermarked, 3.0)
    task = adversarial_env.EvaluationTask("dwt", 0, cover_path, 4.0, watermarked, attacked)

    record = adversarial_env.evaluate_attacked(task)

    assert list(record) == [
        "plugin", "image", "epsilon", "ber", "ncc", "attack_psnr", "attack_ssim",
        "noise_sigma", "noise_psnr", "noise_ber", "noise_ncc", "ber_advantage",
        "luma_noise_sigma", "luma_noise_psnr", "luma_noise_ber", "luma_noise_ncc", "luma_ber_advantage",
    ]
    for baseline in adversarial_env.NOISE_BASELINES:
        assert abs(record[f"{baseline.prefix}_psnr"] - record["attack_psnr"]) <= adversarial_env.NOISE_PSNR_TOLERANCE_DB
        assert record[baseline.advantage] == record["ber"] - record[f"{baseline.prefix}_ber"]
    assert record["luma_noise_sigma"] == pytest.approx(3.0, rel=0.02)


def _evaluation_records() -> pd.DataFrame:
    """Dwie wtyczki × 4 obrazy: ΔBER = 0,30 dla każdego obrazu, ΔBER_Y = 0,10 − 0,01·obraz."""
    return pd.DataFrame.from_records(
        {
            "plugin": plugin, "image": image, "epsilon": 4.0, "ber": 0.40 + 0.01 * image, "ncc": 0.1,
            "attack_psnr": 40.0, "attack_ssim": 0.98, "noise_ber": 0.10 + 0.01 * image, "ber_advantage": 0.30,
            "luma_noise_ber": 0.30 + 0.02 * image, "luma_ber_advantage": 0.10 - 0.01 * image,
        }
        for plugin in ("dwt", NON_ORACLE_PLUGIN_KEY)
        for image in range(4)
    )


def test_summarize_validation_reports_luminance_advantage_with_confidence_interval() -> None:
    summary = adversarial_env.summarize_validation(_evaluation_records())

    half_width = stats.t.ppf(0.975, 3) * np.std([0.10, 0.09, 0.08, 0.07], ddof=1) / 2.0
    assert [row["plugin"] for row in summary] == ["dwt", NON_ORACLE_PLUGIN_KEY]
    row = summary[0]
    assert row["luma_noise_ber"] == pytest.approx(0.33)
    assert row["luma_ber_advantage"] == pytest.approx(0.085)
    assert row["luma_ber_advantage_ci_low"] == pytest.approx(0.085 - half_width)
    assert row["luma_ber_advantage_ci_high"] == pytest.approx(0.085 + half_width)
    assert row["noise_ber"] == pytest.approx(0.115) and row["n"] == 4.0
    assert [row[name] for name in ("ber_advantage", "ber_advantage_ci_low", "ber_advantage_ci_high")] == pytest.approx([0.30] * 3)
    printed = adversarial_env.format_validation(summary)
    assert "szum RGB 0.1150 ΔBER=+0.3000" in printed and "szum Y 0.3300 ΔBER_Y=+0.0850" in printed
    assert "wyrocznia ε=4: ΔBER=+0.3000  ΔBER_Y=+0.0850  SSIM=0.9800" in printed


def test_format_validation_prints_history_saved_before_luminance_baseline() -> None:
    for key in ORACLE_PLUGIN_KEYS:
        _oracle_info(key)
    legacy = _validation_summary(0.05, 0.97)

    printed = adversarial_env.format_validation(legacy)

    assert "wyrocznia ε=4: ΔBER=+0.0500  SSIM=0.9700" in printed
    assert "szum RGB 0.0500 ΔBER=+0.0500" in printed and "ΔBER_Y" not in printed
    assert adversarial_env.selection_score(legacy) == pytest.approx(0.05)


def test_saturation_penalty_is_zero_inside_threshold_and_quadratic_outside() -> None:
    threshold = adversarial_env.SATURATION_THRESHOLD
    inside = torch.tensor([[-threshold, 0.0, threshold]], dtype=torch.float64)
    outside = torch.tensor([[threshold + 2.0, -(threshold + 1.0), 0.0, 0.0]], dtype=torch.float64)

    assert adversarial_env.saturation_penalty(inside).item() == 0.0
    assert adversarial_env.saturation_penalty(outside).item() == pytest.approx((4.0 + 1.0) / 4)


def test_attack_rgb_with_logits_returns_pre_tanh_output_of_the_same_attack() -> None:
    torch.manual_seed(0)
    generator = dl_attacks.AdversarialGenerator()
    with torch.no_grad():
        generator.output.weight.normal_(std=0.1)
    images = torch.from_numpy(_random_image((2, 3, 64, 64))).double().float()
    epsilon = torch.tensor([2.0, 8.0])

    with torch.no_grad():
        attacked, logits = adversarial_env.attack_rgb_with_logits(generator, images, epsilon)
        expected = adversarial_env.attack_rgb(generator, images, epsilon)
        delta = generator(surrogate_extractors.rgb_to_luminance_ste(images), epsilon)

    assert torch.equal(attacked, expected)
    assert logits.shape == (2, 64, 64)
    torch.testing.assert_close(delta, epsilon[:, None, None] * torch.tanh(logits))
    assert not generator.output._forward_hooks


@pytest.mark.parametrize("baseline", adversarial_env.NOISE_BASELINES, ids=lambda baseline: baseline.prefix)
def test_matched_noise_clamps_targets_outside_sigma_range(baseline: Any) -> None:
    watermarked = image_mgr.load_image(PROJECT_ROOT / "src" / "example.png")

    _, sigma_for_low_psnr = adversarial_env.matched_noise(watermarked, 3.0, baseline.add_noise)
    _, sigma_for_high_psnr = adversarial_env.matched_noise(watermarked, 90.0, baseline.add_noise)

    assert math.isclose(sigma_for_low_psnr, adversarial_env.NOISE_SIGMA_MAX)
    assert math.isclose(sigma_for_high_psnr, adversarial_env.NOISE_SIGMA_MIN)


@pytest.mark.skipif(not torch.cuda.is_available(), reason="Autocast treningu działa wyłącznie na CUDA.")
def test_training_autocast_keeps_large_generator_activations_finite() -> None:
    torch.manual_seed(0)
    config = _smoke_config(Path("unused.pt"), epochs=1, resume=False, device=torch.device("cuda"))
    trainer = adversarial_env.build_trainer(config, surrogates=())
    with torch.no_grad():
        for module in trainer.generator.modules():
            if isinstance(module, (torch.nn.Conv2d, torch.nn.ConvTranspose2d)):
                module.weight.mul_(4.0)
        trainer.generator.output.weight.fill_(1e-3)
    images = torch.from_numpy(_random_image((2, 3, 512, 512))).float().cuda()
    epsilon = torch.full((2,), 4.0, device="cuda")
    largest: list[float] = []
    hook = trainer.generator.decoders[-1].register_forward_hook(
        lambda module, inputs, output: largest.append(float(output.detach().abs().amax().float()))
    )

    with torch.no_grad():
        with trainer.autocast():
            attacked = adversarial_env.attack_rgb(trainer.generator, images, epsilon)
        with torch.autocast(device_type="cuda", dtype=torch.float16):
            attacked_float16 = adversarial_env.attack_rgb(trainer.generator, images, epsilon)
    hook.remove()

    assert largest[0] > torch.finfo(torch.float16).max
    assert torch.isfinite(attacked).all()
    assert not torch.isfinite(attacked_float16).all()


@pytest.mark.skipif(not torch.cuda.is_available(), reason="GradScaler jest aktywny wyłącznie na CUDA.")
def test_collapsing_gradient_scale_stops_training() -> None:
    stable = torch.amp.GradScaler("cuda", init_scale=adversarial_env.MIN_GRADIENT_SCALE)
    collapsed = torch.amp.GradScaler("cuda", init_scale=adversarial_env.MIN_GRADIENT_SCALE / 2)

    adversarial_env.require_stable_gradient_scale(stable, "w teście")
    adversarial_env.require_stable_gradient_scale(torch.amp.GradScaler("cuda", init_scale=0.0, enabled=False), "")
    with pytest.raises(FloatingPointError, match="w teście"):
        adversarial_env.require_stable_gradient_scale(collapsed, "w teście")


def test_require_disjoint_rejects_protected_path_and_copy(tmp_path: Path) -> None:
    protected = tmp_path / "test_set" / "1.png"
    image_mgr.save_png(_random_image((8, 8), seed=1), protected)
    copy = tmp_path / "train" / "copy.png"
    copy.parent.mkdir()
    shutil.copyfile(protected, copy)
    other = tmp_path / "train" / "other.png"
    image_mgr.save_png(_random_image((8, 8), seed=2), other)
    digests = adversarial_env.file_digests([protected, copy, other])

    adversarial_env.require_disjoint({other: digests[other]}, [protected])
    with pytest.raises(ValueError, match="copy.png"):
        adversarial_env.require_disjoint({copy: digests[copy]}, [protected])
    with pytest.raises(ValueError, match="1.png"):
        adversarial_env.require_disjoint({protected: digests[protected]}, [protected])


def test_split_source_positions_follow_d41() -> None:
    _bows2_or_skip()
    names = sorted(path.name for path in BOWS2_COVER_DIR.iterdir() if image_mgr.is_image_name(path.name))

    test_files, validation, training = adversarial_env.split_source_files()

    assert [path.name for path in test_files] == names[:100]
    assert [path.name for path in validation] == names[100:500]
    assert [path.name for path in training] == names[500:]


def test_build_split_rejects_copy_of_e3_test_image(tmp_path: Path) -> None:
    _bows2_or_skip()
    first_test_image = adversarial_env.split_source_files()[0][0]
    shutil.copyfile(first_test_image, tmp_path / "renamed.pgm")

    with pytest.raises(ValueError, match="renamed.pgm"):
        adversarial_env.build_split([tmp_path], max_images=None, val_count=2, seed=0)


def test_build_split_limits_images_and_keeps_split_source_positions() -> None:
    _bows2_or_skip()
    _, validation, training_pool = adversarial_env.split_source_files()

    split = adversarial_env.build_split([BOWS2_COVER_DIR], max_images=6, val_count=400, seed=0)

    assert len(split.training) == 6 and set(split.training) <= set(training_pool)
    assert list(split.validation) == validation[:6]
    assert set(split.digests) == {*split.training, *split.validation}


def test_output_inside_workspace_is_rejected() -> None:
    with pytest.raises(ValueError, match="workspace"):
        adversarial_env.require_output_outside_workspace(adversarial_env.WORKSPACE_DIR / "dl_adv.pt")


def _smoke_config(output: Path, epochs: int, resume: bool, **overrides: Any) -> Any:
    settings = {
        "data": (BOWS2_COVER_DIR,),
        "output": output,
        "epochs": epochs,
        "max_images": 4,
        "val_count": 400,
        "validation_epsilons": (4.0,),
        "batch_size": 4,
        "learning_rate": 2e-4,
        "loss_weights": adversarial_env.LossWeights(),
        "epsilon_mode": adversarial_env.EPSILON_DISCRETE,
        "seed": 0,
        "device": torch.device("cpu"),
        "workers": 0,
        "resume": resume,
    }
    return adversarial_env.TrainingConfig(**{**settings, **overrides})


def test_smoke_run_saves_checkpoint_metadata_and_resumes(tmp_path: Path) -> None:
    _bows2_or_skip()
    for key in adversarial_env.evaluation_plugin_keys():
        _oracle_info(key)
    output = tmp_path / "dl_adv.pt"

    first = adversarial_env.run(_smoke_config(output, epochs=1, resume=False))
    first_weights = torch.load(output, weights_only=True)["state_dict"]
    resumed = adversarial_env.run(_smoke_config(output, epochs=2, resume=True))
    checkpoint = torch.load(output, weights_only=True)

    meta = checkpoint["meta"]
    assert len(first) == 1 and [entry["epoch"] for entry in resumed] == [1, 2]
    assert (meta["architecture"], meta["version"]) == (dl_attacks.GENERATOR_ARCHITECTURE, dl_attacks.GENERATOR_VERSION)
    assert meta["epsilon_train"] == {"mode": "discrete", "values": [2.0, 4.0, 6.0, 8.0]}
    assert [entry["key"] for entry in meta["oracle"]] == list(adversarial_env.ORACLE_PLUGIN_KEYS)
    assert all("seed" not in entry["params"] for entry in meta["oracle"])
    assert meta["keys"] == {"low": 0, "high": 2**31 - 1, "excluded": 42}
    assert meta["loss_weights"] == {"ssim": 3.0, "ber": 4.0, "ncc": 1.0, "saturation": 1.0}
    assert meta["saturation_threshold"] == adversarial_env.SATURATION_THRESHOLD
    assert meta["epochs"] == 2
    split_source = BOWS2_COVER_DIR.relative_to(PROJECT_ROOT).as_posix()
    assert list(meta["train_files"]) == list(meta["validation_files"]) == [split_source]
    training_listing = meta["train_files"][split_source]
    assert len(training_listing["names"]) == 4 and tuple(training_listing["sha256"].shape) == (4, 32)
    expected_digest = dl_attacks.file_sha256(BOWS2_COVER_DIR / training_listing["names"][0])
    assert bytes(training_listing["sha256"][0].tolist()).hex() == expected_digest
    assert len(meta["validation_files"][split_source]["names"]) == 4
    validation = meta["history"][-1]["validation"]
    assert {row["plugin"] for row in validation} == set(adversarial_env.evaluation_plugin_keys())
    assert {
        "ber", "ncc", "attack_psnr", "attack_ssim", "noise_ber", "ber_advantage", "luma_noise_ber", "luma_ber_advantage",
        "luma_ber_advantage_ci_low", "luma_ber_advantage_ci_high",
    } <= set(validation[0])
    assert {"1-SSIM", "sat", "|G|>3", "BER~[DWT]", "|NCC~|[DCT-STDM]"} <= set(meta["history"][-1]["train"])
    assert any(not torch.equal(first_weights[name], checkpoint["state_dict"][name]) for name in first_weights)
    with pytest.raises(ValueError, match="innego przebiegu"):
        adversarial_env.run(_smoke_config(output, epochs=3, resume=True, learning_rate=1e-3))


def _validation_summary(ber_advantage: float, attack_ssim: float, epsilon: float = 4.0) -> list[dict[str, Any]]:
    oracle_rows = [
        {
            "plugin": key, "epsilon": epsilon, "ber": 0.1, "ncc": 0.8, "attack_psnr": 38.0, "attack_ssim": attack_ssim,
            "noise_ber": 0.1 - ber_advantage, "ber_advantage": ber_advantage, "ber_advantage_ci_low": ber_advantage,
            "ber_advantage_ci_high": ber_advantage, "n": 4.0,
        }
        for key in ORACLE_PLUGIN_KEYS
    ]
    transfer_row = {**oracle_rows[0], "plugin": NON_ORACLE_PLUGIN_KEY, "ber_advantage": 0.9, "attack_ssim": 1.0}
    return [*oracle_rows, transfer_row]


def test_best_epoch_follows_d41_selection_criterion() -> None:
    history = [
        {"epoch": 1, "validation": _validation_summary(0.05, 0.97)},
        {"epoch": 2, "validation": _validation_summary(0.09, 0.94)},
        {"epoch": 3, "validation": _validation_summary(0.07, 0.96)},
        {"epoch": 4, "validation": _validation_summary(0.07, 0.99)},
        {"epoch": 5, "validation": _validation_summary(0.20, 0.99, epsilon=2.0)},
    ]

    assert adversarial_env.selection_score(history[1]["validation"]) is None
    assert adversarial_env.selection_score(history[4]["validation"]) is None
    assert adversarial_env.best_epoch(history) == 3
    assert adversarial_env.best_epoch(history[1:2]) is None


def test_run_saves_best_epoch_and_fresh_run_drops_stale_best(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _bows2_or_skip()
    for key in adversarial_env.evaluation_plugin_keys():
        _oracle_info(key)
    output = tmp_path / "dl_adv.pt"
    best_path = adversarial_env.best_checkpoint_path(output)
    scores = iter([(0.08, 0.97), (0.03, 0.97), (0.08, 0.90), (0.09, 0.90)])
    monkeypatch.setattr(adversarial_env, "summarize_validation", lambda records: _validation_summary(*next(scores)))

    adversarial_env.run(_smoke_config(output, epochs=2, resume=False, val_count=1))
    best = torch.load(best_path, weights_only=True)
    last = torch.load(output, weights_only=True)
    adversarial_env.run(_smoke_config(output, epochs=2, resume=False, val_count=1))

    assert best_path.name == "dl_adv_best.pt"
    assert (best["meta"]["epochs"], last["meta"]["epochs"]) == (1, 2)
    assert [entry["epoch"] for entry in best["meta"]["history"]] == [1]
    assert any(not torch.equal(best["state_dict"][name], last["state_dict"][name]) for name in last["state_dict"])
    assert not best_path.exists()


def _evaluation_config(checkpoint: Path, records: Path) -> Any:
    return adversarial_env.EvaluationConfig(
        checkpoint=checkpoint,
        records=records,
        val_count=2,
        validation_epsilons=(2.0, 8.0),
        device=torch.device("cpu"),
        workers=0,
    )


def test_evaluate_checkpoint_stops_without_records_and_repeats_identically(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _bows2_or_skip()
    for key in adversarial_env.evaluation_plugin_keys():
        _oracle_info(key)
    checkpoint = tmp_path / "dl_adv.pt"
    adversarial_env.run(_smoke_config(checkpoint, epochs=1, resume=False))
    stopped, first_config, second_config = (
        _evaluation_config(checkpoint, tmp_path / name) for name in ("stopped.csv", "first.csv", "second.csv")
    )
    original_embed = adversarial_env.embed_validation_set

    def embed_then_request_stop(files: Any, executor: Any) -> Any:
        adversarial_env.training_stop_path(stopped.records).touch()
        return original_embed(files, executor)

    monkeypatch.setattr(adversarial_env, "embed_validation_set", embed_then_request_stop)
    with pytest.raises(adversarial_env.TrainingStopped, match="walidacji"):
        adversarial_env.evaluate_checkpoint(stopped)
    monkeypatch.undo()
    first = adversarial_env.evaluate_checkpoint(first_config)
    second = adversarial_env.evaluate_checkpoint(second_config)

    assert not stopped.records.exists() and not adversarial_env.training_stop_path(stopped.records).exists()
    assert first_config.records.read_bytes() == second_config.records.read_bytes()
    assert first.equals(second)
    assert len(first) == 2 * 2 * len(adversarial_env.evaluation_plugin_keys())
    assert set(first["epsilon"]) == {2.0, 8.0} and set(first["image"]) == {0, 1}


def test_load_generator_rejects_foreign_architecture_and_missing_file(tmp_path: Path) -> None:
    checkpoint = tmp_path / "foreign.pt"
    meta = {**dl_attacks.generator_signature(), "version": "0.0.0"}
    torch.save({"state_dict": dl_attacks.AdversarialGenerator().state_dict(), "meta": meta}, checkpoint)

    with pytest.raises(ValueError, match="nie pasuje"):
        adversarial_env.load_generator(checkpoint, torch.device("cpu"))
    with pytest.raises(FileNotFoundError):
        adversarial_env.load_generator(tmp_path / "missing.pt", torch.device("cpu"))


def test_evaluation_files_reject_training_image_of_checkpoint() -> None:
    _bows2_or_skip()
    _, validation, training_pool = adversarial_env.split_source_files()
    digests = adversarial_env.file_digests([*validation[:2], training_pool[0]])
    clean = {"train_files": adversarial_env.file_listing([training_pool[0]], digests)}
    leaked = {"train_files": adversarial_env.file_listing([validation[1]], digests)}

    assert adversarial_env.evaluation_files(2, clean) == validation[:2]
    with pytest.raises(ValueError, match=re.escape(validation[1].name)):
        adversarial_env.evaluation_files(2, leaked)


def test_parse_args_selects_evaluation_and_rejects_mixed_modes() -> None:
    config = adversarial_env.parse_args(
        ["--evaluate", "dl_adv.pt", "--records", "dl_adv.csv", "--val-epsilons", "2", "4", "--device", "cpu"]
    )

    assert isinstance(config, adversarial_env.EvaluationConfig)
    assert (config.checkpoint, config.records, config.validation_epsilons) == (
        Path("dl_adv.pt"), Path("dl_adv.csv"), (2.0, 4.0)
    )
    assert config.val_count == adversarial_env.DEFAULT_VAL_COUNT
    for argv in (
        [],
        ["--evaluate", "dl_adv.pt"],
        ["--evaluate", "dl_adv.pt", "--records", "dl_adv.csv", "--data", "folder"],
        ["--evaluate", "dl_adv.pt", "--records", "dl_adv.csv", "--resume"],
        ["--data", "folder", "--records", "dl_adv.csv"],
    ):
        with pytest.raises(SystemExit):
            adversarial_env.parse_args([*argv, "--device", "cpu"])
