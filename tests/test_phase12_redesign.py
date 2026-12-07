"""Phase 12 UI Redesign & Shell Architecture Tests."""

import tempfile
import unittest
from pathlib import Path
import flet as ft
import pymupdf as fitz

from main import PDFOpsApp
from pdf_ops.core.app_state import AppState
from pdf_ops.core.theme import (
    ThemeTokens,
    build_flet_theme,
    empty_state_panel,
    page_header,
    section_card,
    status_banner,
)


class _MockWindow:
    width = 1240
    height = 840
    min_width = 360
    min_height = 600


class _MockPage:
    def __init__(self, width: int = 1240):
        self.width = width
        self.height = 840
        self.services = []
        self.overlay = []
        self.controls = []
        self.window = _MockWindow()
        self.theme_mode = ft.ThemeMode.DARK
        self.appbar = None
        self.drawer = None
        self.end_drawer = None
        self.navigation_bar = None
        self.snack_bar = None
        self.bgcolor = None
        self.theme = None
        self.dark_theme = None
        self.padding = 0
        self.spacing = 0
        self.title = ""
        self.on_keyboard_event = None
        self.on_resize = None

    def add(self, *controls):
        self.controls.extend(controls)

    def clean(self):
        self.controls.clear()

    def update(self):
        pass

    def show_dialog(self, dialog):
        self.overlay.append(dialog)

    def pop_dialog(self):
        pass

    def show_drawer(self):
        pass

    def close_drawer(self):
        pass

    def show_end_drawer(self):
        pass

    def run_task(self, fn):
        pass


def _collect_texts(control) -> list[str]:
    texts: list[str] = []
    if control is None:
        return texts
    if isinstance(control, ft.Text) and control.value is not None:
        texts.append(str(control.value))
    for attr in ("content", "title"):
        child = getattr(control, attr, None)
        if isinstance(child, ft.Control):
            texts.extend(_collect_texts(child))
    for attr in ("controls", "actions", "tabs"):
        children = getattr(control, attr, None)
        if isinstance(children, (list, tuple)):
            for child in children:
                texts.extend(_collect_texts(child))
    return texts


class PhaseTwelveRedesignTests(unittest.TestCase):
    def test_app_state_clears_empty_string_cleanly(self):
        state = AppState()
        seen = []
        state.subscribe(seen.append)
        state.select_file("/tmp/example.pdf")
        self.assertEqual(state.current_file, "/tmp/example.pdf")
        state.select_file("")
        self.assertIsNone(state.current_file)
        state.select_file(None)
        self.assertIsNone(state.current_file)
        self.assertIsNone(seen[-1])

    def test_theme_tokens_and_primitives(self):
        for dark in (True, False):
            theme = build_flet_theme(dark)
            self.assertTrue(theme.use_material3)
            self.assertIsNotNone(theme.scrollbar_theme)
            hdr = page_header("Title", "Sub", ft.Icons.BOLT, dark, badge_text="Local")
            card = section_card(ft.Text("Body"), dark, title="Section")
            banner = status_banner("Notice", "warning", dark)
            empty = empty_state_panel(ft.Icons.UPLOAD_FILE, "Empty", "Pick file", dark)
            self.assertIsInstance(hdr, ft.Control)
            self.assertIsInstance(card, ft.Container)
            self.assertIsInstance(banner, ft.Container)
            self.assertIsInstance(empty, ft.Container)

    def test_all_twelve_tools_render_desktop_and_mobile_dark_and_light(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            sample_pdf = Path(tmpdir) / "test.pdf"
            with fitz.open() as doc:
                doc.new_page(width=595, height=842)
                doc.save(sample_pdf)

            for width in (1280, 390):
                page = _MockPage(width=width)
                app = PDFOpsApp()
                app.main(page)
                app._apply_selected_file(str(sample_pdf))

                if width < 780:
                    self.assertIsNotNone(page.drawer)
                    self.assertIsNotNone(page.end_drawer)
                    self.assertIsNotNone(page.navigation_bar)
                    drawer_dests = [
                        c for c in page.drawer.controls if isinstance(c, ft.NavigationDrawerDestination)
                    ]
                    self.assertEqual(len(drawer_dests), 12)
                else:
                    self.assertIsNone(page.navigation_bar)
                    # Inspector toggle works on desktop
                    app.toggle_inspector(None)
                    self.assertFalse(app.show_inspector)
                    app.toggle_inspector(None)
                    self.assertTrue(app.show_inspector)

                for dark in (True, False):
                    if app.is_dark_theme != dark:
                        app.toggle_theme(None)
                    for tid, *_ in app.nav_destinations:
                        app.switch_tool(tid)
                        texts = _collect_texts(app.stage_content_container)
                        for txt in texts:
                            self.assertNotIn("Operate Mode", txt)
                            for emoji in ("⚡", "🔍", "✍️", "🛡️", "📑", "📝"):
                                self.assertNotIn(emoji, txt)


if __name__ == "__main__":
    unittest.main()
