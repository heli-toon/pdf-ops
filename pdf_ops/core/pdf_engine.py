"""Testable local PDF operations used by the Flet controllers.

The functions in this module do not depend on Flet. They intentionally keep
all files on the local machine and raise useful exceptions for the UI to show.
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime
import difflib
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from collections.abc import Callable

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import pymupdf as fitz


def find_office_converter() -> str | None:
    """Return a LibreOffice command available on PATH, if there is one."""
    for command in ("soffice", "libreoffice"):
        resolved = shutil.which(command)
        if resolved:
            return resolved
    return None


def convert_office_to_pdf(source: str | Path, output_dir: str | Path) -> Path:
    """Convert a local Office document through LibreOffice's headless mode."""
    converter = find_office_converter()
    if not converter:
        raise RuntimeError(
            "LibreOffice was not found. Install LibreOffice and make soffice available on PATH."
        )
    source_path = Path(source)
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [converter, "--headless", "--convert-to", "pdf", "--outdir", str(destination), str(source_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    output = destination / f"{source_path.stem}.pdf"
    if result.returncode or not output.exists():
        detail = (result.stderr or result.stdout).strip() or "LibreOffice did not create a PDF."
        raise RuntimeError(detail)
    return output


def export_pdf_images(
    source: str | Path,
    output_dir: str | Path,
    dpi: int = 150,
    image_format: str = "png",
) -> list[Path]:
    """Render each PDF page locally at a predictable DPI and image format (PNG, JPEG, WEBP)."""
    if dpi not in (72, 150, 300):
        raise ValueError("DPI must be one of 72, 150, or 300")
    fmt = image_format.lower()
    if fmt == "jpg":
        fmt = "jpeg"
    if fmt not in {"png", "jpeg", "webp"}:
        raise ValueError("Image format must be PNG, JPEG, or WEBP")

    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    extension = "jpg" if fmt == "jpeg" else fmt
    outputs: list[Path] = []
    with fitz.open(source) as document:
        for index, page in enumerate(document, start=1):
            output = destination / f"page_{index}.{extension}"
            pixmap = page.get_pixmap(dpi=dpi, alpha=False)
            if fmt == "webp":
                img = Image.frombytes("RGB", [pixmap.width, pixmap.height], pixmap.samples)
                img.save(output, format="WEBP")
            else:
                pixmap.save(output, output=fmt)
            outputs.append(output)
    return outputs


def convert_images_to_pdf(image_paths: list[str | Path], output_path: str | Path) -> Path:
    """Convert a sequence of images into a single PDF document without temporary files."""
    if not image_paths:
        raise ValueError("No images provided for conversion")
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with fitz.open() as document:
        for img_path in sorted(image_paths, key=lambda p: str(p)):
            with fitz.open(str(img_path)) as img_doc:
                pdf_bytes = img_doc.convert_to_pdf()
            with fitz.open("pdf", pdf_bytes) as img_pdf:
                document.insert_pdf(img_pdf)
        document.save(out)
    return out


def export_pdf_tables_to_excel(source: str | Path, output_path: str | Path) -> int:
    """Extract detected PDF tables into individual Excel worksheets."""
    import openpyxl

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    workbook = openpyxl.Workbook()
    workbook.remove(workbook.active)
    table_count = 0
    with fitz.open(source) as document:
        for page_number, page in enumerate(document, start=1):
            tables = page.find_tables().tables
            for table_number, table in enumerate(tables, start=1):
                worksheet = workbook.create_sheet(f"Page {page_number} Table {table_number}")
                for row in table.extract():
                    worksheet.append([cell or "" for cell in row])
                table_count += 1
    if not table_count:
        raise ValueError("No extractable tables were found in this PDF")
    workbook.save(out)
    return table_count


def parse_page_ranges(expression: str, page_count: int) -> list[int]:
    """Parse 1-based page syntax such as ``1-3, 5, 8-end`` preserving order."""
    if page_count < 1:
        raise ValueError("The document has no pages")
    if not expression or not expression.strip():
        raise ValueError("Page range expression cannot be empty")
    pages: list[int] = []
    for raw_part in expression.split(","):
        part = raw_part.strip().lower()
        if not part:
            raise ValueError("Page ranges cannot contain empty entries")
        if "-" in part:
            start_text, end_text = (item.strip() for item in part.split("-", 1))
            start = int(start_text)
            end = page_count if end_text == "end" else int(end_text)
            if start < 1 or end < start or end > page_count:
                raise ValueError(f"Invalid page range: {raw_part}")
            pages.extend(range(start, end + 1))
        else:
            page = page_count if part == "end" else int(part)
            if page < 1 or page > page_count:
                raise ValueError(f"Page {raw_part} is outside this document")
            pages.append(page)
    return pages


def compress_pdf(source: str | Path, output: str | Path) -> None:
    """Losslessly clean and deflate PDF streams without simulated work."""
    with fitz.open(source) as document:
        document.save(
            output,
            garbage=4,
            clean=True,
            deflate=True,
            deflate_images=True,
            deflate_fonts=True,
        )


def rotate_pdf_pages(
    source: str | Path,
    output_path: str | Path,
    angle: int,
    page_numbers: list[int] | None = None,
) -> Path:
    """Rotate specified pages (1-based) by cumulative angle (e.g. 90, 180, 270)."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with fitz.open(source) as document:
        targets = set(page_numbers) if page_numbers is not None else set(range(1, document.page_count + 1))
        for index, page in enumerate(document, start=1):
            if index in targets:
                page.set_rotation((page.rotation + angle) % 360)
        document.save(out)
    return out


def crop_pdf_pages(
    source: str | Path,
    output_path: str | Path,
    margins: tuple[float, float, float, float],  # (left, top, right, bottom) as 0.0-1.0
    page_numbers: list[int] | None = None,
) -> Path:
    """Crop margins on specified pages (1-based) keeping MediaBox & CropBox in sync."""
    left, top, right, bottom = margins
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with fitz.open(source) as document:
        targets = set(page_numbers) if page_numbers is not None else set(range(1, document.page_count + 1))
        for index, page in enumerate(document, start=1):
            if index in targets:
                rect = page.rect
                new_rect = fitz.Rect(
                    rect.x0 + rect.width * left,
                    rect.y0 + rect.height * top,
                    rect.x1 - rect.width * right,
                    rect.y1 - rect.height * bottom,
                )
                page.set_cropbox(new_rect)
                page.set_mediabox(new_rect)
        document.save(out)
    return out


def add_watermark_to_pdf(
    source: str | Path,
    output_path: str | Path,
    text: str,
    font_size: int = 48,
    color: tuple[float, float, float] = (0.8, 0.8, 0.8),
    opacity: float = 0.3,
    angle: int = 45,
    overlay: bool = True,
) -> Path:
    """Add a watermark with controllable opacity, arbitrary angle, and layer placement."""
    if not text:
        raise ValueError("Watermark text cannot be empty")
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with fitz.open(source) as document:
        for page in document:
            rect = page.rect
            center = fitz.Point(rect.width / 2, rect.height / 2)
            rot = angle if angle in (0, 90, 180, 270) else 0
            morph = (center, fitz.Matrix(angle)) if angle not in (0, 90, 180, 270) else None
            page.insert_text(
                center,
                text,
                fontsize=font_size,
                color=color,
                fill_opacity=opacity,
                stroke_opacity=opacity,
                rotate=rot,
                morph=morph,
                overlay=overlay,
            )
        document.save(out)
    return out


def encrypt_pdf(
    source: str | Path,
    output_path: str | Path,
    user_password: str,
    owner_password: str | None = None,
    allow_printing: bool = True,
    allow_copying: bool = True,
    allow_editing: bool = False,
    allow_annotations: bool = True,
    allow_forms: bool = True,
) -> Path:
    """Encrypt a PDF with AES-256 and granular permission flags."""
    if not user_password and not owner_password:
        raise ValueError("At least one password must be specified")
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    perms = 0
    if allow_printing:
        perms |= fitz.PDF_PERM_PRINT
    if allow_copying:
        perms |= fitz.PDF_PERM_COPY
    if allow_editing:
        perms |= fitz.PDF_PERM_MODIFY
    if allow_annotations:
        perms |= fitz.PDF_PERM_ANNOTATE
    if allow_forms:
        perms |= fitz.PDF_PERM_FORM

    with fitz.open(source) as document:
        if document.is_encrypted:
            raise ValueError("Document is already encrypted")
        owner_pw = owner_password if owner_password else user_password
        user_pw = user_password if user_password else ""
        document.save(
            out,
            encryption=fitz.PDF_ENCRYPT_AES_256,
            owner_pw=owner_pw,
            user_pw=user_pw,
            permissions=perms,
        )
    return out


def decrypt_pdf(
    source: str | Path,
    output_path: str | Path,
    password: str,
) -> Path:
    """Decrypt an encrypted PDF document in-memory."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with fitz.open(source) as document:
        if document.needs_pass or document.is_encrypted:
            auth = document.authenticate(password)
            if auth == 0:
                raise ValueError("Incorrect password")
        elif not password:
            pass
        else:
            auth = document.authenticate(password)
            if auth == 0:
                raise ValueError("Incorrect password")
        document.save(out)
    return out


def inspect_pdf(source: str | Path) -> dict:
    """Return metadata, page count, and encryption status for a PDF."""
    path = Path(source)
    with fitz.open(source) as document:
        return {
            "page_count": document.page_count,
            "is_encrypted": document.is_encrypted,
            "file_size": path.stat().st_size if path.exists() else 0,
            "metadata": document.metadata or {},
        }


@dataclass
class PageDescriptor:
    """Reactive descriptor of a single PDF page for interactive organization."""

    id: str
    source_path: str
    page_index: int  # 0-based index in source_path
    rotation: int = 0  # 0, 90, 180, 270 degrees relative rotation
    is_deleted: bool = False


def render_page_thumbnail(
    source: str | Path,
    page_index: int,
    rotation: int = 0,
    max_dim: int = 180,
) -> bytes:
    """Render a high-fidelity in-memory PNG thumbnail of a PDF page with cumulative rotation."""
    with fitz.open(str(source)) as doc:
        if page_index < 0 or page_index >= doc.page_count:
            raise IndexError(f"Page index {page_index} out of bounds (document has {doc.page_count} pages)")
        page = doc[page_index]
        orig_rect = page.rect
        scale = max_dim / max(orig_rect.width, orig_rect.height, 1)
        matrix = fitz.Matrix(scale, scale).prerotate(rotation)
        pix = page.get_pixmap(matrix=matrix, alpha=False)
        return pix.tobytes("png")


def load_document_descriptors(source: str | Path) -> list[PageDescriptor]:
    """Inspect a PDF and generate initial PageDescriptor items for each page."""
    source_path = str(Path(source).resolve())
    descriptors: list[PageDescriptor] = []
    with fitz.open(source_path) as doc:
        if doc.is_encrypted and doc.needs_pass:
            raise ValueError(f"Document '{Path(source).name}' is password protected. Decrypt it before organizing.")
        for idx in range(doc.page_count):
            descriptors.append(
                PageDescriptor(
                    id=str(uuid.uuid4())[:8],
                    source_path=source_path,
                    page_index=idx,
                    rotation=0,
                    is_deleted=False,
                )
            )
    return descriptors


def save_organized_pdf(pages: list[PageDescriptor], output_path: str | Path) -> Path:
    """Export rearranged, rotated, and filtered pages into a bit-perfect PDF without quality loss."""
    active_pages = [p for p in pages if not p.is_deleted]
    if not active_pages:
        raise ValueError("Cannot save an empty PDF. At least one active page is required.")

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    source_cache: dict[str, fitz.Document] = {}
    try:
        target_doc = fitz.open()
        for desc in active_pages:
            src_str = str(desc.source_path)
            if src_str not in source_cache:
                source_cache[src_str] = fitz.open(src_str)
            src_doc = source_cache[src_str]
            target_doc.insert_pdf(src_doc, from_page=desc.page_index, to_page=desc.page_index)
            if desc.rotation % 360 != 0:
                target_page = target_doc[-1]
                target_page.set_rotation((target_page.rotation + desc.rotation) % 360)

        target_doc.save(out, deflate=True, garbage=3)
        return out
    finally:
        for d in source_cache.values():
            d.close()


def extract_organized_pages(
    pages: list[PageDescriptor],
    output_path: str | Path,
    selected_ids: set[str] | list[str] | None = None,
) -> Path:
    """Extract specified or selected pages into a new standalone PDF."""
    if selected_ids is not None:
        target_ids = set(selected_ids)
        target_pages = [p for p in pages if p.id in target_ids and not p.is_deleted]
    else:
        target_pages = [p for p in pages if not p.is_deleted]

    if not target_pages:
        raise ValueError("No pages were selected for extraction.")

    return save_organized_pdf(target_pages, output_path)


def insert_document_descriptors(
    current_pages: list[PageDescriptor],
    insert_at_index: int,
    new_source: str | Path,
) -> list[PageDescriptor]:
    """Insert pages from another PDF at a specified index in the descriptor list."""
    new_descriptors = load_document_descriptors(new_source)
    result = list(current_pages)
    idx = max(0, min(insert_at_index, len(result)))
    result[idx:idx] = new_descriptors
    return result


def get_tessdata_path(custom_path: str | Path | None = None) -> str:
    """Return the absolute path to the Tesseract language models directory."""
    if custom_path is not None:
        cp = Path(custom_path)
        if cp.is_dir():
            return str(cp.resolve())
        raise FileNotFoundError(f"Specified tessdata directory '{custom_path}' does not exist.")

    env_prefix = os.getenv("TESSDATA_PREFIX")
    if env_prefix and Path(env_prefix).is_dir():
        return str(Path(env_prefix).resolve())

    # Check local project and frozen bundle tessdata directories
    resolved_file = Path(__file__).resolve()
    bundle_candidates: list[Path] = []
    if len(resolved_file.parents) > 2:
        bundle_candidates.append(resolved_file.parents[2] / "tessdata")
    bundle_candidates.append(resolved_file.parent / "tessdata")
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        bundle_candidates.append(Path(meipass) / "tessdata")
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        bundle_candidates.extend([exe_dir / "tessdata", exe_dir / "_internal" / "tessdata"])

    for local_dir in bundle_candidates:
        if local_dir.is_dir() and any(local_dir.glob("*.traineddata")):
            return str(local_dir)

    # Standard Linux system paths
    for candidate in [
        Path("/usr/share/tesseract-ocr/5/tessdata"),
        Path("/usr/share/tesseract-ocr/4.00/tessdata"),
        Path("/usr/share/tessdata"),
        Path("/usr/local/share/tessdata"),
    ]:
        if candidate.is_dir() and any(candidate.glob("*.traineddata")):
            return str(candidate)

    # If local directory exists even if empty, return it
    if bundle_candidates[0].is_dir():
        return str(bundle_candidates[0])

    raise FileNotFoundError(
        "Tessdata directory containing *.traineddata models was not found. "
        "Place language models in 'tessdata/' or set TESSDATA_PREFIX."
    )


def get_available_ocr_languages(tessdata_dir: str | Path | None = None) -> list[tuple[str, str]]:
    """Return list of (language_code, display_name) available in the tessdata directory."""
    try:
        tess_path = Path(get_tessdata_path(tessdata_dir))
    except FileNotFoundError:
        return [("eng", "English (eng)")]

    lang_names = {
        "eng": "English (eng)",
        "fra": "French (fra)",
        "deu": "German (deu)",
        "spa": "Spanish (spa)",
        "ita": "Italian (ita)",
        "por": "Portuguese (por)",
        "rus": "Russian (rus)",
        "chi_sim": "Chinese Simplified (chi_sim)",
        "chi_tra": "Chinese Traditional (chi_tra)",
        "jpn": "Japanese (jpn)",
    }

    found: list[tuple[str, str]] = []
    traineddata_files = list(tess_path.glob("*.traineddata"))
    for file in sorted(traineddata_files, key=lambda f: f.name):
        code = file.stem
        if code == "osd":
            continue
        display_name = lang_names.get(code, f"{code.capitalize()} ({code})")
        found.append((code, display_name))

    if not found:
        return [("eng", "English (eng)")]

    # If multiple languages are available, add an Auto multi-language entry
    if len(found) > 1:
        combo_code = "+".join(c for c, _ in found)
        found.append((combo_code, "Multi-Language Auto (All Installed)"))

    return found


def preprocess_image_for_ocr(
    image: fitz.Pixmap | Image.Image | np.ndarray,
    deskew: bool = True,
    binarize: bool = False,
) -> tuple[fitz.Pixmap, float]:
    """Preprocess image with deskewing and contrast thresholding prior to OCR.

    Returns:
        (processed_pixmap, detected_skew_angle_degrees)
    """
    if isinstance(image, fitz.Pixmap):
        if image.alpha:
            clean_pix = fitz.Pixmap(image, 0)
        else:
            clean_pix = image
        img_np = np.frombuffer(clean_pix.samples, dtype=np.uint8).reshape(
            (clean_pix.height, clean_pix.width, clean_pix.n)
        )
        if clean_pix.n == 1:
            img_bgr = cv2.cvtColor(img_np, cv2.COLOR_GRAY2BGR)
        elif clean_pix.n == 3:
            img_bgr = cv2.cvtColor(img_np, cv2.COLOR_RGB2BGR)
        else:
            img_bgr = img_np
    elif isinstance(image, Image.Image):
        img_rgb = np.array(image.convert("RGB"))
        img_bgr = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2BGR)
    elif isinstance(image, np.ndarray):
        img_bgr = image.copy()
        if len(img_bgr.shape) == 2:
            img_bgr = cv2.cvtColor(img_bgr, cv2.COLOR_GRAY2BGR)
    else:
        raise TypeError(f"Unsupported image type: {type(image)}")

    detected_angle = 0.0

    # 1. Deskewing
    if deskew:
        gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
        thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
        coords = np.column_stack(np.where(thresh > 0))
        if len(coords) >= 50:
            rect = cv2.minAreaRect(coords)
            raw_angle = rect[-1]
            if raw_angle < -45:
                angle = -(90 + raw_angle)
            elif raw_angle > 45:
                angle = 90 - raw_angle
            else:
                angle = -raw_angle

            if 0.5 <= abs(angle) <= 45.0:
                detected_angle = float(angle)
                (h, w) = img_bgr.shape[:2]
                center = (w // 2, h // 2)
                M = cv2.getRotationMatrix2D(center, detected_angle, 1.0)
                img_bgr = cv2.warpAffine(
                    img_bgr,
                    M,
                    (w, h),
                    flags=cv2.INTER_CUBIC,
                    borderMode=cv2.BORDER_REPLICATE,
                )

    # 2. Contrast Binarization
    if binarize:
        gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
        thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
        img_bgr = cv2.cvtColor(thresh, cv2.COLOR_GRAY2BGR)

    _, png_buf = cv2.imencode(".png", img_bgr)
    processed_pix = fitz.Pixmap(png_buf.tobytes())
    return processed_pix, detected_angle


def generate_searchable_pdf(
    source: str | Path,
    output_path: str | Path,
    language: str = "eng",
    dpi: int = 300,
    deskew: bool = True,
    binarize: bool = False,
    tessdata_dir: str | Path | None = None,
    progress_callback: Callable[[int, int, str], None] | None = None,
) -> Path:
    """Transform scanned documents or image collections into dual-layer searchable PDFs.

    Creates an output PDF with high-resolution visual scans on top and an invisible,
    selectable text layer underneath that can be searched using Ctrl+F.
    """
    source_path = Path(source)
    if not source_path.exists():
        raise FileNotFoundError(f"Source file '{source}' not found.")

    tess_path = get_tessdata_path(tessdata_dir)

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    with fitz.open(str(source_path)) as src_doc:
        if src_doc.is_encrypted and src_doc.needs_pass:
            raise ValueError(f"Document '{source_path.name}' is password protected. Decrypt it before performing OCR.")

        total_pages = src_doc.page_count
        if total_pages < 1:
            raise ValueError("The document has no pages to process.")

        target_doc = fitz.open()
        try:
            for idx in range(total_pages):
                current_page_num = idx + 1
                if progress_callback:
                    progress_callback(
                        current_page_num,
                        total_pages,
                        f"Recognizing text on page {current_page_num} of {total_pages}...",
                    )

                page = src_doc[idx]
                pix = page.get_pixmap(dpi=dpi, alpha=False)

                if deskew or binarize:
                    pix, _ = preprocess_image_for_ocr(pix, deskew=deskew, binarize=binarize)

                ocr_bytes = pix.pdfocr_tobytes(language=language, tessdata=tess_path, compress=True)
                with fitz.open("pdf", ocr_bytes) as ocr_page_doc:
                    target_doc.insert_pdf(ocr_page_doc)

            if progress_callback:
                progress_callback(total_pages, total_pages, "Optimizing and writing searchable PDF...")

            target_doc.save(str(out), deflate=True, garbage=3)
            return out
        finally:
            target_doc.close()


def extract_document_ocr_text(
    source: str | Path,
    language: str = "eng",
    dpi: int = 150,
    deskew: bool = False,
    binarize: bool = False,
    format_type: str = "plain",
    tessdata_dir: str | Path | None = None,
    progress_callback: Callable[[int, int, str], None] | None = None,
) -> str:
    """Perform on-device OCR and return recognized text as plain text or formatted Markdown."""
    source_path = Path(source)
    if not source_path.exists():
        raise FileNotFoundError(f"Source file '{source}' not found.")

    tess_path = get_tessdata_path(tessdata_dir)

    with fitz.open(str(source_path)) as src_doc:
        if src_doc.is_encrypted and src_doc.needs_pass:
            raise ValueError(f"Document '{source_path.name}' is password protected. Decrypt it before performing OCR.")

        total_pages = src_doc.page_count
        if total_pages < 1:
            raise ValueError("The document has no pages to process.")

        extracted_pages: list[str] = []
        for idx in range(total_pages):
            current_page_num = idx + 1
            if progress_callback:
                progress_callback(
                    current_page_num,
                    total_pages,
                    f"Extracting text from page {current_page_num} of {total_pages}...",
                )

            page = src_doc[idx]

            if not deskew and not binarize:
                tp = page.get_textpage_ocr(tessdata=tess_path, language=language, dpi=dpi, full=True)
                page_text = page.get_text(textpage=tp)
            else:
                pix = page.get_pixmap(dpi=dpi, alpha=False)
                pix, _ = preprocess_image_for_ocr(pix, deskew=deskew, binarize=binarize)
                ocr_bytes = pix.pdfocr_tobytes(language=language, tessdata=tess_path, compress=True)
                with fitz.open("pdf", ocr_bytes) as ocr_doc:
                    page_text = ocr_doc[0].get_text()

            extracted_pages.append(page_text.strip())

    if format_type.lower() == "markdown":
        sections = [f"## Page {i + 1}\n\n{text}" for i, text in enumerate(extracted_pages) if text]
        return "\n\n---\n\n".join(sections)
    else:
        sections = [f"--- Page {i + 1} ---\n{text}" for i, text in enumerate(extracted_pages) if text]
        return "\n\n".join(sections)


def export_ocr_text_file(
    source: str | Path,
    output_path: str | Path,
    language: str = "eng",
    dpi: int = 150,
    deskew: bool = False,
    binarize: bool = False,
    format_type: str = "plain",
    tessdata_dir: str | Path | None = None,
    progress_callback: Callable[[int, int, str], None] | None = None,
) -> Path:
    """Extract recognized document text and save to a local .txt or .md file."""
    text_content = extract_document_ocr_text(
        source=source,
        language=language,
        dpi=dpi,
        deskew=deskew,
        binarize=binarize,
        format_type=format_type,
        tessdata_dir=tessdata_dir,
        progress_callback=progress_callback,
    )
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text_content, encoding="utf-8")
    return out


# =============================================================================
# Phase 6: Permanent Redaction & Metadata Sanitizer
# =============================================================================

REDACTION_PATTERNS: dict[str, tuple[str, str]] = {
    "email": (
        "Email Addresses",
        r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
    ),
    "phone": (
        "Phone Numbers",
        r"(?:\+?\d{1,3}[\s.-]?)?(?:\(\d{2,4}\)|\d{3})[\s.-]?\d{3}[\s.-]?\d{4}\b",
    ),
    "ssn": (
        "SSN / National IDs",
        r"\b\d{3}[-\s]\d{2}[-\s]\d{4}\b",
    ),
    "credit_card": (
        "Credit Card Numbers",
        r"\b(?:\d{4}[-\s]?){3}\d{4}\b|\b\d{4}[-\s]?\d{6}[-\s]?\d{5}\b",
    ),
}

_STANDARD_METADATA_KEYS = (
    "title",
    "author",
    "subject",
    "keywords",
    "creator",
    "producer",
    "creationDate",
    "modDate",
    "trapped",
)


@dataclass
class RedactionBox:
    """Single rectangular redaction region in PDF page point coordinates."""

    id: str
    page_index: int  # 0-based page index
    rect: tuple[float, float, float, float]  # (x0, y0, x1, y1) in PDF points
    label: str = "Manual Region"
    category: str = "manual"
    matched_text: str = ""
    enabled: bool = True


@dataclass
class PatternMatch:
    """Sensitive pattern match discovered on a PDF page."""

    id: str
    page_index: int  # 0-based page index
    category: str
    category_label: str
    matched_text: str
    rects: list[tuple[float, float, float, float]] = field(default_factory=list)
    selected: bool = True


def _normalize_rect(rect: tuple[float, float, float, float] | fitz.Rect) -> tuple[float, float, float, float]:
    r = fitz.Rect(rect)
    r.normalize()
    return (float(r.x0), float(r.y0), float(r.x1), float(r.y1))


def _find_match_rects_on_page(page: fitz.Page, matched_text: str) -> list[tuple[float, float, float, float]]:
    """Locate bounding rectangles for a matched string on a PDF page."""
    rects = page.search_for(matched_text)
    if rects:
        return [_normalize_rect(r) for r in rects]

    # Fallback: normalize whitespace and check word sequences if PDF layout split tokens
    target_norm = re.sub(r"\s+", "", matched_text)
    if not target_norm:
        return []

    words = page.get_text("words")  # (x0, y0, x1, y1, word, block_no, line_no, word_no)
    found: list[tuple[float, float, float, float]] = []
    n = len(words)
    for start in range(n):
        combined = ""
        union_rect: fitz.Rect | None = None
        for end in range(start, min(start + 12, n)):
            w_rect = fitz.Rect(words[end][:4])
            w_text = str(words[end][4])
            combined += w_text
            union_rect = w_rect if union_rect is None else (union_rect | w_rect)
            if combined == target_norm:
                found.append(_normalize_rect(union_rect))
                break
            if not target_norm.startswith(combined):
                break
    return found


def scan_pdf_patterns(
    source: str | Path,
    categories: list[str] | None = None,
    custom_regex: str | None = None,
    case_sensitive: bool = False,
) -> list[PatternMatch]:
    """Scan a PDF document for sensitive regex patterns and locate their page coordinates."""
    source_path = Path(source)
    if not source_path.exists():
        raise FileNotFoundError(f"Source file '{source}' not found.")

    active_categories = list(REDACTION_PATTERNS.keys()) if categories is None else list(categories)
    compiled_patterns: list[tuple[str, str, re.Pattern[str]]] = []
    flags = 0 if case_sensitive else re.IGNORECASE

    for cat in active_categories:
        if cat in REDACTION_PATTERNS:
            label, expr = REDACTION_PATTERNS[cat]
            compiled_patterns.append((cat, label, re.compile(expr, flags)))

    if custom_regex and custom_regex.strip():
        try:
            compiled_patterns.append(("custom", "Custom Pattern", re.compile(custom_regex.strip(), flags)))
        except re.error as err:
            raise ValueError(f"Invalid custom regex pattern: {err}") from err

    if not compiled_patterns:
        return []

    matches: list[PatternMatch] = []
    with fitz.open(str(source_path)) as doc:
        if doc.is_encrypted and doc.needs_pass:
            raise ValueError(f"Document '{source_path.name}' is password protected. Decrypt it before scanning.")

        for page_index in range(doc.page_count):
            page = doc[page_index]
            page_text = page.get_text("text") or ""
            seen_on_page: set[tuple[str, str]] = set()

            for cat, cat_label, pattern in compiled_patterns:
                for m in pattern.finditer(page_text):
                    matched_str = m.group(0).strip()
                    if not matched_str:
                        continue
                    dedup_key = (cat, matched_str)
                    if dedup_key in seen_on_page:
                        continue
                    seen_on_page.add(dedup_key)

                    rects = _find_match_rects_on_page(page, matched_str)
                    if not rects:
                        continue
                    matches.append(
                        PatternMatch(
                            id=str(uuid.uuid4())[:8],
                            page_index=page_index,
                            category=cat,
                            category_label=cat_label,
                            matched_text=matched_str,
                            rects=rects,
                            selected=True,
                        )
                    )

    return matches


def _count_icc_profiles(doc: fitz.Document) -> list[int]:
    """Return xref numbers of ICCBased color profile streams in the document."""
    icc_xrefs: list[int] = []
    for xref in range(1, doc.xref_length()):
        try:
            obj_str = doc.xref_object(xref, compressed=False)
        except Exception:
            continue
        if "/ICCBased" in obj_str or ("/N " in obj_str and "/Alternate" in obj_str and doc.xref_is_stream(xref)):
            if doc.xref_is_stream(xref):
                n_val = doc.xref_get_key(xref, "N")
                if n_val[0] == "int" and n_val[1] in ("1", "3", "4"):
                    icc_xrefs.append(xref)
    return icc_xrefs


def _has_output_intents(doc: fitz.Document) -> bool:
    """Return True if PDF root catalog contains OutputIntents color profiles."""
    try:
        catalog_xref = doc.pdf_catalog()
        oi = doc.xref_get_key(catalog_xref, "OutputIntents")
        return oi[0] != "null"
    except Exception:
        return False


def _list_thumbnail_pages(doc: fitz.Document) -> list[int]:
    """Return 1-based page numbers that contain embedded /Thumb page thumbnails."""
    thumb_pages: list[int] = []
    for idx in range(doc.page_count):
        try:
            page_xref = doc[idx].xref
            thumb_key = doc.xref_get_key(page_xref, "Thumb")
            if thumb_key[0] != "null":
                thumb_pages.append(idx + 1)
        except Exception:
            continue
    return thumb_pages


def inspect_pdf_metadata(source: str | Path) -> dict:
    """Inspect standard Info dictionary, XMP packets, thumbnails, color profiles, and embedded files."""
    source_path = Path(source)
    if not source_path.exists():
        raise FileNotFoundError(f"Source file '{source}' not found.")

    with fitz.open(str(source_path)) as doc:
        if doc.is_encrypted and doc.needs_pass:
            raise ValueError(f"Document '{source_path.name}' is password protected. Decrypt it first.")

        raw_meta = doc.metadata or {}
        info_fields = {
            k: str(raw_meta[k])
            for k in _STANDARD_METADATA_KEYS
            if raw_meta.get(k)
        }
        xmp_xml = ""
        try:
            xmp_xml = doc.get_xml_metadata() or ""
        except Exception:
            xmp_xml = ""

        thumb_pages = _list_thumbnail_pages(doc)
        has_output_intents = _has_output_intents(doc)
        icc_xrefs = _count_icc_profiles(doc)
        embedded_names = list(doc.embfile_names()) if hasattr(doc, "embfile_names") else []

        total_findings = (
            len(info_fields)
            + (1 if xmp_xml else 0)
            + len(thumb_pages)
            + (1 if has_output_intents else 0)
            + len(icc_xrefs)
            + len(embedded_names)
        )

        return {
            "info_fields": info_fields,
            "has_xmp": bool(xmp_xml),
            "xmp_bytes": len(xmp_xml.encode("utf-8")) if xmp_xml else 0,
            "thumbnail_pages": thumb_pages,
            "has_output_intents": has_output_intents,
            "icc_profile_count": len(icc_xrefs),
            "embedded_files": embedded_names,
            "total_findings": total_findings,
        }


def _strip_color_profiles(doc: fitz.Document) -> int:
    """Remove OutputIntents from catalog and replace ICCBased color spaces with device equivalents."""
    removed_count = 0
    try:
        catalog_xref = doc.pdf_catalog()
        oi = doc.xref_get_key(catalog_xref, "OutputIntents")
        if oi[0] != "null":
            doc.xref_set_key(catalog_xref, "OutputIntents", "null")
            removed_count += 1
    except Exception:
        pass

    # Map ICCBased streams to safe DeviceGray/DeviceRGB/DeviceCMYK where referenced in ColorSpace dicts
    icc_device_map: dict[int, str] = {}
    for xref in _count_icc_profiles(doc):
        n_val = doc.xref_get_key(xref, "N")
        if n_val[1] == "1":
            icc_device_map[xref] = "/DeviceGray"
        elif n_val[1] == "4":
            icc_device_map[xref] = "/DeviceCMYK"
        else:
            icc_device_map[xref] = "/DeviceRGB"

    if icc_device_map:
        for xref in range(1, doc.xref_length()):
            try:
                cs_key = doc.xref_get_key(xref, "ColorSpace")
            except Exception:
                continue
            if cs_key[0] == "array" and "/ICCBased" in cs_key[1]:
                for icc_xref, dev_space in icc_device_map.items():
                    if f"{icc_xref} 0 R" in cs_key[1]:
                        doc.xref_set_key(xref, "ColorSpace", dev_space)
                        removed_count += 1
                        break

    return removed_count


def _sanitize_open_document(
    doc: fitz.Document,
    remove_info: bool = True,
    remove_xmp: bool = True,
    remove_thumbnails: bool = True,
    remove_color_profiles: bool = True,
    remove_embedded_files: bool = True,
) -> dict:
    """Sanitize metadata in an open PyMuPDF document and return a detailed report of deleted fields."""
    raw_meta = doc.metadata or {}
    removed_info_fields = {
        k: str(raw_meta[k])
        for k in _STANDARD_METADATA_KEYS
        if remove_info and raw_meta.get(k)
    }

    xmp_xml = ""
    try:
        xmp_xml = doc.get_xml_metadata() or ""
    except Exception:
        xmp_xml = ""
    removed_xmp_bytes = len(xmp_xml.encode("utf-8")) if (remove_xmp and xmp_xml) else 0

    thumb_pages = _list_thumbnail_pages(doc) if remove_thumbnails else []
    embedded_names = list(doc.embfile_names()) if (remove_embedded_files and hasattr(doc, "embfile_names")) else []

    deleted_items: list[str] = []

    if remove_info:
        doc.set_metadata({})
        try:
            trailer_info = doc.xref_get_key(-1, "Info")
            if trailer_info[0] != "null":
                doc.xref_set_key(-1, "Info", "null")
        except Exception:
            pass
        for k, v in removed_info_fields.items():
            deleted_items.append(f"Info.{k}: {v}")

    if remove_xmp:
        try:
            doc.del_xml_metadata()
        except Exception:
            pass
        try:
            catalog_xref = doc.pdf_catalog()
            if doc.xref_get_key(catalog_xref, "Metadata")[0] != "null":
                doc.xref_set_key(catalog_xref, "Metadata", "null")
        except Exception:
            pass
        if removed_xmp_bytes:
            deleted_items.append(f"XMP XML Metadata Packet ({removed_xmp_bytes} bytes)")

    if remove_thumbnails:
        for page_num in thumb_pages:
            try:
                doc.xref_set_key(doc[page_num - 1].xref, "Thumb", "null")
            except Exception:
                pass
        if thumb_pages:
            deleted_items.append(f"Embedded Page Thumbnails ({len(thumb_pages)} pages)")

    removed_color_profiles_count = 0
    if remove_color_profiles:
        removed_color_profiles_count = _strip_color_profiles(doc)
        if removed_color_profiles_count:
            deleted_items.append(f"Color Profiles / OutputIntents ({removed_color_profiles_count})")

    doc.scrub(
        attached_files=remove_embedded_files,
        clean_pages=False,
        embedded_files=remove_embedded_files,
        hidden_text=False,
        javascript=True,
        metadata=remove_info,
        redactions=False,
        remove_links=False,
        reset_fields=False,
        reset_responses=False,
        thumbnails=remove_thumbnails,
        xml_metadata=remove_xmp,
    )

    if embedded_names:
        deleted_items.append(f"Embedded Files ({len(embedded_names)}: {', '.join(embedded_names)})")

    return {
        "removed_info_fields": removed_info_fields,
        "removed_xmp": bool(removed_xmp_bytes),
        "removed_xmp_bytes": removed_xmp_bytes,
        "removed_thumbnails_count": len(thumb_pages),
        "removed_color_profiles_count": removed_color_profiles_count,
        "removed_embedded_files_count": len(embedded_names),
        "deleted_items": deleted_items,
    }


def sanitize_pdf_metadata(
    source: str | Path,
    output_path: str | Path,
    remove_info: bool = True,
    remove_xmp: bool = True,
    remove_thumbnails: bool = True,
    remove_color_profiles: bool = True,
    remove_embedded_files: bool = True,
) -> dict:
    """Purge document metadata, timestamps, XMP XML, embedded thumbnails, and color profiles."""
    source_path = Path(source)
    if not source_path.exists():
        raise FileNotFoundError(f"Source file '{source}' not found.")

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    with fitz.open(str(source_path)) as doc:
        if doc.is_encrypted and doc.needs_pass:
            raise ValueError(f"Document '{source_path.name}' is password protected. Decrypt it before sanitizing.")

        report = _sanitize_open_document(
            doc,
            remove_info=remove_info,
            remove_xmp=remove_xmp,
            remove_thumbnails=remove_thumbnails,
            remove_color_profiles=remove_color_profiles,
            remove_embedded_files=remove_embedded_files,
        )
        doc.save(str(out), garbage=4, clean=True, deflate=True)

    report["output_path"] = str(out)
    return report


def apply_pdf_redactions(
    source: str | Path,
    output_path: str | Path,
    redactions: list[RedactionBox | dict],
    fill_color: tuple[float, float, float] = (0.0, 0.0, 0.0),
    redact_images: bool = True,
    sanitize_metadata: bool = False,
    progress_callback: Callable[[int, int, str], None] | None = None,
) -> dict:
    """Permanently redact specified regions from PDF streams and optionally sanitize metadata."""
    source_path = Path(source)
    if not source_path.exists():
        raise FileNotFoundError(f"Source file '{source}' not found.")

    active_boxes: list[RedactionBox] = []
    for item in redactions:
        if isinstance(item, RedactionBox):
            if item.enabled:
                active_boxes.append(item)
        elif isinstance(item, dict):
            if item.get("enabled", True):
                active_boxes.append(
                    RedactionBox(
                        id=str(item.get("id", str(uuid.uuid4())[:8])),
                        page_index=int(item["page_index"]),
                        rect=tuple(item["rect"]),  # type: ignore[arg-type]
                        label=str(item.get("label", "Redaction")),
                        category=str(item.get("category", "manual")),
                        matched_text=str(item.get("matched_text", "")),
                        enabled=True,
                    )
                )

    if not active_boxes and not sanitize_metadata:
        raise ValueError("No redaction regions or metadata sanitization options were selected.")

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    by_page: dict[int, list[RedactionBox]] = {}
    for box in active_boxes:
        by_page.setdefault(box.page_index, []).append(box)

    with fitz.open(str(source_path)) as doc:
        if doc.is_encrypted and doc.needs_pass:
            raise ValueError(f"Document '{source_path.name}' is password protected. Decrypt it before redacting.")

        total_pages = max(len(by_page), 1)
        pages_redacted = 0
        regions_applied = 0

        image_mode = fitz.PDF_REDACT_IMAGE_PIXELS if redact_images else fitz.PDF_REDACT_IMAGE_NONE

        for step, (page_idx, boxes) in enumerate(sorted(by_page.items()), start=1):
            if page_idx < 0 or page_idx >= doc.page_count:
                raise IndexError(f"Page index {page_idx} out of range (0..{doc.page_count - 1})")

            if progress_callback:
                progress_callback(step, total_pages, f"Applying permanent redactions to page {page_idx + 1}...")

            page = doc[page_idx]
            for box in boxes:
                r = fitz.Rect(box.rect)
                r.normalize()
                if r.width <= 0 or r.height <= 0:
                    continue
                page.add_redact_annot(r, fill=fill_color)
                regions_applied += 1

            page.apply_redactions(
                images=image_mode,
                graphics=fitz.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED,
                text=fitz.PDF_REDACT_TEXT_REMOVE,
            )
            pages_redacted += 1

        metadata_report = None
        if sanitize_metadata:
            if progress_callback:
                progress_callback(total_pages, total_pages, "Sanitizing document metadata & XMP streams...")
            metadata_report = _sanitize_open_document(doc)

        doc.save(str(out), garbage=4, clean=True, deflate=True)

    return {
        "output_path": str(out),
        "pages_redacted": pages_redacted,
        "regions_applied": regions_applied,
        "metadata_report": metadata_report,
    }


def verify_zero_leakage(
    redacted_pdf: str | Path,
    forbidden_strings: list[str],
) -> dict:
    """Verify that redacted strings cannot be extracted, searched, or found in PDF streams."""
    pdf_path = Path(redacted_pdf)
    if not pdf_path.exists():
        raise FileNotFoundError(f"Redacted PDF '{redacted_pdf}' not found.")

    clean_targets = [s for s in dict.fromkeys(forbidden_strings) if s and s.strip()]
    leaked: list[str] = []

    with fitz.open(str(pdf_path)) as doc:
        all_text_parts: list[str] = []
        for page in doc:
            all_text_parts.append(page.get_text("text") or "")
            word_tuples = page.get_text("words") or []
            all_text_parts.append(" ".join(str(w[4]) for w in word_tuples))
            for target in clean_targets:
                if page.search_for(target):
                    if target not in leaked:
                        leaked.append(target)

        joined_text = "\n".join(all_text_parts)
        for target in clean_targets:
            if target in joined_text and target not in leaked:
                leaked.append(target)

        # Also inspect uncompressed content streams for residual literal text
        for page in doc:
            for xref in page.get_contents():
                try:
                    stream_bytes = doc.xref_stream(xref) or b""
                except Exception:
                    continue
                for target in clean_targets:
                    if target.encode("utf-8", errors="ignore") in stream_bytes:
                        if target not in leaked:
                            leaked.append(target)

    return {
        "verified": len(leaked) == 0,
        "leaked_strings": leaked,
        "checked_count": len(clean_targets),
    }


def render_redaction_page_preview(
    source: str | Path,
    page_index: int = 0,
    max_width: int = 540,
    max_height: int = 620,
) -> dict:
    """Render a PDF page to PNG bytes alongside its canvas dimensions and PDF-point scale factor."""
    source_path = Path(source)
    if not source_path.exists():
        raise FileNotFoundError(f"Source file '{source}' not found.")

    with fitz.open(str(source_path)) as doc:
        if doc.is_encrypted and doc.needs_pass:
            raise ValueError(f"Document '{source_path.name}' is password protected. Decrypt it first.")
        if page_index < 0 or page_index >= doc.page_count:
            raise IndexError(f"Page index {page_index} out of bounds (document has {doc.page_count} pages)")

        page = doc[page_index]
        rect = page.rect
        scale = min(max_width / max(rect.width, 1.0), max_height / max(rect.height, 1.0))
        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
        return {
            "png_bytes": pix.tobytes("png"),
            "canvas_width": float(pix.width),
            "canvas_height": float(pix.height),
            "page_width": float(rect.width),
            "page_height": float(rect.height),
            "scale": float(scale),
            "page_count": doc.page_count,
        }


# =============================================================================
# Phase 7: Digital Signatures & Stamp Studio Engine
# =============================================================================

STAMP_PRESETS: tuple[str, ...] = (
    "APPROVED",
    "CONFIDENTIAL",
    "DRAFT",
    "FINAL",
    "PAID",
    "REJECTED",
)

STAMP_COLORS: dict[str, tuple[str, str, tuple[int, int, int]]] = {
    "red": ("Classic Red", "#DC2626", (220, 38, 38)),
    "navy": ("Navy Blue", "#1E3A8A", (30, 58, 138)),
    "green": ("Forest Green", "#15803D", (21, 128, 61)),
    "slate": ("Charcoal Slate", "#334155", (51, 65, 85)),
}

STAMP_BORDER_STYLES: dict[str, str] = {
    "double": "Double Box",
    "solid": "Solid Frame",
    "rounded": "Rounded Badge",
    "dashed": "Dashed Seal",
}

SIGNATURE_INK_COLORS: dict[str, tuple[str, str, tuple[int, int, int]]] = {
    "black": ("Midnight Black", "#0F172A", (15, 23, 42)),
    "blue": ("Classic Blue", "#1D4ED8", (29, 78, 216)),
    "navy": ("Deep Navy", "#1E3A8A", (30, 58, 138)),
    "crimson": ("Crimson Ink", "#B91C1C", (185, 28, 28)),
}

_SIGNATURE_FONT_DEFINITIONS: list[dict] = [
    {
        "id": "chancery",
        "label": "Chancery Script",
        "description": "Flowing calligraphic chancery script",
        "fitz_fallback": "tiit",
        "candidates": [
            "/usr/share/fonts/opentype/urw-base35/Z003-MediumItalic.otf",
            "/usr/share/fonts/truetype/urw-base35/Z003-MediumItalic.ttf",
            "C:/Windows/Fonts/SCRIPTBL.TTF",
            "C:/Windows/Fonts/BRUSHSCI.TTF",
            "/System/Library/Fonts/Supplemental/SnellRoundhand.ttc",
            "/System/Library/Fonts/Supplemental/Zapfino.ttf",
        ],
    },
    {
        "id": "calligraphic",
        "label": "Calligraphic",
        "description": "Formal artistic pen calligraphy",
        "fitz_fallback": "tiit",
        "candidates": [
            "/usr/share/fonts/opentype/mathjax/MathJax_Caligraphic-Regular.otf",
            "/usr/share/fonts/opentype/urw-base35/URWBookman-DemiItalic.otf",
            "C:/Windows/Fonts/LHANDW.TTF",
            "C:/Windows/Fonts/ITCEDSCR.TTF",
            "/System/Library/Fonts/Supplemental/Apple Chancery.ttf",
        ],
    },
    {
        "id": "script",
        "label": "Editorial Script",
        "description": "Clean cursive manuscript lettering",
        "fitz_fallback": "tiit",
        "candidates": [
            "/usr/share/fonts/opentype/mathjax/MathJax_Script-Regular.otf",
            "/usr/share/fonts/opentype/urw-base35/C059-Italic.otf",
            "C:/Windows/Fonts/FREESCPT.TTF",
            "C:/Windows/Fonts/KUNSTLER.TTF",
            "/System/Library/Fonts/Supplemental/Brush Script.ttf",
        ],
    },
    {
        "id": "serif_italic",
        "label": "Classic Serif Italic",
        "description": "Executive italic serif signature",
        "fitz_fallback": "tibi",
        "candidates": [
            "/usr/share/fonts/opentype/urw-base35/P052-Italic.otf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf",
            "C:/Windows/Fonts/georgiai.ttf",
            "C:/Windows/Fonts/timesi.ttf",
            "/System/Library/Fonts/Supplemental/Georgia Italic.ttf",
        ],
    },
]

_STAMP_BOLD_FONT_CANDIDATES: tuple[str, ...] = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/opentype/urw-base35/NimbusSans-Bold.otf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "C:/Windows/Fonts/calibrib.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
)


