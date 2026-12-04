"""The “Add crossing” shortcut follows the additive catalogue capability."""
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from ..models import Mouse, MouseLine, Protocol, Species, resolve_crossing
from ._support import grant_capability
from .test_navigation import Markup


@override_settings(ALLOWED_HOSTS=["testserver"])
class AddCrossingLinkTests(TestCase):
    def setUp(self):
        self.protocol = Protocol.objects.create(protocol_number=71, licence_reference="XLINK", name="Crossing link")
        species = Species.objects.create(name="Crossing-link species")
        self.lines = [MouseLine.objects.create(species=species, name=name) for name in ("Link A", "Link B")]
        self.crossing, _ = resolve_crossing(species, self.lines)
        self.mice = [Mouse.objects.create(mouse_id=f"XLINK-{i}", protocol=self.protocol) for i in (1, 2)]
        self.staff = get_user_model().objects.create_user(username="xlink-manager")
        grant_capability(self.staff, "lab.manage_lines_crossings")
        self.researcher = get_user_model().objects.create_user(username="xlink-researcher")

    def link(self, response):
        return Markup(response.content.decode()).find("a", **{"class": "add-crossing-link"})

    def assert_link(self, response, *, visible):
        nodes = self.link(response)
        if not visible:
            self.assertEqual(nodes, [])
            return
        self.assertEqual(len(nodes), 1)
        node = nodes[0]
        expected = reverse("lab:lines_crossings_page") + "?tab=crossings&panel=create-crossing#create-crossing"
        self.assertEqual(node.attrs["href"], expected)
        self.assertEqual(node.attrs["target"], "_blank")
        self.assertEqual(node.attrs["rel"], "noopener")
        self.assertIn("Add crossing", node.text)
        self.assertIn("opens in a new page", node.text)

    def test_add_litter_editor_shows_link_only_to_staff(self):
        self.client.force_login(self.staff)
        self.assert_link(self.client.get(reverse("lab:add_litter_all")), visible=True)
        self.client.force_login(self.researcher)
        response = self.client.get(reverse("lab:add_litter_all"))
        self.assert_link(response, visible=False)
        self.assertContains(response, "Ask a line/crossing manager to add it before proceeding.")

    def test_edit_selected_editor_shows_link_only_to_staff(self):
        selection = {"selected_mouse": [mouse.pk for mouse in self.mice]}
        self.client.force_login(self.staff)
        self.assert_link(self.client.get(reverse("lab:edit_selected_mice_all"), selection), visible=True)
        self.client.force_login(self.researcher)
        response = self.client.get(reverse("lab:edit_selected_mice_all"), selection)
        self.assert_link(response, visible=False)
        self.assertContains(response, "Ask a line/crossing manager to add it before proceeding.")
