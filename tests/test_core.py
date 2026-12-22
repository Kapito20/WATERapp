"""Testy rdzenia: reguła 512x512, YCbCr, ładunek, ataki, silnik potoku, sloty sesji i pliki własne."""

import ast
import ctypes
import functools
import hashlib
import inspect
import io
import json
import math
import os
import stat
import subprocess
import sys
import threading
import warnings
import zipfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType
from typing import Any, NoReturn

import cv2
import numpy as np
import pandas as pd
import pytest
from rich.console import Console
from typer.testing import CliRunner

from cli import cli_app
from core import attack_mgr, engine, image_mgr, metrics, payload_mgr, report_mgr, storage_mgr
import test as contract_test
import test_plugin
from plugins.base_plugin import BasePlugin
from plugins.deep_learning import hidden_plugin

PROJECT_ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_IMAGE = PROJECT_ROOT / "src" / "example.png"
EXAMPLE_LOGO = PROJECT_ROOT / "src" / "logo.png"
HIDDEN_DEFAULT_CHECKPOINT = hidden_plugin.CHECKPOINTS_DIR / hidden_plugin.META_CHECKPOINT
requires_hidden_weights = pytest.mark.skipif(
    not HIDDEN_DEFAULT_CHECKPOINT.is_file(), reason=f"Brak wag HiDDeN: {HIDDEN_DEFAULT_CHECKPOINT}"
)


def _random_image(shape: tuple[int, ...], seed: int = 0) -> np.ndarray:
    return np.random.default_rng(seed).integers(0, 256, shape, dtype=np.uint8)


def _session_files(session: Path) -> dict[str, bytes]:
    """Zawartość katalogu sesji: ścieżka względna → bajty pliku (bez ``.gitkeep``)."""
    return {
        path.relative_to(session).as_posix(): path.read_bytes()
        for path in sorted(session.rglob("*"))
        if path.is_file() and path.name != storage_mgr.PLACEHOLDER_NAME
    }


def _with_default_workspace(function: Callable[..., Any], workspace: Path) -> Callable[..., Any]:
    """``function`` z domyślnym ``workspace`` testu; wywołania z jawnym katalogiem działają bez zmian."""
    signature = inspect.signature(function)

    @functools.wraps(function)
    def call(*args: Any, **kwargs: Any) -> Any:
        bound = signature.bind(*args, **kwargs)
        bound.arguments.setdefault("workspace", workspace)
        return function(*bound.args, **bound.kwargs)

    return call