@dataclass
class PlacementItem:
    """Normalized signature or stamp overlay placed on a specific PDF page."""

    id: str
    page_index: int
    nx: float
    ny: float
    nw: float
    nh: float
    png_bytes: bytes
    label: str = "Signature"
    kind: str = "signature"  # "signature" | "initials" | "stamp"
    opacity: float = 1.0
    rotation: float = 0.0


def _parse_rgb_color(color: str | tuple[int, int, int]) -> tuple[int, int, int]:
    """Normalize a hex color string or RGB tuple into (r, g, b) ints."""
    if isinstance(color, tuple) and len(color) >= 3:
        return (int(color[0]), int(color[1]), int(color[2]))
    if isinstance(color, str):
        key = color.strip().lower()
        if key in SIGNATURE_INK_COLORS:
            return SIGNATURE_INK_COLORS[key][2]
        if key in STAMP_COLORS:
            return STAMP_COLORS[key][2]
        cleaned = key.lstrip("#")
        if len(cleaned) == 6:
            return (
                int(cleaned[0:2], 16),
                int(cleaned[2:4], 16),
                int(cleaned[4:6], 16),
            )
    return (15, 23, 42)


def _find_first_existing_font(candidates: tuple[str, ...] | list[str]) -> str | None:
    for path in candidates:
        if path and os.path.exists(path):
            return path
    return None


