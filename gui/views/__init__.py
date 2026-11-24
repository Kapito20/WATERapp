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

import functools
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
import plotly.colors
import plotly.express as px
import streamlit as st
from streamlit.delta_generator import DeltaGenerator

from core import attack_mgr, engine, image_mgr, metrics, payload_mgr, report_mgr, storage_mgr

DATASETS_DIR: Path = storage_mgr.WORKSPACE_DIR / "datasets"
UPLOADS_DIR: Path = storage_mgr.uploads_dir()
PAYLOADS_DIR: Path = storage_mgr.WORKSPACE_DIR / "payloads"
DEFAULT_COVER: Path = storage_mgr.PROJECT_ROOT / "src" / "example.png"
CURRENT_SESSION_LABEL: str = storage_mgr.CURRENT_DIR_NAME
SAVED_SESSION_PREFIX: str = f"{storage_mgr.SAVED_DIR_NAME}/"
FOLDER_LABEL_SUFFIX: str = "/"
LISTED_FOLDER_IMAGES_MAX: int = 50

SLIDER_INT_SPAN_MAX: int = 1000
QUEUE_GRID_COLUMNS: int = 3
FLOAT_DECIMALS: int = 3
FLOAT_STEP: float = 10.0**-FLOAT_DECIMALS
FLOAT_FORMAT: str = f"%.{FLOAT_DECIMALS}f"
KERNEL_STEP: int = 2

LOGO_PREVIEW_SIZE: int = 128
MARK_DISPLAY_SIZE: int = image_mgr.COVER_SIZE
DIFFERENCE_COLOR_SCALE: str = "inferno"
DIFFERENCE_SCALE_TITLE: str = "|Δ| [poziomy jasności]"
DIFFERENCE_LEVELS: int = 256
DIFFERENCE_SCALE_BAR_HEIGHT: int = 12
GRID_COLUMNS: int = 4
IMAGE_ROW_MAX: int = 6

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
EXPLORER_PLUGIN_FILETYPES: tuple[tuple[str, str], ...] = (("Wtyczka Python", "*.py"),)

ROLE_ORIGINAL: str = "Obraz oryginalny"
ROLE_IMPORTED: str = "Obraz wczytany (512x512)"
ROLE_EMBEDDED: str = "Obraz ze znakiem"
ROLE_ATTACKED: str = "Obraz po ataku"
ROLE_RECOVERED_MARK: str = "Znak odzyskany"
ROLE_REFERENCE_MARK: str = "Znak wzorcowy"
ROLE_EMBEDDING_MAP: str = "Mapa różnic: oryginał → ze znakiem"
ROLE_ATTACK_MAP: str = "Mapa różnic: ze znakiem → po ataku"
ROLE_OWN_IMAGE: str = "Obraz własny"

IMAGE_QUERY: str = "image"

SOURCE_SESSION: str = "Bieżąca sesja"
SOURCE_OWN_FILE: str = "Plik własny"
SOURCES: tuple[str, ...] = (SOURCE_SESSION, SOURCE_OWN_FILE)
SESSION_CAPTION_IMAGES: int = 3
NONE_VARIANT_NOTE: str = (
    f"Wariant `{metrics.NO_ATTACK}` (ocena obrazu ze znakiem bez ataku) jest wykonywany zawsze, także przy pustej liście ataków."
)
PDF_SAVE_TITLE: str = "Zapisz raport PDF"

REGION_FIELDS: tuple[str, ...] = ("x", "y", "width", "height")
IMPORT_REGION_TEXTS: Mapping[str, tuple[str, str]] = {
    "x": ("x [px]", "Kolumna lewego górnego narożnika obszaru w pikselach obrazu wczytanego."),
    "y": ("y [px]", "Wiersz lewego górnego narożnika obszaru w pikselach obrazu wczytanego."),
    "width": ("szerokość [px]", "Szerokość obszaru w pikselach obrazu wczytanego."),
    "height": ("wysokość [px]", "Wysokość obszaru w pikselach obrazu wczytanego."),
}
REGION_PREVIEW_MAX_SIDE: int = 1024
REGION_CHART_HEIGHT: int = 360
REGION_OUTLINE_COLOR: str = "#22D3EE"
REGION_OUTLINE_WIDTH: int = 2
IMPORT_CACHE_ENTRIES: int = 16

ATTACK_EDITOR_KEY: str = "attack-step-editor"
ATTACK_EDITOR_GENERATION_KEY: str = "attack-step-editor-generation"
ATTACK_LIST_SUFFIX: str = "attack-list"
DEFAULT_EDITOR_ATTACK: str = attack_mgr.attack_names()[0]
SEED_PARAM: str = "seed"
FINE_FLOAT_SPAN_MAX: float = 1.0
FINE_FLOAT_DECIMALS: int = 2
COARSE_FLOAT_DECIMALS: int = 1
CROP_ATTACK: str = "cropping"
CROP_RESYNC_PARAM: str = "oracle_resync"
CROP_FRACTION_PARAM: str = "fraction"
CROP_MODE_REGION: str = "Fragment zaznaczony myszą"
CROP_MODE_FRACTION: str = "Bez obszaru (wariant fraction)"
CROP_MODES: tuple[str, ...] = (CROP_MODE_REGION, CROP_MODE_FRACTION)
FULL_REGION: tuple[int, int, int, int] = (0, 0, image_mgr.COVER_SIZE, image_mgr.COVER_SIZE)
EMPTY_REGION: tuple[int, int, int, int] = (0, 0, 0, 0)
ATTACK_PREVIEW_CACHE_ENTRIES: int = 64
RANGE_DEFAULT_INTERVALS: int = 4
RANGE_BOUNDS: tuple[str, ...] = ("start", "stop", "step")

YES: str = "tak"
NO: str = "nie"
BLIND_EXTRACTION: str = "ślepa"
NON_BLIND_EXTRACTION: str = "nieślepa"
MISSING_VALUE: str = "—"
THOUSANDS_MIN: int = 10_000
# Twarda spacja: liczba z odstępem tysięcy nie łamie się między wierszami chipu ani stopki.
THOUSANDS_SEPARATOR: str = " "
PARAMS_DISPLAY_SEPARATOR: str = ", "
CASCADE_DISPLAY_SEPARATOR: str = " + "
CITATION_TWO_AUTHORS: str = " i "
CITATION_ET_AL: str = " i in."
NO_ATTACK_HELP: str = f"Wariant `{metrics.NO_ATTACK}`: ekstrakcja z obrazu ze znakiem, bez ataku."
PAYLOAD_MODE_HELP: str = (
    f"`{engine.PAYLOAD_LOGO}` – bity z binaryzacji pliku logo w rozmiarze profilu; "
    f"`{engine.PAYLOAD_RANDOM}` – bity pseudolosowe z ziarna i nazwy obrazu nośnego."
)
PAYLOAD_SEED_HELP: str = (
    f"Ziarno generatora bitów trybu `{engine.PAYLOAD_RANDOM}`; ten sam obraz nośny i to samo ziarno dają ten sam ładunek."
)
CROP_MODE_HELP: str = (
    "Fragment zaznaczony myszą staje się nowym obrazem 512x512; bez obszaru atak zeruje brzeg obrazu "
    "(wariant fraction, 01_PROJECT_ASSUMPTIONS.md §4.3)."
)
RANGE_BOUND_HELP: Mapping[str, str] = {
    "start": "Pierwsza wartość parametru w zakresie.",
    "stop": "Ostatnia wartość parametru (włącznie, gdy wypada na krok).",
    "step": "Odstęp kolejnych wartości zakresu.",
}
PASSED_COLUMN: str = "passed"
PLUGIN_COLUMN: str = "plugin"
PAYLOAD_MODES: tuple[str, ...] = (engine.PAYLOAD_LOGO, engine.PAYLOAD_RANDOM)
RESULTS_CACHE_ENTRIES: int = 8

USER_INPUT_ERRORS: tuple[type[Exception], ...] = (
    ValueError,
    KeyError,
    FileNotFoundError,
    FileExistsError,
    PermissionError,
    TypeError,
)

PluginRequest = tuple[str, dict[str, Any]]
AttackCascade = list[tuple[str, dict[str, Any]]]
RegionValues = tuple[int, int, int, int]
Badge = tuple[str, str] | tuple[str, str, str | None]
ParamHelpRow = tuple[str, Any, str]


@dataclass(frozen=True)
class PayloadSettings:
    """Profil i źródło ładunku wybrane w formularzu (argumenty ``profile``, ``payload_mode``, ``seed`` silnika)."""

    profile: str
    mode: str
    seed: int


@dataclass(frozen=True)
class QueueEntry:
    """Wpis kolejki algorytmów: stały identyfikator (część kluczy kontrolek, nie pozycja) i klucz wtyczki."""

    entry_id: int
    plugin: str


@dataclass(frozen=True)
class ImageCell:
    """Komórka wiersza obrazów (``gui.md`` §6): rola kafelka (§2), nazwa roli obrazu (§4) i obraz.

    ``image`` to plik, tablica ``uint8`` 512x512 albo ``None`` (brak pliku). ``source`` – treść
    dymku podpisu (dla pliku domyślnie jego ścieżka). ``scale_max`` – górna granica paska
    skali mapy różnic; ``None`` dla obrazów bez skali.
    """

    tile_role: str
    role: str
    image: Path | np.ndarray | None
    source: str = ""
    scale_max: int | None = None

    @property
    def help_text(self) -> str:
        """Ścieżka pliku albo opis źródła obrazu wyświetlany w dymku podpisu."""
        if self.source:
            return self.source
        return display_path(self.image) if isinstance(self.image, Path) else self.role

    @property
    def available(self) -> bool:
        """Czy obraz istnieje (tablica albo istniejący plik)."""
        if isinstance(self.image, Path):
            return self.image.is_file()
        return self.image is not None


