"""Batch Automation & Multi-File Pipeline workspace (Phase 10).

Operate Mode:
- Multi-file and folder ingestion queue with size, page count, encryption & status badges
- Workflow Recipe Builder with presets ("Prepare for Email", "Archive Prep",
  "Secure Distribution", "Privacy Cleanroom", "Approved Stamp & Lock", "Custom Recipe")
- Step reordering, per-step parameter configuration, enable/disable toggles
- Customizable output folder routing and naming templates ({original_name}_processed_{date})
- Multi-core parallel execution via ProcessPoolExecutor with live progress bar & ETA
- Detailed post-batch summary log with "Open Output Directory" button
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
import os
from pathlib import Path
import threading
import time

import flet as ft

from pdf_ops.core.app_state import AppState
from pdf_ops.core.pdf_engine import (
    BATCH_RECIPE_PRESETS,
    BATCH_STEP_CATALOG,
    BatchQueueItem,
    PipelineStep,
    build_preset_steps,
    collect_batch_input_files,
    format_batch_output_filename,
    get_available_ocr_languages,
    inspect_batch_item,
    make_pipeline_step,
    run_batch_pipeline,
    validate_pipeline_steps,
)
from pdf_ops.core.theme import ThemeTokens, make_badge, padding_symmetric
from pdf_ops.core.utils import (
    open_folder,
    reset_progress,
    run_background,
    show_snackbar,
    update_progress,
)


def _format_bytes(num_bytes: int | None) -> str:
    if num_bytes is None:
        return "—"
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.2f} MB"


def _format_eta(seconds: float) -> str:
    if seconds <= 0.5:
        return "<1s"
    if seconds < 60:
        return f"{seconds:.1f}s"
    mins, secs = divmod(int(round(seconds)), 60)
    return f"{mins}m {secs:02d}s"


class BatchPipelineView:
    """Phase 10 Batch Automation & Multi-File Pipeline workspace."""

    NAMING_PRESETS: tuple[tuple[str, str], ...] = (
        ("{original_name}_processed_{date}", "Standard ({original_name}_processed_{date})"),
        ("{index}_{original_name}_{preset}", "Indexed ({index}_{original_name}_{preset})"),
        ("{original_name}_{timestamp}", "Timestamped ({original_name}_{timestamp})"),
        ("{original_name}", "Keep Original Name ({original_name})"),
    )

    def __init__(
        self,
        page: ft.Page,
        app_state: AppState,
        output_dir: str,
        progress_bar: ft.ProgressBar | None = None,
        progress_text: ft.Text | None = None,
        is_dark_supplier: Callable[[], bool] = lambda: True,
    ):
        self.page = page
        self.app_state = app_state
        self.output_dir = output_dir
        self.batch_output_dir = output_dir
        self.progress_bar = progress_bar
        self.progress_text = progress_text
        self.is_dark_supplier = is_dark_supplier

        # Queue & active document state
        self.active_document: str | None = getattr(app_state, "current_file", None)
        self.queue_items: list[BatchQueueItem] = []
        self.recursive_folder_scan: bool = True

        # Recipe state
        self.selected_preset: str = "Prepare for Email"
        self.recipe_steps: list[PipelineStep] = build_preset_steps(self.selected_preset)
        self.step_to_add: str = "watermark"

        # Output & execution config
        self.naming_template: str = "{original_name}_processed_{date}"
        self.overwrite_existing: bool = False
        self.use_processes: bool = True
        self.max_workers: int = max(1, min(os.cpu_count() or 2, 8))

        # Execution & reporting state
        self.is_running: bool = False
        self._cancel_event: threading.Event | None = None
        self.batch_progress_value: float = 0.0
        self.batch_progress_label: str = "Ready to run batch pipeline"
        self.last_batch_report: dict | None = None

        # File pickers
        self.files_picker = ft.FilePicker()
        self.folder_picker = ft.FilePicker()
        self.output_dir_picker = ft.FilePicker()
        try:
            self.page.services.append(self.files_picker)
            self.page.services.append(self.folder_picker)
            self.page.services.append(self.output_dir_picker)
        except Exception:
            pass

        self._build_controls()
        self._refresh_all_panels()

    def _is_dark(self) -> bool:
        return self.is_dark_supplier()

    def _safe_page_update(self) -> None:
        try:
            if self.page:
                self.page.update()
        except Exception:
            pass

    def _build_controls(self) -> None:
        self._header_badge_slot = ft.Row(spacing=6, tight=True)
        self._metrics_strip = ft.Row(spacing=8, wrap=True)
        self._queue_host = ft.Container()
        self._recipe_host = ft.Container()
        self._output_host = ft.Container()
        self._execution_host = ft.Container()
        self._summary_host = ft.Container(visible=False)
        self._feedback_container = ft.Container(visible=False)

        self._batch_progress_bar = ft.ProgressBar(
            value=0.0,
            visible=True,
            height=6,
            color=ThemeTokens.ACCENT_CYAN,
        )
        self._batch_progress_text = ft.Text(self.batch_progress_label, size=11)

    # -------------------------------------------------------------------------
    # AppState Sync & Queue Management
    # -------------------------------------------------------------------------

    def set_current_file(self, file_path: str | None) -> None:
        """Track the main workspace's active document for quick-add into the batch queue."""
        self.active_document = (
            file_path if file_path and os.path.exists(file_path) and file_path.lower().endswith(".pdf") else None
        )
        self._render_queue_panel()
        self._safe_page_update()

    def add_active_document(self) -> int:
        if not self.active_document or not os.path.exists(self.active_document):
            self._show_feedback("No active PDF document is currently loaded.", "warning")
            self._safe_page_update()
            return 0
        return self.add_inputs([self.active_document])

    def add_inputs(self, paths: list[str | Path], recursive: bool | None = None) -> int:
        """Discover PDFs from file/folder paths and append unique entries to the queue."""
        use_recursive = self.recursive_folder_scan if recursive is None else recursive
        discovered = collect_batch_input_files(list(paths), recursive=use_recursive, extensions=(".pdf",))
        existing_paths = {str(Path(item.source_path).resolve()) for item in self.queue_items}

        added = 0
        for file_path in discovered:
            resolved = str(Path(file_path).resolve())
            if resolved in existing_paths:
                continue
            existing_paths.add(resolved)
            self.queue_items.append(inspect_batch_item(resolved))
            added += 1

        if added > 0:
            self._feedback_container.visible = False
        else:
            self._show_feedback("No new PDF files were found to add to the queue.", "info")

        self._refresh_all_panels()
        self._safe_page_update()
        return added

    def remove_queue_item(self, index: int) -> None:
        if self.is_running or not (0 <= index < len(self.queue_items)):
            return
        self.queue_items.pop(index)
        self._refresh_all_panels()
        self._safe_page_update()

    def clear_queue(self) -> None:
        if self.is_running:
            return
        self.queue_items.clear()
        self.last_batch_report = None
        self._summary_host.visible = False
        self._feedback_container.visible = False
        self.batch_progress_value = 0.0
        self.batch_progress_label = "Ready to run batch pipeline"
        self._refresh_all_panels()
        self._safe_page_update()

    # -------------------------------------------------------------------------
    # Pickers
    # -------------------------------------------------------------------------

    def trigger_pick_files(self) -> None:
        async def _pick():
            try:
                files = await self.files_picker.pick_files(
                    dialog_title="Add PDF Files to Batch Queue — PDF-Ops",
                    file_type=ft.FilePickerFileType.CUSTOM,
                    allowed_extensions=["pdf"],
                    allow_multiple=True,
                )
                selected = [f.path for f in (files or []) if getattr(f, "path", None)]
                if selected:
                    count = self.add_inputs(selected)
                    show_snackbar(self.page, f"Added {count} PDF file(s) to queue", "info")
            except Exception as err:
                show_snackbar(self.page, f"File picker error: {err}", "error")

        self.page.run_task(_pick)

    def trigger_pick_folder(self) -> None:
        async def _pick():
            try:
                folder = await self.folder_picker.get_directory_path(
                    dialog_title="Add Folder of PDFs to Batch Queue — PDF-Ops"
                )
                if folder:
                    count = self.add_inputs([folder])
                    show_snackbar(self.page, f"Queued {count} PDF file(s) from {Path(folder).name}", "info")
            except Exception as err:
                show_snackbar(self.page, f"Folder picker error: {err}", "error")

        self.page.run_task(_pick)

    def trigger_pick_output_dir(self) -> None:
        async def _pick():
            try:
                folder = await self.output_dir_picker.get_directory_path(
                    dialog_title="Select Batch Output Folder — PDF-Ops",
                    initial_directory=self.batch_output_dir,
                )
                if folder:
                    self.set_output_dir(folder)
            except Exception as err:
                show_snackbar(self.page, f"Output folder picker error: {err}", "error")

        self.page.run_task(_pick)

    def set_output_dir(self, folder_path: str) -> None:
        self.batch_output_dir = str(Path(folder_path))
        self._render_output_panel()
        self._safe_page_update()

    # -------------------------------------------------------------------------
    # Recipe Builder Operations
    # -------------------------------------------------------------------------

    def select_preset(self, preset_name: str) -> None:
        if preset_name not in BATCH_RECIPE_PRESETS:
            return
        self.selected_preset = preset_name
        if preset_name != "Custom Recipe":
            self.recipe_steps = build_preset_steps(preset_name)
        self._refresh_all_panels()
        self._safe_page_update()

    def add_recipe_step(self, step_id: str | None = None) -> PipelineStep:
        target_id = step_id or self.step_to_add
        new_step = make_pipeline_step(target_id)
        if target_id != "encrypt":
            # Insert before trailing encrypt step so recipes stay valid by default
            if self.recipe_steps and self.recipe_steps[-1].step_id == "encrypt":
                self.recipe_steps.insert(len(self.recipe_steps) - 1, new_step)
            else:
                self.recipe_steps.append(new_step)
        else:
            self.recipe_steps.append(new_step)
        self.selected_preset = "Custom Recipe"
        self._refresh_all_panels()
        self._safe_page_update()
        return new_step

    def remove_recipe_step(self, index: int) -> None:
        if 0 <= index < len(self.recipe_steps):
            self.recipe_steps.pop(index)
            self.selected_preset = "Custom Recipe"
            self._refresh_all_panels()
            self._safe_page_update()

    def move_recipe_step(self, index: int, delta: int) -> None:
        target = index + delta
        if 0 <= index < len(self.recipe_steps) and 0 <= target < len(self.recipe_steps):
            self.recipe_steps[index], self.recipe_steps[target] = self.recipe_steps[target], self.recipe_steps[index]
            self.selected_preset = "Custom Recipe"
            self._render_recipe_panel()
            self._safe_page_update()

    def toggle_recipe_step(self, index: int, enabled: bool) -> None:
        if 0 <= index < len(self.recipe_steps):
            self.recipe_steps[index].enabled = bool(enabled)
            self.selected_preset = "Custom Recipe"
            self._render_metrics_strip()
            self._render_execution_panel()
            self._safe_page_update()

    def update_step_param(self, index: int, key: str, value: object, refresh_ui: bool = False) -> None:
        if 0 <= index < len(self.recipe_steps):
            self.recipe_steps[index].params[key] = value
            if refresh_ui:
                self._render_recipe_panel()
                self._safe_page_update()

    def set_naming_template(self, template: str) -> None:
        self.naming_template = template
        self._render_output_panel()
        self._safe_page_update()

    # -------------------------------------------------------------------------
    # Batch Execution
    # -------------------------------------------------------------------------

    def _trigger_run_batch(self) -> None:
        if self.is_running:
            return
        if not self.queue_items:
            show_snackbar(self.page, "Add at least one PDF file or folder to the batch queue.", "error")
            return

        try:
            validate_pipeline_steps(self.recipe_steps)
        except Exception as err:
            self._show_feedback(str(err), "error")
            self._safe_page_update()
            show_snackbar(self.page, str(err), "error")
            return

        self.is_running = True
        self._cancel_event = threading.Event()
        for item in self.queue_items:
            item.status = "processing"
            item.error = None
            item.step_logs = []

        self.batch_progress_value = 0.0
        self.batch_progress_label = f"Starting batch across {len(self.queue_items)} file(s)..."
        self._summary_host.visible = False
        self._feedback_container.visible = False
        self._refresh_all_panels()
        self._safe_page_update()

        def worker():
            self.run_batch()

        run_background(self.page, worker)

    def cancel_batch(self) -> None:
        if self._cancel_event is not None:
            self._cancel_event.set()
            self.batch_progress_label = "Cancelling remaining queued tasks..."
            self._render_execution_panel()
            self._safe_page_update()

    def run_batch(self) -> dict | None:
        """Execute the configured batch pipeline synchronously (called from worker or tests)."""
        if not self.queue_items:
            self._show_feedback("Queue is empty. Add PDF files or a folder first.", "warning")
            return None

        try:
            validate_pipeline_steps(self.recipe_steps)
        except Exception as err:
            self.is_running = False
            self._show_feedback(f"Recipe configuration error: {err}", "error")
            self._refresh_all_panels()
            self._safe_page_update()
            return None

        self.is_running = True
        if self._cancel_event is None:
            self._cancel_event = threading.Event()

        source_paths = [item.source_path for item in self.queue_items]
        index_by_source = {item.source_path: idx for idx, item in enumerate(self.queue_items)}

        def on_progress(completed: int, total: int, item_result: BatchQueueItem, eta_seconds: float):
            idx = index_by_source.get(item_result.source_path)
            if idx is not None:
                self.queue_items[idx] = item_result
            ratio = completed / max(total, 1)
            self.batch_progress_value = ratio
            self.batch_progress_label = (
                f"Processed {completed}/{total} • ETA {_format_eta(eta_seconds)} • {item_result.filename}"
            )
            update_progress(self.progress_bar, self.progress_text, ratio, self.batch_progress_label)
            self._render_header_badge()
            self._render_queue_panel()
            self._render_execution_panel()
            self._safe_page_update()

        try:
            update_progress(
                self.progress_bar,
                self.progress_text,
                0.02,
                f"Launching {self.max_workers} worker(s)...",
            )
            report = run_batch_pipeline(
                input_files=source_paths,
                output_dir=self.batch_output_dir,
                steps=self.recipe_steps,
                naming_template=self.naming_template,
                preset_slug=self.selected_preset,
                max_workers=self.max_workers,
                use_processes=self.use_processes,
                overwrite=self.overwrite_existing,
                cancel_event=self._cancel_event,
                progress_callback=on_progress,
            )
            self.queue_items = list(report["results"])
            self.last_batch_report = report
            self.batch_progress_value = 1.0
            self.batch_progress_label = (
                f"Finished {report['succeeded']}/{report['total_files']} succeeded in "
                f"{report['elapsed_seconds']:.2f}s ({report['executor_mode']} pool)"
            )
            update_progress(self.progress_bar, self.progress_text, 1.0, self.batch_progress_label)
            time.sleep(0.1)
            reset_progress(self.progress_bar, self.progress_text)

            level = "success" if report["failed"] == 0 and not report["cancelled"] else "warning"
            self._show_feedback(
                f"Batch finished: {report['succeeded']} succeeded, {report['failed']} failed, "
                f"{report['skipped']} skipped in {report['elapsed_seconds']:.2f}s.",
                level,
                output_dir=self.batch_output_dir,
            )
            try:
                show_snackbar(
                    self.page,
                    f"Batch complete: {report['succeeded']}/{report['total_files']} processed",
                    level,
                )
            except Exception:
                pass
            return report
        except Exception as err:
            reset_progress(self.progress_bar, self.progress_text)
            self.batch_progress_label = f"Batch failed: {err}"
            self._show_feedback(f"Batch execution error: {err}", "error")
            return None
        finally:
            self.is_running = False
            self._cancel_event = None
            self._refresh_all_panels()
            self._safe_page_update()

    # -------------------------------------------------------------------------
    # UI Rendering
    # -------------------------------------------------------------------------

    def _show_feedback(self, message: str, level: str = "info", output_dir: str | None = None) -> None:
        is_dark = self._is_dark()
        color_map = {
            "success": (ThemeTokens.ACCENT_SUCCESS, ft.Icons.CHECK_CIRCLE_OUTLINE),
            "error": (ThemeTokens.ACCENT_DANGER, ft.Icons.ERROR_OUTLINE),
            "warning": (ThemeTokens.ACCENT_WARNING, ft.Icons.WARNING_AMBER),
            "info": (ThemeTokens.ACCENT_PRIMARY, ft.Icons.INFO_OUTLINE),
        }
        accent, icon = color_map.get(level, color_map["info"])
        controls: list[ft.Control] = [
            ft.Icon(icon, size=18, color=accent),
            ft.Text(message, size=12, color=ThemeTokens.text_primary(is_dark), expand=True),
        ]
        if output_dir and os.path.exists(output_dir):
            controls.append(
                ft.OutlinedButton(
                    "Open Output Directory",
                    icon=ft.Icons.FOLDER_OPEN,
                    on_click=lambda e, p=output_dir: open_folder(p),
                )
            )
        self._feedback_container.content = ft.Row(controls, spacing=10, alignment=ft.MainAxisAlignment.SPACE_BETWEEN)
        self._feedback_container.padding = padding_symmetric(horizontal=12, vertical=8)
        self._feedback_container.border_radius = ThemeTokens.RADIUS_SM
        self._feedback_container.border = ft.Border.all(1, accent)
        self._feedback_container.bgcolor = ThemeTokens.bg_card(is_dark)
        self._feedback_container.visible = True

    def _refresh_all_panels(self) -> None:
        self._render_header_badge()
        self._render_metrics_strip()
        self._render_queue_panel()
        self._render_recipe_panel()
        self._render_output_panel()
        self._render_execution_panel()
        self._render_summary_panel()

    def _render_header_badge(self) -> None:
        is_dark = self._is_dark()
        self._header_badge_slot.controls.clear()

        if self.is_running:
            self._header_badge_slot.controls.append(
                make_badge("Batch Running", ThemeTokens.ACCENT_CYAN, ThemeTokens.DARK_TEXT_PRIMARY, ft.Icons.SYNC)
            )
            return

        if not self.queue_items:
            self._header_badge_slot.controls.append(
                make_badge("Queue Empty", ThemeTokens.bg_hover(is_dark), ThemeTokens.text_muted(is_dark))
            )
            return

        done_count = sum(1 for i in self.queue_items if i.status == "done")
        failed_count = sum(1 for i in self.queue_items if i.status == "failed")
        if done_count or failed_count:
            badge_bg = ThemeTokens.ACCENT_SUCCESS if failed_count == 0 else ThemeTokens.ACCENT_WARNING
            self._header_badge_slot.controls.append(
                make_badge(
                    f"{done_count}/{len(self.queue_items)} Done",
                    badge_bg,
                    ThemeTokens.DARK_TEXT_PRIMARY,
                    ft.Icons.TASK_ALT,
                )
            )
        else:
            self._header_badge_slot.controls.append(
                make_badge(
                    f"{len(self.queue_items)} Queued",
                    ThemeTokens.ACCENT_PRIMARY,
                    ThemeTokens.DARK_TEXT_PRIMARY,
                    ft.Icons.LAYERS,
                )
            )

    def _render_metrics_strip(self) -> None:
        is_dark = self._is_dark()
        total_files = len(self.queue_items)
        total_pages = sum(item.page_count or 0 for item in self.queue_items)
        total_bytes = sum(item.file_size for item in self.queue_items)
        enabled_steps = sum(1 for step in self.recipe_steps if step.enabled)

        def _chip(label: str, value: str, accent: str) -> ft.Container:
            return ft.Container(
                content=ft.Column(
                    [
                        ft.Text(label, size=10, color=ThemeTokens.text_muted(is_dark)),
                        ft.Text(value, size=13, weight=ft.FontWeight.W_700, color=accent),
                    ],
                    spacing=1,
                ),
                padding=padding_symmetric(horizontal=12, vertical=8),
                border_radius=ThemeTokens.RADIUS_SM,
                border=ft.Border.all(1, ThemeTokens.border_muted(is_dark)),
                bgcolor=ThemeTokens.bg_card(is_dark),
            )

        self._metrics_strip.controls = [
            _chip("Queued PDFs", str(total_files), ThemeTokens.text_primary(is_dark)),
            _chip("Total Pages", str(total_pages), ThemeTokens.ACCENT_PRIMARY),
            _chip("Input Payload", _format_bytes(total_bytes), ThemeTokens.text_primary(is_dark)),
            _chip("Active Steps", str(enabled_steps), ThemeTokens.ACCENT_CYAN),
            _chip(
                "Workers",
                f"{self.max_workers} ({'Proc' if self.use_processes else 'Thread'})",
                ThemeTokens.ACCENT_SUCCESS,
            ),
        ]

    def _status_badge(self, status: str, is_dark: bool) -> ft.Container:
        mapping = {
            "pending": ("Pending", ThemeTokens.bg_hover(is_dark), ThemeTokens.text_secondary(is_dark), ft.Icons.SCHEDULE),
            "processing": ("Processing", ThemeTokens.ACCENT_CYAN, ft.Colors.WHITE, ft.Icons.AUTORENEW),
            "done": ("Done", ThemeTokens.ACCENT_SUCCESS, ft.Colors.WHITE, ft.Icons.CHECK_CIRCLE),
            "failed": ("Failed", ThemeTokens.ACCENT_DANGER, ft.Colors.WHITE, ft.Icons.ERROR),
            "skipped": ("Skipped", ThemeTokens.ACCENT_WARNING, ft.Colors.WHITE, ft.Icons.SKIP_NEXT),
        }
        label, bg, fg, icon = mapping.get(status, mapping["pending"])
        return make_badge(label, bg, fg, icon)

    def _render_queue_panel(self) -> None:
        is_dark = self._is_dark()
        has_active = bool(self.active_document and os.path.exists(self.active_document))

        toolbar = ft.Row(
            [
                ft.Row(
                    [
                        ft.FilledButton(
                            "Add PDF Files",
                            icon=ft.Icons.NOTE_ADD,
                            disabled=self.is_running,
                            on_click=lambda e: self.trigger_pick_files(),
                            style=ft.ButtonStyle(
                                bgcolor=ThemeTokens.ACCENT_PRIMARY,
                                color=ft.Colors.WHITE,
                                shape=ft.RoundedRectangleBorder(radius=ThemeTokens.RADIUS_SM),
                            ),
                        ),
                        ft.OutlinedButton(
                            "Add Folder",
                            icon=ft.Icons.CREATE_NEW_FOLDER_OUTLINED,
                            disabled=self.is_running,
                            on_click=lambda e: self.trigger_pick_folder(),
                        ),
                        ft.OutlinedButton(
                            "Add Active PDF",
                            icon=ft.Icons.ADD_LINK,
                            disabled=self.is_running or not has_active,
                            on_click=lambda e: self.add_active_document(),
                        ),
                    ],
                    spacing=8,
                    wrap=True,
                ),
                ft.Row(
                    [
                        ft.Switch(
                            label="Include Subfolders",
                            value=self.recursive_folder_scan,
                            disabled=self.is_running,
                            on_change=lambda e: setattr(self, "recursive_folder_scan", bool(e.control.value)),
                        ),
                        ft.TextButton(
                            "Clear Queue",
                            icon=ft.Icons.DELETE_SWEEP_OUTLINED,
                            disabled=self.is_running or not self.queue_items,
                            on_click=lambda e: self.clear_queue(),
                        ),
                    ],
                    spacing=8,
                ),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            wrap=True,
        )

        if not self.queue_items:
            body: ft.Control = ft.Container(
                content=ft.Column(
                    [
                        ft.Icon(ft.Icons.AUTO_AWESOME_MOTION_OUTLINED, size=36, color=ThemeTokens.ACCENT_CYAN),
                        ft.Text(
                            "No documents in the batch queue yet",
                            size=13,
                            weight=ft.FontWeight.W_600,
                            color=ThemeTokens.text_primary(is_dark),
                        ),
                        ft.Text(
                            "Click 'Add PDF Files' or 'Add Folder' to load dozens or hundreds of local PDFs.",
                            size=11,
                            color=ThemeTokens.text_secondary(is_dark),
                        ),
                    ],
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=6,
                ),
                padding=24,
                alignment=ft.Alignment.CENTER,
                border_radius=ThemeTokens.RADIUS_SM,
                border=ft.Border.all(1, ThemeTokens.border_muted(is_dark)),
                bgcolor=ThemeTokens.bg_surface(is_dark),
            )
        else:
            rows: list[ft.DataRow] = []
            for idx, item in enumerate(self.queue_items):
                pages_label = str(item.page_count) if item.page_count is not None else "—"
                if item.is_encrypted:
                    pages_label += " (Locked)"

                if item.status == "done" and item.output_path:
                    detail = f"{Path(item.output_path).name} ({_format_bytes(item.output_size)})"
                elif item.error:
                    detail = item.error
                else:
                    detail = str(Path(item.source_path).parent)

                rows.append(
                    ft.DataRow(
                        cells=[
                            ft.DataCell(ft.Text(f"{idx + 1:02d}", size=11, color=ThemeTokens.text_muted(is_dark))),
                            ft.DataCell(
                                ft.Text(
                                    item.filename,
                                    size=11,
                                    weight=ft.FontWeight.W_600,
                                    color=ThemeTokens.text_primary(is_dark),
                                    overflow=ft.TextOverflow.ELLIPSIS,
                                )
                            ),
                            ft.DataCell(ft.Text(_format_bytes(item.file_size), size=11, color=ThemeTokens.text_secondary(is_dark))),
                            ft.DataCell(ft.Text(pages_label, size=11, color=ThemeTokens.text_secondary(is_dark))),
                            ft.DataCell(self._status_badge(item.status, is_dark)),
                            ft.DataCell(
                                ft.Text(
                                    detail,
                                    size=10,
                                    color=ThemeTokens.ACCENT_DANGER if item.status == "failed" else ThemeTokens.text_muted(is_dark),
                                    overflow=ft.TextOverflow.ELLIPSIS,
                                )
                            ),
                            ft.DataCell(
                                ft.IconButton(
                                    ft.Icons.CLOSE,
                                    icon_size=15,
                                    tooltip="Remove from queue",
                                    disabled=self.is_running,
                                    on_click=lambda e, i=idx: self.remove_queue_item(i),
                                )
                            ),
                        ]
                    )
                )

            table = ft.DataTable(
                columns=[
                    ft.DataColumn(ft.Text("#", size=11, weight=ft.FontWeight.W_700)),
                    ft.DataColumn(ft.Text("File Name", size=11, weight=ft.FontWeight.W_700)),
                    ft.DataColumn(ft.Text("Size", size=11, weight=ft.FontWeight.W_700)),
                    ft.DataColumn(ft.Text("Pages", size=11, weight=ft.FontWeight.W_700)),
                    ft.DataColumn(ft.Text("Status", size=11, weight=ft.FontWeight.W_700)),
                    ft.DataColumn(ft.Text("Output / Details", size=11, weight=ft.FontWeight.W_700)),
                    ft.DataColumn(ft.Text("", size=11)),
                ],
                rows=rows,
                column_spacing=16,
                heading_row_height=34,
                data_row_min_height=38,
                data_row_max_height=44,
            )

            body = ft.Container(
                content=ft.Column([table], scroll=ft.ScrollMode.AUTO),
                height=220 if len(rows) > 4 else None,
                border_radius=ThemeTokens.RADIUS_SM,
                border=ft.Border.all(1, ThemeTokens.border_muted(is_dark)),
                bgcolor=ThemeTokens.bg_surface(is_dark),
            )

        self._queue_host.content = ft.Container(
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Text("1. Batch Queue", size=13, weight=ft.FontWeight.W_700, color=ThemeTokens.text_primary(is_dark)),
                            ft.Text(
                                f"{len(self.queue_items)} document(s) loaded",
                                size=11,
                                color=ThemeTokens.text_muted(is_dark),
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                    toolbar,
                    body,
                ],
                spacing=8,
            ),
            padding=12,
            border_radius=ThemeTokens.RADIUS_MD,
            border=ft.Border.all(1, ThemeTokens.border_muted(is_dark)),
            bgcolor=ThemeTokens.bg_card(is_dark),
        )

    def _build_step_params_editor(self, idx: int, step: PipelineStep, is_dark: bool) -> ft.Control:
        sid = step.step_id
        params = step.params

        if sid == "compress":
            return ft.Dropdown(
                label="Compression Level",
                value=str(params.get("level", "medium")),
                dense=True,
                width=220,
                options=[
                    ft.dropdown.Option("low", "Low (Fast stream deflate)"),
                    ft.dropdown.Option("medium", "Medium (Lossless clean + deflate)"),
                    ft.dropdown.Option("high", "High (Downsample images + clean)"),
                ],
                on_select=lambda e, i=idx: self.update_step_param(i, "level", e.control.value),
            )

        if sid == "watermark":
            return ft.Row(
                [
                    ft.TextField(
                        label="Watermark Text",
                        value=str(params.get("text", "CONFIDENTIAL")),
                        dense=True,
                        width=180,
                        on_change=lambda e, i=idx: self.update_step_param(i, "text", e.control.value),
                    ),
                    ft.Dropdown(
                        label="Opacity",
                        value=str(params.get("opacity", 0.25)),
                        dense=True,
                        width=110,
                        options=[
                            ft.dropdown.Option("0.15", "15%"),
                            ft.dropdown.Option("0.25", "25%"),
                            ft.dropdown.Option("0.4", "40%"),
                            ft.dropdown.Option("0.65", "65%"),
                        ],
                        on_select=lambda e, i=idx: self.update_step_param(i, "opacity", float(e.control.value)),
                    ),
                    ft.Dropdown(
                        label="Angle",
                        value=str(params.get("angle", 45)),
                        dense=True,
                        width=105,
                        options=[
                            ft.dropdown.Option("0", "0°"),
                            ft.dropdown.Option("45", "45°"),
                            ft.dropdown.Option("-45", "-45°"),
                            ft.dropdown.Option("90", "90°"),
                        ],
                        on_select=lambda e, i=idx: self.update_step_param(i, "angle", int(e.control.value)),
                    ),
                    ft.Dropdown(
                        label="Color",
                        value=str(params.get("color_hex", "#DC2626")),
                        dense=True,
                        width=125,
                        options=[
                            ft.dropdown.Option("#DC2626", "Classic Red"),
                            ft.dropdown.Option("#1D4ED8", "Navy Blue"),
                            ft.dropdown.Option("#475569", "Neutral Slate"),
                        ],
                        on_select=lambda e, i=idx: self.update_step_param(i, "color_hex", e.control.value),
                    ),
                ],
                spacing=8,
                wrap=True,
            )

        if sid == "rotate":
            return ft.Dropdown(
                label="Rotation Angle",
                value=str(params.get("angle", 90)),
                dense=True,
                width=180,
                options=[
                    ft.dropdown.Option("90", "90° Clockwise"),
                    ft.dropdown.Option("180", "180° Flip"),
                    ft.dropdown.Option("270", "270° (90° CCW)"),
                ],
                on_select=lambda e, i=idx: self.update_step_param(i, "angle", int(e.control.value)),
            )

        if sid == "crop":
            current_pct = str(round(float(params.get("left", 0.05)), 2))

            def _set_uniform_crop(val_str: str, i=idx):
                v = float(val_str)
                for side in ("left", "top", "right", "bottom"):
                    self.update_step_param(i, side, v)

            return ft.Dropdown(
                label="Uniform Margin Trim",
                value=current_pct if current_pct in ("0.02", "0.05", "0.1", "0.15") else "0.05",
                dense=True,
                width=190,
                options=[
                    ft.dropdown.Option("0.02", "2% Margin Trim"),
                    ft.dropdown.Option("0.05", "5% Margin Trim"),
                    ft.dropdown.Option("0.1", "10% Margin Trim"),
                    ft.dropdown.Option("0.15", "15% Margin Trim"),
                ],
                on_select=lambda e: _set_uniform_crop(e.control.value),
            )

        if sid == "stamp":
            return ft.Row(
                [
                    ft.Dropdown(
                        label="Stamp Preset",
                        value=str(params.get("preset", "APPROVED")),
                        dense=True,
                        width=155,
                        options=[
                            ft.dropdown.Option(p)
                            for p in ("APPROVED", "CONFIDENTIAL", "DRAFT", "FINAL", "PAID", "REJECTED")
                        ],
                        on_select=lambda e, i=idx: self.update_step_param(i, "preset", e.control.value),
                    ),
                    ft.Dropdown(
                        label="Placement",
                        value=str(params.get("position", "top-right")),
                        dense=True,
                        width=140,
                        options=[
                            ft.dropdown.Option("top-right", "Top Right"),
                            ft.dropdown.Option("top-left", "Top Left"),
                            ft.dropdown.Option("bottom-right", "Bottom Right"),
                            ft.dropdown.Option("bottom-left", "Bottom Left"),
                            ft.dropdown.Option("center", "Center"),
                        ],
                        on_select=lambda e, i=idx: self.update_step_param(i, "position", e.control.value),
                    ),
                    ft.Dropdown(
                        label="Pages",
                        value=str(params.get("page_scope", "first")),
                        dense=True,
                        width=125,
                        options=[
                            ft.dropdown.Option("first", "First Page"),
                            ft.dropdown.Option("last", "Final Page"),
                            ft.dropdown.Option("all", "All Pages"),
                        ],
                        on_select=lambda e, i=idx: self.update_step_param(i, "page_scope", e.control.value),
                    ),
                    ft.TextField(
                        label="Operator",
                        value=str(params.get("operator", "")),
                        dense=True,
                        width=130,
                        on_change=lambda e, i=idx: self.update_step_param(i, "operator", e.control.value),
                    ),
                ],
                spacing=8,
                wrap=True,
            )

        if sid == "auto_redact":
            active_patterns = set(params.get("patterns") or ["email", "phone", "ssn", "credit_card"])  # type: ignore[arg-type]

            def _toggle_pattern(pat: str, checked: bool, i=idx):
                cur = list(self.recipe_steps[i].params.get("patterns") or [])
                if checked and pat not in cur:
                    cur.append(pat)
                elif not checked and pat in cur:
                    cur.remove(pat)
                self.update_step_param(i, "patterns", cur)

            return ft.Column(
                [
                    ft.Row(
                        [
                            ft.Checkbox(
                                label="Emails",
                                value="email" in active_patterns,
                                on_change=lambda e: _toggle_pattern("email", bool(e.control.value)),
                            ),
                            ft.Checkbox(
                                label="Phones",
                                value="phone" in active_patterns,
                                on_change=lambda e: _toggle_pattern("phone", bool(e.control.value)),
                            ),
                            ft.Checkbox(
                                label="SSN / ID",
                                value="ssn" in active_patterns,
                                on_change=lambda e: _toggle_pattern("ssn", bool(e.control.value)),
                            ),
                            ft.Checkbox(
                                label="Credit Cards",
                                value="credit_card" in active_patterns,
                                on_change=lambda e: _toggle_pattern("credit_card", bool(e.control.value)),
                            ),
                        ],
                        wrap=True,
                        spacing=4,
                    ),
                    ft.TextField(
                        label="Optional Custom Regex",
                        value=str(params.get("custom_regex", "")),
                        dense=True,
                        width=280,
                        on_change=lambda e, i=idx: self.update_step_param(i, "custom_regex", e.control.value),
                    ),
                ],
                spacing=4,
            )

        if sid == "sanitize_metadata":
            return ft.Row(
                [
                    ft.Checkbox(
                        label="Info Dict",
                        value=bool(params.get("wipe_info", True)),
                        on_change=lambda e, i=idx: self.update_step_param(i, "wipe_info", bool(e.control.value)),
                    ),
                    ft.Checkbox(
                        label="XMP XML",
                        value=bool(params.get("wipe_xmp", True)),
                        on_change=lambda e, i=idx: self.update_step_param(i, "wipe_xmp", bool(e.control.value)),
                    ),
                    ft.Checkbox(
                        label="Thumbnails",
                        value=bool(params.get("wipe_thumbnails", True)),
                        on_change=lambda e, i=idx: self.update_step_param(i, "wipe_thumbnails", bool(e.control.value)),
                    ),
                    ft.Checkbox(
                        label="ICC Profiles",
                        value=bool(params.get("wipe_color_profiles", True)),
                        on_change=lambda e, i=idx: self.update_step_param(i, "wipe_color_profiles", bool(e.control.value)),
                    ),
                ],
                wrap=True,
                spacing=6,
            )

        if sid == "ocr":
            langs = get_available_ocr_languages() or [("eng", "English")]
            return ft.Row(
                [
                    ft.Dropdown(
                        label="OCR Language",
                        value=str(params.get("language", langs[0][0])),
                        dense=True,
                        width=165,
                        options=[ft.dropdown.Option(code, name) for code, name in langs],
                        on_select=lambda e, i=idx: self.update_step_param(i, "language", e.control.value),
                    ),
                    ft.Dropdown(
                        label="DPI",
                        value=str(params.get("dpi", 150)),
                        dense=True,
                        width=105,
                        options=[ft.dropdown.Option("150", "150 DPI"), ft.dropdown.Option("300", "300 DPI")],
                        on_select=lambda e, i=idx: self.update_step_param(i, "dpi", int(e.control.value)),
                    ),
                    ft.Switch(
                        label="Deskew",
                        value=bool(params.get("deskew", False)),
                        on_change=lambda e, i=idx: self.update_step_param(i, "deskew", bool(e.control.value)),
                    ),
                ],
                spacing=8,
                wrap=True,
            )

        if sid == "decrypt":
            return ft.TextField(
                label="Decryption Password",
                value=str(params.get("password", "")),
                password=True,
                can_reveal_password=True,
                dense=True,
                width=220,
                on_change=lambda e, i=idx: self.update_step_param(i, "password", e.control.value),
            )

        if sid == "encrypt":
            return ft.Column(
                [
                    ft.Row(
                        [
                            ft.TextField(
                                label="User View Password",
                                value=str(params.get("user_password", "")),
                                password=True,
                                can_reveal_password=True,
                                dense=True,
                                width=190,
                                on_change=lambda e, i=idx: self.update_step_param(i, "user_password", e.control.value),
                            ),
                            ft.TextField(
                                label="Owner Password (optional)",
                                value=str(params.get("owner_password", "")),
                                password=True,
                                can_reveal_password=True,
                                dense=True,
                                width=190,
                                on_change=lambda e, i=idx: self.update_step_param(i, "owner_password", e.control.value),
                            ),
                        ],
                        spacing=8,
                        wrap=True,
                    ),
                    ft.Row(
                        [
                            ft.Checkbox(
                                label="Allow Printing",
                                value=bool(params.get("allow_printing", True)),
                                on_change=lambda e, i=idx: self.update_step_param(i, "allow_printing", bool(e.control.value)),
                            ),
                            ft.Checkbox(
                                label="Allow Copying",
                                value=bool(params.get("allow_copying", False)),
                                on_change=lambda e, i=idx: self.update_step_param(i, "allow_copying", bool(e.control.value)),
                            ),
                            ft.Checkbox(
                                label="Allow Editing",
                                value=bool(params.get("allow_editing", False)),
                                on_change=lambda e, i=idx: self.update_step_param(i, "allow_editing", bool(e.control.value)),
                            ),
                        ],
                        spacing=6,
                        wrap=True,
                    ),
                ],
                spacing=4,
            )

        return ft.Text(
            str(BATCH_STEP_CATALOG.get(sid, {}).get("description", "No extra configuration required.")),
            size=11,
            color=ThemeTokens.text_secondary(is_dark),
        )

    def _render_recipe_panel(self) -> None:
        is_dark = self._is_dark()

        preset_dropdown = ft.Dropdown(
            label="Recipe Preset",
            value=self.selected_preset,
            width=260,
            dense=True,
            options=[ft.dropdown.Option(name) for name in BATCH_RECIPE_PRESETS.keys()],
            on_select=lambda e: self.select_preset(e.control.value),
        )

        add_step_dropdown = ft.Dropdown(
            label="Add Pipeline Operation",
            value=self.step_to_add,
            width=220,
            dense=True,
            options=[
                ft.dropdown.Option(sid, str(meta["label"]))
                for sid, meta in BATCH_STEP_CATALOG.items()
            ],
            on_select=lambda e: setattr(self, "step_to_add", e.control.value),
        )

        add_step_btn = ft.OutlinedButton(
            "Add Step",
            icon=ft.Icons.ADD,
            disabled=self.is_running,
            on_click=lambda e: self.add_recipe_step(self.step_to_add),
        )

        step_cards: list[ft.Control] = []
        if not self.recipe_steps:
            step_cards.append(
                ft.Container(
                    content=ft.Text(
                        "Recipe has no steps yet. Choose a preset above or click 'Add Step' to build a custom pipeline.",
                        size=11,
                        color=ThemeTokens.text_muted(is_dark),
                    ),
                    padding=12,
                    border_radius=ThemeTokens.RADIUS_SM,
                    border=ft.Border.all(1, ThemeTokens.border_muted(is_dark)),
                    bgcolor=ThemeTokens.bg_surface(is_dark),
                )
            )
        else:
            for idx, step in enumerate(self.recipe_steps):
                meta = BATCH_STEP_CATALOG.get(step.step_id, {})
                step_cards.append(
                    ft.Container(
                        content=ft.Column(
                            [
                                ft.Row(
                                    [
                                        ft.Row(
                                            [
                                                make_badge(
                                                    f"STEP {idx + 1}",
                                                    ThemeTokens.ACCENT_PRIMARY if step.enabled else ThemeTokens.bg_hover(is_dark),
                                                    ft.Colors.WHITE if step.enabled else ThemeTokens.text_muted(is_dark),
                                                ),
                                                ft.Checkbox(
                                                    value=step.enabled,
                                                    disabled=self.is_running,
                                                    on_change=lambda e, i=idx: self.toggle_recipe_step(i, bool(e.control.value)),
                                                ),
                                                ft.Column(
                                                    [
                                                        ft.Text(
                                                            step.label,
                                                            size=12,
                                                            weight=ft.FontWeight.W_700,
                                                            color=ThemeTokens.text_primary(is_dark),
                                                        ),
                                                        ft.Text(
                                                            str(meta.get("description", "")),
                                                            size=10,
                                                            color=ThemeTokens.text_muted(is_dark),
                                                        ),
                                                    ],
                                                    spacing=0,
                                                ),
                                            ],
                                            spacing=6,
                                        ),
                                        ft.Row(
                                            [
                                                ft.IconButton(
                                                    ft.Icons.ARROW_UPWARD,
                                                    icon_size=15,
                                                    tooltip="Move step up",
                                                    disabled=self.is_running or idx == 0,
                                                    on_click=lambda e, i=idx: self.move_recipe_step(i, -1),
                                                ),
                                                ft.IconButton(
                                                    ft.Icons.ARROW_DOWNWARD,
                                                    icon_size=15,
                                                    tooltip="Move step down",
                                                    disabled=self.is_running or idx == len(self.recipe_steps) - 1,
                                                    on_click=lambda e, i=idx: self.move_recipe_step(i, 1),
                                                ),
                                                ft.IconButton(
                                                    ft.Icons.DELETE_OUTLINE,
                                                    icon_size=15,
                                                    tooltip="Remove step",
                                                    disabled=self.is_running,
                                                    on_click=lambda e, i=idx: self.remove_recipe_step(i),
                                                ),
                                            ],
                                            spacing=0,
                                        ),
                                    ],
                                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                ),
                                self._build_step_params_editor(idx, step, is_dark),
                            ],
                            spacing=6,
                        ),
                        padding=10,
                        border_radius=ThemeTokens.RADIUS_SM,
                        border=ft.Border.all(
                            1,
                            ThemeTokens.ACCENT_PRIMARY if step.enabled else ThemeTokens.border_muted(is_dark),
                        ),
                        bgcolor=ThemeTokens.bg_surface(is_dark),
                    )
                )

        enabled_chain = [s.label for s in self.recipe_steps if s.enabled]
        chain_preview = " -> ".join(enabled_chain) if enabled_chain else "No active steps"

        self._recipe_host.content = ft.Container(
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Text("2. Workflow Recipe Builder", size=13, weight=ft.FontWeight.W_700, color=ThemeTokens.text_primary(is_dark)),
                            ft.Text(chain_preview, size=11, color=ThemeTokens.ACCENT_CYAN, overflow=ft.TextOverflow.ELLIPSIS),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                    ft.Row(
                        [
                            preset_dropdown,
                            add_step_dropdown,
                            add_step_btn,
                        ],
                        spacing=10,
                        wrap=True,
                    ),
                    ft.Column(step_cards, spacing=8),
                ],
                spacing=10,
            ),
            padding=12,
            border_radius=ThemeTokens.RADIUS_MD,
            border=ft.Border.all(1, ThemeTokens.border_muted(is_dark)),
            bgcolor=ThemeTokens.bg_card(is_dark),
        )

    def _render_output_panel(self) -> None:
        is_dark = self._is_dark()
        sample_src = self.queue_items[0].source_path if self.queue_items else "contract_q4.pdf"
        try:
            preview_name = format_batch_output_filename(
                sample_src,
                template=self.naming_template,
                index=1,
                preset_name=self.selected_preset,
                now=datetime.now(),
            )
        except Exception as err:
            preview_name = f"Invalid template: {err}"

        preset_options = [ft.dropdown.Option(tpl, label) for tpl, label in self.NAMING_PRESETS]
        preset_value = (
            self.naming_template
            if any(tpl == self.naming_template for tpl, _ in self.NAMING_PRESETS)
            else None
        )

        cpu_count = os.cpu_count() or 2
        worker_choices = sorted({1, 2, min(4, cpu_count), cpu_count, self.max_workers})

        self._output_host.content = ft.Container(
            content=ft.Column(
                [
                    ft.Text("3. Output Routing & Concurrency", size=13, weight=ft.FontWeight.W_700, color=ThemeTokens.text_primary(is_dark)),
                    ft.Row(
                        [
                            ft.Icon(ft.Icons.FOLDER_OUTLINED, size=18, color=ThemeTokens.ACCENT_PRIMARY),
                            ft.Column(
                                [
                                    ft.Text("Output Directory", size=10, color=ThemeTokens.text_muted(is_dark)),
                                    ft.Text(
                                        self.batch_output_dir,
                                        size=12,
                                        weight=ft.FontWeight.W_600,
                                        color=ThemeTokens.text_primary(is_dark),
                                        overflow=ft.TextOverflow.ELLIPSIS,
                                    ),
                                ],
                                spacing=1,
                                expand=True,
                            ),
                            ft.OutlinedButton(
                                "Choose Folder",
                                icon=ft.Icons.FOLDER_OPEN,
                                disabled=self.is_running,
                                on_click=lambda e: self.trigger_pick_output_dir(),
                            ),
                            ft.OutlinedButton(
                                "Open Output Directory",
                                icon=ft.Icons.OPEN_IN_NEW,
                                on_click=lambda e: open_folder(self.batch_output_dir),
                            ),
                        ],
                        spacing=10,
                        wrap=True,
                    ),
                    ft.Row(
                        [
                            ft.Dropdown(
                                label="Naming Preset",
                                value=preset_value,
                                hint_text="Custom template",
                                dense=True,
                                width=270,
                                options=preset_options,
                                on_select=lambda e: self.set_naming_template(e.control.value),
                            ),
                            ft.TextField(
                                label="Naming Pattern ({original_name}, {date}, {time}, {index}, {preset})",
                                value=self.naming_template,
                                dense=True,
                                expand=True,
                                on_change=lambda e: self.set_naming_template(e.control.value),
                            ),
                        ],
                        spacing=10,
                        wrap=True,
                    ),
                    ft.Row(
                        [
                            ft.Text(f"Filename Preview: {preview_name}", size=11, color=ThemeTokens.ACCENT_SUCCESS, expand=True),
                            ft.Switch(
                                label="Overwrite Existing",
                                value=self.overwrite_existing,
                                disabled=self.is_running,
                                on_change=lambda e: setattr(self, "overwrite_existing", bool(e.control.value)),
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                    ft.Row(
                        [
                            ft.Dropdown(
                                label="Worker Pool Size",
                                value=str(self.max_workers),
                                dense=True,
                                width=170,
                                options=[
                                    ft.dropdown.Option(str(w), f"{w} Worker{'s' if w != 1 else ''}" + (" (All Cores)" if w == cpu_count else ""))
                                    for w in worker_choices
                                ],
                                on_select=lambda e: (
                                    setattr(self, "max_workers", int(e.control.value)),
                                    self._render_metrics_strip(),
                                    self._safe_page_update(),
                                ),
                            ),
                            ft.Switch(
                                label="Multi-Core Process Pool",
                                value=self.use_processes,
                                disabled=self.is_running,
                                on_change=lambda e: (
                                    setattr(self, "use_processes", bool(e.control.value)),
                                    self._render_metrics_strip(),
                                    self._safe_page_update(),
                                ),
                            ),
                        ],
                        spacing=14,
                        wrap=True,
                    ),
                ],
                spacing=10,
            ),
            padding=12,
            border_radius=ThemeTokens.RADIUS_MD,
            border=ft.Border.all(1, ThemeTokens.border_muted(is_dark)),
            bgcolor=ThemeTokens.bg_card(is_dark),
        )

    def _render_execution_panel(self) -> None:
        is_dark = self._is_dark()
        has_enabled_steps = any(s.enabled for s in self.recipe_steps)
        can_run = bool(self.queue_items and has_enabled_steps and not self.is_running)

        self._batch_progress_bar.value = self.batch_progress_value
        self._batch_progress_text.value = self.batch_progress_label
        self._batch_progress_text.color = ThemeTokens.text_secondary(is_dark)

        self._execution_host.content = ft.Container(
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Column(
                                [
                                    ft.Text("4. Batch Execution Progress", size=13, weight=ft.FontWeight.W_700, color=ThemeTokens.text_primary(is_dark)),
                                    self._batch_progress_text,
                                ],
                                spacing=2,
                                expand=True,
                            ),
                            ft.OutlinedButton(
                                "Cancel",
                                icon=ft.Icons.STOP_CIRCLE_OUTLINED,
                                disabled=not self.is_running,
                                on_click=lambda e: self.cancel_batch(),
                            ),
                            ft.FilledButton(
                                f"Run Batch ({len(self.queue_items)} files)",
                                icon=ft.Icons.PLAY_ARROW,
                                disabled=not can_run,
                                on_click=lambda e: self._trigger_run_batch(),
                                style=ft.ButtonStyle(
                                    bgcolor=ThemeTokens.ACCENT_PRIMARY,
                                    color=ft.Colors.WHITE,
                                    shape=ft.RoundedRectangleBorder(radius=ThemeTokens.RADIUS_SM),
                                ),
                            ),
                        ],
                        spacing=10,
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                    self._batch_progress_bar,
                ],
                spacing=8,
            ),
            padding=12,
            border_radius=ThemeTokens.RADIUS_MD,
            border=ft.Border.all(1, ThemeTokens.ACCENT_CYAN if self.is_running else ThemeTokens.border_muted(is_dark)),
            bgcolor=ThemeTokens.bg_card(is_dark),
        )

    def _render_summary_panel(self) -> None:
        is_dark = self._is_dark()
        if not self.last_batch_report:
            self._summary_host.visible = False
            return

        report = self.last_batch_report
        self._summary_host.visible = True
        savings_bytes = int(report.get("bytes_saved", 0))
        savings_pct = float(report.get("savings_pct", 0.0))
        delta_text = (
            f"Saved {_format_bytes(savings_bytes)} ({savings_pct:.1f}%)"
            if savings_bytes >= 0
            else f"+{_format_bytes(abs(savings_bytes))}"
        )

        self._summary_host.content = ft.Container(
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Row(
                                [
                                    ft.Icon(ft.Icons.SUMMARIZE_OUTLINED, size=18, color=ThemeTokens.ACCENT_SUCCESS),
                                    ft.Text("Post-Batch Summary Log", size=13, weight=ft.FontWeight.W_700, color=ThemeTokens.text_primary(is_dark)),
                                ],
                                spacing=6,
                            ),
                            ft.Row(
                                [
                                    make_badge(f"{report['succeeded']} Succeeded", ThemeTokens.ACCENT_SUCCESS, ft.Colors.WHITE),
                                    make_badge(
                                        f"{report['failed']} Failed",
                                        ThemeTokens.ACCENT_DANGER if report["failed"] else ThemeTokens.bg_hover(is_dark),
                                        ft.Colors.WHITE if report["failed"] else ThemeTokens.text_muted(is_dark),
                                    ),
                                    make_badge(delta_text, ThemeTokens.bg_hover(is_dark), ThemeTokens.ACCENT_PRIMARY),
                                    ft.FilledButton(
                                        "Open Output Directory",
                                        icon=ft.Icons.FOLDER_OPEN,
                                        on_click=lambda e, p=report["output_dir"]: open_folder(p),
                                        style=ft.ButtonStyle(
                                            bgcolor=ThemeTokens.ACCENT_SUCCESS,
                                            color=ft.Colors.WHITE,
                                            shape=ft.RoundedRectangleBorder(radius=ThemeTokens.RADIUS_SM),
                                        ),
                                    ),
                                ],
                                spacing=6,
                                wrap=True,
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        wrap=True,
                    ),
                    ft.Container(
                        content=ft.Column(
                            [
                                ft.Text(
                                    report.get("summary_log", ""),
                                    size=11,
                                    selectable=True,
                                    color=ThemeTokens.text_secondary(is_dark),
                                    font_family="monospace",
                                )
                            ],
                            scroll=ft.ScrollMode.AUTO,
                        ),
                        height=180,
                        padding=10,
                        border_radius=ThemeTokens.RADIUS_SM,
                        border=ft.Border.all(1, ThemeTokens.border_muted(is_dark)),
                        bgcolor=ThemeTokens.bg_surface(is_dark),
                    ),
                ],
                spacing=8,
            ),
            padding=12,
            border_radius=ThemeTokens.RADIUS_MD,
            border=ft.Border.all(1, ThemeTokens.ACCENT_SUCCESS if report["failed"] == 0 else ThemeTokens.ACCENT_WARNING),
            bgcolor=ThemeTokens.bg_card(is_dark),
        )

    def build_ui(self) -> ft.Control:
        is_dark = self._is_dark()
        self._refresh_all_panels()

        header = ft.Row(
            [
                ft.Column(
                    [
                        ft.Text(
                            "Batch Automation & Multi-File Pipeline",
                            size=16,
                            weight=ft.FontWeight.W_700,
                            color=ThemeTokens.text_primary(is_dark),
                        ),
                        ft.Text(
                            "Queue folders or multiple PDFs, chain reusable recipes, and process locally across CPU cores",
                            size=12,
                            color=ThemeTokens.text_secondary(is_dark),
                        ),
                    ],
                    spacing=2,
                    expand=True,
                ),
                self._header_badge_slot,
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        )

        return ft.Column(
            [
                header,
                ft.Divider(height=1, color=ThemeTokens.border(is_dark)),
                self._metrics_strip,
                self._feedback_container,
                self._queue_host,
                self._recipe_host,
                self._output_host,
                self._execution_host,
                self._summary_host,
            ],
            spacing=12,
            expand=True,
        )
