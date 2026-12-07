"""PDF-Ops — Local Privacy-First PDF Studio.

Modern Slate Utility (Material 3 + Stirling-PDF / iLovePDF ergonomics):
- Adaptive 3-Pane Rail Architecture (Desktop >= 780px) with 4 grouped tool shelves
- Mobile / Android Responsive Mode (< 780px) with Bottom Navigation, full 12-tool
  NavigationDrawer, and slide-over Document Inspector EndDrawer
- Toggleable Document Inspector & Interactive Active Document Bar
- Docked Real-Time Progress Footer & Native Keyboard Accelerators (Ctrl+O, Ctrl+D, Esc)
"""

import multiprocessing
import os
import sys
import flet as ft

from pdf_ops.core.app_state import AppState
from pdf_ops.core.theme import (
    ThemeTokens,
    build_flet_theme,
    make_badge,
    outlined_button,
    padding_symmetric,
    primary_button,
)
from pdf_ops.core.utils import get_output_dir, open_folder, show_snackbar
from pdf_ops.ui.batch import BatchPipelineView
from pdf_ops.ui.convert import PDFConverter
from pdf_ops.ui.diff import DocumentDiffView
from pdf_ops.ui.edit import PDFEditor
from pdf_ops.ui.forms import FormFillerView
from pdf_ops.ui.inspector import DocumentInspector, format_file_size
from pdf_ops.ui.merge import PDFMerger
from pdf_ops.ui.ocr import OfflineOCRView
from pdf_ops.ui.organizer import PageOrganizerView
from pdf_ops.ui.quick_actions import QuickActionsView
from pdf_ops.ui.redaction import RedactionSanitizerView
from pdf_ops.ui.security import PDFSecurity
from pdf_ops.ui.signatures import SignatureStampView


