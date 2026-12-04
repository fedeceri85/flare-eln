from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from ..models import Mouse, ProcedureType, Protocol, WorkspaceSettings
from ._support import grant_role


@override_settings(ALLOWED_HOSTS=["testserver"])
class VisualisationSettingsTests(TestCase):
    """Settings card + form behaviour for the DOB-separation toggle."""

    def setUp(self):
        self.staff = get_user_model().objects.create_user(username="vis-admin")
        grant_role(self.staff, "administrator")
        self.user = get_user_model().objects.create_user(username="vis-user")

    def url(self, route):
        return reverse(f"lab:{route}")

    def test_visualisation_card_is_staff_only(self):
        self.client.force_login(self.staff)
        self.assertContains(self.client.get(self.url("settings_page")), self.url("visualisation_settings"))
        self.client.force_login(self.user)
        self.assertNotContains(self.client.get(self.url("settings_page")), self.url("visualisation_settings"))

    def test_visualisation_page_rejects_non_staff(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(self.url("visualisation_settings")).status_code, 403)
        self.assertEqual(self.client.post(self.url("visualisation_settings"), {"separate_animals_by_dob": "on"}).status_code, 403)
        self.assertFalse(WorkspaceSettings.singleton().separate_animals_by_dob)

    def test_visualisation_page_renders_checkbox_default_off(self):
        self.client.force_login(self.staff)
        response = self.client.get(self.url("visualisation_settings"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Visually separated animals in Procedure tables")
        self.assertFalse(WorkspaceSettings.singleton().separate_animals_by_dob)

    def test_toggle_on_and_off_persists_singleton(self):
        self.client.force_login(self.staff)
        response = self.client.post(self.url("visualisation_settings"), {"separate_animals_by_dob": "on"})
        self.assertRedirects(response, self.url("settings_page"))
        self.assertTrue(WorkspaceSettings.singleton().separate_animals_by_dob)
        response = self.client.post(self.url("visualisation_settings"), {})
        self.assertRedirects(response, self.url("settings_page"))
        self.assertFalse(WorkspaceSettings.singleton().separate_animals_by_dob)


@override_settings(ALLOWED_HOSTS=["testserver"])
class ProcedureDobColoringTests(TestCase):
    """Procedure-table rows are tinted by DOB only when enabled and date-sorted."""

    def setUp(self):
        self.user = get_user_model().objects.create_user(username="dob-user")
        self.client.force_login(self.user)
        self.protocol = Protocol.objects.create(protocol_number=501, licence_reference="licence-x", name="Protocol 501")
        self.procedure_type = ProcedureType.objects.create(name="Tattooing")
        # A and C share a DOB; B differs; NONE has no DOB.
        self.mouse_a = Mouse.objects.create(mouse_id="DOB-A", protocol=self.protocol, date_of_birth=date(2025, 1, 1))
        self.mouse_c = Mouse.objects.create(mouse_id="DOB-C", protocol=self.protocol, date_of_birth=date(2025, 1, 1))
        self.mouse_b = Mouse.objects.create(mouse_id="DOB-B", protocol=self.protocol, date_of_birth=date(2025, 2, 2))
        self.mouse_no_dob = Mouse.objects.create(mouse_id="DOB-NONE", protocol=self.protocol)

    def page_url(self):
        return reverse("lab:procedure_page_licence_protocol", kwargs={
            "licence_reference": self.protocol.licence_reference,
            "protocol_number": self.protocol.protocol_number,
        })

    def set_setting(self, value):
        instance = WorkspaceSettings.singleton()
        instance.separate_animals_by_dob = value
        instance.save()

    def mouse_classes(self, response):
        mapping = {}
        for row in response.context["table"]["rows"]:
            id_cell = next(cell for cell in row["cells"] if cell.get("class") == "mouse-id-cell")
            mapping[id_cell["value"]] = row.get("class")
        return mapping

    def test_applies_classes_when_enabled_and_sorted_by_date_added(self):
        self.set_setting(True)
        response = self.client.get(self.page_url() + "?sort=date_added")
        self.assertEqual(response.status_code, 200)
        classes = self.mouse_classes(response)
        self.assertEqual(classes["DOB-NONE"], None)
        self.assertIsNotNone(classes["DOB-A"])
        self.assertEqual(classes["DOB-A"], classes["DOB-C"])
        self.assertNotEqual(classes["DOB-A"], classes["DOB-B"])

    def test_applies_classes_when_sorted_by_date_of_birth(self):
        self.set_setting(True)
        response = self.client.get(self.page_url() + "?sort=date_of_birth")
        self.assertEqual(response.status_code, 200)
        classes = self.mouse_classes(response)
        self.assertIsNotNone(classes["DOB-A"])
        self.assertEqual(classes["DOB-A"], classes["DOB-C"])
        self.assertEqual(classes["DOB-NONE"], None)

    def test_no_classes_when_disabled(self):
        self.set_setting(False)
        response = self.client.get(self.page_url() + "?sort=date_added")
        classes = self.mouse_classes(response)
        for mouse_id in ("DOB-A", "DOB-B", "DOB-C", "DOB-NONE"):
            self.assertIsNone(classes[mouse_id])

    def test_no_classes_when_sorted_by_non_date_field(self):
        self.set_setting(True)
        response = self.client.get(self.page_url() + "?sort=mouse_id")
        classes = self.mouse_classes(response)
        for mouse_id in ("DOB-A", "DOB-B", "DOB-C", "DOB-NONE"):
            self.assertIsNone(classes[mouse_id])