@dataclass(frozen=True)
class PreviewSource:
    """Plik, na którym edytor kroku ataku liczy podgląd, i nazwa jego roli (``gui.md`` §4)."""

    path: Path
    role: str


@dataclass(frozen=True)
class StepEditorTarget:
    """Otwarty edytor kroku: lista ataków, pozycja listy (``None`` – nowy atak) i krok (``None`` – nowy krok).

    ``generation`` tworzy nowe klucze kontrolek przy każdym otwarciu, więc edytor startuje od wartości kroku.
    """

    prefix: str
    cascade: int | None
    step: int | None
    generation: int


@dataclass(frozen=True)
class RangeTarget:
    """Parametr liczbowy kroku z listy ataków wybrany do zakresu ``start..stop..step`` (``gui.md`` §6)."""

    cascade: int
    step: int
    attack: str
    param: str
    low: float
    high: float
    is_int: bool

    @property
    def label(self) -> str:
        """Etykieta pozycji wyboru: pozycja listy, krok kaskady i parametr w składni ``atak.parametr``."""
        return f"{self.cascade + 1}.{self.step + 1} · {self.attack}.{self.param}"

    @property
    def key(self) -> str:
        """Fragment kluczy kontrolek zakresu: nowy wybór parametru daje nowe pola z wartościami domyślnymi."""
        return f"{self.cascade}-{self.step}-{self.attack}-{self.param}"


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


def panel(label: str, key: str, expanded: bool) -> DeltaGenerator:
    """Panel zwijany konfiguracji widoku (``gui.md`` §6) ze stanem w ``st.session_state[key]``.

    ``expanded`` obowiązuje przy pierwszym wyświetleniu (zwykle: brak wyników). Przycisk akcji
    zwija panel funkcją zwrotną ``collapse_panel``, więc wyniki zajmują całą szerokość.
    """
    return st.expander(label, expanded=expanded, key=key, on_change="rerun")


def collapse_panel(key: str) -> None:
    """Funkcja zwrotna przycisku akcji: zwija panel ``key`` przed przebiegiem skryptu z akcją."""
    st.session_state[key] = False


def source_control(key: str) -> str:
    """Wybór źródła (``gui.md`` §6): „Bieżąca sesja” (domyślnie) albo „Plik własny” – funkcja bez zmiany sesji."""
    return st.segmented_control("Źródło", SOURCES, default=SOURCE_SESSION, required=True, key=key)


def badge_row(badges: Sequence[Badge]) -> None:
    """Rząd chipów ``st.badge`` (tekst, kolor, opcjonalny dymek ``help``) w jednej linii (``gui.md`` §4, §6)."""
    with st.container(horizontal=True):
        for label, color, *help_text in badges:
            st.badge(label, color=color, help=help_text[0] if help_text else None)


def plugin_label(key: str) -> str:
    """Nazwa algorytmu w widokach (``gui.md`` §4): ``PLUGIN_CONFIG["name"]``; wtyczka spoza rejestru – klucz wielkimi literami."""
    info = _plugin_registry().get(key)
    return str(info.config["name"]) if info is not None else key.upper()


def short_citation(source: Mapping[str, Any]) -> str:
    """Cytat skrócony ``source`` (``gui.md`` §6): „Singh, 2017”, „Kundur i Hatzinakos, 1998”, „Chang i in., 2007”."""
    surnames = [_surname(str(author)) for author in source["authors"]]
    if len(surnames) == 1:
        authors = surnames[0]
    elif len(surnames) == 2:
        authors = CITATION_TWO_AUTHORS.join(surnames)
    else:
        authors = f"{surnames[0]}{CITATION_ET_AL}"
    return f"{authors}, {source['year']}"


def plugin_chip(key: str) -> Badge:
    """Chip algorytmu (``blue``) z dymkiem „<cytat skrócony>: <summary>.” (``gui.md`` §6)."""
    info = _plugin_registry().get(key)
    if info is None:
        return plugin_label(key), "blue"
    return plugin_label(key), "blue", f"{short_citation(info.config['source'])}: {info.description}."


def plugin_badges(key: str, params: Mapping[str, Any]) -> list[Badge]:
    """Chip algorytmu i chip parametrów ``nazwa=wartość, …`` z opisem każdego parametru w dymku (``gui.md`` §4)."""
    badges = [plugin_chip(key)]
    if params:
        badges.append((format_plugin_params(key, params), "gray", plugin_params_help(key, params)))
    return badges


def plugin_params(key: str, params: Mapping[str, Any]) -> dict[str, Any]:
    """``params`` w kolejności deklaracji ``PLUGIN_CONFIG["params"]`` (kolejność kontrolek).

    ``results.csv`` i nazwy plików przechowują ``params`` z kluczami posortowanymi (``storage_mgr.canonical_json``),
    więc bez tego porządku ten sam chip miałby w różnych widokach inną kolejność parametrów.
    """
    declared = [name for name in _plugin_schema(key) if name in params]
    return {name: params[name] for name in [*declared, *(name for name in params if name not in declared)]}


def format_plugin_params(key: str, params: Mapping[str, Any]) -> str:
    """Parametry wtyczki do wyświetlenia w kolejności deklaracji: ``nazwa=wartość, nazwa=wartość``."""
    return format_params(plugin_params(key, params))


def plugin_params_help(key: str, params: Mapping[str, Any]) -> str:
    """Dymek chipu parametrów wtyczki: ``symbol (nazwa) = wartość – opis`` z ``PLUGIN_CONFIG["params"]``."""
    schema = _plugin_schema(key)
    rows = [
        (plugin_param_label(name, schema.get(name, {})), value, str(schema.get(name, {}).get("description", "")))
        for name, value in plugin_params(key, params).items()
    ]
    return params_help(rows)


def attack_params_help(name: str, params: Mapping[str, Any]) -> str:
    """Dymek parametrów kroku ataku: ``nazwa = wartość – opis`` z ``attack_mgr.PARAM_INFO``."""
    texts = attack_mgr.PARAM_INFO.get(name, {})
    return params_help(
        [(param, value, texts[param].description if param in texts else "") for param, value in params.items()]
    )


def params_help(rows: Sequence[ParamHelpRow]) -> str:
    """Treść dymku parametrów (``gui.md`` §4): lista Markdown z wierszem ``etykieta = wartość – opis`` na parametr."""
    return "\n".join(
        f"- {label} = {format_value(value)}" + (f" – {description}" if description else "")
        for label, value, description in rows
    )


def attack_chip(cascade: AttackCascade) -> Badge:
    """Chip ataku ``nazwa(param=wartość, …)``, kroki kaskady połączone `` + ``, z opisami parametrów w dymku.

    Pusta kaskada to wariant ``none`` (ekstrakcja z obrazu ze znakiem).
    """
    if not cascade:
        return metrics.NO_ATTACK, "gray", NO_ATTACK_HELP
    if len(cascade) == 1:
        name, params = cascade[0]
        return cascade_label(cascade), "gray", attack_params_help(name, params)
    sections = [
        f"{step_role(position, name)}\n\n{attack_params_help(name, params)}"
        for position, (name, params) in enumerate(cascade, start=1)
    ]
    return cascade_label(cascade), "gray", "\n\n".join(sections)


def details(lines: Sequence[str]) -> None:
    """Zwinięty panel „Szczegóły” kafelka: nazwy ról → ścieżki plików i parametry operacji (``gui.md`` §4)."""
    with st.expander("Szczegóły"):
        st.markdown("\n".join(f"- {line}" for line in lines))


def image_row(cells: Sequence[ImageCell], key: str, columns: int | None = None) -> None:
    """Wiersz obrazów równej wielkości (``gui.md`` §6): kafelek z rolą na komórkę i podpis nazwą roli.

    Każdy obraz ma 512x512 px i szerokość kolumny, więc wszystkie wyświetlają się w tej samej
    wielkości. ``columns`` – liczba kolumn wiersza (domyślnie liczba komórek, najwyżej
    ``IMAGE_ROW_MAX``); wolne kolumny zostają puste, a dłuższa lista zawija się do kolejnego wiersza.
    """
    count = min(max(columns or len(cells), 1), IMAGE_ROW_MAX)
    for start in range(0, len(cells), count):
        row = cells[start : start + count]
        for offset, (column, cell) in enumerate(zip(st.columns(count), row)):
            with column, tile(cell.tile_role, f"{key}-{start + offset}", fill_row=True):
                _render_image_cell(cell)


def difference_cell(reference: Path, compared: Path, role: str, zmax: int | None = None) -> ImageCell:
    """Komórka mapy różnic pary plików (``metrics.difference_map``) w skali ``inferno`` od 0 do ``zmax``.

    ``zmax`` – wspólny górny kraniec skali siatki (Lab); domyślnie największa wartość mapy.
    """
    source = f"{display_path(reference)} → {display_path(compared)}"
    if not (reference.is_file() and compared.is_file()):
        return ImageCell(TILE_NEUTRAL, role, None, source)
    colored, scale = _difference_image(
        str(reference), reference.stat().st_mtime_ns, str(compared), compared.stat().st_mtime_ns, zmax
    )
    return ImageCell(TILE_NEUTRAL, role, colored, source, scale)


def difference_scale(zmax: int) -> None:
    """Pasek skali mapy różnic: gradient tablicy barw i zakres ``0 … zmax`` (``gui.md`` §6)."""
    st.image(_difference_scale_bar(), width="stretch")
    st.caption(f"`0 … {zmax}`  {DIFFERENCE_SCALE_TITLE}")


def embedding_quality(cover: Path, embedded: Path) -> tuple[float, float] | None:
    """PSNR i SSIM pary nośnik → obraz ze znakiem (``metrics.psnr``, ``metrics.ssim`` jak w ``evaluate()``).

    Podgląd w RAM (``gui.md`` §3) buforowany po (ścieżka, czas modyfikacji); ``None`` bez pary plików.
    """
    if not (cover.is_file() and embedded.is_file()):
        return None
    return _embedding_quality(str(cover), cover.stat().st_mtime_ns, str(embedded), embedded.stat().st_mtime_ns)