class PDFOpsApp:
    """Master application shell for the PDF-Ops local utility suite."""

    def __init__(self):
        self.output_dir = get_output_dir()
        self.state = AppState()
        self.is_dark_theme = True
        self.active_tool_id = "quick"
        self.show_inspector = True
        self.is_compact = False

        # Operation progress indicators (docked footer)
        self.progress_bar = ft.ProgressBar(
            visible=False,
            height=4,
            color=ThemeTokens.ACCENT_PRIMARY,
            bgcolor=ThemeTokens.DARK_BG_HOVER,
        )
        self.progress_text = ft.Text("", size=11, weight=ft.FontWeight.W_500)
        self.progress_divider = ft.Divider(height=1, color=ThemeTokens.DARK_BORDER)
        self.progress_footer_inner = ft.Column(
            [
                self.progress_divider,
                ft.Container(height=4),
                self.progress_bar,
                self.progress_text,
                ft.Container(height=4),
            ],
            spacing=4,
            visible=False,
            tight=True,
        )

        # Grouped Tool Shelves (all 12 tools cleanly categorized)
        self.nav_groups: list[tuple[str, list[tuple[str, str, str, str]]]] = [
            (
                "WORKSPACE",
                [
                    ("quick", "Quick Actions", ft.Icons.FLASH_ON, "1-click high-frequency workflows"),
                ],
            ),
            (
                "TRANSFORM & COMPOSE",
                [
                    ("convert", "Convert Studio", ft.Icons.SWAP_HORIZ, "Word, Images, Excel, PowerPoint"),
                    ("merge", "Merge & Split", ft.Icons.CALL_MERGE, "Combine, ranges, chapters, compress"),
                    ("organizer", "Page Manager", ft.Icons.GRID_VIEW, "Reorder, rotate & extract pages"),
                    ("edit", "Edit & Stamp", ft.Icons.EDIT_NOTE, "Text, image, watermark, rotate, crop"),
                ],
            ),
            (
                "EXTRACT & INSPECT",
                [
                    ("ocr", "Offline OCR", ft.Icons.DOCUMENT_SCANNER, "On-device text recognition"),
                    ("forms", "Form Filler", ft.Icons.DYNAMIC_FORM, "Fill & flatten AcroForms"),
                    ("diff", "Compare Diff", ft.Icons.COMPARE, "Side-by-side visual & text diff"),
                ],
            ),
            (
                "PROTECT & AUTOMATE",
                [
                    ("redaction", "Redact & Sanitize", ft.Icons.PRIVACY_TIP, "Permanent redaction & metadata purge"),
                    ("signatures", "Sign & Stamp", ft.Icons.DRAW, "Digital signatures & rubber stamps"),
                    ("security", "Security", ft.Icons.SECURITY, "AES-256 encryption & permissions"),
                    ("batch", "Batch Pipeline", ft.Icons.AUTO_AWESOME_MOTION, "Multi-file automation recipes"),
                ],
            ),
        ]

        # Flat lookup for title/icon resolution
        self.nav_destinations: list[tuple[str, str, str, str]] = [
            item for _, items in self.nav_groups for item in items
        ]
        self._tool_meta = {tid: (title, icon, desc) for tid, title, icon, desc in self.nav_destinations}

    def main(self, page: ft.Page):
        self.page = page
        page.title = "PDF-Ops — Local Privacy Studio"
        page.theme = build_flet_theme(False)
        page.dark_theme = build_flet_theme(True)
        page.theme_mode = ft.ThemeMode.DARK if self.is_dark_theme else ft.ThemeMode.LIGHT
        page.bgcolor = ThemeTokens.bg_app(self.is_dark_theme)
        page.padding = 0
        page.spacing = 0
        page.window.width = 1240
        page.window.height = 840
        page.window.min_width = 360
        page.window.min_height = 600

        try:
            os.makedirs(self.output_dir, exist_ok=True)
        except OSError:
            pass

        def on_file_selected(e: ft.FilePickerResultEvent):
            if e.files and e.files[0].path:
                self._apply_selected_file(e.files[0].path)

        self.file_picker = ft.FilePicker(on_result=on_file_selected)
        page.services.append(self.file_picker)

        is_dark_fn = lambda: self.is_dark_theme

        # Module controllers (legacy constructors extended with optional is_dark_supplier)
        self.converter = PDFConverter(page, self.progress_bar, self.progress_text, self.output_dir, is_dark_supplier=is_dark_fn)
        self.editor = PDFEditor(page, self.progress_bar, self.progress_text, self.output_dir, is_dark_supplier=is_dark_fn)
        self.merger = PDFMerger(page, self.progress_bar, self.progress_text, self.output_dir, is_dark_supplier=is_dark_fn)
        self.security = PDFSecurity(page, self.progress_bar, self.progress_text, self.output_dir, is_dark_supplier=is_dark_fn)

        for ctrl in (self.converter, self.editor, self.merger, self.security):
            self.state.subscribe(ctrl.set_current_file)

        # Specialized Views
        self.quick_actions = QuickActionsView(
            page=page,
            app_state=self.state,
            output_dir=self.output_dir,
            progress_bar=self.progress_bar,
            progress_text=self.progress_text,
            is_dark_supplier=is_dark_fn,
            navigate_callback=self.switch_tool,
        )
        self.page_organizer = PageOrganizerView(
            page=page, app_state=self.state, output_dir=self.output_dir,
            progress_bar=self.progress_bar, progress_text=self.progress_text,
            is_dark_supplier=is_dark_fn,
        )
        self.ocr_view = OfflineOCRView(
            page=page, app_state=self.state, output_dir=self.output_dir,
            progress_bar=self.progress_bar, progress_text=self.progress_text,
            is_dark_supplier=is_dark_fn,
        )
        self.redaction_view = RedactionSanitizerView(
            page=page, app_state=self.state, output_dir=self.output_dir,
            progress_bar=self.progress_bar, progress_text=self.progress_text,
            is_dark_supplier=is_dark_fn,
        )
        self.signatures_view = SignatureStampView(
            page=page, app_state=self.state, output_dir=self.output_dir,
            progress_bar=self.progress_bar, progress_text=self.progress_text,
            is_dark_supplier=is_dark_fn,
        )
        self.forms_view = FormFillerView(
            page=page, app_state=self.state, output_dir=self.output_dir,
            progress_bar=self.progress_bar, progress_text=self.progress_text,
            is_dark_supplier=is_dark_fn,
        )
        self.diff_view = DocumentDiffView(
            page=page, app_state=self.state, output_dir=self.output_dir,
            progress_bar=self.progress_bar, progress_text=self.progress_text,
            is_dark_supplier=is_dark_fn,
        )
        self.batch_view = BatchPipelineView(
            page=page, app_state=self.state, output_dir=self.output_dir,
            progress_bar=self.progress_bar, progress_text=self.progress_text,
            is_dark_supplier=is_dark_fn,
        )

        # Contextual Inspector (Pane 3 on desktop, EndDrawer on compact)
        self.inspector = DocumentInspector(
            page,
            is_dark_fn,
            on_select_file=self.trigger_file_browser,
        )
        for subscriber in (
            self.inspector.set_file,
            self.page_organizer.set_current_file,
            self.ocr_view.set_current_file,
            self.redaction_view.set_current_file,
            self.signatures_view.set_current_file,
            self.forms_view.set_current_file,
            self.diff_view.set_current_file,
            self.batch_view.set_current_file,
        ):
            self.state.subscribe(subscriber)

        # Master layout containers
        self.nav_rail_container = ft.Container(width=236, padding=12)
        self.stage_content_container = ft.Container(expand=True, padding=padding_symmetric(horizontal=20, vertical=16))
        self.inspector_container = ft.Container(width=300, padding=0)
        self.file_dropzone_container = ft.Container(padding=padding_symmetric(horizontal=20, vertical=10))
        self.progress_dock_container = ft.Container(
            content=self.progress_footer_inner,
            padding=padding_symmetric(horizontal=20, vertical=0),
        )

        # Keyboard accelerators
        def handle_keyboard(e: ft.KeyboardEvent):
            if e.ctrl or e.meta:
                if e.key.lower() == "o":
                    self.trigger_file_browser()
                elif e.key.lower() == "d":
                    self.toggle_theme(None)
                elif e.key.lower() == "i":
                    self.toggle_inspector(None)
            elif e.key == "Escape":
                if self.state.current_file:
                    self._clear_selected_file()

        page.on_keyboard_event = handle_keyboard

        def handle_resize(e):
            width = page.width or 1200
            new_is_compact = width < 780
            if new_is_compact != self.is_compact:
                self.is_compact = new_is_compact
                self.render_layout()

        page.on_resize = handle_resize

        self.is_compact = (page.width or 1240) < 780
        self.render_layout()

        if len(sys.argv) > 1:
            candidate = sys.argv[1]
            if candidate and os.path.isfile(candidate):
                self._apply_selected_file(os.path.abspath(candidate))

    def _apply_selected_file(self, selected_path: str):
        """Propagate a newly picked file path across AppState and update UI."""
        self.state.select_file(selected_path)
        self.update_file_dropzone()
        show_snackbar(self.page, f"Loaded: {os.path.basename(selected_path)}", "info")

    def _clear_selected_file(self):
        """Clear the active document cleanly across AppState and UI."""
        self.state.select_file(None)
        self.update_file_dropzone()
        show_snackbar(self.page, "Cleared active file selection", "info")

    def trigger_file_browser(self):
        """Open native file dialog asynchronously via Flet 1.x run_task."""
        async def _pick():
            try:
                files = await self.file_picker.pick_files(
                    dialog_title="Select Document — PDF-Ops",
                    file_type=ft.FilePickerFileType.CUSTOM,
                    allowed_extensions=["pdf", "docx", "xlsx", "pptx", "png", "jpg", "jpeg", "webp"],
                    allow_multiple=False,
                )
                if files and files[0].path:
                    self._apply_selected_file(files[0].path)
            except Exception as err:
                show_snackbar(self.page, f"File picker error: {err}", "error")

        self.page.run_task(_pick)

    def toggle_theme(self, e):
        """Toggle between Slate Dark and Crisp Paper Light themes."""
        self.is_dark_theme = not self.is_dark_theme
        self.page.theme_mode = ft.ThemeMode.DARK if self.is_dark_theme else ft.ThemeMode.LIGHT
        self.page.bgcolor = ThemeTokens.bg_app(self.is_dark_theme)
        self.inspector.refresh()
        self.render_layout()

    def toggle_inspector(self, e):
        """Show/hide the right Inspector pane (desktop) or EndDrawer (compact)."""
        if self.is_compact:
            self._open_compact_inspector()
            return
        self.show_inspector = not self.show_inspector
        self.render_layout()

    def _open_compact_drawer(self, e=None):
        """Open Material 3 NavigationDrawer containing all 12 tools on compact screens."""
        if hasattr(self.page, "show_drawer"):
            self.page.show_drawer()

    def _open_compact_inspector(self, e=None):
        """Open Material 3 EndDrawer containing the live DocumentInspector on compact screens."""
        if hasattr(self.page, "show_end_drawer"):
            self.page.show_end_drawer()

    def switch_tool(self, tool_id: str):
        """Switch active primary workspace tool."""
        self.active_tool_id = tool_id
        if self.is_compact and hasattr(self.page, "close_drawer"):
            try:
                self.page.close_drawer()
            except Exception:
                pass
        self.render_stage_content()
        self.render_nav_rail()
        self._sync_appbar_and_bottom_nav()
        self.page.update()

    def update_file_dropzone(self):
        """Render the unified Top Active Document Bar."""
        is_dark = self.is_dark_theme
        current_file = self.state.current_file

        if not current_file or not os.path.exists(current_file):
            content = ft.Container(
                content=ft.Row(
                    [
                        ft.Container(
                            content=ft.Icon(
                                ft.Icons.UPLOAD_FILE_OUTLINED,
                                size=20,
                                color=ThemeTokens.primary(is_dark),
                            ),
                            width=38,
                            height=38,
                            border_radius=ThemeTokens.RADIUS_SM,
                            bgcolor=ThemeTokens.primary_bg(is_dark),
                            alignment=ft.Alignment.CENTER,
                        ),
                        ft.Column(
                            [
                                ft.Text(
                                    "Select a document to get started",
                                    size=13,
                                    weight=ft.FontWeight.W_600,
                                    color=ThemeTokens.text_primary(is_dark),
                                ),
                                ft.Text(
                                    "Click anywhere here or press Ctrl+O  •  PDF, Word, Excel, PowerPoint, Images",
                                    size=11,
                                    color=ThemeTokens.text_muted(is_dark),
                                    overflow=ft.TextOverflow.ELLIPSIS,
                                ),
                            ],
                            spacing=2,
                            expand=True,
                        ),
                        primary_button(
                            "Browse File",
                            icon=ft.Icons.FILE_OPEN,
                            on_click=lambda e: self.trigger_file_browser(),
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=12,
                ),
                padding=padding_symmetric(horizontal=14, vertical=10),
                border_radius=ThemeTokens.RADIUS_MD,
                border=ft.Border.all(1, ThemeTokens.border_muted(is_dark)),
                bgcolor=ThemeTokens.bg_surface(is_dark),
                on_click=lambda e: self.trigger_file_browser(),
                tooltip="Click to choose a local file (Ctrl+O)",
            )
        else:
            base_name = os.path.basename(current_file)
            try:
                size_str = format_file_size(os.path.getsize(current_file))
            except OSError:
                size_str = "0 B"
            ext_label = os.path.splitext(base_name)[1].upper().lstrip(".") or "FILE"

            content = ft.Container(
                content=ft.Row(
                    [
                        ft.Container(
                            content=ft.Icon(
                                ft.Icons.CHECK_CIRCLE,
                                size=20,
                                color=ThemeTokens.success(is_dark),
                            ),
                            width=38,
                            height=38,
                            border_radius=ThemeTokens.RADIUS_SM,
                            bgcolor=ThemeTokens.success_bg(is_dark),
                            alignment=ft.Alignment.CENTER,
                        ),
                        ft.Column(
                            [
                                ft.Row(
                                    [
                                        ft.Text(
                                            base_name,
                                            size=13,
                                            weight=ft.FontWeight.W_600,
                                            color=ThemeTokens.text_primary(is_dark),
                                            overflow=ft.TextOverflow.ELLIPSIS,
                                            expand=True,
                                        ),
                                        make_badge(
                                            ext_label,
                                            ThemeTokens.bg_hover(is_dark),
                                            ThemeTokens.text_secondary(is_dark),
                                        ),
                                    ],
                                    spacing=8,
                                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                ),
                                ft.Text(
                                    f"Active Document  •  {size_str}  •  100% On-Device",
                                    size=11,
                                    font_family="monospace",
                                    color=ThemeTokens.text_secondary(is_dark),
                                ),
                            ],
                            spacing=2,
                            expand=True,
                        ),
                        ft.Row(
                            [
                                ft.IconButton(
                                    icon=ft.Icons.CLOSE,
                                    icon_size=18,
                                    icon_color=ThemeTokens.text_muted(is_dark),
                                    tooltip="Clear Active Document (Esc)",
                                    on_click=lambda e: self._clear_selected_file(),
                                ),
                                outlined_button(
                                    "Change",
                                    icon=ft.Icons.SYNC,
                                    on_click=lambda e: self.trigger_file_browser(),
                                ),
                            ],
                            spacing=4,
                            tight=True,
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=12,
                ),
                padding=padding_symmetric(horizontal=14, vertical=10),
                border_radius=ThemeTokens.RADIUS_MD,
                border=ft.Border.all(1, ThemeTokens.success(is_dark)),
                bgcolor=ThemeTokens.bg_surface(is_dark),
            )

        self.file_dropzone_container.content = content
        self.file_dropzone_container.bgcolor = ThemeTokens.bg_app(is_dark)
        self.file_dropzone_container.border = ft.Border.only(
            bottom=ft.BorderSide(1, ThemeTokens.border(is_dark))
        )
        try:
            if self.file_dropzone_container.page:
                self.file_dropzone_container.update()
        except Exception:
            pass

    def render_nav_rail(self):
        """Render left navigation rail with 4 grouped shelves and output footer."""
        is_dark = self.is_dark_theme
        shelf_controls: list[ft.Control] = []

        for group_title, items in self.nav_groups:
            shelf_controls.append(
                ft.Container(
                    content=ft.Text(
                        group_title,
                        size=10,
                        weight=ft.FontWeight.W_700,
                        color=ThemeTokens.text_muted(is_dark),
                    ),
                    padding=padding_symmetric(horizontal=10, vertical=4),
                )
            )
            for tid, title, icon, subtitle in items:
                is_active = self.active_tool_id == tid
                bg_col = ThemeTokens.primary_bg(is_dark) if is_active else "transparent"
                border_side = (
                    ft.Border.all(1, ThemeTokens.primary(is_dark))
                    if is_active
                    else ft.Border.all(1, "transparent")
                )
                text_col = ThemeTokens.primary(is_dark) if is_active else ThemeTokens.text_primary(is_dark)
                icon_col = ThemeTokens.primary(is_dark) if is_active else ThemeTokens.text_secondary(is_dark)

                shelf_controls.append(
                    ft.Container(
                        content=ft.Row(
                            [
                                ft.Icon(icon, size=18, color=icon_col),
                                ft.Text(
                                    title,
                                    size=12,
                                    weight=ft.FontWeight.W_600 if is_active else ft.FontWeight.W_500,
                                    color=text_col,
                                    expand=True,
                                    overflow=ft.TextOverflow.ELLIPSIS,
                                ),
                            ],
                            spacing=10,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        padding=padding_symmetric(horizontal=10, vertical=9),
                        border_radius=ThemeTokens.RADIUS_SM,
                        bgcolor=bg_col,
                        border=border_side,
                        tooltip=subtitle,
                        on_click=lambda e, target_id=tid: self.switch_tool(target_id),
                    )
                )
            shelf_controls.append(ft.Container(height=4))

        self.nav_rail_container.content = ft.Column(
            [
                # Brand Header
                ft.Row(
                    [
                        ft.Container(
                            content=ft.Icon(ft.Icons.PICTURE_AS_PDF, size=20, color="#FFFFFF"),
                            width=36,
                            height=36,
                            border_radius=ThemeTokens.RADIUS_SM,
                            bgcolor=ThemeTokens.solid_primary(),
                            alignment=ft.Alignment.CENTER,
                        ),
                        ft.Column(
                            [
                                ft.Row(
                                    [
                                        ft.Text(
                                            "PDF-Ops",
                                            size=15,
                                            weight=ft.FontWeight.W_800,
                                            color=ThemeTokens.text_primary(is_dark),
                                        ),
                                        make_badge(
                                            "v1.0",
                                            ThemeTokens.bg_card(is_dark),
                                            ThemeTokens.text_secondary(is_dark),
                                        ),
                                    ],
                                    spacing=6,
                                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                ),
                                ft.Text(
                                    "Local PDF Studio",
                                    size=11,
                                    color=ThemeTokens.text_muted(is_dark),
                                ),
                            ],
                            spacing=1,
                            expand=True,
                        ),
                    ],
                    spacing=10,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                ft.Divider(height=1, color=ThemeTokens.border(is_dark)),
                # Grouped Navigation Items
                ft.Column(shelf_controls, spacing=2, expand=True, scroll=ft.ScrollMode.AUTO),
                ft.Divider(height=1, color=ThemeTokens.border(is_dark)),
                # Output Directory shortcut
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Row(
                                [
                                    ft.Icon(ft.Icons.FOLDER_OUTLINED, size=14, color=ThemeTokens.text_muted(is_dark)),
                                    ft.Text(
                                        "Output Folder",
                                        size=11,
                                        weight=ft.FontWeight.W_600,
                                        color=ThemeTokens.text_secondary(is_dark),
                                        expand=True,
                                    ),
                                    ft.IconButton(
                                        ft.Icons.OPEN_IN_NEW,
                                        icon_size=15,
                                        icon_color=ThemeTokens.primary(is_dark),
                                        tooltip="Open Output Folder",
                                        on_click=lambda e: open_folder(self.output_dir),
                                    ),
                                ],
                                spacing=6,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            ),
                            ft.Text(
                                os.path.basename(self.output_dir) or "PDF-OPS",
                                size=11,
                                font_family="monospace",
                                color=ThemeTokens.text_muted(is_dark),
                                overflow=ft.TextOverflow.ELLIPSIS,
                            ),
                        ],
                        spacing=2,
                    ),
                    padding=padding_symmetric(horizontal=10, vertical=8),
                    border_radius=ThemeTokens.RADIUS_SM,
                    bgcolor=ThemeTokens.bg_card(is_dark),
                    border=ft.Border.all(1, ThemeTokens.border(is_dark)),
                ),
                # Privacy Status Badge
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Icon(ft.Icons.VERIFIED_USER, size=13, color=ThemeTokens.success(is_dark)),
                            ft.Text(
                                "100% On-Device • Zero Cloud",
                                size=11,
                                color=ThemeTokens.success(is_dark),
                                weight=ft.FontWeight.W_600,
                            ),
                        ],
                        spacing=6,
                        alignment=ft.MainAxisAlignment.CENTER,
                    ),
                    padding=padding_symmetric(horizontal=8, vertical=6),
                    border_radius=ThemeTokens.RADIUS_SM,
                    bgcolor=ThemeTokens.success_bg(is_dark),
                ),
            ],
            spacing=10,
            expand=True,
        )
        self.nav_rail_container.bgcolor = ThemeTokens.bg_surface(is_dark)
        self.nav_rail_container.border = ft.Border.only(right=ft.BorderSide(1, ThemeTokens.border(is_dark)))

    def render_stage_content(self):
        """Render the primary action stage depending on active tool."""
        is_dark = self.is_dark_theme
        tool_view_map = {
            "quick": self.quick_actions.build_ui,
            "convert": self.converter.build_ui,
            "edit": self.editor.build_ui,
            "merge": self.merger.build_ui,
            "security": self.security.build_ui,
            "organizer": self.page_organizer.build_ui,
            "ocr": self.ocr_view.build_ui,
            "redaction": self.redaction_view.build_ui,
            "signatures": self.signatures_view.build_ui,
            "forms": self.forms_view.build_ui,
            "diff": self.diff_view.build_ui,
            "batch": self.batch_view.build_ui,
        }

        active_builder = tool_view_map.get(self.active_tool_id, self.quick_actions.build_ui)
        content_control = active_builder()

        self.stage_content_container.content = ft.Column(
            [content_control],
            spacing=12,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )
        self.stage_content_container.bgcolor = ThemeTokens.bg_app(is_dark)
        self.progress_bar.color = ThemeTokens.primary(is_dark)
        self.progress_bar.bgcolor = ThemeTokens.bg_hover(is_dark)
        self.progress_text.color = ThemeTokens.text_secondary(is_dark)
        self.progress_divider.color = ThemeTokens.border(is_dark)
        self.progress_dock_container.bgcolor = ThemeTokens.bg_surface(is_dark)

    def _build_compact_drawer(self) -> ft.NavigationDrawer:
        """Build Material 3 NavigationDrawer exposing all 12 tools on mobile/compact."""
        is_dark = self.is_dark_theme
        drawer_controls: list[ft.Control] = [
            ft.Container(
                content=ft.Row(
                    [
                        ft.Container(
                            content=ft.Icon(ft.Icons.PICTURE_AS_PDF, size=20, color="#FFFFFF"),
                            width=36,
                            height=36,
                            border_radius=ThemeTokens.RADIUS_SM,
                            bgcolor=ThemeTokens.solid_primary(),
                            alignment=ft.Alignment.CENTER,
                        ),
                        ft.Column(
                            [
                                ft.Text("PDF-Ops", size=16, weight=ft.FontWeight.W_800, color=ThemeTokens.text_primary(is_dark)),
                                ft.Text("All 12 Local PDF Tools", size=11, color=ThemeTokens.text_muted(is_dark)),
                            ],
                            spacing=1,
                        ),
                    ],
                    spacing=10,
                ),
                padding=padding_symmetric(horizontal=16, vertical=14),
            ),
            ft.Divider(height=1, color=ThemeTokens.border(is_dark)),
        ]

        flat_ids: list[str] = []
        selected_idx = 0
        for group_title, items in self.nav_groups:
            drawer_controls.append(
                ft.Container(
                    content=ft.Text(
                        group_title,
                        size=10,
                        weight=ft.FontWeight.W_700,
                        color=ThemeTokens.text_muted(is_dark),
                    ),
                    padding=padding_symmetric(horizontal=16, vertical=6),
                )
            )
            for tid, title, icon, _desc in items:
                if tid == self.active_tool_id:
                    selected_idx = len(flat_ids)
                flat_ids.append(tid)
                drawer_controls.append(
                    ft.NavigationDrawerDestination(
                        icon=icon,
                        selected_icon=icon,
                        label=title,
                    )
                )

        def on_drawer_change(e):
            idx = e.control.selected_index
            if 0 <= idx < len(flat_ids):
                self.switch_tool(flat_ids[idx])

        return ft.NavigationDrawer(
            controls=drawer_controls,
            selected_index=selected_idx,
            bgcolor=ThemeTokens.bg_surface(is_dark),
            indicator_color=ThemeTokens.primary_bg(is_dark),
            on_change=on_drawer_change,
        )

    def _build_appbar(self) -> ft.AppBar:
        """Build adaptive Material 3 AppBar for Desktop or Compact."""
        is_dark = self.is_dark_theme
        active_title, _active_icon, _ = self._tool_meta.get(
            self.active_tool_id, ("Quick Actions", ft.Icons.FLASH_ON, "")
        )

        leading_btn = (
            ft.IconButton(
                icon=ft.Icons.MENU,
                icon_color=ThemeTokens.text_primary(is_dark),
                tooltip="All Tools",
                on_click=self._open_compact_drawer,
            )
            if self.is_compact
            else None
        )

        title_row = ft.Row(
            [
                ft.Text(
                    "PDF-Ops" if self.is_compact else active_title,
                    size=16,
                    weight=ft.FontWeight.W_700,
                    color=ThemeTokens.text_primary(is_dark),
                ),
                make_badge(
                    active_title if self.is_compact else "Offline",
                    ThemeTokens.primary_bg(is_dark) if self.is_compact else ThemeTokens.success_bg(is_dark),
                    ThemeTokens.primary(is_dark) if self.is_compact else ThemeTokens.success(is_dark),
                ),
            ],
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

        actions: list[ft.Control] = []
        if not self.is_compact:
            actions.append(
                ft.IconButton(
                    icon=ft.Icons.FOLDER_OUTLINED,
                    icon_color=ThemeTokens.text_secondary(is_dark),
                    tooltip="Open Output Folder",
                    on_click=lambda e: open_folder(self.output_dir),
                )
            )
        actions.append(
            ft.IconButton(
                icon=ft.Icons.ANALYTICS_OUTLINED if self.is_compact else ft.Icons.VIEW_SIDEBAR_OUTLINED,
                icon_color=ThemeTokens.primary(is_dark)
                if (not self.is_compact and self.show_inspector)
                else ThemeTokens.text_secondary(is_dark),
                tooltip="Document Inspector (Ctrl+I)" if not self.is_compact else "Open Document Inspector",
                on_click=self.toggle_inspector,
            )
        )
        actions.append(
            ft.IconButton(
                icon=ft.Icons.LIGHT_MODE if is_dark else ft.Icons.DARK_MODE,
                icon_color=ThemeTokens.text_secondary(is_dark),
                tooltip=f"Switch to {'Light' if is_dark else 'Dark'} Theme (Ctrl+D)",
                on_click=self.toggle_theme,
            )
        )
        actions.append(
            ft.IconButton(
                icon=ft.Icons.INFO_OUTLINE,
                icon_color=ThemeTokens.text_secondary(is_dark),
                tooltip="About & Keyboard Shortcuts",
                on_click=lambda e: self.show_about_dialog(),
            )
        )

        return ft.AppBar(
            leading=leading_btn,
            title=title_row,
            bgcolor=ThemeTokens.bg_surface(is_dark),
            elevation=0,
            actions=actions,
        )

    def _sync_appbar_and_bottom_nav(self):
        """Keep AppBar breadcrumb and mobile NavigationBar selection synchronized."""
        self.page.appbar = self._build_appbar()
        if self.is_compact:
            self.page.drawer = self._build_compact_drawer()
            compact_targets = ["quick", "convert", "merge", "security"]
            if self.page.navigation_bar is not None:
                if self.active_tool_id in compact_targets:
                    self.page.navigation_bar.selected_index = compact_targets.index(self.active_tool_id)
                else:
                    self.page.navigation_bar.selected_index = 4

    def render_layout(self):
        """Construct the top-level view hierarchy (Adaptive Desktop vs Mobile)."""
        is_dark = self.is_dark_theme
        self.page.bgcolor = ThemeTokens.bg_app(is_dark)
        self.render_nav_rail()
        self.update_file_dropzone()
        self.render_stage_content()

        self.inspector_container.bgcolor = ThemeTokens.bg_surface(is_dark)
        self.inspector_container.border = ft.Border.only(left=ft.BorderSide(1, ThemeTokens.border(is_dark)))
        self.inspector_container.content = self.inspector.container

        self.page.appbar = self._build_appbar()
        self.page.clean()

        if self.is_compact:
            self.page.drawer = self._build_compact_drawer()
            self.page.end_drawer = ft.NavigationDrawer(
                controls=[
                    ft.Container(
                        content=self.inspector.container,
                        padding=8,
                        expand=True,
                    )
                ],
                bgcolor=ThemeTokens.bg_surface(is_dark),
                width=320,
            )

            compact_targets = ["quick", "convert", "merge", "security"]
            selected_idx = (
                compact_targets.index(self.active_tool_id)
                if self.active_tool_id in compact_targets
                else 4
            )
            bottom_bar_items = [
                ft.NavigationBarDestination(icon=ft.Icons.FLASH_ON, label="Quick"),
                ft.NavigationBarDestination(icon=ft.Icons.SWAP_HORIZ, label="Convert"),
                ft.NavigationBarDestination(icon=ft.Icons.CALL_MERGE, label="Merge"),
                ft.NavigationBarDestination(icon=ft.Icons.SECURITY, label="Security"),
                ft.NavigationBarDestination(icon=ft.Icons.APPS, label="All Tools"),
            ]

            def on_nav_change(e):
                idx = e.control.selected_index
                if idx < len(compact_targets):
                    self.switch_tool(compact_targets[idx])
                else:
                    self._open_compact_drawer()

            self.page.navigation_bar = ft.NavigationBar(
                destinations=bottom_bar_items,
                selected_index=selected_idx,
                on_change=on_nav_change,
                bgcolor=ThemeTokens.bg_surface(is_dark),
                indicator_color=ThemeTokens.primary_bg(is_dark),
            )

            self.page.add(
                ft.SafeArea(
                    content=ft.Column(
                        [
                            self.file_dropzone_container,
                            self.stage_content_container,
                            self.progress_dock_container,
                        ],
                        expand=True,
                        spacing=0,
                    ),
                    expand=True,
                )
            )
        else:
            self.page.drawer = None
            self.page.end_drawer = None
            self.page.navigation_bar = None

            panes: list[ft.Control] = [
                self.nav_rail_container,
                ft.Container(
                    content=ft.Column(
                        [
                            self.file_dropzone_container,
                            self.stage_content_container,
                            self.progress_dock_container,
                        ],
                        spacing=0,
                        expand=True,
                    ),
                    expand=True,
                ),
            ]
            if self.show_inspector:
                panes.append(self.inspector_container)

            self.page.add(
                ft.Row(
                    panes,
                    spacing=0,
                    expand=True,
                )
            )

        self.page.update()

    def show_about_dialog(self):
        """Display about & keyboard shortcuts dialog."""
        is_dark = self.is_dark_theme

        def _close(e):
            if hasattr(self.page, "pop_dialog"):
                try:
                    self.page.pop_dialog()
                    return
                except Exception:
                    pass
            dialog.open = False
            self.page.update()

        dialog = ft.AlertDialog(
            title=ft.Row(
                [
                    ft.Icon(ft.Icons.PICTURE_AS_PDF, color=ThemeTokens.primary(is_dark)),
                    ft.Text("About PDF-Ops", weight=ft.FontWeight.W_700),
                ],
                spacing=8,
            ),
            content=ft.Column(
                [
                    ft.Text(
                        "PDF-Ops is an offline, privacy-first PDF studio engineered for fast, deterministic document processing.",
                        size=12,
                        color=ThemeTokens.text_secondary(is_dark),
                    ),
                    ft.Divider(height=1, color=ThemeTokens.border(is_dark)),
                    ft.Text("Privacy & Capabilities", size=12, weight=ft.FontWeight.W_600),
                    ft.Text("• 100% On-Device Processing — zero cloud uploads or telemetry", size=11),
                    ft.Text("• Deterministic PDF editing, conversion, OCR, redaction, signing, and AES-256 encryption", size=11),
                    ft.Text("• Adaptive workspace for desktop monitors and Android devices", size=11),
                    ft.Divider(height=1, color=ThemeTokens.border(is_dark)),
                    ft.Text("Keyboard Shortcuts", size=12, weight=ft.FontWeight.W_600),
                    ft.Text("• Ctrl+O / Cmd+O: Select document", size=11, font_family="monospace"),
                    ft.Text("• Ctrl+D / Cmd+D: Toggle Dark / Light theme", size=11, font_family="monospace"),
                    ft.Text("• Ctrl+I / Cmd+I: Show / hide Document Inspector", size=11, font_family="monospace"),
                    ft.Text("• Escape: Clear active document", size=11, font_family="monospace"),
                ],
                tight=True,
                spacing=6,
            ),
            actions=[
                primary_button("Close", on_click=_close)
            ],
        )
        if hasattr(self.page, "show_dialog"):
            self.page.show_dialog(dialog)
        else:
            self.page.overlay.append(dialog)
            dialog.open = True
            self.page.update()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    os.environ.setdefault("FLET_APP_ID", "pdf-ops")
    app = PDFOpsApp()
    ft.run(app.main)
