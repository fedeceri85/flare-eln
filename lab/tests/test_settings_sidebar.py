"""Settings sidebar and grouped overview."""
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from ..models import RecordingType
from .test_navigation import Markup
from ._support import grant_role


SIDEBAR = {"data-settings-sidebar": None}


def sidebar(response):
    navs = Markup(response.content.decode()).find("nav", **SIDEBAR)
    return navs[0] if navs else None


def _sidebar_anchors(response):
    return [a for a in Markup(response.content.decode()).find("a") if a.within("nav", **SIDEBAR)]


def sidebar_links(response):
    return [a.text.strip() for a in _sidebar_anchors(response)]


def current_links(response):
    return [a.text.strip() for a in _sidebar_anchors(response) if a.attrs.get("aria-current") == "page"]


@override_settings(ALLOWED_HOSTS=["testserver"], FLARE_AI_ENABLED=False)
class SettingsSidebarTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.users = {}
        for role in ("read_only", "researcher", "lab_manager", "administrator"):
            cls.users[role] = grant_role(User.objects.create_user(username=f"sidebar-{role}"), role)
        cls.kind = RecordingType.objects.create(name="Sidebar type", slug="sidebar-type")

    def login(self, role):
        self.client.force_login(self.users[role])

    def test_sidebar_and_overview_show_only_permitted_items(self):
        researcher = ["Overview", "Recording types", "Import templates"]
        manager = researcher + ["Genotype categories", "Maintenance", "Project licence",
                                "Licences", "Protocols", "Species", "Procedure types", "User access"]
        administrator = researcher + ["Genotype categories", "Maintenance", "Project licence",
                                      "Licences", "Protocols", "Species", "Procedure types", "Visualisation", "User access"]
        for role, expected in (("researcher", researcher), ("lab_manager", manager), ("administrator", administrator)):
            with self.subTest(role=role):
                self.login(role)
                response = self.client.get(reverse("lab:settings_page"))
                self.assertEqual(sidebar_links(response), expected)
                titles = [node.text.strip() for node in Markup(response.content.decode()).find("span", **{"class": "settings-row-title"})]
                self.assertEqual(titles, [title for title in expected if title not in {"Overview", "Project licence"}])

    def test_empty_groups_are_hidden(self):
        self.login("researcher")
        response = self.client.get(reverse("lab:settings_page"))
        for heading in ("Animals &amp; genetics", "Project licence", "Workspace", "People"):
            self.assertNotContains(response, heading)
        self.assertContains(response, "Recording data")

    def test_current_page_is_marked(self):
        self.login("administrator")
        cases = [
            (reverse("lab:settings_page"), ["Overview"]),
            (reverse("lab:licence_table", args=["species"]), ["Species"]),
            (reverse("lab:add_licence_item", args=["protocols"]), ["Protocols"]),
            (reverse("lab:project_licence_admin"), ["Project licence"]),
            (reverse("lab:add_recording_field", args=[self.kind.pk]), ["Recording types"]),
            (reverse("lab:users_page"), ["User access"]),
            (reverse("lab:visualisation_settings"), ["Visualisation"]),
        ]
        for url, expected in cases:
            with self.subTest(url=url):
                self.assertEqual(current_links(self.client.get(url)), expected)

    def test_personal_settings_page_has_no_sidebar(self):
        for role in ("read_only", "administrator"):
            with self.subTest(role=role):
                self.login(role)
                response = self.client.get(reverse("lab:user_settings"))
                self.assertEqual(response.status_code, 200)
                self.assertIsNone(sidebar(response))

    def test_narrow_and_wide_pages_use_the_settings_shell(self):
        self.login("administrator")
        narrow = self.client.get(reverse("lab:add_licence_item", args=["species"]))
        self.assertContains(narrow, "settings-shell settings-shell--narrow")
        wide = self.client.get(reverse("lab:licence_table", args=["species"]))
        self.assertContains(wide, "settings-shell settings-shell--wide")
        recording_type = self.client.get(reverse("lab:edit_recording_type", args=[self.kind.pk]))
        self.assertContains(recording_type, "settings-shell settings-shell--narrow")
