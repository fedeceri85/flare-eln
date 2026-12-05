"""Project licences are records that protocols point to, not free text."""
from django.contrib.auth import get_user_model
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse

from ..models import ProjectLicence, Protocol
from ._support import grant_role


class ProjectLicenceMigrationTests(TransactionTestCase):
    def test_references_become_licences_and_blank_stays_licence_independent(self):
        executor = MigrationExecutor(connection)
        latest = executor.loader.graph.leaf_nodes()
        self.addCleanup(lambda: MigrationExecutor(connection).migrate(latest))
        previous = [("lab", "0093_protocol_licence_optional")]
        target = [("lab", "0096_remove_protocol_licence_reference")]
        executor.migrate(previous)
        apps = executor.loader.project_state(previous).apps
        OldProtocol = apps.get_model("lab", "Protocol")
        OldProtocol.objects.all().delete()
        first = OldProtocol.objects.create(licence_reference="MIG-1", protocol_number=1, name="One")
        second = OldProtocol.objects.create(licence_reference="MIG-1", protocol_number=2, name="Two")
        other = OldProtocol.objects.create(licence_reference="MIG-2", protocol_number=1, name="Other")
        shared = OldProtocol.objects.create(
            licence_reference="", protocol_number=90, name="Shared", allows_regulated_procedures=False,
        )

        executor = MigrationExecutor(connection)
        executor.migrate(target)
        apps = executor.loader.project_state(target).apps
        NewProtocol = apps.get_model("lab", "Protocol")
        NewLicence = apps.get_model("lab", "ProjectLicence")

        self.assertEqual(sorted(NewLicence.objects.values_list("reference", flat=True)), ["MIG-1", "MIG-2"])
        references = dict(NewProtocol.objects.values_list("pk", "licence__reference"))
        self.assertEqual(references[first.pk], "MIG-1")
        self.assertEqual(references[second.pk], "MIG-1")
        self.assertEqual(references[other.pk], "MIG-2")
        self.assertIsNone(references[shared.pk])


@override_settings(ALLOWED_HOSTS=["testserver"])
class ProjectLicenceAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.manager = User.objects.create_user(username="licence-model-manager")
        grant_role(cls.manager, "lab_manager")
        cls.administrator = User.objects.create_user(username="licence-model-admin")
        grant_role(cls.administrator, "administrator")
        cls.protocol = Protocol.objects.create(licence_reference="PPL-A", protocol_number=1, name="Surgery A")
        cls.licence = cls.protocol.licence
        # Lab Managers edit only the licences they manage.
        cls.licence.manager = cls.manager
        cls.licence.save()

    def setUp(self):
        self.client.force_login(self.manager)

    def test_create_licence_resolves_reference(self):
        self.assertEqual(self.licence.reference, "PPL-A")
        self.assertEqual(self.protocol.licence_reference, "PPL-A")
        shared = Protocol.objects.create(
            licence_reference="", protocol_number=90, name="Shared", allows_regulated_procedures=False,
        )
        self.assertIsNone(shared.licence)
        self.assertEqual(shared.licence_label, "Any licence")

    def test_licences_table_lists_usage_and_manager(self):
        response = self.client.get(reverse("lab:licence_table", args=["licences"]))
        self.assertContains(response, "PPL-A")
        self.assertContains(response, "1 protocol<")
        self.assertContains(response, "licence-model-manager")

    def test_renaming_a_licence_moves_its_procedure_pages(self):
        response = self.client.post(reverse("lab:edit_licence_item", args=["licences", self.licence.pk]), {
            "reference": "PPL-RENAMED", "title": "", "expiry_date": "", "active": "on",
        })
        self.assertEqual(response.status_code, 302)
        self.protocol.refresh_from_db()
        self.assertEqual(self.protocol.licence_reference, "PPL-RENAMED")
        page = self.client.get(reverse("lab:procedure_page_licence_protocol", args=["PPL-RENAMED", 1]))
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.context["selected_protocol"], self.protocol)
        old = self.client.get(reverse("lab:procedure_page_licence_protocol", args=["PPL-A", 1]))
        self.assertEqual(old.status_code, 404)

    def test_licence_in_use_cannot_be_deleted(self):
        response = self.client.post(reverse("lab:delete_licence_item", args=["licences", self.licence.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Mark it inactive instead")
        self.assertTrue(ProjectLicence.objects.filter(pk=self.licence.pk).exists())

        unused = ProjectLicence.objects.create(reference="PPL-UNUSED", manager=self.manager)
        response = self.client.post(reverse("lab:delete_licence_item", args=["licences", unused.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(ProjectLicence.objects.filter(pk=unused.pk).exists())

    def test_only_administrators_choose_the_manager(self):
        other = get_user_model().objects.create_user(username="licence-model-other")
        grant_role(other, "lab_manager")
        url = reverse("lab:edit_licence_item", args=["licences", self.licence.pk])
        data = {"reference": "PPL-A", "title": "", "expiry_date": "", "active": "on", "manager": other.pk}
        self.client.post(url, data)
        self.licence.refresh_from_db()
        self.assertEqual(self.licence.manager, self.manager)

        self.client.force_login(self.administrator)
        self.client.post(url, data)
        self.licence.refresh_from_db()
        self.assertEqual(self.licence.manager, other)

    def test_expiry_date_is_kept_when_editing(self):
        url = reverse("lab:edit_licence_item", args=["licences", self.licence.pk])
        self.client.post(url, {"reference": "PPL-A", "title": "", "expiry_date": "2030-01-31", "active": "on"})
        response = self.client.get(url)
        self.assertContains(response, 'value="2030-01-31"')

    def test_protocol_form_offers_licences_and_any_licence(self):
        response = self.client.get(reverse("lab:edit_licence_item", args=["protocols", self.protocol.pk]))
        self.assertContains(response, "Any licence (no regulated procedures)")
        self.assertContains(response, f'value="{self.licence.pk}" selected')


    def test_licence_settings_show_names_without_login(self):
        named = get_user_model().objects.create_user(username="ada-login", first_name="Ada", last_name="Lovelace")
        grant_role(named, "lab_manager")
        self.client.force_login(self.administrator)
        response = self.client.get(reverse("lab:edit_licence_item", args=["licences", self.licence.pk]))
        self.assertContains(response, ">Ada Lovelace<")
        self.assertNotContains(response, "ada-login")
        # Without a name, the login is the fallback.
        self.assertContains(response, ">licence-model-manager<")
