"""Wspólne komponenty widoków GUI: kafelki, nagłówek, okna Eksploratora, kontrolki, tabele i podglądy.

Wygląd i dobór kontrolek: ``agents/prompts/gui.md`` §3–§6. Moduł zawiera wyłącznie
prezentację oraz odczyt plików sesji; obliczenia na obrazach (mapa różnic, binaryzacja
logo, sprowadzenie do 512x512) i metrykach wykonuje ``core``. Kontrolki parametrów są
przeznaczone do użycia wewnątrz ``st.form``, więc wartości trafiają do silnika dopiero
po kliknięciu przycisku.

Okna Eksploratora Windows (``tkinter.filedialog``) powstają na ukrytym oknie ``tk.Tk``
z atrybutem ``-topmost`` w wątku skryptu Streamlit i są niszczone po wyborze; serwer
działa wyłącznie na ``localhost``, więc okno otwiera się na komputerze użytkownika.
"""

import json
import math
import os
import re
import threading
import tkinter as tk
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog
from typing import Any

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st
from streamlit.delta_generator import DeltaGenerator

from core import attack_mgr, engine, image_mgr, metrics, payload_mgr, storage_mgr

DATASETS_DIR: Path = storage_mgr.WORKSPACE_DIR / "datasets"
UPLOADS_DIR: Path = storage_mgr.uploads_dir()
PAYLOADS_DIR: Path = storage_mgr.WORKSPACE_DIR / "payloads"
CURRENT_SESSION_LABEL: str = storage_mgr.CURRENT_DIR_NAME
SAVED_SESSION_PREFIX: str = f"{storage_mgr.SAVED_DIR_NAME}/"

SLIDER_INT_SPAN_MAX: int = 1000
FLOAT_DECIMALS: int = 3
FLOAT_STEP: float = 10.0**-FLOAT_DECIMALS
FLOAT_FORMAT: str = f"%.{FLOAT_DECIMALS}f"
KERNEL_PARAM: str = "kernel"
KERNEL_MIN: int = 1
KERNEL_STEP: int = 2

LOGO_PREVIEW_SIZE: int = 128
DIFFERENCE_COLOR_SCALE: str = "inferno"
DIFFERENCE_SCALE_TITLE: str = "|Δ| [poziomy jasności]"
DIFFERENCE_CHART_HEIGHT: int = 300
GRID_COLUMNS: int = 4

TILE_NEUTRAL: str = "neutral"
TILE_INPUT: str = "input"
TILE_RESULT: str = "result"
TILE_REFERENCE: str = "reference"
TILE_ROLES: frozenset[str] = frozenset({TILE_NEUTRAL, TILE_INPUT, TILE_RESULT, TILE_REFERENCE})
TILE_KEY_INVALID_CHARACTERS: re.Pattern[str] = re.compile(r"[^a-z0-9-]+")
TILE_HEIGHT_CONTENT: str = "content"
TILE_HEIGHT_FILL_ROW: str = "stretch"
# st.error interpretuje Markdown: w ścieżce Windows "\_" staje się "_", a "_…_" kursywą.
MARKDOWN_SPECIAL_CHARACTERS: re.Pattern[str] = re.compile(r"([\\`*_{}\[\]()#+\-.!|~<>$:])")

EXPLORER_LOCK: threading.Lock = threading.Lock()
EXPLORER_IMAGE_FILETYPES: tuple[tuple[str, str], ...] = (
    ("Obrazy", " ".join(f"*{extension}" for extension in sorted(image_mgr.IMAGE_EXTENSIONS))),
)
PDF_FILETYPES: tuple[tuple[str, str], ...] = (("Raport PDF", "*.pdf"),)

YES: str = "tak"
NO: str = "nie"
MISSING_VALUE: str = "—"
PASSED_COLUMN: str = "passed"
PAYLOAD_MODES: tuple[str, ...] = (engine.PAYLOAD_LOGO, engine.PAYLOAD_RANDOM)
RESULTS_CACHE_ENTRIES: int = 8

USER_INPUT_ERRORS: tuple[type[Exception], ...] = (
    ValueError,
    KeyError,
    FileNotFoundError,
    FileExistsError,
    TypeError,
)

PluginRequest = tuple[str, dict[str, Any]]
AttackCascade = list[tuple[str, dict[str, Any]]]


@dataclass(frozen=True)
class PayloadSettings:
    """Profil i źródło ładunku wybrane w formularzu (argumenty ``profile``, ``payload_mode``, ``seed`` silnika)."""

    profile: str
    mode: str
    seed: int


def page_header(title: str, description: str) -> DeltaGenerator:
    """Nagłówek widoku (``gui.md`` §5): tytuł i jedno zdanie roli widoku | rząd przycisków.

    Returns:
        Poziomy kontener prawej kolumny na przyciski nawigacji i eksportu widoku.
    """
    title_column, actions_column = st.columns([3, 1], vertical_alignment="center")
    with title_column:
        st.header(title)
        st.caption(description)
    with actions_column:
        return st.container(horizontal=True, horizontal_alignment="right")