@pytest.fixture
def cli_workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Pusty ``workspace/`` testu, na którym działa CLI: każda funkcja silnika i sesji ma go jako domyślny."""
    workspace = tmp_path / "workspace"
    for module in (engine, storage_mgr):
        for name, function in inspect.getmembers(module, inspect.isfunction):
            if function.__module__ == module.__name__ and "workspace" in inspect.signature(function).parameters:
                monkeypatch.setattr(module, name, _with_default_workspace(function, workspace))
    monkeypatch.setattr(cli_app, "console", Console(width=400))
    assert storage_mgr.current_dir() == workspace / storage_mgr.CURRENT_DIR_NAME
    return workspace


def _manifest_plugin_keys(session: Path) -> list[str]:
    return [Path(plugin["path"]).name for plugin in storage_mgr.read_manifest(session)["plugins"]]


@pytest.fixture(scope="module")
def example_cover() -> np.ndarray:
    """Nośnik RGB 512x512 wczytany z ``src/example.png``."""
    return image_mgr.load_image(EXAMPLE_IMAGE)


@pytest.mark.parametrize(
    "input_shape",
    [(300, 700), (512, 512), (1000, 800, 3), (512, 512, 3)],
    ids=["gray-300x700", "gray-512", "rgb-1000x800", "rgb-512"],
)
def test_to_cover_forces_512_rgb(input_shape: tuple[int, ...]) -> None:
    image = np.random.default_rng(0).integers(0, 256, input_shape, dtype=np.uint8)

    cover = image_mgr.to_cover(image)

    assert cover.shape == image_mgr.COVER_SHAPE_RGB
    assert cover.dtype == np.uint8


def test_to_cover_crops_larger_image_without_scaling() -> None:
    image = _random_image((800, 1000, 3))

    cover = image_mgr.to_cover(image)

    assert image_mgr.cover_operation(image.shape).kind == image_mgr.OPERATION_CROP
    np.testing.assert_array_equal(cover, image[144:656, 244:756])


def test_to_cover_upscales_smaller_image_so_shorter_side_is_512() -> None:
    image = _random_image((128, 128, 3))

    cover = image_mgr.to_cover(image)
    operation = image_mgr.cover_operation(image.shape)

    assert operation.kind == image_mgr.OPERATION_UPSCALE
    assert operation.scale == 4.0
    np.testing.assert_array_equal(cover, cv2.resize(image, (512, 512), interpolation=cv2.INTER_LINEAR))


def test_to_cover_upscales_and_center_crops_non_square_image() -> None:
    gray = _random_image((300, 700))

    cover = image_mgr.to_cover(gray)
    operation = image_mgr.cover_operation(gray.shape)

    assert (operation.scaled_height, operation.scaled_width) == (512, 1195)
    assert (operation.top, operation.left) == (0, 341)
    upscaled = cv2.resize(cv2.cvtColor(gray, cv2.COLOR_GRAY2RGB), (1195, 512), interpolation=cv2.INTER_LINEAR)
    np.testing.assert_array_equal(cover, upscaled[:, 341:853])


def test_to_cover_keeps_512_image_unchanged() -> None:
    image = _random_image((512, 512, 3))

    cover = image_mgr.to_cover(image)

    assert image_mgr.cover_operation(image.shape).kind == image_mgr.OPERATION_UNCHANGED
    np.testing.assert_array_equal(cover, image)
    assert not np.shares_memory(cover, image)


def test_to_cover_region_at_least_512_crops_region_center_without_scaling() -> None:
    image = _random_image((900, 1200, 3))
    region = image_mgr.CropRegion(x=100, y=50, width=700, height=600)

    cover = image_mgr.to_cover(image, region)
    operation = image_mgr.cover_operation(image.shape, region)

    assert operation.kind == image_mgr.OPERATION_CROP
    assert (operation.top, operation.left) == (44, 94)
    np.testing.assert_array_equal(cover, image[50 + 44 : 50 + 44 + 512, 100 + 94 : 100 + 94 + 512])
    assert operation.describe() == (
        "1200x900 px: obszar 700x600 px (x=100, y=50), kadr środkowy 512x512 (x=94, y=44), bez skalowania"
    )


def test_to_cover_region_of_exactly_512_is_taken_without_further_crop() -> None:
    image = _random_image((900, 1200, 3))
    region = image_mgr.CropRegion(x=600, y=300, width=512, height=512)

    cover = image_mgr.to_cover(image, region)

    np.testing.assert_array_equal(cover, image[300:812, 600:1112])
    assert image_mgr.cover_operation(image.shape, region).describe() == (
        "1200x900 px: obszar 512x512 px (x=600, y=300), bez skalowania"
    )


def test_to_cover_region_smaller_than_512_is_upscaled_like_cropping_fragment() -> None:
    image = _random_image((900, 1200, 3))
    region = image_mgr.CropRegion(x=10, y=20, width=200, height=150)

    cover = image_mgr.to_cover(image, region)
    operation = image_mgr.cover_operation(image.shape, region)

    assert operation.kind == image_mgr.OPERATION_UPSCALE
    assert operation.scale == pytest.approx(512 / 150)
    np.testing.assert_array_equal(cover, image_mgr.to_cover(image[20:170, 10:210]))


def test_to_cover_without_region_is_unchanged_rule() -> None:
    image = _random_image((300, 700, 3))

    np.testing.assert_array_equal(image_mgr.to_cover(image, None), image_mgr.to_cover(image))
    assert image_mgr.cover_operation(image.shape, None) == image_mgr.cover_operation(image.shape)


@pytest.mark.parametrize(
    "region",
    [
        image_mgr.CropRegion(x=1100, y=0, width=200, height=200),
        image_mgr.CropRegion(x=0, y=800, width=200, height=200),
        image_mgr.CropRegion(x=-1, y=0, width=200, height=200),
        image_mgr.CropRegion(x=0, y=0, width=0, height=200),
    ],
    ids=["right-edge", "bottom-edge", "negative-x", "zero-width"],
)
def test_to_cover_rejects_region_outside_image(region: image_mgr.CropRegion) -> None:
    with pytest.raises(ValueError, match="Obszar"):
        image_mgr.to_cover(_random_image((900, 1200, 3)), region)


@pytest.mark.parametrize(
    ("shape", "expected"),
    [
        ((900, 1200, 3), image_mgr.CropRegion(344, 194, 512, 512)),
        ((512, 512, 3), image_mgr.CropRegion(0, 0, 512, 512)),
        ((420, 300, 3), image_mgr.CropRegion(0, 60, 300, 300)),
    ],
    ids=["larger", "equal", "smaller"],
)
def test_center_region_describes_default_crop_in_original_pixels(
    shape: tuple[int, ...], expected: image_mgr.CropRegion
) -> None:
    assert image_mgr.center_region(shape) == expected


def test_center_region_reproduces_default_cover_for_larger_image() -> None:
    image = _random_image((900, 1200, 3))

    np.testing.assert_array_equal(image_mgr.to_cover(image, image_mgr.center_region(image.shape)), image_mgr.to_cover(image))


def test_thumbnail_to_preview_gives_region_edges_on_preview() -> None:
    preview = image_mgr.thumbnail(_random_image((1024, 2048, 3)), max_side=1024)
    region = image_mgr.CropRegion(x=301, y=100, width=700, height=401)

    x_edges, y_edges = preview.to_preview(region)

    assert x_edges == [150.0, 500.0] and y_edges == [49.5, 250.0]
    assert preview.to_original(x_edges, y_edges) == ([300.5, 1000.5], [99.5, 500.5])


def test_thumbnail_maps_selection_back_to_original_pixels() -> None:
    image = _random_image((1024, 2048, 3))

    preview = image_mgr.thumbnail(image, max_side=1024)
    x_range, y_range = preview.to_original([-0.5, 1023.5], [-0.5, 511.5])

    assert preview.pixels.shape == (512, 1024, 3)
    assert attack_mgr.region_from_box(x_range, y_range, shape=(1024, 2048)) == {
        "x": 0,
        "y": 0,
        "width": 2048,
        "height": 1024,
    }
    small = _random_image((300, 400, 3))
    assert image_mgr.thumbnail(small, max_side=1024).pixels is small


def test_load_image_forces_512_rgb(example_cover: np.ndarray) -> None:
    assert example_cover.shape == image_mgr.COVER_SHAPE_RGB
    assert example_cover.dtype == np.uint8


def test_replace_luminance_with_unchanged_y_returns_cover(example_cover: np.ndarray) -> None:
    y_channel, _ = image_mgr.split_luminance(example_cover)

    restored = image_mgr.replace_luminance(example_cover, y_channel)

    assert y_channel.shape == image_mgr.COVER_SHAPE_Y
    np.testing.assert_array_equal(restored, example_cover)


def test_grayscale_round_trip_is_lossless() -> None:
    gray = np.random.default_rng(1).integers(0, 256, image_mgr.COVER_SHAPE_Y, dtype=np.uint8)
    cover = image_mgr.to_cover(gray)

    y_channel, _ = image_mgr.split_luminance(cover)
    restored = image_mgr.replace_luminance(cover, y_channel)

    np.testing.assert_array_equal(y_channel, gray)
    np.testing.assert_array_equal(restored, cover)


def test_replace_luminance_adds_shift_to_in_gamut_pixels_and_keeps_chroma() -> None:
    rng = np.random.default_rng(2)
    cover = rng.integers(60, 196, image_mgr.COVER_SHAPE_RGB, dtype=np.uint8)
    cover_y, cover_chroma = image_mgr.split_luminance(cover)
    shift = rng.integers(-12, 13, image_mgr.COVER_SHAPE_Y)
    target = (cover_y.astype(np.int16) + shift).astype(np.uint8)

    merged = image_mgr.replace_luminance(cover, target)

    np.testing.assert_array_equal(merged.astype(np.int16), cover.astype(np.int16) + shift[..., np.newaxis])
    merged_y, merged_chroma = image_mgr.split_luminance(merged)
    np.testing.assert_array_equal(merged_y, target)
    np.testing.assert_array_equal(merged_chroma, cover_chroma)


@pytest.mark.parametrize("target_kind", ["random", "black", "white", "shifted"])
def test_replace_luminance_reaches_target_y_for_saturated_colors(target_kind: str) -> None:
    rng = np.random.default_rng(3)
    cover = rng.choice(np.array([0, 1, 2, 128, 253, 254, 255], dtype=np.uint8), size=image_mgr.COVER_SHAPE_RGB)
    cover_y, _ = image_mgr.split_luminance(cover)
    targets = {
        "random": rng.integers(0, 256, image_mgr.COVER_SHAPE_Y, dtype=np.uint8),
        "black": np.zeros(image_mgr.COVER_SHAPE_Y, dtype=np.uint8),
        "white": np.full(image_mgr.COVER_SHAPE_Y, 255, dtype=np.uint8),
        "shifted": np.clip(cover_y.astype(np.int16) + rng.choice([-12, 12], image_mgr.COVER_SHAPE_Y), 0, 255).astype(np.uint8),
    }

    merged = image_mgr.replace_luminance(cover, targets[target_kind])

    assert merged.dtype == np.uint8 and merged.shape == image_mgr.COVER_SHAPE_RGB
    np.testing.assert_array_equal(image_mgr.split_luminance(merged)[0], targets[target_kind])


def test_replace_luminance_rejects_wrong_shapes(example_cover: np.ndarray) -> None:
    y_channel, _ = image_mgr.split_luminance(example_cover)

    with pytest.raises(ValueError, match="Kanał Y"):
        image_mgr.replace_luminance(example_cover, y_channel[:256])
    with pytest.raises(ValueError, match="Nośnik"):
        image_mgr.replace_luminance(example_cover[..., 0], y_channel)


def test_png_save_is_lossless(example_cover: np.ndarray, tmp_path: Path) -> None:
    saved_path = image_mgr.save_png(example_cover, tmp_path / "cover.png")

    np.testing.assert_array_equal(image_mgr.load_image(saved_path), example_cover)


@pytest.mark.parametrize(("profile_name", "expected_bits"), [("A", 1024), ("B", 4096)])
def test_payload_lengths(profile_name: str, expected_bits: int) -> None:
    profile = payload_mgr.get_profile(profile_name)
    logo = payload_mgr.load_logo(EXAMPLE_LOGO)

    logo_bits = payload_mgr.logo_to_bits(logo, profile)
    random_bits = payload_mgr.random_bits("example.png", profile)

    assert profile.n_bits == expected_bits
    for bits in (logo_bits, random_bits):
        assert bits.shape == (expected_bits,)
        assert bits.dtype == np.uint8
        assert set(np.unique(bits)) <= {0, 1}


@pytest.mark.parametrize("profile_name", ["A", "B"])
def test_logo_bits_round_trip(profile_name: str) -> None:
    profile = payload_mgr.get_profile(profile_name)
    bits = payload_mgr.logo_to_bits(payload_mgr.load_logo(EXAMPLE_LOGO), profile)

    logo_image = payload_mgr.bits_to_logo(bits, profile)

    assert logo_image.shape == (profile.side, profile.side)
    np.testing.assert_array_equal(payload_mgr.logo_to_bits(logo_image, profile), bits)


def test_logo_is_binarized_before_scaling() -> None:
    stripes = np.zeros((64, 64), dtype=np.uint8)
    stripes[:, 1::2] = 255
    stripes[:, :32] //= 2

    bits = payload_mgr.logo_to_bits(stripes, payload_mgr.get_profile("A"))

    # Każdy piksel wyniku pokrywa po jednym pasku czarnym i białym (udział bieli 0,5),
    # więc obie połowy są białe niezależnie od jasności pasków przed binaryzacją.
    np.testing.assert_array_equal(bits, np.ones(1024, dtype=np.uint8))


def test_non_square_logo_keeps_aspect_ratio() -> None:
    logo = np.zeros((100, 200), dtype=np.uint8)
    logo[:, 50:150] = 255

    image = payload_mgr.binarize_logo(logo, payload_mgr.get_profile("A")).image

    white_rows, white_columns = np.nonzero(image)
    assert np.ptp(white_rows) + 1 == np.ptp(white_columns) + 1 == 16


def test_binarize_logo_fixed_threshold_and_invert() -> None:
    profile = payload_mgr.get_profile("A")
    logo = np.repeat(np.array([0, 128, 220], dtype=np.uint8), [11, 11, 10])[np.newaxis, :].repeat(32, axis=0)

    fixed = payload_mgr.binarize_logo(logo, profile, threshold=200)
    inverted = payload_mgr.binarize_logo(logo, profile, threshold=200, invert=True)

    assert (fixed.threshold, fixed.automatic) == (200, False)
    np.testing.assert_array_equal(fixed.image[0] > 0, np.arange(32) >= 22)
    np.testing.assert_array_equal(inverted.image, 255 - fixed.image)
    with pytest.raises(ValueError):
        payload_mgr.binarize_logo(logo, profile, threshold=255)


@pytest.mark.parametrize("profile_name", ["A", "B"])
def test_prepare_logo_saves_lossless_profile_logo(profile_name: str, tmp_path: Path) -> None:
    profile = payload_mgr.get_profile(profile_name)
    workspace = tmp_path / "workspace"

    prepared = storage_mgr.prepare_logo(EXAMPLE_LOGO, profile, workspace=workspace)
    saved = payload_mgr.load_logo(prepared.target)

    assert prepared.target == storage_mgr.payloads_dir(workspace) / f"logo_{profile_name}.png"
    assert saved.shape == (profile.side, profile.side)
    assert set(np.unique(saved)) <= {0, 255}
    np.testing.assert_array_equal(
        payload_mgr.logo_to_bits(saved, profile),
        payload_mgr.logo_to_bits(payload_mgr.load_logo(EXAMPLE_LOGO), profile),
    )


def test_cli_logo_command_writes_payload(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    workspace = tmp_path / "workspace"
    monkeypatch.setattr(storage_mgr, "prepare_logo", functools.partial(storage_mgr.prepare_logo, workspace=workspace))
    runner = CliRunner()

    result = runner.invoke(cli_app.app, ["logo", str(EXAMPLE_LOGO), "--profile", "B", "--threshold", "100", "--invert"])
    rejected = runner.invoke(cli_app.app, ["logo", str(EXAMPLE_LOGO), "--threshold", "300"])

    assert result.exit_code == 0, result.output
    assert payload_mgr.load_logo(storage_mgr.payloads_dir(workspace) / "logo_B.png").shape == (64, 64)
    assert rejected.exit_code == 1


SHA3_256_ABC_HEX = "3a985da74fe225b2045c172d6bd390bd855f086e3e9d525b46bfe24511431532"


def test_signature_bits_match_fips_202_known_vector() -> None:
    bits = payload_mgr.signature_bits("abc", 256)

    assert payload_mgr.signature_hex(bits) == SHA3_256_ABC_HEX
    np.testing.assert_array_equal(payload_mgr.signature_bits("abc", 32)[:8], [0, 0, 1, 1, 1, 0, 1, 0])
    assert payload_mgr.signature_hex(payload_mgr.signature_bits("abc", 32)) == SHA3_256_ABC_HEX[:8]


def test_signature_bits_are_identical_for_composed_and_decomposed_text() -> None:
    composed = "za\u017c\u00f3\u0142\u0107"
    decomposed = "za\u007a\u0307o\u0301\u0142c\u0301"

    assert composed != decomposed
    np.testing.assert_array_equal(payload_mgr.signature_bits(composed), payload_mgr.signature_bits(decomposed))


@pytest.mark.parametrize(
    "text, n_bits",
    [("", 64), ("   \n\t", 64), ("x" * (payload_mgr.SIGNATURE_TEXT_MAX_CHARS + 1), 64), ("abc", 48), ("abc", True)],
    ids=["empty", "whitespace", "too-long", "bad-length", "bool-length"],
)
def test_signature_bits_reject_invalid_input(text: str, n_bits: int) -> None:
    with pytest.raises(ValueError):
        payload_mgr.signature_bits(text, n_bits)


def test_signature_text_at_limit_is_accepted() -> None:
    text = "x" * payload_mgr.SIGNATURE_TEXT_MAX_CHARS

    assert payload_mgr.signature_bits(text).shape == (payload_mgr.DEFAULT_SIGNATURE_BITS,)


def test_signature_text_is_trimmed_before_hashing() -> None:
    padded = " \t WATERapp 2026 \n"

    assert payload_mgr.clean_signature_text(padded) == "WATERapp 2026"
    np.testing.assert_array_equal(payload_mgr.signature_bits(padded), payload_mgr.signature_bits("WATERapp 2026"))
    assert payload_mgr.signature_hex(payload_mgr.signature_bits(" abc ", 256)) == SHA3_256_ABC_HEX
    assert not np.array_equal(payload_mgr.signature_bits("a b"), payload_mgr.signature_bits("a  b"))
    limit = " " + "x" * payload_mgr.SIGNATURE_TEXT_MAX_CHARS + " "
    assert payload_mgr.signature_bits(limit).shape == (payload_mgr.DEFAULT_SIGNATURE_BITS,)
    with pytest.raises(ValueError):
        payload_mgr.clean_signature_text(None)  # type: ignore[arg-type]


@pytest.mark.parametrize("n_bits", payload_mgr.SIGNATURE_LENGTHS)
def test_signature_hex_round_trip(n_bits: int) -> None:
    bits = payload_mgr.signature_bits("WATERapp 2026", n_bits)
    digest = payload_mgr.signature_hex(bits)

    assert len(digest) == n_bits // 4
    np.testing.assert_array_equal(payload_mgr.signature_from_hex(digest), bits)
    np.testing.assert_array_equal(payload_mgr.signature_from_hex(digest.upper()), bits)


@pytest.mark.parametrize("digest", ["", "abc", "zz" * 8, "0" * 12])
def test_signature_from_hex_rejects_invalid_digest(digest: str) -> None:
    with pytest.raises(ValueError):
        payload_mgr.signature_from_hex(digest)


@pytest.mark.parametrize("profile_name", ["A", "B"])
@pytest.mark.parametrize("n_bits", payload_mgr.SIGNATURE_LENGTHS)
def test_repeat_then_decode_signature_round_trip(profile_name: str, n_bits: int) -> None:
    profile = payload_mgr.get_profile(profile_name)
    signature = payload_mgr.signature_bits("WATERapp 2026", n_bits)

    carrier = payload_mgr.repeat_signature(signature, profile.n_bits)
    decoded = payload_mgr.decode_signature(carrier, n_bits)

    assert carrier.shape == (profile.n_bits,) and carrier.dtype == np.uint8
    np.testing.assert_array_equal(carrier[n_bits : 2 * n_bits], signature)
    np.testing.assert_array_equal(decoded.bits, signature)
    assert decoded.copies == profile.n_bits // n_bits
    assert decoded.ties == 0


def test_repeat_signature_requires_divisible_carrier() -> None:
    signature = payload_mgr.signature_bits("abc", 64)

    with pytest.raises(ValueError):
        payload_mgr.repeat_signature(signature, 1000)
    with pytest.raises(ValueError):
        payload_mgr.repeat_signature(signature, 0)


def _flip_copies(carrier: np.ndarray, length: int, copy_indices: list[int], bit_index: int = 0) -> np.ndarray:
    corrupted = carrier.copy()
    for copy_index in copy_indices:
        corrupted[copy_index * length + bit_index] ^= 1
    return corrupted


@pytest.mark.parametrize("copies", [3, 5, 7])
def test_majority_vote_corrects_minority_of_wrong_copies(copies: int) -> None:
    length = 32
    signature = payload_mgr.signature_bits("abc", length)
    carrier = payload_mgr.repeat_signature(signature, copies * length)
    correctable = (copies - 1) // 2

    repaired = payload_mgr.decode_signature(_flip_copies(carrier, length, list(range(correctable))), length)
    broken = payload_mgr.decode_signature(_flip_copies(carrier, length, list(range(correctable + 1))), length)

    np.testing.assert_array_equal(repaired.bits, signature)
    assert broken.bits[0] != signature[0]
    np.testing.assert_array_equal(broken.bits[1:], signature[1:])


def test_tie_is_resolved_by_first_copy_and_counted() -> None:
    length = 32
    signature = payload_mgr.signature_bits("abc", length)
    carrier = payload_mgr.repeat_signature(signature, 4 * length)

    second_half_flipped = payload_mgr.decode_signature(_flip_copies(carrier, length, [2, 3], bit_index=5), length)
    first_half_flipped = payload_mgr.decode_signature(_flip_copies(carrier, length, [0, 1], bit_index=5), length)

    assert second_half_flipped.ties == 1 and first_half_flipped.ties == 1
    assert second_half_flipped.bits[5] == signature[5]
    assert first_half_flipped.bits[5] != signature[5]


def test_decode_signature_uses_only_full_copies_within_capacity() -> None:
    length = 64
    signature = payload_mgr.signature_bits("abc", length)
    carrier = payload_mgr.repeat_signature(signature, 1024)
    carrier[3 * length :] = 1 - carrier[3 * length :]

    truncated = payload_mgr.decode_signature(carrier, length, capacity_bits=3 * length + length // 2)

    assert truncated.copies == 3
    np.testing.assert_array_equal(truncated.bits, signature)
    with pytest.raises(ValueError):
        payload_mgr.decode_signature(carrier, length, capacity_bits=length - 1)


def _transparent_logo(path: Path) -> tuple[Path, np.ndarray]:
    """Logo RGBA: czarny kwadrat na przezroczystym tle o kolorze czarnym; zwraca też wzorzec RGB na białym tle."""
    side, glyph = 96, slice(32, 64)
    bgra = np.zeros((side, side, 4), dtype=np.uint8)
    bgra[glyph, glyph, 3] = 255
    reference = np.full((side, side, 3), 255, dtype=np.uint8)
    reference[glyph, glyph] = 0
    path.parent.mkdir(parents=True, exist_ok=True)
    assert cv2.imwrite(str(path), bgra)
    return path, reference


@pytest.mark.parametrize("profile_name", ["A", "B"])
def test_rgba_logo_with_transparent_background_is_composited_on_white(profile_name: str, tmp_path: Path) -> None:
    profile = payload_mgr.get_profile(profile_name)
    logo_path, reference = _transparent_logo(tmp_path / "przezroczyste.png")

    gray = payload_mgr.load_logo(logo_path)
    rgb = payload_mgr.load_logo_rgb(logo_path)
    prepared = storage_mgr.prepare_logo(logo_path, profile, workspace=tmp_path / "workspace")
    imported = storage_mgr.import_files([logo_path], logo=True, workspace=tmp_path / "workspace")[0]

    np.testing.assert_array_equal(gray, reference[:, :, 0])
    np.testing.assert_array_equal(rgb, reference)
    expected_bits = payload_mgr.logo_to_bits(reference, profile)
    assert expected_bits.mean() > 0.5
    np.testing.assert_array_equal(payload_mgr.logo_to_bits(gray, profile), expected_bits)
    np.testing.assert_array_equal(payload_mgr.logo_to_bits(payload_mgr.load_logo(prepared.target), profile), expected_bits)
    np.testing.assert_array_equal(image_mgr.load_original_rgb(imported.target), reference)


def test_corrupted_logo_raises_value_error(tmp_path: Path) -> None:
    corrupted = tmp_path / "uszkodzone.png"
    corrupted.write_bytes(b"\x89PNG\r\n\x1a\n to nie jest obraz")

    with pytest.raises(ValueError):
        payload_mgr.load_logo(corrupted)
    with pytest.raises(ValueError):
        storage_mgr.prepare_logo(corrupted, payload_mgr.get_profile("A"), workspace=tmp_path / "workspace")
    with pytest.raises(FileNotFoundError):
        payload_mgr.load_logo(tmp_path / "brak.png")


def test_logo_loading_reads_file_once_and_reports_cloud_placeholder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    placeholder = tmp_path / "logo_w_chmurze.png"
    placeholder.write_bytes(bytes(2048))
    logo_rgb = image_mgr.save_png(_random_image((40, 30, 3), seed=5), tmp_path / "logo_rgb.png")
    reads: list[Path] = []
    read_from_disk = np.fromfile

    def counting_fromfile(file: Any, *args: Any, **kwargs: Any) -> np.ndarray:
        reads.append(Path(file))
        return read_from_disk(file, *args, **kwargs)

    with pytest.raises(ValueError, match="nie jest dostępna lokalnie"):
        payload_mgr.load_logo(placeholder)
    with pytest.raises(ValueError, match="nie jest dostępna lokalnie"):
        payload_mgr.load_logo_rgb(placeholder)
    monkeypatch.setattr(np, "fromfile", counting_fromfile)
    rgb = payload_mgr.load_logo_rgb(logo_rgb)
    monkeypatch.undo()

    assert reads == [logo_rgb]
    np.testing.assert_array_equal(rgb, image_mgr.load_original_rgb(logo_rgb))


def test_random_payload_is_deterministic_per_image_name() -> None:
    profile = payload_mgr.get_profile("A")

    first = payload_mgr.random_bits("workspace/datasets/boss/1.pgm", profile)
    repeated = payload_mgr.random_bits("workspace/current/0_cover/1.png", profile)

    np.testing.assert_array_equal(first, repeated)


def test_random_payload_differs_between_image_names() -> None:
    profile = payload_mgr.get_profile("A")

    first = payload_mgr.random_bits("1.pgm", profile)
    second = payload_mgr.random_bits("2.pgm", profile)

    assert 0.4 < np.mean(first != second) < 0.6


ATTACK_CASES: list[tuple[str, dict[str, object]]] = [
    ("jpeg", {}),
    ("gaussian_noise", {}),
    ("salt_pepper", {}),
    ("gaussian_blur", {}),
    ("median", {}),
    ("rotation", {}),
    ("rotation", {"oracle_resync": True}),
    ("scaling", {}),
    ("cropping", {}),
]


def test_attack_registry_lists_eight_classical_attacks_before_dl_family() -> None:
    classical = [
        "jpeg",
        "gaussian_noise",
        "salt_pepper",
        "gaussian_blur",
        "median",
        "rotation",
        "scaling",
        "cropping",
    ]

    assert attack_mgr.classical_attack_names() == classical
    assert attack_mgr.dl_attack_names() == ["dl_regen", "dl_adv"]
    assert attack_mgr.attack_names() == [*classical, "dl_regen", "dl_adv"]


@pytest.mark.parametrize(
    ("attack_name", "params"),
    ATTACK_CASES,
    ids=[f"{name}{'-oracle' if params else ''}" for name, params in ATTACK_CASES],
)
@pytest.mark.parametrize("channels", ["rgb", "y"])
def test_attack_is_deterministic_and_keeps_shape(
    example_cover: np.ndarray, attack_name: str, params: dict[str, object], channels: str
) -> None:
    image = example_cover if channels == "rgb" else image_mgr.split_luminance(example_cover)[0]
    original = image.copy()

    first = attack_mgr.apply_attack(image, attack_name, params)
    repeated = attack_mgr.apply_attack(image, attack_name, params)

    assert first.shape == image.shape
    assert first.dtype == np.uint8
    np.testing.assert_array_equal(first, repeated)
    np.testing.assert_array_equal(image, original)


def test_attack_cascade_is_deterministic_and_keeps_shape(example_cover: np.ndarray) -> None:
    cascade = [("jpeg", {"quality": "50"}), ("gaussian_noise", {"sigma": 5})]

    first = attack_mgr.apply_cascade(example_cover, cascade)
    repeated = attack_mgr.apply_cascade(example_cover, cascade)

    assert first.shape == image_mgr.COVER_SHAPE_RGB
    assert first.dtype == np.uint8
    np.testing.assert_array_equal(first, repeated)


def test_param_ranges_cover_every_numeric_attack_param() -> None:
    for name, spec in attack_mgr.ATTACKS.items():
        numeric = {param for param, default in spec.defaults.items() if not isinstance(default, bool)}
        assert set(attack_mgr.PARAM_RANGES[name]) == numeric


@pytest.mark.parametrize(
    "request_text",
    ["jpeg:quality=0", "gaussian_noise:sigma=50.5", "rotation:angle=-181", "scaling:factor=0.05", "median:kernel=4"],
)
def test_attack_param_outside_range_raises(request_text: str) -> None:
    with pytest.raises(ValueError):
        engine.resolve_cascades([request_text])


INVALID_DIRECT_ATTACK_CALLS: dict[str, tuple[str, dict[str, object]]] = {
    "sigma-nan": ("gaussian_noise", {"sigma": float("nan")}),
    "sigma-inf": ("gaussian_noise", {"sigma": float("inf")}),
    "angle-nan": ("rotation", {"angle": float("nan")}),
    "angle-minus-inf": ("rotation", {"angle": float("-inf")}),
    "factor-inf": ("scaling", {"factor": float("inf")}),
    "fraction-nan": ("cropping", {"fraction": float("nan")}),
    "sigma-above-range": ("gaussian_noise", {"sigma": 50.5}),
    "factor-above-range": ("scaling", {"factor": 2.5}),
    "amount-below-range": ("salt_pepper", {"amount": -0.1}),
    "seed-below-range": ("salt_pepper", {"seed": -1}),
    "kernel-above-range": ("gaussian_blur", {"kernel": 33}),
    "kernel-even": ("median", {"kernel": 4}),
    "quality-not-integer": ("jpeg", {"quality": 50.5}),
    "quality-text": ("jpeg", {"quality": "50"}),
    "region-outside": ("cropping", {"x": 500, "width": 20, "height": 20}),
}


@pytest.mark.parametrize(
    ("attack_name", "params"), INVALID_DIRECT_ATTACK_CALLS.values(), ids=list(INVALID_DIRECT_ATTACK_CALLS)
)
def test_direct_attack_call_validates_params(example_cover: np.ndarray, attack_name: str, params: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        attack_mgr.ATTACKS[attack_name].function(example_cover, **params)


@pytest.mark.parametrize("value", ["nan", "inf", "-inf"])
def test_apply_attack_and_resolve_params_reject_non_finite_values(example_cover: np.ndarray, value: str) -> None:
    with pytest.raises(ValueError):
        attack_mgr.apply_attack(example_cover, "gaussian_noise", {"sigma": float(value)})
    with pytest.raises(ValueError):
        engine.resolve_cascades([f"rotation:angle={value}"])


def test_direct_attack_call_rejects_non_bool_flag(example_cover: np.ndarray) -> None:
    with pytest.raises(TypeError):
        attack_mgr.rotation(example_cover, angle=5.0, oracle_resync=1)


def test_classical_attacks_run_without_importing_torch() -> None:
    probe = "\n".join(
        [
            "import sys",
            "from core import attack_mgr, image_mgr",
            "image = image_mgr.load_image('src/example.png')",
            "for name in attack_mgr.classical_attack_names():",
            "    attack_mgr.apply_attack(image, name)",
            "attack_mgr.resolve_params('dl_regen', {'quality': 5})",
            "attack_mgr.resolve_params('dl_adv', {'epsilon': '2.5'})",
            "assert attack_mgr.attack_family('jpeg+dl_regen') == attack_mgr.FAMILY_DL",
            "assert attack_mgr.attack_family('dl_adv+jpeg') == attack_mgr.FAMILY_DL",
            "for epsilon in (-0.5, 8.5, float('nan')):",
            "    try:",
            "        attack_mgr.dl_adv(image, epsilon=epsilon)",
            "    except ValueError:",
            "        pass",
            "    else:",
            "        raise AssertionError(f'dl_adv przyjął epsilon={epsilon}')",
            "assert 'torch' not in sys.modules, 'torch zaimportowany przez ataki klasyczne'",
        ]
    )

    completed = subprocess.run(
        [sys.executable, "-c", probe], cwd=PROJECT_ROOT, capture_output=True, text=True, check=False
    )

    assert completed.returncode == 0, completed.stderr


@pytest.mark.parametrize("quality", [0, 9, 2.5, math.nan], ids=["0", "9", "2.5", "nan"])
def test_dl_regen_rejects_invalid_quality_before_loading_model(example_cover: np.ndarray, quality: float) -> None:
    with pytest.raises(ValueError):
        attack_mgr.dl_regen(example_cover, quality=quality)
    with pytest.raises(ValueError):
        attack_mgr.resolve_params("dl_regen", {"quality": quality})


@pytest.mark.parametrize(
    ("label", "family"),
    [
        ("jpeg", attack_mgr.FAMILY_CLASSICAL),
        ("jpeg+median", attack_mgr.FAMILY_CLASSICAL),
        ("dl_regen", attack_mgr.FAMILY_DL),
        ("jpeg+dl_regen", attack_mgr.FAMILY_DL),
        ("dl_regen+gaussian_noise", attack_mgr.FAMILY_DL),
    ],
)
def test_attack_family_assigns_cascade_with_dl_step_to_dl_family(label: str, family: str) -> None:
    assert attack_mgr.attack_family(label) == family


def test_mixed_cascade_label_belongs_to_dl_family() -> None:
    cascade = engine.resolve_cascades(["jpeg:quality=50+dl_regen:quality=2"])[0]

    assert cascade == (("jpeg", {"quality": 50}), ("dl_regen", {"quality": 2}))
    assert attack_mgr.attack_family(storage_mgr.cascade_label(cascade)) == attack_mgr.FAMILY_DL


@pytest.mark.parametrize("label", [metrics.NO_ATTACK, "jpeg+unknown"])
def test_attack_family_rejects_unknown_attack(label: str) -> None:
    with pytest.raises(KeyError):
        attack_mgr.attack_family(label)


@pytest.fixture
def cpu_dl_attacks(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """Moduł ``core.dl_attacks`` bez CUDA: testy determinizmu działają na CPU."""
    from core import dl_attacks

    monkeypatch.setattr(dl_attacks.torch.cuda, "is_available", lambda: False)
    return dl_attacks


def _require_regen_weights(dl_attacks: ModuleType, qualities: list[int]) -> None:
    missing = [
        dl_attacks.REGEN_CHECKPOINTS[quality].file_name
        for quality in qualities
        if not dl_attacks.REGEN_CHECKPOINTS[quality].path.is_file()
    ]
    if missing:
        pytest.skip(f"Brak wag dl_regen w core/checkpoints/: {', '.join(missing)}")


def test_dl_attack_device_falls_back_to_cpu_without_cuda(cpu_dl_attacks: ModuleType) -> None:
    assert cpu_dl_attacks.inference_device().type == "cpu"
    assert cpu_dl_attacks.device_label() == "cpu"


def test_attack_stage_records_dl_device_only_for_dl_cascades(cpu_dl_attacks: ModuleType, tmp_path: Path) -> None:
    session = storage_mgr.current_dir(tmp_path)
    engine.embed(EXAMPLE_IMAGE, ["lsb"], workspace=tmp_path)

    engine.attack(["jpeg+dl_regen"], workspace=tmp_path)
    with_dl = storage_mgr.read_manifest(session)["environment"]
    engine.attack(["jpeg"], workspace=tmp_path)
    classical_only = storage_mgr.read_manifest(session)["environment"]

    assert with_dl[storage_mgr.DL_ATTACK_DEVICE_KEY] == "cpu"
    assert storage_mgr.DL_ATTACK_DEVICE_KEY not in classical_only
    assert set(classical_only) == set(with_dl) - {storage_mgr.DL_ATTACK_DEVICE_KEY}


def test_dl_regen_without_weights_reports_url_and_target_path(
    cpu_dl_attacks: ModuleType, example_cover: np.ndarray, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(cpu_dl_attacks, "CHECKPOINTS_DIR", tmp_path)
    cpu_dl_attacks._regen_codec.cache_clear()
    checkpoint = cpu_dl_attacks.REGEN_CHECKPOINTS[3]

    with pytest.raises(FileNotFoundError) as error:
        attack_mgr.dl_regen(example_cover)

    assert checkpoint.url in str(error.value)
    assert str(tmp_path / checkpoint.file_name) in str(error.value)


def test_dl_regen_rejects_weights_with_wrong_sha256(
    cpu_dl_attacks: ModuleType, example_cover: np.ndarray, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(cpu_dl_attacks, "CHECKPOINTS_DIR", tmp_path)
    cpu_dl_attacks._regen_codec.cache_clear()
    (tmp_path / cpu_dl_attacks.REGEN_CHECKPOINTS[3].file_name).write_bytes(b"uszkodzony plik wag")

    with pytest.raises(ValueError, match="SHA-256"):
        attack_mgr.dl_regen(example_cover)


@pytest.mark.parametrize("channels", ["rgb", "y"])
def test_dl_regen_is_deterministic_on_cpu_and_keeps_shape(
    cpu_dl_attacks: ModuleType, example_cover: np.ndarray, channels: str
) -> None:
    _require_regen_weights(cpu_dl_attacks, [3])
    image = example_cover if channels == "rgb" else image_mgr.split_luminance(example_cover)[0]
    original = image.copy()

    first = attack_mgr.apply_attack(image, "dl_regen")
    repeated = attack_mgr.apply_attack(image, "dl_regen")

    assert first.shape == image.shape
    assert first.dtype == np.uint8
    np.testing.assert_array_equal(first, repeated)
    np.testing.assert_array_equal(image, original)


def test_dl_regen_attack_psnr_does_not_decrease_with_quality(
    cpu_dl_attacks: ModuleType, example_cover: np.ndarray
) -> None:
    low, high = attack_mgr.PARAM_RANGES["dl_regen"]["quality"]
    qualities = list(range(int(low), int(high) + 1))
    _require_regen_weights(cpu_dl_attacks, qualities)

    psnr_values = [
        metrics.psnr(example_cover, attack_mgr.dl_regen(example_cover, quality=quality)) for quality in qualities
    ]

    assert psnr_values == sorted(psnr_values)


DL_ADV_EPSILONS: list[float] = [0.5, 2.0, 3.7, 8.0]


def _require_adv_weights(dl_attacks: ModuleType) -> None:
    if not dl_attacks.adversarial_generator_path().is_file():
        pytest.skip(f"Brak wag dl_adv: {dl_attacks.adversarial_generator_path()}")


def _write_generator_checkpoint(
    dl_attacks: ModuleType, monkeypatch: pytest.MonkeyPatch, folder: Path, meta_changes: dict[str, object]
) -> None:
    """Checkpoint generatora z metadanymi zmienionymi o ``meta_changes`` i dopasowaną sumą SHA-256."""
    meta = {**dl_attacks.generator_signature(), "epsilon_train": {"mode": "discrete", "values": [2.0, 4.0, 6.0, 8.0]}}
    path = folder / dl_attacks.ADV_GENERATOR_FILE
    state = dl_attacks.AdversarialGenerator().state_dict()
    dl_attacks.torch.save({"state_dict": state, "meta": {**meta, **meta_changes}}, path)
    monkeypatch.setattr(dl_attacks, "CHECKPOINTS_DIR", folder)
    monkeypatch.setattr(dl_attacks, "ADV_GENERATOR_SHA256", dl_attacks.file_sha256(path))
    dl_attacks._adversarial_generator.cache_clear()


@pytest.mark.parametrize(
    "epsilon", [-0.5, 8.5, math.nan, math.inf, True], ids=["below", "above", "nan", "inf", "bool"]
)
def test_dl_adv_rejects_invalid_epsilon_before_loading_model(example_cover: np.ndarray, epsilon: float) -> None:
    with pytest.raises(ValueError):
        attack_mgr.dl_adv(example_cover, epsilon=epsilon)
    if not isinstance(epsilon, bool):
        with pytest.raises(ValueError):
            attack_mgr.resolve_params("dl_adv", {"epsilon": epsilon})


def test_dl_adv_epsilon_range_is_training_range_of_generator(cpu_dl_attacks: ModuleType) -> None:
    assert attack_mgr.PARAM_RANGES["dl_adv"]["epsilon"] == (0.0, cpu_dl_attacks.EPSILON_MAX)
    assert attack_mgr.resolve_params("dl_adv") == {"epsilon": 4.0}
    assert attack_mgr.PARAM_INFO["dl_adv"]["epsilon"].label == "Budżet perturbacji ε [poziomy jasności]"


def test_dl_adv_without_weights_reports_target_path(
    cpu_dl_attacks: ModuleType, example_cover: np.ndarray, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(cpu_dl_attacks, "CHECKPOINTS_DIR", tmp_path)
    cpu_dl_attacks._adversarial_generator.cache_clear()

    with pytest.raises(FileNotFoundError) as error:
        attack_mgr.dl_adv(example_cover)

    assert str(tmp_path / cpu_dl_attacks.ADV_GENERATOR_FILE) in str(error.value)


def test_dl_adv_rejects_weights_with_wrong_sha256(
    cpu_dl_attacks: ModuleType, example_cover: np.ndarray, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(cpu_dl_attacks, "CHECKPOINTS_DIR", tmp_path)
    cpu_dl_attacks._adversarial_generator.cache_clear()
    (tmp_path / cpu_dl_attacks.ADV_GENERATOR_FILE).write_bytes(b"uszkodzony plik wag")

    with pytest.raises(ValueError, match="SHA-256"):
        attack_mgr.dl_adv(example_cover)


GENERATOR_META_MISMATCHES: dict[str, dict[str, object]] = {
    "architecture": {"architecture": "plain-unet"},
    "version": {"version": "0.9.0"},
    "base-channels": {"base_channels": 16},
    "epsilon-max": {"epsilon_max": 16.0},
    "epsilon-train-below-max": {"epsilon_train": {"mode": "discrete", "values": [2.0, 4.0]}},
    "epsilon-train-above-max": {"epsilon_train": {"mode": "continuous", "range": [0.0, 12.0]}},
    "epsilon-train-unknown-mode": {"epsilon_train": {"mode": "log", "values": [8.0]}},
    "epsilon-train-missing": {"epsilon_train": None},
}


@pytest.mark.parametrize("meta_changes", GENERATOR_META_MISMATCHES.values(), ids=list(GENERATOR_META_MISMATCHES))
def test_dl_adv_rejects_checkpoint_with_mismatched_metadata(
    cpu_dl_attacks: ModuleType,
    example_cover: np.ndarray,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    meta_changes: dict[str, object],
) -> None:
    _write_generator_checkpoint(cpu_dl_attacks, monkeypatch, tmp_path, meta_changes)

    with pytest.raises(ValueError, match="dl_adv|core.dl_attacks"):
        attack_mgr.dl_adv(example_cover)


def test_dl_adv_accepts_checkpoint_with_continuous_training_budget(
    cpu_dl_attacks: ModuleType, example_cover: np.ndarray, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _write_generator_checkpoint(
        cpu_dl_attacks, monkeypatch, tmp_path, {"epsilon_train": {"mode": "continuous", "range": [0.0, 8.0]}}
    )

    try:
        attacked = attack_mgr.dl_adv(example_cover)
    finally:
        cpu_dl_attacks._adversarial_generator.cache_clear()

    np.testing.assert_array_equal(attacked, example_cover)


@pytest.mark.parametrize("channels", ["rgb", "y"])
def test_dl_adv_with_zero_budget_returns_input_image(
    cpu_dl_attacks: ModuleType, example_cover: np.ndarray, channels: str
) -> None:
    _require_adv_weights(cpu_dl_attacks)
    image = example_cover if channels == "rgb" else image_mgr.split_luminance(example_cover)[0]

    np.testing.assert_array_equal(attack_mgr.dl_adv(image, epsilon=0.0), image)


@pytest.mark.parametrize("epsilon", DL_ADV_EPSILONS)
@pytest.mark.parametrize("channels", ["rgb", "y"])
def test_dl_adv_change_stays_within_rounded_up_budget(
    cpu_dl_attacks: ModuleType, example_cover: np.ndarray, channels: str, epsilon: float
) -> None:
    _require_adv_weights(cpu_dl_attacks)
    image = example_cover if channels == "rgb" else image_mgr.split_luminance(example_cover)[0]

    attacked = attack_mgr.dl_adv(image, epsilon=epsilon)
    change = np.abs(attacked.astype(np.int16) - image.astype(np.int16))

    assert change.max() <= math.ceil(epsilon)


def test_dl_adv_adds_the_luminance_change_of_y_image_to_every_rgb_channel(
    cpu_dl_attacks: ModuleType, example_cover: np.ndarray
) -> None:
    _require_adv_weights(cpu_dl_attacks)
    luminance = image_mgr.split_luminance(example_cover)[0]

    rgb_change = attack_mgr.dl_adv(example_cover).astype(np.int16) - example_cover.astype(np.int16)
    y_change = attack_mgr.dl_adv(luminance).astype(np.int16) - luminance.astype(np.int16)
    # Bez obcięcia do [0, 255] round(p + δ) − p zależy od p tylko przy remisie połówkowym (round half to even).
    unclipped = ((example_cover >= 8) & (example_cover <= 247)).all(axis=2)

    assert np.abs(y_change).max() >= 1
    for channel in range(3):
        assert np.mean(rgb_change[..., channel][unclipped] == y_change[unclipped]) > 0.999


@pytest.mark.parametrize("channels", ["rgb", "y"])
def test_dl_adv_is_deterministic_on_cpu_and_keeps_shape(
    cpu_dl_attacks: ModuleType, example_cover: np.ndarray, channels: str
) -> None:
    _require_adv_weights(cpu_dl_attacks)
    image = example_cover if channels == "rgb" else image_mgr.split_luminance(example_cover)[0]
    original = image.copy()

    first = attack_mgr.apply_attack(image, "dl_adv")
    repeated = attack_mgr.apply_attack(image, "dl_adv")

    assert first.shape == (image_mgr.COVER_SHAPE_RGB if channels == "rgb" else image_mgr.COVER_SHAPE_Y)
    assert first.dtype == np.uint8
    assert not np.array_equal(first, image)
    np.testing.assert_array_equal(first, repeated)
    np.testing.assert_array_equal(image, original)


CROP_REGION: dict[str, int] = {"x": 100, "y": 60, "width": 200, "height": 120}


def test_cropping_region_becomes_new_512_image(example_cover: np.ndarray) -> None:
    fragment = example_cover[60:180, 100:300]

    attacked = attack_mgr.apply_attack(example_cover, "cropping", CROP_REGION)

    np.testing.assert_array_equal(attacked, image_mgr.to_cover(fragment))


def test_cropping_region_on_luminance_keeps_2d_shape(example_cover: np.ndarray) -> None:
    luminance = image_mgr.split_luminance(example_cover)[0]

    attacked = attack_mgr.apply_attack(luminance, "cropping", CROP_REGION)

    np.testing.assert_array_equal(attacked, image_mgr.to_cover(luminance[60:180, 100:300])[:, :, 0])


def test_cropping_oracle_resync_keeps_fragment_in_place_on_zero_background(example_cover: np.ndarray) -> None:
    attacked = attack_mgr.apply_attack(example_cover, "cropping", {**CROP_REGION, "oracle_resync": True})

    inside = (slice(60, 180), slice(100, 300))
    outside = np.ones(image_mgr.COVER_SHAPE_Y, dtype=bool)
    outside[inside] = False
    np.testing.assert_array_equal(attacked[inside], example_cover[inside])
    assert not attacked[outside].any()


def test_cropping_without_region_keeps_fraction_variant(example_cover: np.ndarray) -> None:
    kept_side = round(512 * np.sqrt(1.0 - 0.1))
    border = (512 - kept_side) // 2
    expected = np.zeros_like(example_cover)
    kept = slice(border, border + kept_side)
    expected[kept, kept] = example_cover[kept, kept]

    np.testing.assert_array_equal(attack_mgr.apply_attack(example_cover, "cropping"), expected)
    np.testing.assert_array_equal(attack_mgr.apply_attack(example_cover, "cropping", {"fraction": 0.1}), expected)


@pytest.mark.parametrize(
    "region",
    [{"width": 10}, {"x": 500, "width": 20, "height": 20}, {"y": 400, "width": 10, "height": 113}],
)
def test_cropping_region_outside_image_raises(region: dict[str, int]) -> None:
    with pytest.raises(ValueError):
        attack_mgr.resolve_params("cropping", region)


def test_cascade_steps_returns_image_after_each_step(example_cover: np.ndarray) -> None:
    cascade = [("jpeg", {"quality": 50}), ("cropping", CROP_REGION), ("gaussian_noise", {"sigma": 5})]

    steps = attack_mgr.cascade_steps(example_cover, cascade)

    assert len(steps) == len(cascade)
    np.testing.assert_array_equal(steps[0], attack_mgr.apply_attack(example_cover, "jpeg", {"quality": 50}))
    np.testing.assert_array_equal(steps[-1], attack_mgr.apply_cascade(example_cover, cascade))


def test_region_from_box_clips_selection_to_image() -> None:
    assert attack_mgr.region_from_box([450.6, 700.0], [-30.0, 99.4]) == {"x": 451, "y": 0, "width": 61, "height": 99}
    assert attack_mgr.region_from_box([300.0, 100.0], [200.0, 50.0]) == {"x": 100, "y": 50, "width": 200, "height": 150}
    assert attack_mgr.region_from_box([600.0, 900.0], [0.0, 10.0]) == {"x": 0, "y": 0, "width": 0, "height": 0}


def test_region_from_box_clips_to_larger_original_image() -> None:
    assert attack_mgr.region_from_box([100.4, 1500.0], [-5.0, 700.6], shape=(900, 1200)) == {
        "x": 100,
        "y": 0,
        "width": 1100,
        "height": 701,
    }
    assert attack_mgr.region_from_box([600.0, 900.0], [0.0, 10.0], shape=(900, 1200)) == {
        "x": 600,
        "y": 0,
        "width": 300,
        "height": 10,
    }


def test_attack_range_expands_to_one_cascade_per_value() -> None:
    cascades = engine.resolve_cascades(["jpeg:quality=30..90..20"])

    assert [dict(cascade[0][1]) for cascade in cascades] == [{"quality": quality} for quality in (30, 50, 70, 90)]


def test_float_range_with_negative_start_in_cascade() -> None:
    cascades = engine.resolve_cascades(["rotation:angle=-1.5..1.5..0.75+jpeg:quality=50"])

    assert [cascade[0][1]["angle"] for cascade in cascades] == [-1.5, -0.75, 0.0, 0.75, 1.5]
    assert all(cascade[1] == ("jpeg", {"quality": 50}) for cascade in cascades)


def test_plugin_range_expands_to_one_branch_per_value() -> None:
    entries = engine.resolve_plugins([("dct", {"quant_scale": "0.5..1.5..0.25"})], payload_mgr.PROFILES["A"])

    assert [entry.params["quant_scale"] for entry in entries] == [0.5, 0.75, 1.0, 1.25, 1.5]


@pytest.mark.parametrize(
    "request_text",
    [
        "jpeg:quality=30..90..20+gaussian_blur:kernel=1..5..2",
        "gaussian_noise:sigma=1..5..1,seed=1..3..1",
        "rotation:oracle_resync=0..1..1",
        "jpeg:quality=1..100..1",
        "jpeg:quality=30.5..90..20",
        "jpeg:quality=90..30..20",
        "jpeg:quality=30..90",
    ],
    ids=["two-ranges-cascade", "two-ranges-step", "bool", "limit", "int-fraction", "reversed", "two-parts"],
)
def test_invalid_attack_range_raises(request_text: str) -> None:
    with pytest.raises(ValueError):
        engine.resolve_cascades([request_text])


def test_benchmark_progress_counts_branches_of_plugin_range(tmp_path: Path) -> None:
    folder = tmp_path / "images"
    folder.mkdir()
    cv2.imwrite(str(folder / "example.png"), cv2.imread(str(EXAMPLE_IMAGE)))
    calls: list[tuple[int, int]] = []
    eval_calls: list[tuple[int, int]] = []

    report = engine.benchmark(
        folder,
        [("lsb", {"step": "3..5..1"})],
        ["jpeg"],
        workspace=tmp_path / "workspace",
        on_progress=lambda done, total: calls.append((done, total)),
        on_evaluate_progress=lambda done, total: eval_calls.append((done, total)),
    )

    branches, cascades = 3, 1
    expected_total = branches + branches * cascades + branches * (cascades + 1)
    expected_eval = branches * (cascades + 1)
    assert report.errors == []
    assert calls[-1] == (expected_total, expected_total)
    assert all(done <= total == expected_total for done, total in calls)
    assert eval_calls == [(step, expected_eval) for step in range(expected_eval + 1)]


def test_two_ranges_in_one_plugin_request_raise() -> None:
    with pytest.raises(ValueError):
        engine.resolve_plugins([("dct", {"quant_scale": "0.5..1.0..0.5", "seed": "1..3..1"})], payload_mgr.PROFILES["A"])


TUNABLE_PARAMS: dict[str, tuple[str, ...]] = {
    "lsb": ("step", "lower_bit_plane"),
    "dct": ("quant_scale", "num_sets"),
    "dwt": ("level", "q", "extraction_levels"),
    "dwt_dct": ("alpha",),
    "dwt_svd": ("delta",),
    "hidden": ("strength",),
}


def test_tunable_params_table_covers_every_plugin(tmp_path: Path) -> None:
    assert sorted(engine.plugin_keys(tmp_path)) == sorted(TUNABLE_PARAMS)


@pytest.mark.parametrize(("plugin_key", "expected"), TUNABLE_PARAMS.items(), ids=list(TUNABLE_PARAMS))
def test_tunable_params_follow_plugin_declaration(plugin_key: str, expected: tuple[str, ...]) -> None:
    info = engine.get_plugin(plugin_key)
    declared = tuple(name for name, spec in info.config["params"].items() if spec["tunable"])

    assert info.tunable_params == declared == expected


@pytest.mark.parametrize("plugin_key", list(TUNABLE_PARAMS))
def test_plugin_description_is_config_summary(plugin_key: str) -> None:
    info = engine.get_plugin(plugin_key)

    assert info.description == info.config["summary"]


@pytest.mark.parametrize(
    "plugin_key", [pytest.param(key, marks=requires_hidden_weights) if key == "hidden" else key for key in TUNABLE_PARAMS]
)
def test_default_effective_capacity_equals_declared_capacity(plugin_key: str) -> None:
    info = engine.get_plugin(plugin_key)

    assert info.plugin_class(**info.default_params()).effective_capacity_bits() == info.max_capacity_bits


@pytest.mark.parametrize(
    ("plugin_key", "params", "expected_bits"),
    [
        ("dwt", {"level": 1}, 256 * 256),
        ("dwt", {"level": 4}, 32 * 32),
        ("lsb", {"step": 20}, 16 * 26 * 2),
        ("dct", {"num_sets": 1}, 64 * 64),
    ],
    ids=["dwt-level-1", "dwt-level-4", "lsb-step-20", "dct-one-set"],
)
def test_effective_capacity_follows_params(plugin_key: str, params: dict[str, int], expected_bits: int) -> None:
    info = engine.get_plugin(plugin_key)

    assert info.plugin_class(**params).effective_capacity_bits() == expected_bits


def test_engine_scores_ber_on_effective_capacity_of_dwt_level(tmp_path: Path) -> None:
    capacity = 32 * 32
    report = engine.run(
        EXAMPLE_IMAGE, [("dwt", {"level": 4})], ["jpeg"], profile="B", payload_mode="random", workspace=tmp_path
    )
    extraction = engine.extract_file(
        storage_mgr.list_stage_images(storage_mgr.EMBEDDED_STAGE, tmp_path)[0],
        ("dwt", {"level": 4}),
        "B",
        workspace=tmp_path,
    )

    assert report.errors == []
    assert set(report.results["capacity_bits"]) == {capacity}
    assert set(report.results["bpp"]) == {capacity / (512 * 512)}
    assert report.results.loc[report.results["attack"] == "none", "ber"].item() <= metrics.BER_MAX_UNATTACKED
    assert extraction.capacity_bits == capacity


def test_param_info_covers_exactly_every_attack_parameter() -> None:
    expected = {name: set(spec.defaults) for name, spec in attack_mgr.ATTACKS.items()}
    described = {name: set(params) for name, params in attack_mgr.PARAM_INFO.items()}

    assert described == expected
    assert all(info.label.strip() and info.description.strip() for params in attack_mgr.PARAM_INFO.values() for info in params.values())


def test_one_plugin_with_different_params_gives_two_branches_and_identical_params_one() -> None:
    profile = payload_mgr.PROFILES["A"]
    different = engine.resolve_plugins([("dct", {"quant_scale": 0.5}), ("dct", {"quant_scale": 1.0})], profile)
    identical = engine.resolve_plugins([("dct", {"quant_scale": 0.5}), ("dct", {"quant_scale": 0.5})], profile)

    assert [entry.params["quant_scale"] for entry in different] == [0.5, 1.0]
    assert [entry.params["quant_scale"] for entry in identical] == [0.5]


@pytest.mark.parametrize("value", ["nan", "inf", "-inf", math.nan, math.inf])
def test_resolve_plugin_params_rejects_non_finite_float(value: object) -> None:
    with pytest.raises(ValueError, match="skończoną"):
        engine.resolve_plugin_params(engine.get_plugin("dct"), {"quant_scale": value})


@pytest.mark.parametrize("value", ["nan", "inf", math.inf])
def test_resolve_plugin_params_rejects_non_finite_int(value: object) -> None:
    with pytest.raises(ValueError, match="typu int"):
        engine.resolve_plugin_params(engine.get_plugin("dwt"), {"level": value})


ENGINE_PLUGINS: list[engine.PluginRequest] = [
    ("dwt_dct", {"alpha": 0.21}),
    ("dwt_dct", {"alpha": 0.3}),
    "dct",
]
ENGINE_ATTACKS: list[str] = ["jpeg"]
TIMING_COLUMNS: list[str] = ["embed_time_s", "extract_time_s"]
COMBINATION_KEYS: list[str] = ["image", "plugin", "params", "attack"]


@pytest.fixture(scope="module")
def run_workspace(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Tymczasowy ``workspace/`` po ``engine.run()`` z dwiema siłami DWT-DCT, DCT i atakiem JPEG."""
    workspace = tmp_path_factory.mktemp("run_workspace")
    report = engine.run(EXAMPLE_IMAGE, ENGINE_PLUGINS, ENGINE_ATTACKS, workspace=workspace)
    assert report.errors == []
    return workspace