def reference_mark(manifest: Mapping[str, Any], image_name: str) -> tuple[np.ndarray, str]:
    """Znak wzorcowy obrazu sesji (``gui.md`` §7.4) powiększony do 512x512 px i opis jego źródła.

    Tryb ``logo`` – logo z manifestu po binaryzacji profilu; tryb ``random`` – bity
    ``payload_mgr.random_bits`` dla nazwy obrazu i ziarna, przedstawione jako obraz.
    """
    payload = manifest["payload"]
    profile = str(manifest["profile"])
    if payload["mode"] == engine.PAYLOAD_RANDOM:
        seed = int(payload["seed"])
        return _random_mark(image_name, profile, seed), f"{engine.PAYLOAD_RANDOM}:seed={seed} · {image_name}"
    logo = project_path(payload["logo"])
    return payload_logo(logo, profile), display_path(logo)


def export_pdf_report(session: Path, initial_name: str) -> None:
    """Okno „Zapisz jako”, a po wyborze pliku zapis bajtów ``report_mgr.export_pdf`` sesji (jak CLI ``report --pdf``).

    Wywoływana wyłącznie w gałęzi przycisku akcji; anulowanie okna nie zmienia niczego.
    """
    target = explorer_save_file(PDF_SAVE_TITLE, initial_name, PDF_FILETYPES)
    if target is None:
        return
    with input_errors(), st.spinner("Generowanie raportu PDF"):
        target.write_bytes(report_mgr.export_pdf(session))
        st.success(f"Zapisano raport PDF: `{target}`")


def cover_source_choices(include_folders: bool = True) -> dict[str, Path]:
    """Obrazy nośne do wyboru (``gui.md`` §7.2): etykieta (ścieżka względna, folder z ``/``) → ścieżka.

    Kolejność: ``src/example.png``, foldery i obrazy ``workspace/datasets/``, obrazy
    ``workspace/uploads/``. Obrazy folderu liczącego ponad ``LISTED_FOLDER_IMAGES_MAX`` plików
    (np. zbiory COCO, BOWS2) są dostępne wyłącznie jako cały folder.
    """
    choices = {display_path(DEFAULT_COVER): DEFAULT_COVER}
    for folder in dataset_folders(include_uploads=False):
        images = image_files(folder)
        if include_folders:
            choices[folder_label(folder)] = folder
        if len(images) <= LISTED_FOLDER_IMAGES_MAX:
            choices.update({display_path(image): image for image in images})
    choices.update({display_path(image): image for image in image_files(UPLOADS_DIR)})
    return choices


def folder_label(folder: Path) -> str:
    """Etykieta folderu na liście wyboru: ścieżka względna z końcowym ``/``."""
    return f"{display_path(folder)}{FOLDER_LABEL_SUFFIX}"


def choice_control(
    label: str, choices: Mapping[str, Path | None], key: str, help_text: str | None = None
) -> Path | None:
    """``st.selectbox`` etykiet ``choices`` z kluczem stanu; wybór, którego już nie ma na liście, wraca do pierwszej pozycji.

    Pozycja o wartości ``None`` oznacza brak pliku (np. opcjonalne logo wzorcowe); pusta lista → ``None``.
    """
    if not choices:
        return None
    if st.session_state.get(key) not in choices:
        st.session_state.pop(key, None)
    return choices[st.selectbox(label, list(choices), key=key, help=help_text)]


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


def explorer_open_plugin(title: str) -> Path | None:
    """Okno Eksploratora „Otwórz” z filtrem ``*.py`` (wtyczka użytkownika, ``plugin.md`` §7); anulowanie → ``None``."""
    with _explorer_root() as root:
        if root is None:
            return None
        selected = filedialog.askopenfilename(parent=root, title=title, filetypes=EXPLORER_PLUGIN_FILETYPES)
    return Path(selected) if selected else None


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


def image_import_control(key: str, logo: bool = False, label: str = "Wczytaj z dysku…") -> list[Path]:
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
    if st.button(label, key=f"{key}-open", type="secondary"):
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


def dataset_folders(include_uploads: bool = True) -> list[Path]:
    """Foldery ``workspace/datasets/`` (rekurencyjnie) i ``workspace/uploads/``, które zawierają obraz."""
    folders: list[Path] = []
    for root, subdirectories, files in os.walk(DATASETS_DIR):
        subdirectories.sort()
        if any(_is_image_name(name) for name in files):
            folders.append(Path(root))
    if include_uploads and image_files(UPLOADS_DIR):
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
    """Atak wiersza wyników do wyświetlenia (``cascade_label``) albo ``none``."""
    return cascade_label(row_cascade(row)) or metrics.NO_ATTACK


def cascade_label(cascade: AttackCascade) -> str:
    """Kaskada do wyświetlenia (``gui.md`` §4): ``jpeg(quality=50) + median(kernel=3)``; pusta – pusty napis."""
    return CASCADE_DISPLAY_SEPARATOR.join(step_chip(name, params) for name, params in cascade)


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
    """Parametry do wyświetlenia (``gui.md`` §4): ``nazwa=wartość, nazwa=wartość``."""
    return PARAMS_DISPLAY_SEPARATOR.join(f"{name}={format_value(value)}" for name, value in params.items())


def format_value(value: Any) -> str:
    """Wartość do wyświetlenia: liczba całkowita ≥ 10 000 z odstępem tysięcy (``gui.md`` §4), pozostałe bez zmian."""
    if isinstance(value, int) and not isinstance(value, bool) and abs(value) >= THOUSANDS_MIN:
        return f"{value:,}".replace(",", THOUSANDS_SEPARATOR)
    return str(value)


def format_cascade(cascade: AttackCascade) -> str:
    """Kaskada w składni ``--attack`` CLI, bez spacji: ``jpeg:quality=50+median:kernel=3``."""
    return storage_mgr.CASCADE_SEPARATOR.join(
        f"{name}{engine.ATTACK_NAME_SEPARATOR}{_cli_params(params)}" for name, params in cascade
    )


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


def extraction_kind(info: engine.PluginInfo) -> str:
    """Rodzaj ekstrakcji wtyczki: ``ślepa`` albo ``nieślepa`` (wymaga obrazu oryginalnego)."""
    return BLIND_EXTRACTION if info.is_blind else NON_BLIND_EXTRACTION


def profile_label(name: str) -> str:
    """Opis profilu ładunku z ``payload_mgr.PROFILES``."""
    profile = payload_mgr.PROFILES[name]
    return f"{name} – {profile.n_bits} bitów, logo {profile.side}x{profile.side} px"


def profile_help() -> str:
    """Dymek wyboru profilu: liczba bitów i wymiary logo każdego profilu z ``payload_mgr.PROFILES``."""
    profiles = "; ".join(profile_label(name) for name in payload_mgr.PROFILES)
    return f"Długość ładunku znaku: {profiles}. Algorytm musi deklarować profil w supported_profiles."


def profile_control(key: str) -> str:
    """Wybór profilu ładunku (kontrolka formularza)."""
    names = list(payload_mgr.PROFILES)
    return st.radio(
        "Profil ładunku",
        names,
        index=names.index(engine.DEFAULT_PROFILE),
        format_func=profile_label,
        horizontal=True,
        help=profile_help(),
        key=key,
    )


def payload_mode_control(key: str, default_mode: str = engine.PAYLOAD_LOGO) -> str:
    """Wybór trybu ładunku ``logo`` / ``random`` z opisem w dymku."""
    return st.radio(
        "Tryb ładunku",
        PAYLOAD_MODES,
        index=PAYLOAD_MODES.index(default_mode),
        horizontal=True,
        help=PAYLOAD_MODE_HELP,
        key=key,
    )


def payload_seed_control(label: str, key: str) -> int:
    """Ziarno trybu ``random`` (pole liczbowe ≥ 0) z opisem w dymku."""
    return int(
        st.number_input(
            label, min_value=0, value=payload_mgr.DEFAULT_RANDOM_SEED, step=1, help=PAYLOAD_SEED_HELP, key=key
        )
    )


def payload_controls(key_prefix: str, default_mode: str = engine.PAYLOAD_LOGO) -> PayloadSettings:
    """Profil, tryb ładunku i ziarno trybu ``random`` (kontrolki formularza)."""
    profile = profile_control(f"{key_prefix}-profile")
    mode = payload_mode_control(f"{key_prefix}-payload", default_mode)
    seed = payload_seed_control("Ziarno trybu random (seed)", f"{key_prefix}-seed")
    return PayloadSettings(profile, mode, seed)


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


def plugin_param_label(name: str, spec: Mapping[str, Any]) -> str:
    """Etykieta kontrolki parametru: ``symbol (nazwa)`` z ``PLUGIN_CONFIG``, bez symbolu – sama nazwa."""
    symbol = spec.get("symbol")
    return f"{symbol} ({name})" if symbol else name


def plugin_param_control(name: str, spec: Mapping[str, Any], key: str) -> Any:
    """Kontrolka hiperparametru wtyczki; typ i zakres wyłącznie z ``PLUGIN_CONFIG["params"]``.

    ``int`` o zakresie ≤ 1000 i ``float`` → suwak, ``int`` o szerszym zakresie (``seed``) → pole
    liczbowe, ``choices`` → lista wyboru.
    """
    label = plugin_param_label(name, spec)
    default = spec["default"]
    description = spec.get("description")
    if "choices" in spec:
        choices = list(spec["choices"])
        return st.selectbox(label, choices, index=choices.index(default), help=description, key=key)
    declared_type = spec["type"]
    if declared_type == "bool":
        return st.checkbox(label, value=bool(default), help=description, key=key)
    low, high = spec.get("min"), spec.get("max")
    if _is_float_slider(spec):
        value = st.slider(
            label,
            min_value=float(low),
            max_value=float(high),
            value=float(default),
            step=FLOAT_STEP,
            format=FLOAT_FORMAT,
            help=description,
            key=key,
        )
        return _param_value(spec, value)
    if declared_type == "int" and low is not None and high is not None and high - low <= SLIDER_INT_SPAN_MAX:
        return st.slider(label, min_value=int(low), max_value=int(high), value=int(default), step=1, help=description, key=key)
    if declared_type in ("int", "float"):
        cast = int if declared_type == "int" else float
        value = st.number_input(
            label,
            min_value=_optional(low, cast),
            max_value=_optional(high, cast),
            value=cast(default),
            step=cast(1) if declared_type == "int" else None,
            help=description,
            key=key,
        )
        return cast(value)
    return st.text_input(label, value=str(default), help=description, key=key)


