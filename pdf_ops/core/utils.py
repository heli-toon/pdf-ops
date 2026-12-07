import flet as ft
import os
import platform
from pathlib import Path
import pymupdf as fitz
import shutil
from datetime import datetime
import time

from pdf_ops.core.theme import ThemeTokens


def run_background(page, operation):
    """Run a blocking operation through Flet's page-managed worker executor."""
    def guarded_operation():
        try:
            operation()
        except Exception as error:
            show_snackbar(page, f"Unexpected background error: {error}", "error")

    page.run_thread(guarded_operation)

def get_output_dir():
    """Get the output directory for saving processed files."""
    home = Path.home()
    output_dir = home / "Documents" / "PDF-OPS"
    try:
        os.makedirs(output_dir, exist_ok=True)
    except OSError:
        pass
    return str(output_dir)

def generate_output_filename(input_filename, operation, extension=None):
    """Generate an output filename with timestamp."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    # Get the base name without extension
    base_name = os.path.splitext(os.path.basename(input_filename))[0]
    
    # Use the provided extension or keep the original
    if not extension:
        extension = os.path.splitext(input_filename)[1]
    
    # Make sure extension starts with a dot
    if not extension.startswith('.'):
        extension = f".{extension}"
        
    return f"{base_name}_{operation}_{timestamp}{extension}"

def open_folder(folder_path: str):
    """Open folder in OS default file manager safely."""
    try:
        if platform.system() == "Windows":
            os.startfile(folder_path)
        elif platform.system() == "Darwin":
            import subprocess
            subprocess.Popen(["open", folder_path])
        else:
            import subprocess
            subprocess.Popen(["xdg-open", folder_path])
    except Exception as e:
        print(f"Could not open folder {folder_path}: {e}")

def show_snackbar(page, message, color="success", action="Dismiss", on_action=None):
    """Show a theme-consistent snackbar notification with >= 4.5:1 contrast."""
    color_map = {
        "success": ThemeTokens.solid_success(),
        "error": ThemeTokens.solid_danger(),
        "info": ThemeTokens.solid_primary(),
        "warning": ThemeTokens.solid_warning(),
    }

    sb = ft.SnackBar(
        content=ft.Text(message, color="#FFFFFF", weight=ft.FontWeight.W_500),
        bgcolor=color_map.get(color, ThemeTokens.solid_primary()),
        action=action,
        on_action=on_action,
    )
    sb.open = True
    page.snack_bar = sb
    if hasattr(page, "show_dialog"):
        try:
            page.show_dialog(sb)
        except Exception:
            pass
    try:
        page.update()
    except Exception:
        pass


def create_pdf_preview(file_path, page, max_pages=5):
    """Create a preview of a PDF file."""
    is_dark = getattr(page, "theme_mode", ft.ThemeMode.DARK) == ft.ThemeMode.DARK
    if not file_path or not file_path.lower().endswith('.pdf'):
        return ft.Container(
            ft.Text("No PDF preview available", color=ThemeTokens.text_secondary(is_dark)),
            alignment=ft.Alignment.CENTER,
            padding=20
        )

    try:
        pdf_document = fitz.open(file_path)
        pages_column = ft.Column(scroll=ft.ScrollMode.AUTO, spacing=10)
        pages_to_show = min(max_pages, pdf_document.page_count)

        pages_column.controls.append(
            ft.Container(
                ft.Column([
                    ft.Text(f"Document: {os.path.basename(file_path)}",
                            size=14, weight=ft.FontWeight.W_600, color=ThemeTokens.text_primary(is_dark)),
                    ft.Text(f"Pages: {pdf_document.page_count}",
                            size=12, color=ThemeTokens.text_secondary(is_dark)),
                ], spacing=2),
                padding=12,
                border_radius=ThemeTokens.RADIUS_SM,
                bgcolor=ThemeTokens.primary_bg(is_dark),
                border=ft.Border.all(1, ThemeTokens.border_muted(is_dark)),
            )
        )

        if pages_to_show < pdf_document.page_count:
            pages_column.controls.append(
                ft.Text(f"Showing first {pages_to_show} of {pdf_document.page_count} pages",
                        size=11, color=ThemeTokens.text_muted(is_dark), italic=True)
            )

        for page_num in range(pages_to_show):
            page_obj = pdf_document.load_page(page_num)
            pix = page_obj.get_pixmap(matrix=fitz.Matrix(0.5, 0.5))
            img = ft.Image(
                src=pix.tobytes("png"),
                width=400,
                fit=ft.BoxFit.CONTAIN,
            )
            pages_column.controls.append(
                ft.Container(
                    content=ft.Column([
                        ft.Text(f"Page {page_num + 1}", size=11, color=ThemeTokens.text_secondary(is_dark)),
                        img,
                    ], spacing=6),
                    padding=10,
                    border_radius=ThemeTokens.RADIUS_SM,
                    bgcolor=ThemeTokens.bg_card(is_dark),
                    border=ft.Border.all(1, ThemeTokens.border_muted(is_dark)),
                )
            )

        pdf_document.close()
        return pages_column

    except Exception as e:
        return ft.Container(
            ft.Text(f"Error generating preview: {str(e)}", color=ThemeTokens.text_primary(is_dark)),
            alignment=ft.Alignment.CENTER,
            padding=20,
            bgcolor=ThemeTokens.danger_bg(is_dark),
            border=ft.Border.all(1, ThemeTokens.danger(is_dark)),
            border_radius=ThemeTokens.RADIUS_SM,
        )

def update_progress(progress_bar, progress_text, value, text=""):
    """Update the progress bar and text."""
    if progress_bar:
        progress_bar.value = value
        if not progress_bar.visible:
            progress_bar.visible = True
            if getattr(progress_bar, "parent", None) is not None:
                try:
                    progress_bar.parent.visible = True
                except Exception:
                    pass
        try:
            progress_bar.update()
        except Exception:
            pass

    if progress_text:
        progress_text.value = text
        try:
            progress_text.update()
        except Exception:
            pass

def reset_progress(progress_bar, progress_text):
    """Reset the progress bar and hide it."""
    if progress_bar:
        progress_bar.value = 0
        progress_bar.visible = False
        if getattr(progress_bar, "parent", None) is not None:
            try:
                progress_bar.parent.visible = False
            except Exception:
                pass
        try:
            progress_bar.update()
        except Exception:
            pass

    if progress_text:
        progress_text.value = ""
        try:
            progress_text.update()
        except Exception:
            pass

def simulate_progress(progress_bar, progress_text, operation_name, callback=None):
    """Simulate progress for operations that don't report progress."""
    update_progress(progress_bar, progress_text, 0.1, f"{operation_name} starting...")
    
    for i in range(1, 10):
        time.sleep(0.2)  # Simulate processing time
        update_progress(progress_bar, progress_text, i/10, f"{operation_name} in progress...")
    
    update_progress(progress_bar, progress_text, 1, f"{operation_name} completing...")
    
    if callback:
        callback()
    
    reset_progress(progress_bar, progress_text)
