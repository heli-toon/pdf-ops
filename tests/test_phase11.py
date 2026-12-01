"""Phase 11 tests: Cross-platform packaging, frozen asset resolution, and build specs."""

from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from pdf_ops.core import pdf_engine


ROOT = Path(__file__).resolve().parent.parent


class TestPhase11Packaging(unittest.TestCase):
    def test_get_tessdata_path_uses_sys_meipass_when_frozen(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tess_dir = Path(tmpdir) / "tessdata"
            tess_dir.mkdir(parents=True, exist_ok=True)
            (tess_dir / "eng.traineddata").write_bytes(b"stub")

            # Temporarily point __file__ lookup away by shadowing _MEIPASS and clearing TESSDATA_PREFIX
            with patch.dict("os.environ", {}, clear=False):
                # Ensure TESSDATA_PREFIX doesn't override
                import os
                old_prefix = os.environ.pop("TESSDATA_PREFIX", None)
                try:
                    with patch.object(sys, "_MEIPASS", tmpdir, create=True), \
                         patch.object(pdf_engine, "__file__", str(Path(tmpdir) / "nonexistent" / "pdf_ops" / "core" / "pdf_engine.py")):
                        resolved = pdf_engine.get_tessdata_path()
                    self.assertEqual(Path(resolved), tess_dir)
                finally:
                    if old_prefix is not None:
                        os.environ["TESSDATA_PREFIX"] = old_prefix

    def test_inno_script_has_no_hardcoded_user_paths(self):
        iss_path = ROOT / "packaging" / "windows" / "PDF-Ops.iss"
        self.assertTrue(iss_path.is_file())
        content = iss_path.read_text(encoding="utf-8")
        self.assertNotIn("C:\\Users\\Administrator", content)
        self.assertIn("PDF-Ops-x64Setup", content)
        self.assertIn("PDF-Ops.exe", content)
        self.assertIn("recursesubdirs", content)

    def test_linux_desktop_entry_has_mime_and_wmclass(self):
        desktop_path = ROOT / "packaging" / "linux" / "pdf-ops.desktop"
        self.assertTrue(desktop_path.is_file())
        content = desktop_path.read_text(encoding="utf-8")
        self.assertIn("MimeType=application/pdf;", content)
        self.assertIn("StartupWMClass=pdf-ops", content)
        self.assertIn("Exec=/usr/bin/pdf-ops %f", content)

    def test_release_workflow_covers_all_targets(self):
        wf_path = ROOT / ".github" / "workflows" / "release.yml"
        self.assertTrue(wf_path.is_file())
        content = wf_path.read_text(encoding="utf-8")
        for job in ("build-windows", "build-linux", "build-android", "release"):
            self.assertIn(f"{job}:", content)


if __name__ == "__main__":
    unittest.main()
