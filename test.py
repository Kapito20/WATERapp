"""Szybka weryfikacja pojedynczej wtyczki znakowania wodnego WMBench-ET.

Uruchomienie:
    python test.py --plugin plugins/classic/lsb_plugin.py [--profile A|B|C]

Skrypt odtwarza minimalny potok bez ataków: obraz nośny 512x512 (pomost YCbCr
dla wtyczek "Grayscale"), ładunek z logo według profilu, embed() i extract().
Sprawdza zgodność z kontraktem wtyczki, determinizm oraz raportuje PSNR, SSIM
i BER. Kod wyjścia 0 oznacza zaliczenie wszystkich kontroli.
"""

from __future__ import annotations

import argparse
import importlib
import importlib.util
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any, Callable

import cv2
import numpy as np
from skimage.metrics import peak_signal_noise_ratio, structural_similarity

PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_COVER = PROJECT_ROOT / "src" / "example.png"
DEFAULT_LOGO = PROJECT_ROOT / "src" / "logo.png"
COVER_SIZE = 512


@dataclass(frozen=True)
class PayloadProfile:
    """Definicja profilu ładunku: bok logo i głębia bitowa piksela."""

    key: str
    side: int
    bits_per_pixel: int

    @property
    def config_name(self) -> str:
        return f"Profile_{self.key}"

    @property
    def length(self) -> int:
        return self.side * self.side * self.bits_per_pixel


PROFILES: dict[str, PayloadProfile] = {
    "A": PayloadProfile("A", 32, 1),
    "B": PayloadProfile("B", 64, 1),
    "C": PayloadProfile("C", 64, 8),
}


@dataclass
class VerificationReport:
    """Zbiór wyników kontroli kontraktu oraz metryk."""

    checks: list[tuple[str, bool, str]] = field(default_factory=list)
    metrics: list[tuple[str, str]] = field(default_factory=list)

    def check(self, name: str, passed: bool, detail: str = "") -> None:
        self.checks.append((name, passed, detail))

    def metric(self, name: str, value: str) -> None:
        self.metrics.append((name, value))

    @property
    def passed(self) -> bool:
        return all(passed for _, passed, _ in self.checks)

    def render(self) -> str:
        lines = ["", "Kontrole:"]
        for name, passed, detail in self.checks:
            status = "OK  " if passed else "FAIL"
            suffix = f" ({detail})" if detail else ""
            lines.append(f"  [{status}] {name}{suffix}")
        lines.append("")
        lines.append("Metryki:")
        width = max((len(name) for name, _ in self.metrics), default=0)
        for name, value in self.metrics:
            lines.append(f"  {name.ljust(width)} : {value}")
        lines.append("")
        lines.append("WYNIK: " + ("ZALICZONO" if self.passed else "NIEZALICZONO"))
        return "\n".join(lines)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Weryfikacja wtyczki znakowania wodnego WMBench-ET.")
    parser.add_argument("--plugin", required=True, type=Path, help="Ścieżka do pliku .py wtyczki.")
    parser.add_argument("--profile", choices=sorted(PROFILES), default="A", help="Profil ładunku (domyślnie A).")
    parser.add_argument("--image", type=Path, default=DEFAULT_COVER, help="Obraz nośny (domyślnie src/example.png).")
    parser.add_argument("--logo", type=Path, default=DEFAULT_LOGO, help="Logo znaku wodnego (domyślnie src/logo.png).")
    parser.add_argument("--max-ber", type=float, default=0.01, help="Maksymalny dopuszczalny BER bez ataku.")
    return parser.parse_args(argv)

'''a tutaj sobie testuje pre comit'''
def load_plugin_module(plugin_path: Path) -> ModuleType:
    """Importuje wtyczkę jako moduł pakietu, jeśli leży w projekcie, w przeciwnym razie z pliku."""
    resolved = plugin_path.resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"Nie znaleziono pliku wtyczki: {plugin_path}")
    try:
        dotted_name = ".".join(resolved.relative_to(PROJECT_ROOT).with_suffix("").parts)
        return importlib.import_module(dotted_name)
    except ValueError:
        spec = importlib.util.spec_from_file_location(resolved.stem, resolved)
        if spec is None or spec.loader is None:
            raise ImportError(f"Nie można załadować wtyczki: {plugin_path}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module


def read_image(path: Path, flags: int) -> np.ndarray:
    image = cv2.imread(str(path), flags)
    if image is None:
        raise FileNotFoundError(f"Nie można wczytać obrazu: {path}")
    return image


def load_cover_rgb(path: Path) -> np.ndarray:
    bgr = read_image(path, cv2.IMREAD_COLOR)
    resized = cv2.resize(bgr, (COVER_SIZE, COVER_SIZE), interpolation=cv2.INTER_AREA)
    return cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)


