"""Unit tests for Phase 9: Document Diff & Visual Comparison.

Verifies:
- Metadata inspection for PDF pairs (page counts, sizes, SHA-256 digests)
- Visual pixel diff engine (Rose/Emerald annotations, unified heatmap, bounding regions, mismatched page counts)
- Textual diff engine via difflib.SequenceMatcher (added, deleted, modified tokens + normalized highlight rects)
- Multi-page document comparison summary ("X additions, Y deletions...")
- Exportable multi-page Difference Report PDF
- DocumentDiffView UI (launcher, mode switching, zoom, synchronized dual-pane scroll, ledger filtering, report export)
- Main app integration & reactive AppState handoff
"""

from __future__ import annotations

import asyncio
from pathlib import Path
import shutil
import tempfile
import threading
import unittest

import flet as ft
import pymupdf as fitz

from pdf_ops.core.app_state import AppState
from main import PDFOpsApp
from pdf_ops.core.pdf_engine import (
    compare_pdf_documents,
    compute_page_text_diff,
    compute_page_visual_diff,
    encrypt_pdf,
    export_diff_report_pdf,
    inspect_pdf_pair,
)
from pdf_ops.ui.diff import DocumentDiffView


class MockWindow:
    width = 1200
    height = 840
    min_width = 480
    min_height = 620


class MockPage:
    def __init__(self):
        self.title = ""
        self.theme_mode = None
        self.padding = 0
        self.spacing = 0
        self.window = MockWindow()
        self.services = []
        self.overlay = []
        self.controls = []
        self.width = 1200
        self.height = 840
        self.appbar = None
        self.navigation_bar = None
        self.on_keyboard_event = None
        self.on_resize = None
        self.snack_bar = None
        self.tasks_run = []

    def clean(self):
        self.controls.clear()

    def add(self, *controls):
        self.controls.extend(controls)

    def update(self):
        pass

    def run_thread(self, handler, *args):
        t = threading.Thread(target=handler, args=args)
        t.start()
        t.join(timeout=15.0)
        return t

    def run_task(self, handler, *args, **kwargs):
        self.tasks_run.append((handler, args, kwargs))
        if asyncio.iscoroutinefunction(handler):
            coro = handler(*args, **kwargs)
            try:
                return asyncio.run(coro)
            except Exception:
                return None
        return None


def _collect_texts(control) -> list[str]:
    found: list[str] = []
    if isinstance(control, ft.Text) and control.value:
        found.append(str(control.value))
    content = getattr(control, "content", None)
    if content is not None:
        found.extend(_collect_texts(content))
    for child in getattr(control, "controls", None) or []:
        found.extend(_collect_texts(child))
    return found


def _create_contract_revisions(base_dir: Path) -> tuple[Path, Path, Path]:
    """Create Version A, identical copy of A, and revised Version B (with text + graphic + page count changes)."""
    pdf_a = base_dir / "contract_v1.pdf"
    pdf_a_copy = base_dir / "contract_v1_copy.pdf"
    pdf_b = base_dir / "contract_v2.pdf"

    with fitz.open() as doc:
        p1 = doc.new_page(width=595, height=842)
        p1.insert_text((50, 60), "Master Service Agreement", fontsize=16)
        p1.insert_text((50, 100), "Payment terms are net 30 days from invoice date.", fontsize=11)
        p1.insert_text((50, 130), "This obsolete clause will be removed in v2.", fontsize=11)
        p1.draw_rect(fitz.Rect(50, 170, 180, 210), color=(0.1, 0.2, 0.7), width=2)

        p2 = doc.new_page(width=595, height=842)
        p2.insert_text((50, 60), "Section 2 Confidentiality", fontsize=14)
        p2.insert_text((50, 95), "Confidential information remains protected for five years.", fontsize=11)
        doc.save(pdf_a)

    shutil.copyfile(pdf_a, pdf_a_copy)

    with fitz.open() as doc:
        p1 = doc.new_page(width=595, height=842)
        p1.insert_text((50, 60), "Master Service Agreement", fontsize=16)
        # Modified '30' -> '45'
        p1.insert_text((50, 100), "Payment terms are net 45 days from invoice date.", fontsize=11)
        # Deleted old line, added new line and new graphic box
        p1.insert_text((50, 130), "Electronic invoicing is mandatory for all vendors.", fontsize=11)
        p1.draw_rect(fitz.Rect(50, 170, 180, 210), color=(0.1, 0.2, 0.7), width=2)
        p1.draw_rect(fitz.Rect(220, 170, 360, 220), color=(0.05, 0.65, 0.45), fill=(0.85, 0.98, 0.92), width=2)

        # Page 2 unchanged
        p2 = doc.new_page(width=595, height=842)
        p2.insert_text((50, 60), "Section 2 Confidentiality", fontsize=14)
        p2.insert_text((50, 95), "Confidential information remains protected for five years.", fontsize=11)

        # Page 3 added in Version B
        p3 = doc.new_page(width=595, height=842)
        p3.insert_text((50, 60), "Appendix A Data Processing Addendum", fontsize=14)
        p3.insert_text((50, 95), "All processing happens locally offline.", fontsize=11)
        doc.save(pdf_b)

    return pdf_a, pdf_a_copy, pdf_b


class PhaseNineEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.dir_path = Path(self.temp_dir.name)
        self.pdf_a, self.pdf_a_copy, self.pdf_b = _create_contract_revisions(self.dir_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_inspect_pdf_pair_identical_and_revised(self):
        same = inspect_pdf_pair(self.pdf_a, self.pdf_a_copy)
        self.assertTrue(same["identical_bytes"])
        self.assertEqual(same["page_count_a"], 2)
        self.assertEqual(same["page_count_b"], 2)

        diff = inspect_pdf_pair(self.pdf_a, self.pdf_b)
        self.assertFalse(diff["identical_bytes"])
        self.assertEqual(diff["page_count_a"], 2)
        self.assertEqual(diff["page_count_b"], 3)
        self.assertEqual(diff["max_pages"], 3)

    def test_visual_diff_identical_vs_changed_and_missing_page(self):
        same_vis = compute_page_visual_diff(self.pdf_a, self.pdf_a_copy, page_index=0)
        self.assertEqual(same_vis["changed_pixels"], 0)
        self.assertEqual(same_vis["pixel_diff_ratio"], 0.0)
        self.assertEqual(same_vis["visual_regions_count"], 0)
        self.assertTrue(same_vis["png_overlay_bytes"].startswith(b"\x89PNG"))

        p1_vis = compute_page_visual_diff(self.pdf_a, self.pdf_b, page_index=0)
        self.assertGreater(p1_vis["changed_pixels"], 0)
        self.assertGreater(p1_vis["pixel_diff_ratio"], 0.0)
        self.assertGreater(p1_vis["visual_regions_count"], 0)
        self.assertTrue(p1_vis["png_a_bytes"].startswith(b"\x89PNG"))
        self.assertTrue(p1_vis["png_b_bytes"].startswith(b"\x89PNG"))
        self.assertTrue(p1_vis["png_overlay_bytes"].startswith(b"\x89PNG"))

        # Page 3 exists only in B
        p3_vis = compute_page_visual_diff(self.pdf_a, self.pdf_b, page_index=2)
        self.assertFalse(p3_vis["has_page_a"])
        self.assertTrue(p3_vis["has_page_b"])
        self.assertGreater(p3_vis["changed_pixels"], 0)

    def test_text_diff_and_full_comparison_summary(self):
        p1_txt = compute_page_text_diff(self.pdf_a, self.pdf_b, page_index=0)
        self.assertGreater(len(p1_txt["changes"]), 0)
        self.assertTrue(len(p1_txt["highlights_a"]) > 0 or len(p1_txt["highlights_b"]) > 0)

        p2_txt = compute_page_text_diff(self.pdf_a, self.pdf_b, page_index=1)
        self.assertEqual(len(p2_txt["changes"]), 0)

        comp = compare_pdf_documents(self.pdf_a, self.pdf_b)
        self.assertEqual(comp["pages_changed"], 2)  # page 1 changed, page 2 identical, page 3 added
        self.assertEqual(comp["pages_identical"], 1)
        self.assertGreater(comp["total_changes"], 0)
        self.assertIn("addition", comp["summary_label"])
        self.assertIn("deletion", comp["summary_label"])

        statuses = [pm.status for pm in comp["page_metrics"]]
        self.assertEqual(statuses, ["changed", "identical", "added_page"])

        # Swap A and B -> page 3 becomes removed_page
        swapped = compare_pdf_documents(self.pdf_b, self.pdf_a)
        self.assertEqual([pm.status for pm in swapped["page_metrics"]], ["changed", "identical", "removed_page"])

    def test_export_diff_report_pdf(self):
        out_pdf = self.dir_path / "diff_report.pdf"
        report = export_diff_report_pdf(self.pdf_a, self.pdf_b, out_pdf)
        self.assertTrue(out_pdf.exists())
        self.assertGreaterEqual(report["report_pages"], 3)  # summary + 2 changed visual pages
        self.assertEqual(report["pages_changed"], 2)

        with fitz.open(out_pdf) as doc:
            self.assertEqual(doc.page_count, report["report_pages"])
            text_p1 = doc[0].get_text()
            self.assertIn("PDF-Ops Document Comparison Report", text_p1)
            self.assertIn("contract_v1.pdf", text_p1)
            self.assertIn("contract_v2.pdf", text_p1)

    def test_missing_and_encrypted_pdfs_rejected(self):
        missing = self.dir_path / "does_not_exist.pdf"
        with self.assertRaises(FileNotFoundError):
            inspect_pdf_pair(self.pdf_a, missing)

        enc_pdf = self.dir_path / "locked.pdf"
        encrypt_pdf(self.pdf_a, enc_pdf, user_password="secret")
        with self.assertRaises(ValueError):
            compare_pdf_documents(enc_pdf, self.pdf_b)


class PhaseNineUITests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.dir_path = Path(self.temp_dir.name)
        self.output_dir = self.dir_path / "out"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.pdf_a, _, self.pdf_b = _create_contract_revisions(self.dir_path)

        self.page = MockPage()
        self.state = AppState()
        self.is_dark = True
        self.view = DocumentDiffView(
            page=self.page,
            app_state=self.state,
            output_dir=str(self.output_dir),
            progress_bar=ft.ProgressBar(),
            progress_text=ft.Text(),
            is_dark_supplier=lambda: self.is_dark,
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_build_ui_dark_and_light_and_comparison_modes(self):
        for dark in (True, False):
            self.is_dark = dark
            empty_ui = self.view.build_ui()
            self.assertIsInstance(empty_ui, ft.Column)

        self.view.set_file_a(str(self.pdf_a), auto_compare=False)
        self.view.set_file_b(str(self.pdf_b), auto_compare=True)
        self.assertIsNotNone(self.view.comparison)
        self.assertEqual(self.view.max_pages, 3)

        for mode in ("visual", "overlay", "text"):
            self.view.set_diff_mode(mode)
            for dark in (True, False):
                self.is_dark = dark
                ui = self.view.build_ui()
                texts = _collect_texts(ui)
                self.assertIn("Document Diff & Visual Comparison", texts)
                self.assertIn("contract_v1.pdf", texts)
                self.assertIn("contract_v2.pdf", texts)

    def test_zoom_page_jump_ledger_filter_and_sync_scroll(self):
        self.view.set_file_a(str(self.pdf_a), auto_compare=False)
        self.view.set_file_b(str(self.pdf_b), auto_compare=True)
        self.view.build_ui()

        # Zoom controls
        self.view.adjust_zoom(0.25)
        self.assertEqual(self.view.zoom_factor, 1.25)
        self.view.set_zoom(1.5)
        self.assertEqual(self.view.zoom_factor, 1.5)

        # Synchronized scroll offset propagation
        self.view.sync_scroll_offset("a", 140.0)
        self.assertEqual(self.view.scroll_offset_a, 140.0)
        self.assertEqual(self.view.scroll_offset_b, 140.0)

        self.view.toggle_sync_scroll(False)
        self.view.sync_scroll_offset("b", 260.0)
        self.assertEqual(self.view.scroll_offset_b, 260.0)
        self.assertEqual(self.view.scroll_offset_a, 140.0)  # independent when sync disabled

        # Jump to next changed page (from page 0 -> skips identical page 1 -> lands on page 2)
        self.assertEqual(self.view.current_page_index, 0)
        jumped = self.view.jump_to_next_changed_page()
        self.assertEqual(jumped, 2)
        self.assertEqual(self.view.current_page_index, 2)

        # Focus first change in ledger -> switches to text mode & jumps to its page
        first_change = self.view.comparison["changes"][0]
        self.view.focus_change(first_change)
        self.assertEqual(self.view.diff_mode, "text")
        self.assertEqual(self.view.active_change_id, first_change.change_id)

        # Swap files
        self.view.swap_files()
        self.assertEqual(self.view.file_a, str(self.pdf_b))
        self.assertEqual(self.view.file_b, str(self.pdf_a))

    def test_export_report_pdf_from_view(self):
        self.view.set_file_a(str(self.pdf_a), auto_compare=False)
        self.view.set_file_b(str(self.pdf_b), auto_compare=True)
        report = self.view.export_report_pdf()
        self.assertIsNotNone(report)
        self.assertTrue(Path(report["output_path"]).exists())
        self.assertTrue(self.view._feedback_container.visible)

    def test_main_app_includes_diff_tool_and_reactive_handoff(self):
        app = PDFOpsApp()
        app.main(self.page)
        tool_ids = [tid for tid, _, _, _ in app.nav_destinations]
        self.assertIn("diff", tool_ids)

        app.state.select_file(str(self.pdf_a))
        app.switch_tool("diff")
        self.assertEqual(app.active_tool_id, "diff")
        self.assertEqual(app.diff_view.file_a, str(self.pdf_a))


if __name__ == "__main__":
    unittest.main()
