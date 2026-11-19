"""Zakładka Embedding: etap embed – nowa analiza, nośniki w 0_cover/ i obrazy ze znakiem w 1_embedded/.

Odpowiednik CLI: ``embed`` (``02_ARCHITECTURE.md`` §4), funkcja silnika ``engine.embed()``.
Układ: ``agents/prompts/gui.md`` §7.2.
"""

import streamlit as st

from core import engine, storage_mgr
from gui import views as ui

WHOLE_FOLDER: str = "(cały folder)"


def render() -> None:
    """Układ studia: konfiguracja osadzania (1/3) | inspekcja nośnika i znaku (2/3)."""
    ui.page_header(
        "Embedding – Studio osadzania znaku wodnego",
        "Etap embed rozpoczyna nową analizę: czyści workspace/current/, zapisuje nośniki 512x512 w 0_cover/ "
        "i obrazy ze znakiem w 1_embedded/.",
    )
    config_column, preview_column = st.columns([1, 2])
    with config_column:
        _render_configuration()
    with preview_column:
        if _render_preview():
            st.page_link("views/distortion.py", label="Przejdź do zakładki Distortion")


def _render_configuration() -> None:
    with st.container(border=True):
        st.subheader("Konfiguracja osadzania")
        imported = ui.image_import_control("embedding-import")
        if imported:
            st.session_state["embedding-folder"] = ui.display_path(ui.UPLOADS_DIR)
            st.session_state["embedding-image"] = imported[0].name if len(imported) == 1 else WHOLE_FOLDER
        folder = ui.dataset_folder_control("embedding-folder")
        if folder is None:
            return
        image_choice = st.selectbox(
            "Obraz", [WHOLE_FOLDER, *(image.name for image in ui.image_files(folder))], key="embedding-image"
        )
        source = folder if image_choice == WHOLE_FOLDER else folder / image_choice
        logo = ui.logo_control("embedding-logo")
        ui.logo_preview(logo)
        plugins = engine.discover_plugins()
        selected = st.multiselect("Kolejka wtyczek", list(plugins), key="embedding-plugins")

        with st.form("embedding_form"):
            payload = ui.payload_controls("embedding")
            requests = ui.plugin_queue_controls(selected, plugins, "embedding")
            submitted = st.form_submit_button("Uruchom osadzanie", type="primary", width="stretch")
        if submitted:
            with ui.input_errors(), ui.progress_bar() as on_progress:
                report = engine.embed(
                    source,
                    requests,
                    profile=payload.profile,
                    payload_mode=payload.mode,
                    logo=logo,
                    seed=payload.seed,
                    on_progress=on_progress,
                )
                st.success(f"Etap embed zakończony: {len(report.outputs)} plików w {storage_mgr.EMBEDDED_STAGE}/.")
                ui.stage_errors(report.errors)


def _render_preview() -> bool:
    with st.container(border=True):
        st.subheader("Porównanie wizualne nośnika i obrazu ze znakiem")
        manifest = ui.current_manifest()
        if manifest is None or not storage_mgr.list_stage_images(storage_mgr.EMBEDDED_STAGE):
            st.info(
                "Brak obrazów w 1_embedded/. Rozpocznij potok w zakładce Embedding: wybierz obrazy i wtyczki, "
                "a następnie kliknij Uruchom osadzanie."
            )
            return False
        image_name = ui.preview_image_name(manifest, key="embedding-preview-image")
        cover = ui.cover_file(image_name)
        results = ui.current_results()
        for plugin_key, params in ui.manifest_plugins(manifest):
            embedded = ui.embedded_file(image_name, plugin_key, params)
            st.markdown(f"**{plugin_key}** · `{ui.format_params(params)}`")
            cover_column, embedded_column, map_column = st.columns(3)
            with cover_column:
                ui.stage_image(cover)
            with embedded_column:
                ui.stage_image(embedded)
            with map_column:
                ui.difference_chart(ui.cached_difference_map(cover, embedded), key=f"embedding-map-{embedded.name}")
                st.caption("Mapa osadzenia: 0_cover → 1_embedded")
            row = ui.find_result_row(results, image_name, plugin_key, params)
            if row is not None:
                psnr = ui.format_metric("psnr", row["psnr"])
                ssim = ui.format_metric("ssim", row["ssim"])
                st.caption(f"psnr = {psnr} dB · ssim = {ssim}")
    return True


render()