def tile(role: str, identifier: str, fill_row: bool = False) -> DeltaGenerator:
    """Kafelek ``st.container(border=True)`` z kluczem ``tile-<rola>-<identyfikator>`` (rola z ``gui.md`` §2).

    Identyfikator jest sprowadzany do znaków ``[a-z0-9-]``, bo klucz staje się klasą CSS ``st-key-*``.
    ``fill_row`` – kafelek w kolumnie siatki dorównuje wysokością najwyższemu kafelkowi wiersza
    (``height="stretch"``, ``gui.md`` §6).

    Raises:
        ValueError: Nieznana rola kafelka.
    """
    if role not in TILE_ROLES:
        raise ValueError(f"Nieznana rola kafelka {role!r}; dozwolone: {sorted(TILE_ROLES)}.")
    slug = TILE_KEY_INVALID_CHARACTERS.sub("-", identifier.lower()).strip("-")
    height = TILE_HEIGHT_FILL_ROW if fill_row else TILE_HEIGHT_CONTENT
    return st.container(border=True, key=f"tile-{role}-{slug}", height=height)


def explorer_open_images(title: str, multiple: bool = True) -> list[Path]:
    """Okno Eksploratora „Otwórz” z filtrem ``image_mgr.IMAGE_EXTENSIONS``; anulowanie → pusta lista."""
    with _explorer_root() as root:
        if root is None:
            return []
        if multiple:
            selected = filedialog.askopenfilenames(parent=root, title=title, filetypes=EXPLORER_IMAGE_FILETYPES)
        else:
            single = filedialog.askopenfilename(parent=root, title=title, filetypes=EXPLORER_IMAGE_FILETYPES)
            selected = (single,) if single else ()
    return [Path(path) for path in selected]


def explorer_save_file(title: str, initial_name: str, filetypes: Sequence[tuple[str, str]]) -> Path | None:
    """Okno Eksploratora „Zapisz jako”; ``None`` po anulowaniu."""
    extension = Path(initial_name).suffix
    with _explorer_root() as root:
        if root is None:
            return None
        selected = filedialog.asksaveasfilename(
            parent=root, title=title, initialfile=initial_name, defaultextension=extension, filetypes=list(filetypes)
        )
    return Path(selected) if selected else None


def explorer_choose_folder(title: str) -> Path | None:
    """Okno Eksploratora wyboru folderu; ``None`` po anulowaniu."""
    with _explorer_root() as root:
        if root is None:
            return None
        selected = filedialog.askdirectory(parent=root, title=title, mustexist=False)
    return Path(selected) if selected else None


def folder_choice_control(key: str, title: str) -> Path | None:
    """Przycisk „Wybierz folder…” (poza formularzem) i wybrana ścieżka zapamiętana jako definicja formularza."""
    if st.button("Wybierz folder…", key=f"{key}-button", type="secondary"):
        chosen = explorer_choose_folder(title)
        if chosen is not None:
            st.session_state[key] = str(chosen)
    stored = st.session_state.get(key)
    return Path(stored) if stored else None


def image_import_control(key: str, logo: bool = False) -> list[Path]:
    """Wczytanie plików z dysku przez okno Eksploratora z podglądem przed zatwierdzeniem (``gui.md`` §6).

    „Wczytaj z dysku…” zapamiętuje wybrane pliki. Obraz: na podglądzie obrazu oryginalnego
    zaznacza się myszą obszar (pola ``x``, ``y``, szerokość, wysokość są widoczne i edytowalne),
    a obok widać wynik reguły 512x512 dla obszaru (``image_mgr.to_cover``) i opis operacji;
    bez obszaru – kadr środkowy całego obrazu. Logo – plik bez zmiany rozmiaru. „Zatwierdź”
    wywołuje ``storage_mgr.import_files`` (obraz → ``workspace/uploads/``, logo → ``workspace/payloads/``).

    Returns:
        Ścieżki plików zapisanych w tym przebiegu skryptu (pusta lista bez zatwierdzenia).
    """
    pending_key = f"{key}-pending"
    if st.button("Wczytaj z dysku…", key=f"{key}-open", type="secondary"):
        selected = explorer_open_images("Wybierz logo" if logo else "Wybierz obrazy")
        if selected:
            _clear_import(key)
            st.session_state[pending_key] = [str(path) for path in selected]
    pending = [Path(path) for path in st.session_state.get(pending_key, [])]
    if not pending:
        return []
    imported: list[Path] = []
    with tile(TILE_INPUT, f"{key}-import"):
        st.markdown("**Podgląd wczytania**")
        regions: list[image_mgr.CropRegion | None] | None = None
        preview_ready = False
        with input_errors():
            if logo:
                _logo_import_preview(pending)
            else:
                regions = _image_import_preview(key, pending)
            preview_ready = True
        with st.container(horizontal=True):
            confirm = st.button("Zatwierdź", key=f"{key}-confirm", type="primary", disabled=not preview_ready)
            cancel = st.button("Anuluj", key=f"{key}-cancel", type="secondary")
        if confirm:
            with input_errors():
                files = storage_mgr.import_files(pending, logo=logo, regions=regions)
                imported = [file.target for file in files]
                _clear_import(key)
                st.success(
                    "Wczytano: " + "; ".join(f"`{display_path(file.target)}` ({file.describe()})" for file in files)
                )
        if cancel:
            _clear_import(key)
            st.rerun()
    return imported


