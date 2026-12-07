"""Merge, Split, Extract & Compress workspace for PDF-Ops.

Modern Slate Utility: Multi-file merge queue, range/bookmark splitting,
selective extraction, and stream compression.
"""

from collections.abc import Callable
import os
import time
import flet as ft
import PyPDF2

from pdf_ops.core.pdf_engine import compress_pdf, inspect_pdf, parse_page_ranges
from pdf_ops.core.theme import (
    ThemeTokens,
    make_badge,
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


class PDFMerger:
    """Handles PDF merging, splitting, extraction, and compression operations."""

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
        self.pdf_files = []

        self.pdf_picker = ft.FilePicker(on_result=self.on_pdfs_selected)
        if self.pdf_picker not in self.page.services:
            self.page.services.append(self.pdf_picker)

    def _is_dark(self) -> bool:
        return self.is_dark_supplier()

    def set_current_file(self, file_path):
        """Receive the active file selection from the application shell."""
        self.current_file = file_path

    def build_ui(self):
        """Build the responsive Merge, Split & Compress UI."""
        is_dark = self._is_dark()

        self.operation_tabs = ft.Tabs(
            length=4,
            selected_index=0,
            animation_duration=200,
            expand=True,
            content=ft.Column(
                expand=True,
                spacing=12,
                controls=[
                    ft.TabBar(
                        tabs=[
                            ft.Tab(label="Merge PDFs", icon=ft.Icons.CALL_MERGE),
                            ft.Tab(label="Split PDF", icon=ft.Icons.CALL_SPLIT),
                            ft.Tab(label="Extract Pages", icon=ft.Icons.CONTENT_COPY),
                            ft.Tab(label="Compress PDF", icon=ft.Icons.COMPRESS),
                        ]
                    ),
                    ft.TabBarView(
                        expand=True,
                        controls=[
                            self._build_merge_ui(is_dark),
                            self._build_split_ui(is_dark),
                            self._build_extract_ui(is_dark),
                            self._build_compress_ui(is_dark),
                        ],
                    ),
                ],
            ),
        )

        return ft.Column(
            [
                page_header(
                    title="Merge, Split & Compress",
                    subtitle="Combine multi-file queues, split by range or bookmarks, extract pages, or deflate streams",
                    icon=ft.Icons.CALL_MERGE,
                    is_dark=is_dark,
                    badge_text="4 Workflows",
                    badge_bg=ThemeTokens.primary_bg(is_dark),
                    badge_fg=ThemeTokens.primary(is_dark),
                ),
                ft.Container(
                    content=self.operation_tabs,
                    height=520,
                    padding=14,
                    border_radius=ThemeTokens.RADIUS_MD,
                    bgcolor=ThemeTokens.bg_surface(is_dark),
                    border=ft.Border.all(1, ThemeTokens.border_muted(is_dark)),
                ),
            ],
            spacing=14,
            expand=True,
        )

    def _build_merge_ui(self, is_dark: bool):
        """Build the UI for merging PDFs."""
        self.select_pdfs_button = ft.OutlinedButton(
            "Add PDFs to Merge Queue",
            icon=ft.Icons.FILE_COPY,
            action=ft.PickFiles(
                self.pdf_picker,
                dialog_title="Select PDFs to Merge — PDF-Ops",
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["pdf"],
                allow_multiple=True,
            ),
            style=ft.ButtonStyle(
                shape=ft.RoundedRectangleBorder(radius=ThemeTokens.RADIUS_SM),
            ),
        )

        self.selected_pdfs_list = ft.ListView(
            spacing=6,
            height=220,
            padding=8,
        )

        self.merge_button = primary_button(
            "Merge PDFs",
            icon=ft.Icons.MERGE_TYPE,
            on_click=self.start_merge,
            disabled=True,
        )

        self.move_up_button = ft.IconButton(
            icon=ft.Icons.ARROW_UPWARD,
            tooltip="Move file up",
            on_click=self.move_file_up,
            disabled=True,
        )
        self.move_down_button = ft.IconButton(
            icon=ft.Icons.ARROW_DOWNWARD,
            tooltip="Move file down",
            on_click=self.move_file_down,
            disabled=True,
        )
        self.remove_file_button = ft.IconButton(
            icon=ft.Icons.DELETE_OUTLINE,
            icon_color=ThemeTokens.danger(is_dark),
            tooltip="Remove selected file",
            on_click=self.remove_file,
            disabled=True,
        )

        return ft.Column(
            [
                ft.Row(
                    [
                        self.select_pdfs_button,
                        ft.Text(
                            "Select 2 or more PDFs, then reorder before merging",
                            size=12,
                            color=ThemeTokens.text_secondary(is_dark),
                        ),
                    ],
                    spacing=12,
                    wrap=True,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                ft.Container(
                    content=self.selected_pdfs_list,
                    border=ft.Border.all(1, ThemeTokens.border_muted(is_dark)),
                    border_radius=ThemeTokens.RADIUS_SM,
                    bgcolor=ThemeTokens.bg_card(is_dark),
                ),
                ft.Row(
                    [
                        self.move_up_button,
                        self.move_down_button,
                        self.remove_file_button,
                        ft.Container(expand=True),
                        self.merge_button,
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
            ],
            spacing=12,
            scroll=ft.ScrollMode.AUTO,
        )

    def _build_split_ui(self, is_dark: bool):
        """Build the UI for splitting PDFs."""
        self.split_dropdown = ft.Dropdown(
            label="Split Method",
            options=[
                ft.dropdown.Option("Split by page count"),
                ft.dropdown.Option("Split into individual pages"),
                ft.dropdown.Option("Split by bookmarks"),
                ft.dropdown.Option("Split by custom range"),
            ],
            expand=True,
            value="Split by page count",
        )

        self.pages_per_file = ft.TextField(
            label="Pages per Output PDF",
            value="1",
            expand=True,
            keyboard_type=ft.KeyboardType.NUMBER,
        )
        self.split_range = ft.TextField(
            label="Custom Page Ranges",
            hint_text="e.g., 1-3, 5, 8-end",
            expand=True,
            visible=False,
        )

        self.split_button = primary_button(
            "Split PDF",
            icon=ft.Icons.CALL_SPLIT,
            on_click=self.start_split,
        )

        def on_split_method_change(e):
            self.pages_per_file.visible = self.split_dropdown.value == "Split by page count"
            self.split_range.visible = self.split_dropdown.value == "Split by custom range"
            self.page.update()

        self.split_dropdown.on_select = on_split_method_change

        return ft.Column(
            [
                ft.Text(
                    "Split the active PDF into separate files inside a timestamped folder",
                    size=12,
                    color=ThemeTokens.text_secondary(is_dark),
                ),
                ft.Row([self.split_dropdown]),
                ft.Row([self.pages_per_file]),
                ft.Row([self.split_range]),
                ft.Row([self.split_button], alignment=ft.MainAxisAlignment.END),
            ],
            spacing=14,
            scroll=ft.ScrollMode.AUTO,
        )

    def _build_extract_ui(self, is_dark: bool):
        """Build the UI for extracting specific pages."""
        self.page_range = ft.TextField(
            label="Page Range to Extract",
            hint_text="e.g., 1-3, 5, 7-9",
            expand=True,
        )

        self.extract_button = primary_button(
            "Extract Pages",
            icon=ft.Icons.FILE_COPY,
            on_click=self.start_extract,
        )

        return ft.Column(
            [
                ft.Text(
                    "Extract a subset of pages into a new standalone PDF",
                    size=12,
                    color=ThemeTokens.text_secondary(is_dark),
                ),
                ft.Row([self.page_range]),
                ft.Row([self.extract_button], alignment=ft.MainAxisAlignment.END),
            ],
            spacing=14,
            scroll=ft.ScrollMode.AUTO,
        )

    def _build_compress_ui(self, is_dark: bool):
        """Build the UI for compressing PDFs."""
        self.compression_level = ft.Slider(
            min=1,
            max=5,
            divisions=4,
            label="Level {value}",
            value=3,
            expand=True,
        )
        self.image_quality = ft.Slider(
            min=10,
            max=100,
            divisions=9,
            label="{value}%",
            value=85,
            expand=True,
        )
        self.compress_button = primary_button(
            "Compress PDF",
            icon=ft.Icons.COMPRESS,
            on_click=self.start_compress,
        )

        return ft.Column(
            [
                ft.Text(
                    "Deflate content streams and optimize embedded resources",
                    size=12,
                    color=ThemeTokens.text_secondary(is_dark),
                ),
                section_card(
                    is_dark=is_dark,
                    bgcolor=ThemeTokens.bg_card(is_dark),
                    padding=12,
                    content=ft.Column(
                        [
                            ft.Text("Compression Level", size=12, weight=ft.FontWeight.W_600, color=ThemeTokens.text_primary(is_dark)),
                            ft.Row(
                                [
                                    ft.Text("Low", size=11, color=ThemeTokens.text_muted(is_dark)),
                                    self.compression_level,
                                    ft.Text("High", size=11, color=ThemeTokens.text_muted(is_dark)),
                                ],
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            ),
                            ft.Text("Target Image Quality", size=12, weight=ft.FontWeight.W_600, color=ThemeTokens.text_primary(is_dark)),
                            ft.Row(
                                [
                                    ft.Text("Small", size=11, color=ThemeTokens.text_muted(is_dark)),
                                    self.image_quality,
                                    ft.Text("Crisp", size=11, color=ThemeTokens.text_muted(is_dark)),
                                ],
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            ),
                        ],
                        spacing=8,
                    ),
                ),
                ft.Row([self.compress_button], alignment=ft.MainAxisAlignment.END),
            ],
            spacing=14,
            scroll=ft.ScrollMode.AUTO,
        )

    def on_pdfs_selected(self, e):
        """Handle PDF selection for merging."""
        if e.files:
            self.pdf_files = [f.path for f in e.files]
            self._update_pdf_list()
            self.merge_button.disabled = len(self.pdf_files) < 2
            self.page.update()

    def _update_pdf_list(self):
        """Update the list of selected PDFs with inspected page counts and file sizes."""
        is_dark = self._is_dark()
        self.selected_pdfs_list.controls.clear()

        for i, pdf_path in enumerate(self.pdf_files):
            file_name = os.path.basename(pdf_path)
            detail = ""
            try:
                info = inspect_pdf(pdf_path)
                page_count = info["page_count"]
                size_kb = info["file_size"] / 1024
                pages_label = f"{page_count} page{'s' if page_count != 1 else ''}"
                detail = f"{pages_label} • {size_kb:.1f} KB"
            except Exception:
                pass

            self.selected_pdfs_list.controls.append(
                ft.Container(
                    content=ft.Row(
                        [
                            make_badge(f"#{i + 1}", ThemeTokens.bg_hover(is_dark), ThemeTokens.text_primary(is_dark)),
                            ft.Text(
                                file_name,
                                size=12,
                                weight=ft.FontWeight.W_600,
                                color=ThemeTokens.text_primary(is_dark),
                                overflow=ft.TextOverflow.ELLIPSIS,
                                expand=True,
                            ),
                            ft.Text(
                                detail,
                                size=11,
                                font_family="monospace",
                                color=ThemeTokens.text_muted(is_dark),
                            ),
                        ],
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    bgcolor=ThemeTokens.bg_surface(is_dark),
                    border=ft.Border.all(1, ThemeTokens.border(is_dark)),
                    padding=padding_symmetric(horizontal=10, vertical=8),
                    border_radius=ThemeTokens.RADIUS_SM,
                    data=i,
                    on_click=self._select_file_item,
                )
            )

        self.page.update()

    def _select_file_item(self, e):
        """Handle file selection in the merge list."""
        is_dark = self._is_dark()
        for item in self.selected_pdfs_list.controls:
            if hasattr(item, "selected") and item.selected:
                item.selected = False
                item.border = ft.Border.all(1, ThemeTokens.border(is_dark))
                item.bgcolor = ThemeTokens.bg_surface(is_dark)

        e.control.selected = True
        e.control.border = ft.Border.all(2, ThemeTokens.primary(is_dark))
        e.control.bgcolor = ThemeTokens.primary_bg(is_dark)

        self.move_up_button.disabled = e.control.data == 0
        self.move_down_button.disabled = e.control.data == len(self.pdf_files) - 1
        self.remove_file_button.disabled = False

        self.page.update()

    def move_file_up(self, e):
        """Move selected file up in the list."""
        is_dark = self._is_dark()
        selected_idx = None
        for item in self.selected_pdfs_list.controls:
            if hasattr(item, "selected") and item.selected:
                selected_idx = item.data
                break

        if selected_idx is not None and selected_idx > 0:
            self.pdf_files[selected_idx], self.pdf_files[selected_idx - 1] = (
                self.pdf_files[selected_idx - 1],
                self.pdf_files[selected_idx],
            )
            self._update_pdf_list()
            target = self.selected_pdfs_list.controls[selected_idx - 1]
            target.selected = True
            target.border = ft.Border.all(2, ThemeTokens.primary(is_dark))
            target.bgcolor = ThemeTokens.primary_bg(is_dark)

            self.move_up_button.disabled = selected_idx - 1 == 0
            self.move_down_button.disabled = selected_idx - 1 == len(self.pdf_files) - 1
            self.page.update()

    def move_file_down(self, e):
        """Move selected file down in the list."""
        is_dark = self._is_dark()
        selected_idx = None
        for item in self.selected_pdfs_list.controls:
            if hasattr(item, "selected") and item.selected:
                selected_idx = item.data
                break

        if selected_idx is not None and selected_idx < len(self.pdf_files) - 1:
            self.pdf_files[selected_idx], self.pdf_files[selected_idx + 1] = (
                self.pdf_files[selected_idx + 1],
                self.pdf_files[selected_idx],
            )
            self._update_pdf_list()
            target = self.selected_pdfs_list.controls[selected_idx + 1]
            target.selected = True
            target.border = ft.Border.all(2, ThemeTokens.primary(is_dark))
            target.bgcolor = ThemeTokens.primary_bg(is_dark)

            self.move_up_button.disabled = selected_idx + 1 == 0
            self.move_down_button.disabled = selected_idx + 1 == len(self.pdf_files) - 1
            self.page.update()

    def remove_file(self, e):
        """Remove selected file from the list."""
        selected_idx = None
        for item in self.selected_pdfs_list.controls:
            if hasattr(item, "selected") and item.selected:
                selected_idx = item.data
                break

        if selected_idx is not None:
            self.pdf_files.pop(selected_idx)
            self._update_pdf_list()
            self.merge_button.disabled = len(self.pdf_files) < 2
            self.move_up_button.disabled = True
            self.move_down_button.disabled = True
            self.remove_file_button.disabled = True
            self.page.update()

    def start_merge(self, e):
        """Start the PDF merging process."""
        if len(self.pdf_files) < 2:
            show_snackbar(self.page, "Please select at least 2 PDF files to merge", "warning")
            return
        run_background(self.page, self._merge_pdfs)

    def _merge_pdfs(self):
        """Merge multiple PDF files."""
        try:
            update_progress(self.progress_bar, self.progress_text, 0.1, "Starting PDF merge...")
            output_file = os.path.join(
                self.output_dir,
                f"merged_pdf_{time.strftime('%Y%m%d_%H%M%S')}.pdf",
            )
            pdf_merger = PyPDF2.PdfMerger()
            for i, pdf_file in enumerate(self.pdf_files):
                update_progress(
                    self.progress_bar,
                    self.progress_text,
                    0.1 + 0.8 * (i / len(self.pdf_files)),
                    f"Adding file {i + 1} of {len(self.pdf_files)}: {os.path.basename(pdf_file)}",
                )
                with open(pdf_file, "rb") as f:
                    pdf_merger.append(f)

            update_progress(self.progress_bar, self.progress_text, 0.9, "Writing merged PDF...")
            with open(output_file, "wb") as f:
                pdf_merger.write(f)
            pdf_merger.close()

            update_progress(self.progress_bar, self.progress_text, 1.0, "Merge complete")
            time.sleep(0.6)
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(
                self.page,
                f"Merged: {os.path.basename(output_file)}",
                "success",
                action="Open Folder",
                on_action=lambda e: open_folder(self.output_dir),
            )
        except Exception as e:
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(self.page, f"Error merging PDFs: {e}", "error")

    def start_split(self, e):
        """Start the PDF splitting process."""
        if not self.current_file:
            show_snackbar(self.page, "Please select a PDF file first", "warning")
            return
        if not self.current_file.lower().endswith(".pdf"):
            show_snackbar(self.page, "Please select a PDF file", "warning")
            return
        run_background(self.page, self._split_pdf)

    def _split_pdf(self):
        """Split a PDF file into multiple parts."""
        try:
            update_progress(self.progress_bar, self.progress_text, 0.1, "Starting PDF split...")
            split_method = self.split_dropdown.value

            with open(self.current_file, "rb") as f:
                pdf_reader = PyPDF2.PdfReader(f)
                total_pages = len(pdf_reader.pages)

                if total_pages < 2:
                    show_snackbar(self.page, "PDF has only one page, nothing to split", "warning")
                    reset_progress(self.progress_bar, self.progress_text)
                    return

                base_name = os.path.splitext(os.path.basename(self.current_file))[0]
                timestamp = time.strftime("%Y%m%d_%H%M%S")
                output_dir = os.path.join(self.output_dir, f"{base_name}_split_{timestamp}")
                os.makedirs(output_dir, exist_ok=True)

                if split_method == "Split into individual pages":
                    for i in range(total_pages):
                        update_progress(
                            self.progress_bar,
                            self.progress_text,
                            0.1 + 0.8 * ((i + 1) / total_pages),
                            f"Extracting page {i + 1} of {total_pages}...",
                        )
                        writer = PyPDF2.PdfWriter()
                        writer.add_page(pdf_reader.pages[i])
                        out_path = os.path.join(output_dir, f"{base_name}_page_{i + 1}.pdf")
                        with open(out_path, "wb") as out_f:
                            writer.write(out_f)
                    show_snackbar(
                        self.page,
                        f"Split {total_pages} pages into {os.path.basename(output_dir)}",
                        "success",
                        action="Open Folder",
                        on_action=lambda e: open_folder(output_dir),
                    )
                elif split_method == "Split by page count":
                    try:
                        pages_per_file = int(self.pages_per_file.value)
                        if pages_per_file < 1:
                            raise ValueError("Pages per file must be at least 1")
                    except ValueError:
                        show_snackbar(self.page, "Please enter a valid number of pages per file", "error")
                        reset_progress(self.progress_bar, self.progress_text)
                        return

                    num_files = (total_pages + pages_per_file - 1) // pages_per_file
                    for i in range(num_files):
                        update_progress(
                            self.progress_bar,
                            self.progress_text,
                            0.1 + 0.8 * ((i + 1) / num_files),
                            f"Creating part {i + 1} of {num_files}...",
                        )
                        writer = PyPDF2.PdfWriter()
                        start_page = i * pages_per_file
                        end_page = min((i + 1) * pages_per_file, total_pages)
                        for page_num in range(start_page, end_page):
                            writer.add_page(pdf_reader.pages[page_num])
                        out_path = os.path.join(output_dir, f"{base_name}_part_{i + 1}.pdf")
                        with open(out_path, "wb") as out_f:
                            writer.write(out_f)
                    show_snackbar(
                        self.page,
                        f"Split into {num_files} parts in {os.path.basename(output_dir)}",
                        "success",
                        action="Open Folder",
                        on_action=lambda e: open_folder(output_dir),
                    )
                elif split_method == "Split by bookmarks":
                    starts = self._bookmark_starts(pdf_reader)
                    if not starts:
                        raise ValueError("No top-level bookmarks were found")
                    if 0 not in starts:
                        starts.insert(0, 0)
                    for index, start in enumerate(starts):
                        end = starts[index + 1] if index + 1 < len(starts) else total_pages
                        writer = PyPDF2.PdfWriter()
                        for page_number in range(start, end):
                            writer.add_page(pdf_reader.pages[page_number])
                        with open(os.path.join(output_dir, f"{base_name}_chapter_{index + 1}.pdf"), "wb") as out_f:
                            writer.write(out_f)
                    show_snackbar(
                        self.page,
                        f"Split into {len(starts)} bookmark chapters",
                        "success",
                        action="Open Folder",
                        on_action=lambda e: open_folder(output_dir),
                    )
                elif split_method == "Split by custom range":
                    page_numbers = parse_page_ranges(self.split_range.value, total_pages)
                    writer = PyPDF2.PdfWriter()
                    for page_number in page_numbers:
                        writer.add_page(pdf_reader.pages[page_number - 1])
                    selected_output = os.path.join(output_dir, f"{base_name}_selected_pages.pdf")
                    with open(selected_output, "wb") as out_f:
                        writer.write(out_f)
                    show_snackbar(
                        self.page,
                        f"Extracted {len(page_numbers)} pages",
                        "success",
                        action="Open Folder",
                        on_action=lambda e: open_folder(output_dir),
                    )

            update_progress(self.progress_bar, self.progress_text, 1.0, "Split complete")
            time.sleep(0.6)
            reset_progress(self.progress_bar, self.progress_text)
        except Exception as e:
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(self.page, f"Error splitting PDF: {e}", "error")

    def start_extract(self, e):
        """Start the page extraction process."""
        if not self.current_file:
            show_snackbar(self.page, "Please select a PDF file first", "warning")
            return
        if not self.current_file.lower().endswith(".pdf"):
            show_snackbar(self.page, "Please select a PDF file", "warning")
            return
        if not self.page_range.value:
            show_snackbar(self.page, "Please enter a page range", "warning")
            return
        run_background(self.page, self._extract_pages)

    def _extract_pages(self):
        """Extract specific pages from a PDF."""
        try:
            update_progress(self.progress_bar, self.progress_text, 0.1, "Extracting pages...")
            with open(self.current_file, "rb") as f:
                pdf_reader = PyPDF2.PdfReader(f)
                total_pages = len(pdf_reader.pages)
                page_numbers = parse_page_ranges(self.page_range.value, total_pages)
                if not page_numbers:
                    show_snackbar(self.page, "No valid pages in the specified range", "warning")
                    reset_progress(self.progress_bar, self.progress_text)
                    return

                writer = PyPDF2.PdfWriter()
                for i, page_num in enumerate(page_numbers):
                    update_progress(
                        self.progress_bar,
                        self.progress_text,
                        0.1 + 0.8 * ((i + 1) / len(page_numbers)),
                        f"Extracting page {page_num}...",
                    )
                    writer.add_page(pdf_reader.pages[page_num - 1])

                base_name = os.path.splitext(os.path.basename(self.current_file))[0]
                timestamp = time.strftime("%Y%m%d_%H%M%S")
                output_file = os.path.join(self.output_dir, f"{base_name}_extracted_{timestamp}.pdf")
                with open(output_file, "wb") as out_f:
                    writer.write(out_f)

                update_progress(self.progress_bar, self.progress_text, 1.0, "Extraction complete")
                time.sleep(0.6)
                reset_progress(self.progress_bar, self.progress_text)
                show_snackbar(
                    self.page,
                    f"Extracted {len(page_numbers)} pages: {os.path.basename(output_file)}",
                    "success",
                    action="Open Folder",
                    on_action=lambda e: open_folder(self.output_dir),
                )
        except Exception as e:
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(self.page, f"Error extracting pages: {e}", "error")

    def start_compress(self, e):
        """Start the PDF compression process."""
        if not self.current_file:
            show_snackbar(self.page, "Please select a PDF file first", "warning")
            return
        if not self.current_file.lower().endswith(".pdf"):
            show_snackbar(self.page, "Please select a PDF file", "warning")
            return
        run_background(self.page, self._compress_pdf)

    def _compress_pdf(self):
        """Compress a PDF file."""
        try:
            update_progress(self.progress_bar, self.progress_text, 0.2, "Analyzing PDF streams...")
            output_file = os.path.join(
                self.output_dir,
                generate_output_filename(self.current_file, "compressed", ".pdf"),
            )
            original_size = os.path.getsize(self.current_file)
            update_progress(self.progress_bar, self.progress_text, 0.6, "Deflating and saving...")
            compress_pdf(self.current_file, output_file)
            new_size = os.path.getsize(output_file)
            reduction_percent = ((original_size - new_size) / original_size) * 100 if original_size > 0 else 0

            update_progress(self.progress_bar, self.progress_text, 1.0, "Compression complete")
            time.sleep(0.6)
            reset_progress(self.progress_bar, self.progress_text)

            def format_size(size_bytes):
                if size_bytes < 1024:
                    return f"{size_bytes} bytes"
                if size_bytes < 1024 * 1024:
                    return f"{size_bytes / 1024:.2f} KB"
                return f"{size_bytes / (1024 * 1024):.2f} MB"

            show_snackbar(
                self.page,
                f"Compressed: {format_size(original_size)} -> {format_size(new_size)} ({reduction_percent:.1f}% saved)",
                "success",
                action="Open Folder",
                on_action=lambda e: open_folder(self.output_dir),
            )
        except Exception as e:
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(self.page, f"Error compressing PDF: {e}", "error")

    @staticmethod
    def _bookmark_starts(reader):
        """Return zero-based locations for top-level bookmark destinations."""
        starts = []
        for entry in getattr(reader, "outline", []):
            if isinstance(entry, list):
                continue
            try:
                page_number = reader.get_destination_page_number(entry)
            except Exception:
                continue
            if page_number not in starts:
                starts.append(page_number)
        return sorted(starts)
