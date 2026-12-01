"""Document Diff & Visual Comparison workspace (Phase 9).

Operate Mode:
- Document comparison launcher with Version A (Baseline) & Version B (Revised) selectors
- Synchronized dual-pane scrolling and zoom controls (75% - 200%)
- Visual Pixel Diff mode: side-by-side Rose/Emerald change overlays and unified heatmap mode
- Textual Diff mode: token-level difflib highlighting + interactive Change Ledger sidebar
- Exportable multi-page Difference Report PDF saved to local output directory
"""

from __future__ import annotations

from collections.abc import Callable
import os
from pathlib import Path
import time

import flet as ft

from pdf_ops.core.app_state import AppState
from pdf_ops.core.pdf_engine import (
    DiffTextChange,
    PageDiffMetrics,
    compare_pdf_documents,
    compute_page_text_diff,
    compute_page_visual_diff,
    export_diff_report_pdf,
    inspect_pdf_pair,
)
from pdf_ops.core.theme import ThemeTokens, make_badge, padding_symmetric
from pdf_ops.core.utils import (
    generate_output_filename,
    open_folder,
    reset_progress,
    run_background,
    show_snackbar,
    update_progress,
)


class DocumentDiffView:
    """Phase 9 Document Diff & Visual Comparison workspace."""

    ZOOM_LEVELS = (0.75, 1.0, 1.25, 1.5, 2.0)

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
        self.progress_bar = progress_bar
        self.progress_text = progress_text
        self.is_dark_supplier = is_dark_supplier

        # Selected files
        initial_file = getattr(app_state, "current_file", None)
        self.file_a: str | None = (
            initial_file
            if initial_file and os.path.exists(initial_file) and initial_file.lower().endswith(".pdf")
            else None
        )
        self.file_b: str | None = None

        # View & comparison parameters
        self.diff_mode: str = "visual"  # "visual" | "overlay" | "text"
        self.zoom_factor: float = 1.0
        self.sync_scroll: bool = True
        self.sensitivity: int = 18
        self.current_page_index: int = 0
        self.max_pages: int = 0
        self.ledger_filter: str = "all"  # "all" | "added" | "deleted" | "modified"
        self.current_page_only: bool = False
        self.active_change_id: int | None = None

        # Cached analysis results
        self.pair_meta: dict | None = None
        self.comparison: dict | None = None
        self.page_visual: dict | None = None
        self.page_text: dict | None = None
        self.last_report: dict | None = None
        self.is_processing: bool = False

        # Scroll synchronization state
        self._syncing_scroll: bool = False
        self.scroll_offset_a: float = 0.0
        self.scroll_offset_b: float = 0.0
        self._pane_a_col: ft.Column | None = None
        self._pane_b_col: ft.Column | None = None

        # File pickers
        self.picker_a = ft.FilePicker()
        self.picker_b = ft.FilePicker()
        try:
            self.page.services.append(self.picker_a)
            self.page.services.append(self.picker_b)
        except Exception:
            pass

        self._build_controls()
        if self.file_a and self.file_b:
            self.run_comparison()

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
        self._launcher_host = ft.Container()
        self._toolbar_host = ft.Container()
        self._metrics_strip = ft.Row(spacing=8, wrap=True)
        self._feedback_container = ft.Container(visible=False)
        self._viewport_host = ft.Container()
        self._ledger_host = ft.Container()
        self._export_bar_host = ft.Container()

    # -------------------------------------------------------------------------
    # Document Selection & Reactive AppState Sync
    # -------------------------------------------------------------------------

    def set_current_file(self, file_path: str | None) -> None:
        """Sync File A (baseline) when a PDF is loaded via the main workspace."""
        if not file_path:
            return
        if not os.path.exists(file_path) or not file_path.lower().endswith(".pdf"):
            return
        if self.file_a == file_path:
            return
        self.set_file_a(file_path, auto_compare=bool(self.file_b))

    def set_file_a(self, file_path: str | None, auto_compare: bool = True) -> None:
        self.file_a = str(Path(file_path)) if file_path else None
        self.current_page_index = 0
        self.active_change_id = None
        self._feedback_container.visible = False
        if auto_compare and self.file_a and self.file_b:
            self.run_comparison()
        else:
            self.comparison = None
            self.page_visual = None
            self.page_text = None
            self._update_pair_meta_only()
            self._refresh_all_panels()
            self._safe_page_update()

    def set_file_b(self, file_path: str | None, auto_compare: bool = True) -> None:
        self.file_b = str(Path(file_path)) if file_path else None
        self.current_page_index = 0
        self.active_change_id = None
        self._feedback_container.visible = False
        if auto_compare and self.file_a and self.file_b:
            self.run_comparison()
        else:
            self.comparison = None
            self.page_visual = None
            self.page_text = None
            self._update_pair_meta_only()
            self._refresh_all_panels()
            self._safe_page_update()

    def swap_files(self) -> None:
        """Swap Version A and Version B revisions."""
        self.file_a, self.file_b = self.file_b, self.file_a
        self.current_page_index = 0
        self.active_change_id = None
        if self.file_a and self.file_b:
            self.run_comparison()
        else:
            self._update_pair_meta_only()
            self._refresh_all_panels()
            self._safe_page_update()

    def _update_pair_meta_only(self) -> None:
        if self.file_a and self.file_b and os.path.exists(self.file_a) and os.path.exists(self.file_b):
            try:
                self.pair_meta = inspect_pdf_pair(self.file_a, self.file_b)
                self.max_pages = int(self.pair_meta.get("max_pages", 0))
            except Exception as err:
                self.pair_meta = None
                self.max_pages = 0
                self._show_feedback(f"Could not inspect PDF pair: {err}", "error")
        else:
            self.pair_meta = None
            self.max_pages = 0

    def trigger_pick_file(self, slot: str) -> None:
        """Launch native PDF picker for Version A or Version B."""
        picker = self.picker_a if slot == "a" else self.picker_b
        title = "Select Version A (Baseline PDF)" if slot == "a" else "Select Version B (Revised PDF)"

        async def _pick():
            try:
                files = await picker.pick_files(
                    dialog_title=f"{title} — PDF-Ops",
                    file_type=ft.FilePickerFileType.CUSTOM,
                    allowed_extensions=["pdf"],
                    allow_multiple=False,
                )
                if files and files[0].path:
                    if slot == "a":
                        self.set_file_a(files[0].path, auto_compare=True)
                    else:
                        self.set_file_b(files[0].path, auto_compare=True)
            except Exception as err:
                show_snackbar(self.page, f"File picker error: {err}", "error")

        self.page.run_task(_pick)

    # -------------------------------------------------------------------------
    # Comparison Execution & Page Rendering
    # -------------------------------------------------------------------------

    def run_comparison(self) -> dict | None:
        """Execute full document comparison and render the active page diffs."""
        if not self.file_a or not self.file_b:
            self._show_feedback("Select both Version A and Version B PDFs to compare.", "warning")
            self._refresh_all_panels()
            self._safe_page_update()
            return None

        try:
            self.comparison = compare_pdf_documents(
                self.file_a,
                self.file_b,
                dpi=96,
                sensitivity=self.sensitivity,
            )
            self.pair_meta = self.comparison["meta"]
            self.max_pages = int(self.pair_meta["max_pages"])
            self.current_page_index = max(0, min(self.current_page_index, max(self.max_pages - 1, 0)))
            self._refresh_current_page_diffs()
            self._feedback_container.visible = False
        except Exception as err:
            self.comparison = None
            self.page_visual = None
            self.page_text = None
            self._show_feedback(f"Comparison failed: {err}", "error")

        self._refresh_all_panels()
        self._safe_page_update()
        return self.comparison

    def _refresh_current_page_diffs(self) -> None:
        if not self.file_a or not self.file_b or self.max_pages < 1:
            self.page_visual = None
            self.page_text = None
            return
        self.page_visual = compute_page_visual_diff(
            self.file_a,
            self.file_b,
            page_index=self.current_page_index,
            dpi=110,
            sensitivity=self.sensitivity,
            max_width=460,
            max_height=620,
        )
        self.page_text = compute_page_text_diff(
            self.file_a,
            self.file_b,
            page_index=self.current_page_index,
        )

    # -------------------------------------------------------------------------
    # Mode, Zoom, Sensitivity, Scroll Sync & Navigation Controls
    # -------------------------------------------------------------------------

    def set_diff_mode(self, mode: str) -> None:
        if mode not in ("visual", "overlay", "text") or mode == self.diff_mode:
            return
        self.diff_mode = mode
        self._refresh_all_panels()
        self._safe_page_update()

    def adjust_zoom(self, delta: float) -> None:
        target = round(max(0.5, min(2.25, self.zoom_factor + delta)), 2)
        if target == self.zoom_factor:
            return
        self.zoom_factor = target
        self._render_toolbar()
        self._render_viewport()
        self._safe_page_update()

    def set_zoom(self, factor: float) -> None:
        target = round(max(0.5, min(2.25, float(factor))), 2)
        if target == self.zoom_factor:
            return
        self.zoom_factor = target
        self._render_toolbar()
        self._render_viewport()
        self._safe_page_update()

    def set_sensitivity(self, sensitivity: int) -> None:
        val = max(4, min(60, int(sensitivity)))
        if val == self.sensitivity:
            return
        self.sensitivity = val
        if self.file_a and self.file_b:
            self.run_comparison()
        else:
            self._render_toolbar()
            self._safe_page_update()

    def toggle_sync_scroll(self, enabled: bool) -> None:
        self.sync_scroll = bool(enabled)
        self._render_toolbar()
        self._safe_page_update()

    def change_page(self, delta: int) -> None:
        if self.max_pages < 1:
            return
        target = max(0, min(self.current_page_index + delta, self.max_pages - 1))
        if target == self.current_page_index:
            return
        self.current_page_index = target
        self.scroll_offset_a = 0.0
        self.scroll_offset_b = 0.0
        try:
            self._refresh_current_page_diffs()
        except Exception as err:
            self._show_feedback(f"Failed to render page {target + 1}: {err}", "error")
        self._refresh_all_panels()
        self._safe_page_update()

    def jump_to_next_changed_page(self) -> int | None:
        """Jump to the next page that has visual or textual differences."""
        if not self.comparison:
            return None
        metrics: list[PageDiffMetrics] = self.comparison.get("page_metrics", [])
        if not metrics:
            return None

        n = len(metrics)
        for step in range(1, n + 1):
            idx = (self.current_page_index + step) % n
            if metrics[idx].status != "identical":
                if idx != self.current_page_index:
                    self.current_page_index = idx
                    self._refresh_current_page_diffs()
                    self._refresh_all_panels()
                    self._safe_page_update()
                return idx

        self._show_feedback("All pages are identical between Version A and Version B.", "success")
        self._safe_page_update()
        return None

    def focus_change(self, change: DiffTextChange) -> None:
        """Navigate to the page of a selected ledger change and highlight it."""
        self.active_change_id = change.change_id
        target_page = change.page_b if change.page_b is not None else (change.page_a or 0)
        if 0 <= target_page < self.max_pages and target_page != self.current_page_index:
            self.current_page_index = target_page
            self._refresh_current_page_diffs()
        if self.diff_mode != "text":
            self.diff_mode = "text"
        self._refresh_all_panels()
        self._safe_page_update()

    def set_ledger_filter(self, filter_kind: str) -> None:
        if filter_kind not in ("all", "added", "deleted", "modified"):
            return
        self.ledger_filter = filter_kind
        self._render_ledger()
        self._safe_page_update()

    def sync_scroll_offset(self, source_pane: str, pixels: float) -> None:
        """Synchronize scroll offset from one viewport pane to its sibling."""
        offset = max(0.0, float(pixels))
        if source_pane == "a":
            self.scroll_offset_a = offset
        else:
            self.scroll_offset_b = offset

        if not self.sync_scroll or self._syncing_scroll:
            return

        target_col = self._pane_b_col if source_pane == "a" else self._pane_a_col
        if source_pane == "a":
            self.scroll_offset_b = offset
        else:
            self.scroll_offset_a = offset

        if target_col is None:
            return

        self._syncing_scroll = True
        try:
            if getattr(target_col, "page", None) is not None and hasattr(self.page, "run_task"):
                self.page.run_task(target_col.scroll_to, offset=offset, duration=0)
        except Exception:
            pass
        finally:
            self._syncing_scroll = False

    def _on_pane_scroll(self, source_pane: str, e: ft.OnScrollEvent) -> None:
        self.sync_scroll_offset(source_pane, float(getattr(e, "pixels", 0.0) or 0.0))

    # -------------------------------------------------------------------------
    # Difference Report PDF Export
    # -------------------------------------------------------------------------

    def _trigger_export_report(self) -> None:
        if self.is_processing:
            return
        if not self.file_a or not self.file_b:
            show_snackbar(self.page, "Please select both Version A and Version B PDFs first.", "error")
            return

        self.is_processing = True
        self._render_export_bar()
        self._safe_page_update()

        def worker():
            self.export_report_pdf()

        run_background(self.page, worker)

    def export_report_pdf(self) -> dict | None:
        """Generate and save a multi-page Difference Report PDF."""
        if not self.file_a or not self.file_b:
            self._show_feedback("Select both Version A and Version B PDFs before exporting.", "error")
            return None

        out_name = generate_output_filename(self.file_a, "diff_report", ".pdf")
        out_path = str(Path(self.output_dir) / out_name)

        def on_progress(step: int, total: int, message: str):
            update_progress(self.progress_bar, self.progress_text, step / max(total, 1), message)

        try:
            update_progress(self.progress_bar, self.progress_text, 0.08, "Building comparison report...")
            report = export_diff_report_pdf(
                self.file_a,
                self.file_b,
                out_path,
                comparison=self.comparison,
                dpi=110,
                sensitivity=self.sensitivity,
                progress_callback=on_progress,
            )
            self.last_report = report
            update_progress(self.progress_bar, self.progress_text, 1.0, "Difference report exported!")
            time.sleep(0.15)
            reset_progress(self.progress_bar, self.progress_text)

            self._show_feedback(
                f"Exported Difference Report: {Path(out_path).name} "
                f"({report['report_pages']} pages • {report['summary_label']}).",
                "success",
                output_path=out_path,
            )
            try:
                show_snackbar(self.page, f"Saved {Path(out_path).name}", "success")
            except Exception:
                pass
            return report
        except Exception as err:
            reset_progress(self.progress_bar, self.progress_text)
            self._show_feedback(f"Report export failed: {err}", "error")
            return None
        finally:
            self.is_processing = False
            self._render_export_bar()
            self._safe_page_update()

    # -------------------------------------------------------------------------
    # UI Rendering
    # -------------------------------------------------------------------------

    def _show_feedback(self, message: str, level: str = "info", output_path: str | None = None) -> None:
        is_dark = self._is_dark()
        color_map = {
            "success": (ThemeTokens.ACCENT_SUCCESS, ft.Icons.CHECK_CIRCLE_OUTLINE),
            "error": (ThemeTokens.ACCENT_DANGER, ft.Icons.ERROR_OUTLINE),
            "warning": (ThemeTokens.ACCENT_WARNING, ft.Icons.WARNING_AMBER),
            "info": (ThemeTokens.ACCENT_PRIMARY, ft.Icons.INFO_OUTLINE),
        }
        accent, icon = color_map.get(level, color_map["info"])

        row_items: list[ft.Control] = [
            ft.Icon(icon, size=18, color=accent),
            ft.Text(message, size=12, color=ThemeTokens.text_primary(is_dark), expand=True),
        ]
        if output_path and os.path.exists(output_path):
            row_items.append(
                ft.OutlinedButton(
                    "Open Folder",
                    icon=ft.Icons.FOLDER_OPEN,
                    on_click=lambda e, p=str(Path(output_path).parent): open_folder(p),
                )
            )

        self._feedback_container.content = ft.Row(row_items, spacing=10, alignment=ft.MainAxisAlignment.SPACE_BETWEEN)
        self._feedback_container.padding = padding_symmetric(horizontal=12, vertical=8)
        self._feedback_container.border_radius = ThemeTokens.RADIUS_SM
        self._feedback_container.border = ft.Border.all(1, accent)
        self._feedback_container.bgcolor = ThemeTokens.bg_card(is_dark)
        self._feedback_container.visible = True

    def _refresh_all_panels(self) -> None:
        self._render_header_badge()
        self._render_launcher()
        self._render_toolbar()
        self._render_metrics_strip()
        self._render_viewport()
        self._render_ledger()
        self._render_export_bar()

    def _render_header_badge(self) -> None:
        is_dark = self._is_dark()
        self._header_badge_slot.controls.clear()

        if not self.file_a or not self.file_b:
            self._header_badge_slot.controls.append(
                make_badge("Select File A & File B", ThemeTokens.bg_hover(is_dark), ThemeTokens.text_muted(is_dark))
            )
            return

        if not self.comparison:
            self._header_badge_slot.controls.append(
                make_badge("Ready to Compare", ThemeTokens.ACCENT_PRIMARY, ThemeTokens.DARK_TEXT_PRIMARY, ft.Icons.COMPARE)
            )
            return

        total_changes = int(self.comparison.get("total_changes", 0))
        pages_changed = int(self.comparison.get("pages_changed", 0))
        if pages_changed == 0 and total_changes == 0:
            self._header_badge_slot.controls.append(
                make_badge("Documents Identical", ThemeTokens.ACCENT_SUCCESS, ThemeTokens.DARK_TEXT_PRIMARY, ft.Icons.VERIFIED)
            )
        else:
            self._header_badge_slot.controls.append(
                make_badge(
                    self.comparison.get("summary_label", f"{total_changes} changes"),
                    ThemeTokens.ACCENT_WARNING if total_changes else ThemeTokens.ACCENT_PRIMARY,
                    ThemeTokens.DARK_TEXT_PRIMARY,
                    ft.Icons.DIFFERENCE,
                )
            )

    def _build_file_slot_card(self, slot: str, path: str | None, accent: str, title: str) -> ft.Control:
        is_dark = self._is_dark()
        has_file = bool(path and os.path.exists(path))
        if has_file:
            p = Path(path)
            size_kb = p.stat().st_size / 1024.0
            pg_count = None
            if self.pair_meta:
                pg_count = self.pair_meta["page_count_a"] if slot == "a" else self.pair_meta["page_count_b"]
            meta_line = f"{size_kb:.1f} KB" + (f" • {pg_count} page{'s' if pg_count != 1 else ''}" if pg_count is not None else "")
            name_text = p.name
        else:
            name_text = f"No {title} selected"
            meta_line = "Click Browse to load a local PDF"

        return ft.Container(
            content=ft.Row(
                [
                    ft.Container(
                        width=4,
                        height=38,
                        border_radius=2,
                        bgcolor=accent if has_file else ThemeTokens.border_muted(is_dark),
                    ),
                    ft.Column(
                        [
                            ft.Row(
                                [
                                    make_badge(
                                        "VERSION A" if slot == "a" else "VERSION B",
                                        accent if has_file else ThemeTokens.bg_hover(is_dark),
                                        ft.Colors.WHITE if has_file else ThemeTokens.text_muted(is_dark),
                                    ),
                                    ft.Text(
                                        title,
                                        size=11,
                                        weight=ft.FontWeight.W_600,
                                        color=ThemeTokens.text_secondary(is_dark),
                                    ),
                                ],
                                spacing=6,
                            ),
                            ft.Text(
                                name_text,
                                size=12,
                                weight=ft.FontWeight.W_600,
                                color=ThemeTokens.text_primary(is_dark) if has_file else ThemeTokens.text_muted(is_dark),
                                overflow=ft.TextOverflow.ELLIPSIS,
                            ),
                            ft.Text(meta_line, size=10, color=ThemeTokens.text_muted(is_dark)),
                        ],
                        spacing=2,
                        expand=True,
                    ),
                    ft.OutlinedButton(
                        "Browse",
                        icon=ft.Icons.FOLDER_OPEN,
                        on_click=lambda e, s=slot: self.trigger_pick_file(s),
                    ),
                ],
                spacing=10,
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            padding=10,
            border_radius=ThemeTokens.RADIUS_SM,
            border=ft.Border.all(1, accent if has_file else ThemeTokens.border_muted(is_dark)),
            bgcolor=ThemeTokens.bg_surface(is_dark),
            expand=True,
        )

    def _render_launcher(self) -> None:
        is_dark = self._is_dark()
        card_a = self._build_file_slot_card("a", self.file_a, ThemeTokens.ACCENT_DANGER, "Baseline Revision")
        card_b = self._build_file_slot_card("b", self.file_b, ThemeTokens.ACCENT_SUCCESS, "Revised Document")

        can_compare = bool(self.file_a and self.file_b and os.path.exists(self.file_a) and os.path.exists(self.file_b))
        action_col = ft.Row(
            [
                ft.IconButton(
                    ft.Icons.SWAP_HORIZ,
                    tooltip="Swap Version A and Version B",
                    disabled=not (self.file_a or self.file_b),
                    on_click=lambda e: self.swap_files(),
                ),
                ft.FilledButton(
                    "Compare Revisions",
                    icon=ft.Icons.COMPARE,
                    disabled=not can_compare,
                    on_click=lambda e: self.run_comparison(),
                    style=ft.ButtonStyle(
                        bgcolor=ThemeTokens.ACCENT_PRIMARY,
                        color=ft.Colors.WHITE,
                        shape=ft.RoundedRectangleBorder(radius=ThemeTokens.RADIUS_SM),
                    ),
                ),
            ],
            spacing=6,
            alignment=ft.MainAxisAlignment.END,
        )

        self._launcher_host.content = ft.Container(
            content=ft.Column(
                [
                    ft.ResponsiveRow(
                        [
                            ft.Container(card_a, col={"sm": 12, "md": 6}),
                            ft.Container(card_b, col={"sm": 12, "md": 6}),
                        ],
                        spacing=10,
                        run_spacing=10,
                    ),
                    action_col,
                ],
                spacing=8,
            ),
            padding=12,
            border_radius=ThemeTokens.RADIUS_MD,
            border=ft.Border.all(1, ThemeTokens.border_muted(is_dark)),
            bgcolor=ThemeTokens.bg_card(is_dark),
        )

    def _render_toolbar(self) -> None:
        is_dark = self._is_dark()
        has_comp = bool(self.comparison and self.max_pages > 0)

        mode_btn = ft.SegmentedButton(
            selected=[self.diff_mode],
            allow_empty_selection=False,
            allow_multiple_selection=False,
            on_change=lambda e: self.set_diff_mode(next(iter(e.control.selected), "visual")),
            segments=[
                ft.Segment(value="visual", label=ft.Text("Visual Diff", size=11), icon=ft.Icon(ft.Icons.VIEW_COLUMN, size=15)),
                ft.Segment(value="overlay", label=ft.Text("Heatmap", size=11), icon=ft.Icon(ft.Icons.LAYERS, size=15)),
                ft.Segment(value="text", label=ft.Text("Text Diff", size=11), icon=ft.Icon(ft.Icons.TEXT_FIELDS, size=15)),
            ],
        )

        page_controls = ft.Row(
            [
                ft.IconButton(
                    ft.Icons.CHEVRON_LEFT,
                    icon_size=18,
                    disabled=not has_comp or self.current_page_index <= 0,
                    on_click=lambda e: self.change_page(-1),
                    tooltip="Previous Page",
                ),
                ft.Text(
                    f"Page {self.current_page_index + 1} / {max(self.max_pages, 1)}" if has_comp else "Page —",
                    size=12,
                    weight=ft.FontWeight.W_600,
                    color=ThemeTokens.text_primary(is_dark),
                ),
                ft.IconButton(
                    ft.Icons.CHEVRON_RIGHT,
                    icon_size=18,
                    disabled=not has_comp or self.current_page_index >= self.max_pages - 1,
                    on_click=lambda e: self.change_page(1),
                    tooltip="Next Page",
                ),
                ft.OutlinedButton(
                    "Next Diff",
                    icon=ft.Icons.SKIP_NEXT,
                    disabled=not has_comp,
                    on_click=lambda e: self.jump_to_next_changed_page(),
                    tooltip="Jump to next page with changes",
                ),
            ],
            spacing=4,
        )

        zoom_controls = ft.Row(
            [
                ft.IconButton(
                    ft.Icons.ZOOM_OUT,
                    icon_size=17,
                    disabled=self.zoom_factor <= 0.5,
                    on_click=lambda e: self.adjust_zoom(-0.25),
                    tooltip="Zoom Out",
                ),
                ft.Text(
                    f"{int(round(self.zoom_factor * 100))}%",
                    size=11,
                    weight=ft.FontWeight.W_600,
                    color=ThemeTokens.text_secondary(is_dark),
                ),
                ft.IconButton(
                    ft.Icons.ZOOM_IN,
                    icon_size=17,
                    disabled=self.zoom_factor >= 2.25,
                    on_click=lambda e: self.adjust_zoom(0.25),
                    tooltip="Zoom In",
                ),
                ft.Switch(
                    label="Sync Scroll",
                    value=self.sync_scroll,
                    on_change=lambda e: self.toggle_sync_scroll(bool(e.control.value)),
                ),
            ],
            spacing=4,
        )

        self._toolbar_host.content = ft.Container(
            content=ft.Row(
                [
                    mode_btn,
                    page_controls,
                    zoom_controls,
                ],
                spacing=12,
                wrap=True,
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            padding=padding_symmetric(horizontal=12, vertical=8),
            border_radius=ThemeTokens.RADIUS_MD,
            border=ft.Border.all(1, ThemeTokens.border_muted(is_dark)),
            bgcolor=ThemeTokens.bg_card(is_dark),
        )

    def _render_metrics_strip(self) -> None:
        is_dark = self._is_dark()
        self._metrics_strip.controls.clear()
        if not self.comparison:
            return

        add_cnt = int(self.comparison["total_additions"])
        del_cnt = int(self.comparison["total_deletions"])
        mod_cnt = int(self.comparison["total_modifications"])
        pg_chg = int(self.comparison["pages_changed"])
        max_pg = int(self.pair_meta["max_pages"])
        avg_pct = float(self.comparison["avg_pixel_diff_ratio"]) * 100.0

        self._metrics_strip.controls.extend(
            [
                make_badge(
                    f"+{add_cnt} Addition{'s' if add_cnt != 1 else ''}",
                    ThemeTokens.ACCENT_SUCCESS_BG_DARK if is_dark else ThemeTokens.ACCENT_SUCCESS_BG_LIGHT,
                    ThemeTokens.ACCENT_SUCCESS,
                    ft.Icons.ADD_CIRCLE_OUTLINE,
                ),
                make_badge(
                    f"-{del_cnt} Deletion{'s' if del_cnt != 1 else ''}",
                    ThemeTokens.ACCENT_DANGER_BG_DARK if is_dark else ThemeTokens.ACCENT_DANGER_BG_LIGHT,
                    ThemeTokens.ACCENT_DANGER,
                    ft.Icons.REMOVE_CIRCLE_OUTLINE,
                ),
                make_badge(
                    f"~{mod_cnt} Modified",
                    ThemeTokens.ACCENT_WARNING_BG_DARK if is_dark else ThemeTokens.ACCENT_WARNING_BG_LIGHT,
                    ThemeTokens.ACCENT_WARNING,
                    ft.Icons.EDIT,
                ),
                make_badge(
                    f"{pg_chg}/{max_pg} Pages Changed",
                    ThemeTokens.bg_card(is_dark),
                    ThemeTokens.text_primary(is_dark),
                    ft.Icons.FIND_IN_PAGE,
                ),
                make_badge(
                    f"Visual Delta: {avg_pct:.2f}%",
                    ThemeTokens.bg_card(is_dark),
                    ThemeTokens.ACCENT_CYAN,
                    ft.Icons.GRADIENT,
                ),
            ]
        )

    def _build_text_overlay_stack(
        self,
        png_bytes: bytes,
        width: float,
        height: float,
        highlights: list[dict],
        pane: str,
    ) -> ft.Control:
        stack_children: list[ft.Control] = [
            ft.Image(
                src=png_bytes,
                width=width,
                height=height,
                fit=ft.BoxFit.CONTAIN,
            )
        ]

        for hl in highlights:
            nx, ny, nw, nh = hl["norm_rect"]
            ctype = hl["change_type"]
            is_active = hl["change_id"] == self.active_change_id
            if ctype == "added":
                border_col = ThemeTokens.ACCENT_SUCCESS
                fill_col = "#10B98144" if is_active else "#10B98126"
            elif ctype == "deleted":
                border_col = ThemeTokens.ACCENT_DANGER
                fill_col = "#EF444444" if is_active else "#EF444426"
            else:
                border_col = ThemeTokens.ACCENT_WARNING
                fill_col = "#F59E0B44" if is_active else "#F59E0B26"

            stack_children.append(
                ft.Container(
                    left=nx * width,
                    top=ny * height,
                    width=max(10.0, nw * width),
                    height=max(10.0, nh * height),
                    border=ft.Border.all(2.0 if is_active else 1.0, border_col),
                    bgcolor=fill_col,
                    border_radius=2,
                    tooltip=f"#{hl['change_id']} {hl['snippet']}",
                )
            )

        return ft.Stack(stack_children, width=width, height=height)

    def _render_viewport(self) -> None:
        is_dark = self._is_dark()
        self._pane_a_col = None
        self._pane_b_col = None

        if not self.file_a or not self.file_b or not self.page_visual:
            self._viewport_host.content = ft.Container(
                content=ft.Column(
                    [
                        ft.Icon(ft.Icons.COMPARE_OUTLINED, size=44, color=ThemeTokens.text_muted(is_dark)),
                        ft.Text(
                            "Load Two PDF Revisions to Compare",
                            size=14,
                            weight=ft.FontWeight.W_600,
                            color=ThemeTokens.text_secondary(is_dark),
                        ),
                        ft.Text(
                            "Choose Version A (Baseline) and Version B (Revised) above. Side-by-side pixel heatmaps and token-level text diffs run 100% offline.",
                            size=11,
                            color=ThemeTokens.text_muted(is_dark),
                            text_align=ft.TextAlign.CENTER,
                        ),
                    ],
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    alignment=ft.MainAxisAlignment.CENTER,
                    spacing=8,
                ),
                height=440,
                alignment=ft.Alignment.CENTER,
                border_radius=ThemeTokens.RADIUS_MD,
                border=ft.Border.all(1, ThemeTokens.border_muted(is_dark)),
                bgcolor=ThemeTokens.bg_card(is_dark),
                padding=24,
            )
            return

        vis = self.page_visual
        cw = float(vis["canvas_width"]) * self.zoom_factor
        ch = float(vis["canvas_height"]) * self.zoom_factor
        delta_pct = float(vis["pixel_diff_ratio"]) * 100.0
        regions = int(vis["visual_regions_count"])

        if self.diff_mode == "overlay":
            overlay_col = ft.Column(
                [
                    ft.Row(
                        [
                            make_badge("Unified Heatmap", ThemeTokens.ACCENT_PRIMARY, ft.Colors.WHITE),
                            make_badge("Rose = Removed", ThemeTokens.ACCENT_DANGER, ft.Colors.WHITE),
                            make_badge("Emerald = Added", ThemeTokens.ACCENT_SUCCESS, ft.Colors.WHITE),
                            make_badge("Amber = Modified", ThemeTokens.ACCENT_WARNING, ft.Colors.WHITE),
                            ft.Container(expand=True),
                            ft.Text(
                                f"{delta_pct:.2f}% delta • {regions} region{'s' if regions != 1 else ''}",
                                size=11,
                                color=ThemeTokens.text_secondary(is_dark),
                            ),
                        ],
                        spacing=6,
                        wrap=True,
                    ),
                    ft.Container(
                        content=ft.Column(
                            [
                                ft.Image(
                                    src=vis["png_overlay_bytes"],
                                    width=cw,
                                    height=ch,
                                    fit=ft.BoxFit.CONTAIN,
                                )
                            ],
                            scroll=ft.ScrollMode.AUTO,
                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        height=440,
                        alignment=ft.Alignment.CENTER,
                        border_radius=ThemeTokens.RADIUS_SM,
                        bgcolor=ThemeTokens.bg_surface(is_dark),
                        border=ft.Border.all(1, ThemeTokens.border(is_dark)),
                        padding=8,
                    ),
                ],
                spacing=8,
            )
            self._viewport_host.content = ft.Container(
                content=overlay_col,
                padding=12,
                border_radius=ThemeTokens.RADIUS_MD,
                border=ft.Border.all(1, ThemeTokens.border_muted(is_dark)),
                bgcolor=ThemeTokens.bg_card(is_dark),
            )
            return

        if self.diff_mode == "text" and self.page_text:
            content_a = self._build_text_overlay_stack(
                vis["png_a_raw_bytes"],
                cw,
                ch,
                self.page_text.get("highlights_a", []),
                "a",
            )
            content_b = self._build_text_overlay_stack(
                vis["png_b_raw_bytes"],
                cw,
                ch,
                self.page_text.get("highlights_b", []),
                "b",
            )
            mode_caption = "Text Token Highlights (Rose = Deleted, Emerald = Added, Amber = Replaced)"
        else:
            content_a = ft.Image(src=vis["png_a_bytes"], width=cw, height=ch, fit=ft.BoxFit.CONTAIN)
            content_b = ft.Image(src=vis["png_b_bytes"], width=cw, height=ch, fit=ft.BoxFit.CONTAIN)
            mode_caption = f"Visual Pixel Delta: {delta_pct:.2f}% across {regions} region{'s' if regions != 1 else ''}"

        self._pane_a_col = ft.Column(
            [content_a],
            scroll=ft.ScrollMode.AUTO,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            on_scroll=lambda e: self._on_pane_scroll("a", e),
        )
        self._pane_b_col = ft.Column(
            [content_b],
            scroll=ft.ScrollMode.AUTO,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            on_scroll=lambda e: self._on_pane_scroll("b", e),
        )

        pane_a_box = ft.Container(
            content=ft.Column(
                [
                    ft.Row(
                        [
                            make_badge("Version A", ThemeTokens.ACCENT_DANGER, ft.Colors.WHITE),
                            ft.Text(
                                Path(self.file_a).name,
                                size=11,
                                weight=ft.FontWeight.W_600,
                                color=ThemeTokens.text_primary(is_dark),
                                expand=True,
                                overflow=ft.TextOverflow.ELLIPSIS,
                            ),
                            make_badge(
                                "Present" if vis.get("has_page_a") else "Missing Page",
                                ThemeTokens.bg_hover(is_dark) if vis.get("has_page_a") else ThemeTokens.ACCENT_DANGER,
                                ThemeTokens.text_secondary(is_dark) if vis.get("has_page_a") else ft.Colors.WHITE,
                            ),
                        ],
                        spacing=6,
                    ),
                    ft.Container(
                        content=self._pane_a_col,
                        height=420,
                        bgcolor=ThemeTokens.bg_surface(is_dark),
                        border_radius=ThemeTokens.RADIUS_SM,
                        border=ft.Border.all(1, ThemeTokens.border(is_dark)),
                        padding=6,
                        alignment=ft.Alignment.TOP_CENTER,
                    ),
                ],
                spacing=6,
            ),
            col={"sm": 12, "md": 6},
        )

        pane_b_box = ft.Container(
            content=ft.Column(
                [
                    ft.Row(
                        [
                            make_badge("Version B", ThemeTokens.ACCENT_SUCCESS, ft.Colors.WHITE),
                            ft.Text(
                                Path(self.file_b).name,
                                size=11,
                                weight=ft.FontWeight.W_600,
                                color=ThemeTokens.text_primary(is_dark),
                                expand=True,
                                overflow=ft.TextOverflow.ELLIPSIS,
                            ),
                            make_badge(
                                "Present" if vis.get("has_page_b") else "Missing Page",
                                ThemeTokens.bg_hover(is_dark) if vis.get("has_page_b") else ThemeTokens.ACCENT_WARNING,
                                ThemeTokens.text_secondary(is_dark) if vis.get("has_page_b") else ft.Colors.WHITE,
                            ),
                        ],
                        spacing=6,
                    ),
                    ft.Container(
                        content=self._pane_b_col,
                        height=420,
                        bgcolor=ThemeTokens.bg_surface(is_dark),
                        border_radius=ThemeTokens.RADIUS_SM,
                        border=ft.Border.all(1, ThemeTokens.border(is_dark)),
                        padding=6,
                        alignment=ft.Alignment.TOP_CENTER,
                    ),
                ],
                spacing=6,
            ),
            col={"sm": 12, "md": 6},
        )

        self._viewport_host.content = ft.Container(
            content=ft.Column(
                [
                    ft.ResponsiveRow([pane_a_box, pane_b_box], spacing=10, run_spacing=10),
                    ft.Text(mode_caption, size=10, color=ThemeTokens.text_muted(is_dark)),
                ],
                spacing=8,
            ),
            padding=12,
            border_radius=ThemeTokens.RADIUS_MD,
            border=ft.Border.all(1, ThemeTokens.border_muted(is_dark)),
            bgcolor=ThemeTokens.bg_card(is_dark),
        )

    def _render_ledger(self) -> None:
        is_dark = self._is_dark()
        if not self.comparison:
            self._ledger_host.content = ft.Container(
                content=ft.Column(
                    [
                        ft.Text("Change Ledger", size=14, weight=ft.FontWeight.W_700, color=ThemeTokens.text_primary(is_dark)),
                        ft.Text(
                            "Additions, deletions, and modifications will appear here once two PDFs are compared.",
                            size=11,
                            color=ThemeTokens.text_muted(is_dark),
                        ),
                    ],
                    spacing=6,
                ),
                padding=14,
                border_radius=ThemeTokens.RADIUS_MD,
                border=ft.Border.all(1, ThemeTokens.border_muted(is_dark)),
                bgcolor=ThemeTokens.bg_card(is_dark),
            )
            return

        changes: list[DiffTextChange] = self.comparison.get("changes", [])
        filtered: list[DiffTextChange] = []
        for ch in changes:
            if self.ledger_filter != "all" and ch.change_type != self.ledger_filter:
                continue
            if self.current_page_only:
                p_ref = ch.page_b if ch.page_b is not None else ch.page_a
                if p_ref != self.current_page_index:
                    continue
            filtered.append(ch)

        filter_chips = ft.Row(
            [
                ft.TextButton(
                    "All",
                    on_click=lambda e: self.set_ledger_filter("all"),
                    style=ft.ButtonStyle(
                        color=ThemeTokens.ACCENT_PRIMARY if self.ledger_filter == "all" else ThemeTokens.text_muted(is_dark)
                    ),
                ),
                ft.TextButton(
                    "Added",
                    on_click=lambda e: self.set_ledger_filter("added"),
                    style=ft.ButtonStyle(
                        color=ThemeTokens.ACCENT_SUCCESS if self.ledger_filter == "added" else ThemeTokens.text_muted(is_dark)
                    ),
                ),
                ft.TextButton(
                    "Deleted",
                    on_click=lambda e: self.set_ledger_filter("deleted"),
                    style=ft.ButtonStyle(
                        color=ThemeTokens.ACCENT_DANGER if self.ledger_filter == "deleted" else ThemeTokens.text_muted(is_dark)
                    ),
                ),
                ft.TextButton(
                    "Modified",
                    on_click=lambda e: self.set_ledger_filter("modified"),
                    style=ft.ButtonStyle(
                        color=ThemeTokens.ACCENT_WARNING if self.ledger_filter == "modified" else ThemeTokens.text_muted(is_dark)
                    ),
                ),
            ],
            spacing=2,
            wrap=True,
        )

        ledger_cards: list[ft.Control] = []
        for ch in filtered:
            is_active = ch.change_id == self.active_change_id
            if ch.change_type == "added":
                badge_bg = ThemeTokens.ACCENT_SUCCESS
                label = "ADDED"
            elif ch.change_type == "deleted":
                badge_bg = ThemeTokens.ACCENT_DANGER
                label = "DELETED"
            else:
                badge_bg = ThemeTokens.ACCENT_WARNING
                label = "MODIFIED"

            pg_num = (ch.page_b if ch.page_b is not None else (ch.page_a or 0)) + 1
            detail_controls: list[ft.Control] = [
                ft.Row(
                    [
                        make_badge(f"#{ch.change_id}", ThemeTokens.bg_hover(is_dark), ThemeTokens.text_secondary(is_dark)),
                        make_badge(label, badge_bg, ft.Colors.WHITE),
                        make_badge(f"P.{pg_num}", ThemeTokens.bg_card(is_dark), ThemeTokens.text_muted(is_dark)),
                    ],
                    spacing=4,
                )
            ]
            if ch.text_a:
                detail_controls.append(
                    ft.Text(
                        f"- {ch.text_a}",
                        size=11,
                        color=ThemeTokens.ACCENT_DANGER,
                        max_lines=2,
                        overflow=ft.TextOverflow.ELLIPSIS,
                    )
                )
            if ch.text_b:
                detail_controls.append(
                    ft.Text(
                        f"+ {ch.text_b}",
                        size=11,
                        color=ThemeTokens.ACCENT_SUCCESS,
                        max_lines=2,
                        overflow=ft.TextOverflow.ELLIPSIS,
                    )
                )

            ledger_cards.append(
                ft.Container(
                    content=ft.Column(detail_controls, spacing=4),
                    padding=10,
                    border_radius=ThemeTokens.RADIUS_SM,
                    border=ft.Border.all(
                        1.5 if is_active else 1,
                        ThemeTokens.ACCENT_PRIMARY if is_active else ThemeTokens.border_muted(is_dark),
                    ),
                    bgcolor=ThemeTokens.bg_surface(is_dark),
                    on_click=lambda e, item=ch: self.focus_change(item),
                )
            )

        if not ledger_cards:
            ledger_cards.append(
                ft.Container(
                    content=ft.Text(
                        "No text changes match the active filter.",
                        size=12,
                        color=ThemeTokens.text_muted(is_dark),
                    ),
                    padding=16,
                    alignment=ft.Alignment.CENTER,
                )
            )

        self._ledger_host.content = ft.Container(
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Text("Change Ledger", size=14, weight=ft.FontWeight.W_700, color=ThemeTokens.text_primary(is_dark)),
                            ft.Container(expand=True),
                            ft.Text(
                                self.comparison["summary_label"],
                                size=11,
                                weight=ft.FontWeight.W_600,
                                color=ThemeTokens.text_secondary(is_dark),
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                    ft.Row(
                        [
                            filter_chips,
                            ft.Switch(
                                label="This Page",
                                value=self.current_page_only,
                                on_change=lambda e: self._toggle_page_only(bool(e.control.value)),
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                    ft.Divider(height=1, color=ThemeTokens.border(is_dark)),
                    ft.Container(
                        content=ft.Column(ledger_cards, spacing=8, scroll=ft.ScrollMode.AUTO),
                        height=385,
                    ),
                ],
                spacing=6,
            ),
            padding=12,
            border_radius=ThemeTokens.RADIUS_MD,
            border=ft.Border.all(1, ThemeTokens.border_muted(is_dark)),
            bgcolor=ThemeTokens.bg_card(is_dark),
        )

    def _toggle_page_only(self, value: bool) -> None:
        self.current_page_only = bool(value)
        self._render_ledger()
        self._safe_page_update()

    def _render_export_bar(self) -> None:
        is_dark = self._is_dark()
        ready = bool(self.file_a and self.file_b and os.path.exists(self.file_a) and os.path.exists(self.file_b))
        disabled = self.is_processing or not ready

        self._export_bar_host.content = ft.Container(
            content=ft.Row(
                [
                    ft.Column(
                        [
                            ft.Text(
                                "Export Difference Report",
                                size=13,
                                weight=ft.FontWeight.W_700,
                                color=ThemeTokens.text_primary(is_dark),
                            ),
                            ft.Text(
                                "Generate a multi-page PDF report with page-by-page metrics, text change ledger, and visual heatmaps.",
                                size=11,
                                color=ThemeTokens.text_secondary(is_dark),
                            ),
                        ],
                        spacing=2,
                        expand=True,
                    ),
                    ft.FilledButton(
                        "Export Diff Report PDF",
                        icon=ft.Icons.SUMMARIZE,
                        disabled=disabled,
                        on_click=lambda e: self._trigger_export_report(),
                        style=ft.ButtonStyle(
                            bgcolor=ThemeTokens.ACCENT_PRIMARY,
                            color=ft.Colors.WHITE,
                            shape=ft.RoundedRectangleBorder(radius=ThemeTokens.RADIUS_SM),
                        ),
                    ),
                ],
                spacing=10,
                wrap=True,
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            padding=12,
            border_radius=ThemeTokens.RADIUS_MD,
            border=ft.Border.all(1, ThemeTokens.border_muted(is_dark)),
            bgcolor=ThemeTokens.bg_card(is_dark),
        )

    def build_ui(self) -> ft.Control:
        """Build the Phase 9 Document Diff & Visual Comparison workspace."""
        is_dark = self._is_dark()
        self._refresh_all_panels()

        return ft.Column(
            [
                ft.Row(
                    [
                        ft.Column(
                            [
                                ft.Text(
                                    "Document Diff & Visual Comparison",
                                    size=16,
                                    weight=ft.FontWeight.W_700,
                                    color=ThemeTokens.text_primary(is_dark),
                                ),
                                ft.Text(
                                    "Compare two PDF revisions side by side with pixel heatmaps, textual change ledger, and PDF diff reports.",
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
                ),
                self._launcher_host,
                self._toolbar_host,
                self._metrics_strip,
                self._feedback_container,
                ft.ResponsiveRow(
                    [
                        ft.Container(self._viewport_host, col={"sm": 12, "lg": 8}),
                        ft.Container(self._ledger_host, col={"sm": 12, "lg": 4}),
                    ],
                    spacing=12,
                    run_spacing=12,
                ),
                self._export_bar_host,
            ],
            spacing=12,
            expand=True,
        )
