"""Convert Studio workspace for PDF-Ops.

Modern Slate Utility: Format-aware conversion across PDF, Word, Excel,
Images, and local LibreOffice Office documents.
"""

from collections.abc import Callable
import os
from pathlib import Path
import sys
import time
import flet as ft

from pdf_ops.core.pdf_engine import (
    convert_images_to_pdf,
    convert_office_to_pdf,
    export_pdf_images,
    find_office_converter,
)
from pdf_ops.core.theme import (
    ThemeTokens,
    outlined_button,
    page_header,
    primary_button,
    section_card,
    status_banner,
)
from pdf_ops.core.utils import (
    generate_output_filename,
    open_folder,
    reset_progress,
    run_background,
    show_snackbar,
    update_progress,
)

try:
    import pymupdf as fitz

    sys.modules.setdefault("fitz", fitz)
    from pdf2docx import Converter as PDFToDocxConverter
    import openpyxl

    LIBRARIES_LOADED = True
except ImportError as e:
    print(f"Warning: Some conversion libraries could not be imported: {e}")
    LIBRARIES_LOADED = False


class PDFConverter:
    """Handles conversion between PDF and other formats."""

    def __init__(
        self,
        page,
        progress_bar,
        progress_text,
        output_dir,
        is_dark_supplier: Callable[[], bool] = lambda: True,
    ):
        self.page = page
        self.progress_bar = progress_bar
        self.progress_text = progress_text
        self.output_dir = output_dir
        self.is_dark_supplier = is_dark_supplier
        self.current_file = None

        self.conversion_types = {
            "PDF to Word": self.pdf_to_word,
            "Word to PDF": self.word_to_pdf,
            "PDF to Images": self.pdf_to_images,
            "Images to PDF": self.images_to_pdf,
            "PDF to Excel": self.pdf_to_excel,
            "Excel to PDF": self.excel_to_pdf,
            "PDF to PowerPoint": self.pdf_to_ppt,
            "PowerPoint to PDF": self.ppt_to_pdf,
        }

        self.format_extensions = {
            "PDF": ".pdf",
            "Word": ".docx",
            "Excel": ".xlsx",
            "PowerPoint": ".pptx",
            "Images": [".jpg", ".jpeg", ".png", ".webp"],
        }
        self.image_files = []

    def _is_dark(self) -> bool:
        return self.is_dark_supplier()

    def _allowed_conversions_for_file(self, file_path: str | None) -> list[str]:
        """Return conversion types compatible with the active file's extension."""
        if not file_path:
            return list(self.conversion_types.keys())

        ext = Path(file_path).suffix.lower()
        if ext == ".pdf":
            return ["PDF to Word", "PDF to Images", "PDF to Excel", "PDF to PowerPoint"]
        if ext in (".docx", ".doc"):
            return ["Word to PDF"]
        if ext in (".xlsx", ".xls"):
            return ["Excel to PDF"]
        if ext in (".pptx", ".ppt"):
            return ["PowerPoint to PDF"]
        if ext in (".jpg", ".jpeg", ".png", ".webp"):
            return ["Images to PDF"]
        return []

    def _set_status_banner(self, message: str | None, level: str = "info") -> None:
        """Show or hide an inline status/capability notice in the Convert workspace."""
        if not hasattr(self, "status_banner"):
            return
        if not message:
            self.status_banner.visible = False
            self.status_banner.content = None
            return

        banner = status_banner(message, level, self._is_dark())
        self.status_banner.content = banner.content
        self.status_banner.bgcolor = banner.bgcolor
        self.status_banner.border = banner.border
        self.status_banner.border_radius = banner.border_radius
        self.status_banner.padding = banner.padding
        self.status_banner.visible = True

    def _sync_conversion_state(self, update_page: bool = True) -> None:
        """Filter dropdown options, toggle option controls, and validate readiness."""
        if not hasattr(self, "conversion_dropdown"):
            return

        allowed = self._allowed_conversions_for_file(self.current_file)
        self.conversion_dropdown.options = [
            ft.dropdown.Option(conv_type) for conv_type in allowed
        ]

        if not allowed:
            self.conversion_dropdown.value = None
        elif self.conversion_dropdown.value not in allowed:
            self.conversion_dropdown.value = allowed[0]

        selected = self.conversion_dropdown.value

        if self.current_file and Path(self.current_file).suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
            if self.current_file not in self.image_files:
                self.image_files = [self.current_file]

        is_images_to_pdf = selected == "Images to PDF"
        is_pdf_to_images = selected == "PDF to Images"

        self.select_images_button.visible = is_images_to_pdf
        self.image_dpi.visible = is_pdf_to_images
        self.image_format.visible = is_pdf_to_images
        if hasattr(self, "image_options_row"):
            self.image_options_row.visible = is_pdf_to_images

        if is_images_to_pdf and self.image_files:
            self.selected_files_text.value = f"{len(self.image_files)} image(s) queued for PDF assembly"
            self.selected_files_text.visible = True
        else:
            self.selected_files_text.visible = False

        if not LIBRARIES_LOADED:
            self.convert_button.disabled = True
            self._set_status_banner(
                "Conversion libraries failed to load. Please reinstall requirements and restart.",
                "error",
            )
        elif self.current_file and not allowed:
            ext = Path(self.current_file).suffix or "unknown"
            self.convert_button.disabled = True
            self._set_status_banner(
                f"No conversions are supported for '{ext}' files.",
                "warning",
            )
        elif not selected:
            self.convert_button.disabled = True
            self._set_status_banner("Select a conversion target to continue.", "info")
        elif selected == "PDF to PowerPoint":
            self.convert_button.disabled = True
            self._set_status_banner(
                "PDF to PowerPoint conversion is not supported locally yet. Choose PDF to Word, PDF to Images, or PDF to Excel instead.",
                "warning",
            )
        elif selected in ("Word to PDF", "Excel to PDF", "PowerPoint to PDF") and not find_office_converter():
            self.convert_button.disabled = True
            self._set_status_banner(
                f"{selected} requires LibreOffice (soffice) on PATH, which was not detected on this system.",
                "warning",
            )
        elif is_images_to_pdf:
            has_images = bool(self.image_files)
            self.convert_button.disabled = not has_images
            self._set_status_banner(
                None if has_images else "Click 'Select Images' to choose one or more image files to combine into a PDF.",
                "info",
            )
        elif not self.current_file or not os.path.exists(self.current_file):
            self.convert_button.disabled = True
            self._set_status_banner(
                "Select a document above (Ctrl+O) to run this conversion.",
                "info",
            )
        else:
            self.convert_button.disabled = False
            self._set_status_banner(None)

        if update_page:
            try:
                if self.page:
                    self.page.update()
            except Exception:
                pass

    def _on_conversion_change(self, e):
        """Handle conversion dropdown selection in Flet 1.x."""
        self._sync_conversion_state(update_page=True)

    def build_ui(self):
        """Build the responsive Convert Studio UI."""
        is_dark = self._is_dark()

        self.conversion_dropdown = ft.Dropdown(
            label="Conversion Target",
            hint_text="Choose output format",
            options=[ft.dropdown.Option(conv_type) for conv_type in self.conversion_types.keys()],
            expand=True,
            autofocus=True,
            on_select=self._on_conversion_change,
        )

        self.image_dpi = ft.Dropdown(
            label="Resolution (DPI)",
            options=[ft.dropdown.Option(str(value)) for value in (72, 150, 300)],
            value="150",
            expand=True,
            visible=False,
        )
        self.image_format = ft.Dropdown(
            label="Output Image Format",
            options=[ft.dropdown.Option(value.upper()) for value in ("png", "jpeg", "webp")],
            value="PNG",
            expand=True,
            visible=False,
        )
        self.image_options_row = ft.ResponsiveRow(
            [
                ft.Container(self.image_dpi, col={"xs": 12, "sm": 6}),
                ft.Container(self.image_format, col={"xs": 12, "sm": 6}),
            ],
            spacing=12,
            run_spacing=10,
            visible=False,
        )

        self.convert_button = primary_button(
            "Run Conversion",
            icon=ft.Icons.SWAP_HORIZ,
            on_click=self.start_conversion,
            disabled=True,
        )

        self.multiple_file_picker = ft.FilePicker(on_result=self.on_multiple_files_selected)
        if self.multiple_file_picker not in self.page.services:
            self.page.services.append(self.multiple_file_picker)

        self.select_images_button = ft.OutlinedButton(
            "Select Images",
            icon=ft.Icons.PHOTO_LIBRARY,
            action=ft.PickFiles(
                self.multiple_file_picker,
                dialog_title="Select Images — PDF-Ops",
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["jpg", "jpeg", "png", "webp"],
                allow_multiple=True,
            ),
            visible=False,
            style=ft.ButtonStyle(
                shape=ft.RoundedRectangleBorder(radius=ThemeTokens.RADIUS_SM),
            ),
        )

        self.selected_files_text = ft.Text(
            "No files selected",
            size=12,
            color=ThemeTokens.text_secondary(is_dark),
            visible=False,
        )

        self.status_banner = ft.Container(visible=False)
        self._sync_conversion_state(update_page=False)

        config_card = section_card(
            title="Conversion Configuration",
            subtitle="Compatible options filter automatically based on your active document",
            icon=ft.Icons.TUNE,
            is_dark=is_dark,
            content=ft.Column(
                [
                    ft.Row([self.conversion_dropdown]),
                    self.image_options_row,
                    ft.Row(
                        [self.select_images_button, self.selected_files_text],
                        spacing=10,
                        wrap=True,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    self.status_banner,
                    ft.Row(
                        [self.convert_button],
                        alignment=ft.MainAxisAlignment.END,
                    ),
                ],
                spacing=12,
            ),
        )

        guidance_card = section_card(
            title="Local Engine Notes",
            icon=ft.Icons.INFO_OUTLINE,
            is_dark=is_dark,
            bgcolor=ThemeTokens.bg_card(is_dark),
            padding=14,
            content=ft.Column(
                [
                    ft.Text(
                        "• PDF to Word preserves layout paragraphs, embedded images, and tables offline via pdf2docx.",
                        size=12,
                        color=ThemeTokens.text_secondary(is_dark),
                    ),
                    ft.Text(
                        "• PDF to Excel extracts detected structured tables into separate worksheets (.xlsx).",
                        size=12,
                        color=ThemeTokens.text_secondary(is_dark),
                    ),
                    ft.Text(
                        "• Office-to-PDF conversions (DOCX, XLSX, PPTX) run through a locally installed LibreOffice binary.",
                        size=12,
                        color=ThemeTokens.text_secondary(is_dark),
                    ),
                ],
                spacing=6,
            ),
        )

        return ft.Column(
            [
                page_header(
                    title="Convert Studio",
                    subtitle="Transform PDFs to and from Word, Excel, and high-DPI images on-device",
                    icon=ft.Icons.SWAP_HORIZ,
                    is_dark=is_dark,
                    badge_text="Format Router",
                    badge_bg=ThemeTokens.primary_bg(is_dark),
                    badge_fg=ThemeTokens.primary(is_dark),
                ),
                config_card,
                guidance_card,
            ],
            spacing=14,
            tight=True,
        )

    def on_multiple_files_selected(self, e):
        """Handle multiple file selection for image to PDF conversion."""
        if e.files:
            self.image_files = [f.path for f in e.files if f.path]
            self._sync_conversion_state(update_page=True)

    def start_conversion(self, e):
        """Start the conversion process in a separate thread."""
        if not LIBRARIES_LOADED:
            show_snackbar(
                self.page,
                "Error: Required libraries are missing. Please reinstall them and restart the app.",
                "error",
            )
            return

        if not self.conversion_dropdown.value:
            show_snackbar(self.page, "Please select a conversion type", "warning")
            return

        if self.conversion_dropdown.value != "Images to PDF" and not self.current_file:
            show_snackbar(self.page, "Please select a file first", "warning")
            return

        if self.conversion_dropdown.value != "Images to PDF":
            input_format = self.conversion_dropdown.value.split(" to ")[0]
            if input_format == "PDF" and not self.current_file.lower().endswith(".pdf"):
                show_snackbar(self.page, "Please select a PDF file", "warning")
                return
            if input_format == "Word" and not self.current_file.lower().endswith((".docx", ".doc")):
                show_snackbar(self.page, "Please select a Word file", "warning")
                return
            if input_format == "Excel" and not self.current_file.lower().endswith((".xlsx", ".xls")):
                show_snackbar(self.page, "Please select an Excel file", "warning")
                return
            if input_format == "PowerPoint" and not self.current_file.lower().endswith((".pptx", ".ppt")):
                show_snackbar(self.page, "Please select a PowerPoint file", "warning")
                return

        run_background(self.page, self.conversion_types[self.conversion_dropdown.value])

    def set_current_file(self, file_path):
        """Receive the active file selection from the application shell."""
        self.current_file = file_path or None
        self.image_files = []
        self._sync_conversion_state(update_page=True)

    def pdf_to_word(self):
        """Convert PDF to Word document."""
        try:
            update_progress(self.progress_bar, self.progress_text, 0.1, "Starting PDF to Word conversion...")
            output_file = os.path.join(
                self.output_dir,
                generate_output_filename(self.current_file, "to_word", ".docx"),
            )
            update_progress(self.progress_bar, self.progress_text, 0.3, "Converting PDF to Word...")
            converter = PDFToDocxConverter(self.current_file)
            converter.convert(output_file)
            converter.close()
            update_progress(self.progress_bar, self.progress_text, 1.0, "Conversion complete")
            time.sleep(0.8)
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(
                self.page,
                f"Converted to Word: {os.path.basename(output_file)}",
                "success",
                action="Open Folder",
                on_action=lambda e: open_folder(self.output_dir),
            )
        except Exception as e:
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(self.page, f"Error converting PDF to Word: {e}", "error")

    def word_to_pdf(self):
        self._office_to_pdf("Word")

    def pdf_to_images(self):
        """Convert PDF to a series of images."""
        try:
            update_progress(self.progress_bar, self.progress_text, 0.1, "Starting PDF to Images export...")
            base_name = os.path.splitext(os.path.basename(self.current_file))[0]
            output_dir = os.path.join(self.output_dir, f"{base_name}_images")
            os.makedirs(output_dir, exist_ok=True)
            dpi = int(self.image_dpi.value)
            image_format = self.image_format.value.lower()
            update_progress(self.progress_bar, self.progress_text, 0.3, f"Rendering pages at {dpi} DPI...")
            image_paths = export_pdf_images(self.current_file, output_dir, dpi, image_format)
            total_pages = len(image_paths)
            for i, _ in enumerate(image_paths):
                progress = 0.3 + 0.6 * ((i + 1) / max(1, total_pages))
                update_progress(
                    self.progress_bar,
                    self.progress_text,
                    progress,
                    f"Rendering page {i + 1} of {total_pages} at {dpi} DPI...",
                )
            update_progress(self.progress_bar, self.progress_text, 1.0, "Export complete")
            time.sleep(0.8)
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(
                self.page,
                f"Exported {total_pages} images to {os.path.basename(output_dir)}",
                "success",
                action="Open Folder",
                on_action=lambda e: open_folder(output_dir),
            )
        except Exception as e:
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(self.page, f"Error converting PDF to images: {e}", "error")

    def images_to_pdf(self):
        """Convert a series of images to a PDF."""
        try:
            if not getattr(self, "image_files", None):
                show_snackbar(self.page, "Please select images first", "warning")
                return
            update_progress(self.progress_bar, self.progress_text, 0.1, "Starting Images to PDF conversion...")
            output_file = os.path.join(
                self.output_dir,
                f"images_to_pdf_{time.strftime('%Y%m%d_%H%M%S')}.pdf",
            )
            total_images = len(self.image_files)
            update_progress(self.progress_bar, self.progress_text, 0.4, f"Assembling {total_images} images...")
            convert_images_to_pdf(self.image_files, output_file)
            update_progress(self.progress_bar, self.progress_text, 1.0, "PDF assembled")
            time.sleep(0.6)
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(
                self.page,
                f"Assembled {total_images} images into {os.path.basename(output_file)}",
                "success",
                action="Open Folder",
                on_action=lambda e: open_folder(self.output_dir),
            )
            self.image_files = []
            self._sync_conversion_state(update_page=True)
        except Exception as e:
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(self.page, f"Error converting images to PDF: {e}", "error")

    def pdf_to_excel(self):
        """Extract detected PDF tables into individual Excel worksheets."""
        try:
            update_progress(self.progress_bar, self.progress_text, 0.1, "Detecting tables in PDF...")
            output_file = os.path.join(
                self.output_dir,
                generate_output_filename(self.current_file, "to_excel", ".xlsx"),
            )
            workbook = openpyxl.Workbook()
            workbook.remove(workbook.active)
            table_count = 0
            with fitz.open(self.current_file) as document:
                for page_number, page in enumerate(document, start=1):
                    tables = page.find_tables().tables
                    for table_number, table in enumerate(tables, start=1):
                        worksheet = workbook.create_sheet(f"Page {page_number} Table {table_number}")
                        for row in table.extract():
                            worksheet.append([cell or "" for cell in row])
                        table_count += 1
                    update_progress(
                        self.progress_bar,
                        self.progress_text,
                        0.1 + (0.8 * page_number / max(1, document.page_count)),
                        f"Scanning page {page_number} of {document.page_count}...",
                    )
            if not table_count:
                raise ValueError("No extractable tables were found in this PDF")
            workbook.save(output_file)
            update_progress(self.progress_bar, self.progress_text, 1.0, "Excel export complete")
            time.sleep(0.6)
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(
                self.page,
                f"Extracted {table_count} table(s) to {os.path.basename(output_file)}",
                "success",
                action="Open Folder",
                on_action=lambda e: open_folder(self.output_dir),
            )
        except Exception as e:
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(self.page, f"Error converting PDF to Excel: {e}", "error")

    def excel_to_pdf(self):
        self._office_to_pdf("Excel")

    def pdf_to_ppt(self):
        """Report that this conversion requires a dedicated external engine."""
        show_snackbar(self.page, "PDF to PowerPoint is not available locally yet; no placeholder file was created.", "info")

    def ppt_to_pdf(self):
        self._office_to_pdf("PowerPoint")

    def _office_to_pdf(self, source_kind):
        """Convert Office files through an installed local LibreOffice binary."""
        try:
            update_progress(self.progress_bar, self.progress_text, 0.1, f"Converting {source_kind} to PDF...")
            output = convert_office_to_pdf(self.current_file, self.output_dir)
            update_progress(self.progress_bar, self.progress_text, 1.0, "Conversion complete")
            time.sleep(0.6)
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(
                self.page,
                f"Converted {source_kind} to {os.path.basename(output)}",
                "success",
                action="Open Folder",
                on_action=lambda e: open_folder(self.output_dir),
            )
        except Exception as error:
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(self.page, f"{source_kind} to PDF unavailable: {error}", "warning")