def _comparable_metrics(results: pd.DataFrame) -> pd.DataFrame:
    """Wiersze ``results.csv`` bez kolumn czasów, w porządku niezależnym od kolejności zapisu."""
    return results.drop(columns=TIMING_COLUMNS).sort_values(COMBINATION_KEYS).reset_index(drop=True)


def test_separate_stages_give_same_metrics_as_run(run_workspace: Path, tmp_path: Path) -> None:
    embed_report = engine.embed(EXAMPLE_IMAGE, ENGINE_PLUGINS, workspace=tmp_path)
    attack_report = engine.attack(ENGINE_ATTACKS, workspace=tmp_path)
    extract_report = engine.extract(workspace=tmp_path)

    for report in (embed_report, attack_report, extract_report):
        assert report.errors == []
    pd.testing.assert_frame_equal(
        _comparable_metrics(storage_mgr.read_results(storage_mgr.current_dir(tmp_path))),
        _comparable_metrics(storage_mgr.read_results(storage_mgr.current_dir(run_workspace))),
    )


def test_new_embed_starts_empty_current_and_moves_old_session_to_previous(tmp_path: Path) -> None:
    engine.run(EXAMPLE_IMAGE, ["dct"], ENGINE_ATTACKS, workspace=tmp_path)
    session = storage_mgr.current_dir(tmp_path)
    stray_file = session / "stray.txt"
    stray_file.write_text("pozostałość poprzedniej analizy", encoding="utf-8")

    engine.embed(EXAMPLE_IMAGE, ["dct"], workspace=tmp_path)

    assert sorted(entry.name for entry in session.iterdir()) == sorted(
        [storage_mgr.COVER_STAGE, storage_mgr.EMBEDDED_STAGE, storage_mgr.MANIFEST_NAME]
    )
    assert storage_mgr.read_manifest(session)["stages_done"] == [engine.STAGE_EMBED]
    previous = storage_mgr.previous_dir(tmp_path)
    assert (previous / "stray.txt").is_file()
    assert storage_mgr.results_path(previous).is_file()


def test_save_session_creates_saved_dir_with_cover(run_workspace: Path) -> None:
    saved = storage_mgr.save_session("integration", workspace=run_workspace)

    assert saved == run_workspace / storage_mgr.SAVED_DIR_NAME / "integration"
    assert (saved / storage_mgr.COVER_STAGE / "example.png").is_file()
    assert storage_mgr.manifest_path(saved).is_file()
    assert storage_mgr.results_path(saved).is_file()
    assert "integration" in storage_mgr.list_saved_sessions(run_workspace)


def test_two_strengths_of_one_plugin_do_not_collide(run_workspace: Path) -> None:
    embedded = storage_mgr.list_stage_images(storage_mgr.EMBEDDED_STAGE, run_workspace)
    extracted = storage_mgr.list_stage_images(storage_mgr.EXTRACTED_STAGE, run_workspace)
    results = storage_mgr.read_results(storage_mgr.current_dir(run_workspace))
    dwt_dct_rows = results[results["plugin"] == "dwt_dct"]

    assert len(embedded) == len({path.name for path in embedded}) == len(ENGINE_PLUGINS)
    assert len({path.name for path in extracted}) == len(ENGINE_PLUGINS) * (len(ENGINE_ATTACKS) + 1)
    assert dwt_dct_rows["params"].nunique() == 2
    assert not results.duplicated(COMBINATION_KEYS).any()


def test_results_csv_has_18_columns_and_none_row_per_combination(run_workspace: Path) -> None:
    results_file = storage_mgr.results_path(storage_mgr.current_dir(run_workspace))

    results = pd.read_csv(results_file)
    none_rows = results[results["attack"] == metrics.NO_ATTACK]

    assert tuple(results.columns) == storage_mgr.RESULT_COLUMNS
    assert len(results.columns) == 18
    assert list(results.columns[9:13]) == ["psnr", "ssim", "attack_psnr", "attack_ssim"]
    assert len(results) == len(ENGINE_PLUGINS) * (len(ENGINE_ATTACKS) + 1)
    assert len(none_rows) == len(ENGINE_PLUGINS)
    assert none_rows[["plugin", "params"]].drop_duplicates().shape[0] == len(ENGINE_PLUGINS)


def test_attack_quality_compares_embedded_with_attacked_image(run_workspace: Path) -> None:
    session = storage_mgr.current_dir(run_workspace)
    results = storage_mgr.read_results(session)
    none_rows = results[results["attack"] == metrics.NO_ATTACK]
    attacked_rows = results[results["attack"] != metrics.NO_ATTACK]

    assert none_rows[["attack_psnr", "attack_ssim"]].isna().all().all()
    assert len(attacked_rows) == len(ENGINE_PLUGINS) * len(ENGINE_ATTACKS)
    for row in attacked_rows.to_dict("records"):
        embedded_stem = storage_mgr.embedded_stem(row["image"], row["plugin"], json.loads(row["params"]))
        cascade = list(zip(row["attack"].split(storage_mgr.CASCADE_SEPARATOR), json.loads(row["attack_params"])))
        embedded = image_mgr.load_image(session / storage_mgr.EMBEDDED_STAGE / f"{embedded_stem}.png")
        attacked = image_mgr.load_image(session / storage_mgr.ATTACKED_STAGE / f"{storage_mgr.attacked_stem(embedded_stem, cascade)}.png")
        assert row["attack_psnr"] == pytest.approx(metrics.psnr(embedded, attacked))
        assert row["attack_ssim"] == pytest.approx(metrics.ssim(embedded, attacked))
        assert row["attack_psnr"] < row["psnr"] + 20.0


BRANCH_COLUMNS: list[str] = ["image", "plugin", "params"]


def _paradox_rows(results: pd.DataFrame) -> pd.DataFrame:
    """Wiersze z atakiem zaliczone mimo niezaliczonego wiersza ``none`` tej samej gałęzi obraz × wtyczka × params."""
    baseline = results[results["attack"] == metrics.NO_ATTACK].set_index(BRANCH_COLUMNS)["passed"].rename("baseline")
    attacked = results[results["attack"] != metrics.NO_ATTACK].join(baseline, on=BRANCH_COLUMNS)
    return attacked[attacked["passed"].astype(bool) & ~attacked["baseline"].fillna(False).astype(bool)]


def _overwrite_extracted_bits(workspace: Path, attack: str, bits: np.ndarray, profile: payload_mgr.PayloadProfile) -> None:
    marker = f"{storage_mgr.NAME_SEPARATOR}{attack}-"
    (path,) = [path for path in storage_mgr.list_stage_images(storage_mgr.EXTRACTED_STAGE, workspace) if marker in path.stem]
    storage_mgr.write_stage_image(payload_mgr.bits_to_logo(bits, profile), storage_mgr.EXTRACTED_STAGE, path.stem, workspace)


def test_results_have_no_attacked_pass_with_failed_none_row(run_workspace: Path) -> None:
    assert _paradox_rows(storage_mgr.read_results(storage_mgr.current_dir(run_workspace))).empty


