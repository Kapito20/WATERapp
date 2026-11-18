"""Sesja robocza na dysku: ``current/``, ``saved/``, ``manifest.json``, ``results.csv``, ``app_errors.jsonl``.

Specyfikacja: ``02_ARCHITECTURE.md`` §3. Stan aplikacji to wyłącznie pliki w katalogu
``workspace/``; każda funkcja przyjmuje jego ścieżkę jako argument ``workspace``
(domyślnie ``workspace/`` w korzeniu repozytorium), co pozwala uruchamiać testy
w katalogu tymczasowym.
"""

import csv
import hashlib
import json
import platform
import re
import shutil
import traceback
from collections.abc import Mapping, Sequence
from datetime import datetime
from importlib import metadata
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from core.attack_mgr import Cascade
from core.image_mgr import save_png
from core.metrics import NO_ATTACK

PROJECT_ROOT: Path = Path(__file__).resolve().parents[1]
WORKSPACE_DIR: Path = PROJECT_ROOT / "workspace"

CURRENT_DIR_NAME: str = "current"
SAVED_DIR_NAME: str = "saved"
LOGS_DIR_NAME: str = "logs"
PLACEHOLDER_NAME: str = ".gitkeep"

COVER_STAGE: str = "0_cover"
EMBEDDED_STAGE: str = "1_embedded"
ATTACKED_STAGE: str = "2_attacked"
EXTRACTED_STAGE: str = "3_extracted"
STAGE_DIRS: tuple[str, ...] = (COVER_STAGE, EMBEDDED_STAGE, ATTACKED_STAGE, EXTRACTED_STAGE)

MANIFEST_NAME: str = "manifest.json"
RESULTS_NAME: str = "results.csv"
ERRORS_LOG_NAME: str = "app_errors.jsonl"

RESULT_COLUMNS: tuple[str, ...] = (
    "image",
    "plugin",
    "params",
    "profile",
    "payload",
    "attack",
    "attack_params",
    "capacity_bits",
    "bpp",
    "psnr",
    "ssim",
    "ber",
    "ncc",
    "embed_time_s",
    "extract_time_s",
    "passed",
)

PARAMS_HASH_LENGTH: int = 6
NAME_SEPARATOR: str = "__"
CASCADE_SEPARATOR: str = "+"
IMAGE_SUFFIX: str = ".png"

ENVIRONMENT_PACKAGES: Mapping[str, str] = {
    "numpy": "numpy",
    "opencv": "opencv-python",
    "pywavelets": "PyWavelets",
    "scikit-image": "scikit-image",
}

_SESSION_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


def current_dir(workspace: Path = WORKSPACE_DIR) -> Path:
    """Katalog bieżącej sesji ``workspace/current/``."""
    return Path(workspace) / CURRENT_DIR_NAME


def stage_dir(stage: str, workspace: Path = WORKSPACE_DIR) -> Path:
    """Katalog etapu ``stage`` (jeden z ``STAGE_DIRS``) w bieżącej sesji.

    Raises:
        ValueError: Nieznana nazwa etapu.
    """
    _require_stage(stage)
    return current_dir(workspace) / stage


def clear_current(workspace: Path = WORKSPACE_DIR) -> None:
    """Usuwa całą zawartość ``current/`` poza plikiem ``.gitkeep`` (początek nowej analizy)."""
    session = current_dir(workspace)
    session.mkdir(parents=True, exist_ok=True)
    for entry in session.iterdir():
        if entry.name != PLACEHOLDER_NAME:
            _remove_path(entry)


def reset_stage(stage: str, workspace: Path = WORKSPACE_DIR) -> Path:
    """Przygotowuje pusty katalog etapu i usuwa wyniki etapów następnych.

    Ponowne wykonanie etapu nadpisuje jego katalog, a katalogi kolejnych etapów
    i ``results.csv`` (wynik oceny ostatniego etapu) przestają być aktualne.

    Returns:
        Ścieżka pustego katalogu etapu.
    """
    _require_stage(stage)
    for later_stage in STAGE_DIRS[STAGE_DIRS.index(stage) :]:
        _remove_path(stage_dir(later_stage, workspace))
    _remove_path(results_path(current_dir(workspace)))
    target = stage_dir(stage, workspace)
    target.mkdir(parents=True)
    return target