def plugin_params_controls(info: engine.PluginInfo, key_prefix: str) -> dict[str, Any]:
    """Parametry wtyczki (wewnątrz ``st.form``): kontrolki sterowalnych, chipy stałych (``plugin.md`` §1.3).

    Klucz kontrolki to ``<key_prefix>-<nazwa parametru>``. Parametr stały przyjmuje ``default``,
    więc wynik zawiera komplet ``params`` w kolejności deklaracji.
    """
    schema: Mapping[str, Mapping[str, Any]] = info.config["params"]
    tunable = {
        name: plugin_param_control(name, schema[name], f"{key_prefix}-{name}") for name in info.tunable_params
    }
    fixed_params_badges(info)
    return {name: tunable.get(name, spec["default"]) for name, spec in schema.items()}


def fixed_params_badges(info: engine.PluginInfo) -> None:
    """Chipy parametrów stałych (``tunable=False``) z wartością domyślną i opisem w dymku."""
    fixed = {name: spec for name, spec in info.config["params"].items() if name not in info.tunable_params}
    if not fixed:
        return
    st.caption("Parametry stałe (wartości domyślne)")
    with st.container(horizontal=True):
        for name, spec in fixed.items():
            st.badge(f"{name}={format_value(spec['default'])}", color="gray", help=spec.get("description"))


def queue_entries(key_prefix: str) -> list[QueueEntry]:
    """Wpisy kolejki algorytmów widoku w kolejności dodania (konfiguracja widoku w ``st.session_state``)."""
    return list(st.session_state.get(_queue_key(key_prefix), []))


def plugin_queue_editor(plugins: Mapping[str, engine.PluginInfo], key_prefix: str) -> list[QueueEntry]:
    """Kolejka algorytmów poza ``st.form`` (``gui.md`` §6): wybór wtyczki z „Dodaj do kolejki” i lista wpisów.

    Ta sama wtyczka może wystąpić kilka razy – każdy wpis to osobna gałąź z własnymi ``params``.
    „Usuń” usuwa wpis po stałym identyfikatorze, więc wartości kontrolek pozostałych wpisów się nie przesuwają.
    """
    choice_column, add_column = st.columns([2, 1], vertical_alignment="bottom")
    with choice_column:
        choice = st.selectbox("Algorytm", list(plugins), format_func=plugin_label, key=f"{key_prefix}-queue-choice")
    with add_column:
        st.button(
            "Dodaj do kolejki",
            key=f"{key_prefix}-queue-add",
            type="secondary",
            width="stretch",
            disabled=choice is None,
            on_click=_add_queue_entry,
            args=(key_prefix,),
        )
    entries = queue_entries(key_prefix)
    if not entries:
        st.caption("Kolejka jest pusta: wybierz algorytm i kliknij „Dodaj do kolejki”.")
    for number, entry in enumerate(entries, start=1):
        label_column, remove_column = st.columns([2, 1], vertical_alignment="center")
        label_column.markdown(f"**#{number} · {plugin_label(entry.plugin)}**")
        remove_column.button(
            "Usuń",
            key=f"{key_prefix}-queue-remove-{entry.entry_id}",
            type="secondary",
            width="stretch",
            on_click=_remove_queue_entry,
            args=(key_prefix, entry.entry_id),
        )
    return entries


def plugin_queue_tiles(
    entries: Sequence[QueueEntry], plugins: Mapping[str, engine.PluginInfo], key_prefix: str
) -> list[PluginRequest]:
    """Siatka kafelków wpisów kolejki (wewnątrz ``st.form``, ``gui.md`` §6) jako lista ``(klucz, params)``.

    Kafelek wpisu: nagłówek ``#n · <name> · <cytat skrócony>``, kontrolki parametrów
    sterowalnych z kluczem ``<key_prefix>-<id wpisu>-<parametr>`` i chipy parametrów stałych.
    """
    numbered = list(enumerate(entries, start=1))
    requests: list[PluginRequest] = []
    for start in range(0, len(numbered), QUEUE_GRID_COLUMNS):
        row = numbered[start : start + QUEUE_GRID_COLUMNS]
        for column, (number, entry) in zip(st.columns(QUEUE_GRID_COLUMNS), row):
            info = plugins[entry.plugin]
            with column, tile(TILE_INPUT, f"{key_prefix}-entry-{entry.entry_id}", fill_row=True):
                st.markdown(f"**#{number} · {plugin_title(info)}**")
                st.caption(plugin_footer(info))
                requests.append((entry.plugin, plugin_params_controls(info, _entry_key_prefix(key_prefix, entry))))
    return requests


def plugin_title(info: engine.PluginInfo) -> str:
    """Tytuł kafelka algorytmu: ``<name> · <cytat skrócony>`` (np. „DCT · Chang i in., 2007”)."""
    return f"{plugin_label(info.key)} · {short_citation(info.config['source'])}"


def plugin_footer(info: engine.PluginInfo) -> str:
    """Pojemność z jednostką w etykiecie i rodzaj ekstrakcji: „Pojemność [bit] `8192` · Ekstrakcja `ślepa`”."""
    return (
        f"Pojemność [bit] `{format_value(info.max_capacity_bits)}` · Ekstrakcja `{extraction_kind(info)}`"
    )


def queue_distinct(requests: Sequence[PluginRequest]) -> bool:
    """Gotowość kolejki (W17): wpisy tej samej wtyczki z identycznymi ``params`` jako ``st.info`` z numerami.

    ``core`` scaliłby takie wpisy po cichu w jedną gałąź. Wartości kontrolek formularza docierają
    do skryptu dopiero z kliknięciem, więc przycisk akcji pozostaje aktywny, a kliknięcie przy
    powtórzeniu nie uruchamia akcji (wynik ``False``).
    """
    groups = _duplicate_groups(requests)
    for numbers in groups:
        listed = ", ".join(f"#{number}" for number in numbers)
        name = plugin_label(requests[numbers[0] - 1][0])
        st.info(
            f"Wpisy {listed} ({name}) mają identyczne parametry – silnik wykonałby jedną "
            "gałąź. Zmień parametr jednego z wpisów albo usuń wpis."
        )
    return not groups


def queue_state_distinct(key_prefix: str, plugins: Mapping[str, engine.PluginInfo]) -> bool:
    """``queue_distinct`` bez komunikatu na wartościach z ``st.session_state`` (dla funkcji zwrotnych przycisku akcji)."""
    requests = [
        (entry.plugin, _state_params(plugins[entry.plugin], _entry_key_prefix(key_prefix, entry)))
        for entry in queue_entries(key_prefix)
    ]
    return not _duplicate_groups(requests)


def collapse_panel_when_queue_distinct(panel_key: str, key_prefix: str, plugins: Mapping[str, engine.PluginInfo]) -> None:
    """Funkcja zwrotna przycisku akcji z kolejką: zwija panel tylko wtedy, gdy akcja się wykona (``gui.md`` §6)."""
    if queue_state_distinct(key_prefix, plugins):
        collapse_panel(panel_key)


def attack_param_control(attack: str, name: str, default: Any, key: str) -> Any:
    """Kontrolka parametru ataku (``gui.md`` §6): granice wyłącznie z ``attack_mgr.PARAM_RANGES``.

    ``int`` → suwak o kroku 1, ``kernel`` → suwak o kroku 2 (wartości nieparzyste), ``float`` → suwak
    o kroku 0.01 dla zakresu o długości ≤ 1 i 0.1 dla pozostałych, ``seed`` → pole liczbowe,
    ``bool`` → pole wyboru. Wartość ``float`` jest zaokrąglana do kroku suwaka. Etykieta
    ``<etykieta> (nazwa)`` i opis w dymku pochodzą z ``attack_mgr.PARAM_INFO`` (``gui.md`` §6).
    """
    label, description = attack_param_texts(attack, name)
    if isinstance(default, bool):
        return st.checkbox(label, value=default, help=description, key=key)
    low, high = attack_mgr.PARAM_RANGES[attack][name]
    range_help = f"{description} Zakres {format_value(low)} … {format_value(high)}."
    if name == SEED_PARAM:
        return int(
            st.number_input(
                label, min_value=int(low), max_value=int(high), value=int(default), step=1, help=range_help, key=key
            )
        )
    if isinstance(default, int):
        step = KERNEL_STEP if name in attack_mgr.ODD_PARAMS else 1
        return st.slider(
            label, min_value=int(low), max_value=int(high), value=default, step=step, help=range_help, key=key
        )
    decimals = attack_float_decimals(low, high)
    value = st.slider(
        label,
        min_value=float(low),
        max_value=float(high),
        value=float(default),
        step=10.0**-decimals,
        format=f"%.{decimals}f",
        help=range_help,
        key=key,
    )
    return round(value, decimals)


def attack_param_texts(attack: str, name: str) -> tuple[str, str]:
    """Etykieta kontrolki ``<etykieta> (nazwa)`` i opis parametru ataku z ``attack_mgr.PARAM_INFO``."""
    info = attack_mgr.PARAM_INFO.get(attack, {}).get(name)
    if info is None:
        return name, ""
    return f"{info.label} ({name})", info.description