def compute_quadratic_bezier_segments(
    points: list[tuple[float, float]],
) -> tuple[tuple[float, float] | None, list[tuple[float, float, float, float]]]:
    """Convert raw pointer samples into midpoint quadratic Bezier segments.

    Returns ``(start_point, [(cp_x, cp_y, end_x, end_y), ...])``.
    For a 2-point stroke, the control point is the midpoint so the curve is linear.
    """
    if not points:
        return None, []
    start = (float(points[0][0]), float(points[0][1]))
    if len(points) == 1:
        return start, []
    if len(points) == 2:
        p1 = (float(points[1][0]), float(points[1][1]))
        cx = (start[0] + p1[0]) / 2.0
        cy = (start[1] + p1[1]) / 2.0
        return start, [(cx, cy, p1[0], p1[1])]

    segments: list[tuple[float, float, float, float]] = []
    for idx in range(1, len(points) - 1):
        px, py = float(points[idx][0]), float(points[idx][1])
        nx, ny = float(points[idx + 1][0]), float(points[idx + 1][1])
        mid_x = (px + nx) / 2.0
        mid_y = (py + ny) / 2.0
        segments.append((px, py, mid_x, mid_y))

    last_x, last_y = float(points[-1][0]), float(points[-1][1])
    prev_x, prev_y = float(points[-2][0]), float(points[-2][1])
    segments.append(((prev_x + last_x) / 2.0, (prev_y + last_y) / 2.0, last_x, last_y))
    return start, segments


def _evaluate_quadratic_bezier(
    p0: tuple[float, float],
    cp: tuple[float, float],
    p1: tuple[float, float],
    steps: int = 12,
) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    for i in range(steps + 1):
        t = i / steps
        inv = 1.0 - t
        x = inv * inv * p0[0] + 2.0 * inv * t * cp[0] + t * t * p1[0]
        y = inv * inv * p0[1] + 2.0 * inv * t * cp[1] + t * t * p1[1]
        pts.append((x, y))
    return pts


def _crop_transparent_png(img: Image.Image, padding: int = 12) -> bytes:
    """Tightly crop an RGBA image to non-transparent bounds with padding and return PNG bytes."""
    rgba = img.convert("RGBA")
    bbox = rgba.getbbox()
    if bbox is None:
        raise ValueError("Rendered graphic contains no visible pixels.")
    left = max(0, bbox[0] - padding)
    top = max(0, bbox[1] - padding)
    right = min(rgba.width, bbox[2] + padding)
    bottom = min(rgba.height, bbox[3] + padding)
    cropped = rgba.crop((left, top, right, bottom))
    buf = io.BytesIO()
    cropped.save(buf, format="PNG")
    return buf.getvalue()


def render_drawn_signature_png(
    strokes: list[list[tuple[float, float]]],
    canvas_width: float = 520.0,
    canvas_height: float = 180.0,
    stroke_width: float = 3.5,
    ink_color: str | tuple[int, int, int] = "#0F172A",
    padding: int = 16,
    scale: int = 2,
) -> bytes:
    """Rasterize smoothed quadratic-Bezier signature strokes into a transparent PNG."""
    valid_strokes = [s for s in strokes if s]
    if not valid_strokes:
        raise ValueError("Signature pad is empty. Draw your signature first.")

    r, g, b = _parse_rgb_color(ink_color)
    rgba_ink = (r, g, b, 255)
    w = max(int(math.ceil(canvas_width * scale)), 32)
    h = max(int(math.ceil(canvas_height * scale)), 32)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    scaled_width = max(int(round(stroke_width * scale)), 2)
    radius = scaled_width / 2.0

    for raw_stroke in valid_strokes:
        scaled_pts = [(float(x) * scale, float(y) * scale) for x, y in raw_stroke]
        start, segments = compute_quadratic_bezier_segments(scaled_pts)
        if start is None:
            continue
        if not segments:
            draw.ellipse(
                [start[0] - radius, start[1] - radius, start[0] + radius, start[1] + radius],
                fill=rgba_ink,
            )
            continue

        dense_pts: list[tuple[float, float]] = [start]
        cur = start
        for cpx, cpy, ex, ey in segments:
            seg_pts = _evaluate_quadratic_bezier(cur, (cpx, cpy), (ex, ey), steps=10)
            dense_pts.extend(seg_pts[1:])
            cur = (ex, ey)

        draw.line(dense_pts, fill=rgba_ink, width=scaled_width, joint="curve")
        for pt in (dense_pts[0], dense_pts[-1]):
            draw.ellipse(
                [pt[0] - radius, pt[1] - radius, pt[0] + radius, pt[1] + radius],
                fill=rgba_ink,
            )

    return _crop_transparent_png(img, padding=padding)


def remove_signature_background(
    source: str | Path | bytes,
    threshold: int = 220,
    feather: int = 28,
    ink_tint: tuple[int, int, int] | None = None,
) -> bytes:
    """Remove bright/white paper backgrounds from an uploaded signature image via PIL/NumPy."""
    if isinstance(source, (str, Path)):
        src_path = Path(source)
        if not src_path.exists():
            raise FileNotFoundError(f"Signature image '{source}' not found.")
        img = Image.open(str(src_path)).convert("RGBA")
    elif isinstance(source, (bytes, bytearray)):
        img = Image.open(io.BytesIO(bytes(source))).convert("RGBA")
    else:
        raise TypeError("source must be a file path or image bytes")

    arr = np.array(img, dtype=np.float32)
    rgb = arr[:, :, :3]
    alpha = arr[:, :, 3]

    # Perceived luminance + low-chroma check preserves colored ink while erasing paper
    lum = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]
    chroma = np.max(rgb, axis=2) - np.min(rgb, axis=2)
    is_paper_hue = chroma <= 55.0

    thresh = float(max(100, min(254, threshold)))
    feath = float(max(1, feather))
    low = thresh - feath

    # Fully transparent above threshold; smooth linear ramp in [low, thresh]
    factor = np.ones_like(lum, dtype=np.float32)
    ramp_mask = is_paper_hue & (lum >= low) & (lum < thresh)
    factor[ramp_mask] = (thresh - lum[ramp_mask]) / feath
    factor[is_paper_hue & (lum >= thresh)] = 0.0

    new_alpha = np.clip(alpha * factor, 0.0, 255.0)
    arr[:, :, 3] = new_alpha

    if ink_tint is not None:
        ink_mask = new_alpha > 8.0
        arr[ink_mask, 0] = float(ink_tint[0])
        arr[ink_mask, 1] = float(ink_tint[1])
        arr[ink_mask, 2] = float(ink_tint[2])

    cleaned = Image.fromarray(arr.astype(np.uint8), mode="RGBA")
    return _crop_transparent_png(cleaned, padding=10)


def get_available_signature_fonts() -> list[dict[str, str]]:
    """Return cursive/script typography presets with resolved local font paths when available."""
    results: list[dict[str, str]] = []
    for entry in _SIGNATURE_FONT_DEFINITIONS:
        resolved = _find_first_existing_font(entry["candidates"]) or ""
        results.append(
            {
                "id": entry["id"],
                "label": entry["label"],
                "description": entry["description"],
                "font_path": resolved,
            }
        )
    return results


def render_typed_signature_png(
    text: str,
    font_style: str = "chancery",
    ink_color: str | tuple[int, int, int] = "#0F172A",
    font_size: int = 92,
) -> bytes:
    """Render a typed name into a transparent cursive signature PNG."""
    cleaned = (text or "").strip()
    if not cleaned:
        raise ValueError("Please enter your name to generate a typed signature.")

    r, g, b = _parse_rgb_color(ink_color)
    profile = next((f for f in _SIGNATURE_FONT_DEFINITIONS if f["id"] == font_style), _SIGNATURE_FONT_DEFINITIONS[0])
    font_path = _find_first_existing_font(profile["candidates"])

    if font_path:
        font = ImageFont.truetype(font_path, font_size)
        probe = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
        probe_draw = ImageDraw.Draw(probe)
        bbox = probe_draw.textbbox((0, 0), cleaned, font=font)
        tw = max(bbox[2] - bbox[0], 20)
        th = max(bbox[3] - bbox[1], 20)
        pad = 24
        canvas = Image.new("RGBA", (tw + pad * 2, th + pad * 2), (0, 0, 0, 0))
        draw = ImageDraw.Draw(canvas)
        draw.text((pad - bbox[0], pad - bbox[1]), cleaned, font=font, fill=(r, g, b, 255))
        return _crop_transparent_png(canvas, padding=10)

    # Portable PyMuPDF built-in italic serif fallback if no OS cursive font exists
    with fitz.open() as tmp_doc:
        width_pt = max(len(cleaned) * font_size * 0.72 + 80.0, 240.0)
        height_pt = float(font_size * 2.0)
        page = tmp_doc.new_page(width=width_pt, height=height_pt)
        page.insert_text(
            fitz.Point(28.0, font_size * 1.25),
            cleaned,
            fontname=profile.get("fitz_fallback", "tiit"),
            fontsize=float(font_size),
            color=(r / 255.0, g / 255.0, b / 255.0),
        )
        pix = page.get_pixmap(alpha=True)
        img = Image.frombytes("RGBA", [pix.width, pix.height], pix.samples)
        return _crop_transparent_png(img, padding=10)


def _load_stamp_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    font_path = _find_first_existing_font(_STAMP_BOLD_FONT_CANDIDATES)
    if font_path:
        return ImageFont.truetype(font_path, size)
    return ImageFont.load_default()


