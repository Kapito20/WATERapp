"""Testy ataku adwersarialnego (Dodatek D4): różniczkowalne odpowiedniki ekstraktorów wtyczek wyroczni (D4.2).

Moduł jest pomijany bez ``torch``. Test zgodności bitów wymaga zbioru ``workspace/datasets/BOWS2/cover/``
(poza Gitem), a wtyczka DCT-STDM – pliku ``workspace/plugins/dct_stdm_plugin.py``; bez nich odpowiednie
testy są pomijane z komunikatem.
"""

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import pywt
from scipy.fft import dctn

from core import attack_mgr, engine, image_mgr

torch = pytest.importorskip("torch")
surrogate_extractors = pytest.importorskip("training.surrogate_extractors")

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BOWS2_COVER_DIR = PROJECT_ROOT / "workspace" / "datasets" / "BOWS2" / "cover"
VALIDATION_POSITIONS = range(100, 500, 20)
"""Co 20. obraz walidacji D4.1 (pozycje 100–499 listy ``sorted()`` nazw BOWS2) – 20 obrazów."""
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
    """Kanał Y i chrominancja 20 obrazów walidacyjnych po regule 512x512 (jak ``engine.embed``)."""
    if not BOWS2_COVER_DIR.is_dir():
        pytest.skip(f"Brak zbioru walidacyjnego D4: {BOWS2_COVER_DIR}.")
    names = sorted(path.name for path in BOWS2_COVER_DIR.iterdir() if image_mgr.is_image_name(path.name))
    if len(names) <= VALIDATION_POSITIONS[-1]:
        pytest.skip(f"Zbiór {BOWS2_COVER_DIR} ma {len(names)} obrazów, potrzeba co najmniej {VALIDATION_POSITIONS[-1] + 1}.")
    return [image_mgr.split_luminance(image_mgr.load_image(BOWS2_COVER_DIR / names[position])) for position in VALIDATION_POSITIONS]


def _attacked_luminance(
    plugin: Any, cover: tuple[np.ndarray, np.ndarray], bits: np.ndarray, condition: tuple[str, dict[str, Any]] | None
) -> np.ndarray:
    """Potok silnika: osadzanie w Y, scalenie z chrominancją, atak na RGB i ponowny pomost RGB → Y."""
    luminance, chroma = cover
    watermarked = image_mgr.merge_luminance(plugin.embed(luminance, bits), chroma)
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
    cover = image_mgr.split_luminance(image_mgr.load_image(PROJECT_ROOT / "src" / "example.png"))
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