def attack_float_decimals(low: float, high: float) -> int:
    """Liczba miejsc po przecinku kroku kontrolki ``float`` ataku: 0.01 dla zakresu o długości ≤ 1, inaczej 0.1."""
    return FINE_FLOAT_DECIMALS if high - low <= FINE_FLOAT_SPAN_MAX else COARSE_FLOAT_DECIMALS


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


def step_role(position: int, name: str) -> str:
    """Nazwa roli obrazu po kroku kaskady (``gui.md`` §4): „Krok k: <atak>”."""
    return f"Krok {position}: {name}"


def step_chip(name: str, params: Mapping[str, Any]) -> str:
    """Chip kroku na liście kaskad: ``nazwa(param=wartość, …)`` (``gui.md`` §6)."""
    return f"{name}({format_params(params)})"


def attack_list_control(key_prefix: str, preview: PreviewSource | None) -> list[AttackCascade]:
    """Lista kaskad z edytorem kroku ataku (``gui.md`` §6), poza ``st.form``; wspólna dla Attack i Lab.

    Każda pozycja listy (pojedynczy atak to kaskada z jednym krokiem) pokazuje kroki jako chipy
    z przyciskami „Edytuj” i „Usuń”; „Dodaj krok” dopisuje krok do kaskady, „Dodaj atak” tworzy
    nową pozycję. Edytor otwiera się w ``st.dialog`` z podglądem kroku na pliku ``preview``
    (bez pliku edytor jest niedostępny). Stan otwarcia edytora leży w ``st.session_state``, więc
    pełny przebieg skryptu (także w ``AppTest``) nie zamyka okna; zamyka je zatwierdzenie,
    „Anuluj” albo kliknięcie poza oknem. Lista to definicja widoku, nie wynik analizy.

    Returns:
        Kaskady jako listy kroków ``(nazwa, parametry)`` z kompletem parametrów (``attack_mgr.resolve_params``).
    """
    cascades = _attack_list(key_prefix)
    editable = preview is not None
    if not cascades:
        st.caption("Lista ataków jest pusta: „Dodaj atak” otwiera edytor kroku.")
    for index, cascade in enumerate(cascades):
        _render_cascade_entry(key_prefix, index, cascade, editable)
    st.button(
        "Dodaj atak",
        key=f"{key_prefix}-add-attack",
        type="secondary",
        disabled=not editable,
        on_click=_open_step_editor,
        args=(key_prefix, None, None),
    )
    if not editable:
        st.caption("Edytor kroku wymaga obrazu do podglądu.")
    target = st.session_state.get(ATTACK_EDITOR_KEY)
    if target is not None and target.prefix == key_prefix:
        if preview is None:
            _close_step_editor()
        else:
            _step_editor(target, preview)
    return [list(cascade) for cascade in cascades]


def cascade_chain(path: Path, cascade: AttackCascade) -> list[np.ndarray]:
    """Obraz źródłowy (reguła 512x512) i obraz po każdym kroku kaskady (``attack_mgr.cascade_steps``).

    Podgląd w RAM (``gui.md`` §3) buforowany po (ścieżka, czas modyfikacji, kaskada).
    """
    return _cascade_chain(str(path), path.stat().st_mtime_ns, storage_mgr.canonical_json(cascade))


def attack_range_targets(cascades: Sequence[AttackCascade]) -> list[RangeTarget]:
    """Parametry liczbowe kroków listy ataków z granicami z ``attack_mgr.PARAM_RANGES`` (bez parametrów logicznych)."""
    targets: list[RangeTarget] = []
    for cascade_index, cascade in enumerate(cascades):
        for step_index, (name, params) in enumerate(cascade):
            ranges = attack_mgr.PARAM_RANGES[name]
            for param, value in params.items():
                if isinstance(value, bool) or param not in ranges:
                    continue
                low, high = ranges[param]
                targets.append(RangeTarget(cascade_index, step_index, name, param, low, high, isinstance(value, int)))
    return targets


def attack_range_target_control(cascades: Sequence[AttackCascade], key: str) -> tuple[bool, RangeTarget | None]:
    """Kontrolka zakresu, część poza ``st.form`` (``gui.md`` §6): „Zakres parametru” i wybór parametru ataku.

    Returns:
        Czy zakres jest włączony oraz wybrany parametr (``None`` przy wyłączonym zakresie albo braku parametrów).
    """
    enabled = st.checkbox(
        "Zakres parametru",
        key=f"{key}-enabled",
        help="Jeden parametr ataku zastąpiony zakresem start..stop..step; silnik rozwija go do listy ataków.",
    )
    if not enabled:
        return False, None
    targets = {target.label: target for target in attack_range_targets(cascades)}
    if not targets:
        st.caption("Lista ataków nie ma parametru liczbowego – dodaj atak.")
        return True, None
    choice_key = f"{key}-target"
    if st.session_state.get(choice_key) not in targets:
        st.session_state.pop(choice_key, None)
    label = st.selectbox(
        "Parametr zakresu", list(targets), key=choice_key, help="Pozycja listy ataków.krok · atak.parametr"
    )
    return True, targets[label]


def attack_range_bounds_control(target: RangeTarget, key: str) -> str:
    """Kontrolka zakresu, część w ``st.form``: pola ``start``, ``stop``, ``step`` z granicami ``PARAM_RANGES``.

    Returns:
        Tekst ``start..stop..step`` przekazywany silnikowi (rozwinięcie i walidację wykonuje ``core``).
    """
    decimals = 0 if target.is_int else attack_float_decimals(target.low, target.high)
    cast = int if target.is_int else float
    unit = cast(10.0**-decimals) if decimals else 1
    span = cast(target.high - target.low)
    bounds = {
        "start": (cast(target.low), cast(target.high)),
        "stop": (cast(target.low), cast(target.high)),
        "step": (unit, max(span, unit)),
    }
    values: list[int | float] = []
    domain = f"Dziedzina {target.attack}.{target.param}: {format_value(cast(target.low))} … {format_value(cast(target.high))}."
    for column, name, default in zip(st.columns(len(RANGE_BOUNDS)), RANGE_BOUNDS, _range_defaults(target), strict=True):
        low, high = bounds[name]
        with column:
            value = st.number_input(
                name,
                min_value=low,
                max_value=high,
                value=default,
                step=unit,
                format=None if target.is_int else f"%.{decimals}f",
                help=f"{RANGE_BOUND_HELP[name]} {domain}",
                key=f"{key}-{target.key}-{name}",
            )
        values.append(int(value) if target.is_int else round(float(value), decimals))
    text = engine.RANGE_SEPARATOR.join(str(value) if target.is_int else f"{value:.{decimals}f}" for value in values)
    st.caption(
        f"`{target.attack}.{target.param}={text}` – wartości włącznie ze stop, limit {engine.MAX_RANGE_VALUES} wartości."
    )
    return text


def with_attack_range(cascades: Sequence[AttackCascade], target: RangeTarget, text: str) -> list[AttackCascade]:
    """Lista ataków z wybranym parametrem zastąpionym tekstem zakresu (``02_ARCHITECTURE.md`` §2)."""
    ranged = [list(cascade) for cascade in cascades]
    name, params = ranged[target.cascade][target.step]
    ranged[target.cascade][target.step] = (name, {**params, target.param: text})
    return ranged


@contextmanager
def input_errors() -> Iterator[None]:
    """Błąd danych wejściowych zgłoszony przez ``core`` jako pojedynczy ``st.error``; widok działa dalej."""
    try:
        yield
    except USER_INPUT_ERRORS as error:
        message = error.args[0] if isinstance(error, KeyError) and error.args else error
        st.error(f"{type(error).__name__}: {plain_text(str(message))}")


def action_ready(missing: Sequence[str]) -> bool:
    """Gotowość przycisku akcji (``gui.md`` §6): brakujące wybory jako ``st.info``, bez wywołania ``core``.

    Wynik ``False`` wyłącza przycisk główny, więc pusty wybór nie uruchamia etapu, nie zwija
    panelu i nie kończy się komunikatem błędu silnika.
    """
    if missing:
        st.info(f"Nie wybrano: {', '.join(missing)}. Uzupełnij wybór, aby uruchomić.")
    return not missing


def session_caption(manifest: Mapping[str, Any]) -> None:
    """Podpis sekcji wyników: którą sesję prezentuje widok (utworzenie, obrazy, wtyczki z ``manifest.json``)."""
    created = str(manifest.get("created", "")).replace("T", " ")
    images = manifest_image_names(manifest)
    shown = ", ".join(images[:SESSION_CAPTION_IMAGES]) + ("…" if len(images) > SESSION_CAPTION_IMAGES else "")
    plugins = ", ".join(plugin_label(manifest_plugin_key(plugin)) for plugin in manifest["plugins"])
    st.caption(f"Bieżąca sesja z {created} · obrazy ({len(images)}): {shown} · algorytmy: {plugins or 'brak'}")


def manifest_plugin_key(plugin: Mapping[str, Any]) -> str:
    """Klucz wtyczki wpisu ``plugins`` manifestu (nazwa pliku bez ``_plugin.py``), także dla wtyczki usuniętej."""
    return Path(plugin["path"]).name.removesuffix(engine.PLUGIN_FILE_SUFFIX)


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
    """Tabela ``results.csv``: nazwy kolumn bez tłumaczenia, liczby według ``metrics.METRIC_DECIMALS``.

    Kolumna ``plugin`` pokazuje nazwę algorytmu (``plugin_label``); dane ``results.csv`` pozostają bez zmian.
    """
    display = results.assign(
        **{PASSED_COLUMN: results[PASSED_COLUMN].map(yes_no), PLUGIN_COLUMN: plugin_labels(results[PLUGIN_COLUMN])}
    )
    column_config = {
        column: st.column_config.NumberColumn(column, format=f"%.{decimals}f")
        for column, decimals in metrics.METRIC_DECIMALS.items()
    }
    st.dataframe(display, hide_index=True, column_config=column_config)


