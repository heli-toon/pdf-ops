"""Edit & Stamp workspace for PDF-Ops.

Modern Slate Utility: Add text overlays, image stamps, angled watermarks,
rotations, and page margin crops on-device.
"""

from collections.abc import Callable
import os
import time
import flet as ft
import pymupdf as fitz

from pdf_ops.core.pdf_engine import (
    add_watermark_to_pdf,
    crop_pdf_pages,
    parse_page_ranges,
    rotate_pdf_pages,
)
from pdf_ops.core.theme import (
    ThemeTokens,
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


class PDFEditor:
    """Handles PDF editing operations."""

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

        self.edit_operations = {
            "Add Text": self.add_text,
            "Add Image": self.add_image,
            "Add Watermark": self.add_watermark,
            "Rotate Pages": self.rotate_pages,
            "Crop Pages": self.crop_pages,
        }

        self.image_picker = ft.FilePicker(on_result=self.on_image_selected)
        if self.image_picker not in self.page.services:
            self.page.services.append(self.image_picker)

        self.selected_image = None

    def _is_dark(self) -> bool:
        return self.is_dark_supplier()

    def build_ui(self):
        """Build the responsive Edit & Stamp UI."""
        is_dark = self._is_dark()

        self.edit_dropdown = ft.Dropdown(
            label="Edit Operation",
            hint_text="Select editing operation",
            options=[ft.dropdown.Option(op) for op in self.edit_operations.keys()],
            value="Add Watermark",
            expand=True,
            autofocus=True,
        )

        # Text editing controls
        self.text_value = ft.TextField(label="Text", hint_text="Enter text to add", expand=True)
        self.text_size = ft.Dropdown(
            label="Font Size",
            options=[ft.dropdown.Option(str(s)) for s in (12, 14, 16, 18, 20, 24, 28, 32, 36, 48)],
            value="16",
            expand=True,
        )
        self.text_color = ft.Dropdown(
            label="Font Color",
            options=[ft.dropdown.Option(c) for c in ("Black", "Red", "Blue", "Green", "Gray")],
            value="Black",
            expand=True,
        )
        self.text_x = ft.TextField(label="X Position (0-100%)", value="50", expand=True)
        self.text_y = ft.TextField(label="Y Position (0-100%)", value="50", expand=True)

        self.text_controls = ft.Column(
            [
                ft.Row([self.text_value]),
                ft.ResponsiveRow(
                    [
                        ft.Container(self.text_size, col={"xs": 12, "sm": 6}),
                        ft.Container(self.text_color, col={"xs": 12, "sm": 6}),
                    ],
                    spacing=12,
                    run_spacing=10,
                ),
                ft.ResponsiveRow(
                    [
                        ft.Container(self.text_x, col={"xs": 12, "sm": 6}),
                        ft.Container(self.text_y, col={"xs": 12, "sm": 6}),
                    ],
                    spacing=12,
                    run_spacing=10,
                ),
            ],
            visible=False,
            spacing=12,
        )

        # Image editing controls
        self.image_status_text = ft.Text(
            "No overlay image selected",
            size=12,
            color=ThemeTokens.text_secondary(is_dark),
        )
        self.image_x = ft.TextField(label="X Position (0-100%)", value="50", expand=True)
        self.image_y = ft.TextField(label="Y Position (0-100%)", value="50", expand=True)
        self.image_width = ft.TextField(label="Width (0-100%)", value="30", expand=True)
        self.image_height = ft.TextField(label="Height (0-100%)", value="30", expand=True)

        self.image_controls = ft.Column(
            [
                ft.Row(
                    [
                        ft.OutlinedButton(
                            "Select Image",
                            icon=ft.Icons.IMAGE,
                            action=ft.PickFiles(
                                self.image_picker,
                                dialog_title="Select Image Overlay — PDF-Ops",
                                file_type=ft.FilePickerFileType.CUSTOM,
                                allowed_extensions=["jpg", "jpeg", "png"],
                            ),
                            style=ft.ButtonStyle(
                                shape=ft.RoundedRectangleBorder(radius=ThemeTokens.RADIUS_SM),
                            ),
                        ),
                        self.image_status_text,
                    ],
                    spacing=12,
                    wrap=True,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                ft.ResponsiveRow(
                    [
                        ft.Container(self.image_x, col={"xs": 6, "sm": 3}),
                        ft.Container(self.image_y, col={"xs": 6, "sm": 3}),
                        ft.Container(self.image_width, col={"xs": 6, "sm": 3}),
                        ft.Container(self.image_height, col={"xs": 6, "sm": 3}),
                    ],
                    spacing=10,
                    run_spacing=10,
                ),
            ],
            visible=False,
            spacing=12,
        )

        # Watermark controls
        self.watermark_text = ft.TextField(
            label="Watermark Text",
            hint_text="Enter watermark text",
            value="CONFIDENTIAL",
            expand=True,
        )
        self.watermark_size = ft.Dropdown(
            label="Font Size",
            options=[ft.dropdown.Option(str(s)) for s in (24, 36, 48, 60, 72)],
            value="48",
            expand=True,
        )
        self.watermark_opacity = ft.Dropdown(
            label="Opacity",
            options=[ft.dropdown.Option(f"{o}%") for o in (10, 20, 30, 40, 50)],
            value="30%",
            expand=True,
        )
        self.watermark_color = ft.Dropdown(
            label="Color",
            options=[ft.dropdown.Option(c) for c in ("Light Gray", "Gray", "Red", "Blue")],
            value="Light Gray",
            expand=True,
        )
        self.watermark_angle = ft.Dropdown(
            label="Angle",
            options=[ft.dropdown.Option(a) for a in ("0°", "45°", "-45°", "90°")],
            value="45°",
            expand=True,
        )

        self.watermark_controls = ft.Column(
            [
                ft.Row([self.watermark_text]),
                ft.ResponsiveRow(
                    [
                        ft.Container(self.watermark_size, col={"xs": 6, "sm": 3}),
                        ft.Container(self.watermark_opacity, col={"xs": 6, "sm": 3}),
                        ft.Container(self.watermark_color, col={"xs": 6, "sm": 3}),
                        ft.Container(self.watermark_angle, col={"xs": 6, "sm": 3}),
                    ],
                    spacing=10,
                    run_spacing=10,
                ),
            ],
            visible=True,
            spacing=12,
        )

        # Rotate controls
        self.rotate_angle = ft.Dropdown(
            label="Rotation Angle",
            options=[
                ft.dropdown.Option("90° Clockwise"),
                ft.dropdown.Option("90° Counter-Clockwise"),
                ft.dropdown.Option("180°"),
            ],
            value="90° Clockwise",
            expand=True,
        )
        self.rotate_pages_scope = ft.Dropdown(
            label="Target Pages",
            options=[
                ft.dropdown.Option("All Pages"),
                ft.dropdown.Option("First Page"),
                ft.dropdown.Option("Last Page"),
                ft.dropdown.Option("Custom Range"),
            ],
            value="All Pages",
            expand=True,
        )
        self.rotate_range = ft.TextField(
            label="Page Range (e.g., 1-3, 5, 7-9)",
            hint_text="Enter page range",
            visible=False,
            expand=True,
        )

        self.rotate_controls = ft.Column(
            [
                ft.ResponsiveRow(
                    [
                        ft.Container(self.rotate_angle, col={"xs": 12, "sm": 6}),
                        ft.Container(self.rotate_pages_scope, col={"xs": 12, "sm": 6}),
                    ],
                    spacing=12,
                    run_spacing=10,
                ),
                ft.Row([self.rotate_range]),
            ],
            visible=False,
            spacing=10,
        )

        # Crop controls
        self.crop_left = ft.TextField(label="Left %", value="10", expand=True)
        self.crop_right = ft.TextField(label="Right %", value="10", expand=True)
        self.crop_top = ft.TextField(label="Top %", value="10", expand=True)
        self.crop_bottom = ft.TextField(label="Bottom %", value="10", expand=True)
        self.crop_pages_scope = ft.Dropdown(
            label="Target Pages",
            options=[
                ft.dropdown.Option("All Pages"),
                ft.dropdown.Option("First Page"),
                ft.dropdown.Option("Last Page"),
                ft.dropdown.Option("Custom Range"),
            ],
            value="All Pages",
            expand=True,
        )
        self.crop_range = ft.TextField(
            label="Page Range (e.g., 1-3, 5, 7-9)",
            hint_text="Enter page range",
            visible=False,
            expand=True,
        )

        self.crop_controls = ft.Column(
            [
                ft.Text(
                    "Set inset crop margins (% of page dimensions)",
                    size=12,
                    color=ThemeTokens.text_secondary(is_dark),
                ),
                ft.ResponsiveRow(
                    [
                        ft.Container(self.crop_left, col={"xs": 6, "sm": 3}),
                        ft.Container(self.crop_right, col={"xs": 6, "sm": 3}),
                        ft.Container(self.crop_top, col={"xs": 6, "sm": 3}),
                        ft.Container(self.crop_bottom, col={"xs": 6, "sm": 3}),
                    ],
                    spacing=10,
                    run_spacing=10,
                ),
                ft.Row([self.crop_pages_scope]),
                ft.Row([self.crop_range]),
            ],
            visible=False,
            spacing=10,
        )

        self.apply_button = primary_button(
            "Apply Edit",
            icon=ft.Icons.CHECK,
            on_click=self.start_editing,
            disabled=False,
        )

        def on_edit_change(e):
            for controls in (
                self.text_controls,
                self.image_controls,
                self.watermark_controls,
                self.rotate_controls,
                self.crop_controls,
            ):
                controls.visible = False

            val = self.edit_dropdown.value
            if val == "Add Text":
                self.text_controls.visible = True
            elif val == "Add Image":
                self.image_controls.visible = True
            elif val == "Add Watermark":
                self.watermark_controls.visible = True
            elif val == "Rotate Pages":
                self.rotate_controls.visible = True
            elif val == "Crop Pages":
                self.crop_controls.visible = True

            self.apply_button.disabled = not bool(val)
            self.page.update()

        def on_rotate_pages_change(e):
            self.rotate_range.visible = self.rotate_pages_scope.value == "Custom Range"
            self.page.update()

        def on_crop_pages_change(e):
            self.crop_range.visible = self.crop_pages_scope.value == "Custom Range"
            self.page.update()

        self.edit_dropdown.on_select = on_edit_change
        self.rotate_pages_scope.on_select = on_rotate_pages_change
        self.crop_pages_scope.on_select = on_crop_pages_change

        editor_card = section_card(
            title="Operation Parameters",
            subtitle="Changes write to a new timestamped file in your output directory",
            icon=ft.Icons.TUNE,
            is_dark=is_dark,
            content=ft.Column(
                [
                    ft.Row([self.edit_dropdown]),
                    ft.Divider(height=1, color=ThemeTokens.border(is_dark)),
                    self.text_controls,
                    self.image_controls,
                    self.watermark_controls,
                    self.rotate_controls,
                    self.crop_controls,
                    ft.Row([self.apply_button], alignment=ft.MainAxisAlignment.END),
                ],
                spacing=14,
            ),
        )

        return ft.Column(
            [
                page_header(
                    title="Edit & Stamp",
                    subtitle="Overlay text, images, watermarks, or adjust page orientation and crop boxes",
                    icon=ft.Icons.EDIT_NOTE,
                    is_dark=is_dark,
                    badge_text="Non-Destructive",
                    badge_bg=ThemeTokens.primary_bg(is_dark),
                    badge_fg=ThemeTokens.primary(is_dark),
                ),
                editor_card,
            ],
            spacing=14,
            tight=True,
        )

    def on_image_selected(self, e):
        """Handle image selection for adding images to PDF."""
        if e.files:
            self.selected_image = e.files[0].path
            self.image_status_text.value = f"Selected: {os.path.basename(self.selected_image)}"
            self.page.update()

    def start_editing(self, e):
        """Start the editing process in a separate thread."""
        if not self.edit_dropdown.value:
            show_snackbar(self.page, "Please select an edit operation", "warning")
            return

        if not self.current_file:
            show_snackbar(self.page, "Please select a PDF file first", "warning")
            return

        if not self.current_file.lower().endswith(".pdf"):
            show_snackbar(self.page, "Please select a PDF file", "warning")
            return

        run_background(self.page, self.edit_operations[self.edit_dropdown.value])

    def set_current_file(self, file_path):
        """Receive the active file selection from the application shell."""
        self.current_file = file_path

    def add_text(self):
        """Add text to a PDF file."""
        try:
            update_progress(self.progress_bar, self.progress_text, 0.1, "Starting text overlay...")
            text = self.text_value.value
            font_size = int(self.text_size.value)
            font_color = self.text_color.value.lower()
            x_pos = float(self.text_x.value) / 100
            y_pos = float(self.text_y.value) / 100

            if not text:
                show_snackbar(self.page, "Please enter text to add", "warning")
                reset_progress(self.progress_bar, self.progress_text)
                return

            output_file = os.path.join(
                self.output_dir,
                generate_output_filename(self.current_file, "text_added", ".pdf"),
            )

            color_map = {
                "black": (0, 0, 0),
                "red": (1, 0, 0),
                "blue": (0, 0, 1),
                "green": (0, 1, 0),
                "gray": (0.5, 0.5, 0.5),
            }
            rgb = color_map.get(font_color, (0, 0, 0))

            with fitz.open(self.current_file) as doc:
                for i, page in enumerate(doc):
                    rect = page.rect
                    page.insert_text(
                        fitz.Point(rect.width * x_pos, rect.height * y_pos),
                        text,
                        fontsize=font_size,
                        color=rgb,
                    )
                    progress = 0.2 + 0.7 * ((i + 1) / max(1, len(doc)))
                    update_progress(
                        self.progress_bar,
                        self.progress_text,
                        progress,
                        f"Adding text to page {i + 1} of {len(doc)}...",
                    )
                doc.save(output_file)

            update_progress(self.progress_bar, self.progress_text, 1.0, "Text overlay complete")
            time.sleep(0.6)
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(
                self.page,
                f"Text added: {os.path.basename(output_file)}",
                "success",
                action="Open Folder",
                on_action=lambda e: open_folder(self.output_dir),
            )
        except Exception as e:
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(self.page, f"Error adding text to PDF: {e}", "error")

    def add_image(self):
        """Add an image to a PDF file."""
        try:
            if not self.selected_image:
                show_snackbar(self.page, "Please select an image first", "warning")
                return

            update_progress(self.progress_bar, self.progress_text, 0.1, "Starting image overlay...")
            x_pos = float(self.image_x.value) / 100
            y_pos = float(self.image_y.value) / 100
            width_pct = float(self.image_width.value) / 100
            height_pct = float(self.image_height.value) / 100

            output_file = os.path.join(
                self.output_dir,
                generate_output_filename(self.current_file, "image_added", ".pdf"),
            )

            with fitz.open(self.current_file) as doc:
                for i, page in enumerate(doc):
                    rect = page.rect
                    img_x = rect.width * x_pos
                    img_y = rect.height * y_pos
                    img_w = rect.width * width_pct
                    img_h = rect.height * height_pct
                    img_rect = fitz.Rect(
                        img_x - img_w / 2,
                        img_y - img_h / 2,
                        img_x + img_w / 2,
                        img_y + img_h / 2,
                    )
                    page.insert_image(img_rect, filename=self.selected_image)
                    progress = 0.2 + 0.7 * ((i + 1) / max(1, len(doc)))
                    update_progress(
                        self.progress_bar,
                        self.progress_text,
                        progress,
                        f"Placing image on page {i + 1} of {len(doc)}...",
                    )
                doc.save(output_file)

            update_progress(self.progress_bar, self.progress_text, 1.0, "Image overlay complete")
            time.sleep(0.6)
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(
                self.page,
                f"Image added: {os.path.basename(output_file)}",
                "success",
                action="Open Folder",
                on_action=lambda e: open_folder(self.output_dir),
            )
        except Exception as e:
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(self.page, f"Error adding image to PDF: {e}", "error")

    def add_watermark(self):
        """Add a watermark to a PDF file."""
        try:
            update_progress(self.progress_bar, self.progress_text, 0.1, "Applying watermark...")
            watermark_text = self.watermark_text.value
            font_size = int(self.watermark_size.value)
            opacity = float(self.watermark_opacity.value.strip("%")) / 100
            color_str = self.watermark_color.value.lower()
            angle_str = self.watermark_angle.value

            if not watermark_text:
                show_snackbar(self.page, "Please enter watermark text", "warning")
                reset_progress(self.progress_bar, self.progress_text)
                return

            angle_map = {"0°": 0, "45°": 45, "-45°": -45, "90°": 90}
            angle = angle_map.get(angle_str, 0)

            color_map = {
                "light gray": (0.8, 0.8, 0.8),
                "gray": (0.5, 0.5, 0.5),
                "red": (1, 0, 0),
                "blue": (0, 0, 1),
            }
            rgb = color_map.get(color_str, (0.8, 0.8, 0.8))

            output_file = os.path.join(
                self.output_dir,
                generate_output_filename(self.current_file, "watermarked", ".pdf"),
            )

            update_progress(self.progress_bar, self.progress_text, 0.5, "Rendering watermark...")
            add_watermark_to_pdf(
                self.current_file,
                output_file,
                watermark_text,
                font_size=font_size,
                color=rgb,
                opacity=opacity,
                angle=angle,
            )

            update_progress(self.progress_bar, self.progress_text, 1.0, "Watermark applied")
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(
                self.page,
                f"Watermarked: {os.path.basename(output_file)}",
                "success",
                action="Open Folder",
                on_action=lambda e: open_folder(self.output_dir),
            )
        except Exception as e:
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(self.page, f"Error adding watermark to PDF: {e}", "error")

    def rotate_pages(self):
        """Rotate pages in a PDF file."""
        try:
            update_progress(self.progress_bar, self.progress_text, 0.1, "Rotating pages...")
            rotation_str = self.rotate_angle.value
            pages_option = self.rotate_pages_scope.value
            page_range_str = self.rotate_range.value if self.rotate_range.visible else ""

            rotation_map = {
                "90° Clockwise": 90,
                "90° Counter-Clockwise": -90,
                "180°": 180,
            }
            rotation = rotation_map.get(rotation_str, 90)

            output_file = os.path.join(
                self.output_dir,
                generate_output_filename(self.current_file, "rotated", ".pdf"),
            )

            with fitz.open(self.current_file) as doc:
                total_pages = doc.page_count

            if pages_option == "All Pages":
                page_numbers = None
            elif pages_option == "First Page":
                page_numbers = [1]
            elif pages_option == "Last Page":
                page_numbers = [total_pages]
            elif pages_option == "Custom Range" and page_range_str:
                page_numbers = parse_page_ranges(page_range_str, total_pages)
            else:
                page_numbers = None

            update_progress(self.progress_bar, self.progress_text, 0.5, "Applying rotation...")
            rotate_pdf_pages(self.current_file, output_file, rotation, page_numbers)

            update_progress(self.progress_bar, self.progress_text, 1.0, "Rotation complete")
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(
                self.page,
                f"Rotated: {os.path.basename(output_file)}",
                "success",
                action="Open Folder",
                on_action=lambda e: open_folder(self.output_dir),
            )
        except Exception as e:
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(self.page, f"Error rotating pages: {e}", "error")

    def crop_pages(self):
        """Crop pages in a PDF file."""
        try:
            update_progress(self.progress_bar, self.progress_text, 0.1, "Cropping pages...")
            left = float(self.crop_left.value) / 100
            right = float(self.crop_right.value) / 100
            top = float(self.crop_top.value) / 100
            bottom = float(self.crop_bottom.value) / 100

            pages_option = self.crop_pages_scope.value
            page_range_str = self.crop_range.value if self.crop_range.visible else ""

            output_file = os.path.join(
                self.output_dir,
                generate_output_filename(self.current_file, "cropped", ".pdf"),
            )

            with fitz.open(self.current_file) as doc:
                total_pages = doc.page_count

            if pages_option == "All Pages":
                page_numbers = None
            elif pages_option == "First Page":
                page_numbers = [1]
            elif pages_option == "Last Page":
                page_numbers = [total_pages]
            elif pages_option == "Custom Range" and page_range_str:
                page_numbers = parse_page_ranges(page_range_str, total_pages)
            else:
                page_numbers = None

            update_progress(self.progress_bar, self.progress_text, 0.5, "Updating crop boxes...")
            crop_pdf_pages(
                self.current_file,
                output_file,
                margins=(left, top, right, bottom),
                page_numbers=page_numbers,
            )

            update_progress(self.progress_bar, self.progress_text, 1.0, "Crop complete")
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(
                self.page,
                f"Cropped: {os.path.basename(output_file)}",
                "success",
                action="Open Folder",
                on_action=lambda e: open_folder(self.output_dir),
            )
        except Exception as e:
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(self.page, f"Error cropping pages: {e}", "error")
