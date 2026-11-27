"""Zakładka Sesja: bieżąca sesja, sloty current/previous/saved i akcje na sesjach.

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

from core import engine, storage_mgr
from gui import views as ui

EXPORT_FOLDER_KEY: str = "session-export-folder"
EXPORT_SLOT_KEY: str = "session-export-slot"
EXPORT_FORMAT_KEY: str = "session-export-format"
DELETE_CONFIRM_KEY: str = "session-delete-confirm"
CLEAR_CONFIRM_KEY: str = "session-clear-confirm"
CLEAR_NOTICE_KEY: str = "session-clear-notice"
DELETE_NOTICE_KEY: str = "session-delete-notice"
EXPORT_FORMATS: tuple[str, ...] = ("Folder", "ZIP")
EMPTY_SLOT: str = "(pusty)"
STAGE_ARROW: str = " → "


def render() -> None:
    """Kafelki stanu (wypełniane po akcjach, więc pokazują stan po kliknięciu) i kafelki akcji."""
    ui.page_header(
        "Sesja robocza",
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
    delete_column, clear_column = st.columns(2)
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
    if submitted and ui.action_ready([] if name.strip() else ["nazwy sesji"]):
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
    slot = st.selectbox("Slot", exportable, key=EXPORT_SLOT_KEY)
    export_format = st.radio("Postać", EXPORT_FORMATS, horizontal=True, key=EXPORT_FORMAT_KEY)
    folder = ui.folder_choice_control(EXPORT_FOLDER_KEY, "Folder docelowy eksportu sesji")
    st.text_input("Folder docelowy", value=str(folder) if folder else "", disabled=True)
    ready = ui.action_ready([] if folder is not None else ["folderu docelowego („Wybierz folder…”)"])
    if st.button("Eksportuj sesję", type="primary", width="stretch", disabled=not ready) and folder is not None:
        with ui.input_errors():
            target = storage_mgr.export_session(slot, folder, archive=export_format == EXPORT_FORMATS[1])
            st.success(f"Wyeksportowano `{slot}` do `{target}`.")


def _render_delete(saved: Sequence[str]) -> None:
    st.markdown("**Usunięcie sesji zapisanej**")
    _show_notice(DELETE_NOTICE_KEY)
    if not saved:
        st.caption("Brak sesji w workspace/saved/.")
        return
    name = st.selectbox("Sesja zapisana", saved)
    confirmed = st.checkbox("Potwierdzam trwałe usunięcie tej sesji", key=DELETE_CONFIRM_KEY)
    with st.form("session-delete-form", border=False):
        ready = ui.action_ready([] if confirmed else ["potwierdzenia usunięcia"])
        submitted = st.form_submit_button(
            "Usuń sesję", key=ui.danger_key("session-delete"), type="primary", width="stretch", disabled=not ready
        )
    if submitted:
        with ui.input_errors():
            storage_mgr.delete_saved_session(name)
            st.session_state.pop(DELETE_CONFIRM_KEY, None)
            _rerun_with_notice(DELETE_NOTICE_KEY, f"Usunięto sesję zapisaną `{name}`.")


def _render_clear() -> None:
    st.markdown("**Wyczyszczenie bieżącej sesji**")
    st.caption(
        "Przenosi bieżącą sesję do previous/ (wcześniejsza previous/ jest usuwana) i przywraca ustawienia domyślne "
        f"wszystkich zakładek: nośnik `{ui.display_path(ui.DEFAULT_COVER)}`, logo `{ui.display_path(engine.DEFAULT_LOGO)}`, "
        "otwarte panele konfiguracji."
    )
    _show_notice(CLEAR_NOTICE_KEY)
    confirmed = st.checkbox("Potwierdzam wyczyszczenie bieżącej sesji", key=CLEAR_CONFIRM_KEY)
    with st.form("session-clear-form", border=False):
        ready = ui.action_ready([] if confirmed else ["potwierdzenia wyczyszczenia"])
        submitted = st.form_submit_button("Wyczyść bieżącą sesję", type="primary", width="stretch", disabled=not ready)
    if submitted:
        with ui.input_errors():
            moved = storage_mgr.clear_session()
            st.session_state.clear()
            st.query_params.clear()
            _rerun_with_notice(CLEAR_NOTICE_KEY, _clear_notice(moved))


def _clear_notice(moved: bool) -> str:
    cleared = f"Wyczyszczono `{ui.display_path(storage_mgr.current_dir())}` i przywrócono ustawienia domyślne zakładek"
    if not moved:
        return f"{cleared}; bieżąca sesja nie miała manifestu, więc previous/ bez zmian."
    return f"{cleared}; sesja jest w `{ui.display_path(storage_mgr.previous_dir())}` (przywrócenie previous cofa czyszczenie)."


def _rerun_with_notice(notice_key: str, notice: str) -> None:
    """Koniec akcji nieodwracalnej: przeładowanie pokazuje odznaczone potwierdzenie, a komunikat przechodzi do niego.

    Potwierdzenia nie odznacza funkcja zwrotna przycisku: przycisk nieaktywny w przebiegu
    z kliknięciem traci kliknięcie (Streamlit odrzuca wartość widżetu ``disabled``).
    """
    st.session_state[notice_key] = notice
    st.rerun()


def _show_notice(notice_key: str) -> None:
    notice = st.session_state.pop(notice_key, None)
    if notice:
        st.success(notice)


def _render_current_session(current: Mapping[str, Any]) -> None:
    st.markdown("**Bieżąca sesja**")
    manifest = current["manifest"]
    if manifest is None:
        st.info("Brak aktywnej sesji – zacznij od zakładki Osadzanie, Lab albo Analiza.")
        return
    ui.badge_row(
        [
            (str(manifest.get("mode")), "gray"),
            (f"profil {manifest.get('profile')}", "gray"),
            (ui.format_payload(manifest.get("payload", {})), "gray"),
        ]
    )
    st.markdown(f"Utworzona: `{manifest.get('created')}` · etapy: `{STAGE_ARROW.join(manifest.get('stages_done', []))}`")
    images = [Path(image).name for image in manifest.get("images", [])]
    with st.expander(f"Obrazy ({len(images)})"):
        st.markdown("\n".join(f"- `{name}`" for name in images))
    requests = [(ui.manifest_plugin_key(plugin), dict(plugin["params"])) for plugin in manifest.get("plugins", [])]
    plugins_compacted = ui.session_plugins_summary(requests)
    is_fpr_only = manifest.get("mode") == engine.MODE_FPR and not storage_mgr.results_path(storage_mgr.current_dir()).is_file()
    cascades = ui.manifest_cascades(manifest)
    if is_fpr_only:
        st.caption(ui.FPR_NO_ATTACKS_NOTE)
        attacks_compacted = False
    else:
        attacks_compacted = ui.session_attacks_summary(cascades)
    if plugins_compacted or attacks_compacted:
        ui.session_details_expander(
            (),
            requests if plugins_compacted else (),
            cascades if attacks_compacted else (),
        )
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
    label = ui.session_slot_label(slot["slot"])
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