def role_caption(role: str, path: Path | str) -> None:
    """Podpis obrazu nazwą roli (``gui.md`` §4) z pełną ścieżką pliku w dymku ikony ``?``."""
    st.caption(role, help=display_path(path))


def display_path(path: Path | str) -> str:
    """Ścieżka względna wobec korzenia repozytorium (postać zapisywana w ``manifest.json``)."""
    resolved = Path(path).resolve()
    try:
        return resolved.relative_to(storage_mgr.PROJECT_ROOT).as_posix()
    except ValueError:
        return resolved.as_posix()


def project_path(stored: str) -> Path:
    """Ścieżka z ``manifest.json`` (względna wobec korzenia repozytorium) jako ścieżka bezwzględna."""
    path = Path(stored)
    return path if path.is_absolute() else storage_mgr.PROJECT_ROOT / path


def image_files(folder: Path) -> list[Path]:
    """Posortowane obrazy o rozszerzeniach ``engine.IMAGE_EXTENSIONS`` w folderze (bez podkatalogów)."""
    if not folder.is_dir():
        return []
    with os.scandir(folder) as entries:
        names = sorted(entry.name for entry in entries if entry.is_file() and _is_image_name(entry.name))
    return [folder / name for name in names]


def dataset_folders() -> list[Path]:
    """Foldery ``workspace/datasets/`` (rekurencyjnie) i ``workspace/uploads/``, które zawierają obraz."""
    folders: list[Path] = []
    for root, subdirectories, files in os.walk(DATASETS_DIR):
        subdirectories.sort()
        if any(_is_image_name(name) for name in files):
            folders.append(Path(root))
    if image_files(UPLOADS_DIR):
        folders.append(UPLOADS_DIR)
    return folders


def logo_files() -> list[Path]:
    """Domyślne logo silnika (``src/logo.png``) oraz pliki logo z ``workspace/payloads/``."""
    return [engine.DEFAULT_LOGO, *image_files(PAYLOADS_DIR)]


def session_choices() -> dict[str, Path]:
    """Bieżąca sesja i sesje zapisane: etykieta (``current``, ``saved/<nazwa>``) → katalog sesji."""
    choices = {CURRENT_SESSION_LABEL: storage_mgr.current_dir()}
    for name in storage_mgr.list_saved_sessions():
        choices[f"{SAVED_SESSION_PREFIX}{name}"] = storage_mgr.saved_session_dir(name)
    return choices


def session_stage_images(session: Path, stages: Sequence[str]) -> list[Path]:
    """Obrazy wskazanych katalogów etapów sesji (bieżącej lub zapisanej) w kolejności etapów."""
    return [path for stage in stages for path in image_files(session / stage)]


def current_manifest() -> dict[str, Any] | None:
    """Manifest bieżącej sesji albo ``None``, gdy sesja nie ma ``manifest.json``."""
    if not storage_mgr.manifest_path(storage_mgr.current_dir()).is_file():
        return None
    return storage_mgr.read_manifest()


def current_results() -> pd.DataFrame | None:
    """Wiersze ``results.csv`` bieżącej sesji albo ``None``, gdy plik nie istnieje."""
    if not storage_mgr.results_path(storage_mgr.current_dir()).is_file():
        return None
    return storage_mgr.read_results()


def session_results(session: Path) -> pd.DataFrame | None:
    """Wiersze ``results.csv`` sesji (bieżącej lub zapisanej) buforowane po czasie modyfikacji pliku."""
    path = storage_mgr.results_path(session)
    if not path.is_file():
        return None
    return _session_results(str(session), path.stat().st_mtime_ns)


def session_summary(session: Path) -> pd.DataFrame | None:
    """Raport zbiorczy ``metrics.summarize_results`` sesji buforowany po czasie modyfikacji ``results.csv``."""
    path = storage_mgr.results_path(session)
    if not path.is_file():
        return None
    return _session_summary(str(session), path.stat().st_mtime_ns)


def manifest_image_names(manifest: Mapping[str, Any]) -> list[str]:
    """Nazwy plików obrazów źródłowych analizy (wartości kolumny ``image``)."""
    return [Path(image).name for image in manifest["images"]]


def manifest_plugins(manifest: Mapping[str, Any]) -> list[PluginRequest]:
    """Kolejka algorytmów sesji jako pary (klucz wtyczki, ``params``)."""
    return [(engine.get_plugin(plugin["path"]).key, dict(plugin["params"])) for plugin in manifest["plugins"]]