def plugin_labels(keys: pd.Series) -> pd.Series:
    """Kolumna kluczy wtyczek jako nazwy algorytmów (``plugin_label``) – wyłącznie do wyświetlenia."""
    return keys.map(plugin_label)


def cached_difference_map(reference: Path, compared: Path) -> np.ndarray | None:
    """Mapa ``metrics.difference_map`` pary plików, buforowana po (ścieżka, czas modyfikacji)."""
    if not (reference.is_file() and compared.is_file()):
        return None
    return _difference_map(str(reference), reference.stat().st_mtime_ns, str(compared), compared.stat().st_mtime_ns)


def payload_logo(path: Path, profile_name: str) -> np.ndarray:
    """Logo w postaci osadzanych bitów profilu, powiększone do ``512x512`` px."""
    return _payload_logo(str(path), path.stat().st_mtime_ns, profile_name)


def session_logo(path: Path) -> np.ndarray:
    """Logo z ``3_extracted/`` powiększone do ``512x512`` px."""
    return _session_logo(str(path), path.stat().st_mtime_ns)


def logo_image(logo: np.ndarray, caption: str) -> None:
    """Powiększone logo binarne w stałej szerokości podglądu ``LOGO_PREVIEW_SIZE``."""
    st.image(logo, caption=caption, width=LOGO_PREVIEW_SIZE)


