"""Pełna weryfikacja nowej wtyczki znakowania przed przyjęciem do ``workspace/plugins/`` (``plugin.md`` §7).

Uruchomienie:
    python test_plugin.py --plugin <katalog>/<klucz>_plugin.py [--workspace workspace] [--json]

Kolejne grupy kontroli; grupa niezaliczona zatrzymuje następne:
1. Plik: nazwa ``<klucz>_plugin.py`` (klucz: małe litery ASCII, cyfry i ``_``), składnia Pythona w UTF-8.
2. Skan statyczny (bez wykonania kodu): importy wyłącznie z ``ALLOWED_IMPORTS``, brak wywołań I/O,
   konsoli i ``eval``/``exec`` oraz globalnego generatora ``numpy.random`` (``plugin.md`` §3, §6),
   ``PLUGIN_CONFIG`` i klasa ``WatermarkPlugin`` na poziomie modułu.
3. Import i rejestr: import modułu, klucze ``PLUGIN_CONFIG`` wymagane przez silnik, klasa dziedzicząca
   po ``BasePlugin``, klucz różny od kluczy wtyczek bazowych, ``name`` różne od ``name`` pozostałych
   wtyczek z ``--workspace`` (wtyczka użytkownika o tym samym kluczu jest aktualizowana). Plik wtyczki
   bazowej z ``plugins/<podkatalog>/`` jest weryfikowany ponownie bez kontroli unikalności.
4. Kontrakt: profile z ``payload_mgr.PROFILES``, ``test.verify_plugin`` dla każdego zadeklarowanego
   profilu (``plugin.md`` §5) oraz ``ValueError`` z ``__init__()`` dla wartości spoza ``min``/``max``/``choices``.
5. Silnik: kopia w tymczasowym ``workspace/plugins/`` (wtyczka bazowa – bez kopii), wykrycie przez ``engine.discover_plugins`` i
   ``engine.run`` na ``src/example.png`` z 8 atakami dla każdego profilu: bez błędów, wiersz ``none``
   i wiersz każdego ataku w ``results.csv``.

PSNR i SSIM profilu A poza progami kalibracji (39–41 dB, SSIM ≥ 0.95; poza domeną ``Spatial``) oraz
BER wiersza ``none`` w silniku powyżej ``metrics.BER_MAX_UNATTACKED`` dają ostrzeżenie, nie odrzucenie
(decyzja użytkownika 2026-11-24). Skan statyczny wymusza izolację Zero I/O, ale nie jest piaskownicą:
import wtyczki wykonuje jej kod z uprawnieniami użytkownika. Kod wyjścia 0 oznacza przyjęcie wtyczki.
"""

from __future__ import annotations

import argparse
import ast
import contextlib
import io
import json
import re
import shutil
import sys
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import test as contract_test
from core import attack_mgr, engine, metrics, payload_mgr, storage_mgr
from plugins.base_plugin import BasePlugin

PROJECT_ROOT = Path(__file__).resolve().parent
EXAMPLE_IMAGE = PROJECT_ROOT / "src" / "example.png"
PLUGIN_SUFFIX = engine.PLUGIN_FILE_SUFFIX
KEY_PATTERN = re.compile(r"[a-z][a-z0-9_]*")

ALLOWED_IMPORTS: tuple[str, ...] = (
    "__future__",
    "abc",
    "collections",
    "dataclasses",
    "enum",
    "functools",
    "itertools",
    "math",
    "numbers",
    "typing",
    "numpy",
    "cv2",
    "pywt",
    "scipy",
    "skimage",
    "torch",
    "torchvision",
    "plugins.base_plugin",
)
"""Moduły dozwolone we wtyczce: biblioteka standardowa bez I/O, biblioteki obliczeniowe z ``requirements.txt``, kontrakt."""
FORBIDDEN_CALLS = frozenset(
    {"open", "print", "input", "exec", "eval", "compile", "__import__", "breakpoint", "exit", "quit"}
)
FORBIDDEN_METHODS = frozenset(
    {
        "imread", "imreadmulti", "imwrite", "imwritemulti", "imshow", "namedWindow", "waitKey",
        "VideoCapture", "VideoWriter", "load", "save", "savez", "savez_compressed", "savetxt",
        "loadtxt", "genfromtxt", "fromfile", "tofile", "memmap",
    }
)
NUMPY_RANDOM = "numpy.random"
ALLOWED_NUMPY_RANDOM = frozenset(
    {"default_rng", "Generator", "SeedSequence", "BitGenerator", "PCG64", "PCG64DXSM", "Philox", "SFC64", "MT19937"}
)
REQUIRED_CONFIG_KEYS: tuple[str, ...] = (*engine.REQUIRED_CONFIG_KEYS, "requires_gpu")
INVALID_CHOICE = "__poza_choices__"

