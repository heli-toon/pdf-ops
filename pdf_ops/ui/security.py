"""Security & AES-256 Encryption workspace for PDF-Ops.

Modern Slate Utility: Password protection, granular permissions, and decryption.
"""

from collections.abc import Callable
import os
import flet as ft

from pdf_ops.core.pdf_engine import (
    decrypt_pdf as engine_decrypt_pdf,
    encrypt_pdf as engine_encrypt_pdf,
)
from pdf_ops.core.theme import (
    ThemeTokens,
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


class PDFSecurity:
    """Handles PDF security operations like encryption, permissions, and decryption."""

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

        self.security_operations = {
            "Encrypt PDF": self.encrypt_pdf,
            "Decrypt PDF": self.decrypt_pdf,
            "Add Permission Password": self.add_permission_password,
            "Remove Password": self.remove_password,
        }

    def _is_dark(self) -> bool:
        return self.is_dark_supplier()

    def build_ui(self):
        """Build the responsive Security workspace UI."""
        is_dark = self._is_dark()

        self.security_dropdown = ft.Dropdown(
            label="Security Operation",
            hint_text="Select security operation",
            options=[ft.dropdown.Option(op) for op in self.security_operations.keys()],
            value="Encrypt PDF",
            expand=True,
            autofocus=True,
            on_select=self.on_operation_change,
        )

        self.password_input = ft.TextField(
            label="Password",
            hint_text="Enter passphrase",
            password=True,
            expand=True,
        )

        self.confirm_password = ft.TextField(
            label="Confirm Password",
            hint_text="Re-enter passphrase",
            password=True,
            expand=True,
        )

        self.current_password = ft.TextField(
            label="Current Password",
            hint_text="Enter existing password",
            password=True,
            expand=True,
            visible=False,
        )

        self.allow_printing_cb = ft.Checkbox(label="Allow printing", value=True)
        self.allow_copying_cb = ft.Checkbox(label="Allow copying text and images", value=True)
        self.allow_editing_cb = ft.Checkbox(label="Allow editing", value=False)
        self.allow_comments_cb = ft.Checkbox(label="Allow adding comments", value=True)
        self.allow_forms_cb = ft.Checkbox(label="Allow form filling", value=True)

        self.permissions_container = ft.Container(
            content=ft.Column(
                [
                    ft.Text(
                        "Document Permissions",
                        size=13,
                        weight=ft.FontWeight.W_600,
                        color=ThemeTokens.text_primary(is_dark),
                    ),
                    self.allow_printing_cb,
                    self.allow_copying_cb,
                    self.allow_editing_cb,
                    self.allow_comments_cb,
                    self.allow_forms_cb,
                ],
                spacing=4,
            ),
            visible=True,
            padding=12,
            border_radius=ThemeTokens.RADIUS_SM,
            bgcolor=ThemeTokens.bg_card(is_dark),
            border=ft.Border.all(1, ThemeTokens.border_muted(is_dark)),
        )

        self.apply_button = primary_button(
            "Apply Security",
            icon=ft.Icons.SECURITY,
            on_click=self.start_security_operation,
            disabled=False,
        )

        self.show_password = ft.Checkbox(
            label="Reveal passwords",
            value=False,
            on_change=self.toggle_password_visibility,
        )

        credentials_card = section_card(
            title="Encryption & Access Control",
            subtitle="All cryptographic keys stay local and are never logged or transmitted",
            icon=ft.Icons.ENHANCED_ENCRYPTION,
            is_dark=is_dark,
            content=ft.Column(
                [
                    ft.Row([self.security_dropdown]),
                    ft.Row([self.current_password]),
                    ft.ResponsiveRow(
                        [
                            ft.Container(self.password_input, col={"xs": 12, "md": 6}),
                            ft.Container(self.confirm_password, col={"xs": 12, "md": 6}),
                        ],
                        spacing=12,
                        run_spacing=10,
                    ),
                    self.show_password,
                    self.permissions_container,
                    ft.Row(
                        [self.apply_button],
                        alignment=ft.MainAxisAlignment.END,
                    ),
                ],
                spacing=12,
            ),
        )

        return ft.Column(
            [
                page_header(
                    title="Security & Encryption",
                    subtitle="Protect PDFs with AES-256 passwords, manage reader permissions, or unlock files",
                    icon=ft.Icons.SECURITY,
                    is_dark=is_dark,
                    badge_text="AES-256",
                    badge_bg=ThemeTokens.danger_bg(is_dark),
                    badge_fg=ThemeTokens.danger(is_dark),
                ),
                credentials_card,
                status_banner(
                    "Standard AES-256 encryption protects document contents immediately on save. Keep a safe copy of your passphrase—there is no cloud recovery.",
                    "info",
                    is_dark,
                ),
            ],
            spacing=14,
            tight=True,
        )

    def on_operation_change(self, e):
        """Update UI based on selected operation."""
        self.permissions_container.visible = False
        self.current_password.visible = False
        self.password_input.visible = True
        self.confirm_password.visible = True

        operation = self.security_dropdown.value
        if operation == "Encrypt PDF":
            self.password_input.label = "Password"
            self.confirm_password.visible = True
            self.permissions_container.visible = True
        elif operation == "Decrypt PDF":
            self.password_input.label = "Password"
            self.confirm_password.visible = False
        elif operation == "Add Permission Password":
            self.password_input.label = "Owner Password"
            self.confirm_password.visible = True
            self.permissions_container.visible = True
        elif operation == "Remove Password":
            self.password_input.label = "Current Password"
            self.confirm_password.visible = False

        self.apply_button.disabled = not operation
        self.page.update()

    def toggle_password_visibility(self, e):
        """Toggle password field visibility."""
        reveal = not self.show_password.value
        self.password_input.password = reveal
        self.confirm_password.password = reveal
        self.current_password.password = reveal
        self.page.update()

    def start_security_operation(self, e):
        """Start the selected security operation."""
        if not self.security_dropdown.value:
            show_snackbar(self.page, "Please select a security operation", "warning")
            return

        if not self.current_file:
            show_snackbar(self.page, "Please select a PDF file first", "warning")
            return

        if not self.current_file.lower().endswith(".pdf"):
            show_snackbar(self.page, "Please select a PDF file", "warning")
            return

        operation = self.security_dropdown.value
        if operation in ["Encrypt PDF", "Add Permission Password"]:
            if not self.password_input.value:
                show_snackbar(self.page, "Please enter a password", "warning")
                return
            if self.password_input.value != self.confirm_password.value:
                show_snackbar(self.page, "Passwords do not match", "error")
                return
        elif operation in ["Decrypt PDF", "Remove Password"]:
            if not self.password_input.value:
                show_snackbar(self.page, "Please enter the current password", "warning")
                return

        run_background(self.page, self.security_operations[operation])

    def set_current_file(self, file_path):
        """Receive the active file selection from the application shell."""
        self.current_file = file_path

    def encrypt_pdf(self):
        """Encrypt a PDF file with modern AES-256 and granular permissions."""
        try:
            update_progress(self.progress_bar, self.progress_text, 0.2, "Starting PDF encryption...")
            password = self.password_input.value
            output_file = os.path.join(
                self.output_dir,
                generate_output_filename(self.current_file, "encrypted", ".pdf"),
            )
            update_progress(self.progress_bar, self.progress_text, 0.6, "Securing document with AES-256...")
            engine_encrypt_pdf(
                self.current_file,
                output_file,
                user_password=password,
                allow_printing=self.allow_printing_cb.value,
                allow_copying=self.allow_copying_cb.value,
                allow_editing=self.allow_editing_cb.value,
                allow_annotations=self.allow_comments_cb.value,
                allow_forms=self.allow_forms_cb.value,
            )
            update_progress(self.progress_bar, self.progress_text, 1.0, "Encryption complete")
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(
                self.page,
                f"Encrypted (AES-256): {os.path.basename(output_file)}",
                "success",
                action="Open Folder",
                on_action=lambda e: open_folder(self.output_dir),
            )
        except Exception as e:
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(self.page, f"Error encrypting PDF: {e}", "error")

    def decrypt_pdf(self):
        """Decrypt a PDF file using a password."""
        try:
            update_progress(self.progress_bar, self.progress_text, 0.2, "Starting PDF decryption...")
            password = self.password_input.value
            output_file = os.path.join(
                self.output_dir,
                generate_output_filename(self.current_file, "decrypted", ".pdf"),
            )
            update_progress(self.progress_bar, self.progress_text, 0.6, "Authenticating and decrypting...")
            engine_decrypt_pdf(self.current_file, output_file, password)
            update_progress(self.progress_bar, self.progress_text, 1.0, "Decryption complete")
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(
                self.page,
                f"Decrypted: {os.path.basename(output_file)}",
                "success",
                action="Open Folder",
                on_action=lambda e: open_folder(self.output_dir),
            )
        except Exception as e:
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(self.page, f"Error decrypting PDF: {e}", "error")

    def add_permission_password(self):
        """Add an owner permission password to a PDF file."""
        try:
            update_progress(self.progress_bar, self.progress_text, 0.2, "Applying permission password...")
            password = self.password_input.value
            output_file = os.path.join(
                self.output_dir,
                generate_output_filename(self.current_file, "permission_added", ".pdf"),
            )
            update_progress(self.progress_bar, self.progress_text, 0.6, "Setting document permissions...")
            engine_encrypt_pdf(
                self.current_file,
                output_file,
                user_password="",
                owner_password=password,
                allow_printing=self.allow_printing_cb.value,
                allow_copying=self.allow_copying_cb.value,
                allow_editing=self.allow_editing_cb.value,
                allow_annotations=self.allow_comments_cb.value,
                allow_forms=self.allow_forms_cb.value,
            )
            update_progress(self.progress_bar, self.progress_text, 1.0, "Permissions updated")
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(
                self.page,
                f"Permission password applied: {os.path.basename(output_file)}",
                "success",
                action="Open Folder",
                on_action=lambda e: open_folder(self.output_dir),
            )
        except Exception as e:
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(self.page, f"Error adding permission password: {e}", "error")

    def remove_password(self):
        """Remove password protection from a PDF file."""
        try:
            update_progress(self.progress_bar, self.progress_text, 0.2, "Removing password protection...")
            password = self.password_input.value
            output_file = os.path.join(
                self.output_dir,
                generate_output_filename(self.current_file, "password_removed", ".pdf"),
            )
            update_progress(self.progress_bar, self.progress_text, 0.6, "Validating password and unlocking...")
            engine_decrypt_pdf(self.current_file, output_file, password)
            update_progress(self.progress_bar, self.progress_text, 1.0, "Password removed")
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(
                self.page,
                f"Password removed: {os.path.basename(output_file)}",
                "success",
                action="Open Folder",
                on_action=lambda e: open_folder(self.output_dir),
            )
        except Exception as e:
            reset_progress(self.progress_bar, self.progress_text)
            show_snackbar(self.page, f"Error removing password: {e}", "error")