def enlarge_logo(logo: np.ndarray) -> np.ndarray:
    """Logo powiększone całkowitą krotnością (``np.repeat``) do ``512x512`` px, bez interpolacji (``gui.md`` §6)."""
    factor = max(1, MARK_DISPLAY_SIZE // logo.shape[0])
    return np.repeat(np.repeat(logo, factor, axis=0), factor, axis=1)


def source_image(path: Path) -> np.ndarray:
    """Obraz źródłowy jako nośnik ``512x512`` RGB (``image_mgr.load_image``), buforowany po czasie modyfikacji."""
    return _source_image(str(path), path.stat().st_mtime_ns)


def cover_description(path: Path) -> str:
    """Opis reguły 512x512 dla pliku obrazu (``image_mgr.cover_operation``), np. „512x512 px: bez zmian”."""
    return _cover_description(str(path), path.stat().st_mtime_ns)


def preview_image_name(manifest: Mapping[str, Any], key: str, label: str = "Obraz do podglądu") -> str:
    """Obraz źródłowy do podglądu; lista wyboru tylko przy wielu obrazach analizy."""
    names = manifest_image_names(manifest)
    if len(names) == 1:
        return names[0]
    if st.session_state.get(key) not in names:
        st.session_state.pop(key, None)
    return st.selectbox(label, names, key=key)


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


def _image_import_preview(key: str, pending: Sequence[Path]) -> list[image_mgr.CropRegion | None]:
    st.caption(
        "Zaznacz myszą prostokąt na obrazie oryginalnym; każde nowe zaznaczenie zastępuje obszar, "
        "a pola pod obrazem można edytować."
    )
    generation = st.session_state.setdefault(f"{key}-generation", 0)
    stored: dict[int, RegionValues] = st.session_state.setdefault(f"{key}-regions", {})
    index = 0
    if len(pending) > 1:
        index = st.selectbox(
            "Plik do kadrowania",
            range(len(pending)),
            format_func=lambda position: pending[position].name,
            key=f"{key}-file-{generation}",
        )
    source = pending[index]
    mtime_ns = source.stat().st_mtime_ns
    preview, shape = _import_thumbnail(str(source), mtime_ns)
    center = _region_values(image_mgr.center_region(shape))
    stored[index] = region_selector(
        preview,
        shape,
        f"{key}-region-{generation}-{index}",
        ROLE_ORIGINAL,
        source,
        initial=stored.get(index, center),
        reset_values=center,
    )
    region = _chosen_region(stored[index], shape)
    cover, description = _region_cover_preview(str(source), mtime_ns, region)
    st.image(cover, width="stretch")
    role_caption(ROLE_IMPORTED, storage_mgr.import_target(source))
    st.caption(f"`{description}`")
    regions = [
        _chosen_region(stored[position], _import_thumbnail(str(path), path.stat().st_mtime_ns)[1])
        if position in stored
        else None
        for position, path in enumerate(pending)
    ]
    with st.expander("Szczegóły"):
        st.markdown(
            "\n".join(
                f"- `{display_path(path)}` → `{display_path(storage_mgr.import_target(path))}`: "
                + (region.describe() if region else "kadr środkowy całego obrazu")
                for path, region in zip(pending, regions, strict=True)
            )
        )
    return regions


def region_selector(
    preview: image_mgr.Thumbnail,
    shape: tuple[int, int],
    field_prefix: str,
    role: str,
    path: Path,
    initial: RegionValues,
    reset_values: RegionValues,
    reset_label: str = "Kadr środkowy",
    field_texts: Mapping[str, tuple[str, str]] = IMPORT_REGION_TEXTS,
) -> RegionValues:
    """Zaznaczenie obszaru myszą na obrazie i pola ``x``, ``y``, szerokość, wysokość (``gui.md`` §6).

    Prostokąt narysowany na ``st.plotly_chart(on_select=…, selection_mode="box")`` przelicza
    ``attack_mgr.region_from_box`` (granice obrazu ``shape``) i wpisuje w pola, które pozostają
    edytowalne; bieżący obszar z pól jest rysowany na obrazie, więc obrys zawsze odpowiada
    wartościom pól. Przycisk ``reset_label`` wpisuje ``reset_values``. Kontrolki leżą poza
    ``st.form``: zmieniają wyłącznie podgląd w RAM. ``initial`` odtwarza pola, których stan
    Streamlit usunął, gdy komponent nie był wyświetlany. ``field_texts`` – etykieta i dymek
    każdego pola (wczytanie z dysku albo parametry ``cropping`` z ``attack_mgr.PARAM_INFO``).

    Returns:
        ``(x, y, width, height)`` w pikselach obrazu.
    """
    st.button(
        reset_label,
        key=f"{field_prefix}-reset",
        type="secondary",
        on_click=_set_region_fields,
        args=(field_prefix, reset_values),
    )
    for name, initial_value in zip(REGION_FIELDS, initial, strict=True):
        st.session_state.setdefault(f"{field_prefix}-{name}", initial_value)
    _region_chart(preview, shape, field_prefix, tuple(st.session_state[f"{field_prefix}-{name}"] for name in REGION_FIELDS))
    role_caption(role, path)
    height, width = shape
    bounds = {"x": (0, width - 1), "y": (0, height - 1), "width": (1, width), "height": (1, height)}
    values: dict[str, int] = {}
    cells = [cell for _ in range(2) for cell in st.columns(2)]
    for cell, name in zip(cells, REGION_FIELDS, strict=True):
        low, high = bounds[name]
        label, description = field_texts[name]
        with cell:
            values[name] = int(
                st.number_input(
                    label, min_value=low, max_value=high, step=1, help=description, key=f"{field_prefix}-{name}"
                )
            )
    return tuple(values[name] for name in REGION_FIELDS)


def _region_chart(
    preview: image_mgr.Thumbnail, shape: tuple[int, int], field_prefix: str, values: RegionValues
) -> None:
    # Edycja uchwytami przywróconego po przeładowaniu zaznaczenia nie zawsze trafia do Streamlit
    # (sondy zadania 8.5a), dlatego uchwyty są wyłączone, a po każdym zaznaczeniu wykres powstaje
    # od nowa (nowy klucz) – kolejne zaznaczenie jest zawsze nowym zdarzeniem.
    chart_round = st.session_state.setdefault(f"{field_prefix}-chart-round", 0)
    chart_key = f"{field_prefix}-chart-{chart_round}"
    figure = px.imshow(preview.pixels, binary_string=True)
    figure.update_xaxes(visible=False)
    figure.update_yaxes(visible=False)
    figure.update_traces(hoverinfo="skip")
    x_edges, y_edges = preview.to_preview(image_mgr.CropRegion(*values))
    figure.add_shape(
        type="rect",
        x0=x_edges[0],
        x1=x_edges[1],
        y0=y_edges[0],
        y1=y_edges[1],
        line={"color": REGION_OUTLINE_COLOR, "width": REGION_OUTLINE_WIDTH},
    )
    figure.update_layout(height=REGION_CHART_HEIGHT, margin={"l": 0, "r": 0, "t": 0, "b": 0})
    st.plotly_chart(
        figure,
        theme="streamlit",
        key=chart_key,
        on_select=functools.partial(_apply_box_selection, field_prefix, chart_key, preview, shape),
        selection_mode="box",
        config={"editSelection": False, "displaylogo": False},
    )


def _render_image_cell(cell: ImageCell) -> None:
    if cell.available:
        st.image(str(cell.image) if isinstance(cell.image, Path) else cell.image, width="stretch")
    else:
        st.caption("Brak obrazu")
    st.caption(cell.role, help=cell.help_text)
    if cell.scale_max is not None:
        difference_scale(cell.scale_max)


@functools.cache
def _difference_palette() -> np.ndarray:
    colors = plotly.colors.sample_colorscale(DIFFERENCE_COLOR_SCALE, DIFFERENCE_LEVELS)
    return np.array([plotly.colors.unlabel_rgb(color) for color in colors]).round().astype(np.uint8)


@functools.cache
def _difference_scale_bar() -> np.ndarray:
    return np.repeat(_difference_palette()[np.newaxis], DIFFERENCE_SCALE_BAR_HEIGHT, axis=0)


def _colorize_difference(difference: np.ndarray, zmax: int) -> np.ndarray:
    """Indeks tablicy barw: wartość mapy znormalizowana do ``zmax`` (0 → pierwsza barwa, ``zmax`` → ostatnia)."""
    return _difference_palette()[(difference.astype(np.uint32) * (DIFFERENCE_LEVELS - 1)) // zmax]


def _logo_import_preview(pending: Sequence[Path]) -> None:
    st.caption(f"Logo trafia do `{display_path(storage_mgr.payloads_dir())}/` bez zmiany rozmiaru.")
    for column, source in zip(st.columns(min(len(pending), GRID_COLUMNS)), pending[:GRID_COLUMNS]):
        with column:
            st.image(_original_image(str(source), source.stat().st_mtime_ns), width="stretch")
            role_caption(ROLE_REFERENCE_MARK, source)
    if len(pending) > GRID_COLUMNS:
        st.caption(f"Podgląd {GRID_COLUMNS} z {len(pending)} plików.")
    with st.expander("Szczegóły"):
        st.markdown(
            "\n".join(
                f"- `{display_path(source)}` → `{display_path(storage_mgr.import_target(source, logo=True))}`"
                for source in pending
            )
        )


def _apply_box_selection(
    field_prefix: str, chart_key: str, preview: image_mgr.Thumbnail, shape: tuple[int, int]
) -> None:
    boxes = st.session_state[chart_key]["selection"].get("box") or []
    if boxes:
        x_range, y_range = preview.to_original(boxes[-1]["x"], boxes[-1]["y"])
        region = attack_mgr.region_from_box(x_range, y_range, shape=shape)
        if region["width"] and region["height"]:
            _set_region_fields(field_prefix, tuple(region[name] for name in REGION_FIELDS))
    st.session_state[f"{field_prefix}-chart-round"] += 1


def _set_region_fields(field_prefix: str, values: RegionValues) -> None:
    for name, value in zip(REGION_FIELDS, values, strict=True):
        st.session_state[f"{field_prefix}-{name}"] = value


def _region_values(region: image_mgr.CropRegion) -> RegionValues:
    return (region.x, region.y, region.width, region.height)


def _chosen_region(values: RegionValues, shape: tuple[int, int]) -> image_mgr.CropRegion | None:
    """Obszar do importu; kadr środkowy (``image_mgr.center_region``) → ``None``, czyli reguła jak w CLI bez ``--region``."""
    return None if values == _region_values(image_mgr.center_region(shape)) else image_mgr.CropRegion(*values)


def _clear_import(key: str) -> None:
    """Usuwa wybrane pliki i obszary; nowa generacja kluczy zeruje pola i zaznaczenie na wykresie."""
    st.session_state.pop(f"{key}-pending", None)
    st.session_state.pop(f"{key}-regions", None)
    st.session_state[f"{key}-generation"] = st.session_state.get(f"{key}-generation", 0) + 1


@st.cache_data(show_spinner=False)
def _original_image(path: str, mtime_ns: int) -> np.ndarray:
    return image_mgr.load_original_rgb(path)


@st.cache_data(show_spinner=False, max_entries=IMPORT_CACHE_ENTRIES)
def _import_thumbnail(path: str, mtime_ns: int) -> tuple[image_mgr.Thumbnail, tuple[int, int]]:
    original = _original_image(path, mtime_ns)
    return image_mgr.thumbnail(original, REGION_PREVIEW_MAX_SIDE), original.shape[:2]


@st.cache_data(show_spinner=False, max_entries=IMPORT_CACHE_ENTRIES)
def _region_cover_preview(
    path: str, mtime_ns: int, region: image_mgr.CropRegion | None
) -> tuple[np.ndarray, str]:
    original = _original_image(path, mtime_ns)
    return image_mgr.to_cover(original, region), image_mgr.cover_operation(original.shape, region).describe()


@st.cache_data(show_spinner=False)
def _difference_map(reference: str, reference_mtime_ns: int, compared: str, compared_mtime_ns: int) -> np.ndarray:
    return metrics.difference_map(image_mgr.load_image(reference), image_mgr.load_image(compared))


@st.cache_data(show_spinner=False)
def _difference_image(
    reference: str, reference_mtime_ns: int, compared: str, compared_mtime_ns: int, zmax: int | None = None
) -> tuple[np.ndarray, int]:
    difference = _difference_map(reference, reference_mtime_ns, compared, compared_mtime_ns)
    scale = max(zmax or 1, int(difference.max()))
    return _colorize_difference(difference, scale), scale


@st.cache_data(show_spinner=False)
def _embedding_quality(cover: str, cover_mtime_ns: int, embedded: str, embedded_mtime_ns: int) -> tuple[float, float]:
    cover_image = image_mgr.load_image(cover)
    embedded_image = image_mgr.load_image(embedded)
    return metrics.psnr(cover_image, embedded_image), metrics.ssim(cover_image, embedded_image)


@st.cache_data(show_spinner=False)
def _random_mark(image_name: str, profile_name: str, seed: int) -> np.ndarray:
    profile = payload_mgr.get_profile(profile_name)
    return enlarge_logo(payload_mgr.bits_to_logo(payload_mgr.random_bits(image_name, profile, seed), profile))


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


@st.cache_data(show_spinner=False)
def _cover_description(path: str, mtime_ns: int) -> str:
    return image_mgr.cover_operation(image_mgr.load_original_rgb(path).shape).describe()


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


def _render_cascade_entry(key_prefix: str, index: int, cascade: AttackCascade, editable: bool) -> None:
    kind = "atak" if len(cascade) == 1 else f"kaskada, {len(cascade)} kroki wykonywane po kolei"
    with tile(TILE_NEUTRAL, f"{key_prefix}-cascade-{index}"):
        st.markdown(f"**{index + 1}.** {kind}")
        for position, (name, params) in enumerate(cascade):
            with st.container(horizontal=True, vertical_alignment="center"):
                st.badge(
                    f"{position + 1}. {step_chip(name, params)}", color="gray", help=attack_params_help(name, params)
                )
                st.button(
                    "Edytuj",
                    key=f"{key_prefix}-edit-{index}-{position}",
                    type="secondary",
                    disabled=not editable,
                    on_click=_open_step_editor,
                    args=(key_prefix, index, position),
                )
                st.button(
                    "Usuń",
                    key=f"{key_prefix}-remove-{index}-{position}",
                    type="secondary",
                    on_click=_remove_step,
                    args=(key_prefix, index, position),
                )
        st.button(
            "Dodaj krok",
            key=f"{key_prefix}-add-step-{index}",
            type="secondary",
            disabled=not editable,
            on_click=_open_step_editor,
            args=(key_prefix, index, None),
        )


def _close_step_editor() -> None:
    """Zamknięcie edytora kroku: zatwierdzenie, „Anuluj” albo kliknięcie poza oknem (``on_dismiss``)."""
    st.session_state.pop(ATTACK_EDITOR_KEY, None)


@st.dialog("Krok ataku", width="large", on_dismiss=_close_step_editor)
def _step_editor(target: StepEditorTarget, preview: PreviewSource) -> None:
    """Edytor kroku ataku (``gui.md`` §6): wybór ataku, kontrolki parametrów i podgląd kroku w RAM.

    Obrazem źródłowym kroku jest plik ``preview`` po krokach poprzedzających edytowany krok
    (``attack_mgr.cascade_steps``). Kontrolki leżą poza ``st.form`` (wyjątek ``gui.md`` §3):
    zmieniają wyłącznie podgląd, a edytor nie wywołuje silnika i nie zapisuje plików.
    """
    cascade = _attack_list(target.prefix)[target.cascade] if target.cascade is not None else []
    position = len(cascade) if target.step is None else target.step
    prior = cascade[:position]
    initial_name, initial_params = cascade[target.step] if target.step is not None else (DEFAULT_EDITOR_ATTACK, {})
    key = f"{target.prefix}-editor-{target.generation}"
    st.caption(f"{_editor_title(target, position)} · podgląd liczony w RAM (attack_mgr.apply_attack), bez zapisu do sesji.")
    names = attack_mgr.attack_names()
    name = st.selectbox("Atak", names, index=names.index(initial_name), key=f"{key}-attack")
    values = attack_mgr.resolve_params(name, initial_params if name == initial_name else None)
    source_role = step_role(position, prior[-1][0]) if prior else preview.role
    result_role = step_role(position + 1, name)
    prior_json = storage_mgr.canonical_json(prior)

    valid = False
    with input_errors():
        mtime_ns = preview.path.stat().st_mtime_ns
        source = _cascade_chain(str(preview.path), mtime_ns, prior_json)[-1]
        params = _step_param_controls(name, values, f"{key}-{name}", source, PreviewSource(preview.path, source_role))
        attacked, difference, zmax = _step_preview(
            str(preview.path), mtime_ns, prior_json, name, storage_mgr.canonical_json(params)
        )
        help_text = f"Podgląd w RAM: {display_path(preview.path)}"
        image_row(
            [
                ImageCell(TILE_INPUT, source_role, source, help_text),
                ImageCell(TILE_RESULT, result_role, attacked, help_text),
                ImageCell(TILE_NEUTRAL, f"Mapa różnic: {source_role} → {result_role}", difference, help_text, zmax),
            ],
            key=f"{key}-preview",
        )
        valid = True
    with st.container(horizontal=True):
        confirm = st.button("Zatwierdź krok", key=f"{key}-confirm", type="primary", disabled=not valid)
        cancel = st.button("Anuluj", key=f"{key}-cancel", type="secondary")
    if confirm and valid:
        with input_errors():
            _store_step(target, (name, attack_mgr.resolve_params(name, params)))
            _close_step_editor()
            st.rerun()
    if cancel:
        _close_step_editor()
        st.rerun()


def _editor_title(target: StepEditorTarget, position: int) -> str:
    if target.cascade is None:
        return "Nowy atak"
    action = "edycja kroku" if target.step is not None else "nowy krok"
    return f"Pozycja {target.cascade + 1} listy, {action} {position + 1}"


def _step_param_controls(
    name: str, values: Mapping[str, Any], key: str, source: np.ndarray, source_info: PreviewSource
) -> dict[str, Any]:
    if name == CROP_ATTACK:
        return _cropping_controls(values, key, source, source_info)
    return {param: attack_param_control(name, param, value, f"{key}-{param}") for param, value in values.items()}


def _cropping_controls(
    values: Mapping[str, Any], key: str, source: np.ndarray, source_info: PreviewSource
) -> dict[str, Any]:
    """Parametry ``cropping``: fragment zaznaczony myszą (``region_selector``) albo wariant ``fraction``.

    Zaznaczenie przelicza ``attack_mgr.region_from_box`` na siatce 512x512; „Bez obszaru” daje
    ``width = height = 0``, czyli wariant ``fraction`` z ``01_PROJECT_ASSUMPTIONS.md`` §4.3.
    """
    current = tuple(int(values[field]) for field in REGION_FIELDS)
    has_region = current != EMPTY_REGION
    mode = st.segmented_control(
        "Obszar",
        CROP_MODES,
        default=CROP_MODE_REGION if has_region else CROP_MODE_FRACTION,
        required=True,
        help=CROP_MODE_HELP,
        key=f"{key}-mode",
    )
    oracle_resync = attack_param_control(CROP_ATTACK, CROP_RESYNC_PARAM, bool(values[CROP_RESYNC_PARAM]), f"{key}-{CROP_RESYNC_PARAM}")
    if mode == CROP_MODE_FRACTION:
        fraction = attack_param_control(CROP_ATTACK, CROP_FRACTION_PARAM, values[CROP_FRACTION_PARAM], f"{key}-fraction")
        region = EMPTY_REGION
    else:
        fraction = values[CROP_FRACTION_PARAM]
        region = region_selector(
            image_mgr.thumbnail(source, REGION_PREVIEW_MAX_SIDE),
            source.shape[:2],
            f"{key}-region",
            source_info.role,
            source_info.path,
            initial=current if has_region else FULL_REGION,
            reset_values=FULL_REGION,
            reset_label="Cały obraz",
            field_texts={field: attack_param_texts(CROP_ATTACK, field) for field in REGION_FIELDS},
        )
    return {
        **dict(zip(REGION_FIELDS, region, strict=True)),
        CROP_RESYNC_PARAM: oracle_resync,
        CROP_FRACTION_PARAM: fraction,
    }


def _attack_list(key_prefix: str) -> list[AttackCascade]:
    return st.session_state.setdefault(f"{key_prefix}-{ATTACK_LIST_SUFFIX}", [])


def _open_step_editor(key_prefix: str, cascade: int | None, step: int | None) -> None:
    generation = st.session_state.get(ATTACK_EDITOR_GENERATION_KEY, 0) + 1
    st.session_state[ATTACK_EDITOR_GENERATION_KEY] = generation
    st.session_state[ATTACK_EDITOR_KEY] = StepEditorTarget(key_prefix, cascade, step, generation)


def _store_step(target: StepEditorTarget, step: tuple[str, dict[str, Any]]) -> None:
    cascades = [list(cascade) for cascade in _attack_list(target.prefix)]
    if target.cascade is None:
        cascades.append([step])
    elif target.step is None:
        cascades[target.cascade].append(step)
    else:
        cascades[target.cascade][target.step] = step
    st.session_state[f"{target.prefix}-{ATTACK_LIST_SUFFIX}"] = cascades


def _remove_step(key_prefix: str, cascade: int, step: int) -> None:
    cascades = [list(entry) for entry in _attack_list(key_prefix)]
    del cascades[cascade][step]
    st.session_state[f"{key_prefix}-{ATTACK_LIST_SUFFIX}"] = [entry for entry in cascades if entry]


def _range_defaults(target: RangeTarget) -> tuple[int | float, int | float, int | float]:
    """Domyślny zakres: cała dziedzina parametru w ``RANGE_DEFAULT_INTERVALS`` krokach (``kernel`` – krok parzysty)."""
    if not target.is_int:
        decimals = attack_float_decimals(target.low, target.high)
        step = max(round((target.high - target.low) / RANGE_DEFAULT_INTERVALS, decimals), 10.0**-decimals)
        return float(target.low), float(target.high), step
    low, high = int(target.low), int(target.high)
    step = max(1, (high - low) // RANGE_DEFAULT_INTERVALS)
    if target.param in attack_mgr.ODD_PARAMS:
        step = max(KERNEL_STEP, step // KERNEL_STEP * KERNEL_STEP)
    return low, high, step


@st.cache_data(show_spinner=False, max_entries=ATTACK_PREVIEW_CACHE_ENTRIES)
def _cascade_chain(path: str, mtime_ns: int, cascade_json: str) -> list[np.ndarray]:
    image = image_mgr.load_image(path)
    cascade = [(name, params) for name, params in json.loads(cascade_json)]
    return [image, *attack_mgr.cascade_steps(image, cascade)] if cascade else [image]


@st.cache_data(show_spinner=False, max_entries=ATTACK_PREVIEW_CACHE_ENTRIES)
def _step_preview(
    path: str, mtime_ns: int, prior_json: str, name: str, params_json: str
) -> tuple[np.ndarray, np.ndarray, int]:
    """Obraz po kroku (``attack_mgr.apply_attack``) i mapa ``metrics.difference_map`` pary w barwach skali."""
    source = _cascade_chain(path, mtime_ns, prior_json)[-1]
    attacked = attack_mgr.apply_attack(source, name, json.loads(params_json))
    difference = metrics.difference_map(source, attacked)
    zmax = max(int(difference.max()), 1)
    return attacked, _colorize_difference(difference, zmax), zmax


def _optional(value: Any, cast: type) -> Any:
    return None if value is None else cast(value)


def _is_float_slider(spec: Mapping[str, Any]) -> bool:
    return spec["type"] == "float" and spec.get("min") is not None and spec.get("max") is not None


def _param_value(spec: Mapping[str, Any], value: Any) -> Any:
    """Wartość kontrolki tak, jak trafia do ``params``.

    Suwak ``float`` jest zaokrąglany do swojego kroku, aby w ``params`` nie trafiał błąd
    reprezentacji binarnej (np. 0.30000000000000004).
    """
    return round(float(value), FLOAT_DECIMALS) if _is_float_slider(spec) else value


def _state_params(info: engine.PluginInfo, key_prefix: str) -> dict[str, Any]:
    """Komplet ``params`` z wartości kontrolek w ``st.session_state`` (odpowiednik ``plugin_params_controls``)."""
    return {
        name: _param_value(spec, st.session_state.get(f"{key_prefix}-{name}", spec["default"]))
        if name in info.tunable_params
        else spec["default"]
        for name, spec in info.config["params"].items()
    }


def _duplicate_groups(requests: Sequence[PluginRequest]) -> list[list[int]]:
    """Numery (od 1) wpisów o tej samej wtyczce i identycznych ``params``; grupy co najmniej dwóch wpisów."""
    groups: dict[str, list[int]] = {}
    for number, request in enumerate(requests, start=1):
        groups.setdefault(storage_mgr.canonical_json(list(request)), []).append(number)
    return [numbers for numbers in groups.values() if len(numbers) > 1]


def _queue_key(key_prefix: str) -> str:
    return f"{key_prefix}-queue"


def _queue_next_id_key(key_prefix: str) -> str:
    return f"{key_prefix}-queue-next-id"


def _entry_key_prefix(key_prefix: str, entry: QueueEntry) -> str:
    return f"{key_prefix}-{entry.entry_id}"


def _add_queue_entry(key_prefix: str) -> None:
    plugin = st.session_state.get(f"{key_prefix}-queue-choice")
    if plugin is None:
        return
    entry_id = st.session_state.get(_queue_next_id_key(key_prefix), 1)
    st.session_state[_queue_key(key_prefix)] = [*queue_entries(key_prefix), QueueEntry(entry_id, plugin)]
    st.session_state[_queue_next_id_key(key_prefix)] = entry_id + 1


def _remove_queue_entry(key_prefix: str, entry_id: int) -> None:
    st.session_state[_queue_key(key_prefix)] = [
        entry for entry in queue_entries(key_prefix) if entry.entry_id != entry_id
    ]


@st.cache_resource(show_spinner=False)
def _plugin_registry() -> dict[str, engine.PluginInfo]:
    """Rejestr wtyczek do nazw i opisów w widokach; serwer nie przeładowuje modułów (``fileWatcherType = none``)."""
    return engine.discover_plugins()


def refresh_plugin_registry() -> None:
    """Czyści pamięć rejestru wtyczek po wczytaniu lub usunięciu wtyczki użytkownika (``engine.install_plugin``)."""
    _plugin_registry.clear()


def _plugin_schema(key: str) -> Mapping[str, Mapping[str, Any]]:
    """``PLUGIN_CONFIG["params"]`` wtyczki z rejestru; wtyczka spoza rejestru – pusty schemat."""
    info = _plugin_registry().get(key)
    return info.config["params"] if info is not None else {}


def _surname(author: str) -> str:
    """Nazwisko z zapisu „Inicjały Nazwisko” (``plugin.md`` §1.3): słowa po ostatnim inicjale zakończonym kropką."""
    words = author.split()
    initials = [index for index, word in enumerate(words) if word.endswith(".")]
    start = initials[-1] + 1 if initials and initials[-1] + 1 < len(words) else 0
    return " ".join(words[start:])


def _cli_params(params: Mapping[str, Any]) -> str:
    """Parametry kroku w składni CLI ``nazwa=wartość,nazwa=wartość`` (``02_ARCHITECTURE.md`` §2)."""
    return engine.ATTACK_PARAM_SEPARATOR.join(
        f"{name}{engine.ATTACK_VALUE_SEPARATOR}{value}" for name, value in params.items()
    )


def _stage_file(stage: str, stem: str) -> Path:
    return storage_mgr.stage_dir(stage) / f"{stem}{storage_mgr.IMAGE_SUFFIX}"


def _is_image_name(name: str) -> bool:
    return Path(name).suffix.lower() in engine.IMAGE_EXTENSIONS