def test_evaluate_passes_attacked_row_only_when_none_row_passed(tmp_path: Path) -> None:
    profile = payload_mgr.PROFILES["A"]
    report = engine.run(EXAMPLE_IMAGE, ["lsb"], ["jpeg"], payload_mode="random", workspace=tmp_path)
    expected = payload_mgr.random_bits(EXAMPLE_IMAGE.name, profile)
    damaged = expected.copy()
    damaged[: profile.n_bits * 3 // 100] ^= 1
    _overwrite_extracted_bits(tmp_path, "jpeg", expected, profile)

    _overwrite_extracted_bits(tmp_path, metrics.NO_ATTACK, damaged, profile)
    failed_baseline = engine.evaluate(tmp_path).results.set_index("attack")
    _overwrite_extracted_bits(tmp_path, metrics.NO_ATTACK, expected, profile)
    passed_baseline = engine.evaluate(tmp_path).results.set_index("attack")

    assert report.errors == []
    assert failed_baseline.loc[metrics.NO_ATTACK, "ber"] > metrics.BER_MAX_UNATTACKED
    assert not failed_baseline.loc[metrics.NO_ATTACK, "passed"]
    assert failed_baseline.loc["jpeg", "ber"] == 0.0
    assert failed_baseline.loc["jpeg", "ncc"] == pytest.approx(1.0)
    assert not failed_baseline.loc["jpeg", "passed"]
    assert _paradox_rows(failed_baseline.reset_index()).empty
    assert passed_baseline.loc[metrics.NO_ATTACK, "passed"]
    assert passed_baseline.loc["jpeg", "passed"]


def test_attack_quality_of_cascade_uses_final_image(tmp_path: Path) -> None:
    cascade_request = "jpeg:quality=50+median:kernel=3"
    engine.run(EXAMPLE_IMAGE, ["lsb"], [cascade_request], workspace=tmp_path)
    session = storage_mgr.current_dir(tmp_path)
    row = storage_mgr.read_results(session).query("attack == 'jpeg+median'").iloc[0]
    embedded = image_mgr.load_image(storage_mgr.list_stage_images(storage_mgr.EMBEDDED_STAGE, tmp_path)[0])

    final = attack_mgr.apply_cascade(embedded, engine.resolve_cascades([cascade_request])[0])

    assert row["attack_psnr"] == pytest.approx(metrics.psnr(embedded, final))
    assert row["attack_ssim"] == pytest.approx(metrics.ssim(embedded, final))


def test_new_analysis_keeps_exactly_one_previous_session(tmp_path: Path) -> None:
    for plugin in ("lsb", "dct", "dwt"):
        engine.embed(EXAMPLE_IMAGE, [plugin], workspace=tmp_path)

    previous = storage_mgr.previous_dir(tmp_path)
    assert _manifest_plugin_keys(storage_mgr.current_dir(tmp_path)) == ["dwt_plugin.py"]
    assert _manifest_plugin_keys(previous) == ["dct_plugin.py"]
    assert [path.name.split("__")[1].split("-")[0] for path in (previous / storage_mgr.EMBEDDED_STAGE).iterdir()] == ["dct"]
    assert storage_mgr.list_saved_sessions(tmp_path) == []


def test_empty_current_does_not_overwrite_previous(tmp_path: Path) -> None:
    engine.embed(EXAMPLE_IMAGE, ["lsb"], workspace=tmp_path)
    engine.embed(EXAMPLE_IMAGE, ["dct"], workspace=tmp_path)
    storage_mgr.clear_current(tmp_path)

    engine.embed(EXAMPLE_IMAGE, ["dwt"], workspace=tmp_path)

    assert _manifest_plugin_keys(storage_mgr.previous_dir(tmp_path)) == ["lsb_plugin.py"]


def test_clear_session_moves_current_to_previous_and_restore_undoes_it(tmp_path: Path) -> None:
    engine.embed(EXAMPLE_IMAGE, ["lsb"], workspace=tmp_path)
    engine.embed(EXAMPLE_IMAGE, ["dct"], workspace=tmp_path)
    current = storage_mgr.current_dir(tmp_path)
    cleared_session = _session_files(current)

    moved = storage_mgr.clear_session(tmp_path)
    moved_again = storage_mgr.clear_session(tmp_path)

    assert moved and not moved_again
    assert _session_files(current) == {}
    assert _session_files(storage_mgr.previous_dir(tmp_path)) == cleared_session
    storage_mgr.restore_session(storage_mgr.PREVIOUS_DIR_NAME, tmp_path)
    assert _session_files(current) == cleared_session
    assert _manifest_plugin_keys(current) == ["dct_plugin.py"]


def test_restore_previous_swaps_current_and_previous(tmp_path: Path) -> None:
    engine.run(EXAMPLE_IMAGE, ["lsb"], ENGINE_ATTACKS, workspace=tmp_path)
    current = storage_mgr.current_dir(tmp_path)
    first_session = _session_files(current)
    engine.embed(EXAMPLE_IMAGE, ["dct"], workspace=tmp_path)
    second_session = _session_files(current)

    restored = storage_mgr.restore_session(storage_mgr.PREVIOUS_DIR_NAME, tmp_path)

    assert restored == current
    assert _session_files(current) == first_session
    assert _session_files(storage_mgr.previous_dir(tmp_path)) == second_session
    assert storage_mgr.read_manifest(current)["stages_done"] == list(engine.STAGE_ORDER)
    assert storage_mgr.read_results(current).shape[0] == len(ENGINE_ATTACKS) + 1


def test_restore_saved_session_copies_files_and_moves_current_to_previous(tmp_path: Path) -> None:
    engine.embed(EXAMPLE_IMAGE, ["lsb"], workspace=tmp_path)
    saved = storage_mgr.save_session("pierwsza", workspace=tmp_path)
    saved_files = _session_files(saved)
    engine.embed(EXAMPLE_IMAGE, ["dct"], workspace=tmp_path)
    current_before = _session_files(storage_mgr.current_dir(tmp_path))

    storage_mgr.restore_session("pierwsza", tmp_path)

    assert _session_files(storage_mgr.current_dir(tmp_path)) == saved_files
    assert storage_mgr.read_manifest(storage_mgr.current_dir(tmp_path)) == storage_mgr.read_manifest(saved)
    assert _session_files(storage_mgr.previous_dir(tmp_path)) == current_before
    assert _session_files(saved) == saved_files


def test_restore_saved_session_copy_failure_leaves_slots_unchanged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    engine.embed(EXAMPLE_IMAGE, ["lsb"], workspace=tmp_path)
    storage_mgr.save_session("pierwsza", workspace=tmp_path)
    engine.embed(EXAMPLE_IMAGE, ["dct"], workspace=tmp_path)
    current_before = _session_files(storage_mgr.current_dir(tmp_path))
    previous_before = _session_files(storage_mgr.previous_dir(tmp_path))

    def failing_copytree(*args: Any, **kwargs: Any) -> None:
        raise OSError("Brak miejsca na dysku")

    monkeypatch.setattr(storage_mgr.shutil, "copytree", failing_copytree)
    with pytest.raises(OSError, match="Brak miejsca"):
        storage_mgr.restore_session("pierwsza", tmp_path)

    assert _session_files(storage_mgr.current_dir(tmp_path)) == current_before
    assert _session_files(storage_mgr.previous_dir(tmp_path)) == previous_before
    assert list(tmp_path.glob(f"{storage_mgr.RESTORE_STAGING_PREFIX}*")) == []


def _saved_root_entries(workspace: Path) -> list[str]:
    return sorted(entry.name for entry in (workspace / storage_mgr.SAVED_DIR_NAME).iterdir())


def test_save_session_overwrite_replaces_saved_session_completely(tmp_path: Path) -> None:
    engine.embed(EXAMPLE_IMAGE, ["lsb"], workspace=tmp_path)
    saved = storage_mgr.save_session("pierwsza", workspace=tmp_path)
    (saved / "stray.txt").write_text("pozostałość starej wersji", encoding="utf-8")
    engine.embed(EXAMPLE_IMAGE, ["dct"], workspace=tmp_path)

    with pytest.raises(FileExistsError):
        storage_mgr.save_session("pierwsza", workspace=tmp_path)
    storage_mgr.save_session("pierwsza", workspace=tmp_path, overwrite=True)

    assert _session_files(saved) == _session_files(storage_mgr.current_dir(tmp_path))
    assert not (saved / "stray.txt").exists()
    assert _manifest_plugin_keys(saved) == ["dct_plugin.py"]
    assert _saved_root_entries(tmp_path) == ["pierwsza"]


def test_save_session_copy_failure_keeps_saved_session_without_staging(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    engine.embed(EXAMPLE_IMAGE, ["lsb"], workspace=tmp_path)
    saved = storage_mgr.save_session("pierwsza", workspace=tmp_path)
    saved_before = _session_files(saved)
    engine.embed(EXAMPLE_IMAGE, ["dct"], workspace=tmp_path)

    def copy_manifest_then_fail(source: Path, target: Path, **kwargs: Any) -> None:
        manifest = storage_mgr.manifest_path(Path(source))
        (Path(target) / manifest.name).write_bytes(manifest.read_bytes())
        raise OSError("Brak miejsca na dysku")

    monkeypatch.setattr(storage_mgr.shutil, "copytree", copy_manifest_then_fail)
    with pytest.raises(OSError, match="Brak miejsca"):
        storage_mgr.save_session("pierwsza", workspace=tmp_path, overwrite=True)
    with pytest.raises(OSError, match="Brak miejsca"):
        storage_mgr.save_session("druga", workspace=tmp_path)

    assert _session_files(saved) == saved_before
    assert _saved_root_entries(tmp_path) == ["pierwsza"]
    assert storage_mgr.list_saved_sessions(tmp_path) == ["pierwsza"]


def test_list_saved_sessions_skips_staging_and_reserved_directories(tmp_path: Path) -> None:
    saved_root = tmp_path / storage_mgr.SAVED_DIR_NAME
    for name in (
        "pierwsza",
        f"{storage_mgr.SAVE_STAGING_PREFIX}abc",
        f"{storage_mgr.IMPORT_REPLACED_PREFIX}abc",
        storage_mgr.PREVIOUS_DIR_NAME,
    ):
        (saved_root / name).mkdir(parents=True)

    assert storage_mgr.list_saved_sessions(tmp_path) == ["pierwsza"]


@contextmanager
def _workspace_locked_by_other_thread(workspace: Path) -> Iterator[None]:
    """Blokada ``workspace_lock`` trzymana przez inny wątek (np. druga karta GUI) na czas bloku."""
    acquired, release = threading.Event(), threading.Event()

    def hold_lock() -> None:
        with storage_mgr.workspace_lock(workspace):
            acquired.set()
            release.wait(timeout=60)

    holder = threading.Thread(target=hold_lock)
    holder.start()
    assert acquired.wait(timeout=10)
    try:
        yield
    finally:
        release.set()
        holder.join()


def test_concurrent_slot_operation_is_rejected_without_changes(tmp_path: Path) -> None:
    engine.embed(EXAMPLE_IMAGE, ["lsb"], workspace=tmp_path)
    storage_mgr.save_session("pierwsza", workspace=tmp_path)
    engine.embed(EXAMPLE_IMAGE, ["dct"], workspace=tmp_path)
    current_before = _session_files(storage_mgr.current_dir(tmp_path))
    previous_before = _session_files(storage_mgr.previous_dir(tmp_path))

    with _workspace_locked_by_other_thread(tmp_path):
        with pytest.raises(storage_mgr.WorkspaceBusyError):
            storage_mgr.restore_session("pierwsza", tmp_path)
        with pytest.raises(storage_mgr.WorkspaceBusyError):
            storage_mgr.clear_session(tmp_path)
        with pytest.raises(storage_mgr.WorkspaceBusyError):
            engine.embed(EXAMPLE_IMAGE, ["dwt"], workspace=tmp_path)

    assert _session_files(storage_mgr.current_dir(tmp_path)) == current_before
    assert _session_files(storage_mgr.previous_dir(tmp_path)) == previous_before
    storage_mgr.restore_session("pierwsza", tmp_path)
    assert _session_files(storage_mgr.previous_dir(tmp_path)) == current_before


def test_workspace_lock_is_reentrant_and_released_after_error(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="przerwana"):
        with storage_mgr.workspace_lock(tmp_path), storage_mgr.workspace_lock(tmp_path):
            raise RuntimeError("Operacja przerwana")

    with storage_mgr.workspace_lock(tmp_path):
        assert (tmp_path / storage_mgr.LOCK_NAME).is_file()


def test_cli_reports_busy_workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    engine.embed(EXAMPLE_IMAGE, ["lsb"], workspace=tmp_path)
    storage_mgr.save_session("pierwsza", workspace=tmp_path)
    monkeypatch.setattr(storage_mgr, "restore_session", functools.partial(storage_mgr.restore_session, workspace=tmp_path))

    with _workspace_locked_by_other_thread(tmp_path):
        result = CliRunner().invoke(cli_app.app, ["session", "restore", "pierwsza"])

    assert result.exit_code == 1
    assert "WorkspaceBusyError" in result.output


class StageInterrupted(BaseException):
    """Przerwanie etapu z zewnątrz: jak ``StopException`` Streamlit przy zmianie zakładki albo Ctrl+C w CLI."""


def _interrupt_at(step: int) -> engine.ProgressCallback:
    """Funkcja postępu przerywająca etap, gdy liczba wykonanych jednostek osiągnie ``step``."""

    def on_progress(done: int, total: int) -> None:
        if done >= step:
            raise StageInterrupted

    return on_progress


def _lock_free_for_other_thread(workspace: Path) -> bool:
    """Czy inny wątek (druga karta GUI) może przejąć ``workspace_lock``; w tym samym wątku blokada jest zagnieżdżalna."""
    acquired: list[bool] = []

    def try_lock() -> None:
        try:
            with storage_mgr.workspace_lock(workspace):
                acquired.append(True)
        except storage_mgr.WorkspaceBusyError:
            acquired.append(False)

    worker = threading.Thread(target=try_lock)
    worker.start()
    worker.join()
    return acquired == [True]


def _stages_done(workspace: Path) -> list[str]:
    return storage_mgr.read_manifest(storage_mgr.current_dir(workspace))["stages_done"]


def test_interrupted_attack_leaves_manifest_without_attack_and_later_stages(tmp_path: Path) -> None:
    engine.run(EXAMPLE_IMAGE, ["lsb"], ["jpeg"], workspace=tmp_path)
    session = storage_mgr.current_dir(tmp_path)
    new_attacks = ["jpeg:quality=30", "median:kernel=5"]

    with pytest.raises(StageInterrupted):
        engine.attack(new_attacks, workspace=tmp_path, on_progress=_interrupt_at(1))

    manifest = storage_mgr.read_manifest(session)
    assert manifest["stages_done"] == [engine.STAGE_EMBED]
    assert [cascade[0]["name"] for cascade in manifest["attacks"]] == ["jpeg", "median"]
    assert len(storage_mgr.list_stage_images(storage_mgr.ATTACKED_STAGE, tmp_path)) == 1
    assert not storage_mgr.stage_dir(storage_mgr.EXTRACTED_STAGE, tmp_path).exists()
    assert not storage_mgr.results_path(session).exists()
    assert _lock_free_for_other_thread(tmp_path)

    engine.attack(new_attacks, workspace=tmp_path)
    assert _stages_done(tmp_path) == [engine.STAGE_EMBED, engine.STAGE_ATTACK]


def test_interrupted_extract_and_evaluate_do_not_claim_their_stages(tmp_path: Path) -> None:
    engine.run(EXAMPLE_IMAGE, ["lsb"], ["jpeg", "median"], workspace=tmp_path)
    session = storage_mgr.current_dir(tmp_path)

    with pytest.raises(StageInterrupted):
        engine.extract(workspace=tmp_path, on_progress=_interrupt_at(1))
    assert _stages_done(tmp_path) == [engine.STAGE_EMBED, engine.STAGE_ATTACK]
    assert not storage_mgr.results_path(session).exists()
    assert not storage_mgr.evaluation_incomplete(session)

    with pytest.raises(StageInterrupted):
        engine.extract(workspace=tmp_path, on_evaluate_progress=_interrupt_at(1))
    assert _stages_done(tmp_path) == [engine.STAGE_EMBED, engine.STAGE_ATTACK, engine.STAGE_EXTRACT]
    assert len(storage_mgr.read_results(session)) == 1
    assert storage_mgr.evaluation_incomplete(session)
    assert _lock_free_for_other_thread(tmp_path)

    report = engine.extract(workspace=tmp_path)
    assert len(report.results) == 3
    assert not storage_mgr.evaluation_incomplete(session)
    assert _stages_done(tmp_path)[-1] == engine.STAGE_EVALUATE


def test_interrupted_fpr_stage_of_benchmark_leaves_chain_without_fpr(tmp_path: Path) -> None:
    folder = _image_folder(tmp_path / "images", {"example.png": cv2.imread(str(EXAMPLE_IMAGE))})
    workspace = tmp_path / "workspace"
    total = 1 + 1 + 2 + 1

    with pytest.raises(StageInterrupted):
        engine.benchmark(folder, ["lsb"], ["jpeg"], workspace=workspace, fpr=True, on_progress=_interrupt_at(total))

    session = storage_mgr.current_dir(workspace)
    assert _stages_done(workspace) == list(engine.STAGE_ORDER)
    assert not storage_mgr.fpr_results_path(session).exists()
    assert not storage_mgr.evaluation_incomplete(session)
    assert _lock_free_for_other_thread(workspace)


@pytest.mark.parametrize("payload_mode", [engine.PAYLOAD_RANDOM, engine.PAYLOAD_SIGNATURE])
def test_interrupted_evaluate_fpr_leaves_current_without_manifest_and_keeps_previous(tmp_path: Path, payload_mode: str) -> None:
    workspace = tmp_path / "workspace"
    engine.embed(EXAMPLE_IMAGE, ["lsb"], workspace=workspace)
    first_session = _session_files(storage_mgr.current_dir(workspace))

    with pytest.raises(StageInterrupted):
        engine.evaluate_fpr(
            _clean_folder(tmp_path),
            ["lsb"],
            payload_mode=payload_mode,
            workspace=workspace,
            on_progress=_interrupt_at(1),
            text=SIGNATURE_TEXT,
        )

    session = storage_mgr.current_dir(workspace)
    assert not storage_mgr.manifest_path(session).exists()
    assert not storage_mgr.fpr_results_path(session).exists()
    assert not storage_mgr.signature_results_path(session).exists()
    assert _session_files(storage_mgr.previous_dir(workspace)) == first_session
    assert _lock_free_for_other_thread(workspace)

    engine.embed(EXAMPLE_IMAGE, ["dct"], workspace=workspace)
    assert _session_files(storage_mgr.previous_dir(workspace)) == first_session


def test_run_progress_counts_branches_of_plugin_range_like_benchmark(tmp_path: Path) -> None:
    calls: list[tuple[int, int]] = []
    eval_calls: list[tuple[int, int]] = []

    report = engine.run(
        EXAMPLE_IMAGE,
        [("lsb", {"step": "3..5..1"})],
        ["jpeg"],
        workspace=tmp_path,
        on_progress=lambda done, total: calls.append((done, total)),
        on_evaluate_progress=lambda done, total: eval_calls.append((done, total)),
    )

    branches, cascades = 3, 1
    expected_total = branches + branches * cascades + branches * (cascades + 1)
    expected_eval = branches * (cascades + 1)
    assert report.errors == []
    assert calls[-1] == (expected_total, expected_total)
    assert all(done <= total == expected_total for done, total in calls)
    assert eval_calls == [(step, expected_eval) for step in range(expected_eval + 1)]


def test_cli_report_warns_about_interrupted_evaluation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    engine.run(EXAMPLE_IMAGE, ["lsb"], ["jpeg"], workspace=tmp_path)
    monkeypatch.setattr(storage_mgr, "session_slot_dir", functools.partial(storage_mgr.session_slot_dir, workspace=tmp_path))
    monkeypatch.setattr(cli_app, "console", Console(width=400))
    runner = CliRunner()

    complete = runner.invoke(cli_app.app, ["report"])
    with pytest.raises(StageInterrupted):
        engine.extract(workspace=tmp_path, on_evaluate_progress=_interrupt_at(1))
    incomplete = runner.invoke(cli_app.app, ["report"])

    assert complete.exit_code == 0, complete.output
    assert storage_mgr.EVALUATION_INCOMPLETE_MESSAGE not in complete.output
    assert incomplete.exit_code == 0, incomplete.output
    assert storage_mgr.EVALUATION_INCOMPLETE_MESSAGE in incomplete.output


ANALYSIS_STARTS: dict[str, Callable[..., Any]] = {
    "embed": lambda source, **options: engine.embed(source, ["lsb"], **options),
    "run": lambda source, **options: engine.run(source, ["lsb"], ["jpeg"], **options),
    "benchmark": lambda source, **options: engine.benchmark(source, ["lsb"], ["jpeg"], **options),
    "fpr": lambda source, **options: engine.evaluate_fpr(source, ["lsb"], **options),
}
"""Operacje rozpoczynające nową analizę, czyli przenoszące ``current/`` do ``previous/``."""


def _text_file(path: Path) -> Path:
    """Plik tekstowy pod nazwą obrazu albo logo."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("to nie jest obraz", encoding="utf-8")
    return path


def _workspace_with_two_sessions(workspace: Path) -> Path:
    """``workspace/`` z sesjami w ``current/`` (ziarno ładunku 2) i ``previous/`` (ziarno 1)."""
    for seed in (1, 2):
        engine.embed(EXAMPLE_IMAGE, ["lsb"], payload_mode=engine.PAYLOAD_RANDOM, seed=seed, workspace=workspace)
    return workspace


def _slot_files(workspace: Path) -> tuple[dict[str, bytes], dict[str, bytes]]:
    """Pliki slotów ``current`` i ``previous``."""
    return _session_files(storage_mgr.current_dir(workspace)), _session_files(storage_mgr.previous_dir(workspace))


@pytest.mark.parametrize("start", ANALYSIS_STARTS.values(), ids=list(ANALYSIS_STARTS))
def test_unreadable_input_is_rejected_before_session_slots_change(tmp_path: Path, start: Callable[..., Any]) -> None:
    workspace = _workspace_with_two_sessions(tmp_path / "workspace")
    slots = _slot_files(workspace)
    damaged = _text_file(tmp_path / "uszkodzone" / "zepsuty.png").parent
    readable = _image_folder(tmp_path / "dobre", {"a.png": _random_image((512, 512, 3))})
    logo = _text_file(tmp_path / "zepsute_logo.png")

    with pytest.raises(ValueError, match="zepsuty.png"):
        start(damaged, payload_mode=engine.PAYLOAD_RANDOM, workspace=workspace)
    with pytest.raises(ValueError, match="zepsute_logo.png"):
        start(readable, payload_mode=engine.PAYLOAD_LOGO, logo=logo, workspace=workspace)

    assert _slot_files(workspace) == slots


@pytest.mark.parametrize("slot", [storage_mgr.CURRENT_DIR_NAME, storage_mgr.PREVIOUS_DIR_NAME])
def test_input_from_replaced_session_slot_is_rejected(tmp_path: Path, slot: str) -> None:
    workspace = _workspace_with_two_sessions(tmp_path / "workspace")
    slots = _slot_files(workspace)
    covers = storage_mgr.session_slot_dir(slot, workspace) / storage_mgr.COVER_STAGE

    for start in ANALYSIS_STARTS.values():
        with pytest.raises(ValueError, match=f"w slocie sesji {slot}"):
            start(covers, payload_mode=engine.PAYLOAD_RANDOM, workspace=workspace)
    with pytest.raises(ValueError, match=f"w slocie sesji {slot}"):
        engine.embed(EXAMPLE_IMAGE, ["lsb"], logo=covers / "example.png", workspace=workspace)

    assert _slot_files(workspace) == slots


def test_folder_without_readable_image_names_first_error(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    for name in ("a.png", "b.png"):
        _text_file(tmp_path / "uszkodzone" / name)

    with pytest.raises(ValueError, match="Żadnego z 2 obrazów nie da się wczytać; pierwszy błąd: .*a.png"):
        engine.embed(tmp_path / "uszkodzone", ["lsb"], workspace=workspace)

    assert _slot_files(workspace) == ({}, {})


def test_damaged_image_among_readable_ones_stays_combination_error(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    folder = _image_folder(tmp_path / "mieszane", {"b.png": _random_image((512, 512, 3))})
    _text_file(folder / "a.png")

    embedded = engine.embed(folder, ["lsb"], payload_mode=engine.PAYLOAD_RANDOM, workspace=workspace)
    fpr = engine.evaluate_fpr(folder, ["lsb"], workspace=workspace)

    assert len(embedded.errors) == 1 and "a.png" in embedded.errors[0]
    assert [path.name.startswith("b") for path in embedded.outputs] == [True]
    assert len(fpr.errors) == 1 and "a.png" in fpr.errors[0]
    assert list(storage_mgr.read_fpr_results(storage_mgr.current_dir(workspace))["image"]) == ["b.png"]


def test_attack_and_extract_without_input_images_leave_fpr_session_unchanged(tmp_path: Path) -> None:
    engine.evaluate_fpr(EXAMPLE_IMAGE, ["lsb"], workspace=tmp_path)
    session = _session_files(storage_mgr.current_dir(tmp_path))

    attacked = engine.attack(["jpeg"], tmp_path)
    extracted = engine.extract(tmp_path)

    assert len(attacked.errors) == 1 and storage_mgr.EMBEDDED_STAGE in attacked.errors[0]
    assert len(extracted.errors) == 1 and storage_mgr.ATTACKED_STAGE in extracted.errors[0]
    assert extracted.results is not None and extracted.results.empty
    assert _stages_done(tmp_path) == [engine.STAGE_FPR]
    assert _session_files(storage_mgr.current_dir(tmp_path)) == session


def test_interrupted_manifest_write_keeps_previous_version(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    storage_mgr.write_manifest({"mode": "single"}, tmp_path)
    session = _session_files(storage_mgr.current_dir(tmp_path))

    def write_half(path: Path, data: str, *args: Any, **kwargs: Any) -> NoReturn:
        with path.open("w", encoding="utf-8") as handle:
            handle.write(data[: len(data) // 2])
        raise StageInterrupted

    monkeypatch.setattr(Path, "write_text", write_half)
    with pytest.raises(StageInterrupted):
        storage_mgr.write_manifest({"mode": "benchmark"}, tmp_path)

    assert _session_files(storage_mgr.current_dir(tmp_path)) == session


@pytest.mark.parametrize(("refusals", "replaced"), [(3, True), (storage_mgr.REPLACE_ATTEMPTS, False)])
def test_manifest_replacement_is_retried_while_file_is_open_elsewhere(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, refusals: int, replaced: bool
) -> None:
    storage_mgr.write_manifest({"mode": "single"}, tmp_path)
    replace = os.replace
    attempts: list[int] = []

    def refuse_then_replace(source: Path, target: Path) -> None:
        attempts.append(len(attempts))
        if len(attempts) <= refusals:
            raise PermissionError(13, "Odmowa dostępu", str(target))
        replace(source, target)

    monkeypatch.setattr(os, "replace", refuse_then_replace)
    monkeypatch.setattr(storage_mgr, "REPLACE_RETRY_SECONDS", 0.0)
    if replaced:
        storage_mgr.write_manifest({"mode": "benchmark"}, tmp_path)
    else:
        with pytest.raises(PermissionError):
            storage_mgr.write_manifest({"mode": "benchmark"}, tmp_path)

    session = storage_mgr.current_dir(tmp_path)
    assert storage_mgr.read_manifest(session) == {"mode": "benchmark" if replaced else "single"}
    assert list(_session_files(session)) == [storage_mgr.MANIFEST_NAME]


SESSION_READERS: dict[str, Callable[[Path], Any]] = {
    storage_mgr.MANIFEST_NAME: storage_mgr.read_manifest,
    storage_mgr.RESULTS_NAME: storage_mgr.read_results,
    storage_mgr.FPR_RESULTS_NAME: storage_mgr.read_fpr_results,
    storage_mgr.SIGNATURE_RESULTS_NAME: storage_mgr.read_signature_results,
}
DAMAGED_CONTENTS: dict[str, bytes] = {
    "pusty": b"",
    "zera": bytes(64),
    "uciety": b'{"mode": "sin',
    "obcy": b"[1, 2]\n",
    "nie-utf8": b"\xff\xfe\x00\x81",
}


@pytest.mark.parametrize("content", DAMAGED_CONTENTS.values(), ids=list(DAMAGED_CONTENTS))
@pytest.mark.parametrize("name", SESSION_READERS)
def test_damaged_session_file_is_named_with_way_out(tmp_path: Path, name: str, content: bytes) -> None:
    session = storage_mgr.current_dir(tmp_path)
    session.mkdir()
    (session / name).write_bytes(content)

    with pytest.raises(ValueError) as error:
        SESSION_READERS[name](session)

    message = str(error.value)
    assert name in message and "jest pusty albo uszkodzony" in message
    assert "„Wyczyść bieżącą sesję”" in message and "session clear" in message
    assert storage_mgr.damaged_session_files(session) == {name: message}


def test_damaged_file_message_names_way_out_of_each_slot(tmp_path: Path) -> None:
    hints = {
        (storage_mgr.CURRENT_DIR_NAME, storage_mgr.RESULTS_NAME): "Powtórz etap extract",
        (storage_mgr.PREVIOUS_DIR_NAME, storage_mgr.MANIFEST_NAME): "zastąpi następna analiza",
        ("zapisana", storage_mgr.MANIFEST_NAME): "session delete",
        ("zapisana", storage_mgr.RESULTS_NAME): "Przywróć sesję zapisana do current",
        ("zapisana", storage_mgr.FPR_RESULTS_NAME): "pozostałe pliki sesji są bez zmian",
    }
    for (slot, name), hint in hints.items():
        session = storage_mgr.session_slot_dir(slot, tmp_path)
        session.mkdir(parents=True, exist_ok=True)
        (session / name).write_bytes(b"")
        with pytest.raises(ValueError, match=hint):
            SESSION_READERS[name](session)


def test_damaged_current_session_does_not_replace_previous(tmp_path: Path) -> None:
    workspace = _workspace_with_two_sessions(tmp_path)
    current, previous = storage_mgr.current_dir(workspace), storage_mgr.previous_dir(workspace)
    last_good = _session_files(previous)

    storage_mgr.manifest_path(current).write_bytes(b"")
    assert storage_mgr.clear_session(workspace) is False
    assert _session_files(current) == {} and _session_files(previous) == last_good

    storage_mgr.write_manifest({"mode": "single"}, workspace)
    storage_mgr.manifest_path(current).write_bytes(bytes(64))
    engine.embed(EXAMPLE_IMAGE, ["lsb"], workspace=workspace)
    assert _stages_done(workspace) == [engine.STAGE_EMBED]
    assert _session_files(previous) == last_good


def test_damaged_saved_session_is_listed_and_cannot_be_restored(tmp_path: Path) -> None:
    workspace = _workspace_with_two_sessions(tmp_path)
    for name in ("dobra", "zepsuta"):
        storage_mgr.save_session(name, workspace=workspace)
    storage_mgr.manifest_path(storage_mgr.session_slot_dir("zepsuta", workspace)).write_bytes(b"")
    slots = _slot_files(workspace)

    listed = {slot["slot"]: slot for slot in storage_mgr.session_slots(workspace)}
    with pytest.raises(ValueError, match="Sesji nie da się przywrócić"):
        storage_mgr.restore_session("zepsuta", workspace)

    assert set(listed) >= {storage_mgr.PREVIOUS_DIR_NAME, "dobra", "zepsuta"}
    assert listed["zepsuta"]["manifest"] is None and storage_mgr.MANIFEST_NAME in listed["zepsuta"]["error"]
    assert listed["dobra"]["manifest"]["stages_done"] == [engine.STAGE_EMBED] and listed["dobra"]["error"] is None
    assert _slot_files(workspace) == slots


def test_extract_rebuilds_damaged_results_file(tmp_path: Path) -> None:
    expected = engine.run(EXAMPLE_IMAGE, ["lsb"], ["jpeg"], workspace=tmp_path).results
    results_file = storage_mgr.results_path(storage_mgr.current_dir(tmp_path))
    results_file.write_bytes(b"")

    report = engine.extract(tmp_path)

    assert report.errors == []
    pd.testing.assert_frame_equal(
        _comparable_metrics(storage_mgr.read_results(storage_mgr.current_dir(tmp_path))), _comparable_metrics(expected)
    )


def test_cli_shows_user_text_with_square_brackets_literally(cli_workspace: Path, tmp_path: Path) -> None:
    folder = _image_folder(tmp_path / "obrazy", {"dobry.png": _random_image((512, 512, 3))})
    _text_file(folder / "zly[abc].png")
    runner = CliRunner()

    missing = runner.invoke(cli_app.app, ["embed", str(tmp_path / "plik[abc].png"), "-p", "lsb"])
    markup = runner.invoke(cli_app.app, ["run", str(EXAMPLE_IMAGE), "-p", "lsb", "-a", "jpeg[/]:quality=5"])
    combination = runner.invoke(cli_app.app, ["embed", str(folder), "-p", "lsb"])

    for result, text in ((missing, "plik[abc].png"), (markup, "jpeg[/]"), (combination, "zly[abc].png")):
        assert result.exit_code == 1 and isinstance(result.exception, SystemExit), result.output
        assert text in result.output
    assert "[yellow]" not in combination.output and "[/yellow]" not in combination.output


def test_cli_rejects_text_file_as_image_or_logo_without_changing_slots(cli_workspace: Path, tmp_path: Path) -> None:
    _workspace_with_two_sessions(cli_workspace)
    slots = _slot_files(cli_workspace)
    text_file = _text_file(tmp_path / "LICENSE")
    runner = CliRunner()

    image = runner.invoke(cli_app.app, ["run", str(text_file), "-p", "lsb", "-a", "jpeg"])
    logo = runner.invoke(cli_app.app, ["run", str(EXAMPLE_IMAGE), "-p", "lsb", "--logo", str(text_file)])

    for result in (image, logo):
        assert result.exit_code == 1 and "Błąd (ValueError)" in result.output and "LICENSE" in result.output, result.output
    assert _slot_files(cli_workspace) == slots


def test_cli_report_pdf_to_read_only_file_is_user_error(cli_workspace: Path, tmp_path: Path) -> None:
    engine.run(EXAMPLE_IMAGE, ["lsb"], workspace=cli_workspace)
    pdf = tmp_path / "raport.pdf"
    pdf.write_bytes(b"")
    pdf.chmod(stat.S_IREAD)
    try:
        result = CliRunner().invoke(cli_app.app, ["report", "--pdf", str(pdf)])
    finally:
        pdf.chmod(stat.S_IREAD | stat.S_IWRITE)

    assert result.exit_code == 1 and isinstance(result.exception, SystemExit), result.output
    assert "Błąd (PermissionError)" in result.output and "raport.pdf" in result.output
    assert pdf.read_bytes() == b""


def test_cli_stages_without_input_images_show_no_results_path(cli_workspace: Path) -> None:
    engine.evaluate_fpr(EXAMPLE_IMAGE, ["lsb"], workspace=cli_workspace)
    runner = CliRunner()

    attacked = runner.invoke(cli_app.app, ["attack", "-a", "jpeg"])
    extracted = runner.invoke(cli_app.app, ["extract"])

    assert attacked.exit_code == 1 and extracted.exit_code == 1
    assert "brak obrazów do ataku" in attacked.output and "brak obrazów do ekstrakcji" in extracted.output
    assert storage_mgr.RESULTS_NAME not in extracted.output
    assert _stages_done(cli_workspace) == [engine.STAGE_FPR]


@pytest.mark.parametrize("name", [storage_mgr.MANIFEST_NAME, storage_mgr.RESULTS_NAME])
def test_cli_session_status_reports_damaged_file_and_clear_removes_it(cli_workspace: Path, name: str) -> None:
    engine.run(EXAMPLE_IMAGE, ["lsb"], workspace=cli_workspace)
    engine.run(EXAMPLE_IMAGE, ["lsb"], ["jpeg"], workspace=cli_workspace)
    previous = _session_files(storage_mgr.previous_dir(cli_workspace))
    (storage_mgr.current_dir(cli_workspace) / name).write_bytes(b"")
    runner = CliRunner()

    status = runner.invoke(cli_app.app, ["session", "status"])
    cleared = runner.invoke(cli_app.app, ["session", "clear"])
    healthy = runner.invoke(cli_app.app, ["session", "status"])

    assert status.exit_code == 1 and isinstance(status.exception, SystemExit), status.output
    assert name in status.output and "jest pusty albo uszkodzony" in status.output
    assert storage_mgr.PREVIOUS_DIR_NAME in status.output
    assert cleared.exit_code == 0 and healthy.exit_code == 0, cleared.output + healthy.output
    assert _session_files(storage_mgr.current_dir(cli_workspace)) == {}
    manifest_damaged = name == storage_mgr.MANIFEST_NAME
    assert ("nie miała czytelnego manifest.json" in cleared.output) is manifest_damaged
    assert (_session_files(storage_mgr.previous_dir(cli_workspace)) == previous) is manifest_damaged


def test_reserved_slot_names_cannot_be_saved_sessions(run_workspace: Path) -> None:
    for name in (storage_mgr.CURRENT_DIR_NAME, storage_mgr.PREVIOUS_DIR_NAME):
        with pytest.raises(ValueError, match="zastrzeżona"):
            storage_mgr.save_session(name, workspace=run_workspace)


def test_export_session_as_folder_and_zip(run_workspace: Path, tmp_path: Path) -> None:
    expected = _session_files(storage_mgr.current_dir(run_workspace))
    destination = tmp_path / "eksport"

    folder = storage_mgr.export_session(storage_mgr.CURRENT_DIR_NAME, destination, workspace=run_workspace)
    archive = storage_mgr.export_session(storage_mgr.CURRENT_DIR_NAME, destination, archive=True, workspace=run_workspace)

    assert folder == destination / storage_mgr.CURRENT_DIR_NAME
    assert _session_files(folder) == expected
    assert archive == destination / f"{storage_mgr.CURRENT_DIR_NAME}{storage_mgr.ARCHIVE_SUFFIX}"
    with zipfile.ZipFile(archive) as exported:
        prefix = f"{storage_mgr.CURRENT_DIR_NAME}/"
        assert {name.removeprefix(prefix): exported.read(name) for name in exported.namelist()} == expected
    with pytest.raises(FileExistsError):
        storage_mgr.export_session(storage_mgr.CURRENT_DIR_NAME, destination, workspace=run_workspace)


def test_attack_file_and_extract_file_do_not_change_current(run_workspace: Path, tmp_path: Path) -> None:
    session = storage_mgr.current_dir(run_workspace)
    before = _session_files(session)
    embedded = next(
        path for path in storage_mgr.list_stage_images(storage_mgr.EMBEDDED_STAGE, run_workspace) if "__dct-" in path.name
    )
    results = storage_mgr.read_results(session)
    dct_none_ber = results[(results["plugin"] == "dct") & (results["attack"] == metrics.NO_ATTACK)]["ber"].item()

    attacked = engine.attack_file(embedded, ["jpeg:quality=50", "gaussian_noise"], tmp_path / "ataki", workspace=run_workspace)
    blind = engine.extract_file(attacked.outputs[0], "dct", "A", output=tmp_path / "znaki", workspace=run_workspace)
    with_logo = engine.extract_file(embedded, "dct", "A", logo=EXAMPLE_LOGO, workspace=run_workspace)

    assert attacked.errors == []
    assert [path.name.startswith(f"{embedded.stem}__") for path in attacked.outputs] == [True, True]
    assert all(path.parent == tmp_path / "ataki" and path.is_file() for path in attacked.outputs)
    assert blind.ber is None and blind.ncc is None
    assert blind.output is not None and blind.output.is_file()
    assert with_logo.ber == pytest.approx(dct_none_ber)
    assert with_logo.output is None
    with pytest.raises(ValueError, match="bieżącej sesji"):
        engine.attack_file(embedded, ["jpeg"], session / "obce", workspace=run_workspace)
    assert _session_files(session) == before


def test_import_files_normalizes_images_and_keeps_logo_size(tmp_path: Path) -> None:
    source = image_mgr.save_png(_random_image((600, 900, 3)), tmp_path / "duzy.png")
    workspace = tmp_path / "workspace"

    image = storage_mgr.import_files([source], workspace=workspace)[0]
    logo = storage_mgr.import_files([EXAMPLE_LOGO], logo=True, workspace=workspace)[0]

    assert image.target == storage_mgr.uploads_dir(workspace) / "duzy.png"
    assert image.operation is not None and image.operation.kind == image_mgr.OPERATION_CROP
    np.testing.assert_array_equal(image_mgr.load_original_rgb(image.target), image_mgr.to_cover(image_mgr.load_original_rgb(source)))
    assert logo.target == storage_mgr.payloads_dir(workspace) / "logo.png"
    assert image_mgr.load_original_rgb(logo.target).shape == image_mgr.load_original_rgb(EXAMPLE_LOGO).shape


def test_import_files_rejects_file_that_is_not_an_image(tmp_path: Path) -> None:
    fake_png = tmp_path / "notatka.png"
    fake_png.write_text("to nie jest obraz", encoding="utf-8")
    text_file = tmp_path / "dane.txt"
    text_file.write_text("tekst", encoding="utf-8")
    valid = image_mgr.save_png(_random_image((64, 64, 3)), tmp_path / "poprawny.png")
    workspace = tmp_path / "workspace"

    with pytest.raises(ValueError, match="nie jest obsługiwanym obrazem"):
        storage_mgr.import_files([valid, fake_png], workspace=workspace)
    with pytest.raises(ValueError, match="nieobsługiwane rozszerzenie"):
        storage_mgr.import_files([text_file], workspace=workspace)
    assert not storage_mgr.uploads_dir(workspace).exists()


def test_import_files_with_region_saves_cover_of_fragment(tmp_path: Path) -> None:
    original = _random_image((900, 1200, 3), seed=3)
    source = image_mgr.save_png(original, tmp_path / "zdjecie.png")
    region = image_mgr.CropRegion(x=300, y=100, width=400, height=300)

    imported = storage_mgr.import_files([source], regions=[region], workspace=tmp_path / "workspace")[0]

    np.testing.assert_array_equal(
        image_mgr.load_original_rgb(imported.target), image_mgr.to_cover(original[100:400, 300:700])
    )
    assert imported.operation is not None and imported.operation.region == region
    assert imported.describe().startswith("1200x900 px: obszar 400x300 px (x=300, y=100), powiększenie")


def test_import_files_rejects_region_for_logo_and_mismatched_regions(tmp_path: Path) -> None:
    source = image_mgr.save_png(_random_image((600, 800, 3)), tmp_path / "obraz.png")
    region = image_mgr.CropRegion(x=0, y=0, width=100, height=100)
    workspace = tmp_path / "workspace"

    with pytest.raises(ValueError, match="logo"):
        storage_mgr.import_files([EXAMPLE_LOGO], logo=True, regions=[region], workspace=workspace)
    with pytest.raises(ValueError, match="Liczba obszarów"):
        storage_mgr.import_files([source], regions=[region, None], workspace=workspace)
    with pytest.raises(ValueError, match="mieścić się"):
        storage_mgr.import_files([source], regions=[image_mgr.CropRegion(700, 0, 200, 100)], workspace=workspace)
    assert not storage_mgr.uploads_dir(workspace).exists()


def test_cli_import_region_matches_core_rule(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    original = _random_image((900, 1200, 3), seed=4)
    source = image_mgr.save_png(original, tmp_path / "kadr.png")
    workspace = tmp_path / "workspace"
    monkeypatch.setattr(storage_mgr, "import_files", functools.partial(storage_mgr.import_files, workspace=workspace))
    runner = CliRunner()

    result = runner.invoke(cli_app.app, ["import", str(source), "--region", "100,50,700,600"])
    rejected = runner.invoke(cli_app.app, ["import", str(source), str(EXAMPLE_IMAGE), "--region", "0,0,10,10"])
    malformed = runner.invoke(cli_app.app, ["import", str(source), "--region", "100,50,700"])

    assert result.exit_code == 0, result.output
    np.testing.assert_array_equal(
        image_mgr.load_original_rgb(storage_mgr.uploads_dir(workspace) / "kadr.png"),
        original[94:606, 194:706],
    )
    assert rejected.exit_code != 0 and malformed.exit_code != 0


def _image_folder(folder: Path, images: dict[str, np.ndarray]) -> Path:
    """Folder obrazów z dysku: nazwa pliku → obraz (format według rozszerzenia)."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, image in images.items():
        assert cv2.imwrite(str(folder / name), image)
    return folder


def test_image_scans_skip_subfolder_named_like_image(tmp_path: Path) -> None:
    from training import train_hidden

    folder = _image_folder(tmp_path / "zbior", {"obraz.png": _random_image((64, 64, 3))})
    (folder / "katalog.png").mkdir()

    assert [path.name for path in engine.resolve_images(folder)] == ["obraz.png"]
    assert [path.name for path in train_hidden.list_images(folder)] == ["obraz.png"]


def test_image_lists_share_one_case_insensitive_order(tmp_path: Path) -> None:
    from gui import views as ui

    folder = tmp_path / "zbior"
    folder.mkdir()
    for name in ("b.png", "D.bmp", "a.PNG", "C.jpg", "notatki.txt"):
        (folder / name).write_bytes(b"bez dekodowania")
    (folder / "E.png").mkdir()
    expected = ["a.PNG", "b.png", "C.jpg", "D.bmp"]

    assert [path.name for path in image_mgr.image_files(folder)] == expected
    assert [path.name for path in engine.resolve_images(folder)] == expected
    assert [path.name for path in storage_mgr.scan_import_folder(folder, tmp_path / "workspace").images] == expected
    assert [path.name for path in ui.image_files(folder)] == expected
    assert image_mgr.image_files(tmp_path / "brak") == []


def test_stem_collision_check_ignores_letter_case(tmp_path: Path) -> None:
    folder = tmp_path / "zbior"
    folder.mkdir()
    for name in ("Kot.png", "kot.jpg"):
        (folder / name).write_bytes(b"bez dekodowania")
    workspace = tmp_path / "workspace"

    with pytest.raises(ValueError, match="kolidują w 0_cover/"):
        engine.resolve_images(folder)
    with pytest.raises(ValueError, match="kolidują"):
        storage_mgr.scan_import_folder(folder, workspace)
    with pytest.raises(ValueError, match="kolidują"):
        storage_mgr.import_files(image_mgr.image_files(folder), workspace=workspace)
    assert not storage_mgr.uploads_dir(workspace).exists()


def test_import_folder_normalizes_images_and_skips_subfolders_and_other_files(tmp_path: Path) -> None:
    source = _image_folder(
        tmp_path / "zdjecia",
        {
            "duzy.png": _random_image((600, 900, 3), seed=1),
            "maly.bmp": _random_image((300, 400, 3), seed=2),
            "gotowy.png": _random_image((512, 512, 3), seed=3),
        },
    )
    _image_folder(source / "podfolder", {"ukryty.png": _random_image((64, 64, 3))})
    (source / "notatki.txt").write_text("opis zbioru", encoding="utf-8")
    workspace = tmp_path / "workspace"
    calls: list[tuple[int, int]] = []

    imported = storage_mgr.import_folder(source, workspace=workspace, on_progress=lambda done, total: calls.append((done, total)))

    target = storage_mgr.uploads_dir(workspace) / "zdjecia"
    assert imported.target == target
    assert sorted(path.name for path in target.iterdir()) == ["duzy.png", "gotowy.png", "maly.png"]
    for name in ("duzy.png", "maly.bmp", "gotowy.png"):
        expected = image_mgr.to_cover(image_mgr.load_original_rgb(source / name))
        np.testing.assert_array_equal(image_mgr.load_original_rgb(target / f"{Path(name).stem}.png"), expected)
    assert imported.contents.skipped_folders == ("podfolder",)
    assert imported.contents.skipped_files == ("notatki.txt",)
    assert imported.describe() == "3 obrazów (bez zmian: 1, kadrowanie: 1, powiększenie: 1)"
    assert calls == [(1, 3), (2, 3), (3, 3)]
    assert list(storage_mgr.uploads_dir(workspace).iterdir()) == [target]
    assert [path.name for path in engine.resolve_images(target)] == ["duzy.png", "gotowy.png", "maly.png"]


def test_import_folder_with_unreadable_image_aborts_without_changes(tmp_path: Path) -> None:
    source = _image_folder(tmp_path / "zbior", {"a.png": _random_image((512, 512, 3), seed=4)})
    workspace = tmp_path / "workspace"
    target = storage_mgr.import_folder(source, workspace=workspace).target
    before = _session_files(target)
    _image_folder(source, {"b.png": _random_image((512, 512, 3), seed=5)})
    (source / "zepsuty.png").write_text("to nie jest obraz", encoding="utf-8")
    fresh = _image_folder(tmp_path / "nowy", {"c.png": _random_image((512, 512, 3))})
    (fresh / "zepsuty.png").write_text("to nie jest obraz", encoding="utf-8")

    with pytest.raises(ValueError, match="nie jest obsługiwanym obrazem"):
        storage_mgr.import_folder(source, workspace=workspace)
    with pytest.raises(ValueError, match="nie jest obsługiwanym obrazem"):
        storage_mgr.import_folder(fresh, workspace=workspace)

    assert _session_files(target) == before
    assert list(storage_mgr.uploads_dir(workspace).iterdir()) == [target]


def test_import_folder_replaces_existing_folder_entirely(tmp_path: Path) -> None:
    source = _image_folder(
        tmp_path / "zbior",
        {"a.png": _random_image((512, 512, 3), seed=6), "b.png": _random_image((512, 512, 3), seed=7)},
    )
    workspace = tmp_path / "workspace"
    storage_mgr.import_folder(source, workspace=workspace)
    (source / "b.png").unlink()
    replacement = _random_image((512, 512, 3), seed=8)
    _image_folder(source, {"a.png": replacement})

    target = storage_mgr.import_folder(source, workspace=workspace).target

    assert [path.name for path in target.iterdir()] == ["a.png"]
    np.testing.assert_array_equal(image_mgr.load_image(target / "a.png"), image_mgr.load_image(source / "a.png"))
    assert list(storage_mgr.uploads_dir(workspace).iterdir()) == [target]


def test_import_folder_rejects_invalid_folders(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    without_images = tmp_path / "bez_obrazow"
    without_images.mkdir()
    (without_images / "opis.txt").write_text("brak obrazów", encoding="utf-8")
    colliding = _image_folder(
        tmp_path / "kolizja", {"a.png": _random_image((64, 64, 3)), "a.bmp": _random_image((64, 64, 3))}
    )

    with pytest.raises(ValueError, match="nie zawiera obrazów"):
        storage_mgr.import_folder(without_images, workspace=workspace)
    with pytest.raises(ValueError, match="kolidują"):
        storage_mgr.import_folder(colliding, workspace=workspace)
    with pytest.raises(ValueError, match="nie jest folderem"):
        storage_mgr.import_folder(colliding / "a.png", workspace=workspace)
    with pytest.raises(FileNotFoundError):
        storage_mgr.import_folder(tmp_path / "brak", workspace=workspace)
    assert not storage_mgr.uploads_dir(workspace).exists()


def test_cli_import_folder_and_rejected_combinations(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = _image_folder(tmp_path / "zbior", {"a.png": _random_image((600, 700, 3), seed=9)})
    (source / "notatki.txt").write_text("opis", encoding="utf-8")
    workspace = tmp_path / "workspace"
    monkeypatch.setattr(storage_mgr, "import_folder", functools.partial(storage_mgr.import_folder, workspace=workspace))
    runner = CliRunner()

    result = runner.invoke(cli_app.app, ["import", str(source)])
    with_file = runner.invoke(cli_app.app, ["import", str(source), str(EXAMPLE_IMAGE)])
    with_logo = runner.invoke(cli_app.app, ["import", str(source), "--logo"])
    with_plugin = runner.invoke(cli_app.app, ["import", str(source), "--plugin"])

    assert result.exit_code == 0, result.output
    assert "Pominięto" in result.output and "notatki.txt" in result.output
    assert (storage_mgr.uploads_dir(workspace) / "zbior" / "a.png").is_file()
    assert with_file.exit_code != 0 and with_logo.exit_code != 0 and with_plugin.exit_code != 0


def test_import_files_reports_cloud_placeholder_with_zero_content(tmp_path: Path) -> None:
    placeholder = tmp_path / "_DSC7280.JPG"
    placeholder.write_bytes(bytes(4096))

    with pytest.raises(ValueError, match="nie jest dostępna lokalnie"):
        storage_mgr.import_files([placeholder], workspace=tmp_path / "workspace")


@pytest.mark.skipif(sys.platform != "win32", reason="atrybuty plików zastępczych istnieją tylko na Windows")
def test_load_original_rgb_reports_offline_attribute(tmp_path: Path) -> None:
    offline = tmp_path / "zdjecie.jpg"
    offline.write_bytes(b"\x01\x02 niepobrana zawartosc")
    file_attribute_offline = 0x1000
    assert ctypes.windll.kernel32.SetFileAttributesW(str(offline), file_attribute_offline)

    with pytest.raises(ValueError, match="nie jest dostępna lokalnie"):
        image_mgr.load_original_rgb(offline)


PLUGIN_TEMPLATE = PROJECT_ROOT / "plugins" / "plugin_template.py"
TEMPLATE_KEY = "demo_qim"
TEMPLATE_CAPACITY_HOOK = "    def _block_order(self) -> np.ndarray:\n"
PLUGIN_TEST_GROUPS = {
    test_plugin.GROUP_FILE,
    test_plugin.GROUP_STATIC,
    test_plugin.GROUP_REGISTRY,
    test_plugin.GROUP_CONTRACT,
    test_plugin.GROUP_ENGINE,
}


def _user_plugin_file(folder: Path, key: str = TEMPLATE_KEY, replacements: dict[str, str] | None = None) -> Path:
    """Kopia szablonu jako ``<key>_plugin.py`` z podmianami fragmentów kodu (wtyczka użytkownika w testach)."""
    source = PLUGIN_TEMPLATE.read_text(encoding="utf-8")
    for old, new in (replacements or {}).items():
        assert old in source, old
        source = source.replace(old, new)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{key}{engine.PLUGIN_FILE_SUFFIX}"
    path.write_text(source, encoding="utf-8")
    return path


def test_plugin_template_passes_every_plugin_test(tmp_path: Path) -> None:
    report = test_plugin.run_plugin_tests(_user_plugin_file(tmp_path / "source"), tmp_path / "workspace")

    assert report.passed, [check for check in report.checks if not check.passed]
    assert {check.group.split(",")[0] for check in report.checks} == PLUGIN_TEST_GROUPS
    assert not report.warnings


REJECTED_PLUGINS: dict[str, tuple[str, dict[str, str], str]] = {
    "file_name": ("Demo-QIM", {}, "Nazwa <klucz>_plugin.py"),
    "print": (
        TEMPLATE_KEY,
        {"        self._order = self._block_order()\n": "        self._order = self._block_order()\n        print(self._order)\n"},
        "Brak operacji dyskowych",
    ),
    "import_os": (TEMPLATE_KEY, {"from typing import Any\n": "import os\nfrom typing import Any\n"}, "Importy wyłącznie"),
    "global_rng": (
        TEMPLATE_KEY,
        {"np.random.default_rng(self.seed).permutation(BLOCK_COUNT)": "np.random.permutation(BLOCK_COUNT)"},
        "Losowość wyłącznie",
    ),
    "unknown_profile": (TEMPLATE_KEY, {'["Profile_A", "Profile_B"]': '["Profile_A", "Profile_X"]'}, "supported_profiles"),
    "float_output": (
        TEMPLATE_KEY,
        {"return np.clip(np.round(watermarked), 0, 255).astype(np.uint8)": "return watermarked"},
        "embed() zwraca uint8",
    ),
    "no_param_validation": (
        TEMPLATE_KEY,
        {'        self._require_in_range("delta", delta, MIN_DELTA, MAX_DELTA)\n': ""},
        "__init__() odrzuca delta",
    ),
    "accepts_nan_param": (
        TEMPLATE_KEY,
        {
            '        self._require_in_range("delta", delta, MIN_DELTA, MAX_DELTA)\n': (
                "        if delta < MIN_DELTA or delta > MAX_DELTA:\n"
                '            raise ValueError("delta")\n'
            )
        },
        "__init__() odrzuca delta",
    ),
    "skimage_io": (
        TEMPLATE_KEY,
        {"from typing import Any\n": "from typing import Any\n\nfrom skimage.io import imread\n"},
        "Brak operacji dyskowych",
    ),
    "capacity_differs_from_declared": (
        TEMPLATE_KEY,
        {TEMPLATE_CAPACITY_HOOK: "    def effective_capacity_bits(self) -> int:\n        return BLOCK_COUNT // 2\n\n" + TEMPLATE_CAPACITY_HOOK},
        "effective_capacity_bits() przy domyślnych params",
    ),
    "capacity_not_followed_by_extract": (
        TEMPLATE_KEY,
        {
            "self.effective_capacity_bits()": "BLOCK_COUNT",
            TEMPLATE_CAPACITY_HOOK: (
                "    def effective_capacity_bits(self) -> int:\n"
                "        return BLOCK_COUNT if self.delta == 15.0 else BLOCK_COUNT // 4\n\n"
            ) + TEMPLATE_CAPACITY_HOOK,
        },
        "embed()/extract() zgodne z effective_capacity_bits() dla domyślnych i niestandardowych params",
    ),
    "capacity_overclaimed_for_custom_params": (
        TEMPLATE_KEY,
        {
            "self.effective_capacity_bits()": "self._carried_bits()",
            TEMPLATE_CAPACITY_HOOK: (
                "    def effective_capacity_bits(self) -> int:\n"
                "        return BLOCK_COUNT if self.delta == 15.0 else BLOCK_COUNT // 2\n\n"
                "    def _carried_bits(self) -> int:\n"
                "        return BLOCK_COUNT if self.delta == 15.0 else BLOCK_COUNT // 4\n\n"
            ) + TEMPLATE_CAPACITY_HOOK,
        },
        "embed()/extract() zgodne z effective_capacity_bits()",
    ),
    "unmarked_extraction_divides_by_zero": (
        TEMPLATE_KEY,
        {
            "        readable = min(expected_length, self.effective_capacity_bits())\n": (
                "        readable = min(expected_length, self.effective_capacity_bits())\n"
                "        _ = np.float64(0.0) / np.float64(0.0)\n"
            )
        },
        "extract() obrazu nieznakowanego",
    ),
    "int_param_accepts_float": (
        TEMPLATE_KEY,
        {
            '        self._require_int_in_range("seed", seed, MIN_SEED, MAX_SEED)\n': (
                '        self._require_in_range("seed", seed, MIN_SEED, MAX_SEED)\n'
            )
        },
        "__init__() odrzuca seed",
    ),
    "int_param_accepts_bool": (
        TEMPLATE_KEY,
        {
            '        self._require_int_in_range("seed", seed, MIN_SEED, MAX_SEED)\n': (
                "        if isinstance(seed, float) or not MIN_SEED <= seed <= MAX_SEED:\n"
                '            raise ValueError("seed")\n'
            )
        },
        "__init__() odrzuca seed",
    ),
    "negative_length_clamped": (
        TEMPLATE_KEY,
        {
            "        if expected_length < 0:\n"
            '            raise ValueError(f"expected_length musi być nieujemne, otrzymano: {expected_length}.")\n': (
                "        expected_length = max(expected_length, 0)\n"
            )
        },
        "extract(expected_length=-1) zgłasza ValueError",
    ),
}


def test_invalid_param_values_include_bool_and_non_integer() -> None:
    int_values = test_plugin._invalid_values({"type": "int", "min": 0, "max": 10})
    float_values = test_plugin._invalid_values({"type": "float", "min": 0.0, "max": 1.0})

    assert [value for value in int_values if isinstance(value, bool)] == [True, False]
    assert [value for value in float_values if isinstance(value, bool)] == [True, False]
    assert any(isinstance(value, float) and math.isfinite(value) and 0 <= value <= 10 for value in int_values)


@pytest.mark.parametrize(("key", "replacements", "failed_check"), REJECTED_PLUGINS.values(), ids=list(REJECTED_PLUGINS))
def test_plugin_test_rejects_contract_violation(
    key: str, replacements: dict[str, str], failed_check: str, tmp_path: Path
) -> None:
    plugin = _user_plugin_file(tmp_path / "source", key, replacements)

    report = test_plugin.run_plugin_tests(plugin, tmp_path / "workspace")

    assert not report.passed
    assert any(failed_check in check.name for check in report.checks if not check.passed), report.render()


STATIC_SCAN_CASES: dict[str, tuple[str, bool]] = {
    "skimage_io_imread": ("import skimage.io\nskimage.io.imread('x.png')\n", True),
    "from_skimage_import_io": ("from skimage import io\nio.imread('x.png')\n", True),
    "skimage_attribute_chain": ("import skimage\nskimage.io.imread('x.png')\n", True),
    "scipy_io_alias": ("from scipy import io as sio\nsio.loadmat('x.mat')\n", True),
    "torchvision_io": ("import torchvision.io\n", True),
    "torch_hub": ("import torch\ntorch.hub.load('repo', 'model')\n", True),
    "imageio": ("import imageio\n", True),
    "numpy_load_imported_name": ("from numpy import load\nload('x.npy')\n", True),
    "cv2_imwrite": ("import cv2\ncv2.imwrite('x.png', image)\n", True),
    "ndarray_tofile": ("def dump(array):\n    array.tofile('x.bin')\n", True),
    "self_save_and_load": (
        "class WatermarkPlugin:\n"
        "    def save(self):\n        return 1\n"
        "    def load(self):\n        return 2\n"
        "    def run(self):\n        return self.save() + self.load() + self._codec.load()\n",
        False,
    ),
    "cls_load": ("class WatermarkPlugin:\n    @classmethod\n    def run(cls):\n        return cls.load()\n", False),
    "module_function_named_save": ("def save(value):\n    return value\n\nsave(1)\n", False),
    "computational_submodules": (
        "import scipy.fft\nfrom skimage import filters\nscipy.fft.dct(image)\nfilters.gaussian(image)\n",
        False,
    ),
}


@pytest.mark.parametrize(("source", "flagged"), STATIC_SCAN_CASES.values(), ids=list(STATIC_SCAN_CASES))
def test_static_scan_blocks_io_modules_and_allows_plugin_methods(source: str, flagged: bool) -> None:
    findings = test_plugin.scan_source(ast.parse(source))

    assert bool(findings.calls) is flagged, findings.calls
    assert findings.imports == []


@pytest.mark.parametrize("plugin_key", ["lsb", "dct", "dwt"])
def test_capacity_check_probes_overridden_effective_capacity(plugin_key: str) -> None:
    info = engine.get_plugin(plugin_key)
    report = test_plugin.PluginTestReport(Path(info.path), plugin_key)

    cover = test_plugin.unmarked_covers(info.config)[0]

    test_plugin.check_capacity(report, info.config, info.plugin_class, ["A", "B"], cover)

    assert report.passed, report.render()
    assert "niestandardowych params" in report.checks[-1].name


@pytest.mark.parametrize("plugin_key", ["dwt_dct", "dwt_svd"])
def test_unmarked_extraction_check_follows_blindness(plugin_key: str) -> None:
    info = engine.get_plugin(plugin_key)
    report = test_plugin.PluginTestReport(Path(info.path), plugin_key)
    covers = test_plugin.unmarked_covers(info.config)

    test_plugin.check_unmarked_extraction(report, info.config, info.plugin_class, ["A", "B"], covers)

    assert report.passed, report.render()
    assert ("z innym nośnikiem" in report.checks[-1].name) is not info.is_blind
    assert not np.array_equal(*covers)


def test_is_builtin_plugin_only_for_files_in_plugin_subfolders(tmp_path: Path) -> None:
    assert engine.is_builtin_plugin(PROJECT_ROOT / "plugins" / "classic" / "dct_plugin.py")
    assert not engine.is_builtin_plugin(PLUGIN_TEMPLATE)
    assert not engine.is_builtin_plugin(storage_mgr.plugins_dir(tmp_path) / "dct_plugin.py")
    assert not engine.is_builtin_plugin(tmp_path / "plugins" / "classic" / "dct_plugin.py")


@pytest.fixture(scope="module")
def template_plugin() -> BasePlugin:
    return contract_test.load_plugin_module(PLUGIN_TEMPLATE).WatermarkPlugin()


@pytest.mark.parametrize(
    "value", [True, np.bool_(False), math.nan, math.inf, -math.inf, "5", None, 0.5, 10.5, 2**1100]
)
def test_require_in_range_rejects_bool_non_finite_and_out_of_range(value: object) -> None:
    with pytest.raises(ValueError):
        BasePlugin._require_in_range("p", value, 1, 10)


@pytest.mark.parametrize("value", [1, 10, 5.5, np.int64(3), np.float64(2.5)])
def test_require_in_range_accepts_finite_numbers_in_closed_range(value: object) -> None:
    BasePlugin._require_in_range("p", value, 1, 10)


@pytest.mark.parametrize(
    "value", [True, np.bool_(False), 5.5, 7.0, np.float64(3.0), math.nan, math.inf, "5", None, 0, 11, 2**1100]
)
def test_require_int_in_range_rejects_bool_float_and_out_of_range(value: object) -> None:
    with pytest.raises(ValueError):
        BasePlugin._require_int_in_range("p", value, 1, 10)


@pytest.mark.parametrize("value", [1, 10, 7, np.int64(3), np.int32(10), np.uint8(1)])
def test_require_int_in_range_accepts_integers_in_closed_range(value: object) -> None:
    BasePlugin._require_int_in_range("p", value, 1, 10)


def test_require_choice_rejects_values_outside_choices() -> None:
    BasePlugin._require_choice("wavelet", "db5", ("haar", "db5"))
    for value in ("db4", None, True):
        with pytest.raises(ValueError):
            BasePlugin._require_choice("wavelet", value, ("haar", "db5"))


@pytest.mark.parametrize(
    ("image", "error"),
    [
        (np.zeros((512, 512)).tolist(), TypeError),
        (np.zeros((512, 512), dtype=np.float64), ValueError),
        (np.zeros((512, 512, 3), dtype=np.uint8), ValueError),
        (np.zeros((256, 256), dtype=np.uint8), ValueError),
    ],
    ids=["list", "float64", "rgb-for-luminance-plugin", "256x256"],
)
def test_validate_image_raises_type_error_only_for_non_arrays(
    template_plugin: BasePlugin, image: object, error: type[Exception]
) -> None:
    with pytest.raises(error):
        template_plugin._validate_image(image)


@pytest.mark.parametrize(
    ("payload", "error"),
    [
        ([0, 1, 1], TypeError),
        (np.array([0, 1, 1], dtype=np.int64), ValueError),
        (np.zeros((2, 4), dtype=np.uint8), ValueError),
        (np.array([0, 2], dtype=np.uint8), ValueError),
    ],
    ids=["list", "int64", "2d", "bit-2"],
)
def test_validate_payload_raises_type_error_only_for_non_arrays(
    template_plugin: BasePlugin, payload: object, error: type[Exception]
) -> None:
    with pytest.raises(error):
        template_plugin._validate_payload(payload)


def test_validate_payload_returns_copy(template_plugin: BasePlugin) -> None:
    payload = np.array([0, 1, 1, 0], dtype=np.uint8)

    bits = template_plugin._validate_payload(payload)
    bits[:] = 1

    assert payload.tolist() == [0, 1, 1, 0]


def test_validate_image_shape_follows_declared_colorspace(tmp_path: Path) -> None:
    rgb_copy = _user_plugin_file(tmp_path, "rgb_qim", {'"supported_colorspaces": ["Grayscale"]': '"supported_colorspaces": ["RGB"]'})
    plugin = contract_test.load_plugin_module(rgb_copy).WatermarkPlugin()

    plugin._validate_image(np.zeros((512, 512, 3), dtype=np.uint8))
    with pytest.raises(ValueError):
        plugin._validate_image(np.zeros((512, 512), dtype=np.uint8))


CLASSIC_PLUGIN_KEYS: tuple[str, ...] = ("lsb", "dct", "dwt", "dwt_dct", "dwt_svd")
BASE_VALIDATION_HELPERS: frozenset[str] = frozenset(
    {"_validate_image", "_validate_payload", "_require_in_range", "_require_int_in_range", "_require_choice"}
)
NON_INTEGER_OFFSET = 0.5


@pytest.mark.parametrize("plugin_key", CLASSIC_PLUGIN_KEYS)
def test_classic_plugins_inherit_base_validation_helpers(plugin_key: str) -> None:
    plugin_class = engine.get_plugin(plugin_key).plugin_class

    assert not BASE_VALIDATION_HELPERS & set(vars(plugin_class))


def _int_params(config: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {name: spec for name, spec in config["params"].items() if spec["type"] == "int"}


def _non_integer_rejections(plugin_class: type[BasePlugin], config: dict[str, Any]) -> dict[str, str]:
    """Typ wyjątku ``__init__()`` dla każdego parametru ``int`` podanego jako ``min + 0,5``."""
    outcomes: dict[str, str] = {}
    for name, spec in _int_params(config).items():
        try:
            plugin_class(**{name: spec["min"] + NON_INTEGER_OFFSET})
        except Exception as error:
            outcomes[name] = type(error).__name__
        else:
            outcomes[name] = "przyjęto"
    return outcomes


@pytest.mark.parametrize("plugin_key", CLASSIC_PLUGIN_KEYS)
def test_classic_plugins_reject_non_integer_int_params(plugin_key: str) -> None:
    info = engine.get_plugin(plugin_key)

    outcomes = _non_integer_rejections(info.plugin_class, dict(info.config))

    assert outcomes
    assert set(outcomes.values()) == {"ValueError"}, outcomes


def test_template_rejects_non_integer_seed() -> None:
    module = contract_test.load_plugin_module(PLUGIN_TEMPLATE)

    assert _non_integer_rejections(module.WatermarkPlugin, module.PLUGIN_CONFIG) == {"seed": "ValueError"}


@pytest.mark.parametrize("plugin_key", CLASSIC_PLUGIN_KEYS)
@pytest.mark.parametrize(
    ("image", "payload", "error"),
    [
        (np.zeros((512, 512)).tolist(), None, TypeError),
        (np.zeros((512, 512), dtype=np.float64), None, ValueError),
        (np.zeros((512, 512, 3), dtype=np.uint8), None, ValueError),
        (None, [0, 1, 1], TypeError),
        (None, np.array([0, 1, 1], dtype=np.int64), ValueError),
        (None, np.zeros((2, 4), dtype=np.uint8), ValueError),
        (None, np.array([0, 2], dtype=np.uint8), ValueError),
    ],
    ids=["image-list", "image-float64", "image-rgb", "payload-list", "payload-int64", "payload-2d", "payload-bit-2"],
)
def test_classic_plugins_embed_raise_unified_errors(
    plugin_key: str, image: object, payload: object, error: type[Exception]
) -> None:
    plugin = engine.get_plugin(plugin_key).plugin_class()
    cover = _random_image((512, 512)) if image is None else image
    bits = np.array([0, 1, 1, 0], dtype=np.uint8) if payload is None else payload

    with pytest.raises(error):
        plugin.embed(cover, bits)


@pytest.mark.parametrize("plugin_key", CLASSIC_PLUGIN_KEYS)
def test_classic_plugins_extract_raise_unified_errors(plugin_key: str) -> None:
    plugin = engine.get_plugin(plugin_key).plugin_class()
    reference = _random_image((512, 512))

    with pytest.raises(TypeError):
        plugin.extract(reference.tolist(), 8, reference)
    with pytest.raises(ValueError):
        plugin.extract(reference.astype(np.float64), 8, reference)


def test_non_blind_classic_plugin_validates_reference_image() -> None:
    plugin = engine.get_plugin("dwt_dct").plugin_class()
    image = _random_image((512, 512))

    with pytest.raises(TypeError, match="reference_image"):
        plugin.extract(image, 8, image.tolist())
    with pytest.raises(ValueError, match="reference_image"):
        plugin.extract(image, 8, image.astype(np.float64))


def _out_of_range_values(spec: dict[str, Any]) -> list[Any]:
    if spec["type"] == "int":
        return [spec["min"] - 1, spec["max"] + 1, True]
    return [float(np.nextafter(spec["min"], -math.inf)), float(np.nextafter(spec["max"], math.inf)), math.nan, True]


@pytest.mark.parametrize("plugin_key", CLASSIC_PLUGIN_KEYS)
def test_classic_plugin_init_bounds_are_declared_params(plugin_key: str) -> None:
    info = engine.get_plugin(plugin_key)
    ranged = {name: spec for name, spec in info.config["params"].items() if "min" in spec}

    assert ranged
    for name, spec in ranged.items():
        info.plugin_class(**{name: spec["min"]})
        info.plugin_class(**{name: spec["max"]})
        for value in _out_of_range_values(spec):
            with pytest.raises(ValueError, match=name):
                info.plugin_class(**{name: value})


@pytest.mark.parametrize("plugin_key", ["dwt", "dwt_dct"])
def test_classic_plugin_init_choices_are_declared_params(plugin_key: str) -> None:
    info = engine.get_plugin(plugin_key)
    chosen = {name: spec for name, spec in info.config["params"].items() if "choices" in spec}

    assert chosen
    for name, spec in chosen.items():
        for value in spec["choices"]:
            info.plugin_class(**{name: value})
        with pytest.raises(ValueError, match=name):
            info.plugin_class(**{name: "unknown"})


def test_dwt_svd_quantization_raises_nodes_below_second_singular_value_by_delta() -> None:
    plugin = engine.get_plugin("dwt_svd").plugin_class(delta=52.0)
    largest = np.array([0.0, 5.0, 5.0, 30.0, 60.0])
    second = np.array([0.0, 3.0, 3.0, 29.0, 10.0])
    bits = np.array([0, 0, 1, 1, 0], dtype=np.uint8)

    quantized = plugin._quantize_largest(largest, second, bits)

    assert quantized.tolist() == [0.0, 52.0, 26.0, 78.0, 52.0]
    assert (quantized >= second).all()
    assert plugin._decode_largest(quantized).tolist() == bits.tolist()


def test_dwt_svd_leaves_zero_blocks_unchanged_for_bit_zero() -> None:
    plugin = engine.get_plugin("dwt_svd").plugin_class()
    black = np.zeros((512, 512), dtype=np.uint8)
    zeros = np.zeros(1024, dtype=np.uint8)
    ones = np.ones(1024, dtype=np.uint8)

    assert np.array_equal(plugin.embed(black, zeros), black)
    assert np.array_equal(plugin.extract(black, 1024), zeros)
    assert np.array_equal(plugin.extract(plugin.embed(black, ones), 1024), ones)


def test_install_plugin_accepts_template_and_engine_runs_it_from_session(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"

    report = engine.install_plugin(_user_plugin_file(tmp_path / "source"), workspace)
    info = engine.discover_plugins(workspace)[TEMPLATE_KEY]
    pipeline = engine.run(EXAMPLE_IMAGE, [TEMPLATE_KEY], ENGINE_ATTACKS, workspace=workspace)
    extracted_again = engine.extract(workspace=workspace)

    assert report.passed and not report.failed_checks
    assert report.installed == storage_mgr.plugins_dir(workspace) / f"{TEMPLATE_KEY}{engine.PLUGIN_FILE_SUFFIX}"
    assert info.user and info.config["name"] == "QIM"
    assert not pipeline.errors and not extracted_again.errors
    assert list(pipeline.results["attack"]) == ["none", "jpeg"]
    assert _manifest_plugin_keys(storage_mgr.current_dir(workspace)) == [report.installed.name]


def test_install_plugin_rejection_writes_no_file(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    plugin = _user_plugin_file(tmp_path / "source", replacements=REJECTED_PLUGINS["print"][1])

    report = engine.install_plugin(plugin, workspace)

    assert not report.passed and report.installed is None
    assert [check.group for check in report.failed_checks] == [test_plugin.GROUP_STATIC]
    assert not list(storage_mgr.plugins_dir(workspace).glob(f"*{engine.PLUGIN_FILE_SUFFIX}"))


def test_install_plugin_with_same_key_updates_user_plugin(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    engine.install_plugin(_user_plugin_file(tmp_path / "first"), workspace)
    assert engine.discover_plugins(workspace)[TEMPLATE_KEY].default_params()["delta"] == 15.0

    updated = _user_plugin_file(
        tmp_path / "second",
        replacements={
            '"name": "QIM"': '"name": "DCT-RDH"',
            '"default": 15.0': '"default": 9.5',
            "delta: float = 15.0": "delta: float = 9.5",
        },
    )
    report = engine.install_plugin(updated, workspace)

    assert report.passed
    assert engine.discover_plugins(workspace)[TEMPLATE_KEY].default_params()["delta"] == 9.5
    assert report_mgr.plugin_name(TEMPLATE_KEY, workspace) == f"DCT-RDH ({TEMPLATE_KEY})"


def test_install_plugin_resolves_builtin_key_and_name_conflicts(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    first_source = _user_plugin_file(tmp_path / "first", "dct", {'"name": "QIM"': '"name": "dct-rdh"'})
    second_source = _user_plugin_file(tmp_path / "second", "dct", {'"name": "QIM"': '"name": "DCT-RDH"'})

    first = engine.install_plugin(first_source, workspace)
    second = engine.install_plugin(second_source, workspace)
    discovered = engine.discover_plugins(workspace)
    pipeline = engine.run(EXAMPLE_IMAGE, [first.key], ENGINE_ATTACKS, workspace=workspace)

    assert first.passed and first.key == "dct_2"
    assert first.installed == storage_mgr.plugins_dir(workspace) / "dct_2_plugin.py"
    assert any("dct_2" in warning for warning in first.warnings)
    assert any("dct-rdh (dct_2)" in warning for warning in first.warnings)
    assert second.passed and second.key == "dct_3"
    assert second.installed == storage_mgr.plugins_dir(workspace) / "dct_3_plugin.py"
    assert not discovered["dct"].user and discovered["dct"].display_name == "DCT-RDH"
    assert discovered["dct_2"].user and discovered["dct_2"].display_name == "dct-rdh (dct_2)"
    assert discovered["dct_3"].user and discovered["dct_3"].display_name == "DCT-RDH (dct_3)"
    assert report_mgr.plugin_name("dct", workspace) == "DCT-RDH"
    assert report_mgr.plugin_name("dct_2", workspace) == "dct-rdh (dct_2)"
    assert report_mgr.plugin_name("dct_3", workspace) == "DCT-RDH (dct_3)"
    assert not pipeline.errors and list(pipeline.results["attack"]) == ["none", "jpeg"]


def test_discover_plugins_disambiguates_duplicate_user_plugin_names(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    _user_plugin_file(storage_mgr.plugins_dir(workspace), "alpha_qim")
    _user_plugin_file(storage_mgr.plugins_dir(workspace), "beta_qim")

    discovered = engine.discover_plugins(workspace)

    assert discovered["alpha_qim"].display_name == "QIM (alpha_qim)"
    assert discovered["beta_qim"].display_name == "QIM (beta_qim)"
    assert report_mgr.plugin_name("alpha_qim", workspace) == "QIM (alpha_qim)"
    assert report_mgr.plugin_name("beta_qim", workspace) == "QIM (beta_qim)"


def test_plugin_info_is_visible_only_for_visible_flag_true(tmp_path: Path) -> None:
    plugins = storage_mgr.plugins_dir(tmp_path / "workspace")
    gpu_flag = '    "requires_gpu": False,\n'
    _user_plugin_file(plugins)
    _user_plugin_file(plugins, "visible_qim", {gpu_flag: f'{gpu_flag}    "visible": True,\n'})
    _user_plugin_file(plugins, "text_flag_qim", {gpu_flag: f'{gpu_flag}    "visible": "tak",\n'})

    discovered = engine.discover_plugins(tmp_path / "workspace")

    assert engine.VISIBLE_CONFIG_KEY not in discovered[TEMPLATE_KEY].config
    assert discovered[TEMPLATE_KEY].is_visible is False
    assert not any(info.is_visible for info in discovered.values() if not info.user)
    assert discovered["visible_qim"].is_visible is True
    assert discovered["text_flag_qim"].is_visible is False
    assert contract_test.config_value_problems(dict(discovered[TEMPLATE_KEY].config)) == []
    assert contract_test.config_value_problems(dict(discovered["visible_qim"].config)) == []
    assert contract_test.config_value_problems(dict(discovered["text_flag_qim"].config)) == [
        "visible='tak': opcjonalny klucz wymaga wartości bool"
    ]


def test_remove_plugin_deletes_only_user_plugins(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    engine.install_plugin(_user_plugin_file(tmp_path / "source"), workspace)

    removed = engine.remove_plugin(TEMPLATE_KEY, workspace)

    assert not removed.exists()
    assert TEMPLATE_KEY not in engine.plugin_keys(workspace)
    with pytest.raises(ValueError):
        engine.remove_plugin("dct", workspace)
    with pytest.raises(KeyError):
        engine.remove_plugin(TEMPLATE_KEY, workspace)


def test_discover_plugins_skips_user_plugin_with_builtin_key(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    _user_plugin_file(storage_mgr.plugins_dir(workspace), "dct")

    discovered = engine.discover_plugins(workspace)

    assert not discovered["dct"].user
    assert "powtarza się" in storage_mgr.errors_log_path(workspace).read_text(encoding="utf-8")


def test_get_plugin_prefers_builtin_plugin_over_user_duplicate_like_discover(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    _user_plugin_file(storage_mgr.plugins_dir(workspace), "dct")

    info = engine.get_plugin("dct", workspace)
    entry = engine.resolve_plugins(["dct"], payload_mgr.get_profile("A"), workspace)[0]

    assert not info.user and not entry.info.user
    assert info.path == engine.discover_plugins(workspace)["dct"].path
    assert "powtarza się" in storage_mgr.errors_log_path(workspace).read_text(encoding="utf-8")


def test_plugin_without_requires_gpu_is_skipped(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    _user_plugin_file(storage_mgr.plugins_dir(workspace), replacements={'    "requires_gpu": False,\n': ""})

    assert "requires_gpu" in engine.REQUIRED_CONFIG_KEYS
    assert TEMPLATE_KEY not in engine.discover_plugins(workspace)
    assert "requires_gpu" in storage_mgr.errors_log_path(workspace).read_text(encoding="utf-8")


def test_cli_import_plugin_and_remove(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    workspace = tmp_path / "workspace"
    monkeypatch.setattr(engine, "install_plugin", functools.partial(engine.install_plugin, workspace=workspace))
    monkeypatch.setattr(engine, "remove_plugin", functools.partial(engine.remove_plugin, workspace=workspace))
    runner = CliRunner()
    accepted = _user_plugin_file(tmp_path / "source")
    rejected = _user_plugin_file(tmp_path / "bad", "bad_qim", REJECTED_PLUGINS["print"][1])

    imported = runner.invoke(cli_app.app, ["import", "--plugin", str(accepted)])
    refused = runner.invoke(cli_app.app, ["import", "--plugin", str(rejected)])
    removed = runner.invoke(cli_app.app, ["plugins", "--remove", TEMPLATE_KEY])

    assert imported.exit_code == 0, imported.output
    assert refused.exit_code == 1 and "Odrzucono" in refused.output
    assert "agents/" not in refused.output and "plugin_template.py" in refused.output
    assert removed.exit_code == 0, removed.output
    assert not list(storage_mgr.plugins_dir(workspace).glob(f"*{engine.PLUGIN_FILE_SUFFIX}"))


def _table_cells(line: str) -> list[str]:
    """Komórki wiersza tabeli ``rich`` rozdzielone pionową kreską."""
    return [cell.strip() for cell in line.strip().strip("│").split("│")]


def test_cli_plugins_table_marks_visible_watermark_plugins(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    workspace = tmp_path / "workspace"
    _user_plugin_file(
        storage_mgr.plugins_dir(workspace),
        replacements={'    "is_blind": True,\n': f'    "is_blind": True,\n    "{engine.VISIBLE_CONFIG_KEY}": True,\n'},
    )
    monkeypatch.setattr(engine, "discover_plugins", functools.partial(engine.discover_plugins, workspace=workspace))
    monkeypatch.setattr(cli_app, "console", Console(width=400))

    listed = CliRunner().invoke(cli_app.app, ["plugins"])

    assert listed.exit_code == 0, listed.output
    lines = listed.output.splitlines()
    header = _table_cells(next(line for line in lines if "widoczny" in line))
    visible_column = header.index("widoczny")
    rows = {cells[0]: cells for cells in map(_table_cells, lines) if len(cells) == len(header)}
    assert rows[TEMPLATE_KEY][visible_column] == "tak"
    assert all(rows[key][visible_column] == "nie" for key in ("lsb", "dct", "dwt", "dwt_dct", "dwt_svd", "hidden"))


DWT_PLUGIN_FILE = PROJECT_ROOT / "plugins" / "classic" / "dwt_plugin.py"


@pytest.mark.parametrize("profile_name", ["A", "B"])
def test_contract_test_payload_bits_are_identical_to_payload_mgr(profile_name: str, tmp_path: Path) -> None:
    unicode_logo = tmp_path / "logo_zażółć_gęślą.png"
    unicode_logo.write_bytes(EXAMPLE_LOGO.read_bytes())
    expected = payload_mgr.logo_to_bits(payload_mgr.load_logo(EXAMPLE_LOGO), payload_mgr.PROFILES[profile_name])

    for logo in (EXAMPLE_LOGO, unicode_logo):
        assert np.array_equal(contract_test.build_payload_bits(logo, contract_test.PROFILES[profile_name]), expected)


def test_contract_test_metrics_match_core_on_effective_capacity() -> None:
    profile = payload_mgr.PROFILES["B"]
    plugin = engine.get_plugin("dwt").plugin_class(level=4)
    cover = image_mgr.load_image(EXAMPLE_IMAGE)
    y_channel, _ = image_mgr.split_luminance(cover)
    payload = payload_mgr.logo_to_bits(payload_mgr.load_logo(EXAMPLE_LOGO), profile)
    marked = plugin.embed(y_channel, payload)
    marked_rgb = image_mgr.replace_luminance(cover, marked)
    extracted = plugin.extract(marked, expected_length=profile.n_bits)
    capacity = plugin.effective_capacity_bits()

    report = contract_test.verify_plugin(
        contract_test.parse_args(["--plugin", str(DWT_PLUGIN_FILE), "--profile", "B", "--param", "level=4"])
    )
    reported = dict(report.metrics)

    assert report.passed, report.render()
    assert capacity < profile.n_bits
    assert reported["PSNR (RGB) [dB]"] == f"{metrics.psnr(cover, marked_rgb):.2f}"
    assert reported["SSIM (RGB)"] == f"{metrics.ssim(cover, marked_rgb):.4f}"
    assert reported["BER (bez ataku)"] == f"{metrics.ber(payload[:capacity], extracted[:capacity]):.6f} na {capacity} bitach"
    assert reported["NCC (bez ataku)"] == f"{metrics.ncc(payload[:capacity], extracted[:capacity]):.6f}"


STATEFUL_LSB_PLUGIN_SOURCE = '''"""Wtyczka testowa: LSB, której extract() odczytuje ładunek zapamiętany w embed()."""

import numpy as np

from plugins.classic.lsb_plugin import PLUGIN_CONFIG
from plugins.classic.lsb_plugin import WatermarkPlugin as LsbPlugin


class WatermarkPlugin(LsbPlugin):
    def embed(self, image: np.ndarray, payload_bits: np.ndarray) -> np.ndarray:
        self.remembered_bits = payload_bits.copy()
        return super().embed(image, payload_bits)

    def extract(self, watermarked_image, expected_length=1024, reference_image=None):
        {extract_body}
'''
STATELESS_EXTRACTION_CHECK_PREFIX = "Ekstrakcja bez stanu z embed()"


@pytest.mark.parametrize(
    ("extract_body", "detail_start"),
    [
        ("return self.remembered_bits[:expected_length].copy()", "zgłoszono AttributeError"),
        (
            "return getattr(self, 'remembered_bits', np.zeros(expected_length, dtype=np.uint8))[:expected_length].copy()",
            "inne bity",
        ),
    ],
)
def test_contract_test_stateless_extraction_uses_instance_that_never_embedded(
    extract_body: str, detail_start: str, tmp_path: Path
) -> None:
    plugin_file = tmp_path / "stateful_lsb_plugin.py"
    plugin_file.write_text(STATEFUL_LSB_PLUGIN_SOURCE.format(extract_body=extract_body), encoding="utf-8")

    report = contract_test.verify_plugin(contract_test.parse_args(["--plugin", str(plugin_file), "--profile", "A"]))
    checks = {name: (passed, detail) for name, passed, detail in report.checks}
    stateless_passed, stateless_detail = next(
        value for name, value in checks.items() if name.startswith(STATELESS_EXTRACTION_CHECK_PREFIX)
    )

    assert checks["Determinizm embed()"] == (True, "")
    assert not stateless_passed
    assert stateless_detail.startswith(detail_start)
    assert not report.passed


def test_contract_test_luminance_psnr_of_identical_channels_is_infinite(example_cover: np.ndarray) -> None:
    y_channel, _ = image_mgr.split_luminance(example_cover)

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert contract_test.luminance_psnr(y_channel, y_channel.copy()) == math.inf


def test_contract_test_param_overrides_use_engine_validation() -> None:
    info = engine.get_plugin("dct")

    assert contract_test.parse_param_overrides(["quant_scale=0.5"], info) == {"quant_scale": 0.5}
    with pytest.raises(ValueError, match="skończoną"):
        contract_test.parse_param_overrides(["quant_scale=nan"], info)
    with pytest.raises(ValueError, match="NAZWA=WARTOSC"):
        contract_test.parse_param_overrides(["quant_scale"], info)
    with pytest.raises(KeyError):
        contract_test.parse_param_overrides(["unknown=1"], info)


def test_plugin_and_attack_specs_round_trip_between_cli_and_gui() -> None:
    windows_path = "D:/wtyczki/dct_plugin.py"
    cascade = [("jpeg", {"quality": 50}), ("rotation", {"angle": 10.0, "oracle_resync": True})]
    attack_text = engine.format_attack_spec(cascade)

    assert engine.parse_plugin_spec("dct") == ("dct", {})
    assert engine.parse_plugin_spec("dct:quant_scale=0.5..1.5..0.25, seed=7") == (
        "dct",
        {"quant_scale": "0.5..1.5..0.25", "seed": "7"},
    )
    assert engine.parse_plugin_spec(windows_path) == (windows_path, {})
    assert engine.parse_plugin_spec(f"{windows_path}:quant_scale=1.0") == (windows_path, {"quant_scale": "1.0"})
    with pytest.raises(ValueError, match="nazwa=wartość"):
        engine.parse_plugin_spec("dct:quant_scale=1.0,seed")
    assert engine.format_plugin_spec("dct", {"quant_scale": "0.5..1.5..0.25", "seed": 7}) == (
        "dct:quant_scale=0.5..1.5..0.25,seed=7"
    )
    assert engine.format_plugin_spec("lsb", {}) == "lsb"
    assert attack_text == "jpeg:quality=50+rotation:angle=10.0,oracle_resync=True"
    assert engine.resolve_cascades([attack_text]) == engine.resolve_cascades([cascade])
    assert engine.format_attack_spec([]) == metrics.NO_ATTACK
    assert engine.parse_attack_spec(metrics.NO_ATTACK) == []


def test_display_and_project_paths_are_shared_by_core_and_gui(tmp_path: Path) -> None:
    from gui import views as ui

    outside = tmp_path / "logo.png"

    assert storage_mgr.display_path(EXAMPLE_LOGO) == "src/logo.png"
    assert storage_mgr.project_path("src/logo.png") == EXAMPLE_LOGO
    assert storage_mgr.display_path(outside) == outside.resolve().as_posix()
    assert storage_mgr.project_path(storage_mgr.display_path(outside)) == outside.resolve()
    assert engine.make_payload(engine.PAYLOAD_LOGO, EXAMPLE_LOGO).logo == "src/logo.png"
    assert ui.display_path is storage_mgr.display_path and ui.project_path is storage_mgr.project_path


@pytest.mark.parametrize(
    ("value", "expected"),
    [("True", True), (" false ", False), (True, True), (np.bool_(False), False), (float("nan"), False)],
)
def test_as_bool_reads_csv_flags(value: Any, expected: bool) -> None:
    assert storage_mgr.as_bool(value) is expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("10..90..10", 9),
        ("0.5..1.5..0.5", 3),
        ("30..60..30", 2),
        (75, 0),
        ("quality", 0),
        ("90..10..10", 0),
        (f"1..{engine.MAX_RANGE_VALUES + 1}..1", 0),
    ],
)
def test_range_value_count_follows_engine_expansion(value: Any, expected: int) -> None:
    from gui import views as ui

    assert ui.range_value_count(value) == expected


def test_manifest_plugins_keeps_branch_of_removed_user_plugin() -> None:
    from gui import views as ui

    removed = "workspace/plugins/usunieta_qim_plugin.py"
    manifest = {
        "plugins": [
            {"path": "plugins/classic/dct_plugin.py", "params": {"quant_scale": 1.0}},
            {"path": removed, "params": {"step": 8}},
        ]
    }

    assert not storage_mgr.project_path(removed).exists()
    assert ui.manifest_plugins(manifest) == [("dct", {"quant_scale": 1.0}), ("usunieta_qim", {"step": 8})]


def test_cli_run_and_report_show_attack_quality_columns(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    workspace = tmp_path / "workspace"
    monkeypatch.setattr(engine, "run", functools.partial(engine.run, workspace=workspace))
    monkeypatch.setattr(storage_mgr, "session_slot_dir", functools.partial(storage_mgr.session_slot_dir, workspace=workspace))
    monkeypatch.setattr(cli_app, "console", Console(width=300))
    runner = CliRunner()

    run = runner.invoke(cli_app.app, ["run", str(EXAMPLE_IMAGE), "-p", "lsb", "-a", "jpeg:quality=50"])
    report = runner.invoke(cli_app.app, ["report"])

    assert run.exit_code == 0, run.output
    header = next(line for line in run.output.splitlines() if "attack_psnr" in line)
    assert all(column in header for column in cli_app.RESULT_DISPLAY_COLUMNS)
    results = storage_mgr.read_results(storage_mgr.current_dir(workspace))
    attacked = results[results["attack"] == "jpeg"].iloc[0]
    for column in ("attack_psnr", "attack_ssim"):
        assert report_mgr.format_number(attacked[column], metrics.METRIC_DECIMALS[column]) in run.output
    assert report.exit_code == 0, report.output
    assert "Raport zbiorczy: current" in report.output


def _cp1252_stream() -> io.TextIOWrapper:
    """Strumień tekstowy jak wyjście przekierowane w konsoli Windows o stronie kodowej ``cp1252``."""
    return io.TextIOWrapper(io.BytesIO(), encoding="cp1252")


def test_cli_prints_infinite_attack_psnr_to_redirected_cp1252_output(monkeypatch: pytest.MonkeyPatch) -> None:
    identical = {
        "image": "example.png", "plugin": "dwt", "params": "", "attack": "gaussian_noise", "attack_params": "sigma=0",
        "capacity_bits": 1024, "psnr": 40.0, "ssim": 0.99, "attack_psnr": math.inf, "attack_ssim": 1.0,
        "ber": 0.0, "ncc": 1.0, "passed": True,
    }
    results = pd.DataFrame([identical])
    monkeypatch.setattr(cli_app, "console", Console(width=300))
    monkeypatch.setattr(sys, "stdout", _cp1252_stream())
    monkeypatch.setattr(sys, "stderr", _cp1252_stream())
    with pytest.raises(UnicodeEncodeError):
        cli_app._print_results(results)

    redirected = _cp1252_stream()
    monkeypatch.setattr(sys, "stdout", redirected)
    cli_app.use_utf8_output()
    cli_app._print_results(results)
    redirected.flush()

    assert redirected.encoding == "utf-8" and sys.stderr.encoding == "utf-8"
    assert "∞" in redirected.buffer.getvalue().decode("utf-8")


def test_cli_help_redirected_in_cp1252_is_written_in_utf8() -> None:
    completed = subprocess.run(
        [sys.executable, "-m", "cli.cli_app", "run", "--help"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        env={**os.environ, "PYTHONIOENCODING": "cp1252"},
        check=False,
        timeout=120,
    )

    assert completed.returncode == 0, completed.stderr.decode("utf-8", errors="replace")
    printed = completed.stdout.decode("utf-8")
    assert "→" in printed and "Analiza pojedyncza" in printed


def _clean_folder(tmp_path: Path) -> Path:
    """Folder trzech obrazów nieznakowanych (dwa losowe i ``src/example.png``) do planu FPR."""
    return _image_folder(
        tmp_path / "czyste",
        {"a.png": _random_image((512, 512, 3), seed=1), "b.png": _random_image((512, 512, 3), seed=2), "c.png": cv2.imread(str(EXAMPLE_IMAGE))},
    )


def test_evaluate_fpr_is_new_analysis_with_fpr_results_only(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    engine.embed(EXAMPLE_IMAGE, ["lsb"], workspace=workspace)

    report = engine.evaluate_fpr(_clean_folder(tmp_path), ["lsb", "dwt_dct"], workspace=workspace)

    session = storage_mgr.current_dir(workspace)
    manifest = storage_mgr.read_manifest(session)
    fpr_results = storage_mgr.read_fpr_results(session)
    assert report.errors == []
    assert storage_mgr.read_manifest(storage_mgr.previous_dir(workspace))["mode"] == engine.MODE_SINGLE
    assert manifest["mode"] == engine.MODE_FPR and manifest["stages_done"] == [engine.STAGE_FPR] and manifest["attacks"] == []
    assert sorted(path.name for path in session.iterdir()) == [storage_mgr.COVER_STAGE, storage_mgr.FPR_RESULTS_NAME, storage_mgr.MANIFEST_NAME]
    assert list(fpr_results.columns) == list(storage_mgr.FPR_RESULT_COLUMNS)
    assert len(fpr_results) == 3 * 2
    assert (fpr_results["false_positive"] == (fpr_results["ber"] <= metrics.BER_MAX_ATTACKED)).all()
    assert fpr_results["ber"].between(0.4, 0.6).all()
    pd.testing.assert_frame_equal(report.fpr_results, fpr_results)


def test_fpr_non_blind_plugin_uses_neighbouring_cover_and_its_owner_payload(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    engine.evaluate_fpr(_clean_folder(tmp_path), ["dwt_dct"], workspace=workspace)
    session = storage_mgr.current_dir(workspace)
    fpr_results = storage_mgr.read_fpr_results(session)
    profile = payload_mgr.get_profile(engine.DEFAULT_PROFILE)
    entry = engine.resolve_plugins(["dwt_dct"], profile, workspace)[0]
    luminance = {
        name: image_mgr.split_luminance(image_mgr.load_image(session / storage_mgr.COVER_STAGE / name))[0] for name in ("a.png", "b.png")
    }

    bits = entry.create().extract(luminance["a.png"], expected_length=profile.n_bits, reference_image=luminance["b.png"])

    assert fpr_results["image"].tolist() == ["a.png", "b.png", "c.png"]
    assert fpr_results["reference_image"].tolist() == ["b.png", "c.png", "a.png"]
    assert fpr_results.loc[0, "ber"] == pytest.approx(metrics.ber(payload_mgr.random_bits("b.png", profile), bits))
    assert (fpr_results["ncc"] != 0.0).all()


def test_fpr_non_blind_plugin_with_single_image_records_error(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"

    report = engine.evaluate_fpr(EXAMPLE_IMAGE, ["lsb", "dwt_dct"], workspace=workspace)

    assert len(report.errors) == 1 and "dwt_dct" in report.errors[0] and "sąsiedni" in report.errors[0]
    assert storage_mgr.read_fpr_results(storage_mgr.current_dir(workspace))["plugin"].tolist() == ["lsb"]


def test_benchmark_with_fpr_adds_fpr_results_next_to_unchanged_results(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    calls: list[tuple[int, int]] = []

    report = engine.benchmark(
        _clean_folder(tmp_path),
        ["lsb", "dct"],
        ["jpeg"],
        workspace=workspace,
        on_progress=lambda done, total: calls.append((done, total)),
        fpr=True,
    )

    session = storage_mgr.current_dir(workspace)
    results = storage_mgr.read_results(session)
    fpr_results = storage_mgr.read_fpr_results(session)
    branches = 3 * 2
    expected_total = branches + branches + 2 * branches + branches
    assert report.errors == []
    assert list(results.columns) == list(storage_mgr.RESULT_COLUMNS) and len(results) == 2 * branches
    pd.testing.assert_frame_equal(report.results, results)
    pd.testing.assert_frame_equal(report.fpr_results, fpr_results)
    assert len(fpr_results) == branches
    assert storage_mgr.read_manifest(session)["stages_done"] == [*engine.STAGE_ORDER, engine.STAGE_FPR]
    assert calls[-1] == (expected_total, expected_total)
    assert all(done <= total == expected_total for done, total in calls)


def test_fpr_results_survive_attack_rerun_and_disappear_with_new_cover(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    without_fpr = engine.benchmark(_clean_folder(tmp_path), ["lsb"], ["jpeg"], workspace=workspace)
    session = storage_mgr.current_dir(workspace)
    assert without_fpr.fpr_results is None and not storage_mgr.fpr_results_path(session).is_file()
    engine.benchmark(_clean_folder(tmp_path), ["lsb"], ["jpeg"], workspace=workspace, fpr=True)

    engine.attack(["gaussian_noise"], workspace=workspace)
    after_attack = storage_mgr.read_manifest(session)["stages_done"]
    engine.extract(workspace=workspace)
    after_extract = storage_mgr.read_manifest(session)["stages_done"]
    fpr_kept = storage_mgr.fpr_results_path(session).is_file()
    engine.embed(EXAMPLE_IMAGE, ["lsb"], workspace=workspace)

    assert after_attack == [engine.STAGE_EMBED, engine.STAGE_FPR, engine.STAGE_ATTACK]
    assert after_extract == [engine.STAGE_EMBED, engine.STAGE_FPR, engine.STAGE_ATTACK, engine.STAGE_EXTRACT, engine.STAGE_EVALUATE]
    assert fpr_kept
    assert not storage_mgr.fpr_results_path(session).is_file()
    assert storage_mgr.fpr_results_path(storage_mgr.previous_dir(workspace)).is_file()


def test_session_without_fpr_results_reads_as_before(run_workspace: Path) -> None:
    session = storage_mgr.current_dir(run_workspace)

    with pytest.raises(FileNotFoundError, match=storage_mgr.FPR_RESULTS_NAME):
        storage_mgr.read_fpr_results(session)
    assert len(storage_mgr.read_results(session)) > 0
    assert storage_mgr.session_status(session)["result_rows"] > 0


def test_write_fpr_results_rejects_rows_with_wrong_columns(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="fpr_results.csv"):
        storage_mgr.write_fpr_results([{"image": "a.png"}], workspace=tmp_path)
    with pytest.raises(ValueError, match="Brak wierszy"):
        storage_mgr.write_fpr_results([], workspace=tmp_path)


def test_cli_fpr_benchmark_fpr_and_report(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    workspace = tmp_path / "workspace"
    folder = _clean_folder(tmp_path)
    monkeypatch.setattr(engine, "evaluate_fpr", functools.partial(engine.evaluate_fpr, workspace=workspace))
    monkeypatch.setattr(engine, "benchmark", functools.partial(engine.benchmark, workspace=workspace))
    monkeypatch.setattr(storage_mgr, "session_slot_dir", functools.partial(storage_mgr.session_slot_dir, workspace=workspace))
    runner = CliRunner()
    pdf = tmp_path / "fpr.pdf"

    fpr_run = runner.invoke(cli_app.app, ["fpr", str(folder), "-p", "lsb", "-p", "dwt_dct"])
    fpr_report = runner.invoke(cli_app.app, ["report", "--pdf", str(pdf)])
    benchmark_run = runner.invoke(cli_app.app, ["benchmark", str(folder), "-p", "lsb", "-a", "jpeg", "--fpr"])
    previous_report = runner.invoke(cli_app.app, ["report", "--session", "previous"])

    assert fpr_run.exit_code == 0, fpr_run.output
    assert "Plan FPR: fałszywe alarmy" in fpr_run.output and "TPR@FPR" not in fpr_run.output
    assert fpr_report.exit_code == 0, fpr_report.output
    assert "Raport zbiorczy" not in fpr_report.output and "fałszywe alarmy" in fpr_report.output
    assert pdf.read_bytes().startswith(b"%PDF")
    assert benchmark_run.exit_code == 0, benchmark_run.output
    assert "Raport zbiorczy (benchmark)" in benchmark_run.output and "Plan FPR (benchmark --fpr): TPR@FPR" in benchmark_run.output
    assert previous_report.exit_code == 0 and "fałszywe alarmy" in previous_report.output
    assert storage_mgr.read_manifest(storage_mgr.previous_dir(workspace))["mode"] == engine.MODE_FPR


SIGNATURE_TEXT = "WATERapp 2026"


def test_make_payload_signature_describes_manifest_label_and_carrier() -> None:
    payload = engine.make_payload(engine.PAYLOAD_SIGNATURE, text=SIGNATURE_TEXT, signature_bits=32)
    profile = payload_mgr.get_profile("B")
    expected = payload_mgr.signature_bits(SIGNATURE_TEXT, 32)

    assert payload.digest == payload_mgr.signature_hex(expected)
    assert payload.label == f"signature:sha3-256:L=32:{payload.digest}"
    assert payload.manifest_entry() == {
        "mode": "signature",
        "text": SIGNATURE_TEXT,
        "hash": "sha3-256",
        "signature_bits": 32,
        "digest": payload.digest,
        "seed": None,
        "logo": None,
    }
    assert engine.PayloadSpec(**payload.manifest_entry()) == payload
    np.testing.assert_array_equal(payload.bits("a.png", profile), payload.bits("b.png", profile))
    np.testing.assert_array_equal(payload.bits("a.png", profile), payload_mgr.repeat_signature(expected, profile.n_bits))
    assert engine.PayloadSpec(mode="random", seed=1, logo=None).label == "random:seed=1"
    with pytest.raises(ValueError, match="text"):
        engine.make_payload(engine.PAYLOAD_SIGNATURE)
    with pytest.raises(ValueError):
        engine.make_payload(engine.PAYLOAD_SIGNATURE, text=SIGNATURE_TEXT, signature_bits=48)


def test_make_payload_signature_stores_trimmed_text_with_the_same_digest() -> None:
    padded = engine.make_payload(engine.PAYLOAD_SIGNATURE, text=f"  {SIGNATURE_TEXT}\n", signature_bits=64)
    plain = engine.make_payload(engine.PAYLOAD_SIGNATURE, text=SIGNATURE_TEXT, signature_bits=64)

    assert padded == plain
    assert padded.manifest_entry()["text"] == SIGNATURE_TEXT


def test_signature_capacity_is_validated_before_session_moves(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    workspace = tmp_path / "workspace"
    engine.embed(EXAMPLE_IMAGE, ["lsb"], workspace=workspace)
    before = _session_files(storage_mgr.current_dir(workspace))
    monkeypatch.setattr(engine, "_capacity_bits", lambda plugin, profile: 16)

    with pytest.raises(ValueError, match="lsb"):
        engine.embed(EXAMPLE_IMAGE, ["lsb"], payload_mode=engine.PAYLOAD_SIGNATURE, text=SIGNATURE_TEXT, workspace=workspace)

    assert _session_files(storage_mgr.current_dir(workspace)) == before


def test_run_signature_writes_signature_row_for_every_result_row(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"

    report = engine.run(
        EXAMPLE_IMAGE,
        ["dwt", "lsb"],
        ["jpeg:quality=50", "cropping"],
        payload_mode=engine.PAYLOAD_SIGNATURE,
        text=SIGNATURE_TEXT,
        workspace=workspace,
    )

    session = storage_mgr.current_dir(workspace)
    results = storage_mgr.read_results(session)
    signature = storage_mgr.read_signature_results(session)
    manifest = storage_mgr.read_manifest(session)
    assert report.errors == []
    assert list(results.columns) == list(storage_mgr.RESULT_COLUMNS)
    assert list(signature.columns) == list(storage_mgr.SIGNATURE_RESULT_COLUMNS)
    assert manifest["payload"]["mode"] == engine.PAYLOAD_SIGNATURE and manifest["payload"]["signature_bits"] == 64
    assert len(signature) == len(results) == 2 * 3
    keys = list(engine.SIGNATURE_ROW_KEYS)
    pd.testing.assert_frame_equal(signature[keys], results[keys])
    assert signature["marked"].all()
    np.testing.assert_allclose(signature["raw_ber"], results["ber"])
    assert (signature["copies"] == results["capacity_bits"] // 64).all()
    assert (signature["tau_bits"] == metrics.signature_threshold(64)).all()
    assert (signature["verified"] == (signature["hamming"] <= signature["tau_bits"])).all()
    assert (signature["exact"] == (signature["hamming"] == 0)).all()
    assert signature.loc[signature["attack"] == metrics.NO_ATTACK, "exact"].all()
    pd.testing.assert_frame_equal(report.signature_results, signature)


def test_signature_stage_pipeline_equals_run(tmp_path: Path) -> None:
    run_workspace, stage_workspace = tmp_path / "run", tmp_path / "stages"
    options = {"payload_mode": engine.PAYLOAD_SIGNATURE, "text": SIGNATURE_TEXT, "signature_bits": 32}
    engine.run(EXAMPLE_IMAGE, ["dct"], ["gaussian_noise"], workspace=run_workspace, **options)

    engine.embed(EXAMPLE_IMAGE, ["dct"], workspace=stage_workspace, **options)
    engine.attack(["gaussian_noise"], workspace=stage_workspace)
    engine.extract(workspace=stage_workspace)

    files = [storage_mgr.signature_results_path(storage_mgr.current_dir(ws)).read_bytes() for ws in (run_workspace, stage_workspace)]
    assert files[0] == files[1]


def test_signature_fpr_rows_are_unmarked_and_survive_attack_rerun(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    folder = _clean_folder(tmp_path)
    options = {"payload_mode": engine.PAYLOAD_SIGNATURE, "text": SIGNATURE_TEXT}

    fpr_only = engine.evaluate_fpr(folder, ["lsb", "dwt_dct"], workspace=workspace, **options)
    unmarked = storage_mgr.read_signature_results(storage_mgr.current_dir(workspace))
    engine.benchmark(folder, ["lsb"], ["jpeg"], workspace=workspace, fpr=True, **options)
    session = storage_mgr.current_dir(workspace)
    combined = storage_mgr.read_signature_results(session)
    engine.attack(["gaussian_noise", "median"], workspace=workspace)
    after_attack = storage_mgr.read_signature_results(session)
    engine.extract(workspace=workspace)
    after_extract = storage_mgr.read_signature_results(session)
    engine.embed(EXAMPLE_IMAGE, ["lsb"], workspace=workspace, **options)

    assert fpr_only.errors == []
    assert len(unmarked) == 3 * 2 and not unmarked["marked"].any()
    assert (unmarked["attack"] == metrics.NO_ATTACK).all()
    fpr_results = storage_mgr.read_fpr_results(storage_mgr.previous_dir(workspace))
    np.testing.assert_allclose(sorted(combined.loc[~combined["marked"], "raw_ber"]), sorted(fpr_results["ber"]))
    assert combined["marked"].sum() == 3 * 2 and (~combined["marked"]).sum() == 3
    assert combined["marked"].tolist() == sorted(combined["marked"].tolist(), reverse=True)
    assert len(after_attack) == 3 and not after_attack["marked"].any()
    assert after_extract["marked"].sum() == 3 * 3 and (~after_extract["marked"]).sum() == 3
    assert not storage_mgr.signature_results_path(session).is_file()


def test_signature_results_reader_and_writer_contracts(tmp_path: Path, run_workspace: Path) -> None:
    empty = storage_mgr.read_signature_results(storage_mgr.current_dir(run_workspace))
    row = {column: 0 for column in storage_mgr.SIGNATURE_RESULT_COLUMNS} | {"marked": True}

    assert empty.empty and list(empty.columns) == list(storage_mgr.SIGNATURE_RESULT_COLUMNS)
    with pytest.raises(ValueError, match="signature_results.csv"):
        storage_mgr.write_signature_results([{"image": "a.png"}], marked=True, workspace=tmp_path)
    with pytest.raises(ValueError, match="marked"):
        storage_mgr.write_signature_results([row], marked=False, workspace=tmp_path)
    assert storage_mgr.write_signature_results([], marked=True, workspace=tmp_path) is None


def test_extract_file_verifies_signature_with_declared_text(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    engine.embed(EXAMPLE_IMAGE, ["dct"], payload_mode=engine.PAYLOAD_SIGNATURE, text=SIGNATURE_TEXT, workspace=workspace)
    marked = storage_mgr.list_stage_images(storage_mgr.EMBEDDED_STAGE, workspace)[0]

    genuine = engine.extract_file(marked, "dct", "A", text=SIGNATURE_TEXT, workspace=workspace)
    forged = engine.extract_file(marked, "dct", "A", text="Inny tekst", workspace=workspace)

    assert genuine.signature is not None and forged.signature is not None
    assert genuine.signature.verified and genuine.signature.exact and genuine.ber == 0.0
    assert genuine.signature.decoded_digest == genuine.signature.expected_digest
    assert genuine.signature.copies == 16 and genuine.signature.tau_bits == 19
    assert not forged.signature.verified and forged.signature.expected_digest != forged.signature.decoded_digest
    assert engine.extract_file(marked, "dct", "A", workspace=workspace).signature is None
    with pytest.raises(ValueError, match="wykluczają"):
        engine.extract_file(marked, "dct", "A", logo=EXAMPLE_LOGO, text=SIGNATURE_TEXT, workspace=workspace)


def test_cli_signature_run_extract_file_status_and_report(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    workspace = tmp_path / "workspace"
    for name in ("run", "extract_file"):
        monkeypatch.setattr(engine, name, functools.partial(getattr(engine, name), workspace=workspace))
    original_current_dir = storage_mgr.current_dir
    monkeypatch.setattr(storage_mgr, "current_dir", lambda target=workspace: original_current_dir(target))
    monkeypatch.setattr(storage_mgr, "current_status", functools.partial(storage_mgr.current_status, workspace=workspace))
    monkeypatch.setattr(storage_mgr, "session_slots", functools.partial(storage_mgr.session_slots, workspace=workspace))
    monkeypatch.setattr(storage_mgr, "session_slot_dir", functools.partial(storage_mgr.session_slot_dir, workspace=workspace))
    monkeypatch.setattr(cli_app, "console", Console(width=300))
    runner = CliRunner()
    output = tmp_path / "odczyt"

    missing_text = runner.invoke(cli_app.app, ["run", str(EXAMPLE_IMAGE), "-p", "dct", "--payload", "signature"])
    stray_text = runner.invoke(cli_app.app, ["run", str(EXAMPLE_IMAGE), "-p", "dct", "--text", SIGNATURE_TEXT])
    run = runner.invoke(
        cli_app.app,
        ["run", str(EXAMPLE_IMAGE), "-p", "dct", "-a", "jpeg", "--payload", "signature", "--text", SIGNATURE_TEXT, "--signature-bits", "128"],
    )
    marked = storage_mgr.list_stage_images(storage_mgr.EMBEDDED_STAGE, workspace)[0]
    file_args = ["extract", "--file", str(marked), "-p", "dct", "--output", str(output), "--signature-bits", "128"]
    genuine = runner.invoke(cli_app.app, [*file_args, "--text", SIGNATURE_TEXT])
    forged = runner.invoke(cli_app.app, [*file_args, "--text", "Inny tekst"])
    both = runner.invoke(cli_app.app, [*file_args, "--text", SIGNATURE_TEXT, "--logo", str(EXAMPLE_LOGO)])
    status = runner.invoke(cli_app.app, ["session", "status"])
    report = runner.invoke(cli_app.app, ["report"])

    label = engine.make_payload(engine.PAYLOAD_SIGNATURE, text=SIGNATURE_TEXT, signature_bits=128).label
    assert missing_text.exit_code == 2 and stray_text.exit_code == 2
    assert run.exit_code == 0, run.output
    assert storage_mgr.SIGNATURE_RESULTS_NAME in run.output
    assert genuine.exit_code == 0, genuine.output
    assert "podpis potwierdzony" in genuine.output and "0/128" in genuine.output
    assert forged.exit_code == 0 and "Weryfikacja podpisu" in forged.output
    assert both.exit_code == 2
    assert status.exit_code == 0 and label in status.output and storage_mgr.SIGNATURE_RESULTS_NAME in status.output
    assert report.exit_code == 0 and label in report.output


def _sample_preset(name: str = "test_sweep") -> dict[str, Any]:
    return {
        "name": name,
        "description": "Przykładowy preset do testu round-trip.",
        "plan": "attack_sweep",
        "source": "workspace/datasets/classic",
        "profile": "A",
        "payload": {"mode": "random", "seed": 42, "logo": None},
        "plugins": [{"plugin": "dct", "params": {"seed": 42, "quant_scale": 0.7, "num_sets": 2}}],
        "attacks": [[{"name": "jpeg", "params": {"quality": "30..90..20"}}]],
        "with_attacks": True,
    }


def test_presets_roundtrip_overwrite_delete_and_name_validation(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    assert storage_mgr.list_presets(workspace) == []

    saved = storage_mgr.save_preset("moj_preset", _sample_preset("inna_nazwa"), workspace=workspace)
    loaded = storage_mgr.load_preset("moj_preset", workspace=workspace)

    assert saved == storage_mgr.presets_dir(workspace) / "moj_preset.json"
    assert storage_mgr.list_presets(workspace) == ["moj_preset"]
    assert loaded["name"] == "moj_preset"
    assert loaded["plan"] == "attack_sweep"
    assert storage_mgr.preset_plugin_requests(loaded) == [("dct", {"seed": 42, "quant_scale": 0.7, "num_sets": 2})]
    assert storage_mgr.preset_attack_cascades(loaded) == [[("jpeg", {"quality": "30..90..20"})]]

    with pytest.raises(FileExistsError):
        storage_mgr.save_preset("moj_preset", _sample_preset(), overwrite=False, workspace=workspace)

    updated = {**_sample_preset("moj_preset"), "description": "Zaktualizowany opis."}
    storage_mgr.save_preset("moj_preset", updated, overwrite=True, workspace=workspace)
    assert storage_mgr.load_preset("moj_preset", workspace=workspace)["description"] == "Zaktualizowany opis."

    storage_mgr.delete_preset("moj_preset", workspace=workspace)
    assert storage_mgr.list_presets(workspace) == []
    with pytest.raises(FileNotFoundError):
        storage_mgr.delete_preset("moj_preset", workspace=workspace)
    with pytest.raises(FileNotFoundError):
        storage_mgr.load_preset("moj_preset", workspace=workspace)

    for bad_name in ("", ".ukryty", "a/b", "z spacja", "current", "previous"):
        with pytest.raises(ValueError):
            storage_mgr.save_preset(bad_name, _sample_preset(), workspace=workspace)

    broken = storage_mgr.presets_dir(workspace) / "uszkodzony.json"
    broken.write_text("{niepoprawny json", encoding="utf-8")
    with pytest.raises(ValueError, match="Uszkodzony JSON|Uszkodzony plik JSON"):
        storage_mgr.load_preset("uszkodzony", workspace=workspace)
    broken.write_text('{"name": "uszkodzony"}', encoding="utf-8")
    with pytest.raises(ValueError, match="wymaganych pól"):
        storage_mgr.load_preset("uszkodzony", workspace=workspace)


def test_starter_presets_validate_and_cover_all_plans() -> None:
    names = storage_mgr.list_presets()
    assert len(names) >= 7
    loaded = {name: storage_mgr.load_preset(name) for name in names}
    plans = {preset["plan"] for preset in loaded.values()}
    assert plans == set(storage_mgr.PRESET_PLANS)
    assert any("classic" in preset["source"] for preset in loaded.values())
    assert any("bows2_100" in preset["source"] for preset in loaded.values())
    assert any(any(p["plugin"] == "hidden" for p in preset["plugins"]) for preset in loaded.values())
    assert any(
        any(step["params"].get("oracle_resync") is True for cascade in preset["attacks"] for step in cascade)
        for preset in loaded.values()
    )
    for name, preset in loaded.items():
        desc = preset["description"]
        assert ".md" not in desc and "§" not in desc and "agents/" not in desc, f"Wyciek w opisie {name}"


def test_cli_preset_list_save_run_and_delete(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    workspace = tmp_path / "workspace"
    folder = _clean_folder(tmp_path)
    monkeypatch.setattr(storage_mgr, "list_presets", functools.partial(storage_mgr.list_presets, workspace=workspace))
    monkeypatch.setattr(storage_mgr, "load_preset", functools.partial(storage_mgr.load_preset, workspace=workspace))
    monkeypatch.setattr(storage_mgr, "save_preset", functools.partial(storage_mgr.save_preset, workspace=workspace))
    monkeypatch.setattr(storage_mgr, "delete_preset", functools.partial(storage_mgr.delete_preset, workspace=workspace))
    monkeypatch.setattr(engine, "run", functools.partial(engine.run, workspace=workspace))
    monkeypatch.setattr(engine, "benchmark", functools.partial(engine.benchmark, workspace=workspace))
    monkeypatch.setattr(engine, "evaluate_fpr", functools.partial(engine.evaluate_fpr, workspace=workspace))
    runner = CliRunner()

    save_res = runner.invoke(
        cli_app.app,
        [
            "preset",
            "save",
            "cli_probe",
            "--plan",
            "attack_sweep",
            "--source",
            str(folder),
            "-p",
            "lsb",
            "-a",
            "jpeg:quality=30..70..20",
            "--profile",
            "A",
            "--payload",
            "random",
            "--seed",
            "7",
            "-d",
            "Test CLI presetu",
        ],
    )
    assert save_res.exit_code == 0, save_res.output

    list_res = runner.invoke(cli_app.app, ["preset", "list"])
    assert list_res.exit_code == 0, list_res.output
    assert "cli_probe" in list_res.output and "attack_sweep" in list_res.output

    run_res = runner.invoke(cli_app.app, ["preset", "run", "cli_probe"])
    assert run_res.exit_code == 0, run_res.output
    results = storage_mgr.read_results(storage_mgr.current_dir(workspace))
    assert len(results) == 3 * 1 * 4

    fpr_save = runner.invoke(
        cli_app.app,
        ["preset", "save", "cli_fpr", "--plan", "fpr", "--source", str(folder), "-p", "lsb", "--no-attacks"],
    )
    assert fpr_save.exit_code == 0, fpr_save.output
    fpr_run = runner.invoke(cli_app.app, ["preset", "run", "cli_fpr"])
    assert fpr_run.exit_code == 0, fpr_run.output
    assert len(storage_mgr.read_fpr_results(storage_mgr.current_dir(workspace))) == 3

    del_res = runner.invoke(cli_app.app, ["preset", "delete", "cli_probe"])
    assert del_res.exit_code == 0, del_res.output
    assert storage_mgr.list_presets() == ["cli_fpr"]


def _bundled_preset_or_skip(name: str) -> dict[str, Any]:
    """Preset z repozytorium; test jest pomijany bez zbioru obrazów lub wtyczki użytkownika, które nie są w Gicie."""
    preset = storage_mgr.load_preset(name)
    missing = [] if storage_mgr.project_path(preset["source"]).is_dir() else [preset["source"]]
    missing += [entry["plugin"] for entry in preset["plugins"] if entry["plugin"] not in engine.plugin_keys()]
    if missing:
        pytest.skip(f"Brak zasobów presetu {name}: {', '.join(missing)}.")
    return preset


@pytest.fixture
def gui_dataset(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """Zbiór ``classic/`` z jednym obrazem jako jedyny zbiór list GUI; zwraca jego ścieżkę jako źródło presetu."""
    from gui import views as ui

    folder = _image_folder(tmp_path / "datasets" / "classic", {"a.png": cv2.imread(str(EXAMPLE_IMAGE))})
    monkeypatch.setattr(ui, "DATASETS_DIR", folder.parent)
    return storage_mgr.display_path(folder)


def test_gui_preset_apply_validates_missing_resources_and_plan_guardrails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import streamlit as st

    from gui import views as ui

    plugins = engine.discover_plugins()
    fake_state: dict[str, Any] = {}
    monkeypatch.setattr(st, "session_state", fake_state)

    broken_preset = {
        "name": "missing_res",
        "description": "Brak wtyczki i folderu",
        "plan": "compare",
        "source": "workspace/datasets/nieistniejacy_zbior",
        "profile": "A",
        "payload": {"mode": "logo", "seed": None, "logo": "workspace/payloads/brak_logo.png"},
        "plugins": [
            {"plugin": "nieistniejaca_wtyczka", "params": {}},
            {"plugin": "dct", "params": {"quant_scale": "0.5..1.5..0.5", "seed": 42, "num_sets": 2}},
        ],
        "attacks": [[{"name": "jpeg", "params": {"quality": "30..90..20"}}]],
        "with_attacks": True,
    }
    warnings = ui.apply_preset_to_state(
        broken_preset,
        plugins,
        plan_label="Porównanie algorytmów",
        uses_folder=True,
        allow_plugin_ranges=False,
        allow_attack_ranges=False,
    )

    assert any("nieistniejacy_zbior" in w for w in warnings)
    assert any("brak_logo.png" in w for w in warnings)
    assert any("nieistniejaca_wtyczka" in w for w in warnings)
    assert any("quant_scale" in w for w in warnings)
    assert any("jpeg.quality" in w for w in warnings)
    assert [entry.plugin for entry in ui.queue_entries(ui.CONFIG_PREFIX)] == ["dct"]
    config = ui.shared_configuration(plugins, allow_plugin_ranges=False, allow_attack_ranges=False)
    assert not engine.is_range(config.plugins[0][1]["quant_scale"])
    assert not engine.is_range(config.attacks[0][0][1]["quality"])


def test_gui_plugin_sweep_preset_roundtrip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import streamlit as st

    from gui import views as ui

    sweep_preset = _bundled_preset_or_skip("classic_A_plugin_sweep")
    plugins = engine.discover_plugins()
    monkeypatch.setattr(st, "session_state", {})

    sweep_warnings = ui.apply_preset_to_state(
        sweep_preset,
        plugins,
        plan_label="Kompromis parametr wtyczki – jakość",
        uses_folder=True,
        allow_plugin_ranges=True,
        allow_attack_ranges=False,
    )
    assert sweep_warnings == []
    sweep_cfg = ui.shared_configuration(plugins, allow_plugin_ranges=True, allow_attack_ranges=False)
    assert sweep_cfg.payload.mode == "random"
    assert any(engine.is_range(params.get("delta")) for key, params in sweep_cfg.plugins if key == "dct_stdm")
    assert any(key == "dct" for key, _ in sweep_cfg.plugins)

    payload_back = ui.build_preset_payload(
        "roundtrip",
        "Opis",
        "plugin_sweep",
        sweep_cfg.folder or tmp_path,
        sweep_cfg,
        True,
    )
    storage_mgr.save_preset("roundtrip", payload_back, workspace=tmp_path)
    reloaded = storage_mgr.load_preset("roundtrip", workspace=tmp_path)
    assert reloaded["plan"] == "plugin_sweep" and reloaded["profile"] == "A"
    assert len(reloaded["plugins"]) == len(sweep_preset["plugins"])


def test_gui_preset_attack_sweep_and_fpr_roundtrip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import streamlit as st

    from gui import views as ui

    attack_preset = _bundled_preset_or_skip("classic_A_attack_sweep")
    fpr_preset = _bundled_preset_or_skip("bows100_A_fpr_all7_rand42")
    plugins = engine.discover_plugins()
    fake_state: dict[str, Any] = {}
    monkeypatch.setattr(st, "session_state", fake_state)

    warnings = ui.apply_preset_to_state(
        attack_preset,
        plugins,
        plan_label="Odporność w funkcji parametru ataku",
        uses_folder=True,
        allow_plugin_ranges=False,
        allow_attack_ranges=True,
    )
    assert warnings == []
    cfg = ui.shared_configuration(plugins, allow_plugin_ranges=False, allow_attack_ranges=True)
    assert any(
        name == "jpeg" and params.get("quality") == "10..90..20"
        for cascade in cfg.attacks
        for name, params in cascade
    )
    assert any(
        name == "gaussian_noise" and engine.is_range(params.get("sigma"))
        for cascade in cfg.attacks
        for name, params in cascade
    )

    fpr_warnings = ui.apply_preset_to_state(
        fpr_preset,
        plugins,
        plan_label="Analiza FPR (obrazy nieznakowane)",
        uses_folder=True,
        allow_plugin_ranges=False,
        allow_attack_ranges=False,
    )
    assert fpr_warnings == []
    fpr_cfg = ui.shared_configuration(plugins, allow_plugin_ranges=False, allow_attack_ranges=False)
    fpr_payload = ui.build_preset_payload(
        "saved_fpr",
        "Test FPR bez ataków",
        "fpr",
        fpr_cfg.folder or tmp_path,
        fpr_cfg,
        with_attacks=False,
    )
    storage_mgr.save_preset("saved_fpr", fpr_payload, workspace=tmp_path)
    loaded_fpr = storage_mgr.load_preset("saved_fpr", workspace=tmp_path)
    assert loaded_fpr["plan"] == "fpr" and loaded_fpr["with_attacks"] is False and loaded_fpr["attacks"] == []


def _apply_plugin_sweep_preset(
    source: str, plugins: list[dict[str, Any]], attacks: list[list[dict[str, Any]]], monkeypatch: pytest.MonkeyPatch
) -> tuple[list[str], Any]:
    """Wczytuje preset do pustego stanu ``Lab``; zwraca ostrzeżenia i konfigurację odczytaną z kontrolek."""
    import streamlit as st

    from gui import views as ui

    monkeypatch.setattr(st, "session_state", {})
    registry = engine.discover_plugins()
    ranges = {"allow_plugin_ranges": True, "allow_attack_ranges": True}
    preset = {**_sample_preset(), "source": source, "plugins": plugins, "attacks": attacks}
    warnings_shown = ui.apply_preset_to_state(preset, registry, plan_label="Dowolny", uses_folder=True, **ranges)
    return warnings_shown, ui.shared_configuration(registry, **ranges)


@pytest.mark.parametrize(
    ("plugin", "param", "stored", "accepted"),
    [
        ("dwt_dct", "alpha", 0.2075, 0.207),
        ("dwt_dct", "alpha", 5.0, 0.9),
        ("dwt_svd", "delta", 52.6, 53.0),
        ("dwt_dct", "alpha", "0.2..0.21..0.0025", "0.200..0.210..0.002"),
        ("dwt_svd", "delta", "100..101..0.25", "100..101..1"),
        ("lsb", "step", "0..9..2", "1..9..2"),
        ("dwt_dct", "wavelet", "db2", "haar"),
    ],
)
def test_gui_preset_value_outside_control_steps_is_snapped_with_warning(
    monkeypatch: pytest.MonkeyPatch, gui_dataset: str, plugin: str, param: str, stored: Any, accepted: Any
) -> None:
    entry = {"plugin": plugin, "params": {param: stored}}

    warnings_shown, config = _apply_plugin_sweep_preset(gui_dataset, [entry], [], monkeypatch)

    name = engine.get_plugin(plugin).display_name
    assert len(warnings_shown) == 1
    assert f"`{name}.{param}`" in warnings_shown[0]
    assert f"`{stored}` z presetu" in warnings_shown[0] and f"przyjęto `{accepted}`" in warnings_shown[0]
    ((_, params),) = config.plugins
    assert {**engine.get_plugin(plugin).default_params(), **params}[param] == accepted


def test_gui_preset_values_on_control_steps_load_unchanged(monkeypatch: pytest.MonkeyPatch, gui_dataset: str) -> None:
    plugins = [
        {"plugin": "dwt_dct", "params": {"alpha": 0.207}},
        {"plugin": "dwt_dct", "params": {"alpha": "0.15..0.3..0.05"}},
        {"plugin": "dct", "params": {"quant_scale": "0.1..0.7..0.1", "num_sets": 3}},
    ]
    attacks = [[{"name": "jpeg", "params": {"quality": "10..90..20"}}], [{"name": "median", "params": {"kernel": "3..9..2"}}]]

    warnings_shown, config = _apply_plugin_sweep_preset(gui_dataset, plugins, attacks, monkeypatch)

    profile = payload_mgr.get_profile("A")
    requests = [(entry["plugin"], entry["params"]) for entry in plugins]
    assert warnings_shown == []
    assert [(entry.info.key, entry.params) for entry in engine.resolve_plugins(config.plugins, profile)] == [
        (entry.info.key, entry.params) for entry in engine.resolve_plugins(requests, profile)
    ]
    assert [cascade[0] for cascade in config.attacks] == [
        ("jpeg", {"quality": "10..90..20"}),
        ("median", {"kernel": "3..9..2"}),
    ]


def test_gui_preset_attack_range_outside_control_steps_is_snapped_with_warning(
    monkeypatch: pytest.MonkeyPatch, gui_dataset: str
) -> None:
    attacks = [[{"name": "median", "params": {"kernel": "4..9..3"}}], [{"name": "jpeg", "params": {"quality": "30..90..20"}}]]

    warnings_shown, config = _apply_plugin_sweep_preset(gui_dataset, [{"plugin": "lsb", "params": {}}], attacks, monkeypatch)

    assert len(warnings_shown) == 1
    assert "`median.kernel`: `4..9..3` z presetu → przyjęto `3..9..2`" in warnings_shown[0]
    assert [params for ((_, params),) in config.attacks] == [{"kernel": "3..9..2"}, {"quality": "30..90..20"}]


def _signature_preset(text: Any = f"  {SIGNATURE_TEXT} ", signature_bits: Any = 32) -> dict[str, Any]:
    return {
        **_sample_preset("podpis"),
        "plan": "fpr",
        "payload": {"mode": "signature", "seed": None, "logo": None, "text": text, "signature_bits": signature_bits},
        "attacks": [],
        "with_attacks": False,
    }


def test_signature_preset_validation_trims_text_and_checks_length() -> None:
    normalized = storage_mgr.validate_preset(_signature_preset())

    assert normalized["payload"] == {
        "mode": "signature",
        "seed": None,
        "logo": None,
        "text": SIGNATURE_TEXT,
        "signature_bits": 32,
    }
    assert "text" not in storage_mgr.validate_preset(_sample_preset())["payload"]
    for text, length in ((None, 32), ("   ", 32), (SIGNATURE_TEXT, 48), (SIGNATURE_TEXT, True), (SIGNATURE_TEXT, None)):
        with pytest.raises(ValueError):
            storage_mgr.validate_preset(_signature_preset(text, length))
    random_with_text = {**_sample_preset(), "payload": {"mode": "random", "seed": 42, "logo": None, "text": SIGNATURE_TEXT}}
    with pytest.raises(ValueError, match="text"):
        storage_mgr.validate_preset(random_with_text)


def test_cli_preset_save_and_run_signature_fpr(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    workspace = tmp_path / "workspace"
    folder = _clean_folder(tmp_path)
    monkeypatch.setattr(storage_mgr, "load_preset", functools.partial(storage_mgr.load_preset, workspace=workspace))
    monkeypatch.setattr(storage_mgr, "save_preset", functools.partial(storage_mgr.save_preset, workspace=workspace))
    monkeypatch.setattr(engine, "evaluate_fpr", functools.partial(engine.evaluate_fpr, workspace=workspace))
    runner = CliRunner()
    base = ["preset", "save", "podpis_fpr", "--plan", "fpr", "--source", str(folder), "-p", "lsb", "--no-attacks"]

    missing_text = runner.invoke(cli_app.app, [*base, "--payload", "signature"])
    assert missing_text.exit_code != 0
    saved = runner.invoke(cli_app.app, [*base, "--payload", "signature", "--text", f" {SIGNATURE_TEXT} ", "--signature-bits", "32"])
    assert saved.exit_code == 0, saved.output
    payload = storage_mgr.load_preset("podpis_fpr")["payload"]
    assert payload["text"] == SIGNATURE_TEXT and payload["signature_bits"] == 32

    run = runner.invoke(cli_app.app, ["preset", "run", "podpis_fpr"])
    assert run.exit_code == 0, run.output
    rows = storage_mgr.read_signature_results(storage_mgr.current_dir(workspace))
    assert len(rows) == 3 and not rows["marked"].map(storage_mgr.as_bool).any()
    assert set(rows["signature_bits"].astype(int)) == {32}
    assert storage_mgr.read_manifest(storage_mgr.current_dir(workspace))["payload"]["text"] == SIGNATURE_TEXT


def test_gui_signature_helpers_preview_panel_and_readiness() -> None:
    from gui import views as ui

    assert ui.signature_preview_values("   ", 64, "A") is None
    preview = ui.signature_preview_values(" abc ", 32, "B")
    assert preview is not None
    assert preview.digest == SHA3_256_ABC_HEX[:8]
    assert (preview.copies, preview.tau_bits) == (4096 // 32, metrics.signature_threshold(32))
    assert preview.false_alarm == pytest.approx(metrics.binomial_fpr(32, preview.tau_bits / 32))
    assert preview.false_alarm <= metrics.FPR_TARGET
    assert [label.split(" =")[0] for label, *_ in ui.signature_preview_badges(preview)] == ["L", "r", "τ_L", "P_fa"]

    differing = report_mgr.differing_digits("3a985da7", "3a98ffa7")
    assert ui.digest_markdown("3a98ffa7", differing) == "3a98:red[**ff**]a7"
    assert ui.digest_markdown(SHA3_256_ABC_HEX[:16]) == f"{SHA3_256_ABC_HEX[:8]} {SHA3_256_ABC_HEX[8:16]}"

    signature = ui.PayloadSettings("A", engine.PAYLOAD_SIGNATURE, 42, "", 64)
    assert ui.payload_missing(signature, "krok 2. Ładunek") == ["treść podpisu (krok 2. Ładunek)"]
    assert ui.payload_missing(ui.PayloadSettings("A", engine.PAYLOAD_SIGNATURE, 42, SIGNATURE_TEXT, 64), "krok") == []
    assert ui.payload_missing(ui.PayloadSettings("A", engine.PAYLOAD_RANDOM, 42), "krok") == []
    assert ui.payload_warnings(ui.PayloadSettings("A", engine.PAYLOAD_SIGNATURE, 42, SIGNATURE_TEXT, 256)) == []
    assert ui.PayloadSettings("A", engine.PAYLOAD_RANDOM, 42).signature_options == {}
    assert ui.PayloadSettings("B", engine.PAYLOAD_SIGNATURE, 42, SIGNATURE_TEXT, 128).signature_options == {
        "text": SIGNATURE_TEXT,
        "signature_bits": 128,
    }
    entry = engine.make_payload(engine.PAYLOAD_SIGNATURE, text=SIGNATURE_TEXT, signature_bits=64).manifest_entry()
    assert ui.format_payload(entry) == f"signature, L=64, „{SIGNATURE_TEXT}”"

    check = engine.SignatureCheck(64, "3a985da74fe225b2", "3a985da74fe225b3", 16, 1, 1, 1 / 64, 19, True, False)
    readout = ui.signature_readout_from_check(check, 0.02)
    assert readout.differing_digits == (False,) * 15 + (True,)
    labels = [label for label, *_ in ui.signature_badges(readout)]
    assert labels == ["HD/L 1/64", "τ_L 19", "podpis potwierdzony: tak", "odczyt dokładny: nie", "BER kanału 0.0200", "remisy 1"]


def test_gui_signature_preset_roundtrip_and_trimmed_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, gui_dataset: str
) -> None:
    import streamlit as st

    from gui import views as ui

    plugins = engine.discover_plugins()
    fake_state: dict[str, Any] = {}
    monkeypatch.setattr(st, "session_state", fake_state)
    preset = storage_mgr.validate_preset(
        {**_signature_preset(signature_bits=128), "source": gui_dataset, "plugins": [{"plugin": "dwt", "params": {}}]}
    )

    warnings = ui.apply_preset_to_state(
        preset,
        plugins,
        plan_label="Analiza FPR (obrazy nieznakowane)",
        uses_folder=True,
        allow_plugin_ranges=False,
        allow_attack_ranges=False,
    )
    assert warnings == []
    config = ui.shared_configuration(plugins, allow_plugin_ranges=False, allow_attack_ranges=False)
    assert (config.payload.mode, config.payload.text, config.payload.signature_bits) == ("signature", SIGNATURE_TEXT, 128)
    assert {ui.CONFIG_SIGNATURE_TEXT_KEY, ui.CONFIG_SIGNATURE_BITS_KEY} <= fake_state[ui.CONFIG_REGISTRY_KEY]

    back = ui.build_preset_payload("podpis_gui", "", "fpr", config.folder or tmp_path, config, with_attacks=False)
    storage_mgr.save_preset("podpis_gui", back, workspace=tmp_path)
    assert storage_mgr.load_preset("podpis_gui", workspace=tmp_path)["payload"] == preset["payload"]

    fake_state[ui.CONFIG_SIGNATURE_TEXT_KEY] = f"\t{SIGNATURE_TEXT}  "
    ui._strip_text_state(ui.CONFIG_SIGNATURE_TEXT_KEY)
    assert fake_state[ui.CONFIG_SIGNATURE_TEXT_KEY] == SIGNATURE_TEXT
    manifest = {"payload": engine.make_payload(engine.PAYLOAD_SIGNATURE, text=SIGNATURE_TEXT, signature_bits=64).manifest_entry()}
    from_manifest = ui.build_preset_from_manifest("z_sesji", "", {**manifest, "mode": "fpr", "images": ["src/example.png"], "profile": "A", "plugins": []})
    assert from_manifest["payload"]["text"] == SIGNATURE_TEXT and from_manifest["payload"]["signature_bits"] == 64


def test_hidden_plugin_import_and_discovery_do_not_import_torch(tmp_path: Path) -> None:
    probe = "\n".join(
        [
            "import sys",
            "from pathlib import Path",
            "from core import engine",
            "from plugins.deep_learning import hidden_plugin",
            "assert 'hidden' in engine.discover_plugins(Path(sys.argv[1]))",
            "assert 'torch' not in sys.modules, 'torch zaimportowany przy imporcie lub wykrywaniu wtyczek'",
        ]
    )

    completed = subprocess.run(
        [sys.executable, "-c", probe, str(tmp_path)], cwd=PROJECT_ROOT, capture_output=True, text=True, check=False
    )

    assert completed.returncode == 0, completed.stderr


@pytest.mark.parametrize("name", list(hidden_plugin.NETWORK_CLASS_FACTORIES))
def test_hidden_network_class_is_cached_module_attribute(name: str) -> None:
    import torch

    network_class = getattr(hidden_plugin, name)

    assert network_class is getattr(hidden_plugin, name)
    assert issubclass(network_class, torch.nn.Module)
    assert (network_class.__module__, network_class.__qualname__) == (hidden_plugin.__name__, name)


def test_hidden_module_rejects_unknown_attribute() -> None:
    with pytest.raises(AttributeError):
        getattr(hidden_plugin, "NieznanaSiec")


def test_training_script_builds_plugin_network_classes() -> None:
    from training import train_hidden

    assert train_hidden.Encoder is hidden_plugin.Encoder
    assert train_hidden.Decoder is hidden_plugin.Decoder
    assert isinstance(train_hidden.Encoder(), hidden_plugin.Encoder)
    assert isinstance(train_hidden.Decoder(), hidden_plugin.Decoder)


def _unexpected_checkpoint_load(*args: Any, **kwargs: Any) -> NoReturn:
    raise AssertionError("Wagi wczytane mimo błędnego parametru lub niezgodnej sumy SHA-256.")


@pytest.mark.parametrize(
    "params",
    [
        {"strength": True},
        {"strength": math.nan},
        {"strength": "1.0"},
        {"checkpoint": "inny.pt"},
        {"device": "tpu"},
        {"device": True},
    ],
    ids=["strength-bool", "strength-nan", "strength-str", "checkpoint", "device", "device-bool"],
)
def test_hidden_plugin_rejects_invalid_params_before_loading_weights(
    params: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(hidden_plugin.WatermarkPlugin, "_load_checkpoint", _unexpected_checkpoint_load)

    with pytest.raises(ValueError):
        hidden_plugin.WatermarkPlugin(**params)


@pytest.fixture(scope="module")
def hidden_default() -> BasePlugin:
    """Wtyczka HiDDeN z wagami domyślnymi (jedno wczytanie checkpointu na moduł testów)."""
    return hidden_plugin.WatermarkPlugin()


@requires_hidden_weights
@pytest.mark.parametrize(
    ("payload", "error"),
    [
        ([0, 1] * 512, TypeError),
        (np.zeros(1024, dtype=np.int64), ValueError),
        (np.zeros((32, 32), dtype=np.uint8), ValueError),
        (np.full(1024, 2, dtype=np.uint8), ValueError),
    ],
    ids=["list", "int64", "2d", "non-bit"],
)
def test_hidden_plugin_validates_payload_like_base_plugin(
    hidden_default: BasePlugin, example_cover: np.ndarray, payload: Any, error: type[Exception]
) -> None:
    with pytest.raises(error):
        hidden_default.embed(example_cover, payload)


@requires_hidden_weights
@pytest.mark.parametrize(
    ("image", "error"),
    [
        (np.zeros((512, 512, 3), dtype=np.uint8).tolist(), TypeError),
        (np.zeros((512, 512, 3), dtype=np.float32), ValueError),
        (np.zeros((512, 512), dtype=np.uint8), ValueError),
    ],
    ids=["list", "float32", "luminance"],
)
def test_hidden_plugin_validates_images_like_base_plugin(
    hidden_default: BasePlugin, image: Any, error: type[Exception]
) -> None:
    with pytest.raises(error):
        hidden_default.extract(image)


def _fake_meta_checkpoint(folder: Path, monkeypatch: pytest.MonkeyPatch) -> bytes:
    """Plik ``hidden_replicate.pth`` o dowolnej zawartości w ``folder`` jako katalog wag wtyczki."""
    content = b"niepelny plik wag"
    (folder / hidden_plugin.META_CHECKPOINT).write_bytes(content)
    monkeypatch.setattr(hidden_plugin, "CHECKPOINTS_DIR", folder)
    return content


def test_hidden_checkpoint_with_wrong_digest_is_rejected_before_torch_load(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import torch

    content = _fake_meta_checkpoint(tmp_path, monkeypatch)
    monkeypatch.setattr(torch, "load", _unexpected_checkpoint_load)

    with pytest.raises(ValueError, match="SHA-256") as raised:
        hidden_plugin.WatermarkPlugin()

    message = str(raised.value)
    assert hashlib.sha256(content).hexdigest() in message
    assert hidden_plugin.CHECKPOINT_SHA256[hidden_plugin.META_CHECKPOINT] in message
    assert hidden_plugin.META_CHECKPOINT_URL in message


def test_hidden_checkpoint_with_matching_digest_loads_verified_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import torch

    content = _fake_meta_checkpoint(tmp_path, monkeypatch)
    monkeypatch.setitem(
        hidden_plugin.CHECKPOINT_SHA256, hidden_plugin.META_CHECKPOINT, hashlib.sha256(content).hexdigest()
    )
    loaded: list[bytes] = []

    def record_load(source: Any, **kwargs: Any) -> dict[str, Any]:
        loaded.append(source.read())
        return {}

    monkeypatch.setattr(torch, "load", record_load)

    with pytest.raises(ValueError, match="Nieznany format checkpointu"):
        hidden_plugin.WatermarkPlugin()

    assert loaded == [content]
