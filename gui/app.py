"""Punkt wejścia GUI WATERapp: konfiguracja strony, arkusz ról kafelków, nawigacja 7 zakładek i pasek sesji.

Uruchomienie z korzenia repozytorium: ``python -m streamlit run gui/app.py``. Każda zakładka
ma odpowiednik w komendach CLI. Znacznik sesji pokazuje wyłącznie zawartość plików sesji;
szczegółowy opis protokołu, progów i komend jest wyłącznie w oknie „Pomoc”. Przed każdym
widokiem utrwalana jest konfiguracja wspólna zakładek (``ui.persist_configuration``).

Na czas długiej operacji silnika (``ui.begin_operation`` → ``ui.blocking_operation``) nawigacja
i okna „Styl” i „Pomoc” są ukryte: kliknięcie zakładki byłoby nowym przebiegiem, który przerywa
operację po bieżącej kombinacji. Przerwanie rozpoznaje ``ui.settle_interrupted_operation`` na
starcie następnego przebiegu.
"""

import functools
from dataclasses import dataclass
from pathlib import Path

import streamlit as st

from core import image_mgr, metrics, payload_mgr, storage_mgr
from gui import views as ui

THEME_STYLESHEET: Path = Path(__file__).parent / "theme.css"
CLI_PREFIX: str = ui.CLI_PREFIX
STAGE_ARROW: str = " → "
STATUS_SEPARATOR: str = " · "
NO_SESSION: str = "Brak aktywnej sesji"
DAMAGED_SESSION: str = f"Sesja: uszkodzony {storage_mgr.MANIFEST_NAME}"
HEADER_TOOLS_KEY: str = "header-tools"

ATTACK_SYNTAX: tuple[str, ...] = (
    "--attack jpeg:quality=50",
    "--attack jpeg:quality=50+gaussian_noise:sigma=5",
    "--attack rotation:angle=10,oracle_resync=true",
    "--attack cropping:x=100,y=60,width=200,height=120",
    "--attack jpeg:quality=30..90..20",
)
PLUGIN_SYNTAX: tuple[str, ...] = (
    "--plugin dct",
    "--plugin dct:quant_scale=1.0,seed=7",
    "--plugin dct:quant_scale=0.5..1.5..0.25",
)


@dataclass(frozen=True)
class Tab:
    """Zakładka GUI: plik widoku, tytuł, komendy CLI i składnia opcji w „Pomocy”."""

    page: str
    title: str
    cli_commands: tuple[str, ...]
    shows_attack_syntax: bool = False
    shows_plugin_syntax: bool = False


