"""Zakładka Home: stan, zapis i czyszczenie sesji roboczej, sesje zapisane i rejestr wtyczek.

Odpowiedniki CLI (``02_ARCHITECTURE.md`` §4): ``session status``, ``session save``,
``session clear``, ``session list`` i ``plugins``. Układ: ``agents/prompts/gui.md`` §7.1.
"""

from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from core import engine, storage_mgr
from gui import views as ui

FIELD_COLUMN: str = "pole"
VALUE_COLUMN: str = "wartość"
REGISTRY_CONFIG_KEYS: tuple[str, ...] = (
    "name",
    "domain",
    "supported_colorspaces",
    "supported_profiles",
    "max_capacity_bits",
    "is_blind",
    "author_reference",
)


def render() -> None:
    """Dwie kolumny: zarządzanie sesją roboczą | rejestr wtyczek."""
    ui.page_header(
        "Home – Sesja robocza i rejestr wtyczek",
        "Stan analizy w workspace/current/, zapis do workspace/saved/ i wtyczki wykryte w plugins/.",
    )
    session_column, registry_column = st.columns([1, 1])
    with session_column:
        details_card = st.container(border=True)
        _render_session_actions()
        saved_card = st.container(border=True)
    with details_card:
        _render_session_details()
    with saved_card:
        _render_saved_sessions()
    with registry_column:
        _render_plugin_registry()


def _render_session_actions() -> None:
    with st.container(border=True):
        st.subheader("Zapis i czyszczenie sesji")
        with st.form("session_save_form"):
            name = st.text_input("Nazwa sesji w workspace/saved/", help="Litery, cyfry, '_', '.', '-'.")
            overwrite = st.checkbox("Nadpisz istniejącą sesję o tej nazwie")
            save_clicked = st.form_submit_button("Zapisz sesję", type="primary", width="stretch")
        if save_clicked:
            with ui.input_errors():
                target = storage_mgr.save_session(name.strip(), overwrite=overwrite)
                st.success(f"Zapisano sesję: {ui.display_path(target)}")
        clear_clicked = st.button("Wyczyść bieżącą sesję", type="secondary", width="stretch")
        if clear_clicked:
            with ui.input_errors():
                storage_mgr.clear_current()
                st.success(f"Wyczyszczono: {ui.display_path(storage_mgr.current_dir())}")


def _render_session_details() -> None:
    st.subheader("Bieżąca sesja")
    status = storage_mgr.current_status()
    manifest = status["manifest"]
    if manifest is None:
        st.info("Brak aktywnej sesji (manifest.json). Rozpocznij potok w zakładce Embedding.")
        return
    _field_table(_manifest_fields(manifest))
    stage_counts = {stage: f"{count} plików" for stage, count in status["stages"].items()}
    stage_counts[storage_mgr.RESULTS_NAME] = f"{status['result_rows']} wierszy"
    _field_table(stage_counts, field_label="katalog")


def _manifest_fields(manifest: dict[str, Any]) -> dict[str, str]:
    images = manifest.get("images", [])
    folders = sorted({Path(image).parent.as_posix() for image in images})
    environment = manifest.get("environment", {})
    return {
        "created": str(manifest.get("created", "")),
        "mode": str(manifest.get("mode", "")),
        "profile": str(manifest.get("profile", "")),
        "payload": ui.format_payload(manifest.get("payload", {})),
        "images": f"{len(images)} ({', '.join(folders)})",
        "plugins": "; ".join(f"{plugin['path']} {ui.format_params(plugin['params'])}" for plugin in manifest.get("plugins", [])),
        "attacks": "; ".join(ui.format_cascade(cascade) for cascade in ui.manifest_cascades(manifest)) or "none",
        "stages_done": " → ".join(manifest.get("stages_done", [])),
        "environment": ", ".join(f"{name}={version}" for name, version in environment.items()),
    }


def _field_table(fields: dict[str, str], field_label: str = FIELD_COLUMN) -> None:
    table = pd.DataFrame({field_label: list(fields), VALUE_COLUMN: list(fields.values())})
    st.dataframe(table, hide_index=True)


def _render_saved_sessions() -> None:
    st.subheader("Zapisane sesje")
    names = storage_mgr.list_saved_sessions()
    if not names:
        st.caption("Brak zapisanych sesji w workspace/saved/.")
        return
    st.dataframe(pd.DataFrame({"nazwa": names}), hide_index=True)


def _render_plugin_registry() -> None:
    with st.container(border=True):
        st.subheader("Rejestr wtyczek")
        plugins = engine.discover_plugins()
        if not plugins:
            st.info("Nie wykryto żadnej wtyczki; szczegóły w workspace/logs/app_errors.jsonl.")
            return
        rows = [_registry_row(info) for info in plugins.values()]
        st.dataframe(pd.DataFrame(rows), hide_index=True)


def _registry_row(info: engine.PluginInfo) -> dict[str, Any]:
    row: dict[str, Any] = {"key": info.key}
    for config_key in REGISTRY_CONFIG_KEYS:
        value = info.config[config_key]
        if isinstance(value, list | tuple):
            value = ", ".join(value)
        elif isinstance(value, bool):
            value = ui.yes_no(value)
        row[config_key] = value
    row["params"] = ui.format_params(info.default_params())
    return row


render()