def manifest_cascades(manifest: Mapping[str, Any]) -> list[AttackCascade]:
    """Kaskady ataków sesji jako listy kroków (nazwa, parametry)."""
    return [[(step["name"], dict(step["params"])) for step in cascade] for cascade in manifest.get("attacks", [])]


def cover_file(image_name: str) -> Path:
    """Nośnik obrazu źródłowego w ``0_cover/`` bieżącej sesji."""
    return _stage_file(storage_mgr.COVER_STAGE, storage_mgr.cover_stem(image_name))


def embedded_file(image_name: str, plugin_key: str, params: Mapping[str, Any]) -> Path:
    """Obraz ze znakiem kombinacji obraz × wtyczka w ``1_embedded/`` bieżącej sesji."""
    return _stage_file(storage_mgr.EMBEDDED_STAGE, storage_mgr.embedded_stem(image_name, plugin_key, params))


def attacked_file(embedded: Path, cascade: AttackCascade) -> Path:
    """Obraz po ataku lub kaskadzie w ``2_attacked/`` bieżącej sesji."""
    return _stage_file(storage_mgr.ATTACKED_STAGE, storage_mgr.attacked_stem(embedded.stem, cascade))


def row_cascade(row: Mapping[str, Any]) -> AttackCascade:
    """Kaskada ataków wiersza ``results.csv`` (kolumny ``attack`` i ``attack_params``); pusta dla ``none``."""
    names = [] if row["attack"] == metrics.NO_ATTACK else row["attack"].split(storage_mgr.CASCADE_SEPARATOR)
    return list(zip(names, json.loads(row["attack_params"]), strict=True))


def row_embedded_file(row: Mapping[str, Any]) -> Path:
    """Obraz ze znakiem w ``1_embedded/`` dla wiersza ``results.csv``."""
    return embedded_file(row["image"], row["plugin"], json.loads(row["params"]))


def row_attacked_file(row: Mapping[str, Any]) -> Path:
    """Obraz poddany ekstrakcji: ``2_attacked/`` albo ``1_embedded/`` dla wariantu ``none``."""
    embedded = row_embedded_file(row)
    cascade = row_cascade(row)
    return attacked_file(embedded, cascade) if cascade else embedded


def extracted_file(row: Mapping[str, Any]) -> Path:
    """Odzyskane logo w ``3_extracted/`` dla wiersza ``results.csv``."""
    embedded_stem = storage_mgr.embedded_stem(row["image"], row["plugin"], json.loads(row["params"]))
    return _stage_file(storage_mgr.EXTRACTED_STAGE, storage_mgr.attacked_stem(embedded_stem, row_cascade(row)))


def attack_label(row: Mapping[str, Any]) -> str:
    """Atak wiersza wyników z parametrami w składni ``--attack`` CLI albo ``none``."""
    return format_cascade(row_cascade(row)) or metrics.NO_ATTACK


def find_result_row(
    results: pd.DataFrame | None,
    image_name: str,
    plugin_key: str,
    params: Mapping[str, Any],
    attack: str = metrics.NO_ATTACK,
) -> dict[str, Any] | None:
    """Wiersz ``results.csv`` kombinacji obraz × wtyczka × atak albo ``None``."""
    if results is None:
        return None
    matches = results[
        (results["image"] == image_name)
        & (results["plugin"] == plugin_key)
        & (results["params"] == storage_mgr.canonical_json(dict(params)))
        & (results["attack"] == attack)
    ]
    return None if matches.empty else matches.iloc[0].to_dict()


def format_params(params: Mapping[str, Any]) -> str:
    """Parametry w składni CLI: ``nazwa=wartość,nazwa=wartość``."""
    return ",".join(f"{name}={value}" for name, value in params.items())


def format_cascade(cascade: AttackCascade) -> str:
    """Kaskada w składni ``--attack`` CLI: ``jpeg:quality=50+median:kernel=3``."""
    return storage_mgr.CASCADE_SEPARATOR.join(f"{name}:{format_params(params)}" for name, params in cascade)


def format_payload(payload: Mapping[str, Any]) -> str:
    """Sekcja ``payload`` manifestu: tryb i ziarno albo plik logo."""
    if payload.get("mode") == engine.PAYLOAD_RANDOM:
        return f"{engine.PAYLOAD_RANDOM}, seed={payload.get('seed')}"
    return f"{engine.PAYLOAD_LOGO}, {payload.get('logo')}"


def format_metric(column: str, value: Any) -> str:
    """Wartość metryki z liczbą miejsc po przecinku z ``metrics.METRIC_DECIMALS`` (jak w CLI)."""
    number = float(value)
    if math.isnan(number):
        return MISSING_VALUE
    if math.isinf(number):
        return "∞" if number > 0 else "-∞"
    return f"{number:.{metrics.METRIC_DECIMALS[column]}f}"


def yes_no(value: Any) -> str:
    """Wartość logiczna jako ``tak``/``nie`` (kolumna ``passed``, ``is_blind``)."""
    if isinstance(value, str):
        return YES if value.strip().lower() == "true" else NO
    return YES if value else NO


