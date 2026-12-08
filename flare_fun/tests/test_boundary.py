import importlib.util
import sys
from pathlib import Path

from django.test import TestCase, override_settings

import labdb.urls


def project_urlconf(enabled):
    """A fresh copy of labdb/urls.py built with the flag on or off, so the
    result does not depend on the developer's .env."""
    name = f"flare_fun_tests_urlconf_{'on' if enabled else 'off'}"
    spec = importlib.util.spec_from_file_location(name, labdb.urls.__file__)
    module = importlib.util.module_from_spec(spec)
    with override_settings(FLARE_FUN_ENABLED=enabled):
        spec.loader.exec_module(module)
    sys.modules[name] = module
    return name


class HiddenGameBoundaryTests(TestCase):
    def test_lab_python_does_not_import_the_game(self):
        lab_root = Path(__file__).resolve().parents[2] / "lab"
        offenders = [
            str(path.relative_to(lab_root))
            for path in lab_root.rglob("*.py")
            if "import flare_fun" in (text := path.read_text(encoding="utf-8")) or "from flare_fun" in text
        ]
        self.assertEqual(offenders, [])

    def test_lab_templates_do_not_mention_the_game(self):
        templates = Path(__file__).resolve().parents[2] / "lab" / "templates"
        offenders = [str(path) for path in templates.rglob("*.html") if "flare_fun" in path.read_text(encoding="utf-8")]
        self.assertEqual(offenders, [])

    def test_game_is_served_only_with_the_flag(self):
        with override_settings(ROOT_URLCONF=project_urlconf(False)):
            self.assertEqual(self.client.get("/fun/").status_code, 404)
            self.assertEqual(self.client.get("/fun/leaderboard/").status_code, 404)
        with override_settings(ROOT_URLCONF=project_urlconf(True)):
            # Served, behind the login page.
            self.assertEqual(self.client.get("/fun/").status_code, 302)

    def test_user_guide_does_not_reveal_the_game(self):
        guide = Path(__file__).resolve().parents[2] / "flare_ai" / "user_guide.md"
        text = guide.read_text(encoding="utf-8").lower()
        self.assertNotIn("/fun/", text)
        self.assertNotIn("share code awards", text)