TABS: tuple[Tab, ...] = (
    Tab(
        "views/home.py",
        "Menu",
        (
            "plugins",
            "import <plik>_plugin.py... --plugin",
            "plugins --remove <klucz>",
        ),
    ),
    Tab(
        "views/embedding.py",
        "Osadzanie",
        (
            "embed <obraz|folder> --plugin <klucz>[:param=wartość,...] --profile A --payload logo --logo <plik>",
            "embed <obraz|folder> --plugin <klucz> --plugin <klucz> --profile B --payload random --seed 42",
            'embed <obraz|folder> --plugin <klucz> --profile A --payload signature --text "<tekst>" --signature-bits 64',
            "import <plik>... [--logo]",
            "import <plik> --region x,y,width,height",
            "import <folder>",
            "logo <plik> [--profile A|B] [--threshold 0..254] [--invert]",
        ),
        shows_plugin_syntax=True,
    ),
    Tab(
        "views/attack.py",
        "Atak",
        (
            "attack --attack jpeg:quality=50 --attack gaussian_noise:sigma=5+median:kernel=3",
            "attack --file <plik> --attack <atak>[:param=wartość,...] --output <folder>",
        ),
        shows_attack_syntax=True,
    ),
    Tab(
        "views/extraction.py",
        "Ekstrakcja",
        (
            "extract",
            "extract --file <plik> --plugin <klucz>[:param=wartość,...] --profile A [--cover <nośnik>] "
            "[--logo <plik>] --output <folder>",
            "extract --file <plik> --plugin <klucz>[:param=wartość,...] --profile A [--cover <nośnik>] "
            '--text "<tekst>" [--signature-bits 64] --output <folder>',
            "report --pdf <plik.pdf>",
        ),
    ),
    Tab(
        "views/lab.py",
        "Lab",
        (
            "run <obraz> --plugin <klucz>[:param=wartość,...] --attack <atak>[:param=wartość,...][+<atak>...] "
            "--profile A --payload logo --logo <plik>",
            "import <folder>",
            "benchmark <folder> --plugin <klucz>[:param=wartość,...] --attack <atak>[:param=wartość,...][+<atak>...] "
            "--profile A --payload random --seed 42 [--fpr]",
            "fpr <folder> --plugin <klucz>[:param=wartość,...] --profile A --payload random --seed 42",
            'benchmark <folder> --plugin <klucz> --attack <atak> --profile A --payload signature --text "<tekst>" '
            "--signature-bits 64 [--fpr]",
            'fpr <folder> --plugin <klucz> --profile A --payload signature --text "<tekst>" --signature-bits 64',
            "preset list",
            "preset run <nazwa>",
        ),
        shows_attack_syntax=True,
        shows_plugin_syntax=True,
    ),
    Tab(
        "views/analysis.py",
        "Analiza",
        (
            "report [--session <previous|nazwa>]",
            "report [--session <previous|nazwa>] --pdf <plik.pdf>",
            "report --session <sesja 1> --compare <sesja 2>",
        ),
    ),
    Tab(
        "views/session.py",
        "Sesja",
        (
            "session status",
            "session save <nazwa> [--overwrite]",
            "session restore <previous|nazwa>",
            "session export <current|previous|nazwa> --output <folder> [--zip]",
            "session delete <nazwa>",
            "session clear",
            "session list",
            "preset save <nazwa> --plan <single|compare|attack_sweep|plugin_sweep|fpr> --source <obraz|folder> "
            "--plugin <klucz>[:param=wartość,...] [--attack <atak>[:param=wartość,...]] [--overwrite]",
            "preset delete <nazwa>",
        ),
    ),
)
SESSION_TAB_TITLE: str = "Sesja"


def session_marker() -> str:
    """Krótki znacznik bieżącej sesji z ``storage_mgr.current_status()``."""
    status = storage_mgr.current_status()
    if status["error"] is not None:
        return DAMAGED_SESSION
    manifest = status["manifest"]
    if manifest is None:
        return NO_SESSION
    stages = STAGE_ARROW.join(manifest.get("stages_done", [])) or "brak etapów"
    return "Sesja: " + STATUS_SEPARATOR.join(
        (
            str(manifest["mode"]),
            f"profil {manifest['profile']}",
            str(manifest["payload"]["mode"]),
            f"{len(manifest['images'])} obr.",
            stages,
        )
    )