def profile_label(name: str) -> str:
    """Opis profilu ładunku z ``payload_mgr.PROFILES``."""
    profile = payload_mgr.PROFILES[name]
    return f"{name} – {profile.n_bits} bitów, logo {profile.side}x{profile.side} px"


def profile_control(key: str) -> str:
    """Wybór profilu ładunku (kontrolka formularza)."""
    names = list(payload_mgr.PROFILES)
    return st.radio(
        "Profil ładunku",
        names,
        index=names.index(engine.DEFAULT_PROFILE),
        format_func=profile_label,
        horizontal=True,
        key=key,
    )


def payload_controls(key_prefix: str, default_mode: str = engine.PAYLOAD_LOGO) -> PayloadSettings:
    """Profil, tryb ładunku i ziarno trybu ``random`` (kontrolki formularza)."""
    profile = profile_control(f"{key_prefix}-profile")
    mode = st.radio(
        "Tryb ładunku",
        PAYLOAD_MODES,
        index=PAYLOAD_MODES.index(default_mode),
        horizontal=True,
        key=f"{key_prefix}-payload",
    )
    seed = st.number_input(
        "Ziarno trybu random (seed)", value=payload_mgr.DEFAULT_RANDOM_SEED, step=1, key=f"{key_prefix}-seed"
    )
    return PayloadSettings(profile, mode, int(seed))


def dataset_folder_control(key: str) -> Path | None:
    """Wybór folderu obrazów z ``workspace/datasets/``; ``None`` (z komunikatem), gdy brak obrazów."""
    folders = {display_path(folder): folder for folder in dataset_folders()}
    if not folders:
        st.info("Brak obrazów w workspace/datasets/ i workspace/uploads/. Wczytaj obraz z dysku.")
        return None
    return folders[st.selectbox("Folder obrazów (workspace/datasets/, workspace/uploads/)", list(folders), key=key)]


def logo_control(key: str) -> Path:
    """Wybór pliku logo trybu ``logo`` (``src/logo.png`` lub ``workspace/payloads/``)."""
    logos = {display_path(logo): logo for logo in logo_files()}
    return logos[st.selectbox("Plik logo (tryb logo)", list(logos), key=key)]


def logo_preview(logo: Path) -> None:
    """Ładunek logo dla każdego profilu (profil wybiera się w formularzu, więc podgląd obejmuje wszystkie)."""
    with input_errors():
        for column, name in zip(st.columns(len(payload_mgr.PROFILES)), payload_mgr.PROFILES, strict=True):
            side = payload_mgr.PROFILES[name].side
            with column:
                logo_image(payload_logo(logo, name), f"Ładunek profilu {name} ({side}x{side})")


def plugin_param_control(name: str, spec: Mapping[str, Any], key: str) -> Any:
    """Kontrolka hiperparametru wtyczki; typ i zakres wyłącznie z ``PLUGIN_CONFIG["params"]``.

    ``int`` o zakresie ≤ 1000 i ``float`` → suwak, ``int`` o szerszym zakresie (``seed``) → pole
    liczbowe, ``choices`` → lista wyboru. Wartość suwaka ``float`` jest zaokrąglana do kroku
    suwaka, aby w ``params`` nie trafiał błąd reprezentacji binarnej (np. 0.30000000000000004).
    """
    default = spec["default"]
    description = spec.get("description")
    if "choices" in spec:
        choices = list(spec["choices"])
        return st.selectbox(name, choices, index=choices.index(default), help=description, key=key)
    declared_type = spec["type"]
    if declared_type == "bool":
        return st.checkbox(name, value=bool(default), help=description, key=key)
    low, high = spec.get("min"), spec.get("max")
    bounded = low is not None and high is not None
    if declared_type == "float" and bounded:
        value = st.slider(
            name,
            min_value=float(low),
            max_value=float(high),
            value=float(default),
            step=FLOAT_STEP,
            format=FLOAT_FORMAT,
            help=description,
            key=key,
        )
        return round(value, FLOAT_DECIMALS)
    if declared_type == "int" and bounded and high - low <= SLIDER_INT_SPAN_MAX:
        return st.slider(name, min_value=int(low), max_value=int(high), value=int(default), step=1, help=description, key=key)
    if declared_type in ("int", "float"):
        cast = int if declared_type == "int" else float
        value = st.number_input(
            name,
            min_value=_optional(low, cast),
            max_value=_optional(high, cast),
            value=cast(default),
            step=cast(1) if declared_type == "int" else None,
            help=description,
            key=key,
        )
        return cast(value)
    return st.text_input(name, value=str(default), help=description, key=key)


def plugin_params_controls(info: engine.PluginInfo, key_prefix: str) -> dict[str, Any]:
    """Kontrolki wszystkich hiperparametrów wtyczki (wewnątrz ``st.form``)."""
    return {
        name: plugin_param_control(name, spec, f"{key_prefix}-{info.key}-{name}")
        for name, spec in info.config["params"].items()
    }


