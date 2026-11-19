"""Zakładka Session: bieżąca sesja, sloty current/previous/saved i akcje na sesjach.

Odpowiedniki CLI (``02_ARCHITECTURE.md`` §4): ``session status``, ``session save``, ``session restore``,
``session export``, ``session delete``, ``session clear``, ``session list``. Reguły slotów:
``02_ARCHITECTURE.md`` §3, układ: ``agents/prompts/gui.md`` §7.7. Każda akcja ma osobny formularz,
a pliki zmienia wyłącznie kliknięcie jego przycisku głównego.
"""

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from core import storage_mgr
from gui import views as ui

EXPORT_FOLDER_KEY: str = "session-export-folder"
EXPORT_FORMATS: tuple[str, ...] = ("Folder", "ZIP")
EMPTY_SLOT: str = "(pusty)"
STAGE_ARROW: str = " → "


def render() -> None:
    """Kafelki stanu (wypełniane po akcjach, więc pokazują stan po kliknięciu) i kafelki akcji."""
    ui.page_header(
        "Session – Sesja robocza",
        "Stan bieżącej sesji, sloty current, previous i saved oraz zapis, przywracanie, eksport i usuwanie sesji.",
    )
    current_column, slots_column = st.columns(2)
    with current_column:
        current_tile = ui.tile(ui.TILE_NEUTRAL, "session-current", fill_row=True)
    with slots_column:
        slots_tile = ui.tile(ui.TILE_NEUTRAL, "session-slots", fill_row=True)
    st.subheader("Akcje")
    _render_actions()
    slots = storage_mgr.session_slots()
    with current_tile:
        _render_current_session(slots[0])
    with slots_tile:
        _render_slots(slots)


def _render_actions() -> None:
    save_column, restore_column, export_column = st.columns(3)
    with save_column, ui.tile(ui.TILE_INPUT, "session-save", fill_row=True):
        _render_save()
    with restore_column, ui.tile(ui.TILE_INPUT, "session-restore", fill_row=True):
        _render_restore(_slots_with_session(include_current=False))
    with export_column, ui.tile(ui.TILE_INPUT, "session-export", fill_row=True):
        _render_export(_slots_with_session(include_current=True))
    delete_column, clear_column, _ = st.columns(3)
    with delete_column, ui.tile(ui.TILE_INPUT, "session-delete", fill_row=True):
        _render_delete(storage_mgr.list_saved_sessions())
    with clear_column, ui.tile(ui.TILE_INPUT, "session-clear", fill_row=True):
        _render_clear()


def _slots_with_session(include_current: bool) -> list[str]:
    return [
        slot["slot"]
        for slot in storage_mgr.session_slots()
        if slot["manifest"] is not None and (include_current or slot["slot"] != storage_mgr.CURRENT_DIR_NAME)
    ]


def _render_save() -> None:
    st.markdown("**Zapis bieżącej sesji**")
    with st.form("session-save-form", border=False):
        name = st.text_input("Nazwa sesji w workspace/saved/", help="Litery, cyfry, '_', '.', '-'.")
        overwrite = st.checkbox("Nadpisz istniejącą sesję o tej nazwie")
        submitted = st.form_submit_button("Zapisz sesję", type="primary", width="stretch")
    if submitted:
        with ui.input_errors():
            target = storage_mgr.save_session(name.strip(), overwrite=overwrite)
            st.success(f"Zapisano sesję: `{ui.display_path(target)}`")


def _render_restore(restorable: Sequence[str]) -> None:
    st.markdown("**Przywrócenie sesji do current**")
    if not restorable:
        st.caption("Brak sesji do przywrócenia: slot previous jest pusty i nie ma sesji zapisanych.")
        return
    with st.form("session-restore-form", border=False):
        slot = st.selectbox("Slot", restorable)
        st.caption("Bieżąca sesja trafi do previous/; przywrócenie previous zamienia sloty miejscami.")
        submitted = st.form_submit_button("Przywróć sesję", type="primary", width="stretch")
    if submitted:
        with ui.input_errors():
            storage_mgr.restore_session(slot)
            st.success(f"Przywrócono `{slot}` do `{ui.display_path(storage_mgr.current_dir())}`.")


