"""Unit tests for Phase 10: Batch Automation & Multi-File Pipeline.

Verifies:
- File & recursive folder discovery + deduplication + queue item inspection
- Output naming convention templates & collision-safe unique path resolution
- Recipe presets, custom step assembly, and validation rules
- Functional pipeline execution:
  - Compress -> Watermark -> Sanitize Metadata -> AES-256 Encrypt
  - Auto-Redact PII -> Flatten AcroForms -> Stamp -> Rotate
  - Decrypt -> Compress
- Multi-core parallel batch execution (ProcessPoolExecutor + progress/ETA + partial failures + cancellation)
- BatchPipelineView UI (dark/light rendering, queue table, recipe builder, execution, summary log)
- Main app integration & Quick Actions shortcut
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from pathlib import Path
import tempfile
import threading
import unittest

import flet as ft
import pymupdf as fitz

from pdf_ops.core.app_state import AppState
from main import PDFOpsApp
from pdf_ops.core.pdf_engine import (
    BATCH_RECIPE_PRESETS,
    build_preset_steps,
    collect_batch_input_files,
    encrypt_pdf,
    format_batch_output_filename,
    inspect_batch_item,
    make_pipeline_step,
    run_batch_pipeline,
    run_pipeline_on_file,
    validate_pipeline_steps,
    verify_zero_leakage,
)
from pdf_ops.ui.batch import BatchPipelineView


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
        t.join(timeout=20.0)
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


def _create_sample_pdf(
    path: Path,
    text: str = "Quarterly Report",
    with_metadata: bool = True,
    with_form: bool = False,
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with fitz.open() as doc:
        page = doc.new_page(width=595, height=842)
        page.insert_text((50, 70), text, fontsize=14)
        page.insert_text((50, 110), "Contact: alice@example.com or 555-234-5678", fontsize=11)
        if with_form:
            widget = fitz.Widget()
            widget.field_name = "reviewer"
            widget.field_type = fitz.PDF_WIDGET_TYPE_TEXT
            widget.rect = fitz.Rect(50, 150, 260, 180)
            widget.field_value = "Jane Doe"
            page.add_widget(widget)
        if with_metadata:
            doc.set_metadata({"author": "Internal Author", "title": "Confidential Draft", "creator": "TestGen"})
        doc.save(path)
    return path


class PhaseTenEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.dir_path = Path(self.temp_dir.name)
        self.in_dir = self.dir_path / "inputs"
        self.sub_dir = self.in_dir / "nested"
        self.out_dir = self.dir_path / "outputs"

        self.pdf1 = _create_sample_pdf(self.in_dir / "alpha.pdf", "Alpha Document", with_form=True)
        self.pdf2 = _create_sample_pdf(self.in_dir / "beta.pdf", "Beta Document")
        self.pdf3 = _create_sample_pdf(self.sub_dir / "gamma.pdf", "Gamma Nested Document")
        (self.in_dir / "notes.txt").write_text("ignore me", encoding="utf-8")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_collect_files_and_inspect_items(self):
        recursive_files = collect_batch_input_files([self.in_dir, self.pdf1], recursive=True)
        self.assertEqual(len(recursive_files), 3)
        names = [Path(p).name for p in recursive_files]
        self.assertEqual(names, ["alpha.pdf", "beta.pdf", "gamma.pdf"])

        flat_files = collect_batch_input_files([self.in_dir], recursive=False)
        self.assertEqual([Path(p).name for p in flat_files], ["alpha.pdf", "beta.pdf"])

        item = inspect_batch_item(self.pdf1)
        self.assertEqual(item.status, "pending")
        self.assertEqual(item.page_count, 1)
        self.assertGreater(item.file_size, 0)
        self.assertFalse(item.is_encrypted)

        missing_item = inspect_batch_item(self.dir_path / "missing.pdf")
        self.assertEqual(missing_item.status, "failed")
        self.assertIsNotNone(missing_item.error)

    def test_naming_templates(self):
        fixed_dt = datetime(2026, 11, 29, 9, 15, 30)
        name = format_batch_output_filename(
            self.pdf1,
            template="{original_name}_processed_{date}",
            index=3,
            preset_name="Secure Distribution",
            now=fixed_dt,
        )
        self.assertEqual(name, "alpha_processed_2026-11-29.pdf")

        indexed = format_batch_output_filename(
            self.pdf2,
            template="{index}_{original_name}_{preset}",
            index=7,
            preset_name="Archive Prep",
            now=fixed_dt,
        )
        self.assertEqual(indexed, "007_beta_archive_prep.pdf")

        with self.assertRaises(ValueError):
            format_batch_output_filename(self.pdf1, template="{unknown_token}")

    def test_recipe_presets_and_validation(self):
        for preset_name in BATCH_RECIPE_PRESETS:
            steps = build_preset_steps(preset_name)
            if preset_name == "Custom Recipe":
                self.assertEqual(steps, [])
            else:
                self.assertGreater(len(steps), 0)

        with self.assertRaises(ValueError):
            validate_pipeline_steps([])

        with self.assertRaises(ValueError):
            validate_pipeline_steps([make_pipeline_step("watermark", {"text": "   "})])

        with self.assertRaises(ValueError):
            validate_pipeline_steps([make_pipeline_step("encrypt", {"user_password": ""})])

        with self.assertRaises(ValueError):
            validate_pipeline_steps([
                make_pipeline_step("encrypt", {"user_password": "pw"}),
                make_pipeline_step("compress"),
            ])

    def test_pipeline_compress_watermark_sanitize_encrypt(self):
        out_pdf = self.out_dir / "secured_alpha.pdf"
        steps = [
            make_pipeline_step("compress", {"level": "medium"}),
            make_pipeline_step("watermark", {"text": "TOP SECRET", "opacity": 0.3, "angle": 45}),
            make_pipeline_step("sanitize_metadata"),
            make_pipeline_step("encrypt", {"user_password": "vault-pw", "allow_printing": True, "allow_copying": False}),
        ]
        result = run_pipeline_on_file(self.pdf1, out_pdf, steps)
        self.assertEqual(result.status, "done")
        self.assertTrue(out_pdf.exists())
        self.assertEqual(len(result.step_logs), 4)

        with fitz.open(out_pdf) as doc:
            self.assertTrue(doc.is_encrypted)
            self.assertTrue(doc.needs_pass)
            self.assertEqual(doc.authenticate("wrong"), 0)
            self.assertGreater(doc.authenticate("vault-pw"), 0)
            self.assertEqual(doc.metadata.get("author", ""), "")
            self.assertEqual(doc.metadata.get("title", ""), "")
            self.assertIn("TOP SECRET", doc[0].get_text())

    def test_pipeline_redact_flatten_stamp_rotate_and_decrypt(self):
        # First encrypt pdf1, then decrypt -> auto_redact -> flatten_forms -> stamp -> rotate
        locked_pdf = self.dir_path / "locked_alpha.pdf"
        encrypt_pdf(self.pdf1, locked_pdf, user_password="open-pw")

        out_pdf = self.out_dir / "clean_alpha.pdf"
        steps = [
            make_pipeline_step("decrypt", {"password": "open-pw"}),
            make_pipeline_step("auto_redact", {"patterns": ["email", "phone"]}),
            make_pipeline_step("flatten_forms"),
            make_pipeline_step("stamp", {"preset": "APPROVED", "page_scope": "first"}),
            make_pipeline_step("rotate", {"angle": 90}),
        ]
        result = run_pipeline_on_file(locked_pdf, out_pdf, steps)
        self.assertEqual(result.status, "done", msg=result.error)
        self.assertTrue(out_pdf.exists())

        leakage = verify_zero_leakage(out_pdf, ["alice@example.com", "555-234-5678"])
        self.assertTrue(leakage["verified"])

        with fitz.open(out_pdf) as doc:
            self.assertFalse(doc.is_encrypted)
            self.assertEqual(doc[0].rotation, 90)
            self.assertEqual(sum(len(list(p.widgets())) for p in doc), 0)
            self.assertIn("Jane Doe", doc[0].get_text())

    def test_parallel_batch_pipeline_with_partial_failure(self):
        corrupt_pdf = self.in_dir / "broken.pdf"
        corrupt_pdf.write_bytes(b"not a valid pdf header")

        progress_events = []

        def on_prog(done, total, item, eta):
            progress_events.append((done, total, item.filename, item.status, eta))

        steps = build_preset_steps("Prepare for Email")
        report = run_batch_pipeline(
            input_files=[self.pdf1, self.pdf2, corrupt_pdf, self.pdf3],
            output_dir=self.out_dir,
            steps=steps,
            naming_template="{original_name}_processed_{date}",
            preset_slug="Prepare for Email",
            max_workers=2,
            use_processes=True,
            progress_callback=on_prog,
        )

        self.assertEqual(report["total_files"], 4)
        self.assertEqual(report["succeeded"], 3)
        self.assertEqual(report["failed"], 1)
        self.assertEqual(report["skipped"], 0)
        self.assertEqual(len(progress_events), 4)
        self.assertIn("PDF-Ops Batch Pipeline Summary", report["summary_log"])

        statuses = [item.status for item in report["results"]]
        self.assertEqual(statuses, ["done", "done", "failed", "done"])
        for item in report["results"]:
            if item.status == "done":
                self.assertTrue(Path(item.output_path).exists())

    def test_batch_pipeline_cancellation(self):
        cancel_ev = threading.Event()
        cancel_ev.set()
        report = run_batch_pipeline(
            input_files=[self.pdf1, self.pdf2],
            output_dir=self.out_dir,
            steps=build_preset_steps("Prepare for Email"),
            use_processes=False,
            cancel_event=cancel_ev,
        )
        self.assertTrue(report["cancelled"])
        self.assertEqual(report["succeeded"], 0)
        self.assertEqual(report["skipped"], 2)


class PhaseTenUITests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.dir_path = Path(self.temp_dir.name)
        self.in_dir = self.dir_path / "in"
        self.out_dir = self.dir_path / "out"
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.pdf_a = _create_sample_pdf(self.in_dir / "doc_a.pdf", "Doc A")
        self.pdf_b = _create_sample_pdf(self.in_dir / "doc_b.pdf", "Doc B")

        self.page = MockPage()
        self.state = AppState()
        self.is_dark = True
        self.view = BatchPipelineView(
            page=self.page,
            app_state=self.state,
            output_dir=str(self.out_dir),
            progress_bar=ft.ProgressBar(),
            progress_text=ft.Text(),
            is_dark_supplier=lambda: self.is_dark,
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_build_ui_dark_and_light_and_recipe_builder(self):
        for dark in (True, False):
            self.is_dark = dark
            ui = self.view.build_ui()
            self.assertIsInstance(ui, ft.Column)
            texts = _collect_texts(ui)
            self.assertIn("Batch Automation & Multi-File Pipeline", texts)

        # Select preset & customize recipe
        self.view.select_preset("Archive Prep")
        self.assertEqual(self.view.selected_preset, "Archive Prep")
        self.assertEqual([s.step_id for s in self.view.recipe_steps], ["flatten_forms", "compress", "sanitize_metadata"])

        added = self.view.add_recipe_step("watermark")
        self.assertEqual(added.step_id, "watermark")
        self.assertEqual(self.view.selected_preset, "Custom Recipe")

        self.view.move_recipe_step(len(self.view.recipe_steps) - 1, -1)
        self.view.toggle_recipe_step(0, False)
        self.view.update_step_param(len(self.view.recipe_steps) - 2, "text", "INTERNAL")
        self.view.remove_recipe_step(0)

    def test_queue_ingestion_and_run_batch_from_view(self):
        added = self.view.add_inputs([self.in_dir])
        self.assertEqual(added, 2)
        self.assertEqual(len(self.view.queue_items), 2)

        # Duplicate add returns 0
        self.assertEqual(self.view.add_inputs([self.pdf_a]), 0)

        self.view.set_naming_template("{index}_{original_name}_batch")
        self.view.select_preset("Prepare for Email")
        self.view.use_processes = False

        report = self.view.run_batch()
        self.assertIsNotNone(report)
        self.assertEqual(report["succeeded"], 2)
        self.assertTrue(self.view._summary_host.visible)
        self.assertTrue(self.view._feedback_container.visible)
        self.assertTrue(all(item.status == "done" for item in self.view.queue_items))

        ui = self.view.build_ui()
        texts = _collect_texts(ui)
        self.assertIn("Post-Batch Summary Log", texts)

        self.view.remove_queue_item(0)
        self.assertEqual(len(self.view.queue_items), 1)
        self.view.clear_queue()
        self.assertEqual(len(self.view.queue_items), 0)

    def test_main_app_includes_batch_tool_and_active_doc_sync(self):
        app = PDFOpsApp()
        app.main(self.page)
        tool_ids = [tid for tid, _, _, _ in app.nav_destinations]
        self.assertIn("batch", tool_ids)

        app.state.select_file(str(self.pdf_a))
        app.switch_tool("batch")
        self.assertEqual(app.active_tool_id, "batch")
        self.assertEqual(app.batch_view.active_document, str(self.pdf_a))
        self.assertEqual(app.batch_view.add_active_document(), 1)


if __name__ == "__main__":
    unittest.main()