GROUP_FILE = "Plik"
GROUP_STATIC = "Skan statyczny"
GROUP_REGISTRY = "Import i rejestr"
GROUP_CONTRACT = "Kontrakt"
GROUP_ENGINE = "Silnik"
GROUP_RUN = "Testy"

UNCALIBRATED_DOMAINS = frozenset({"Spatial"})
CALIBRATION_PROFILE = "A"
CALIBRATION_PSNR_DB: tuple[float, float] = (39.0, 41.0)
PSNR_METRIC = "PSNR (RGB) [dB]"
SSIM_METRIC = "SSIM (RGB)"
REPORTED_METRIC_PREFIXES = ("PSNR (RGB)", "SSIM (RGB)", "BER (bez ataku)", "NCC (bez ataku)", "BER po RGB")
ERROR_PREVIEW = 3


@dataclass
class PluginTestReport:
    """Kontrole, metryki i ostrzeżenia jednego przebiegu; format ``--json`` odczytuje ``engine.install_plugin``."""

    plugin: Path
    key: str
    checks: list[engine.PluginCheck] = field(default_factory=list)
    metrics: list[tuple[str, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return bool(self.checks) and all(check.passed for check in self.checks)

    def check(self, group: str, name: str, passed: bool, detail: str = "") -> bool:
        self.checks.append(engine.PluginCheck(group, name, bool(passed), detail))
        return bool(passed)

    def metric(self, name: str, value: str) -> None:
        self.metrics.append((name, value))

    def warn(self, message: str) -> None:
        self.warnings.append(message)

    def to_json(self) -> str:
        """Jedna linia JSON w ASCII (niezależna od kodowania konsoli Windows)."""
        payload = {
            "plugin": str(self.plugin),
            "key": self.key,
            "passed": self.passed,
            "checks": [asdict(check) for check in self.checks],
            "metrics": [list(item) for item in self.metrics],
            "warnings": self.warnings,
        }
        return json.dumps(payload, ensure_ascii=True)

    def render(self) -> str:
        lines = [f"Wtyczka: {self.plugin}", "", "Kontrole:"]
        group = None
        for check in self.checks:
            if check.group != group:
                group = check.group
                lines.append(f"  {group}:")
            status = "OK  " if check.passed else "FAIL"
            suffix = f" ({check.detail})" if check.detail else ""
            lines.append(f"    [{status}] {check.name}{suffix}")
        if self.metrics:
            width = max(len(name) for name, _ in self.metrics)
            lines += ["", "Metryki (informacyjne):", *(f"  {name.ljust(width)} : {value}" for name, value in self.metrics)]
        if self.warnings:
            lines += ["", "Ostrzeżenia:", *(f"  - {warning}" for warning in self.warnings)]
        lines += ["", "WYNIK: " + ("PRZYJĘTO" if self.passed else "ODRZUCONO")]
        return "\n".join(lines)


@dataclass(frozen=True)
class StaticFindings:
    """Naruszenia znalezione w drzewie składni modułu wtyczki (``linia n: …``)."""

    imports: list[str]
    calls: list[str]
    randomness: list[str]
    has_config: bool
    has_class: bool


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Pełna weryfikacja nowej wtyczki WATERapp (plugin.md §7).")
    parser.add_argument("--plugin", required=True, type=Path, help="Plik <klucz>_plugin.py wtyczki.")
    parser.add_argument(
        "--workspace",
        type=Path,
        default=storage_mgr.WORKSPACE_DIR,
        help="Katalog workspace/ z wtyczkami użytkownika (unikalność name); domyślnie workspace/.",
    )
    parser.add_argument("--json", action="store_true", help="Raport jako jedna linia JSON (dla engine.install_plugin).")
    return parser.parse_args(argv)


def run_plugin_tests(plugin: Path, workspace: Path = storage_mgr.WORKSPACE_DIR) -> PluginTestReport:
    """Wykonuje kolejno grupy kontroli; niezaliczona grupa zatrzymuje następne."""
    path = Path(plugin).resolve()
    report = PluginTestReport(path, path.stem.removesuffix(PLUGIN_SUFFIX.removesuffix(".py")))
    try:
        _run_groups(report, path, Path(workspace))
    except Exception as error:
        report.check(GROUP_RUN, "Przebieg testów bez nieobsłużonego wyjątku", False, f"{type(error).__name__}: {error}")
    return report


def _run_groups(report: PluginTestReport, path: Path, workspace: Path) -> None:
    tree = check_file(report, path)
    if tree is None or not check_static(report, tree):
        return
    loaded = check_import(report, path)
    if loaded is None:
        return
    config, plugin_class = loaded
    if not check_registry(report, path, config, workspace):
        return
    profiles = check_contract(report, path, config, plugin_class)
    if report.passed:
        check_engine(report, path, profiles)


def check_file(report: PluginTestReport, path: Path) -> ast.Module | None:
    """Grupa 1: plik istnieje, nazwa ``<klucz>_plugin.py``, składnia Pythona w UTF-8."""
    if not report.check(GROUP_FILE, "Plik istnieje", path.is_file(), _failure_detail(path.is_file(), str(path))):
        return None
    well_named = path.name.endswith(PLUGIN_SUFFIX) and KEY_PATTERN.fullmatch(report.key) is not None
    named = report.check(
        GROUP_FILE,
        f"Nazwa <klucz>{PLUGIN_SUFFIX} (klucz: małe litery ASCII, cyfry i _, na początku litera)",
        well_named,
        _failure_detail(
            well_named,
            f"plik {path.name}; szablon plugins/plugin_template.py skopiuj np. jako moj_algorytm{PLUGIN_SUFFIX}",
        ),
    )
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (SyntaxError, UnicodeDecodeError) as error:
        report.check(GROUP_FILE, "Poprawna składnia Pythona (UTF-8)", False, f"{type(error).__name__}: {error}")
        return None
    report.check(GROUP_FILE, "Poprawna składnia Pythona (UTF-8)", True)
    return tree if named else None


def check_static(report: PluginTestReport, tree: ast.Module) -> bool:
    """Grupa 2: skan drzewa składni bez wykonania kodu wtyczki."""
    findings = scan_source(tree)
    allowed = ", ".join(ALLOWED_IMPORTS)
    report.check(GROUP_STATIC, f"Importy wyłącznie z listy: {allowed}", not findings.imports, "; ".join(findings.imports))
    report.check(
        GROUP_STATIC,
        "Brak operacji dyskowych, konsoli i eval/exec (Zero I/O, plugin.md §6)",
        not findings.calls,
        "; ".join(findings.calls),
    )
    report.check(
        GROUP_STATIC,
        "Losowość wyłącznie z np.random.default_rng(self.seed) (plugin.md §3)",
        not findings.randomness,
        "; ".join(findings.randomness),
    )
    absent = [
        name
        for name, present in (
            (engine.PLUGIN_CONFIG_NAME, findings.has_config),
            (engine.PLUGIN_CLASS_NAME, findings.has_class),
        )
        if not present
    ]
    report.check(
        GROUP_STATIC,
        "PLUGIN_CONFIG i klasa WatermarkPlugin na poziomie modułu",
        not absent,
        _failure_detail(not absent, f"brak: {', '.join(absent)}"),
    )
    return report.passed


def scan_source(tree: ast.Module) -> StaticFindings:
    """Zakazane importy, wywołania I/O i globalny generator ``numpy.random`` w drzewie składni modułu."""
    aliases = _module_aliases(tree)
    imports: list[str] = []
    calls: list[str] = []
    randomness: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports += [f"linia {node.lineno}: import {alias.name}" for alias in node.names if not _allowed(alias.name)]
        elif isinstance(node, ast.ImportFrom):
            module = "." * node.level + (node.module or "")
            if node.level or not _allowed(module):
                imports.append(f"linia {node.lineno}: from {module} import …")
            elif module == NUMPY_RANDOM:
                randomness += [
                    f"linia {node.lineno}: from numpy.random import {alias.name}"
                    for alias in node.names
                    if alias.name not in ALLOWED_NUMPY_RANDOM
                ]
        elif isinstance(node, ast.Call):
            forbidden = _forbidden_call(node.func)
            if forbidden:
                calls.append(f"linia {node.lineno}: {forbidden}()")
        if isinstance(node, ast.Attribute):
            member = _numpy_random_member(node, aliases)
            if member is not None and member not in ALLOWED_NUMPY_RANDOM:
                randomness.append(f"linia {node.lineno}: numpy.random.{member}")
    return StaticFindings(
        imports=imports,
        calls=calls,
        randomness=randomness,
        has_config=any(_assigns_name(statement, engine.PLUGIN_CONFIG_NAME) for statement in tree.body),
        has_class=any(
            isinstance(statement, ast.ClassDef) and statement.name == engine.PLUGIN_CLASS_NAME
            for statement in tree.body
        ),
    )


def check_import(report: PluginTestReport, path: Path) -> tuple[dict[str, Any], type] | None:
    """Grupa 3a: import modułu, klucze ``PLUGIN_CONFIG`` wymagane przez silnik i klasa ``WatermarkPlugin``."""
    try:
        module = contract_test.load_plugin_module(path)
    except Exception as error:
        report.check(GROUP_REGISTRY, "Import modułu wtyczki", False, f"{type(error).__name__}: {error}")
        return None
    report.check(GROUP_REGISTRY, "Import modułu wtyczki", True)
    config = getattr(module, engine.PLUGIN_CONFIG_NAME, None)
    plugin_class = getattr(module, engine.PLUGIN_CLASS_NAME, None)
    missing = [key for key in REQUIRED_CONFIG_KEYS if key not in config] if isinstance(config, dict) else None
    report.check(
        GROUP_REGISTRY,
        f"PLUGIN_CONFIG jest słownikiem z kluczami: {', '.join(REQUIRED_CONFIG_KEYS)}",
        missing == [],
        "PLUGIN_CONFIG nie jest słownikiem" if missing is None else _failure_detail(not missing, f"brak: {missing}"),
    )
    report.check(
        GROUP_REGISTRY,
        "WatermarkPlugin dziedziczy po plugins.base_plugin.BasePlugin",
        isinstance(plugin_class, type) and issubclass(plugin_class, BasePlugin),
    )
    if not report.passed:
        return None
    return config, plugin_class


def check_registry(report: PluginTestReport, path: Path, config: dict[str, Any], workspace: Path) -> bool:
    """Grupa 3b: klucz różny od kluczy wtyczek bazowych, ``name`` różne od ``name`` pozostałych wtyczek."""
    if is_builtin_plugin(path):
        return report.check(GROUP_REGISTRY, "Wtyczka bazowa z plugins/<podkatalog>/ (rejestr bez zmian)", True)
    builtin_keys = engine.builtin_plugin_keys()
    unique_key = report.key not in builtin_keys
    report.check(
        GROUP_REGISTRY,
        "Klucz różny od kluczy wtyczek bazowych",
        unique_key,
        _failure_detail(unique_key, f"klucz {report.key!r}; zajęte: {', '.join(builtin_keys)}"),
    )
    name = str(config.get("name", ""))
    clashes = sorted(
        key
        for key, info in engine.discover_plugins(workspace).items()
        if key != report.key and str(info.config.get("name", "")).casefold() == name.casefold()
    )
    report.check(
        GROUP_REGISTRY,
        "name różne od name pozostałych wtyczek (wielkość liter bez znaczenia)",
        not clashes,
        _failure_detail(not clashes, f"name {name!r} ma już wtyczka: {', '.join(clashes)}"),
    )
    return report.passed


def check_contract(
    report: PluginTestReport, path: Path, config: dict[str, Any], plugin_class: type
) -> list[str]:
    """Grupa 4: profile, ``test.verify_plugin`` dla każdego profilu i walidacja ``params`` w ``__init__()``.

    Returns:
        Nazwy zadeklarowanych profili (``"A"``, ``"B"``) dla grupy 5.
    """
    known = {profile.config_key: name for name, profile in payload_mgr.PROFILES.items()}
    declared = config.get("supported_profiles")
    valid = isinstance(declared, list) and bool(declared) and all(item in known for item in declared)
    if not report.check(
        GROUP_CONTRACT,
        f"supported_profiles: niepusta lista z {', '.join(known)}",
        valid,
        _failure_detail(valid, f"zadeklarowano {declared!r}"),
    ):
        return []
    profiles = [known[item] for item in declared]
    for profile in profiles:
        _verify_profile(report, path, profile, str(config.get("domain")))
    _check_param_validation(report, config.get("params", {}), plugin_class)
    return profiles


def check_engine(report: PluginTestReport, path: Path, profiles: list[str]) -> None:
    """Grupa 5: wykrycie i pełny potok silnika z 8 atakami w tymczasowym ``workspace``."""
    builtin = is_builtin_plugin(path)
    with tempfile.TemporaryDirectory(prefix="waterapp-plugin-") as temp:
        workspace = Path(temp) / "workspace"
        if not builtin:
            target = storage_mgr.plugins_dir(workspace) / path.name
            target.parent.mkdir(parents=True)
            shutil.copyfile(path, target)
        info = engine.discover_plugins(workspace).get(report.key)
        found = info is not None and info.user != builtin
        if not report.check(
            GROUP_ENGINE,
            "Wykrycie przez engine.discover_plugins() jako wtyczki " + ("bazowej" if builtin else "użytkownika"),
            found,
            _failure_detail(found, _last_logged_error(workspace)),
        ):
            return
        attacks = attack_mgr.attack_names()
        for profile in profiles:
            _run_pipeline(report, profile, attacks, workspace)


def is_builtin_plugin(path: Path) -> bool:
    """Czy plik leży w ``plugins/<podkatalog>/`` (wtyczka bazowa, ``plugin.md`` §1.1)."""
    return path.resolve().parent.parent == engine.PLUGINS_DIR.resolve()


def _verify_profile(report: PluginTestReport, path: Path, profile: str, domain: str) -> None:
    group = f"{GROUP_CONTRACT}, profil {profile}"
    try:
        verification = contract_test.verify_plugin(contract_test.parse_args(["--plugin", str(path), "--profile", profile]))
    except Exception as error:
        report.check(group, "test.py: embed() i extract() bez wyjątku", False, f"{type(error).__name__}: {error}")
        return
    for name, passed, detail in verification.checks:
        report.check(group, name, passed, detail)
    values = dict(verification.metrics)
    for name, value in verification.metrics:
        if name.startswith(REPORTED_METRIC_PREFIXES):
            report.metric(f"Profil {profile}: {name}", value)
    if profile == CALIBRATION_PROFILE and domain not in UNCALIBRATED_DOMAINS:
        _warn_uncalibrated(report, values)


def _warn_uncalibrated(report: PluginTestReport, values: dict[str, str]) -> None:
    low, high = CALIBRATION_PSNR_DB
    psnr = _as_float(values.get(PSNR_METRIC))
    ssim = _as_float(values.get(SSIM_METRIC))
    if psnr is not None and not low <= psnr <= high:
        report.warn(
            f"PSNR (RGB) profilu A = {psnr:.2f} dB poza zakresem kalibracji {low:g}–{high:g} dB (plugin.md §5): "
            "porównanie z wtyczkami bazowymi nie odbywa się przy równej niewidoczności."
        )
    if ssim is not None and ssim < contract_test.MIN_SSIM:
        report.warn(f"SSIM (RGB) profilu A = {ssim:.4f} < {contract_test.MIN_SSIM} (plugin.md §5).")


def _check_param_validation(
    report: PluginTestReport, schema: dict[str, dict[str, Any]], plugin_class: type
) -> None:
    for name, spec in schema.items():
        problems = [
            problem
            for value in _invalid_values(spec)
            if (problem := _init_accepts(plugin_class, name, value)) is not None
        ]
        report.check(
            GROUP_CONTRACT,
            f"__init__() odrzuca {name} spoza dozwolonych wartości (ValueError, plugin.md §1.3)",
            not problems,
            "; ".join(problems),
        )


def _invalid_values(spec: dict[str, Any]) -> list[Any]:
    declared_type = spec.get("type")
    if declared_type == "int":
        return [spec["min"] - 1, spec["max"] + 1]
    if declared_type == "float":
        return [spec["min"] - 1.0, spec["max"] + 1.0]
    if declared_type == "str":
        return [INVALID_CHOICE]
    return []


def _init_accepts(plugin_class: type, name: str, value: Any) -> str | None:
    """``None``, gdy ``__init__()`` odrzuca wartość wyjątkiem ``ValueError``; inaczej opis problemu."""
    try:
        plugin_class(**{name: value})
    except ValueError:
        return None
    except Exception as error:
        return f"{name}={value!r}: {type(error).__name__} zamiast ValueError"
    return f"{name}={value!r}: przyjęto bez wyjątku"


def _run_pipeline(report: PluginTestReport, profile: str, attacks: list[str], workspace: Path) -> None:
    try:
        pipeline = engine.run(EXAMPLE_IMAGE, [report.key], attacks, profile=profile, workspace=workspace)
    except Exception as error:
        report.check(GROUP_ENGINE, f"Profil {profile}: engine.run()", False, f"{type(error).__name__}: {error}")
        return
    report.check(
        GROUP_ENGINE,
        f"Profil {profile}: embed → {len(attacks)} ataków → extract bez błędów",
        not pipeline.errors,
        " | ".join(pipeline.errors[:ERROR_PREVIEW]),
    )
    results = pipeline.results
    expected = [metrics.NO_ATTACK, *attacks]
    present = set(results["attack"])
    missing = [attack for attack in expected if attack not in present]
    report.check(
        GROUP_ENGINE,
        f"Profil {profile}: wiersz none i wiersz każdego ataku w results.csv",
        not missing,
        f"brak: {', '.join(missing)}" if missing else "",
    )
    ber_by_attack = {str(row["attack"]): float(row["ber"]) for _, row in results.iterrows()}
    ber_none = ber_by_attack.get(metrics.NO_ATTACK)
    if ber_none is not None:
        report.metric(f"Silnik, profil {profile}: BER bez ataku (ścieżka RGB)", f"{ber_none:.6f}")
        if ber_none > metrics.BER_MAX_UNATTACKED:
            report.warn(
                f"Profil {profile}: BER bez ataku w silniku = {ber_none:.4f} > {metrics.BER_MAX_UNATTACKED} "
                "(scalenie Y' do RGB i ponowne rozdzielenie, 01_PROJECT_ASSUMPTIONS.md §2)."
            )
    attacked = ", ".join(f"{attack}={ber_by_attack[attack]:.3f}" for attack in attacks if attack in ber_by_attack)
    if attacked:
        report.metric(f"Silnik, profil {profile}: BER po ataku", attacked)


def _module_aliases(tree: ast.Module) -> dict[str, str]:
    """Nazwa lokalna → pełna nazwa modułu (``np`` → ``numpy``, ``npr`` → ``numpy.random``)."""
    aliases: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname:
                    aliases[alias.asname] = alias.name
                else:
                    top_level = alias.name.split(".")[0]
                    aliases[top_level] = top_level
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            for alias in node.names:
                aliases[alias.asname or alias.name] = f"{node.module}.{alias.name}"
    return aliases


def _allowed(module: str) -> bool:
    return any(module == allowed or module.startswith(f"{allowed}.") for allowed in ALLOWED_IMPORTS)


def _forbidden_call(function: ast.expr) -> str | None:
    if isinstance(function, ast.Name) and function.id in FORBIDDEN_CALLS:
        return function.id
    if isinstance(function, ast.Attribute) and function.attr in FORBIDDEN_METHODS:
        return _dotted_name(function) or f"….{function.attr}"
    return None


def _numpy_random_member(node: ast.Attribute, aliases: dict[str, str]) -> str | None:
    dotted = _dotted_name(node)
    if dotted is None:
        return None
    head, _, rest = dotted.partition(".")
    module = aliases.get(head)
    if module is None:
        return None
    resolved = f"{module}.{rest}" if rest else module
    prefix = f"{NUMPY_RANDOM}."
    return resolved[len(prefix) :].split(".")[0] if resolved.startswith(prefix) else None


def _dotted_name(node: ast.expr) -> str | None:
    parts: list[str] = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return None
    parts.append(node.id)
    return ".".join(reversed(parts))


def _assigns_name(statement: ast.stmt, name: str) -> bool:
    if isinstance(statement, ast.Assign):
        return any(isinstance(target, ast.Name) and target.id == name for target in statement.targets)
    if isinstance(statement, ast.AnnAssign):
        return isinstance(statement.target, ast.Name) and statement.target.id == name
    return False


def _failure_detail(passed: bool, detail: str) -> str:
    return "" if passed else detail


def _last_logged_error(workspace: Path) -> str:
    log_path = storage_mgr.errors_log_path(workspace)
    if not log_path.is_file():
        return ""
    lines = log_path.read_text(encoding="utf-8").strip().splitlines()
    if not lines:
        return ""
    entry = json.loads(lines[-1])
    return f"{entry['error_type']}: {entry['message']}"


def _as_float(text: str | None) -> float | None:
    try:
        return float(str(text).split()[0])
    except (TypeError, ValueError, IndexError):
        return None


def main(argv: list[str] | None = None) -> int:
    contract_test.use_utf8_console_streams()
    args = parse_args(argv)
    if args.json:
        with contextlib.redirect_stdout(io.StringIO()):
            report = run_plugin_tests(args.plugin, args.workspace)
        print(report.to_json())
    else:
        report = run_plugin_tests(args.plugin, args.workspace)
        print(report.render())
    return 0 if report.passed else 1


if __name__ == "__main__":
    sys.exit(main())
