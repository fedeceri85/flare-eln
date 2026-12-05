"""Protocols without regulated procedures can leave the licence blank and
then apply to every project licence."""
from urllib.parse import parse_qs, urlsplit

from django.core.exceptions import ValidationError
from django.urls import reverse

from ..forms.settings import ProtocolForm
from ..models import Mouse, ProjectLicence, Protocol
from ..views.common import licence_references, procedure_protocol_url
from ._access_support import grant_role
from ._support import AuthenticatedTestCase
from .test_navigation import Markup


class LicenceIndependentProtocolTests(AuthenticatedTestCase):
    def setUp(self):
        grant_role(self.user, "lab_manager")
        self.ppl1 = Protocol.objects.create(licence_reference="PPL1", protocol_number=1, name="PPL1 surgery")
        self.ppl2 = Protocol.objects.create(licence_reference="PPL2", protocol_number=1, name="PPL2 surgery")
        self.shared = Protocol.objects.create(
            licence_reference="", protocol_number=90, name="Breeding and maintenance",
            allows_regulated_procedures=False,
        )
        self.mouse = Mouse.objects.create(mouse_id="SHARED-1", protocol=self.shared)
        self.licensed_mouse = Mouse.objects.create(mouse_id="PPL1-1", protocol=self.ppl1)

    def protocol_form(self, instance=None, **data):
        values = {
            "licence": "", "protocol_number": 91, "name": "Holding",
            "description": "", "max_severity": "",
        }
        values.update(data)
        return ProtocolForm(values, instance=instance)

    def test_blank_licence_requires_no_regulated_procedures(self):
        form = self.protocol_form(allows_regulated_procedures="on")
        self.assertFalse(form.is_valid())
        self.assertIn("licence", form.errors)
        self.assertTrue(self.protocol_form().is_valid(), self.protocol_form().errors)

    def test_numbers_cannot_collide_between_shared_and_licensed_protocols(self):
        form = self.protocol_form(protocol_number=1)
        self.assertFalse(form.is_valid())
        self.assertIn("protocol_number", form.errors)

        licensed = Protocol(licence=ProjectLicence.objects.create(reference="PPL3"), protocol_number=90, name="Clash")
        with self.assertRaises(ValidationError):
            licensed.full_clean()

    def test_blank_licence_is_not_listed_as_a_licence(self):
        references = licence_references()
        self.assertIn("PPL1", references)
        self.assertNotIn("", references)

    def test_shared_protocol_appears_under_every_licence(self):
        for licence in ("PPL1", "PPL2"):
            with self.subTest(licence=licence):
                response = self.client.get(reverse("lab:procedure_page_licence", args=[licence]))
                self.assertEqual(response.status_code, 200)
                self.assertIn(self.shared, response.context["protocols"])
                self.assertContains(
                    response,
                    reverse("lab:procedure_page_licence_protocol", args=[licence, 90]),
                )

    def test_shared_protocol_page_lists_its_animals_under_the_selected_licence(self):
        url = reverse("lab:procedure_page_licence_protocol", args=["PPL2", 90])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["selected_protocol"], self.shared)
        self.assertEqual(response.context["selected_licence_reference"], "PPL2")
        self.assertContains(response, "SHARED-1")
        self.assertNotContains(response, "PPL1-1")
        self.assertContains(response, reverse("lab:view_selected_mice_licence_protocol", args=["PPL2", 90]))
        self.assertContains(response, reverse("lab:add_litter_licence_protocol", args=["PPL2", 90]))

    def test_licence_own_protocol_still_wins_and_unknown_licence_is_404(self):
        response = self.client.get(reverse("lab:procedure_page_licence_protocol", args=["PPL1", 1]))
        self.assertEqual(response.context["selected_protocol"], self.ppl1)
        self.assertEqual(self.client.get(reverse("lab:procedure_page_licence", args=["NOPE"])).status_code, 404)

    def test_url_without_context_falls_back_to_first_licence(self):
        self.assertEqual(
            procedure_protocol_url(self.shared),
            reverse("lab:procedure_page_licence_protocol", args=[licence_references()[0], 90]),
        )
        self.assertEqual(
            procedure_protocol_url(self.shared, "PPL2"),
            reverse("lab:procedure_page_licence_protocol", args=["PPL2", 90]),
        )

    def test_summary_and_editor_work_for_shared_protocol(self):
        view_url = reverse("lab:view_selected_mice_licence_protocol", args=["PPL2", 90])
        response = self.client.get(view_url, {"selected_mouse": [self.mouse.pk]})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Any licence")
        edit_link = Markup(response.content.decode()).find("a", **{"data-mouse-summary-edit": None})[0].attrs["href"]
        self.assertEqual(
            urlsplit(edit_link).path,
            reverse("lab:edit_selected_mice_licence_protocol", args=["PPL2", 90]),
        )
        self.assertEqual(self.client.get(edit_link).status_code, 200)

    def test_animals_move_between_shared_and_licensed_protocols(self):
        # From the shared protocol to a protocol on another licence.
        view_url = reverse("lab:view_selected_mice_licence_protocol", args=["PPL1", 90])
        edit_url = reverse("lab:edit_selected_mice_licence_protocol", args=["PPL1", 90])
        result = self.client.post(edit_url, {
            "apply_bulk_edit": "1", "selected_mouse": [self.mouse.pk],
            "return_url": f"{view_url}?selected_mouse={self.mouse.pk}",
            "update_protocol": "on", "protocol": self.ppl2.pk,
        })
        self.assertEqual(result.status_code, 302)
        self.assertEqual(urlsplit(result.url).path, reverse("lab:view_selected_mice_licence_protocol", args=["PPL2", 1]))
        self.mouse.refresh_from_db()
        self.assertEqual(self.mouse.protocol, self.ppl2)

        # And back to the shared protocol, staying under the same licence.
        view_url = reverse("lab:view_selected_mice_licence_protocol", args=["PPL2", 1])
        edit_url = reverse("lab:edit_selected_mice_licence_protocol", args=["PPL2", 1])
        result = self.client.post(edit_url, {
            "apply_bulk_edit": "1", "selected_mouse": [self.mouse.pk],
            "return_url": f"{view_url}?selected_mouse={self.mouse.pk}",
            "update_protocol": "on", "protocol": self.shared.pk,
        })
        self.assertEqual(result.status_code, 302)
        self.assertEqual(urlsplit(result.url).path, reverse("lab:view_selected_mice_licence_protocol", args=["PPL2", 90]))
        self.assertEqual(parse_qs(urlsplit(result.url).query)["selected_mouse"], [self.mouse.pk])
        self.mouse.refresh_from_db()
        self.assertEqual(self.mouse.protocol, self.shared)

    def test_licence_admin_table_labels_blank_licence(self):
        response = self.client.get(reverse("lab:licence_table", args=["protocols"]))
        self.assertContains(response, "Any licence")