def build_payload_bits(logo_path: Path, profile: PayloadProfile) -> np.ndarray:
    """Rzutuje logo na jednowymiarowy wektor bitów zgodny z profilem."""
    gray = read_image(logo_path, cv2.IMREAD_GRAYSCALE)
    logo = cv2.resize(gray, (profile.side, profile.side), interpolation=cv2.INTER_AREA)
    if profile.bits_per_pixel == 8:
        return np.unpackbits(logo.flatten()).astype(np.uint8)
    _, binary = cv2.threshold(logo, 0, 1, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return binary.flatten().astype(np.uint8)


def uses_luminance_bridge(config: dict[str, Any]) -> bool:
    return config.get("supported_colorspaces", ["RGB"])[0] == "Grayscale"


def split_luminance(cover_rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    ycrcb = cv2.cvtColor(cover_rgb, cv2.COLOR_RGB2YCrCb)
    return np.ascontiguousarray(ycrcb[..., 0]), ycrcb


def merge_luminance(y_channel: np.ndarray, ycrcb: np.ndarray) -> np.ndarray:
    merged = ycrcb.copy()
    merged[..., 0] = y_channel
    return cv2.cvtColor(merged, cv2.COLOR_YCrCb2RGB)


def timed(call: Callable[[], np.ndarray]) -> tuple[np.ndarray, float]:
    start = time.perf_counter()
    result = call()
    return result, (time.perf_counter() - start) * 1000.0


def bit_error_rate(reference: np.ndarray, extracted: np.ndarray) -> float:
    return float(np.mean(reference != extracted))


def describe_array(array: Any) -> str:
    if not isinstance(array, np.ndarray):
        return f"typ {type(array).__name__}"
    return f"shape={array.shape}, dtype={array.dtype}"


def verify_plugin(args: argparse.Namespace) -> VerificationReport:
    report = VerificationReport()
    profile = PROFILES[args.profile]

    module = load_plugin_module(args.plugin)
    config: dict[str, Any] = getattr(module, "PLUGIN_CONFIG", None) or {}
    plugin_class = getattr(module, "WatermarkPlugin", None)
    report.check("PLUGIN_CONFIG zdefiniowany", bool(config))
    report.check("Klasa WatermarkPlugin zdefiniowana", plugin_class is not None)
    if plugin_class is None:
        return report

    supported_profiles = config.get("supported_profiles", [])
    report.check(
        f"Profil {profile.config_name} wspierany",
        profile.config_name in supported_profiles,
        f"deklarowane: {supported_profiles}",
    )

    cover_rgb = load_cover_rgb(args.image)
    payload_bits = build_payload_bits(args.logo, profile)
    bridge = uses_luminance_bridge(config)
    if bridge:
        plugin_input, ycrcb = split_luminance(cover_rgb)
    else:
        plugin_input, ycrcb = cover_rgb, None
    pristine_input = plugin_input.copy()

    plugin = plugin_class()
    watermarked, embed_ms = timed(lambda: plugin.embed(plugin_input, payload_bits))
    report.check("embed() nie modyfikuje wejścia in-place", np.array_equal(plugin_input, pristine_input))
    embed_contract_ok = (
        isinstance(watermarked, np.ndarray)
        and watermarked.dtype == np.uint8
        and watermarked.shape == plugin_input.shape
    )
    report.check(
        "embed() zwraca uint8 o kształcie wejścia",
        embed_contract_ok,
        f"otrzymano {describe_array(watermarked)}",
    )
    if not embed_contract_ok:
        return report

    extracted, extract_ms = timed(lambda: plugin.extract(watermarked, expected_length=profile.length))
    extract_contract_ok = (
        isinstance(extracted, np.ndarray)
        and extracted.dtype == np.uint8
        and extracted.shape == (profile.length,)
        and bool(np.isin(extracted, (0, 1)).all())
    )
    report.check(
        f"extract() zwraca uint8 {{0,1}} o kształcie ({profile.length},)",
        extract_contract_ok,
        f"otrzymano {describe_array(extracted)}",
    )

    fresh_plugin = plugin_class()
    report.check(
        "Determinizm embed()",
        np.array_equal(watermarked, fresh_plugin.embed(plugin_input.copy(), payload_bits)),
    )
    if extract_contract_ok:
        report.check(
            "Ekstrakcja ślepa (nowa instancja daje te same bity)",
            np.array_equal(extracted, fresh_plugin.extract(watermarked.copy(), expected_length=profile.length)),
        )

    watermarked_rgb = merge_luminance(watermarked, ycrcb) if bridge else watermarked
    report.metric("Profil", f"{profile.config_name} ({profile.length} bitów)")
    report.metric("Przestrzeń wtyczki", "Y z YCbCr" if bridge else "RGB")
    report.metric("PSNR (RGB) [dB]", f"{peak_signal_noise_ratio(cover_rgb, watermarked_rgb, data_range=255):.2f}")
    report.metric("SSIM (RGB)", f"{structural_similarity(cover_rgb, watermarked_rgb, channel_axis=2, data_range=255):.4f}")
    if bridge:
        report.metric("PSNR (Y) [dB]", f"{peak_signal_noise_ratio(plugin_input, watermarked, data_range=255):.2f}")
    report.metric("Czas embed() [ms]", f"{embed_ms:.1f}")
    report.metric("Czas extract() [ms]", f"{extract_ms:.1f}")

    if extract_contract_ok:
        capacity = int(config.get("max_capacity_bits", profile.length))
        evaluated_bits = min(profile.length, capacity)
        ber = bit_error_rate(payload_bits[:evaluated_bits], extracted[:evaluated_bits])
        report.metric("BER (bez ataku)", f"{ber:.6f} na {evaluated_bits} bitach")
        report.check(f"BER <= {args.max_ber}", ber <= args.max_ber, f"BER={ber:.6f}")

    return report


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    report = verify_plugin(args)
    print(f"Wtyczka: {args.plugin}")
    print(report.render())
    return 0 if report.passed else 1


if __name__ == "__main__":
    sys.exit(main())
