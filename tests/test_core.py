"""Testy rdzenia: konwersja YCbCr, rzutowanie ładunku na bity, wymiary macierzy, ataki i silnik potoku."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from core import attack_mgr, engine, image_mgr, metrics, payload_mgr, storage_mgr

PROJECT_ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_IMAGE = PROJECT_ROOT / "src" / "example.png"
EXAMPLE_LOGO = PROJECT_ROOT / "src" / "logo.png"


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


def test_load_image_forces_512_rgb(example_cover: np.ndarray) -> None:
    assert example_cover.shape == image_mgr.COVER_SHAPE_RGB
    assert example_cover.dtype == np.uint8


def test_ycbcr_round_trip_error_at_most_one_level(example_cover: np.ndarray) -> None:
    y_channel, chroma = image_mgr.split_luminance(example_cover)

    restored = image_mgr.merge_luminance(y_channel, chroma)

    assert y_channel.shape == image_mgr.COVER_SHAPE_Y
    assert restored.shape == example_cover.shape
    assert np.abs(restored.astype(np.int16) - example_cover.astype(np.int16)).max() <= 1


def test_grayscale_round_trip_is_lossless() -> None:
    gray = np.random.default_rng(1).integers(0, 256, image_mgr.COVER_SHAPE_Y, dtype=np.uint8)
    cover = image_mgr.to_cover(gray)

    y_channel, chroma = image_mgr.split_luminance(cover)
    restored = image_mgr.merge_luminance(y_channel, chroma)

    np.testing.assert_array_equal(y_channel, gray)
    np.testing.assert_array_equal(restored, cover)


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


def test_attack_registry_is_closed_list_of_eight() -> None:
    assert attack_mgr.attack_names() == [
        "jpeg",
        "gaussian_noise",
        "salt_pepper",
        "gaussian_blur",
        "median",
        "rotation",
        "scaling",
        "cropping",
    ]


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


def test_new_embed_clears_current_session(tmp_path: Path) -> None:
    engine.run(EXAMPLE_IMAGE, ["dct"], ENGINE_ATTACKS, workspace=tmp_path)
    session = storage_mgr.current_dir(tmp_path)
    stray_file = session / "stray.txt"
    stray_file.write_text("pozostałość poprzedniej analizy", encoding="utf-8")

    engine.embed(EXAMPLE_IMAGE, ["dct"], workspace=tmp_path)

    assert sorted(entry.name for entry in session.iterdir()) == sorted(
        [storage_mgr.COVER_STAGE, storage_mgr.EMBEDDED_STAGE, storage_mgr.MANIFEST_NAME]
    )
    assert storage_mgr.read_manifest(session)["stages_done"] == [engine.STAGE_EMBED]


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


def test_results_csv_has_16_columns_and_none_row_per_combination(run_workspace: Path) -> None:
    results_file = storage_mgr.results_path(storage_mgr.current_dir(run_workspace))

    results = pd.read_csv(results_file)
    none_rows = results[results["attack"] == metrics.NO_ATTACK]

    assert tuple(results.columns) == storage_mgr.RESULT_COLUMNS
    assert len(results.columns) == 16
    assert len(results) == len(ENGINE_PLUGINS) * (len(ENGINE_ATTACKS) + 1)
    assert len(none_rows) == len(ENGINE_PLUGINS)
    assert none_rows[["plugin", "params"]].drop_duplicates().shape[0] == len(ENGINE_PLUGINS)