def plugin_queue_controls(
    keys: Sequence[str], plugins: Mapping[str, engine.PluginInfo], key_prefix: str
) -> list[PluginRequest]:
    """Parametry kolejki wtyczek (wewnątrz ``st.form``) jako lista ``(klucz, params)`` dla ``core.engine``."""
    if not keys:
        st.caption("Kolejka wtyczek jest pusta: wybierz wtyczki nad formularzem.")
    requests: list[PluginRequest] = []
    for key in keys:
        info = plugins[key]
        st.markdown(f"**{key}** · {info.config['name']}")
        requests.append((key, plugin_params_controls(info, key_prefix)))
    return requests


def attack_param_control(attack: str, name: str, default: Any, key: str) -> Any:
    """Kontrolka parametru ataku: suwak tylko dla zakresów z ``attack_mgr.PARAM_RANGES``.

    Pozostałe parametry liczbowe → pole liczbowe bez granic (wartość spoza dziedziny
    odrzuca ``core``), ``kernel`` → pole o kroku 2 od 1, parametr logiczny → pole wyboru.
    """
    label = f"{attack}.{name}"
    if isinstance(default, bool):
        return st.checkbox(label, value=default, key=key)
    ranges = attack_mgr.PARAM_RANGES.get(attack, {})
    if name in ranges:
        low, high = ranges[name]
        if isinstance(default, int):
            return st.slider(label, min_value=int(low), max_value=int(high), value=default, step=1, key=key)
        value = st.slider(
            label,
            min_value=float(low),
            max_value=float(high),
            value=float(default),
            step=FLOAT_STEP,
            format=FLOAT_FORMAT,
            key=key,
        )
        return round(value, FLOAT_DECIMALS)
    if name == KERNEL_PARAM:
        return int(st.number_input(label, min_value=KERNEL_MIN, value=int(default), step=KERNEL_STEP, key=key))
    if isinstance(default, int):
        return int(st.number_input(label, value=default, step=1, key=key))
    return float(st.number_input(label, value=float(default), key=key))


def attack_entries_control(key_prefix: str) -> list[list[str]]:
    """Ataki pojedyncze i kreator kaskad (poza ``st.form``); zwraca pozycje listy ataków jako nazwy kroków.

    „Dodaj krok kaskady” dopisuje krok do kaskady w budowie, „Zatwierdź kaskadę” przenosi ją
    na listę. Stan kreatora (``st.session_state``) to konfiguracja widoku, nie wynik analizy.
    """
    draft_key, cascades_key, step_key = _cascade_keys(key_prefix)
    st.session_state.setdefault(draft_key, [])
    st.session_state.setdefault(cascades_key, [])
    singles = st.multiselect("Ataki pojedyncze", attack_mgr.attack_names(), key=f"{key_prefix}-singles")
    draft: list[str] = st.session_state[draft_key]

    step_column, add_column = st.columns([2, 1], vertical_alignment="bottom")
    with step_column:
        st.selectbox("Krok kaskady", attack_mgr.attack_names(), key=step_key)
    with add_column:
        st.button(
            "Dodaj krok kaskady", type="secondary", width="stretch", on_click=_add_cascade_step, args=(key_prefix,)
        )
    pending = f" {storage_mgr.CASCADE_SEPARATOR} ".join(draft) if draft else "brak kroków"
    st.caption(f"Kaskada w budowie (kroki wykonywane po kolei): {pending}")
    commit_column, reset_column = st.columns(2)
    with commit_column:
        st.button(
            "Zatwierdź kaskadę",
            type="secondary",
            width="stretch",
            disabled=not draft,
            on_click=_commit_cascade,
            args=(key_prefix,),
        )
    with reset_column:
        st.button(
            "Wyczyść kaskady",
            type="secondary",
            width="stretch",
            disabled=not (draft or st.session_state[cascades_key]),
            on_click=_reset_cascades,
            args=(key_prefix,),
        )
    return [[name] for name in singles] + [list(cascade) for cascade in st.session_state[cascades_key]]


def cascade_queue_controls(entries: Sequence[Sequence[str]], key_prefix: str) -> list[AttackCascade]:
    """Parametry listy ataków i kaskad (wewnątrz ``st.form``), wartości domyślne z ``attack_mgr.resolve_params``."""
    if not entries:
        st.caption("Lista ataków jest pusta: wybierz ataki lub zbuduj kaskadę nad formularzem.")
    cascades: list[AttackCascade] = []
    for index, names in enumerate(entries, start=1):
        label = storage_mgr.CASCADE_SEPARATOR.join(names)
        st.markdown(f"**{index}. {label}**")
        cascade: AttackCascade = []
        for step, name in enumerate(names):
            params = {
                param: attack_param_control(name, param, default, f"{key_prefix}-{index}-{label}-{step}-{param}")
                for param, default in attack_mgr.resolve_params(name).items()
            }
            cascade.append((name, params))
        cascades.append(cascade)
    return cascades


