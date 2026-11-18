"""Punkt wejścia GUI WATERapp: konfiguracja strony, górny pasek nawigacji i pasek stanu sesji.

Uruchomienie z korzenia repozytorium: ``python -m streamlit run gui/app.py``. Układ według
``agents/prompts/gui.md`` §5, zakładki i odpowiadające im komendy CLI według
``02_ARCHITECTURE.md`` §4. Pasek stanu pokazuje wyłącznie zawartość plików sesji.
"""

from dataclasses import dataclass

import streamlit as st

from core import image_mgr, metrics, payload_mgr, storage_mgr
from gui import views as ui

CLI_PREFIX: str = "python -m cli.cli_app"
STAGE_ARROW: str = " → "
STATUS_SEPARATOR: str = " · "
NO_SESSION: str = "Brak aktywnej sesji"


@dataclass(frozen=True)
class Tab:
    """Zakładka GUI: plik widoku, tytuł, ikona Material Symbols i równoważne komendy CLI."""

    page: str
    title: str
    icon: str
    cli_commands: tuple[str, ...]


TABS: tuple[Tab, ...] = (
    Tab(
        "views/home.py",
        "Home",
        ":material/home:",
        ("session status", "session save <nazwa> [--overwrite]", "session clear", "session list", "plugins"),
    ),
    Tab(
        "views/embedding.py",
        "Embedding",
        ":material/layers:",
        (
            "embed <obraz|folder> --plugin <klucz>[:param=wartość,...] --profile A --payload logo --logo <plik>",
            "embed <obraz|folder> --plugin <klucz>[:param=wartość,...] --profile A --payload random --seed 42",
        ),
    ),
    Tab(
        "views/attacks.py",
        "Attacks",
        ":material/bolt:",
        (
            "attack --attack jpeg:quality=50 --attack gaussian_noise:sigma=5+median:kernel=3",
            "attack --attack <atak>[:param=wartość,...] --file <plik>",
        ),
    ),
    Tab(
        "views/extraction.py",
        "Extraction",
        ":material/manage_search:",
        (
            "extract",
            "extract --file <plik> --plugin <klucz>[:param=wartość,...] --profile A --logo <plik> [--cover <nośnik>]",
        ),
    ),
    Tab(
        "views/lab.py",
        "Lab",
        ":material/science:",
        (
            "run <obraz> --plugin <klucz>[:param=wartość,...] --attack <atak>[:param=wartość,...][+<atak>...] "
            "--profile A --payload logo --logo <plik>",
        ),
    ),
    Tab(
        "views/dashboard.py",
        "Dashboard",
        ":material/monitoring:",
        (
            "benchmark <folder> --plugin <klucz>[:param=wartość,...] --attack <atak>[:param=wartość,...][+<atak>...] "
            "--profile A --payload random --seed 42",
            "report [--session <nazwa>]",
        ),
    ),
)


def session_status_line() -> str:
    """Jedna linia stanu bieżącej sesji z ``storage_mgr.current_status()``."""
    manifest = storage_mgr.current_status()["manifest"]
    if manifest is None:
        return NO_SESSION
    stages = STAGE_ARROW.join(manifest.get("stages_done", [])) or "brak"
    return STATUS_SEPARATOR.join(
        (
            f"Tryb: {manifest['mode']}",
            f"Profil: {manifest['profile']}",
            f"Ładunek: {ui.format_payload(manifest['payload'])}",
            f"Obrazy: {len(manifest['images'])}",
            f"Etapy: {stages}",
        )
    )


def render_help(tab: Tab) -> None:
    """Treść okna pomocy: protokół, profile, progi ze stałych ``core.metrics`` i komenda CLI zakładki."""
    side = image_mgr.COVER_SIZE
    st.markdown("**Protokół badawczy**")
    st.markdown(
        f"- Nośnik: obraz RGB {side}x{side} px.\n"
        "- Wtyczki Grayscale otrzymują kanał Y (pomost RGB <-> YCbCr), a obraz ze znakiem jest "
        "kwantyzowany do uint8.\n"
        "- Kalibracja siły: domyślne params wtyczek dają PSNR 40 ± 1 dB dla profilu A."
    )
    st.markdown("**Profile ładunku**")
    st.markdown("\n".join(f"- {ui.profile_label(name)}" for name in payload_mgr.PROFILES))
    st.markdown("**Progi kolumny passed**")
    st.markdown(
        f"- PSNR ≥ {metrics.PSNR_MIN_DB} dB, SSIM ≥ {metrics.SSIM_MIN}, NCC ≥ {metrics.NCC_MIN}\n"
        f"- BER ≤ {metrics.BER_MAX_ATTACKED} po ataku, BER ≤ {metrics.BER_MAX_UNATTACKED} bez ataku "
        f"({metrics.NO_ATTACK})"
    )
    st.markdown(f"**Równoważne komendy CLI (zakładka {tab.title})**")
    st.code("\n".join(f"{CLI_PREFIX} {command}" for command in tab.cli_commands), language="bash")
    st.markdown("**Motyw**")
    st.markdown("Przełączanie motywu Light / Dark: menu w prawym górnym rogu → Settings → Theme.")


def main() -> None:
    """Nawigacja zakładek i pasek stanu uzupełniany po wykonaniu widoku (stan po akcji)."""
    st.set_page_config(page_title="WATERapp", layout="wide", initial_sidebar_state="collapsed")
    pages = [st.Page(tab.page, title=tab.title, icon=tab.icon, default=index == 0) for index, tab in enumerate(TABS)]
    current_page = st.navigation(pages, position="top")
    current_tab = next(tab for tab in TABS if tab.title == current_page.title)

    status_column, help_column = st.columns([5, 1], vertical_alignment="center")
    status_line = status_column.empty()
    with help_column.popover("Pomoc", icon=":material/help:"):
        render_help(current_tab)

    current_page.run()
    status_line.caption(session_status_line())


main()