def canonical_json(value: Any) -> str:
    """JSON z posortowanymi kluczami: postać parametrów w nazwach plików i w ``results.csv``."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def params_hash(value: Any) -> str:
    """Pierwsze 6 znaków SHA-1 z ``canonical_json(value)``."""
    return hashlib.sha1(canonical_json(value).encode("utf-8")).hexdigest()[:PARAMS_HASH_LENGTH]


def cascade_label(cascade: Cascade) -> str:
    """Wartość kolumny ``attack``: nazwy ataków połączone ``+`` albo ``none`` dla pustej kaskady."""
    if not cascade:
        return NO_ATTACK
    return CASCADE_SEPARATOR.join(name for name, _ in cascade)


def cascade_params(cascade: Cascade) -> list[dict[str, Any]]:
    """Lista parametrów kolejnych kroków kaskady (``[]`` dla braku ataku)."""
    return [dict(params) for _, params in cascade]


def cascade_params_json(cascade: Cascade) -> str:
    """Wartość kolumny ``attack_params``: ``canonical_json`` listy parametrów kroków kaskady."""
    return canonical_json(cascade_params(cascade))


def embedded_stem(image_name: str, plugin_name: str, params: Mapping[str, Any]) -> str:
    """Nazwa obrazu ze znakiem bez rozszerzenia: ``<obraz>__<wtyczka>-<hp>``."""
    return f"{_image_stem(image_name)}{NAME_SEPARATOR}{plugin_name}-{params_hash(dict(params))}"


def attacked_stem(embedded: str, cascade: Cascade) -> str:
    """Nazwa obrazu zaatakowanego lub odzyskanego logo: ``<obraz>__<wtyczka>-<hp>__<atak>-<ha>``.

    Dla pustej kaskady (wariant ``none``) ``<atak>`` to ``none``.
    """
    return f"{embedded}{NAME_SEPARATOR}{cascade_label(cascade)}-{params_hash(cascade_params(cascade))}"


def cover_stem(image_name: str) -> str:
    """Nazwa obrazu nośnego w ``0_cover/`` bez rozszerzenia: nazwa pliku źródłowego bez rozszerzenia."""
    return _image_stem(image_name)


def write_stage_image(image: np.ndarray, stage: str, stem: str, workspace: Path = WORKSPACE_DIR) -> Path:
    """Zapisuje obraz etapu jako ``<stage>/<stem>.png`` (bezstratnie).

    Returns:
        Ścieżka zapisanego pliku.
    """
    return save_png(image, stage_dir(stage, workspace) / f"{stem}{IMAGE_SUFFIX}")


def list_stage_images(stage: str, workspace: Path = WORKSPACE_DIR) -> list[Path]:
    """Posortowane pliki PNG etapu; pusta lista, gdy katalog etapu nie istnieje."""
    directory = stage_dir(stage, workspace)
    if not directory.is_dir():
        return []
    return sorted(directory.glob(f"*{IMAGE_SUFFIX}"))


def collect_environment() -> dict[str, str]:
    """Wersje interpretera, systemu i bibliotek obliczeniowych (sekcja ``environment`` manifestu)."""
    environment = {
        "python": platform.python_version(),
        "os": platform.platform(),
        "cpu": platform.processor() or platform.machine(),
    }
    for key, distribution in ENVIRONMENT_PACKAGES.items():
        environment[key] = _package_version(distribution)
    return environment


def new_manifest(
    mode: str,
    images: Sequence[str],
    profile: str,
    payload: Mapping[str, Any],
    plugins: Sequence[Mapping[str, Any]],
    attacks: Sequence[Sequence[Mapping[str, Any]]],
) -> dict[str, Any]:
    """Tworzy manifest nowej analizy w układzie z ``02_ARCHITECTURE.md`` §3.

    Args:
        mode: ``"single"`` albo ``"benchmark"``.
        images: Ścieżki obrazów źródłowych.
        profile: Nazwa profilu ładunku.
        payload: ``{"mode": ..., "seed": ..., "logo": ...}``.
        plugins: ``[{"path": ..., "params": {...}}, ...]``.
        attacks: Lista kaskad, każda jako lista ``{"name": ..., "params": {...}}``.

    Raises:
        ValueError: Nieznany tryb analizy.
    """
    if mode not in ("single", "benchmark"):
        raise ValueError(f"Tryb analizy musi być 'single' albo 'benchmark', otrzymano: {mode!r}.")
    return {
        "created": datetime.now().isoformat(timespec="seconds"),
        "mode": mode,
        "images": [str(image) for image in images],
        "profile": profile,
        "payload": dict(payload),
        "plugins": [dict(plugin) for plugin in plugins],
        "attacks": [[dict(step) for step in cascade] for cascade in attacks],
        "environment": collect_environment(),
        "stages_done": [],
    }


def write_manifest(manifest: Mapping[str, Any], workspace: Path = WORKSPACE_DIR) -> Path:
    """Zapisuje ``manifest.json`` bieżącej sesji (UTF-8, wcięcia 2).

    Returns:
        Ścieżka zapisanego pliku.
    """
    path = manifest_path(current_dir(workspace))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def read_manifest(session: Path | None = None) -> dict[str, Any]:
    """Wczytuje ``manifest.json`` sesji ``session`` (domyślnie bieżącej).

    Raises:
        FileNotFoundError: Sesja nie ma manifestu (brak wykonanego etapu ``embed``).
    """
    path = manifest_path(current_dir() if session is None else Path(session))
    if not path.is_file():
        raise FileNotFoundError(f"Brak pliku {path}; najpierw wykonaj etap embed.")
    return json.loads(path.read_text(encoding="utf-8"))


def manifest_path(session: Path) -> Path:
    """Ścieżka ``manifest.json`` w katalogu sesji (bieżącej lub zapisanej)."""
    return Path(session) / MANIFEST_NAME


def results_path(session: Path) -> Path:
    """Ścieżka ``results.csv`` w katalogu sesji (bieżącej lub zapisanej)."""
    return Path(session) / RESULTS_NAME


def append_result_row(row: Mapping[str, Any], workspace: Path = WORKSPACE_DIR) -> Path:
    """Dopisuje wiersz do ``results.csv`` bieżącej sesji; nagłówek przy pierwszym wierszu.

    Raises:
        ValueError: Klucze wiersza różnią się od ``RESULT_COLUMNS``.

    Returns:
        Ścieżka pliku ``results.csv``.
    """
    missing = [column for column in RESULT_COLUMNS if column not in row]
    unexpected = sorted(set(row) - set(RESULT_COLUMNS))
    if missing or unexpected:
        raise ValueError(f"Wiersz results.csv: brak kolumn {missing}, nadmiarowe kolumny {unexpected}.")
    path = results_path(current_dir(workspace))
    path.parent.mkdir(parents=True, exist_ok=True)
    write_header = not path.is_file()
    with path.open("a", encoding="utf-8", newline="") as results_file:
        writer = csv.DictWriter(results_file, fieldnames=RESULT_COLUMNS)
        if write_header:
            writer.writeheader()
        writer.writerow({column: row[column] for column in RESULT_COLUMNS})
    return path


def read_results(session: Path | None = None) -> pd.DataFrame:
    """Wczytuje ``results.csv`` sesji ``session`` (domyślnie bieżącej).

    Raises:
        FileNotFoundError: Sesja nie ma pliku wyników.
    """
    path = results_path(current_dir() if session is None else Path(session))
    if not path.is_file():
        raise FileNotFoundError(f"Brak pliku {path}; najpierw wykonaj etap extract.")
    return pd.read_csv(path, dtype={"params": str, "attack_params": str, "profile": str})


def current_status(workspace: Path = WORKSPACE_DIR) -> dict[str, Any]:
    """Stan bieżącej sesji: manifest (lub ``None``), liczba obrazów w etapach, liczba wierszy wyników."""
    session = current_dir(workspace)
    manifest = read_manifest(session) if manifest_path(session).is_file() else None
    results_file = results_path(session)
    result_rows = 0
    if results_file.is_file():
        with results_file.open(encoding="utf-8", newline="") as handle:
            result_rows = max(sum(1 for _ in csv.reader(handle)) - 1, 0)
    return {
        "manifest": manifest,
        "stages": {stage: len(list_stage_images(stage, workspace)) for stage in STAGE_DIRS},
        "result_rows": result_rows,
    }


def saved_session_dir(name: str, workspace: Path = WORKSPACE_DIR) -> Path:
    """Katalog zapisanej sesji ``saved/<name>/``.

    Raises:
        ValueError: Nazwa jest pusta, zaczyna się od kropki lub zawiera znaki spoza ``[A-Za-z0-9_.-]``.
    """
    if not _SESSION_NAME_PATTERN.fullmatch(name):
        raise ValueError(
            f"Nazwa sesji {name!r} jest niedozwolona: litery, cyfry, '_', '.', '-'; pierwszy znak to litera lub cyfra."
        )
    return Path(workspace) / SAVED_DIR_NAME / name


def save_session(name: str, workspace: Path = WORKSPACE_DIR, overwrite: bool = False) -> Path:
    """Kopiuje ``current/`` do ``saved/<name>/`` (sesja samodzielna dzięki ``0_cover/``).

    Raises:
        FileNotFoundError: Bieżąca sesja nie ma manifestu.
        FileExistsError: Sesja o tej nazwie istnieje, a ``overwrite`` jest fałszywe.

    Returns:
        Katalog zapisanej sesji.
    """
    source = current_dir(workspace)
    if not manifest_path(source).is_file():
        raise FileNotFoundError("Bieżąca sesja jest pusta (brak manifest.json); nie ma czego zapisać.")
    target = saved_session_dir(name, workspace)
    if target.exists():
        if not overwrite:
            raise FileExistsError(f"Zapisana sesja {name!r} już istnieje.")
        shutil.rmtree(target)
    shutil.copytree(source, target, ignore=shutil.ignore_patterns(PLACEHOLDER_NAME))
    return target


def list_saved_sessions(workspace: Path = WORKSPACE_DIR) -> list[str]:
    """Posortowane nazwy zapisanych sesji."""
    saved_root = Path(workspace) / SAVED_DIR_NAME
    if not saved_root.is_dir():
        return []
    return sorted(entry.name for entry in saved_root.iterdir() if entry.is_dir())


def delete_saved_session(name: str, workspace: Path = WORKSPACE_DIR) -> None:
    """Usuwa zapisaną sesję ``saved/<name>/``.

    Raises:
        FileNotFoundError: Sesja o tej nazwie nie istnieje.
    """
    target = saved_session_dir(name, workspace)
    if not target.is_dir():
        raise FileNotFoundError(f"Zapisana sesja {name!r} nie istnieje.")
    shutil.rmtree(target)


def errors_log_path(workspace: Path = WORKSPACE_DIR) -> Path:
    """Ścieżka ``workspace/logs/app_errors.jsonl``."""
    return Path(workspace) / LOGS_DIR_NAME / ERRORS_LOG_NAME


def log_error(error: BaseException, context: Mapping[str, Any], workspace: Path = WORKSPACE_DIR) -> Path:
    """Dopisuje błąd jako jeden obiekt JSON w linii ``app_errors.jsonl``.

    Args:
        error: Przechwycony wyjątek.
        context: Opis kombinacji, w której wystąpił (np. etap, obraz, wtyczka, atak).

    Returns:
        Ścieżka pliku dziennika błędów.
    """
    entry = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "error_type": type(error).__name__,
        "message": str(error),
        "context": dict(context),
        "traceback": "".join(traceback.format_exception(error)),
    }
    path = errors_log_path(workspace)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as log_file:
        log_file.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
    return path


def _image_stem(image_name: str) -> str:
    return Path(image_name).stem


def _package_version(distribution: str) -> str:
    try:
        return metadata.version(distribution)
    except metadata.PackageNotFoundError:
        return "unknown"


def _require_stage(stage: str) -> None:
    if stage not in STAGE_DIRS:
        raise ValueError(f"Nieznany etap {stage!r}; dozwolone: {list(STAGE_DIRS)}.")


def _remove_path(path: Path) -> None:
    if path.is_dir():
        shutil.rmtree(path)
    elif path.exists():
        path.unlink()