@contextmanager
def input_errors() -> Iterator[None]:
    """Błąd danych wejściowych zgłoszony przez ``core`` jako pojedynczy ``st.error``; widok działa dalej."""
    try:
        yield
    except USER_INPUT_ERRORS as error:
        message = error.args[0] if isinstance(error, KeyError) and error.args else error
        st.error(f"{type(error).__name__}: {plain_text(str(message))}")


def plain_text(text: str) -> str:
    """Tekst wyświetlany dosłownie w elemencie Markdown (``st.error``): znaki specjalne poprzedzone ``\\``."""
    return MARKDOWN_SPECIAL_CHARACTERS.sub(r"\\\1", text)


@contextmanager
def progress_bar() -> Iterator[engine.ProgressCallback]:
    """Pasek postępu zasilany funkcją zwrotną ``on_progress(done, total)`` silnika, usuwany po etapie."""
    bar = st.progress(0.0, text="Przygotowanie etapu")

    def on_progress(done: int, total: int) -> None:
        fraction = min(done / total, 1.0) if total else 1.0
        bar.progress(fraction, text=f"Wykonano {done} / {total}")

    try:
        yield on_progress
    finally:
        bar.empty()


def stage_errors(errors: Sequence[str]) -> None:
    """Błędy wykonania kombinacji (``StageReport.errors``) w jednym zwiniętym panelu."""
    if not errors:
        return
    with st.expander(f"Błędy wykonania ({len(errors)})"):
        st.caption(f"Szczegóły: {display_path(storage_mgr.errors_log_path())}")
        for error in errors:
            st.text(error)


def results_table(results: pd.DataFrame) -> None:
    """Tabela ``results.csv``: nazwy kolumn bez tłumaczenia, liczby według ``metrics.METRIC_DECIMALS``."""
    display = results.assign(**{PASSED_COLUMN: results[PASSED_COLUMN].map(yes_no)})
    column_config = {
        column: st.column_config.NumberColumn(column, format=f"%.{decimals}f")
        for column, decimals in metrics.METRIC_DECIMALS.items()
    }
    st.dataframe(display, hide_index=True, column_config=column_config)


def stage_image(path: Path) -> None:
    """Obraz etapu z podpisem równym nazwie pliku z sesji."""
    if path.is_file():
        st.image(str(path), caption=path.name, width="stretch")
    else:
        st.caption(f"Brak pliku {path.name}")


def cached_difference_map(reference: Path, compared: Path) -> np.ndarray | None:
    """Mapa ``metrics.difference_map`` pary plików, buforowana po (ścieżka, czas modyfikacji)."""
    if not (reference.is_file() and compared.is_file()):
        return None
    return _difference_map(str(reference), reference.stat().st_mtime_ns, str(compared), compared.stat().st_mtime_ns)


def difference_chart(difference: np.ndarray | None, key: str, zmax: int | None = None) -> None:
    """Mapa różnic w skali ``inferno`` od 0, bez osi i bez wzmocnienia; ``zmax`` wspólny dla siatki."""
    if difference is None:
        st.caption("Brak pary obrazów do mapy różnic.")
        return
    figure = px.imshow(difference, color_continuous_scale=DIFFERENCE_COLOR_SCALE, zmin=0, zmax=zmax)
    figure.update_xaxes(visible=False)
    figure.update_yaxes(visible=False)
    figure.update_layout(
        height=DIFFERENCE_CHART_HEIGHT,
        margin={"l": 0, "r": 0, "t": 0, "b": 0},
        coloraxis_colorbar={"title": {"text": DIFFERENCE_SCALE_TITLE, "side": "right"}},
    )
    st.plotly_chart(figure, theme="streamlit", key=key)


def payload_logo(path: Path, profile_name: str) -> np.ndarray:
    """Logo w postaci osadzanych bitów profilu, powiększone do ``128x128`` px."""
    return _payload_logo(str(path), path.stat().st_mtime_ns, profile_name)


def session_logo(path: Path) -> np.ndarray:
    """Logo z ``3_extracted/`` powiększone do ``128x128`` px."""
    return _session_logo(str(path), path.stat().st_mtime_ns)


def logo_image(logo: np.ndarray, caption: str) -> None:
    """Powiększone logo binarne w natywnym rozmiarze podglądu."""
    st.image(logo, caption=caption, width=LOGO_PREVIEW_SIZE)


