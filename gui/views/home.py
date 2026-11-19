"""Zakładka Home: idea i założenia protokołu, kafelki wtyczek znakowania i kafelki metryk.

Odpowiednik CLI: ``plugins`` (``02_ARCHITECTURE.md`` §4). Układ: ``agents/prompts/gui.md`` §7.1
(wzorowany na ``OverviewView.tsx``). Wszystkie wartości pochodzą ze stałych ``core`` i z
``engine.discover_plugins()``; stan sesji pokazuje wyłącznie zakładka Session.
"""

from dataclasses import dataclass

import streamlit as st

from core import attack_mgr, engine, image_mgr, metrics, payload_mgr
from gui import views as ui

ANALYSIS_PAGE: str = "views/analysis.py"
EMBEDDING_PAGE: str = "views/embedding.py"
PLANNER_QUERY: dict[str, str] = {"plan": "1"}
PLUGIN_GRID_COLUMNS: int = 3
PROFILE_PREFIX: str = "Profile_"


@dataclass(frozen=True)
class Assumption:
    """Pozycja paska założeń: etykieta, wartość (czcionka o stałej szerokości) i jednolinijkowy opis."""

    label: str
    value: str
    description: str


@dataclass(frozen=True)
class MetricCard:
    """Kafelek metryki: nazwa z jednostką, wzór LaTeX (``03_TOOLS_AND_ENV.md`` §3.1), zakres wartości i progi."""

    key: str
    title: str
    latex: str
    value_range: str
    thresholds: tuple[str, ...]


METRIC_CARDS: tuple[MetricCard, ...] = (
    MetricCard(
        "psnr",
        "PSNR [dB]",
        r"\mathrm{PSNR} = 10 \log_{10} \frac{255^2}{\mathrm{MSE}(I, I_w)}",
        "[0, ∞) – ∞ dla identycznych obrazów",
        (f"≥ {metrics.PSNR_MIN_DB}",),
    ),
    MetricCard(
        "ssim",
        "SSIM",
        r"\mathrm{SSIM}_{\mathrm{RGB}} =\frac{1}{3} \sum_{c \in \{R, G, B\}} \mathrm{SSIM}(I_c, I_{w,c})",
        "[−1, 1] – 1 dla identycznych obrazów",
        (f"≥ {metrics.SSIM_MIN}",),
    ),
    MetricCard(
        "ber",
        "BER",
        r"\mathrm{BER} = \frac{1}{K} \sum_{i=1}^{K} \left[ w_i \neq w'_i \right]",
        "[0, 1] – 0 dla bezbłędnej ekstrakcji",
        (f"≤ {metrics.BER_MAX_ATTACKED} po ataku", f"≤ {metrics.BER_MAX_UNATTACKED} bez ataku"),
    ),
    MetricCard(
        "ncc",
        "NCC",
        r"\mathrm{NCC} = \frac{\sum_i w_i \, w'_i}{\sqrt{\sum_i w_i^2 \cdot \sum_i {w'_i}^2}}",
        "[0, 1] – bity {0, 1}; 0 przy zerowym mianowniku",
        (f"≥ {metrics.NCC_MIN}",),
    ),
)


def render() -> None:
    """Nagłówek, opis z przyciskami nawigacji i założeniami, wtyczki znakowania, metryki."""
    ui.page_header(
        "WATERapp",
        "Stanowisko do powtarzalnego porównywania algorytmów cyfrowego znakowania wodnego obrazów.",
    )
    plugins = engine.discover_plugins()
    _render_overview(len(plugins))
    _render_plugins(plugins)
    _render_metrics()


def _render_overview(plugin_count: int) -> None:
    with ui.tile(ui.TILE_NEUTRAL, "home-overview"):
        st.markdown(
            "Każdy algorytm przechodzi ten sam protokół: :blue[osadzenie] znaku w obrazie nośnym, "
            ":blue[atak] z zamkniętej listy zniekształceń, :blue[ekstrakcja] i :blue[ocena] metrykami "
            "niewidoczności i odporności. Wyniki trafiają do `results.csv` sesji, więc porównanie jest "
            "powtarzalne i niezależne od interfejsu (GUI albo CLI)."
        )
        _render_navigation()
        for column, assumption in zip(st.columns(5), _assumptions(plugin_count)):
            with column:
                st.caption(assumption.label)
                st.markdown(f"`{assumption.value}`")
                st.caption(assumption.description)


def _render_navigation() -> None:
    with st.container(horizontal=True):
        if st.button("Zaplanuj badanie", type="secondary"):
            st.switch_page(ANALYSIS_PAGE, query_params=PLANNER_QUERY)
        if st.button("Znakowanie", type="secondary"):
            st.switch_page(EMBEDDING_PAGE)


def _assumptions(plugin_count: int) -> list[Assumption]:
    side = image_mgr.COVER_SIZE
    profiles = [
        Assumption(f"Profil {name}", f"{profile.n_bits} bitów", f"logo {profile.side}x{profile.side} px")
        for name, profile in payload_mgr.PROFILES.items()
    ]
    return [
        Assumption("Rozdzielczość", f"{side}x{side}", "pomost RGB ↔ YCbCr, kanał Y"),
        *profiles,
        Assumption("Ataki", str(len(attack_mgr.attack_names())), "zamknięta lista, także kaskady"),
        Assumption("Wtyczki", str(plugin_count), "wykryte w plugins/"),
    ]


def _render_plugins(plugins: dict[str, engine.PluginInfo]) -> None:
    st.subheader("Wtyczki znakowania")
    if not plugins:
        st.info("Nie wykryto żadnej wtyczki; szczegóły w workspace/logs/app_errors.jsonl.")
        return
    infos = list(plugins.values())
    for start in range(0, len(infos), PLUGIN_GRID_COLUMNS):
        row = infos[start : start + PLUGIN_GRID_COLUMNS]
        for column, info in zip(st.columns(PLUGIN_GRID_COLUMNS), row):
            with column, ui.tile(ui.TILE_NEUTRAL, f"plugin-{info.key}", fill_row=True):
                _plugin_card(info)


def _plugin_card(info: engine.PluginInfo) -> None:
    config = info.config
    with st.container(horizontal=True):
        st.badge(info.key, color="blue")
        st.badge(str(config["domain"]), color="gray")
    st.markdown(f"**{config['name']}**")
    st.markdown(info.description)
    st.markdown(f"`{config['author_reference']}`")
    profiles = ", ".join(str(profile).removeprefix(PROFILE_PREFIX) for profile in config["supported_profiles"])
    st.caption(
        f"Pojemność `{info.max_capacity_bits}` bit · ślepa `{ui.yes_no(info.is_blind)}` · profile `{profiles}`"
    )


def _render_metrics() -> None:
    st.subheader("Metryki")
    for column, card in zip(st.columns(len(METRIC_CARDS)), METRIC_CARDS):
        with column, ui.tile(ui.TILE_NEUTRAL, f"metric-{card.key}", fill_row=True):
            st.markdown(f"**{card.title}**")
            st.latex(card.latex)
            st.caption(f"Zakres: {card.value_range}")
            st.markdown("Próg: " + ", ".join(f"`{threshold}`" for threshold in card.thresholds))


render()
