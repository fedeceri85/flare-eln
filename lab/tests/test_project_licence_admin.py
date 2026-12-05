"""Settings > Project licence admin: protocols, species and procedure types."""
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from ..models import Mouse, MouseLine, Procedure, ProcedureType, Protocol, Species
from ._support import grant_role


@override_settings(ALLOWED_HOSTS=["testserver"])
class ProjectLicenceAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.manager = User.objects.create_user(username="licence-manager")
        grant_role(cls.manager, "lab_manager")
        cls.administrator = User.objects.create_user(username="licence-administrator")
        grant_role(cls.administrator, "administrator")
        cls.researcher = User.objects.create_user(username="licence-researcher")
        grant_role(cls.researcher, "researcher")
        cls.read_only = User.objects.create_user(username="licence-read-only")
        cls.protocol = Protocol.objects.create(licence_reference="PPL1", protocol_number=3, name="Breeding")
        # Lab Managers edit protocols only on licences they manage.
        cls.protocol.licence.manager = cls.manager
        cls.protocol.licence.save()
        cls.species = Species.objects.create(name="Licence species")
        cls.procedure_type = ProcedureType.objects.create(name="Licence injection")

    def setUp(self):
        self.client.force_login(self.manager)

    def routes(self):
        return [
            reverse("lab:project_licence_admin"),
            *[reverse("lab:licence_table", args=[kind]) for kind in ("protocols", "species", "procedure-types")],
            reverse("lab:add_licence_item", args=["protocols"]),
            reverse("lab:edit_licence_item", args=["species", self.species.pk]),
            reverse("lab:delete_licence_item", args=["procedure-types", self.procedure_type.pk]),
        ]

    def test_lab_managers_and_above_see_the_card_and_pages(self):
        for user in (self.manager, self.administrator):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                self.assertContains(self.client.get(reverse("lab:settings_page")), reverse("lab:project_licence_admin"))
                for url in self.routes():
                    self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_researchers_and_read_only_users_are_refused(self):
        for user in (self.researcher, self.read_only):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                self.assertNotContains(self.client.get(reverse("lab:settings_page")), reverse("lab:project_licence_admin"))
                for url in self.routes():
                    self.assertEqual(self.client.get(url).status_code, 403, url)
                response = self.client.post(reverse("lab:add_licence_item", args=["species"]), {"name": "Sneaky", "active": "on"})
                self.assertEqual(response.status_code, 403)
                self.assertFalse(Species.objects.filter(name="Sneaky").exists())

    def test_hub_links_to_the_three_tables(self):
        response = self.client.get(reverse("lab:project_licence_admin"))
        for kind in ("licences", "protocols", "species", "procedure-types"):
            self.assertContains(response, reverse("lab:licence_table", args=[kind]))

    def test_tables_list_records_with_usage(self):
        Mouse.objects.create(mouse_id="LICENCE-MOUSE", protocol=self.protocol)
        response = self.client.get(reverse("lab:licence_table", args=["protocols"]))
        self.assertContains(response, "PPL1")
        self.assertContains(response, "Breeding")
        self.assertContains(response, "1 animal<")
        self.assertContains(response, reverse("lab:edit_licence_item", args=["protocols", self.protocol.pk]))
        self.assertContains(response, 'href="%s"' % reverse("lab:project_licence_admin"))  # breadcrumb
        self.assertContains(self.client.get(reverse("lab:licence_table", args=["procedure-types"])), "0 procedure records")

    def test_add_and_edit_each_kind(self):
        response = self.client.post(reverse("lab:add_licence_item", args=["protocols"]), {
            "licence": self.protocol.licence_id, "protocol_number": 4, "name": "Surgery",
            "max_severity": "", "allows_regulated_procedures": "on",
        })
        self.assertRedirects(response, reverse("lab:licence_table", args=["protocols"]), fetch_redirect_response=False)
        self.assertTrue(Protocol.objects.filter(licence__reference="PPL1", protocol_number=4, name="Surgery").exists())

        self.client.post(reverse("lab:edit_licence_item", args=["species", self.species.pk]), {"name": "Renamed species"})
        self.species.refresh_from_db()
        self.assertEqual((self.species.name, self.species.active), ("Renamed species", False))

        self.client.post(reverse("lab:add_licence_item", args=["procedure-types"]), {"name": "Perfusion", "description": "Terminal"})
        self.assertTrue(ProcedureType.objects.filter(name="Perfusion", description="Terminal").exists())

    def test_duplicate_licence_and_protocol_number_is_a_form_error(self):
        response = self.client.post(reverse("lab:add_licence_item", args=["protocols"]), {
            "licence": self.protocol.licence_id, "protocol_number": 3, "name": "Duplicate",
            "allows_regulated_procedures": "on",
        })
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)
        self.assertEqual(Protocol.objects.filter(licence__reference="PPL1", protocol_number=3).count(), 1)

    def test_regulated_procedures_cannot_be_turned_off_while_procedures_exist(self):
        mouse = Mouse.objects.create(mouse_id="LICENCE-PROC", protocol=self.protocol)
        Procedure.objects.create(mouse=mouse, procedure_type=self.procedure_type)
        url = reverse("lab:edit_licence_item", args=["protocols", self.protocol.pk])
        response = self.client.post(url, {"licence": self.protocol.licence_id, "protocol_number": 3, "name": "Breeding"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("allows_regulated_procedures", response.context["form"].errors)
        self.protocol.refresh_from_db()
        self.assertTrue(self.protocol.allows_regulated_procedures)

    def test_delete_unused_entries_and_refuse_used_ones(self):
        unused = Species.objects.create(name="Unused species")
        response = self.client.post(reverse("lab:delete_licence_item", args=["species", unused.pk]))
        self.assertRedirects(response, reverse("lab:licence_table", args=["species"]), fetch_redirect_response=False)
        self.assertFalse(Species.objects.filter(pk=unused.pk).exists())

        MouseLine.objects.create(species=self.species, name="Licence line")
        response = self.client.post(reverse("lab:delete_licence_item", args=["species", self.species.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Uncheck Active to retire it instead.")
        self.assertTrue(Species.objects.filter(pk=self.species.pk).exists())

        Mouse.objects.create(mouse_id="LICENCE-KEEP", protocol=self.protocol)
        response = self.client.post(reverse("lab:delete_licence_item", args=["protocols", self.protocol.pk]))
        self.assertContains(response, "Move them to another protocol")
        self.assertTrue(Protocol.objects.filter(pk=self.protocol.pk).exists())

    def test_unknown_table_is_not_found(self):
        self.assertEqual(self.client.get(reverse("lab:licence_table", args=["crossings"])).status_code, 404)

    def test_models_are_no_longer_in_django_admin(self):
        for model in (Protocol, Species, ProcedureType):
            self.assertFalse(admin.site.is_registered(model), model.__name__)
