"""Quick Actions Dashboard for PDF-Ops.

Modern Slate Utility: High-frequency 1-click presets plus a full studio tool
launcher directory (Stirling-PDF / iLovePDF ergonomics).
"""

from collections.abc import Callable
import os
import time
import flet as ft

from pdf_ops.core.app_state import AppState
from pdf_ops.core.pdf_engine import compress_pdf, encrypt_pdf, export_pdf_images
from pdf_ops.core.theme import (
    ThemeTokens,
    make_badge,
    outlined_button,
    padding_symmetric,
    page_header,
    primary_button,
    section_card,
)
from pdf_ops.core.utils import (
    generate_output_filename,
    open_folder,
    reset_progress,
    run_background,
    show_snackbar,
    update_progress,
)


class QuickActionsView:
    """Approachable 1-click preset workspace and full tool launcher."""

    def __init__(
        self,
        page: ft.Page,
        app_state: AppState,
        output_dir: str,
        progress_bar: ft.ProgressBar,
        progress_text: ft.Text,
        is_dark_supplier: Callable[[], bool],
        navigate_callback: Callable[[str], None],
    ):
        self.page = page
        self.app_state = app_state
        self.output_dir = output_dir
        self.progress_bar = progress_bar
        self.progress_text = progress_text
        self.is_dark_supplier = is_dark_supplier
        self.navigate_callback = navigate_callback

    def _is_dark(self) -> bool:
        return self.is_dark_supplier()

    def build_ui(self) -> ft.Control:
        is_dark = self._is_dark()

        cards = [
            (
                "Convert to Word",
                "Extract structured text, tables, and layout into an editable .docx file",
                ft.Icons.DESCRIPTION_OUTLINED,
                ThemeTokens.primary(is_dark),
                ThemeTokens.primary_bg(is_dark),
                self._quick_pdf_to_word,
                "Convert to Word",
            ),
            (
                "Compress & Optimize",
                "Shrink file size locally via stream deflation and image optimization",
                ft.Icons.COMPRESS,
                ThemeTokens.success(is_dark),
                ThemeTokens.success_bg(is_dark),
                self._quick_compress,
                "Compress PDF",
            ),
            (
                "AES-256 Protect",
                "Lock confidential documents with a viewing password on-device",
                ft.Icons.LOCK_OUTLINE,
                ThemeTokens.warning(is_dark),
                ThemeTokens.warning_bg(is_dark),
                self._quick_encrypt_prompt,
                "Encrypt PDF",
            ),
            (
                "Extract Page Images",
                "Render every page to crisp 150 DPI PNG files in your output folder",
                ft.Icons.IMAGE_OUTLINED,
                ThemeTokens.cyan(is_dark),
                ThemeTokens.cyan_bg(is_dark),
                self._quick_extract_images,
                "Export Images",
            ),
        ]

        card_controls = [
            ft.Container(
                self._build_action_card(title, desc, icon, accent, accent_bg, on_click, btn_label, is_dark),
                col={"xs": 12, "sm": 12, "md": 6},
            )
            for title, desc, icon, accent, accent_bg, on_click, btn_label in cards
        ]

        studio_tools = [
            ("convert", "Convert Studio", "Word, Excel, Images, Office", ft.Icons.SWAP_HORIZ, ThemeTokens.primary(is_dark)),
            ("merge", "Merge & Split", "Combine, ranges, chapters", ft.Icons.CALL_MERGE, ThemeTokens.primary(is_dark)),
            ("organizer", "Page Manager", "Reorder, rotate & extract", ft.Icons.GRID_VIEW, ThemeTokens.cyan(is_dark)),
            ("edit", "Edit & Stamp", "Text, watermarks & crop", ft.Icons.EDIT_NOTE, ThemeTokens.primary(is_dark)),
            ("ocr", "Offline OCR", "Searchable PDF & text", ft.Icons.DOCUMENT_SCANNER, ThemeTokens.cyan(is_dark)),
            ("forms", "Form Filler", "Fill & flatten AcroForms", ft.Icons.DYNAMIC_FORM, ThemeTokens.success(is_dark)),
            ("diff", "Compare Diff", "Visual & text comparison", ft.Icons.COMPARE, ThemeTokens.warning(is_dark)),
            ("redaction", "Redact & Sanitize", "Permanent blackout & strip", ft.Icons.PRIVACY_TIP, ThemeTokens.danger(is_dark)),
            ("signatures", "Sign & Stamp", "Signatures & rubber stamps", ft.Icons.DRAW, ThemeTokens.primary(is_dark)),
            ("security", "Security", "Passwords & permissions", ft.Icons.SECURITY, ThemeTokens.danger(is_dark)),
            ("batch", "Batch Pipeline", "Multi-file automation", ft.Icons.AUTO_AWESOME_MOTION, ThemeTokens.cyan(is_dark)),
        ]

        tool_tiles = [
            ft.Container(
                self._build_tool_tile(tid, label, sub, icon, accent, is_dark),
                col={"xs": 12, "sm": 6, "md": 4},
            )
            for tid, label, sub, icon, accent in studio_tools
        ]

        batch_callout = section_card(
            title="Process multiple documents at once",
            subtitle="Combine queues in Merge & Split or automate multi-step recipes in Batch Pipeline",
            icon=ft.Icons.AUTO_AWESOME_MOTION,
            is_dark=is_dark,
            bgcolor=ThemeTokens.bg_card(is_dark),
            padding=14,
            content=ft.Row(
                [
                    outlined_button(
                        "Merge & Split",
                        icon=ft.Icons.CALL_MERGE,
                        on_click=lambda e: self.navigate_callback("merge"),
                    ),
                    primary_button(
                        "Batch Pipeline",
                        icon=ft.Icons.AUTO_AWESOME_MOTION,
                        on_click=lambda e: self.navigate_callback("batch"),
                    ),
                ],
                spacing=8,
                wrap=True,
            ),
        )

        return ft.Column(
            [
                page_header(
                    title="Quick Actions",
                    subtitle="Run high-frequency local operations in one click or jump to any specialized tool",
                    icon=ft.Icons.FLASH_ON,
                    is_dark=is_dark,
                    badge_text="100% Local",
                    badge_bg=ThemeTokens.success_bg(is_dark),
                    badge_fg=ThemeTokens.success(is_dark),
                ),
                ft.ResponsiveRow(card_controls, spacing=12, run_spacing=12),
                section_card(
                    title="All Studio Tools",
                    subtitle="Open a dedicated workspace for precise configuration",
                    icon=ft.Icons.APPS,
                    is_dark=is_dark,
                    content=ft.ResponsiveRow(tool_tiles, spacing=10, run_spacing=10),
                ),
                batch_callout,
            ],
            spacing=14,
            tight=True,
        )

    def _build_action_card(
        self,
        title: str,
        desc: str,
        icon: str,
        accent: str,
        accent_bg: str,
        action_fn: Callable,
        btn_label: str,
        is_dark: bool,
    ) -> ft.Control:
        return ft.Container(
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Container(
                                content=ft.Icon(icon, size=20, color=accent),
                                width=38,
                                height=38,
                                bgcolor=accent_bg,
                                border_radius=ThemeTokens.RADIUS_SM,
                                alignment=ft.Alignment.CENTER,
                            ),
                            ft.Text(
                                title,
                                size=14,
                                weight=ft.FontWeight.W_600,
                                color=ThemeTokens.text_primary(is_dark),
                                expand=True,
                            ),
                        ],
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    ft.Text(
                        desc,
                        size=12,
                        color=ThemeTokens.text_secondary(is_dark),
                        max_lines=2,
                        overflow=ft.TextOverflow.ELLIPSIS,
                    ),
                    ft.Container(expand=True),
                    primary_button(
                        btn_label,
                        icon=ft.Icons.ARROW_FORWARD,
                        on_click=action_fn,
                    ),
                ],
                spacing=10,
            ),
            padding=16,
            border_radius=ThemeTokens.RADIUS_MD,
            border=ft.Border.all(1, ThemeTokens.border_muted(is_dark)),
            bgcolor=ThemeTokens.bg_surface(is_dark),
            height=168,
        )

    def _build_tool_tile(
        self,
        tool_id: str,
        label: str,
        subtitle: str,
        icon: str,
        accent: str,
        is_dark: bool,
    ) -> ft.Control:
        return ft.Container(
            content=ft.Row(
                [
                    ft.Container(
                        content=ft.Icon(icon, size=18, color=accent),
                        width=34,
                        height=34,
                        border_radius=ThemeTokens.RADIUS_SM,
                        bgcolor=ThemeTokens.bg_surface(is_dark),
                        border=ft.Border.all(1, ThemeTokens.border(is_dark)),
                        alignment=ft.Alignment.CENTER,
                    ),
                    ft.Column(
                        [
                            ft.Text(
                                label,
                                size=12,
                                weight=ft.FontWeight.W_600,
                                color=ThemeTokens.text_primary(is_dark),
                                overflow=ft.TextOverflow.ELLIPSIS,
                            ),
                            ft.Text(
                                subtitle,
                                size=11,
                                color=ThemeTokens.text_muted(is_dark),
                                overflow=ft.TextOverflow.ELLIPSIS,
                            ),
                        ],
                        spacing=1,
                        expand=True,
                    ),
                    ft.Icon(ft.Icons.CHEVRON_RIGHT, size=16, color=ThemeTokens.text_muted(is_dark)),
                ],
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=padding_symmetric(horizontal=12, vertical=10),
            border_radius=ThemeTokens.RADIUS_SM,
            bgcolor=ThemeTokens.bg_card(is_dark),
            border=ft.Border.all(1, ThemeTokens.border(is_dark)),
            on_click=lambda e, tid=tool_id: self.navigate_callback(tid),
        )

    def _check_file(self) -> str | None:
        file_path = self.app_state.current_file
        if not file_path or not os.path.exists(file_path):
            show_snackbar(self.page, "Select a PDF document above first (Ctrl+O)", "warning")
            return None
        if not file_path.lower().endswith(".pdf"):
            show_snackbar(self.page, "Quick actions require a valid PDF file", "error")
            return None
        return file_path

    def _quick_pdf_to_word(self, e):
        file_path = self._check_file()
        if not file_path:
            return

        def work():
            try:
                update_progress(self.progress_bar, self.progress_text, 0.2, "Converting PDF to Word layout...")
                from pdf2docx import Converter
                output_name = generate_output_filename(file_path, "word", ".docx")
                out_path = os.path.join(self.output_dir, output_name)
                cv = Converter(file_path)
                cv.convert(out_path)
                cv.close()
                update_progress(self.progress_bar, self.progress_text, 1.0, "Word document generated")
                show_snackbar(
                    self.page,
                    f"Converted to {output_name}",
                    "success",
                    action="Open Folder",
                    on_action=lambda e: open_folder(self.output_dir),
                )
            except Exception as err:
                show_snackbar(self.page, f"Conversion failed: {err}", "error")
            finally:
                time.sleep(0.8)
                reset_progress(self.progress_bar, self.progress_text)

        run_background(self.page, work)

    def _quick_compress(self, e):
        file_path = self._check_file()
        if not file_path:
            return

        def work():
            try:
                update_progress(self.progress_bar, self.progress_text, 0.3, "Deflating streams & optimizing images...")
                output_name = generate_output_filename(file_path, "compressed", ".pdf")
                out_path = os.path.join(self.output_dir, output_name)
                compress_pdf(file_path, out_path)
                orig_size = max(1, os.path.getsize(file_path))
                new_size = os.path.getsize(out_path)
                saved_pct = max(0, int((1 - (new_size / orig_size)) * 100))
                update_progress(self.progress_bar, self.progress_text, 1.0, f"Compressed ({saved_pct}% smaller)")
                show_snackbar(
                    self.page,
                    f"Saved {saved_pct}%: {output_name}",
                    "success",
                    action="Open Folder",
                    on_action=lambda e: open_folder(self.output_dir),
                )
            except Exception as err:
                show_snackbar(self.page, f"Compression failed: {err}", "error")
            finally:
                time.sleep(0.8)
                reset_progress(self.progress_bar, self.progress_text)

        run_background(self.page, work)

    def _quick_extract_images(self, e):
        file_path = self._check_file()
        if not file_path:
            return

        def work():
            try:
                update_progress(self.progress_bar, self.progress_text, 0.3, "Rendering pages at 150 DPI...")
                exported = export_pdf_images(file_path, self.output_dir, dpi=150, image_format="png")
                update_progress(self.progress_bar, self.progress_text, 1.0, f"Exported {len(exported)} page images")
                show_snackbar(
                    self.page,
                    f"Exported {len(exported)} page images to output folder",
                    "success",
                    action="Open Folder",
                    on_action=lambda e: open_folder(self.output_dir),
                )
            except Exception as err:
                show_snackbar(self.page, f"Export failed: {err}", "error")
            finally:
                time.sleep(0.8)
                reset_progress(self.progress_bar, self.progress_text)

        run_background(self.page, work)

    def _quick_encrypt_prompt(self, e):
        file_path = self._check_file()
        if not file_path:
            return

        is_dark = self._is_dark()
        pwd_field = ft.TextField(
            label="Password",
            password=True,
            can_reveal_password=True,
            autofocus=True,
        )

        def close_dialog(ev=None):
            if hasattr(self.page, "pop_dialog"):
                try:
                    self.page.pop_dialog()
                    return
                except Exception:
                    pass
            dialog.open = False
            self.page.update()

        def on_confirm(dialog_e):
            pwd = pwd_field.value
            if not pwd:
                show_snackbar(self.page, "Password cannot be empty", "warning")
                return
            close_dialog()

            def work():
                try:
                    update_progress(self.progress_bar, self.progress_text, 0.4, "Applying AES-256 encryption...")
                    output_name = generate_output_filename(file_path, "encrypted", ".pdf")
                    out_path = os.path.join(self.output_dir, output_name)
                    encrypt_pdf(file_path, out_path, user_password=pwd)
                    update_progress(self.progress_bar, self.progress_text, 1.0, "Document encrypted")
                    show_snackbar(
                        self.page,
                        f"Encrypted as {output_name}",
                        "success",
                        action="Open Folder",
                        on_action=lambda e: open_folder(self.output_dir),
                    )
                except Exception as err:
                    show_snackbar(self.page, f"Encryption failed: {err}", "error")
                finally:
                    time.sleep(0.8)
                    reset_progress(self.progress_bar, self.progress_text)

            run_background(self.page, work)

        dialog = ft.AlertDialog(
            title=ft.Row(
                [
                    ft.Icon(ft.Icons.LOCK_OUTLINE, color=ThemeTokens.warning(is_dark)),
                    ft.Text("Quick AES-256 Encryption", size=15, weight=ft.FontWeight.W_600),
                ],
                spacing=8,
            ),
            content=ft.Column(
                [
                    ft.Text("Enter a passphrase to protect this PDF document:", size=12),
                    pwd_field,
                ],
                tight=True,
                spacing=10,
            ),
            actions=[
                ft.TextButton("Cancel", on_click=close_dialog),
                primary_button("Encrypt Document", icon=ft.Icons.LOCK, on_click=on_confirm),
            ],
        )
        if hasattr(self.page, "show_dialog"):
            self.page.show_dialog(dialog)
        else:
            self.page.overlay.append(dialog)
            dialog.open = True
            self.page.update()
