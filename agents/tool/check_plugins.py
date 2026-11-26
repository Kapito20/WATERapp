"""Zbiorcza weryfikacja wtyczek przez test.py z wynikiem w jednym wierszu na przebieg.

Uruchomienie:
    python agents/tool/check_plugins.py                       # wszystkie wtyczki z plugins/classic/
    python agents/tool/check_plugins.py plugins/classic/dct_plugin.py --calibration
    python agents/tool/check_plugins.py --profiles A B C -- --max-ber 0.02

Dla każdej wtyczki uruchamia `test.verify_plugin` dla każdego zadeklarowanego profilu
z listy `--profiles` (domyślnie A i B). `--calibration` dodaje `--psnr-range 39 41`
(kontrole PSNR i SSIM) wyłącznie przebiegom profilu A wtyczek spoza domeny `Spatial`
(kalibracja siły, `01_PROJECT_ASSUMPTIONS.md` §4.4); przedział, profil i domeny bez kalibracji
to wspólne stałe `test_plugin.py`.
Argumenty po `--` trafiają bez zmian do test.py. Szczegóły nieudanego przebiegu:
`python test.py --plugin <ścieżka> --profile <X>`.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

import test as plugin_test  # noqa: E402
import test_plugin  # noqa: E402

CALIBRATION_ARGS = ["--psnr-range", *(f"{bound:g}" for bound in test_plugin.CALIBRATION_PSNR_DB)]
SUMMARY_METRIC_PREFIXES = ("PSNR (RGB)", "SSIM (RGB)", "BER (bez ataku)", "NCC", "BER po")


def discover_plugins(paths: list[Path]) -> list[Path]:
    if paths:
        return paths
    return sorted((PROJECT_ROOT / "plugins" / "classic").glob("*_plugin.py"))


def declared_profiles(config: dict[str, Any], requested: list[str]) -> list[str]:
    declared = set(config.get("supported_profiles", []))
    return [key for key in requested if plugin_test.PROFILES[key].config_name in declared]


def compact_metrics(report: Any) -> str:
    selected = [
        f"{name.split(' [')[0]}={value.split(' na ')[0]}"
        for name, value in report.metrics
        if name.startswith(SUMMARY_METRIC_PREFIXES)
    ]
    return "  ".join(selected)


def failed_checks(report: Any) -> list[str]:
    return [f"{name} ({detail})" if detail else name for name, passed, detail in report.checks if not passed]


def run_one(plugin_path: Path, profile_key: str, extra_args: list[str]) -> tuple[bool, str]:
    argv = ["--plugin", str(plugin_path), "--profile", profile_key, *extra_args]
    report = plugin_test.verify_plugin(plugin_test.parse_args(argv))
    summary = compact_metrics(report)
    failures = failed_checks(report)
    if failures:
        summary += "\n      FAIL: " + "\n      FAIL: ".join(failures)
    return report.passed, summary


def check_plugin(plugin_path: Path, profiles: list[str], calibration: bool, extra_args: list[str]) -> bool:
    try:
        config = getattr(plugin_test.load_plugin_module(plugin_path), "PLUGIN_CONFIG", {}) or {}
    except Exception as error:
        print(f"{plugin_path.name:<24} BŁĄD IMPORTU: {error}")
        return False
    calibrated_domain = calibration and config.get("domain") not in test_plugin.UNCALIBRATED_DOMAINS
    keys = declared_profiles(config, profiles)
    if not keys:
        print(f"{plugin_path.name:<24} brak profili z listy {profiles} w supported_profiles")
        return False
    all_passed = True
    for key in keys:
        run_args = [*extra_args, *CALIBRATION_ARGS] if calibrated_domain and key == test_plugin.CALIBRATION_PROFILE else extra_args
        try:
            passed, summary = run_one(plugin_path, key, run_args)
        except Exception as error:
            passed, summary = False, f"WYJĄTEK: {type(error).__name__}: {error}"
        all_passed &= passed
        print(f"{plugin_path.name:<24} {key}  {'OK  ' if passed else 'FAIL'}  {summary}")
    return all_passed


def parse_args(argv: list[str]) -> tuple[argparse.Namespace, list[str]]:
    own, passthrough = argv, []
    if "--" in argv:
        split = argv.index("--")
        own, passthrough = argv[:split], argv[split + 1:]
    parser = argparse.ArgumentParser(description="Zbiorcza weryfikacja wtyczek przez test.py.")
    parser.add_argument("plugins", nargs="*", type=Path, help="Pliki wtyczek (domyślnie plugins/classic/*_plugin.py).")
    parser.add_argument("--profiles", nargs="+", default=["A", "B"], choices=sorted(plugin_test.PROFILES))
    low, high = test_plugin.CALIBRATION_PSNR_DB
    uncalibrated = ", ".join(sorted(test_plugin.UNCALIBRATED_DOMAINS))
    parser.add_argument(
        "--calibration",
        action="store_true",
        help=f"Sprawdź PSNR {low:g}–{high:g} dB i SSIM >= {plugin_test.metrics.SSIM_MIN} "
        f"na profilu {test_plugin.CALIBRATION_PROFILE} wtyczek spoza {uncalibrated}.",
    )
    return parser.parse_args(own), passthrough


def main(argv: list[str] | None = None) -> int:
    plugin_test.use_utf8_console_streams()
    args, passthrough = parse_args(sys.argv[1:] if argv is None else argv)
    plugins = discover_plugins(args.plugins)
    if not plugins:
        print("Nie znaleziono wtyczek.")
        return 1
    results = [check_plugin(path, args.profiles, args.calibration, passthrough) for path in plugins]
    print(f"\nZaliczone wtyczki: {sum(results)}/{len(results)}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