def _render_export(exportable: Sequence[str]) -> None:
    st.markdown("**Eksport sesji**")
    if not exportable:
        st.caption("Brak sesji do eksportu.")
        return
    folder = ui.folder_choice_control(EXPORT_FOLDER_KEY, "Folder docelowy eksportu sesji")
    with st.form("session-export-form", border=False):
        slot = st.selectbox("Slot", exportable)
        export_format = st.radio("Postać", EXPORT_FORMATS, horizontal=True)
        st.text_input("Folder docelowy", value=str(folder) if folder else "", disabled=True)
        submitted = st.form_submit_button("Eksportuj sesję", type="primary", width="stretch")
    if submitted:
        if folder is None:
            st.error("Wskaż folder docelowy przyciskiem „Wybierz folder…”.")
            return
        with ui.input_errors():
            target = storage_mgr.export_session(slot, folder, archive=export_format == EXPORT_FORMATS[1])
            st.success(f"Wyeksportowano `{slot}` do `{target}`.")


def _render_delete(saved: Sequence[str]) -> None:
    st.markdown("**Usunięcie sesji zapisanej**")
    if not saved:
        st.caption("Brak sesji w workspace/saved/.")
        return
    with st.form("session-delete-form", border=False):
        name = st.selectbox("Sesja zapisana", saved)
        confirmed = st.checkbox("Potwierdzam trwałe usunięcie tej sesji")
        submitted = st.form_submit_button("Usuń sesję", type="primary", width="stretch")
    if submitted:
        if not confirmed:
            st.error("Zaznacz potwierdzenie usunięcia.")
            return
        with ui.input_errors():
            storage_mgr.delete_saved_session(name)
            st.success(f"Usunięto sesję zapisaną `{name}`.")


def _render_clear() -> None:
    st.markdown("**Wyczyszczenie bieżącej sesji**")
    with st.form("session-clear-form", border=False):
        st.caption("Usuwa zawartość workspace/current/ bez przeniesienia do previous/.")
        confirmed = st.checkbox("Potwierdzam wyczyszczenie bieżącej sesji")
        submitted = st.form_submit_button("Wyczyść bieżącą sesję", type="primary", width="stretch")
    if submitted:
        if not confirmed:
            st.error("Zaznacz potwierdzenie wyczyszczenia.")
            return
        with ui.input_errors():
            storage_mgr.clear_current()
            st.success(f"Wyczyszczono `{ui.display_path(storage_mgr.current_dir())}`.")


def _render_current_session(current: Mapping[str, Any]) -> None:
    st.markdown("**Bieżąca sesja**")
    manifest = current["manifest"]
    if manifest is None:
        st.info("Brak aktywnej sesji – zacznij od zakładki Embedding, Lab albo Analysis.")
        return
    with st.container(horizontal=True):
        st.badge(str(manifest.get("mode")), color="gray")
        st.badge(f"profil {manifest.get('profile')}", color="gray")
        st.badge(ui.format_payload(manifest.get("payload", {})), color="gray")
    st.markdown(f"Utworzona: `{manifest.get('created')}` · etapy: `{STAGE_ARROW.join(manifest.get('stages_done', []))}`")
    images = [Path(image).name for image in manifest.get("images", [])]
    with st.expander(f"Obrazy ({len(images)})"):
        st.markdown("\n".join(f"- `{name}`" for name in images))
    st.markdown("Wtyczki:")
    st.markdown(
        "\n".join(f"- `{Path(plugin['path']).name}` `{ui.format_params(plugin['params'])}`" for plugin in manifest.get("plugins", []))
    )
    cascades = ui.manifest_cascades(manifest)
    st.markdown("Ataki: " + (", ".join(f"`{ui.format_cascade(cascade)}`" for cascade in cascades) or "`none`"))
    stages = pd.DataFrame(
        {
            "katalog": [*current["stages"], storage_mgr.RESULTS_NAME],
            "liczba": [*current["stages"].values(), current["result_rows"]],
        }
    )
    st.dataframe(stages, hide_index=True)
    environment = manifest.get("environment", {})
    st.caption("Środowisko: " + " · ".join(f"{name} `{version}`" for name, version in environment.items()))


def _render_slots(slots: Sequence[Mapping[str, Any]]) -> None:
    st.markdown("**Sloty sesji**")
    rows = [_slot_row(slot) for slot in slots]
    st.dataframe(pd.DataFrame(rows), hide_index=True)


def _slot_row(slot: Mapping[str, Any]) -> dict[str, Any]:
    manifest = slot["manifest"]
    name = slot["slot"]
    label = name if name in storage_mgr.RESERVED_SESSION_NAMES else f"{storage_mgr.SAVED_DIR_NAME}/{name}"
    if manifest is None:
        return {"slot": label, "created": EMPTY_SLOT, "mode": "", "profile": "", "obrazy": 0, "wiersze results.csv": 0}
    return {
        "slot": label,
        "created": str(manifest.get("created", "")),
        "mode": str(manifest.get("mode", "")),
        "profile": str(manifest.get("profile", "")),
        "obrazy": len(manifest.get("images", [])),
        "wiersze results.csv": slot["result_rows"],
    }


render()
