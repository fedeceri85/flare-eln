"""Cheap structural checks on the stylesheet: an unclosed block silently
scopes every later rule (for example into a media query)."""
import re
from pathlib import Path

from django.test import SimpleTestCase

CSS = Path(__file__).resolve().parents[1] / "static" / "lab" / "app.css"


class StylesheetStructureTests(SimpleTestCase):
    def test_app_css_braces_are_balanced(self):
        text = re.sub(r"/\*.*?\*/", "", CSS.read_text(), flags=re.S)
        text = re.sub(r"\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'", "", text)
        depth = 0
        for number, line in enumerate(text.splitlines(), 1):
            for char in line:
                depth += {"{": 1, "}": -1}.get(char, 0)
                self.assertGreaterEqual(depth, 0, f"Unexpected '}}' on line {number}")
        self.assertEqual(depth, 0, "app.css has an unclosed '{' block")