def render_stamp_image(
    text: str = "APPROVED",
    color_key: str = "red",
    border_style: str = "double",
    include_date: bool = True,
    include_time: bool = False,
    operator_name: str = "",
    custom_subtext: str = "",
    rotation: float = -12.0,
    opacity: float = 0.92,
    timestamp: datetime | None = None,
) -> bytes:
    """Render an official customizable rubber stamp to high-resolution transparent PNG bytes."""
    main_text = (text or "").strip().upper()
    if not main_text:
        raise ValueError("Stamp text cannot be empty.")

    r, g, b = _parse_rgb_color(color_key)
    op = max(0.15, min(1.0, float(opacity)))
    alpha_full = int(round(255 * op))
    ink = (r, g, b, alpha_full)
    tint_bg = (r, g, b, int(round(22 * op)))

    now = timestamp or datetime.now()
    meta_parts: list[str] = []
    if include_date:
        meta_parts.append(now.strftime("%Y-%m-%d"))
    if include_time:
        meta_parts.append(now.strftime("%H:%M"))
    if operator_name.strip():
        meta_parts.append(operator_name.strip().upper())

    sub_lines: list[str] = []
    if custom_subtext.strip():
        sub_lines.append(custom_subtext.strip().upper())
    if meta_parts:
        sub_lines.append(" • ".join(meta_parts))

    main_font = _load_stamp_font(44)
    sub_font = _load_stamp_font(17)

    probe = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    pdraw = ImageDraw.Draw(probe)
    main_bbox = pdraw.textbbox((0, 0), main_text, font=main_font)
    main_w = main_bbox[2] - main_bbox[0]
    main_h = main_bbox[3] - main_bbox[1]

    sub_bboxes = [pdraw.textbbox((0, 0), line, font=sub_font) for line in sub_lines]
    sub_widths = [bb[2] - bb[0] for bb in sub_bboxes]
    sub_heights = [bb[3] - bb[1] for bb in sub_bboxes]

    content_w = max([main_w, *sub_widths, 180])
    pad_x = 34
    pad_y = 22
    line_gap = 10
    total_sub_h = sum(sub_heights) + (line_gap * len(sub_lines))
    divider_space = 14 if sub_lines else 0

    box_w = content_w + pad_x * 2
    box_h = main_h + total_sub_h + divider_space + pad_y * 2

    margin = 16
    canvas = Image.new("RGBA", (box_w + margin * 2, box_h + margin * 2), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    x0, y0 = margin, margin
    x1, y1 = margin + box_w, margin + box_h

    style_key = border_style.lower().strip()
    if style_key == "rounded":
        draw.rounded_rectangle([x0, y0, x1, y1], radius=18, fill=tint_bg, outline=ink, width=5)
        draw.rounded_rectangle([x0 + 7, y0 + 7, x1 - 7, y1 - 7], radius=12, outline=ink, width=2)
    elif style_key == "solid":
        draw.rectangle([x0, y0, x1, y1], fill=tint_bg, outline=ink, width=6)
    elif style_key == "dashed":
        draw.rectangle([x0, y0, x1, y1], fill=tint_bg)
        dash = 14
        gap = 8
        for sx in range(x0, x1, dash + gap):
            draw.line([(sx, y0), (min(sx + dash, x1), y0)], fill=ink, width=5)
            draw.line([(sx, y1), (min(sx + dash, x1), y1)], fill=ink, width=5)
        for sy in range(y0, y1, dash + gap):
            draw.line([(x0, sy), (x0, min(sy + dash, y1))], fill=ink, width=5)
            draw.line([(x1, sy), (x1, min(sy + dash, y1))], fill=ink, width=5)
    else:  # "double" default
        draw.rectangle([x0, y0, x1, y1], fill=tint_bg, outline=ink, width=5)
        draw.rectangle([x0 + 8, y0 + 8, x1 - 8, y1 - 8], outline=ink, width=2)

    cur_y = y0 + pad_y
    main_x = x0 + (box_w - main_w) // 2 - main_bbox[0]
    draw.text((main_x, cur_y - main_bbox[1]), main_text, font=main_font, fill=ink)
    cur_y += main_h

    if sub_lines:
        cur_y += 8
        draw.line([(x0 + 20, cur_y), (x1 - 20, cur_y)], fill=ink, width=2)
        cur_y += 6
        for line, bb, lw, lh in zip(sub_lines, sub_bboxes, sub_widths, sub_heights):
            cur_y += line_gap // 2
            lx = x0 + (box_w - lw) // 2 - bb[0]
            draw.text((lx, cur_y - bb[1]), line, font=sub_font, fill=ink)
            cur_y += lh + line_gap // 2

    if abs(float(rotation)) > 0.05:
        canvas = canvas.rotate(-float(rotation), resample=Image.Resampling.BICUBIC, expand=True)

    return _crop_transparent_png(canvas, padding=8)


def get_signature_vault_dir(vault_dir: str | Path | None = None) -> Path:
    """Return and ensure the local directory storing saved signatures."""
    target = Path(vault_dir) if vault_dir else (Path.home() / "Documents" / "PDF-OPS" / ".signature_vault")
    target.mkdir(parents=True, exist_ok=True)
    return target


def save_signature_to_vault(
    png_bytes: bytes,
    name: str,
    kind: str = "drawn",
    vault_dir: str | Path | None = None,
) -> dict:
    """Persist a signature PNG and metadata entry into the local signature vault."""
    if not png_bytes:
        raise ValueError("Cannot save an empty signature to the vault.")
    with Image.open(io.BytesIO(png_bytes)) as verified_img:
        verified_img.verify()

    vdir = get_signature_vault_dir(vault_dir)
    index_path = vdir / "vault_index.json"
    entries: list[dict] = []
    if index_path.exists():
        try:
            entries = json.loads(index_path.read_text(encoding="utf-8"))
        except Exception:
            entries = []

    sig_id = str(uuid.uuid4())[:10]
    png_path = vdir / f"sig_{sig_id}.png"
    png_path.write_bytes(png_bytes)

    entry = {
        "id": sig_id,
        "name": (name or "").strip() or f"Signature {len(entries) + 1}",
        "kind": kind,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "filename": png_path.name,
    }
    entries.insert(0, entry)
    index_path.write_text(json.dumps(entries, indent=2), encoding="utf-8")

    return {**entry, "png_path": str(png_path)}


def list_vault_signatures(vault_dir: str | Path | None = None) -> list[dict]:
    """List saved signatures available in the local signature vault."""
    vdir = get_signature_vault_dir(vault_dir)
    index_path = vdir / "vault_index.json"
    if not index_path.exists():
        return []
    try:
        entries = json.loads(index_path.read_text(encoding="utf-8"))
    except Exception:
        return []

    valid_entries: list[dict] = []
    for item in entries:
        png_path = vdir / str(item.get("filename", ""))
        if png_path.exists():
            valid_entries.append({**item, "png_path": str(png_path)})
    return valid_entries


def load_vault_signature_bytes(sig_id: str, vault_dir: str | Path | None = None) -> bytes:
    """Load raw PNG bytes for a signature stored in the local vault."""
    for entry in list_vault_signatures(vault_dir):
        if entry["id"] == sig_id:
            return Path(entry["png_path"]).read_bytes()
    raise FileNotFoundError(f"Vault signature '{sig_id}' was not found.")


def delete_vault_signature(sig_id: str, vault_dir: str | Path | None = None) -> bool:
    """Delete a signature from the local vault index and disk."""
    vdir = get_signature_vault_dir(vault_dir)
    index_path = vdir / "vault_index.json"
    if not index_path.exists():
        return False
    try:
        entries = json.loads(index_path.read_text(encoding="utf-8"))
    except Exception:
        return False

    kept: list[dict] = []
    removed = False
    for item in entries:
        if item.get("id") == sig_id:
            removed = True
            png_path = vdir / str(item.get("filename", ""))
            if png_path.exists():
                png_path.unlink(missing_ok=True)
        else:
            kept.append(item)

    if removed:
        index_path.write_text(json.dumps(kept, indent=2), encoding="utf-8")
    return removed


def build_multipage_placements(
    page_count: int,
    mode: str,
    primary_png: bytes,
    secondary_png: bytes | None = None,
    primary_rect: tuple[float, float, float, float] = (0.68, 0.84, 0.24, 0.09),
    secondary_rect: tuple[float, float, float, float] = (0.78, 0.88, 0.14, 0.06),
    page_range: str = "",
    primary_label: str = "Signature",
    secondary_label: str = "Initials",
    kind: str = "signature",
    opacity: float = 1.0,
) -> list[PlacementItem]:
    """Generate normalized multi-page placements for common contract signing workflows."""
    if page_count < 1:
        raise ValueError("Document has no pages.")
    if not primary_png:
        raise ValueError("Primary signature or stamp image is required.")

    norm_mode = mode.strip().lower()
    items: list[PlacementItem] = []

    def _clamp_box(rect: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
        nx = max(0.0, min(0.95, float(rect[0])))
        ny = max(0.0, min(0.95, float(rect[1])))
        nw = max(0.04, min(1.0 - nx, float(rect[2])))
        nh = max(0.03, min(1.0 - ny, float(rect[3])))
        return nx, ny, nw, nh

    pnx, pny, pnw, pnh = _clamp_box(primary_rect)
    snx, sny, snw, snh = _clamp_box(secondary_rect)

    if norm_mode == "all_pages":
        for p_idx in range(page_count):
            items.append(
                PlacementItem(
                    id=str(uuid.uuid4())[:8],
                    page_index=p_idx,
                    nx=pnx,
                    ny=pny,
                    nw=pnw,
                    nh=pnh,
                    png_bytes=primary_png,
                    label=primary_label,
                    kind=kind,
                    opacity=opacity,
                )
            )
    elif norm_mode == "final_page":
        items.append(
            PlacementItem(
                id=str(uuid.uuid4())[:8],
                page_index=page_count - 1,
                nx=pnx,
                ny=pny,
                nw=pnw,
                nh=pnh,
                png_bytes=primary_png,
                label=primary_label,
                kind=kind,
                opacity=opacity,
            )
        )
    elif norm_mode == "initial_all_sign_last":
        init_png = secondary_png or primary_png
        for p_idx in range(page_count - 1):
            items.append(
                PlacementItem(
                    id=str(uuid.uuid4())[:8],
                    page_index=p_idx,
                    nx=snx,
                    ny=sny,
                    nw=snw,
                    nh=snh,
                    png_bytes=init_png,
                    label=secondary_label,
                    kind="initials",
                    opacity=opacity,
                )
            )
        items.append(
            PlacementItem(
                id=str(uuid.uuid4())[:8],
                page_index=page_count - 1,
                nx=pnx,
                ny=pny,
                nw=pnw,
                nh=pnh,
                png_bytes=primary_png,
                label=primary_label,
                kind=kind,
                opacity=opacity,
            )
        )
    elif norm_mode == "custom_range":
        target_pages = [p - 1 for p in dict.fromkeys(parse_page_ranges(page_range, page_count))]
        for p_idx in target_pages:
            items.append(
                PlacementItem(
                    id=str(uuid.uuid4())[:8],
                    page_index=p_idx,
                    nx=pnx,
                    ny=pny,
                    nw=pnw,
                    nh=pnh,
                    png_bytes=primary_png,
                    label=primary_label,
                    kind=kind,
                    opacity=opacity,
                )
            )
    else:
        raise ValueError(f"Unsupported multi-page mode '{mode}'.")

    return items


def _apply_opacity_and_rotation(
    png_bytes: bytes,
    opacity: float = 1.0,
    rotation: float = 0.0,
) -> bytes:
    """Apply overlay opacity and rotation cleanly to an RGBA PNG buffer."""
    op = max(0.05, min(1.0, float(opacity)))
    if op >= 0.999 and abs(float(rotation)) <= 0.05:
        return png_bytes

    with Image.open(io.BytesIO(png_bytes)) as img:
        rgba = img.convert("RGBA")
        if op < 0.999:
            arr = np.array(rgba, dtype=np.float32)
            arr[:, :, 3] = np.clip(arr[:, :, 3] * op, 0.0, 255.0)
            rgba = Image.fromarray(arr.astype(np.uint8), mode="RGBA")
        if abs(float(rotation)) > 0.05:
            rgba = rgba.rotate(-float(rotation), resample=Image.Resampling.BICUBIC, expand=True)
        buf = io.BytesIO()
        rgba.save(buf, format="PNG")
        return buf.getvalue()


def _compute_file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        while chunk := fh.read(65536):
            digest.update(chunk)
    return digest.hexdigest()


def verify_signed_pdf_integrity(pdf_path: str | Path) -> dict:
    """Compute a local SHA-256 integrity fingerprint and summarize embedded visual graphics."""
    target = Path(pdf_path)
    if not target.exists():
        raise FileNotFoundError(f"PDF file '{pdf_path}' not found.")

    sha256 = _compute_file_sha256(target)
    with fitz.open(str(target)) as doc:
        image_count = sum(len(page.get_images(full=True)) for page in doc)
        return {
            "path": str(target),
            "sha256": sha256,
            "page_count": doc.page_count,
            "embedded_image_count": image_count,
            "is_encrypted": bool(doc.is_encrypted),
        }


def apply_signatures_and_stamps(
    source: str | Path,
    output_path: str | Path,
    placements: list[PlacementItem | dict],
    progress_callback: Callable[[int, int, str], None] | None = None,
) -> dict:
    """Embed signature and stamp PNG overlays onto exact normalized PDF coordinates."""
    source_path = Path(source)
    if not source_path.exists():
        raise FileNotFoundError(f"Source file '{source}' not found.")

    normalized_items: list[PlacementItem] = []
    for raw in placements:
        if isinstance(raw, PlacementItem):
            normalized_items.append(raw)
        elif isinstance(raw, dict):
            normalized_items.append(
                PlacementItem(
                    id=str(raw.get("id", str(uuid.uuid4())[:8])),
                    page_index=int(raw["page_index"]),
                    nx=float(raw["nx"]),
                    ny=float(raw["ny"]),
                    nw=float(raw["nw"]),
                    nh=float(raw["nh"]),
                    png_bytes=bytes(raw["png_bytes"]),
                    label=str(raw.get("label", "Signature")),
                    kind=str(raw.get("kind", "signature")),
                    opacity=float(raw.get("opacity", 1.0)),
                    rotation=float(raw.get("rotation", 0.0)),
                )
            )

    if not normalized_items:
        raise ValueError("No signature or stamp placements were provided.")

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    sha_before = _compute_file_sha256(source_path)

    by_page: dict[int, list[PlacementItem]] = {}
    for item in normalized_items:
        by_page.setdefault(item.page_index, []).append(item)

    with fitz.open(str(source_path)) as doc:
        if doc.is_encrypted and doc.needs_pass:
            raise ValueError(f"Document '{source_path.name}' is password protected. Decrypt it before signing.")

        total_pages = max(len(by_page), 1)
        placements_applied = 0

        for step, (page_idx, page_items) in enumerate(sorted(by_page.items()), start=1):
            if page_idx < 0 or page_idx >= doc.page_count:
                raise IndexError(f"Page index {page_idx} out of range (0..{doc.page_count - 1})")

            if progress_callback:
                progress_callback(step, total_pages, f"Embedding signatures & stamps on page {page_idx + 1}...")

            page = doc[page_idx]
            page_rect = page.rect
            pw, ph = float(page_rect.width), float(page_rect.height)

            for item in page_items:
                x0 = max(0.0, min(item.nx, 0.99)) * pw
                y0 = max(0.0, min(item.ny, 0.99)) * ph
                x1 = min(pw, x0 + max(0.02, item.nw) * pw)
                y1 = min(ph, y0 + max(0.02, item.nh) * ph)
                target_rect = fitz.Rect(x0, y0, max(x0 + 4.0, x1), max(y0 + 4.0, y1))

                final_png = _apply_opacity_and_rotation(
                    item.png_bytes,
                    opacity=item.opacity,
                    rotation=item.rotation,
                )
                page.insert_image(
                    target_rect,
                    stream=final_png,
                    keep_proportion=True,
                    overlay=True,
                )
                placements_applied += 1

        doc.save(str(out), garbage=3, deflate=True)

    sha_after = _compute_file_sha256(out)
    return {
        "output_path": str(out),
        "pages_signed": len(by_page),
        "placements_applied": placements_applied,
        "sha256_before": sha_before,
        "sha256_after": sha_after,
    }


# ---------------------------------------------------------------------------
# Phase 8: Interactive Form Filler & Flattener (AcroForms)
# ---------------------------------------------------------------------------


_FORM_TYPE_MAP: dict[int, tuple[str, str]] = {
    fitz.PDF_WIDGET_TYPE_TEXT: ("text", "Text"),
    fitz.PDF_WIDGET_TYPE_CHECKBOX: ("checkbox", "Checkbox"),
    fitz.PDF_WIDGET_TYPE_RADIOBUTTON: ("radio", "Radio Group"),
    fitz.PDF_WIDGET_TYPE_COMBOBOX: ("combobox", "Dropdown"),
    fitz.PDF_WIDGET_TYPE_LISTBOX: ("listbox", "List Box"),
    fitz.PDF_WIDGET_TYPE_SIGNATURE: ("signature", "Signature"),
    fitz.PDF_WIDGET_TYPE_BUTTON: ("button", "Button"),
}

_FILLABLE_FORM_TYPES = {"text", "checkbox", "radio", "combobox", "listbox"}


@dataclass
class FormFieldDescriptor:
    """Structured descriptor for an AcroForm field or grouped radio control."""

    key: str
    field_name: str
    field_label: str
    field_type: str
    field_type_label: str
    page_index: int
    norm_rect: tuple[float, float, float, float]
    pdf_rect: tuple[float, float, float, float]
    value: object
    default_value: object
    options: list[str] = field(default_factory=list)
    option_entries: list[dict] = field(default_factory=list)
    is_read_only: bool = False
    is_required: bool = False
    is_multiline: bool = False
    is_password: bool = False
    is_fillable: bool = True
    xrefs: list[int] = field(default_factory=list)
    tab_index: int = 0


def _normalize_choice_values(raw_choices: list | None) -> list[str]:
    """Normalize PyMuPDF choice_values entries into clean display/export strings."""
    if not raw_choices:
        return []
    normalized: list[str] = []
    for item in raw_choices:
        if isinstance(item, (tuple, list)) and item:
            val = str(item[0])
        else:
            val = str(item)
        if val not in normalized:
            normalized.append(val)
    return normalized


def _normalize_widget_rect(rect: fitz.Rect, page_rect: fitz.Rect) -> tuple[float, float, float, float]:
    pw = max(float(page_rect.width), 1.0)
    ph = max(float(page_rect.height), 1.0)
    nx = max(0.0, min(1.0, float(rect.x0) / pw))
    ny = max(0.0, min(1.0, float(rect.y0) / ph))
    nw = max(0.005, min(1.0 - nx, float(rect.width) / pw))
    nh = max(0.005, min(1.0 - ny, float(rect.height) / ph))
    return (nx, ny, nw, nh)


def _extract_radio_on_state(widget: fitz.Widget, fallback_index: int) -> str:
    """Resolve the distinct on-state label for an individual radio widget."""
    on_state = widget.on_state()
    if on_state and str(on_state) not in ("Off", "None"):
        return str(on_state)
    try:
        states = widget.button_states() or {}
        for state_name in states.get("normal") or []:
            if str(state_name) not in ("Off", "None"):
                return str(state_name)
    except Exception:
        pass
    caption = getattr(widget, "button_caption", None)
    if caption and str(caption).strip():
        return str(caption).strip()
    return f"Option {fallback_index}"


def _collect_form_fields(doc: fitz.Document) -> list[FormFieldDescriptor]:
    """Parse all AcroForm widgets across pages into tab-ordered descriptors."""
    descriptors: list[FormFieldDescriptor] = []
    radio_groups: dict[str, dict] = {}
    used_keys: set[str] = set()

    for page_idx in range(doc.page_count):
        page = doc[page_idx]
        page_rect = page.rect
        for widget in page.widgets():
            raw_type = int(widget.field_type)
            ftype, ftype_label = _FORM_TYPE_MAP.get(raw_type, ("unknown", "Unknown"))
            raw_name = (widget.field_name or "").strip()
            display_label = (widget.field_label or "").strip() or raw_name or f"Field {widget.xref}"
            flags = int(getattr(widget, "field_flags", 0) or 0)
            is_read_only = bool(flags & fitz.PDF_FIELD_IS_READ_ONLY)
            is_required = bool(flags & fitz.PDF_FIELD_IS_REQUIRED)
            is_multiline = bool(flags & fitz.PDF_TX_FIELD_IS_MULTILINE)
            is_password = bool(flags & fitz.PDF_TX_FIELD_IS_PASSWORD)
            norm_r = _normalize_widget_rect(widget.rect, page_rect)
            pdf_r = (
                float(widget.rect.x0),
                float(widget.rect.y0),
                float(widget.rect.x1),
                float(widget.rect.y1),
            )

            if ftype == "radio":
                group_id = raw_name or f"radio_{page_idx}_{widget.xref}"
                group = radio_groups.get(group_id)
                if group is None:
                    group = {
                        "key": group_id,
                        "field_name": raw_name or group_id,
                        "field_label": display_label,
                        "page_index": page_idx,
                        "norm_rect": norm_r,
                        "pdf_rect": pdf_r,
                        "options": [],
                        "option_entries": [],
                        "value": "",
                        "is_read_only": is_read_only,
                        "is_required": is_required,
                        "xrefs": [],
                    }
                    radio_groups[group_id] = group

                opt_idx = len(group["options"]) + 1
                opt_val = _extract_radio_on_state(widget, opt_idx)
                if opt_val in group["options"]:
                    opt_val = f"{opt_val} ({opt_idx})"

                is_checked = widget.field_value not in (None, "", False, "Off", "off")
                if is_checked and not group["value"]:
                    group["value"] = opt_val

                group["options"].append(opt_val)
                group["option_entries"].append(
                    {
                        "value": opt_val,
                        "raw_on_state": widget.on_state(),
                        "page_index": page_idx,
                        "norm_rect": norm_r,
                        "pdf_rect": pdf_r,
                        "xref": int(widget.xref),
                    }
                )
                group["xrefs"].append(int(widget.xref))
                group["is_read_only"] = group["is_read_only"] and is_read_only
                group["is_required"] = group["is_required"] or is_required
                continue

            base_key = raw_name or f"field_{widget.xref}"
            field_key = base_key
            if field_key in used_keys:
                field_key = f"{base_key}__p{page_idx + 1}_{widget.xref}"
            used_keys.add(field_key)

            options: list[str] = []
            if ftype == "checkbox":
                val: object = widget.field_value not in (None, "", False, "Off", "off")
            elif ftype in ("combobox", "listbox"):
                options = _normalize_choice_values(getattr(widget, "choice_values", None))
                val = "" if widget.field_value is None else str(widget.field_value)
            elif ftype == "text":
                val = "" if widget.field_value is None else str(widget.field_value)
            else:
                val = "" if widget.field_value is None else str(widget.field_value)

            is_fillable = ftype in _FILLABLE_FORM_TYPES and not is_read_only
            descriptors.append(
                FormFieldDescriptor(
                    key=field_key,
                    field_name=raw_name or field_key,
                    field_label=display_label,
                    field_type=ftype,
                    field_type_label=ftype_label,
                    page_index=page_idx,
                    norm_rect=norm_r,
                    pdf_rect=pdf_r,
                    value=val,
                    default_value=val,
                    options=options,
                    is_read_only=is_read_only,
                    is_required=is_required,
                    is_multiline=is_multiline,
                    is_password=is_password,
                    is_fillable=is_fillable,
                    xrefs=[int(widget.xref)],
                )
            )

    for group in radio_groups.values():
        key = group["key"]
        if key in used_keys:
            key = f"{key}__radio_{group['xrefs'][0]}"
        used_keys.add(key)
        descriptors.append(
            FormFieldDescriptor(
                key=key,
                field_name=group["field_name"],
                field_label=group["field_label"],
                field_type="radio",
                field_type_label="Radio Group",
                page_index=group["page_index"],
                norm_rect=group["norm_rect"],
                pdf_rect=group["pdf_rect"],
                value=group["value"],
                default_value=group["value"],
                options=group["options"],
                option_entries=group["option_entries"],
                is_read_only=group["is_read_only"],
                is_required=group["is_required"],
                is_fillable=not group["is_read_only"],
                xrefs=group["xrefs"],
            )
        )

    # Sort in natural reading / keyboard tab order: page, top-to-bottom (bucketed slightly), left-to-right
    descriptors.sort(
        key=lambda d: (d.page_index, round(d.pdf_rect[1] / 6.0), round(d.pdf_rect[0], 1), d.xrefs[0])
    )
    for idx, desc in enumerate(descriptors, start=1):
        desc.tab_index = idx

    return descriptors


def _apply_values_to_open_doc(
    doc: fitz.Document,
    field_values: dict[str, object],
    descriptors: list[FormFieldDescriptor] | None = None,
) -> int:
    """Apply field values onto an already-open PyMuPDF Document without saving to disk."""
    if not field_values:
        return 0

    if descriptors is None:
        descriptors = _collect_form_fields(doc)

    desc_by_xref: dict[int, FormFieldDescriptor] = {}
    for desc in descriptors:
        for xref in desc.xrefs:
            desc_by_xref[xref] = desc

    updated_keys: set[str] = set()
    radio_selected_handled: set[str] = set()

    for page in doc:
        for widget in page.widgets():
            desc = desc_by_xref.get(int(widget.xref))
            if desc is None or desc.is_read_only:
                continue

            if desc.key in field_values:
                new_val = field_values[desc.key]
            elif desc.field_name in field_values:
                new_val = field_values[desc.field_name]
            else:
                continue

            if desc.field_type == "text":
                widget.field_value = "" if new_val is None else str(new_val)
                widget.update()
                updated_keys.add(desc.key)
            elif desc.field_type == "checkbox":
                checked = bool(new_val) and str(new_val).strip().lower() not in ("", "false", "off", "0")
                on_state = widget.on_state()
                if on_state and str(on_state) not in ("Off", "None"):
                    widget.field_value = str(on_state) if checked else "Off"
                else:
                    widget.field_value = True if checked else False
                widget.update()
                updated_keys.add(desc.key)
            elif desc.field_type in ("combobox", "listbox"):
                widget.field_value = "" if new_val is None else str(new_val)
                widget.update()
                updated_keys.add(desc.key)
            elif desc.field_type == "radio":
                target_str = "" if new_val is None else str(new_val)
                matched_entry = None
                for entry in desc.option_entries:
                    if entry["xref"] == int(widget.xref):
                        matched_entry = entry
                        break
                if matched_entry and target_str and matched_entry["value"] == target_str:
                    raw_on = matched_entry.get("raw_on_state")
                    if raw_on and str(raw_on) not in ("Off", "None"):
                        widget.field_value = str(raw_on)
                    else:
                        widget.field_value = True
                    widget.update()
                    updated_keys.add(desc.key)
                    radio_selected_handled.add(desc.key)
                elif not target_str and desc.key not in radio_selected_handled:
                    widget.field_value = False
                    widget.update()
                    updated_keys.add(desc.key)

    return len(updated_keys)


def inspect_pdf_forms(source: str | Path) -> dict:
    """Inspect a PDF for interactive AcroForm fields and return structured metadata."""
    source_path = Path(source)
    if not source_path.exists():
        raise FileNotFoundError(f"Source file '{source}' not found.")

    with fitz.open(str(source_path)) as doc:
        if doc.is_encrypted and doc.needs_pass:
            raise ValueError(f"Document '{source_path.name}' is password protected. Decrypt it before filling forms.")

        fields = _collect_form_fields(doc)
        type_counts: dict[str, int] = {}
        fillable_count = 0
        filled_count = 0
        for f in fields:
            type_counts[f.field_type] = type_counts.get(f.field_type, 0) + 1
            if f.is_fillable:
                fillable_count += 1
                if f.field_type == "checkbox":
                    if bool(f.value):
                        filled_count += 1
                elif str(f.value or "").strip():
                    filled_count += 1

        return {
            "path": str(source_path),
            "is_form_pdf": bool(doc.is_form_pdf) or len(fields) > 0,
            "page_count": doc.page_count,
            "total_fields": len(fields),
            "fillable_count": fillable_count,
            "filled_count": filled_count,
            "type_counts": type_counts,
            "fields": fields,
        }


def render_form_page_preview(
    source: str | Path,
    page_index: int = 0,
    pending_values: dict[str, object] | None = None,
    active_field_key: str | None = None,
    max_width: int = 540,
    max_height: int = 620,
) -> dict:
    """Render a form PDF page with live pending values applied in-memory and overlay coordinates."""
    source_path = Path(source)
    if not source_path.exists():
        raise FileNotFoundError(f"Source file '{source}' not found.")

    with fitz.open(str(source_path)) as doc:
        if doc.is_encrypted and doc.needs_pass:
            raise ValueError(f"Document '{source_path.name}' is password protected. Decrypt it first.")
        if page_index < 0 or page_index >= doc.page_count:
            raise IndexError(f"Page index {page_index} out of bounds (document has {doc.page_count} pages)")

        descriptors = _collect_form_fields(doc)
        if pending_values:
            _apply_values_to_open_doc(doc, pending_values, descriptors=descriptors)

        page = doc[page_index]
        rect = page.rect
        scale = min(max_width / max(rect.width, 1.0), max_height / max(rect.height, 1.0))
        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)

        overlays: list[dict] = []
        for desc in descriptors:
            if desc.field_type == "radio":
                for entry in desc.option_entries:
                    if entry["page_index"] == page_index:
                        overlays.append(
                            {
                                "key": desc.key,
                                "field_type": desc.field_type,
                                "label": f"{desc.field_label}: {entry['value']}",
                                "option_value": entry["value"],
                                "tab_index": desc.tab_index,
                                "norm_rect": entry["norm_rect"],
                                "is_active": desc.key == active_field_key,
                                "is_read_only": desc.is_read_only,
                                "is_required": desc.is_required,
                            }
                        )
            elif desc.page_index == page_index:
                overlays.append(
                    {
                        "key": desc.key,
                        "field_type": desc.field_type,
                        "label": desc.field_label,
                        "option_value": None,
                        "tab_index": desc.tab_index,
                        "norm_rect": desc.norm_rect,
                        "is_active": desc.key == active_field_key,
                        "is_read_only": desc.is_read_only,
                        "is_required": desc.is_required,
                    }
                )

        return {
            "png_bytes": pix.tobytes("png"),
            "canvas_width": float(pix.width),
            "canvas_height": float(pix.height),
            "page_width": float(rect.width),
            "page_height": float(rect.height),
            "scale": float(scale),
            "page_count": doc.page_count,
            "overlays": overlays,
        }


def fill_and_save_pdf_form(
    source: str | Path,
    output_path: str | Path,
    field_values: dict[str, object],
    flatten: bool = False,
    progress_callback: Callable[[int, int, str], None] | None = None,
) -> dict:
    """Fill AcroForm fields and save either an editable form PDF or a flattened read-only PDF."""
    source_path = Path(source)
    if not source_path.exists():
        raise FileNotFoundError(f"Source file '{source}' not found.")

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    sha_before = _compute_file_sha256(source_path)

    with fitz.open(str(source_path)) as doc:
        if doc.is_encrypted and doc.needs_pass:
            raise ValueError(f"Document '{source_path.name}' is password protected. Decrypt it before saving.")

        if progress_callback:
            progress_callback(1, 3, "Inspecting AcroForm widgets...")

        descriptors = _collect_form_fields(doc)
        if not descriptors:
            raise ValueError("No interactive AcroForm fields were found in this document.")

        if progress_callback:
            progress_callback(2, 3, "Applying form field values...")

        fields_updated = _apply_values_to_open_doc(doc, field_values, descriptors=descriptors)

        if flatten:
            if progress_callback:
                progress_callback(3, 3, "Flattening form fields into static page streams...")
            doc.bake(annots=False, widgets=True)
        else:
            if progress_callback:
                progress_callback(3, 3, "Saving editable AcroForm PDF...")

        doc.save(str(out), garbage=3, deflate=True)

    # Verify saved result
    with fitz.open(str(out)) as verified:
        remaining_widgets = sum(len(list(p.widgets())) for p in verified)
        is_form_after = bool(verified.is_form_pdf) or remaining_widgets > 0

    sha_after = _compute_file_sha256(out)
    return {
        "output_path": str(out),
        "flattened": bool(flatten),
        "total_fields": len(descriptors),
        "fields_updated": fields_updated,
        "remaining_widgets": remaining_widgets,
        "is_form_pdf_after": is_form_after,
        "sha256_before": sha_before,
        "sha256_after": sha_after,
    }


# ---------------------------------------------------------------------------
# Phase 9: Document Diff & Visual Comparison
# ---------------------------------------------------------------------------


@dataclass
class DiffTextChange:
    """Structured textual difference between Version A and Version B."""

    change_id: int
    change_type: str  # "added" | "deleted" | "modified"
    page_a: int | None
    page_b: int | None
    text_a: str
    text_b: str
    norm_rects_a: list[tuple[float, float, float, float]] = field(default_factory=list)
    norm_rects_b: list[tuple[float, float, float, float]] = field(default_factory=list)
    snippet: str = ""


@dataclass
class PageDiffMetrics:
    """Per-page visual and textual comparison metrics."""

    page_index: int
    has_page_a: bool
    has_page_b: bool
    pixel_diff_ratio: float
    changed_pixels: int
    total_pixels: int
    visual_regions_count: int
    additions: int
    deletions: int
    modifications: int
    status: str  # "identical" | "changed" | "added_page" | "removed_page"


def _open_readable_pdf(source: str | Path) -> fitz.Document:
    """Open a PDF file and validate it exists and does not require a password."""
    src_path = Path(source)
    if not src_path.exists():
        raise FileNotFoundError(f"Source file '{source}' not found.")
    doc = fitz.open(str(src_path))
    if doc.is_encrypted and doc.needs_pass:
        doc.close()
        raise ValueError(f"Document '{src_path.name}' is password protected. Decrypt it before comparing.")
    return doc


def inspect_pdf_pair(file_a: str | Path, file_b: str | Path) -> dict:
    """Return structural metadata for two PDF revisions being compared."""
    path_a = Path(file_a)
    path_b = Path(file_b)
    with _open_readable_pdf(path_a) as doc_a, _open_readable_pdf(path_b) as doc_b:
        sha_a = _compute_file_sha256(path_a)
        sha_b = _compute_file_sha256(path_b)
        return {
            "path_a": str(path_a),
            "path_b": str(path_b),
            "name_a": path_a.name,
            "name_b": path_b.name,
            "page_count_a": doc_a.page_count,
            "page_count_b": doc_b.page_count,
            "max_pages": max(doc_a.page_count, doc_b.page_count),
            "size_a": path_a.stat().st_size,
            "size_b": path_b.stat().st_size,
            "sha256_a": sha_a,
            "sha256_b": sha_b,
            "identical_bytes": sha_a == sha_b,
        }


def _render_page_rgb_array(
    page: fitz.Page | None,
    dpi: int,
    max_width: int,
    max_height: int,
    fallback_size: tuple[int, int] = (420, 560),
) -> tuple[np.ndarray, float, float]:
    """Render a PDF page to an RGB numpy array bounded by max_width/max_height."""
    if page is None:
        w, h = fallback_size
        blank = np.full((h, w, 3), 245, dtype=np.uint8)
        return blank, float(w), float(h)

    rect = page.rect
    dpi_scale = dpi / 72.0
    fit_scale = min(max_width / max(rect.width, 1.0), max_height / max(rect.height, 1.0))
    scale = min(dpi_scale, fit_scale) if max_width > 0 and max_height > 0 else dpi_scale
    scale = max(scale, 0.15)
    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    if arr.shape[2] == 4:
        arr = arr[:, :, :3]
    elif arr.shape[2] == 1:
        arr = np.repeat(arr, 3, axis=2)
    return arr.copy(), float(rect.width), float(rect.height)


def _pad_to_common_canvas(arr_a: np.ndarray, arr_b: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Pad two RGB arrays onto a white canvas of matching (max_h, max_w)."""
    ha, wa = arr_a.shape[:2]
    hb, wb = arr_b.shape[:2]
    target_h = max(ha, hb)
    target_w = max(wa, wb)
    if ha == target_h and wa == target_w and hb == target_h and wb == target_w:
        return arr_a, arr_b

    out_a = np.full((target_h, target_w, 3), 255, dtype=np.uint8)
    out_b = np.full((target_h, target_w, 3), 255, dtype=np.uint8)
    out_a[:ha, :wa] = arr_a
    out_b[:hb, :wb] = arr_b
    return out_a, out_b


def _encode_rgb_png(arr: np.ndarray) -> bytes:
    """Encode an RGB uint8 numpy array directly to in-memory PNG bytes."""
    buf = io.BytesIO()
    Image.fromarray(arr, mode="RGB").save(buf, format="PNG")
    return buf.getvalue()


def _extract_visual_change_boxes(mask: np.ndarray) -> list[tuple[float, float, float, float]]:
    """Group changed pixels into normalized bounding boxes using morphological dilation."""
    if not np.any(mask):
        return []
    h, w = mask.shape
    u8 = mask.astype(np.uint8) * 255
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (9, 7))
    dilated = cv2.dilate(u8, kernel, iterations=2)
    contours, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    boxes: list[tuple[float, float, float, float]] = []
    for cnt in contours:
        x, y, bw, bh = cv2.boundingRect(cnt)
        if bw * bh < 16:
            continue
        boxes.append((x / w, y / h, bw / w, bh / h))
    boxes.sort(key=lambda b: (round(b[1], 3), round(b[0], 3)))
    return boxes


def _tint_and_box_image(
    base_rgb: np.ndarray,
    mask: np.ndarray,
    tint_rgb: tuple[int, int, int],
    bboxes: list[tuple[float, float, float, float]],
    alpha: float = 0.38,
) -> np.ndarray:
    """Apply translucent color tint on changed pixels and crisp bounding boxes."""
    out = base_rgb.astype(np.float32).copy()
    if np.any(mask):
        tint = np.array(tint_rgb, dtype=np.float32)
        out[mask] = out[mask] * (1.0 - alpha) + tint * alpha

    pil_img = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), mode="RGB")
    if bboxes:
        draw = ImageDraw.Draw(pil_img)
        h, w = base_rgb.shape[:2]
        for nx, ny, nw, nh in bboxes:
            x0 = max(0, int(round(nx * w)))
            y0 = max(0, int(round(ny * h)))
            x1 = min(w - 1, int(round((nx + nw) * w)))
            y1 = min(h - 1, int(round((ny + nh) * h)))
            draw.rectangle([x0, y0, x1, y1], outline=tint_rgb, width=2)
    return np.asarray(pil_img, dtype=np.uint8)


def _compute_visual_diff_from_arrays(
    arr_a: np.ndarray,
    arr_b: np.ndarray,
    has_a: bool,
    has_b: bool,
    sensitivity: int = 18,
) -> dict:
    """Compute pixel delta masks, bounding regions, and heatmap overlays for two arrays."""
    arr_a, arr_b = _pad_to_common_canvas(arr_a, arr_b)
    h, w = arr_a.shape[:2]
    total_pixels = max(1, h * w)

    if not has_a and has_b:
        lum_b = arr_b.mean(axis=2)
        added_mask = lum_b < 248
        removed_mask = np.zeros((h, w), dtype=bool)
        altered_mask = np.zeros((h, w), dtype=bool)
        diff_mask = added_mask
    elif has_a and not has_b:
        lum_a = arr_a.mean(axis=2)
        removed_mask = lum_a < 248
        added_mask = np.zeros((h, w), dtype=bool)
        altered_mask = np.zeros((h, w), dtype=bool)
        diff_mask = removed_mask
    else:
        delta = np.abs(arr_a.astype(np.int16) - arr_b.astype(np.int16)).max(axis=2)
        diff_mask = delta > max(1, int(sensitivity))
        lum_a = arr_a.mean(axis=2)
        lum_b = arr_b.mean(axis=2)
        removed_mask = diff_mask & ((lum_a + 8.0) < lum_b)
        added_mask = diff_mask & ((lum_b + 8.0) < lum_a)
        altered_mask = diff_mask & ~removed_mask & ~added_mask

    changed_pixels = int(np.count_nonzero(diff_mask))
    pixel_diff_ratio = float(changed_pixels) / float(total_pixels)
    visual_bboxes = _extract_visual_change_boxes(diff_mask)

    rose = (239, 68, 68)
    emerald = (16, 185, 129)
    amber = (245, 158, 11)

    mask_a = removed_mask | altered_mask
    mask_b = added_mask | altered_mask
    boxes_a = _extract_visual_change_boxes(mask_a) if np.any(mask_a) else []
    boxes_b = _extract_visual_change_boxes(mask_b) if np.any(mask_b) else []

    annotated_a = _tint_and_box_image(arr_a, mask_a, rose, boxes_a, alpha=0.38)
    annotated_b = _tint_and_box_image(arr_b, mask_b, emerald, boxes_b, alpha=0.38)

    # Unified visual heatmap: dimmed average canvas + vivid semantic delta colors
    gray_a = arr_a.mean(axis=2, keepdims=True)
    gray_b = arr_b.mean(axis=2, keepdims=True)
    base_bg = np.repeat((gray_a * 0.5 + gray_b * 0.5), 3, axis=2)
    # Soften background contrast on changed areas so delta colors pop cleanly
    heatmap = (base_bg * 0.72 + 255.0 * 0.28).astype(np.float32)
    if np.any(altered_mask):
        heatmap[altered_mask] = heatmap[altered_mask] * 0.35 + np.array(amber, dtype=np.float32) * 0.65
    if np.any(removed_mask):
        heatmap[removed_mask] = heatmap[removed_mask] * 0.28 + np.array(rose, dtype=np.float32) * 0.72
    if np.any(added_mask):
        heatmap[added_mask] = heatmap[added_mask] * 0.28 + np.array(emerald, dtype=np.float32) * 0.72

    heatmap_u8 = np.clip(heatmap, 0, 255).astype(np.uint8)
    if visual_bboxes:
        pil_hm = Image.fromarray(heatmap_u8, mode="RGB")
        draw = ImageDraw.Draw(pil_hm)
        for nx, ny, nw, nh in visual_bboxes:
            x0 = max(0, int(round(nx * w)))
            y0 = max(0, int(round(ny * h)))
            x1 = min(w - 1, int(round((nx + nw) * w)))
            y1 = min(h - 1, int(round((ny + nh) * h)))
            draw.rectangle([x0, y0, x1, y1], outline=(59, 130, 246), width=1)
        heatmap_u8 = np.asarray(pil_hm, dtype=np.uint8)

    return {
        "png_a_raw_bytes": _encode_rgb_png(arr_a),
        "png_b_raw_bytes": _encode_rgb_png(arr_b),
        "png_a_bytes": _encode_rgb_png(annotated_a),
        "png_b_bytes": _encode_rgb_png(annotated_b),
        "png_overlay_bytes": _encode_rgb_png(heatmap_u8),
        "canvas_width": float(w),
        "canvas_height": float(h),
        "changed_pixels": changed_pixels,
        "total_pixels": total_pixels,
        "pixel_diff_ratio": pixel_diff_ratio,
        "visual_regions_count": len(visual_bboxes),
        "visual_bboxes": visual_bboxes,
    }


def compute_page_visual_diff(
    file_a: str | Path,
    file_b: str | Path,
    page_index: int = 0,
    dpi: int = 110,
    sensitivity: int = 18,
    max_width: int = 460,
    max_height: int = 620,
) -> dict:
    """Render page `page_index` from both PDFs and compute visual pixel diff heatmaps."""
    if page_index < 0:
        raise IndexError("Page index must be >= 0.")

    with _open_readable_pdf(file_a) as doc_a, _open_readable_pdf(file_b) as doc_b:
        max_pages = max(doc_a.page_count, doc_b.page_count)
        if page_index >= max_pages:
            raise IndexError(f"Page index {page_index} out of bounds (max pages: {max_pages}).")

        page_a = doc_a[page_index] if page_index < doc_a.page_count else None
        page_b = doc_b[page_index] if page_index < doc_b.page_count else None

        # Use whichever page is present as fallback size for missing-page placeholder
        fallback_w, fallback_h = 420, 560
        if page_a is not None:
            arr_a, _, _ = _render_page_rgb_array(page_a, dpi, max_width, max_height)
            fallback_w, fallback_h = arr_a.shape[1], arr_a.shape[0]
            if page_b is not None:
                arr_b, _, _ = _render_page_rgb_array(page_b, dpi, max_width, max_height)
            else:
                arr_b, _, _ = _render_page_rgb_array(None, dpi, max_width, max_height, (fallback_w, fallback_h))
        else:
            arr_b, _, _ = _render_page_rgb_array(page_b, dpi, max_width, max_height)
            fallback_w, fallback_h = arr_b.shape[1], arr_b.shape[0]
            arr_a, _, _ = _render_page_rgb_array(None, dpi, max_width, max_height, (fallback_w, fallback_h))

        result = _compute_visual_diff_from_arrays(
            arr_a,
            arr_b,
            has_a=page_a is not None,
            has_b=page_b is not None,
            sensitivity=sensitivity,
        )
        result["page_index"] = page_index
        result["has_page_a"] = page_a is not None
        result["has_page_b"] = page_b is not None
        result["page_count_a"] = doc_a.page_count
        result["page_count_b"] = doc_b.page_count
        result["max_pages"] = max_pages
        return result


def _extract_ordered_words(page: fitz.Page | None) -> list[tuple[float, float, float, float, str, int, int, int]]:
    """Extract sorted word tuples (x0, y0, x1, y1, word, block_no, line_no, word_no)."""
    if page is None:
        return []
    raw = page.get_text("words", sort=True)
    return [
        (float(w[0]), float(w[1]), float(w[2]), float(w[3]), str(w[4]), int(w[5]), int(w[6]), int(w[7]))
        for w in raw
        if str(w[4]).strip()
    ]


def _merge_word_rects_by_line(
    word_slice: list[tuple[float, float, float, float, str, int, int, int]],
    page_width: float,
    page_height: float,
) -> list[tuple[float, float, float, float]]:
    """Merge contiguous word bounding boxes on the same line into normalized rects."""
    if not word_slice:
        return []
    pw = max(float(page_width), 1.0)
    ph = max(float(page_height), 1.0)

    merged_pdf_rects: list[list[float]] = []
    prev_line_key: tuple[int, int] | None = None
    for x0, y0, x1, y1, _, block_no, line_no, _ in word_slice:
        line_key = (block_no, line_no)
        if merged_pdf_rects and line_key == prev_line_key:
            cur = merged_pdf_rects[-1]
            cur[0] = min(cur[0], x0)
            cur[1] = min(cur[1], y0)
            cur[2] = max(cur[2], x1)
            cur[3] = max(cur[3], y1)
        else:
            merged_pdf_rects.append([x0, y0, x1, y1])
            prev_line_key = line_key

    norm_rects: list[tuple[float, float, float, float]] = []
    for x0, y0, x1, y1 in merged_pdf_rects:
        nx = max(0.0, min(1.0, x0 / pw))
        ny = max(0.0, min(1.0, y0 / ph))
        nw = max(0.008, min(1.0 - nx, (x1 - x0) / pw))
        nh = max(0.008, min(1.0 - ny, (y1 - y0) / ph))
        norm_rects.append((nx, ny, nw, nh))
    return norm_rects


def _truncate_snippet(text: str, limit: int = 80) -> str:
    clean = " ".join(text.split())
    if len(clean) <= limit:
        return clean
    return clean[: limit - 1].rstrip() + "…"


def _diff_page_words(
    page_a: fitz.Page | None,
    page_b: fitz.Page | None,
    page_index: int,
    change_id_start: int = 1,
) -> dict:
    """Compute token-level difflib SequenceMatcher changes and bounding rects for one page."""
    words_a = _extract_ordered_words(page_a)
    words_b = _extract_ordered_words(page_b)
    tokens_a = [w[4] for w in words_a]
    tokens_b = [w[4] for w in words_b]

    pw_a = float(page_a.rect.width) if page_a is not None else 595.0
    ph_a = float(page_a.rect.height) if page_a is not None else 842.0
    pw_b = float(page_b.rect.width) if page_b is not None else 595.0
    ph_b = float(page_b.rect.height) if page_b is not None else 842.0

    matcher = difflib.SequenceMatcher(None, tokens_a, tokens_b, autojunk=False)
    changes: list[DiffTextChange] = []
    highlights_a: list[dict] = []
    highlights_b: list[dict] = []
    additions = 0
    deletions = 0
    modifications = 0
    next_id = change_id_start

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue

        slice_a = words_a[i1:i2]
        slice_b = words_b[j1:j2]
        text_a = " ".join(w[4] for w in slice_a)
        text_b = " ".join(w[4] for w in slice_b)
        rects_a = _merge_word_rects_by_line(slice_a, pw_a, ph_a)
        rects_b = _merge_word_rects_by_line(slice_b, pw_b, ph_b)

        if tag == "insert":
            ctype = "added"
            additions += 1
            snippet = f"+ {_truncate_snippet(text_b)}"
        elif tag == "delete":
            ctype = "deleted"
            deletions += 1
            snippet = f"- {_truncate_snippet(text_a)}"
        else:
            ctype = "modified"
            modifications += 1
            snippet = f"{_truncate_snippet(text_a, 36)} -> {_truncate_snippet(text_b, 36)}"

        change = DiffTextChange(
            change_id=next_id,
            change_type=ctype,
            page_a=page_index if page_a is not None else None,
            page_b=page_index if page_b is not None else None,
            text_a=text_a,
            text_b=text_b,
            norm_rects_a=rects_a,
            norm_rects_b=rects_b,
            snippet=snippet,
        )
        changes.append(change)

        for r in rects_a:
            highlights_a.append(
                {
                    "change_id": next_id,
                    "change_type": ctype,
                    "norm_rect": r,
                    "snippet": snippet,
                }
            )
        for r in rects_b:
            highlights_b.append(
                {
                    "change_id": next_id,
                    "change_type": ctype,
                    "norm_rect": r,
                    "snippet": snippet,
                }
            )
        next_id += 1

    return {
        "page_index": page_index,
        "changes": changes,
        "additions": additions,
        "deletions": deletions,
        "modifications": modifications,
        "highlights_a": highlights_a,
        "highlights_b": highlights_b,
        "word_count_a": len(tokens_a),
        "word_count_b": len(tokens_b),
        "next_change_id": next_id,
    }


def compute_page_text_diff(
    file_a: str | Path,
    file_b: str | Path,
    page_index: int = 0,
) -> dict:
    """Compute textual differences and highlighted bounding rects for a specific page."""
    if page_index < 0:
        raise IndexError("Page index must be >= 0.")

    with _open_readable_pdf(file_a) as doc_a, _open_readable_pdf(file_b) as doc_b:
        max_pages = max(doc_a.page_count, doc_b.page_count)
        if page_index >= max_pages:
            raise IndexError(f"Page index {page_index} out of bounds (max pages: {max_pages}).")

        page_a = doc_a[page_index] if page_index < doc_a.page_count else None
        page_b = doc_b[page_index] if page_index < doc_b.page_count else None
        res = _diff_page_words(page_a, page_b, page_index=page_index)
        res["has_page_a"] = page_a is not None
        res["has_page_b"] = page_b is not None
        res["max_pages"] = max_pages
        return res


def format_diff_summary_label(additions: int, deletions: int, modifications: int = 0) -> str:
    """Format human-readable change ledger summary like '12 additions, 3 deletions'."""
    parts: list[str] = []
    if additions or deletions or modifications:
        parts.append(f"{additions} addition{'s' if additions != 1 else ''}")
        parts.append(f"{deletions} deletion{'s' if deletions != 1 else ''}")
        if modifications > 0:
            parts.append(f"{modifications} modification{'s' if modifications != 1 else ''}")
        return ", ".join(parts)
    return "0 additions, 0 deletions"


def compare_pdf_documents(
    file_a: str | Path,
    file_b: str | Path,
    dpi: int = 96,
    sensitivity: int = 18,
    progress_callback: Callable[[int, int, str], None] | None = None,
) -> dict:
    """Run full document visual + textual comparison across every page of two PDFs."""
    meta = inspect_pdf_pair(file_a, file_b)
    max_pages = meta["max_pages"]

    all_changes: list[DiffTextChange] = []
    page_metrics: list[PageDiffMetrics] = []
    total_additions = 0
    total_deletions = 0
    total_modifications = 0
    next_id = 1
    diff_ratios: list[float] = []

    with _open_readable_pdf(file_a) as doc_a, _open_readable_pdf(file_b) as doc_b:
        for idx in range(max_pages):
            if progress_callback:
                progress_callback(idx + 1, max(max_pages, 1), f"Comparing page {idx + 1} of {max_pages}...")

            page_a = doc_a[idx] if idx < doc_a.page_count else None
            page_b = doc_b[idx] if idx < doc_b.page_count else None

            text_res = _diff_page_words(page_a, page_b, page_index=idx, change_id_start=next_id)
            next_id = text_res["next_change_id"]
            all_changes.extend(text_res["changes"])
            total_additions += text_res["additions"]
            total_deletions += text_res["deletions"]
            total_modifications += text_res["modifications"]

            if page_a is not None:
                arr_a, _, _ = _render_page_rgb_array(page_a, dpi, max_width=680, max_height=900)
                fb_size = (arr_a.shape[1], arr_a.shape[0])
                if page_b is not None:
                    arr_b, _, _ = _render_page_rgb_array(page_b, dpi, max_width=680, max_height=900)
                else:
                    arr_b, _, _ = _render_page_rgb_array(None, dpi, max_width=680, max_height=900, fallback_size=fb_size)
            else:
                arr_b, _, _ = _render_page_rgb_array(page_b, dpi, max_width=680, max_height=900)
                fb_size = (arr_b.shape[1], arr_b.shape[0])
                arr_a, _, _ = _render_page_rgb_array(None, dpi, max_width=680, max_height=900, fallback_size=fb_size)

            vis_res = _compute_visual_diff_from_arrays(
                arr_a,
                arr_b,
                has_a=page_a is not None,
                has_b=page_b is not None,
                sensitivity=sensitivity,
            )
            diff_ratios.append(vis_res["pixel_diff_ratio"])

            if page_a is None and page_b is not None:
                status = "added_page"
            elif page_a is not None and page_b is None:
                status = "removed_page"
            elif (
                vis_res["changed_pixels"] > 0
                or text_res["additions"] > 0
                or text_res["deletions"] > 0
                or text_res["modifications"] > 0
            ):
                status = "changed"
            else:
                status = "identical"

            page_metrics.append(
                PageDiffMetrics(
                    page_index=idx,
                    has_page_a=page_a is not None,
                    has_page_b=page_b is not None,
                    pixel_diff_ratio=vis_res["pixel_diff_ratio"],
                    changed_pixels=vis_res["changed_pixels"],
                    total_pixels=vis_res["total_pixels"],
                    visual_regions_count=vis_res["visual_regions_count"],
                    additions=text_res["additions"],
                    deletions=text_res["deletions"],
                    modifications=text_res["modifications"],
                    status=status,
                )
            )

    pages_changed = sum(1 for pm in page_metrics if pm.status != "identical")
    pages_identical = len(page_metrics) - pages_changed
    avg_ratio = sum(diff_ratios) / max(len(diff_ratios), 1)
    summary_label = format_diff_summary_label(total_additions, total_deletions, total_modifications)

    return {
        "meta": meta,
        "total_additions": total_additions,
        "total_deletions": total_deletions,
        "total_modifications": total_modifications,
        "total_changes": len(all_changes),
        "pages_changed": pages_changed,
        "pages_identical": pages_identical,
        "avg_pixel_diff_ratio": avg_ratio,
        "summary_label": summary_label,
        "page_metrics": page_metrics,
        "changes": all_changes,
    }


def export_diff_report_pdf(
    file_a: str | Path,
    file_b: str | Path,
    output_path: str | Path,
    comparison: dict | None = None,
    dpi: int = 110,
    sensitivity: int = 18,
    progress_callback: Callable[[int, int, str], None] | None = None,
) -> dict:
    """Export a comprehensive multi-page PDF Difference Report with ledger and visual diffs."""
    if comparison is None:
        comparison = compare_pdf_documents(
            file_a,
            file_b,
            dpi=dpi,
            sensitivity=sensitivity,
            progress_callback=progress_callback,
        )

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    meta = comparison["meta"]
    page_metrics: list[PageDiffMetrics] = comparison["page_metrics"]
    changes: list[DiffTextChange] = comparison["changes"]

    with fitz.open() as report:
        # --- Page 1: Executive Summary & Per-Page Breakdown ---
        page = report.new_page(width=595, height=842)
        y = 44.0

        # Header block
        page.draw_rect(fitz.Rect(36, 32, 559, 98), color=(0.23, 0.51, 0.96), fill=(0.07, 0.10, 0.16), width=1.2)
        page.insert_text((48, 56), "PDF-Ops Document Comparison Report", fontsize=16, color=(0.97, 0.98, 0.99))
        page.insert_text(
            (48, 76),
            f"Generated {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  |  Summary: {comparison['summary_label']}",
            fontsize=9.5,
            color=(0.58, 0.64, 0.72),
        )
        y = 118.0

        # File A vs File B metadata box
        page.draw_rect(fitz.Rect(36, y, 559, y + 66), color=(0.78, 0.82, 0.88), fill=(0.97, 0.98, 0.99), width=0.8)
        page.insert_text(
            (48, y + 18),
            f"Version A (Baseline): {meta['name_a']}  ({meta['page_count_a']} pages, SHA256: {meta['sha256_a'][:12]})",
            fontsize=9.5,
            color=(0.06, 0.09, 0.16),
        )
        page.insert_text(
            (48, y + 36),
            f"Version B (Revised):  {meta['name_b']}  ({meta['page_count_b']} pages, SHA256: {meta['sha256_b'][:12]})",
            fontsize=9.5,
            color=(0.06, 0.09, 0.16),
        )
        page.insert_text(
            (48, y + 54),
            f"Pages Changed: {comparison['pages_changed']} / {meta['max_pages']}   |   "
            f"Avg Visual Delta: {comparison['avg_pixel_diff_ratio'] * 100:.2f}%   |   "
            f"Text Changes: {comparison['total_changes']}",
            fontsize=9.5,
            color=(0.23, 0.51, 0.96),
        )
        y += 84.0

        # Per-page breakdown table
        page.insert_text((36, y), "Page-by-Page Overview", fontsize=12, color=(0.06, 0.09, 0.16))
        y += 14.0
        page.draw_rect(fitz.Rect(36, y, 559, y + 20), fill=(0.91, 0.93, 0.96), color=(0.8, 0.84, 0.88), width=0.5)
        page.insert_text((44, y + 14), "Page", fontsize=8.5, color=(0.2, 0.25, 0.35))
        page.insert_text((95, y + 14), "Status", fontsize=8.5, color=(0.2, 0.25, 0.35))
        page.insert_text((195, y + 14), "Additions", fontsize=8.5, color=(0.06, 0.55, 0.35))
        page.insert_text((275, y + 14), "Deletions", fontsize=8.5, color=(0.80, 0.18, 0.18))
        page.insert_text((355, y + 14), "Modified", fontsize=8.5, color=(0.75, 0.45, 0.04))
        page.insert_text((435, y + 14), "Visual Delta", fontsize=8.5, color=(0.2, 0.25, 0.35))
        y += 22.0

        for pm in page_metrics:
            if y > 775:
                page = report.new_page(width=595, height=842)
                y = 44.0
            page.draw_line(fitz.Point(36, y + 16), fitz.Point(559, y + 16), color=(0.90, 0.92, 0.95), width=0.5)
            page.insert_text((44, y + 12), f"P.{pm.page_index + 1}", fontsize=8.5, color=(0.1, 0.12, 0.18))
            page.insert_text((95, y + 12), pm.status.replace("_", " ").title(), fontsize=8.5, color=(0.1, 0.12, 0.18))
            page.insert_text((195, y + 12), str(pm.additions), fontsize=8.5, color=(0.06, 0.55, 0.35))
            page.insert_text((275, y + 12), str(pm.deletions), fontsize=8.5, color=(0.80, 0.18, 0.18))
            page.insert_text((355, y + 12), str(pm.modifications), fontsize=8.5, color=(0.75, 0.45, 0.04))
            page.insert_text((435, y + 12), f"{pm.pixel_diff_ratio * 100:.2f}% ({pm.visual_regions_count} regions)", fontsize=8.5, color=(0.2, 0.25, 0.35))
            y += 18.0

        # --- Textual Change Ledger ---
        y += 18.0
        if y > 740:
            page = report.new_page(width=595, height=842)
            y = 44.0

        page.insert_text((36, y), f"Textual Change Ledger ({len(changes)} entries)", fontsize=12, color=(0.06, 0.09, 0.16))
        y += 16.0

        if not changes:
            page.insert_text((36, y + 10), "No textual differences were detected between Version A and Version B.", fontsize=9.5, color=(0.35, 0.4, 0.48))
        else:
            for ch in changes:
                if y > 770:
                    page = report.new_page(width=595, height=842)
                    y = 44.0
                    page.insert_text((36, y), "Textual Change Ledger (continued)", fontsize=11, color=(0.2, 0.25, 0.35))
                    y += 18.0

                badge_col = (
                    (0.06, 0.58, 0.35)
                    if ch.change_type == "added"
                    else ((0.82, 0.20, 0.20) if ch.change_type == "deleted" else (0.80, 0.48, 0.04))
                )
                pg_num = (ch.page_b if ch.page_b is not None else (ch.page_a or 0)) + 1
                page.draw_rect(fitz.Rect(36, y, 559, y + 22), color=(0.88, 0.90, 0.94), fill=(0.99, 0.99, 1.0), width=0.5)
                page.insert_text((42, y + 14), f"#{ch.change_id}", fontsize=8.5, color=(0.3, 0.35, 0.45))
                page.insert_text((74, y + 14), ch.change_type.upper(), fontsize=8, color=badge_col)
                page.insert_text((135, y + 14), f"P.{pg_num}", fontsize=8.5, color=(0.3, 0.35, 0.45))
                page.insert_text((172, y + 14), _truncate_snippet(ch.snippet, 72), fontsize=8.5, color=(0.08, 0.10, 0.15))
                y += 25.0

        # --- Visual Diff Pages (render changed pages, or page 1 if identical) ---
        pages_to_render = [pm.page_index for pm in page_metrics if pm.status != "identical"]
        if not pages_to_render and meta["max_pages"] > 0:
            pages_to_render = [0]

        total_render = len(pages_to_render)
        for render_idx, p_idx in enumerate(pages_to_render, start=1):
            if progress_callback:
                progress_callback(render_idx, max(total_render, 1), f"Rendering visual diff page {p_idx + 1}...")

            vis = compute_page_visual_diff(
                file_a,
                file_b,
                page_index=p_idx,
                dpi=dpi,
                sensitivity=sensitivity,
                max_width=520,
                max_height=680,
            )
            pm = page_metrics[p_idx]
            vpage = report.new_page(width=595, height=842)
            vpage.insert_text(
                (36, 40),
                f"Visual Comparison — Page {p_idx + 1}  ({pm.status.replace('_', ' ').title()}, "
                f"Delta: {pm.pixel_diff_ratio * 100:.2f}%, {pm.visual_regions_count} region(s))",
                fontsize=11.5,
                color=(0.06, 0.09, 0.16),
            )
            vpage.insert_text((36, 62), "Version A (Removed/Altered in Rose)", fontsize=8.5, color=(0.82, 0.20, 0.20))
            vpage.insert_text((308, 62), "Version B (Added/Altered in Emerald)", fontsize=8.5, color=(0.06, 0.58, 0.35))

            rect_a = fitz.Rect(36, 70, 286, 400)
            rect_b = fitz.Rect(308, 70, 558, 400)
            vpage.draw_rect(rect_a, color=(0.82, 0.85, 0.90), width=0.7)
            vpage.draw_rect(rect_b, color=(0.82, 0.85, 0.90), width=0.7)
            vpage.insert_image(rect_a, stream=vis["png_a_bytes"], keep_proportion=True)
            vpage.insert_image(rect_b, stream=vis["png_b_bytes"], keep_proportion=True)

            vpage.insert_text((36, 422), "Unified Visual Diff Heatmap Overlay", fontsize=9.5, color=(0.23, 0.51, 0.96))
            rect_hm = fitz.Rect(110, 432, 485, 800)
            vpage.draw_rect(rect_hm, color=(0.82, 0.85, 0.90), width=0.7)
            vpage.insert_image(rect_hm, stream=vis["png_overlay_bytes"], keep_proportion=True)

        report_pages = report.page_count
        report.save(str(out), garbage=3, deflate=True)

    return {
        "output_path": str(out),
        "report_pages": report_pages,
        "total_additions": comparison["total_additions"],
        "total_deletions": comparison["total_deletions"],
        "total_modifications": comparison["total_modifications"],
        "pages_changed": comparison["pages_changed"],
        "summary_label": comparison["summary_label"],
    }


# ---------------------------------------------------------------------------
# Phase 10: Batch Automation & Multi-File Pipeline
# ---------------------------------------------------------------------------


@dataclass
class PipelineStep:
    """Single configurable operation inside a batch automation recipe."""

    step_id: str
    label: str
    params: dict[str, object] = field(default_factory=dict)
    enabled: bool = True
    uid: str = field(default_factory=lambda: uuid.uuid4().hex[:8])


@dataclass
class BatchQueueItem:
    """Descriptor and execution outcome for a single queued batch document."""

    source_path: str
    filename: str
    file_size: int
    page_count: int | None = None
    is_encrypted: bool = False
    status: str = "pending"  # pending | processing | done | failed | skipped
    output_path: str | None = None
    output_size: int | None = None
    duration_ms: float = 0.0
    error: str | None = None
    step_logs: list[str] = field(default_factory=list)


BATCH_STEP_CATALOG: dict[str, dict[str, object]] = {
    "decrypt": {
        "label": "Decrypt PDF",
        "description": "Unlock password-protected PDFs before downstream steps",
        "default_params": {"password": ""},
    },
    "compress": {
        "label": "Compress & Optimize",
        "description": "Clean streams, subset fonts, and optionally downsample images",
        "default_params": {"level": "medium"},
    },
    "rotate": {
        "label": "Rotate Pages",
        "description": "Rotate all pages clockwise by 90°, 180°, or 270°",
        "default_params": {"angle": 90},
    },
    "crop": {
        "label": "Crop Margins",
        "description": "Trim uniform page margins (percentage of page dimensions)",
        "default_params": {"left": 0.05, "top": 0.05, "right": 0.05, "bottom": 0.05},
    },
    "watermark": {
        "label": "Add Watermark",
        "description": "Overlay diagonal or horizontal watermark across every page",
        "default_params": {
            "text": "CONFIDENTIAL",
            "opacity": 0.25,
            "angle": 45,
            "font_size": 48,
            "color_hex": "#DC2626",
            "overlay": True,
        },
    },
    "stamp": {
        "label": "Apply Rubber Stamp",
        "description": "Stamp APPROVED / CONFIDENTIAL / FINAL / PAID / DRAFT badge",
        "default_params": {
            "preset": "APPROVED",
            "color_hex": "#047857",
            "operator": "",
            "include_date": True,
            "page_scope": "first",
            "position": "top-right",
        },
    },
    "auto_redact": {
        "label": "Auto-Redact PII",
        "description": "Permanently scrub Emails, Phones, SSNs, and Credit Cards",
        "default_params": {
            "patterns": ["email", "phone", "ssn", "credit_card"],
            "custom_regex": "",
            "redact_images": True,
        },
    },
    "flatten_forms": {
        "label": "Flatten AcroForms",
        "description": "Bake interactive form fields into immutable static graphics",
        "default_params": {},
    },
    "ocr": {
        "label": "Offline OCR Layer",
        "description": "Embed local Tesseract searchable text layer on scanned pages",
        "default_params": {"language": "eng", "dpi": 150, "deskew": False, "binarize": False},
    },
    "sanitize_metadata": {
        "label": "Sanitize Metadata",
        "description": "Purge author info, timestamps, XMP XML, thumbnails & color profiles",
        "default_params": {
            "wipe_info": True,
            "wipe_xmp": True,
            "wipe_thumbnails": True,
            "wipe_color_profiles": True,
            "wipe_embedded_files": True,
        },
    },
    "encrypt": {
        "label": "Encrypt (AES-256)",
        "description": "Lock output PDF with AES-256 password & permission flags",
        "default_params": {
            "user_password": "",
            "owner_password": "",
            "allow_printing": True,
            "allow_copying": False,
            "allow_editing": False,
            "allow_annotations": True,
            "allow_forms": True,
        },
    },
}


BATCH_RECIPE_PRESETS: dict[str, list[dict[str, object]]] = {
    "Prepare for Email": [
        {"step_id": "compress", "params": {"level": "medium"}},
        {"step_id": "sanitize_metadata", "params": {"wipe_info": True, "wipe_xmp": True, "wipe_thumbnails": True, "wipe_color_profiles": True, "wipe_embedded_files": True}},
    ],
    "Archive Prep": [
        {"step_id": "flatten_forms", "params": {}},
        {"step_id": "compress", "params": {"level": "high"}},
        {"step_id": "sanitize_metadata", "params": {"wipe_info": True, "wipe_xmp": True, "wipe_thumbnails": True, "wipe_color_profiles": True, "wipe_embedded_files": True}},
    ],
    "Secure Distribution": [
        {"step_id": "compress", "params": {"level": "medium"}},
        {"step_id": "watermark", "params": {"text": "CONFIDENTIAL", "opacity": 0.25, "angle": 45, "font_size": 48, "color_hex": "#DC2626", "overlay": True}},
        {"step_id": "sanitize_metadata", "params": {"wipe_info": True, "wipe_xmp": True, "wipe_thumbnails": True, "wipe_color_profiles": True, "wipe_embedded_files": True}},
        {"step_id": "encrypt", "params": {"user_password": "", "owner_password": "", "allow_printing": True, "allow_copying": False, "allow_editing": False, "allow_annotations": False, "allow_forms": False}},
    ],
    "Privacy Cleanroom": [
        {"step_id": "auto_redact", "params": {"patterns": ["email", "phone", "ssn", "credit_card"], "custom_regex": "", "redact_images": True}},
        {"step_id": "sanitize_metadata", "params": {"wipe_info": True, "wipe_xmp": True, "wipe_thumbnails": True, "wipe_color_profiles": True, "wipe_embedded_files": True}},
        {"step_id": "compress", "params": {"level": "medium"}},
    ],
    "Approved Stamp & Lock": [
        {"step_id": "stamp", "params": {"preset": "APPROVED", "color_hex": "#047857", "operator": "", "include_date": True, "page_scope": "first", "position": "top-right"}},
        {"step_id": "flatten_forms", "params": {}},
        {"step_id": "compress", "params": {"level": "medium"}},
    ],
    "Custom Recipe": [],
}


def make_pipeline_step(step_id: str, params: dict[str, object] | None = None, enabled: bool = True) -> PipelineStep:
    """Create a PipelineStep populated with catalog defaults for step_id."""
    if step_id not in BATCH_STEP_CATALOG:
        raise ValueError(f"Unknown pipeline step '{step_id}'")
    meta = BATCH_STEP_CATALOG[step_id]
    merged_params = dict(meta["default_params"])  # type: ignore[arg-type]
    if params:
        for key, value in params.items():
            merged_params[key] = list(value) if isinstance(value, list) else value
    return PipelineStep(
        step_id=step_id,
        label=str(meta["label"]),
        params=merged_params,
        enabled=enabled,
    )


def build_preset_steps(preset_name: str) -> list[PipelineStep]:
    """Return a fresh list of PipelineStep objects for a named recipe preset."""
    blueprint = BATCH_RECIPE_PRESETS.get(preset_name)
    if blueprint is None:
        raise ValueError(f"Unknown batch preset '{preset_name}'")
    return [
        make_pipeline_step(str(entry["step_id"]), dict(entry.get("params", {})))  # type: ignore[arg-type]
        for entry in blueprint
    ]


def _coerce_pipeline_step(step: PipelineStep | dict) -> PipelineStep:
    if isinstance(step, PipelineStep):
        return step
    if isinstance(step, dict):
        step_id = str(step["step_id"])
        meta = BATCH_STEP_CATALOG.get(step_id, {"label": step_id, "default_params": {}})
        merged = dict(meta["default_params"])  # type: ignore[arg-type]
        merged.update(step.get("params") or {})
        return PipelineStep(
            step_id=step_id,
            label=str(step.get("label") or meta["label"]),
            params=merged,
            enabled=bool(step.get("enabled", True)),
            uid=str(step.get("uid") or uuid.uuid4().hex[:8]),
        )
    raise TypeError(f"Unsupported pipeline step specification: {type(step)!r}")


def validate_pipeline_steps(steps: list[PipelineStep | dict]) -> list[PipelineStep]:
    """Validate and normalize pipeline steps before executing a batch."""
    coerced = [_coerce_pipeline_step(s) for s in steps]
    enabled_steps = [s for s in coerced if s.enabled]
    if not enabled_steps:
        raise ValueError("Recipe must include at least one enabled pipeline step.")

    for idx, step in enumerate(enabled_steps):
        if step.step_id not in BATCH_STEP_CATALOG:
            raise ValueError(f"Unsupported pipeline step '{step.step_id}'.")
        if step.step_id == "watermark" and not str(step.params.get("text", "")).strip():
            raise ValueError("Watermark step requires non-empty watermark text.")
        if step.step_id == "encrypt":
            user_pw = str(step.params.get("user_password", "") or "")
            owner_pw = str(step.params.get("owner_password", "") or "")
            if not user_pw and not owner_pw:
                raise ValueError("Encrypt (AES-256) step requires a user or owner password.")
            if idx < len(enabled_steps) - 1:
                raise ValueError("Encrypt (AES-256) must be the final enabled step in the recipe.")
    return enabled_steps


def collect_batch_input_files(
    inputs: list[str | Path],
    recursive: bool = True,
    extensions: tuple[str, ...] = (".pdf",),
) -> list[str]:
    """Discover and deduplicate matching files from mixed file and folder paths."""
    allowed = {ext.lower() if ext.startswith(".") else f".{ext.lower()}" for ext in extensions}
    seen: set[str] = set()
    collected: list[str] = []

    for raw in inputs:
        if not raw:
            continue
        p = Path(raw)
        if not p.exists():
            continue
        if p.is_file():
            if p.suffix.lower() in allowed:
                resolved = str(p.resolve())
                if resolved not in seen:
                    seen.add(resolved)
                    collected.append(resolved)
        elif p.is_dir():
            iterator = p.rglob("*") if recursive else p.iterdir()
            candidates = sorted(
                (item for item in iterator if item.is_file() and item.suffix.lower() in allowed),
                key=lambda item: str(item).lower(),
            )
            for item in candidates:
                resolved = str(item.resolve())
                if resolved not in seen:
                    seen.add(resolved)
                    collected.append(resolved)

    return collected


def inspect_batch_item(source_path: str | Path) -> BatchQueueItem:
    """Inspect a queued PDF file and return a BatchQueueItem descriptor."""
    p = Path(source_path)
    if not p.exists() or not p.is_file():
        return BatchQueueItem(
            source_path=str(p),
            filename=p.name,
            file_size=0,
            status="failed",
            error=f"File not found: {p}",
        )

    size = p.stat().st_size
    try:
        meta = inspect_pdf(p)
        return BatchQueueItem(
            source_path=str(p),
            filename=p.name,
            file_size=size,
            page_count=int(meta["page_count"]),
            is_encrypted=bool(meta["is_encrypted"]),
            status="pending",
        )
    except Exception as err:
        return BatchQueueItem(
            source_path=str(p),
            filename=p.name,
            file_size=size,
            page_count=None,
            is_encrypted=False,
            status="failed",
            error=str(err),
        )


def format_batch_output_filename(
    source_path: str | Path,
    template: str = "{original_name}_processed_{date}",
    index: int = 1,
    preset_name: str = "batch",
    now: datetime | None = None,
) -> str:
    """Render an output PDF filename from a customizable naming template."""
    src = Path(source_path)
    stamp = now or datetime.now()
    safe_preset = re.sub(r"[^A-Za-z0-9_-]+", "_", preset_name.strip().lower()).strip("_") or "batch"
    tokens = {
        "original_name": src.stem,
        "date": stamp.strftime("%Y-%m-%d"),
        "time": stamp.strftime("%H%M%S"),
        "timestamp": stamp.strftime("%Y%m%d_%H%M%S"),
        "index": f"{index:03d}",
        "preset": safe_preset,
        "ext": "pdf",
    }

    raw_template = (template or "{original_name}_processed_{date}").strip()
    try:
        rendered = raw_template.format(**tokens)
    except KeyError as err:
        raise ValueError(f"Unknown naming template token {err}. Supported: {', '.join(tokens.keys())}") from err

    rendered = re.sub(r'[\\/:*?"<>|]+', "_", rendered).strip(" .")
    if not rendered:
        rendered = f"{src.stem}_processed"
    if not rendered.lower().endswith(".pdf"):
        rendered = f"{rendered}.pdf"
    return rendered


def _resolve_unique_output_path(output_dir: Path, filename: str, overwrite: bool = False) -> Path:
    candidate = output_dir / filename
    if overwrite or not candidate.exists():
        return candidate
    stem = candidate.stem
    suffix = candidate.suffix or ".pdf"
    counter = 1
    while True:
        alt = output_dir / f"{stem}_{counter}{suffix}"
        if not alt.exists():
            return alt
        counter += 1


def _pipeline_step_decrypt(pdf_bytes: bytes, params: dict[str, object]) -> tuple[bytes, str]:
    password = str(params.get("password", "") or "")
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        if doc.needs_pass or doc.is_encrypted:
            if doc.authenticate(password) == 0:
                raise ValueError("Incorrect password for encrypted PDF.")
            out_bytes = doc.tobytes(garbage=2, deflate=True)
            return out_bytes, "Decrypt: unlocked encrypted PDF"
    return pdf_bytes, "Decrypt: already unlocked (pass-through)"


def _pipeline_step_compress(pdf_bytes: bytes, params: dict[str, object]) -> tuple[bytes, str]:
    level = str(params.get("level", "medium") or "medium").lower()
    before = len(pdf_bytes)
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        if doc.is_encrypted and doc.needs_pass:
            raise ValueError("PDF is password-protected. Add a Decrypt step first.")
        if level == "high":
            if hasattr(doc, "rewrite_images"):
                try:
                    doc.rewrite_images(dpi_threshold=180, dpi_target=120, quality=75)
                except Exception:
                    pass
            out_bytes = doc.tobytes(garbage=4, clean=True, deflate=True, deflate_images=True, deflate_fonts=True)
        elif level == "low":
            out_bytes = doc.tobytes(garbage=2, clean=False, deflate=True)
        else:
            out_bytes = doc.tobytes(garbage=4, clean=True, deflate=True, deflate_images=True, deflate_fonts=True)
    after = len(out_bytes)
    pct = ((before - after) / before * 100.0) if before > 0 else 0.0
    return out_bytes, f"Compress ({level}): {before / 1024:.1f} KB -> {after / 1024:.1f} KB ({pct:+.1f}%)"


def _pipeline_step_rotate(pdf_bytes: bytes, params: dict[str, object]) -> tuple[bytes, str]:
    angle = int(params.get("angle", 90)) % 360
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        if doc.is_encrypted and doc.needs_pass:
            raise ValueError("PDF is password-protected. Add a Decrypt step first.")
        for page in doc:
            page.set_rotation((page.rotation + angle) % 360)
        out_bytes = doc.tobytes(garbage=3, deflate=True)
        page_count = doc.page_count
    return out_bytes, f"Rotate: +{angle}° applied to {page_count} page(s)"


def _pipeline_step_crop(pdf_bytes: bytes, params: dict[str, object]) -> tuple[bytes, str]:
    left = max(0.0, min(0.45, float(params.get("left", 0.05))))
    top = max(0.0, min(0.45, float(params.get("top", 0.05))))
    right = max(0.0, min(0.45, float(params.get("right", 0.05))))
    bottom = max(0.0, min(0.45, float(params.get("bottom", 0.05))))
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        if doc.is_encrypted and doc.needs_pass:
            raise ValueError("PDF is password-protected. Add a Decrypt step first.")
        for page in doc:
            rect = page.rect
            new_rect = fitz.Rect(
                rect.x0 + rect.width * left,
                rect.y0 + rect.height * top,
                rect.x1 - rect.width * right,
                rect.y1 - rect.height * bottom,
            )
            page.set_cropbox(new_rect)
            page.set_mediabox(new_rect)
        out_bytes = doc.tobytes(garbage=3, deflate=True)
    return out_bytes, f"Crop margins: L={left:.0%} T={top:.0%} R={right:.0%} B={bottom:.0%}"


def _pipeline_step_watermark(pdf_bytes: bytes, params: dict[str, object]) -> tuple[bytes, str]:
    text = str(params.get("text", "CONFIDENTIAL") or "").strip()
    if not text:
        raise ValueError("Watermark text cannot be empty.")
    font_size = max(8, int(params.get("font_size", 48)))
    opacity = max(0.05, min(1.0, float(params.get("opacity", 0.25))))
    angle = int(params.get("angle", 45))
    overlay = bool(params.get("overlay", True))
    rgb_255 = _parse_rgb_color(str(params.get("color_hex", "#DC2626")))
    color = (rgb_255[0] / 255.0, rgb_255[1] / 255.0, rgb_255[2] / 255.0)

    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        if doc.is_encrypted and doc.needs_pass:
            raise ValueError("PDF is password-protected. Add a Decrypt step first.")
        for page in doc:
            rect = page.rect
            center = fitz.Point(rect.width / 2, rect.height / 2)
            rot = angle if angle in (0, 90, 180, 270) else 0
            morph = (center, fitz.Matrix(angle)) if angle not in (0, 90, 180, 270) else None
            page.insert_text(
                center,
                text,
                fontsize=font_size,
                color=color,
                fill_opacity=opacity,
                stroke_opacity=opacity,
                rotate=rot,
                morph=morph,
                overlay=overlay,
            )
        out_bytes = doc.tobytes(garbage=3, deflate=True)
    return out_bytes, f"Watermark: '{text}' ({int(opacity * 100)}% opacity, {angle}°)"


def _pipeline_step_sanitize_metadata(pdf_bytes: bytes, params: dict[str, object]) -> tuple[bytes, str]:
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        if doc.is_encrypted and doc.needs_pass:
            raise ValueError("PDF is password-protected. Add a Decrypt step first.")
        report = _sanitize_open_document(
            doc,
            remove_info=bool(params.get("wipe_info", True)),
            remove_xmp=bool(params.get("wipe_xmp", True)),
            remove_thumbnails=bool(params.get("wipe_thumbnails", True)),
            remove_color_profiles=bool(params.get("wipe_color_profiles", True)),
            remove_embedded_files=bool(params.get("wipe_embedded_files", True)),
        )
        out_bytes = doc.tobytes(garbage=4, clean=True, deflate=True)
    purged_items = (
        len(report.get("removed_info_fields", {}))
        + int(report.get("removed_thumbnails_count", 0))
        + int(report.get("removed_color_profiles_count", 0))
    )
    return out_bytes, f"Sanitize Metadata: purged {purged_items} item(s), XMP={report.get('removed_xmp', False)}"


def _pipeline_step_flatten_forms(pdf_bytes: bytes, params: dict[str, object]) -> tuple[bytes, str]:
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        if doc.is_encrypted and doc.needs_pass:
            raise ValueError("PDF is password-protected. Add a Decrypt step first.")
        widget_count = sum(len(list(p.widgets())) for p in doc)
        if widget_count == 0:
            return pdf_bytes, "Flatten AcroForms: 0 interactive fields (no-op)"
        doc.bake(annots=False, widgets=True)
        out_bytes = doc.tobytes(garbage=3, deflate=True)
    return out_bytes, f"Flatten AcroForms: baked {widget_count} field(s) into static graphics"


def _pipeline_step_auto_redact(pdf_bytes: bytes, params: dict[str, object]) -> tuple[bytes, str]:
    patterns = list(params.get("patterns") or ["email", "phone", "ssn", "credit_card"])  # type: ignore[arg-type]
    custom_regex = str(params.get("custom_regex", "") or "").strip() or None
    redact_images = bool(params.get("redact_images", True))

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_in = Path(tmp_dir) / "in.pdf"
        tmp_out = Path(tmp_dir) / "out.pdf"
        tmp_in.write_bytes(pdf_bytes)

        matches = scan_pdf_patterns(tmp_in, patterns, custom_regex=custom_regex)
        boxes: list[RedactionBox] = []
        for m in matches:
            for r in m.rects:
                boxes.append(
                    RedactionBox(
                        id=uuid.uuid4().hex[:8],
                        page_index=m.page_index,
                        rect=r,
                        label=m.category,
                        category=m.category,
                        matched_text=m.matched_text,
                    )
                )
        if not boxes:
            return pdf_bytes, "Auto-Redact PII: 0 pattern matches found (clean)"

        res = apply_pdf_redactions(
            tmp_in,
            tmp_out,
            boxes,
            redact_images=redact_images,
            sanitize_metadata=False,
        )
        return tmp_out.read_bytes(), (
            f"Auto-Redact PII: permanently scrubbed {res['regions_applied']} region(s) "
            f"across {res['pages_redacted']} page(s)"
        )


def _pipeline_step_stamp(pdf_bytes: bytes, params: dict[str, object]) -> tuple[bytes, str]:
    preset = str(params.get("preset", "APPROVED") or "APPROVED").upper()
    color_hex = str(params.get("color_hex", "#047857") or "#047857")
    operator = str(params.get("operator", "") or "")
    include_date = bool(params.get("include_date", True))
    page_scope = str(params.get("page_scope", "first") or "first")
    position = str(params.get("position", "top-right") or "top-right")

    pos_map = {
        "top-right": (0.74, 0.05),
        "top-left": (0.04, 0.05),
        "bottom-right": (0.74, 0.86),
        "bottom-left": (0.04, 0.86),
        "center": (0.39, 0.45),
    }
    nx, ny = pos_map.get(position, (0.74, 0.05))
    stamp_bytes = render_stamp_image(
        text=preset,
        color_key=color_hex,
        operator_name=operator,
        include_date=include_date,
        include_time=False,
    )

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_in = Path(tmp_dir) / "in.pdf"
        tmp_out = Path(tmp_dir) / "out.pdf"
        tmp_in.write_bytes(pdf_bytes)

        with fitz.open(str(tmp_in)) as doc:
            if doc.is_encrypted and doc.needs_pass:
                raise ValueError("PDF is password-protected. Add a Decrypt step first.")
            total_pages = doc.page_count

        if total_pages == 0:
            return pdf_bytes, "Apply Stamp: empty document (skipped)"

        if page_scope == "all":
            target_pages = list(range(total_pages))
        elif page_scope == "last":
            target_pages = [total_pages - 1]
        else:
            target_pages = [0]

        placements = [
            PlacementItem(
                id=uuid.uuid4().hex[:8],
                page_index=p_idx,
                nx=nx,
                ny=ny,
                nw=0.22,
                nh=0.09,
                png_bytes=stamp_bytes,
                kind="stamp",
                label=preset,
            )
            for p_idx in target_pages
        ]
        apply_signatures_and_stamps(tmp_in, tmp_out, placements)
        return tmp_out.read_bytes(), f"Apply Stamp: '{preset}' placed on {len(target_pages)} page(s)"


def _pipeline_step_ocr(pdf_bytes: bytes, params: dict[str, object]) -> tuple[bytes, str]:
    language = str(params.get("language", "eng") or "eng")
    dpi = int(params.get("dpi", 150))
    deskew = bool(params.get("deskew", False))
    binarize = bool(params.get("binarize", False))

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_in = Path(tmp_dir) / "in.pdf"
        tmp_out = Path(tmp_dir) / "out.pdf"
        tmp_in.write_bytes(pdf_bytes)
        report = generate_searchable_pdf(
            tmp_in,
            tmp_out,
            language=language,
            dpi=dpi,
            deskew=deskew,
            binarize=binarize,
        )
        return tmp_out.read_bytes(), (
            f"Offline OCR ({language}, {dpi} DPI): processed {report['pages_processed']} page(s)"
        )


def _pipeline_step_encrypt(pdf_bytes: bytes, params: dict[str, object]) -> tuple[bytes, str]:
    user_pw = str(params.get("user_password", "") or "")
    owner_pw = str(params.get("owner_password", "") or "")
    if not user_pw and not owner_pw:
        raise ValueError("Encryption password cannot be empty.")

    perms = 0
    if params.get("allow_printing", True):
        perms |= fitz.PDF_PERM_PRINT
    if params.get("allow_copying", False):
        perms |= fitz.PDF_PERM_COPY
    if params.get("allow_editing", False):
        perms |= fitz.PDF_PERM_MODIFY
    if params.get("allow_annotations", True):
        perms |= fitz.PDF_PERM_ANNOTATE
    if params.get("allow_forms", True):
        perms |= fitz.PDF_PERM_FORM

    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        if doc.is_encrypted:
            raise ValueError("Document is already encrypted.")
        out_bytes = doc.tobytes(
            encryption=fitz.PDF_ENCRYPT_AES_256,
            owner_pw=owner_pw or user_pw,
            user_pw=user_pw,
            permissions=perms,
            garbage=3,
            deflate=True,
        )
    return out_bytes, "Encrypt (AES-256): applied password protection"


_PIPELINE_STEP_HANDLERS: dict[str, Callable[[bytes, dict[str, object]], tuple[bytes, str]]] = {
    "decrypt": _pipeline_step_decrypt,
    "compress": _pipeline_step_compress,
    "rotate": _pipeline_step_rotate,
    "crop": _pipeline_step_crop,
    "watermark": _pipeline_step_watermark,
    "stamp": _pipeline_step_stamp,
    "auto_redact": _pipeline_step_auto_redact,
    "flatten_forms": _pipeline_step_flatten_forms,
    "ocr": _pipeline_step_ocr,
    "sanitize_metadata": _pipeline_step_sanitize_metadata,
    "encrypt": _pipeline_step_encrypt,
}


def run_pipeline_on_file(
    source_path: str | Path,
    output_path: str | Path,
    steps: list[PipelineStep | dict],
    overwrite: bool = False,
) -> BatchQueueItem:
    """Execute a validated sequence of pipeline steps on a single PDF file."""
    t0 = time.perf_counter()
    src = Path(source_path)
    out = Path(output_path)

    if not src.exists() or not src.is_file():
        return BatchQueueItem(
            source_path=str(src),
            filename=src.name,
            file_size=0,
            status="failed",
            duration_ms=(time.perf_counter() - t0) * 1000.0,
            error=f"Source file not found: {src}",
        )

    file_size = src.stat().st_size
    page_count: int | None = None
    is_encrypted = False

    try:
        enabled_steps = validate_pipeline_steps(steps)
        with fitz.open(str(src)) as probe:
            page_count = probe.page_count
            is_encrypted = bool(probe.is_encrypted)

        current_bytes = src.read_bytes()
        step_logs: list[str] = []

        for step in enabled_steps:
            handler = _PIPELINE_STEP_HANDLERS[step.step_id]
            current_bytes, msg = handler(current_bytes, step.params)
            step_logs.append(msg)

        out.parent.mkdir(parents=True, exist_ok=True)
        final_out = out if overwrite or not out.exists() else _resolve_unique_output_path(out.parent, out.name, overwrite=False)
        final_out.write_bytes(current_bytes)

        return BatchQueueItem(
            source_path=str(src),
            filename=src.name,
            file_size=file_size,
            page_count=page_count,
            is_encrypted=is_encrypted,
            status="done",
            output_path=str(final_out),
            output_size=len(current_bytes),
            duration_ms=(time.perf_counter() - t0) * 1000.0,
            step_logs=step_logs,
        )
    except Exception as err:
        return BatchQueueItem(
            source_path=str(src),
            filename=src.name,
            file_size=file_size,
            page_count=page_count,
            is_encrypted=is_encrypted,
            status="failed",
            duration_ms=(time.perf_counter() - t0) * 1000.0,
            error=str(err),
        )


def _format_batch_summary_log(
    results: list[BatchQueueItem],
    steps: list[PipelineStep],
    output_dir: Path,
    elapsed_seconds: float,
    workers_used: int,
    executor_mode: str,
    cancelled: bool,
) -> str:
    succeeded = sum(1 for r in results if r.status == "done")
    failed = sum(1 for r in results if r.status == "failed")
    skipped = sum(1 for r in results if r.status == "skipped")
    in_bytes = sum(r.file_size for r in results if r.status == "done")
    out_bytes = sum(r.output_size or 0 for r in results if r.status == "done")
    savings = ((in_bytes - out_bytes) / in_bytes * 100.0) if in_bytes > 0 else 0.0

    lines = [
        f"PDF-Ops Batch Pipeline Summary ({datetime.now().strftime('%Y-%m-%d %H:%M:%S')})",
        f"Output Directory: {output_dir}",
        f"Recipe ({len(steps)} step{'s' if len(steps) != 1 else ''}): " + " -> ".join(s.label for s in steps),
        f"Execution: {executor_mode.upper()} pool ({workers_used} worker{'s' if workers_used != 1 else ''}) in {elapsed_seconds:.2f}s"
        + (" [CANCELLED]" if cancelled else ""),
        f"Results: {succeeded} succeeded, {failed} failed, {skipped} skipped (out of {len(results)} total)",
        f"Size Delta (Succeeded): {in_bytes / 1024:.1f} KB -> {out_bytes / 1024:.1f} KB ({savings:+.1f}%)",
        "-" * 72,
    ]
    for idx, item in enumerate(results, start=1):
        status_tag = item.status.upper()
        if item.status == "done":
            out_name = Path(item.output_path).name if item.output_path else "-"
            lines.append(f"[{idx:03d}] [{status_tag}] {item.filename} -> {out_name} ({item.duration_ms:.0f} ms)")
            for log_entry in item.step_logs:
                lines.append(f"       • {log_entry}")
        elif item.status == "failed":
            lines.append(f"[{idx:03d}] [{status_tag}] {item.filename} — {item.error or 'Unknown error'}")
        else:
            lines.append(f"[{idx:03d}] [{status_tag}] {item.filename}")
    return "\n".join(lines)


def run_batch_pipeline(
    input_files: list[str | Path],
    output_dir: str | Path,
    steps: list[PipelineStep | dict],
    naming_template: str = "{original_name}_processed_{date}",
    preset_slug: str = "batch",
    max_workers: int | None = None,
    use_processes: bool = True,
    overwrite: bool = False,
    cancel_event: threading.Event | None = None,
    progress_callback: Callable[[int, int, BatchQueueItem, float], None] | None = None,
) -> dict:
    """Execute a multi-step pipeline across all queued files using parallel workers."""
    if not input_files:
        raise ValueError("No files in the batch queue.")

    enabled_steps = validate_pipeline_steps(steps)
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    now = datetime.now()
    # Pre-resolve unique output paths sequentially to guarantee zero filename races across workers
    planned_targets: list[tuple[int, Path, Path]] = []
    reserved_paths: set[str] = set()
    for idx, src_raw in enumerate(input_files, start=1):
        src_path = Path(src_raw)
        rendered_name = format_batch_output_filename(
            src_path,
            template=naming_template,
            index=idx,
            preset_name=preset_slug,
            now=now,
        )
        candidate = out_dir / rendered_name
        if not overwrite:
            counter = 1
            while candidate.exists() or str(candidate) in reserved_paths:
                candidate = out_dir / f"{Path(rendered_name).stem}_{counter}.pdf"
                counter += 1
        else:
            counter = 1
            while str(candidate) in reserved_paths:
                candidate = out_dir / f"{Path(rendered_name).stem}_{counter}.pdf"
                counter += 1
        reserved_paths.add(str(candidate))
        planned_targets.append((idx - 1, src_path, candidate))

    cpu_count = os.cpu_count() or 2
    workers = max(1, min(len(planned_targets), max_workers or cpu_count))
    total = len(planned_targets)
    results: list[BatchQueueItem | None] = [None] * total
    step_dicts = [
        {"step_id": s.step_id, "label": s.label, "params": s.params, "enabled": s.enabled, "uid": s.uid}
        for s in enabled_steps
    ]

    t_start = time.perf_counter()
    completed_count = 0
    cancelled = False

    def _execute_with_executor(pool_cls, mode_label: str) -> str:
        nonlocal completed_count, cancelled
        with pool_cls(max_workers=workers) as executor:
            future_to_meta = {}
            for pos, src_p, dst_p in planned_targets:
                if cancel_event is not None and cancel_event.is_set():
                    cancelled = True
                    results[pos] = BatchQueueItem(
                        source_path=str(src_p),
                        filename=src_p.name,
                        file_size=src_p.stat().st_size if src_p.exists() else 0,
                        status="skipped",
                        error="Cancelled before start",
                    )
                    continue
                fut = executor.submit(run_pipeline_on_file, str(src_p), str(dst_p), step_dicts, overwrite)
                future_to_meta[fut] = (pos, src_p)

            for fut in as_completed(future_to_meta):
                pos, src_p = future_to_meta[fut]
                try:
                    item_result = fut.result()
                except Exception as err:
                    item_result = BatchQueueItem(
                        source_path=str(src_p),
                        filename=src_p.name,
                        file_size=src_p.stat().st_size if src_p.exists() else 0,
                        status="failed",
                        error=str(err),
                    )
                results[pos] = item_result
                completed_count += 1
                elapsed = time.perf_counter() - t_start
                avg_per_item = elapsed / max(completed_count, 1)
                eta_seconds = max(0.0, avg_per_item * (total - completed_count))
                if progress_callback:
                    progress_callback(completed_count, total, item_result, eta_seconds)

                if cancel_event is not None and cancel_event.is_set():
                    cancelled = True
                    for pending_fut, (p_pos, p_src) in future_to_meta.items():
                        if results[p_pos] is None and pending_fut.cancel():
                            results[p_pos] = BatchQueueItem(
                                source_path=str(p_src),
                                filename=p_src.name,
                                file_size=p_src.stat().st_size if p_src.exists() else 0,
                                status="skipped",
                                error="Cancelled by user",
                            )
        return mode_label

    executor_mode = "thread"
    if use_processes:
        try:
            executor_mode = _execute_with_executor(ProcessPoolExecutor, "process")
        except (PermissionError, OSError, NotImplementedError):
            completed_count = 0
            results = [None] * total
            executor_mode = _execute_with_executor(ThreadPoolExecutor, "thread")
    else:
        executor_mode = _execute_with_executor(ThreadPoolExecutor, "thread")

    final_results: list[BatchQueueItem] = []
    for idx, res in enumerate(results):
        if res is None:
            _, src_p, _ = planned_targets[idx]
            final_results.append(
                BatchQueueItem(
                    source_path=str(src_p),
                    filename=src_p.name,
                    file_size=src_p.stat().st_size if src_p.exists() else 0,
                    status="skipped",
                    error="Cancelled",
                )
            )
        else:
            final_results.append(res)

    elapsed_seconds = time.perf_counter() - t_start
    succeeded = sum(1 for r in final_results if r.status == "done")
    failed = sum(1 for r in final_results if r.status == "failed")
    skipped = sum(1 for r in final_results if r.status == "skipped")
    total_input_bytes = sum(r.file_size for r in final_results if r.status == "done")
    total_output_bytes = sum(r.output_size or 0 for r in final_results if r.status == "done")
    bytes_saved = total_input_bytes - total_output_bytes
    savings_pct = (bytes_saved / total_input_bytes * 100.0) if total_input_bytes > 0 else 0.0

    summary_log = _format_batch_summary_log(
        final_results,
        enabled_steps,
        out_dir,
        elapsed_seconds,
        workers,
        executor_mode,
        cancelled,
    )

    return {
        "total_files": total,
        "completed_files": completed_count,
        "succeeded": succeeded,
        "failed": failed,
        "skipped": skipped,
        "cancelled": cancelled,
        "total_input_bytes": total_input_bytes,
        "total_output_bytes": total_output_bytes,
        "bytes_saved": bytes_saved,
        "savings_pct": savings_pct,
        "elapsed_seconds": elapsed_seconds,
        "workers_used": workers,
        "executor_mode": executor_mode,
        "output_dir": str(out_dir),
        "results": final_results,
        "summary_log": summary_log,
    }