def enlarge_logo(logo: np.ndarray) -> np.ndarray:
    """Logo powiększone całkowitą krotnością (``np.repeat``) do ``128x128`` px, bez interpolacji."""
    factor = max(1, LOGO_PREVIEW_SIZE // logo.shape[0])
    return np.repeat(np.repeat(logo, factor, axis=0), factor, axis=1)


def grid_cells(count: int) -> Iterator[DeltaGenerator]:
    """Kolejne komórki siatki o ``GRID_COLUMNS`` kolumnach (nowy wiersz co ``GRID_COLUMNS`` elementów)."""
    columns: list[DeltaGenerator] = []
    for index in range(count):
        if index % GRID_COLUMNS == 0:
            columns = st.columns(GRID_COLUMNS)
        yield columns[index % GRID_COLUMNS]


def source_image(path: Path) -> np.ndarray:
    """Obraz źródłowy jako nośnik ``512x512`` RGB (``image_mgr.load_image``), buforowany po czasie modyfikacji."""
    return _source_image(str(path), path.stat().st_mtime_ns)


def preview_image_name(manifest: Mapping[str, Any], key: str) -> str:
    """Obraz źródłowy do podglądu; lista wyboru tylko przy wielu obrazach analizy."""
    names = manifest_image_names(manifest)
    if len(names) == 1:
        return names[0]
    return st.selectbox("Obraz do podglądu", names, key=key)


@contextmanager
def _explorer_root() -> Iterator[tk.Tk | None]:
    # Jedno okno naraz: kolejne kliknięcie podczas otwartego okna nie tworzy drugiego interpretera Tcl.
    if not EXPLORER_LOCK.acquire(blocking=False):
        yield None
        return
    root = tk.Tk()
    try:
        root.withdraw()
        root.attributes("-topmost", True)
        root.update()
        yield root
    finally:
        root.destroy()
        EXPLORER_LOCK.release()


def _import_preview_cell(source: Path, logo: bool) -> None:
    if logo:
        original = _original_image(str(source), source.stat().st_mtime_ns)
        st.image(original, caption=source.name, width="stretch")
        st.caption(f"`{original.shape[1]}x{original.shape[0]} px`: logo bez zmiany rozmiaru")
        return
    cover, description = _cover_preview(str(source), source.stat().st_mtime_ns)
    st.image(cover, caption=source.name, width="stretch")
    st.caption(f"`{description}`")


@st.cache_data(show_spinner=False)
def _original_image(path: str, mtime_ns: int) -> np.ndarray:
    return image_mgr.load_original_rgb(path)


@st.cache_data(show_spinner=False)
def _cover_preview(path: str, mtime_ns: int) -> tuple[np.ndarray, str]:
    original = image_mgr.load_original_rgb(path)
    return image_mgr.to_cover(original), image_mgr.cover_operation(original.shape).describe()


@st.cache_data(show_spinner=False)
def _difference_map(reference: str, reference_mtime_ns: int, compared: str, compared_mtime_ns: int) -> np.ndarray:
    return metrics.difference_map(image_mgr.load_image(reference), image_mgr.load_image(compared))


@st.cache_data(show_spinner=False)
def _payload_logo(path: str, mtime_ns: int, profile_name: str) -> np.ndarray:
    profile = payload_mgr.get_profile(profile_name)
    bits = payload_mgr.logo_to_bits(payload_mgr.load_logo(path), profile)
    return enlarge_logo(payload_mgr.bits_to_logo(bits, profile))


@st.cache_data(show_spinner=False)
def _session_logo(path: str, mtime_ns: int) -> np.ndarray:
    return enlarge_logo(payload_mgr.load_logo(path))


@st.cache_data(show_spinner=False)
def _source_image(path: str, mtime_ns: int) -> np.ndarray:
    return image_mgr.load_image(path)


@st.cache_data(show_spinner=False, max_entries=RESULTS_CACHE_ENTRIES)
def _session_results(session: str, mtime_ns: int) -> pd.DataFrame:
    return storage_mgr.read_results(Path(session))


@st.cache_data(show_spinner=False, max_entries=RESULTS_CACHE_ENTRIES)
def _session_summary(session: str, mtime_ns: int) -> pd.DataFrame:
    return metrics.summarize_results(_session_results(session, mtime_ns))


def _cascade_keys(key_prefix: str) -> tuple[str, str, str]:
    return f"{key_prefix}-cascade-draft", f"{key_prefix}-cascades", f"{key_prefix}-cascade-step"


def _add_cascade_step(key_prefix: str) -> None:
    draft_key, _, step_key = _cascade_keys(key_prefix)
    st.session_state[draft_key] = [*st.session_state[draft_key], st.session_state[step_key]]


def _commit_cascade(key_prefix: str) -> None:
    draft_key, cascades_key, _ = _cascade_keys(key_prefix)
    st.session_state[cascades_key] = [*st.session_state[cascades_key], st.session_state[draft_key]]
    st.session_state[draft_key] = []


def _reset_cascades(key_prefix: str) -> None:
    draft_key, cascades_key, _ = _cascade_keys(key_prefix)
    st.session_state[draft_key] = []
    st.session_state[cascades_key] = []


def _optional(value: Any, cast: type) -> Any:
    return None if value is None else cast(value)


def _stage_file(stage: str, stem: str) -> Path:
    return storage_mgr.stage_dir(stage) / f"{stem}{storage_mgr.IMAGE_SUFFIX}"


def _is_image_name(name: str) -> bool:
    return Path(name).suffix.lower() in engine.IMAGE_EXTENSIONS