def render_help(tab: Tab) -> None:
    """Treść okna „Pomoc”: protokół, profile, progi ze stałych ``core.metrics`` i komendy CLI otwartej zakładki."""
    side = image_mgr.COVER_SIZE
    st.markdown("**Protokół badawczy**")
    st.markdown(
        f"- Nośnik: obraz RGB `{side}x{side}` px; większy jest kadrowany do środka, mniejszy powiększany "
        "(krótszy bok do 512) i kadrowany.\n"
        "- Wtyczki `Grayscale` otrzymują kanał `Y` (pomost `RGB ↔ YCbCr`), a obraz ze znakiem jest "
        "kwantyzowany do `uint8`.\n"
        f"- Ataki: {ui.attack_count_label()} z zamkniętej listy, także kaskady; lista startowa to ataki klasyczne, "
        "ataki DL dodaje „Dodaj atak”; atak `none` oceniany zawsze."
    )
    st.markdown("**Profile ładunku i kalibracja**")
    st.markdown(
        "\n".join(
            f"- **Profil {name}**: `{profile.n_bits}` bitów, logo `{profile.side}x{profile.side}` px"
            for name, profile in payload_mgr.PROFILES.items()
        )
        + "\n- Kalibracja siły: domyślne `params` wtyczek dają PSNR `40 ± 1 dB` dla profilu A; wyjątki to LSB "
        + "(stała siła, ok. 58 dB) i COCOA (znak widoczny, ok. 31 dB)."
        + f"\n- {ui.SIGNATURE_MODE_LABEL}: pierwsze `L` ∈ "
        + f"`{{{', '.join(map(str, payload_mgr.SIGNATURE_LENGTHS))}}}` bitów SHA3-256 tekstu (białe znaki na brzegach "
        + "obcinane, normalizacja NFC), powtórzone `r = N / L` razy na nośniku profilu; odczyt głosuje kopiami "
        + f"większościowo, a podpis jest potwierdzony przy `HD ≤ τ_L` (`P_fa ≤ {metrics.FPR_TARGET:.1%}`)."
    )
    st.markdown("**Progi kolumny passed**")
    st.markdown(
        f"- PSNR `≥ {metrics.PSNR_MIN_DB}` dB, SSIM `≥ {metrics.SSIM_MIN}`, NCC `≥ {metrics.NCC_MIN}`\n"
        f"- BER `≤ {metrics.BER_MAX_ATTACKED}` po ataku, BER `≤ {metrics.BER_MAX_UNATTACKED}` bez ataku "
        f"(`{metrics.NO_ATTACK}`)\n"
        "- `passed = tak`, gdy spełnione są wszystkie progi naraz.\n"
        f"- Spójność bazowa: wiersz z atakiem może mieć `passed = tak` wyłącznie wtedy, gdy wiersz bazowy "
        f"`{metrics.NO_ATTACK}` tej samej kombinacji obraz × wtyczka × `params` ma `passed = tak`; "
        "wtyczkę niezaliczoną bez ataku porównuje się metrykami ciągłymi (BER, NCC)."
    )
    st.markdown(f"**Komendy CLI zakładki {tab.title}**")
    st.code("\n".join(f"{CLI_PREFIX} {command}" for command in tab.cli_commands), language="bash")
    if tab.shows_plugin_syntax:
        st.markdown("**Składnia wtyczki i zakresu parametru** (`start..stop..step`, wartości włącznie)")
        st.code("\n".join(PLUGIN_SYNTAX), language="bash")
    if tab.shows_attack_syntax:
        st.markdown("**Składnia ataku, kaskady (`+`) i zakresu** (jeden zakres na kaskadę)")
        st.code("\n".join(ATTACK_SYNTAX), language="bash")


@functools.cache
def _load_stylesheet(_mtime_ns: int) -> str:
    return THEME_STYLESHEET.read_text(encoding="utf-8")


def main() -> None:
    """Arkusz ról kafelków, wielkość czcionki i obrazów, nawigacja z oknami „Styl” i „Pomoc” przy prawej krawędzi, znacznik sesji.

    Znacznik sesji i komunikaty o uszkodzonych plikach bieżącej sesji są wypełniane po wykonaniu widoku, więc
    pokazują stan po jego akcjach. Operacja silnika zgłoszona albo w toku ukrywa nawigację i okna; wynik
    operacji innej zakładki stoi nad treścią strony.
    """
    st.set_page_config(page_title="WATERapp", layout="wide", initial_sidebar_state="collapsed")
    st.html(f"<style>{_load_stylesheet(THEME_STYLESHEET.stat().st_mtime_ns)}\n{ui.style_settings_css()}</style>")
    ui.settle_interrupted_operation()
    operation = ui.active_operation()
    pages = {tab.title: st.Page(tab.page, title=tab.title, default=index == 0) for index, tab in enumerate(TABS)}
    current_page = st.navigation(list(pages.values()), position="top" if operation is None else "hidden")
    current_tab = next(tab for tab in TABS if tab.title == current_page.title)

    # Streamlit 1.67 zachowuje do końca przebiegu dzieci kontenera z tej samej ścieżki: stan operacji na miejscu
    # okien pokazywałby nieaktualne okno „Pomoc” przez całą operację, więc każde ma własne miejsce (st.empty).
    if operation is None:
        # Streamlit nie przyjmuje widżetów do górnej nawigacji: klucz pozwala theme.css przypiąć kontener do nagłówka.
        with st.container(key=HEADER_TOOLS_KEY, horizontal=True, horizontal_alignment="right", width="content"):
            with st.popover("Styl", icon=":material/palette:"):
                ui.render_style_settings()
            with st.popover("Pomoc", icon=":material/help:"):
                render_help(current_tab)
        st.empty()
    else:
        st.empty()
        ui.operation_notice(operation, current_tab.title)

    marker_slot = st.container()
    ui.foreign_operation_outcome(current_tab.title)
    ui.persist_configuration(current_tab.title)
    current_page.run()
    ui.close_operation_run()
    with marker_slot:
        st.page_link(pages[SESSION_TAB_TITLE], label=session_marker())
        ui.session_damage_notices(storage_mgr.current_dir())


main()
