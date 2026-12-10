"""People work under project licences: they can view everything but only add
or change animals on the licences they are registered on or manage."""
from datetime import timedelta
from importlib import import_module
from urllib.parse import urlencode

from django.apps import apps as django_apps
from django.contrib.auth import get_user_model
from django.contrib.messages import get_messages
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from ..forms.recordings import RecordingForm
from ..models import (
    Experiment,
    HistoryEvent,
    Mouse,
    Procedure,
    ProcedureType,
    Project,
    ProjectLicence,
    Protocol,
    RecordingType,
)
from ._access_support import grant_role
from ._licence_support import StrictLicenceMembership
from ._support import create_recording


def make_user(username, role):
    return grant_role(get_user_model().objects.create_user(username=username), role)


@override_settings(ALLOWED_HOSTS=["testserver"])
class LicencePermissionTests(StrictLicenceMembership, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager_a = make_user("manager-a", "lab_manager")
        cls.manager_b = make_user("manager-b", "lab_manager")
        cls.admin = make_user("perm-admin", "administrator")
        cls.r1 = make_user("researcher-1", "researcher")
        cls.r2 = make_user("researcher-2", "researcher")
        cls.reader = make_user("reader", "read_only")

        cls.ppl1 = ProjectLicence.objects.create(reference="PERM-1", manager=cls.manager_a)
        cls.ppl2 = ProjectLicence.objects.create(reference="PERM-2", manager=cls.manager_b)
        cls.ppl1.members.add(cls.r1)
        cls.ppl2.members.add(cls.r2)

        cls.p1 = Protocol.objects.create(licence=cls.ppl1, protocol_number=1, name="Perm surgery 1")
        cls.p2 = Protocol.objects.create(licence=cls.ppl2, protocol_number=1, name="Perm surgery 2")
        cls.shared = Protocol.objects.create(
            licence=None, protocol_number=95, name="Perm breeding", allows_regulated_procedures=False,
        )
        cls.m1 = Mouse.objects.create(mouse_id="PERM-M1", protocol=cls.p1)
        cls.m2 = Mouse.objects.create(mouse_id="PERM-M2", protocol=cls.p2)
        cls.procedure_type = ProcedureType.objects.create(name="Perm injection")
        cls.procedure = Procedure.objects.create(mouse=cls.m2, procedure_type=cls.procedure_type)

    def login(self, user):
        self.client.force_login(user)

    def error_messages(self, response):
        return [str(message) for message in get_messages(response.wsgi_request)]

    def editor_url(self, *mice):
        return reverse("lab:edit_selected_mice_all") + "?" + urlencode(
            [("selected_mouse", mouse.pk) for mouse in mice] + [("return_url", "/mice/")]
        )

    # Adding animals -------------------------------------------------------

    def test_researcher_adds_animals_only_on_own_licence_and_shared_protocols(self):
        self.login(self.r1)
        own = self.client.get(reverse("lab:add_litter_licence_protocol", args=["PERM-1", 1]))
        self.assertEqual(own.status_code, 200)
        shared = self.client.get(reverse("lab:add_litter_licence_protocol", args=["PERM-1", 95]))
        self.assertEqual(shared.status_code, 200)
        other = self.client.get(reverse("lab:add_litter_licence_protocol", args=["PERM-2", 1]))
        self.assertEqual(other.status_code, 302)
        self.assertIn("registered on", self.error_messages(other)[0])

    def test_unscoped_add_form_offers_only_workable_protocols(self):
        self.login(self.r1)
        response = self.client.get(reverse("lab:add_litter_all"))
        choices = set(response.context["form"].fields["protocol"].queryset)
        self.assertEqual(choices, {self.p1, self.shared})

    def test_procedure_page_hides_add_animals_on_other_licences(self):
        self.login(self.r1)
        own = self.client.get(reverse("lab:procedure_page_licence_protocol", args=["PERM-1", 1]))
        self.assertTrue(own.context["can_add_animals"])
        other = self.client.get(reverse("lab:procedure_page_licence_protocol", args=["PERM-2", 1]))
        self.assertEqual(other.status_code, 200)
        self.assertFalse(other.context["can_add_animals"])
        self.assertContains(other, "PERM-M2")

    def test_add_procedure_links_only_on_workable_protocols(self):
        Mouse.objects.create(mouse_id="PERM-M2-EMPTY", protocol=self.p2)
        url = reverse("lab:procedure_page_licence_protocol", args=["PERM-2", 1])
        self.login(self.r1)
        self.assertNotContains(self.client.get(url), 'class="procedure-add-link"')
        self.login(self.r2)
        self.assertContains(self.client.get(url), 'class="procedure-add-link"', count=1)

    def test_procedure_tabs_show_workable_licences_and_status(self):
        ProjectLicence.objects.filter(pk=self.ppl2.pk).update(
            expiry_date=timezone.localdate() - timedelta(days=1),
        )
        self.login(self.r1)
        response = self.client.get(reverse("lab:procedure_page_licence_protocol", args=["PERM-1", 1]))
        licences = {tab["reference"]: tab for tab in response.context["licence_tabs"]}
        self.assertTrue(licences["PERM-1"]["workable"])
        self.assertTrue(licences["PERM-1"]["active"])
        self.assertFalse(licences["PERM-2"]["workable"])
        self.assertEqual(licences["PERM-2"]["status"], "Expired")
        self.assertEqual(licences["PERM-1"]["status"], "")
        self.assertTrue(response.context["show_workable_licences"])
        self.assertContains(response, "You can add and edit animals")
        protocols = {tab["name"]: tab for tab in response.context["protocol_tabs"]}
        self.assertTrue(protocols["Perm surgery 1"]["active"])
        self.assertTrue(protocols["Perm breeding"]["any_licence"])
        self.assertFalse(protocols["Perm surgery 1"]["any_licence"])
        self.assertContains(response, 'title="Applies to every licence"')

    def test_administrators_do_not_see_the_workable_marker(self):
        self.login(self.admin)
        response = self.client.get(reverse("lab:procedure_page_licence_protocol", args=["PERM-1", 1]))
        self.assertFalse(response.context["show_workable_licences"])
        self.assertNotContains(response, "licence-dot")

    def test_user_without_licences_cannot_add_animals(self):
        newcomer = make_user("newcomer", "researcher")
        self.login(newcomer)
        response = self.client.get(reverse("lab:add_litter_all"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("not registered on any current project licence", self.error_messages(response)[0])

    # Changing animals -----------------------------------------------------

    def test_researcher_cannot_edit_delete_or_restore_other_licence_animals(self):
        self.login(self.r1)
        self.assertEqual(self.client.get(self.editor_url(self.m1)).status_code, 200)
        refused = self.client.get(self.editor_url(self.m1, self.m2))
        self.assertEqual(refused.status_code, 302)
        self.assertIn("PERM-M2", self.error_messages(refused)[0])

        self.assertEqual(self.client.get(reverse("lab:delete_mouse", args=[self.m2.pk])).status_code, 302)
        self.client.post(reverse("lab:delete_mouse", args=[self.m2.pk]), {"confirm_mouse_id": self.m2.pk})
        self.assertIsNone(Mouse.all_objects.get(pk=self.m2.pk).archived_at)

        Mouse.all_objects.filter(pk=self.m2.pk).update(archived_at=timezone.now())
        self.client.post(reverse("lab:restore_mouse", args=[self.m2.pk]))
        self.assertIsNotNone(Mouse.all_objects.get(pk=self.m2.pk).archived_at)

    def test_researcher_cannot_change_procedures_of_other_licence_animals(self):
        self.login(self.r1)
        url = reverse("lab:edit_mouse_procedure", args=[self.m2.pk, self.procedure.pk])
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.post(
            reverse("lab:cancel_mouse_procedure", args=[self.m2.pk, self.procedure.pk]),
            {"cancellation_reason": "Not mine"},
        )
        self.assertTrue(Procedure.objects.filter(pk=self.procedure.pk).exists())

    def test_animals_cannot_be_moved_onto_another_licence(self):
        self.login(self.r1)
        response = self.client.post(reverse("lab:edit_selected_mice_all"), {
            "apply_bulk_edit": "1", "selected_mouse": [self.m1.pk], "return_url": "/mice/",
            "update_protocol": "on", "protocol": self.p2.pk,
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn("protocol", response.context["form"].errors)
        self.m1.refresh_from_db()
        self.assertEqual(self.m1.protocol, self.p1)

        moved = self.client.post(reverse("lab:edit_selected_mice_all"), {
            "apply_bulk_edit": "1", "selected_mouse": [self.m1.pk], "return_url": "/mice/",
            "update_protocol": "on", "protocol": self.shared.pk,
        })
        self.assertEqual(moved.status_code, 302)
        self.m1.refresh_from_db()
        self.assertEqual(self.m1.protocol, self.shared)

    def test_summary_shows_animals_but_no_edit_link_on_other_licences(self):
        self.login(self.r1)
        url = reverse("lab:view_selected_mice_all") + f"?selected_mouse={self.m2.pk}"
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["edit_animals_url"], "")
        self.assertContains(response, "data-licence-locked")
        # The message sits in the selected-animals bar, not beside the tabs,
        # where its length squeezed the tab buttons.
        tabs_bar = response.content.decode().split('class="animal-tabs-navigation"', 1)[1].split("</div>", 1)[0]
        self.assertNotIn("data-licence-locked", tabs_bar)
        # Reports and share codes stay available.
        self.assertContains(response, "data-animal-report")
        self.assertContains(response, "data-share-animals")

    def test_people_who_cannot_add_animals_get_a_view_selected_button(self):
        def selection_button(response):
            markup = response.content.decode()
            start = markup.index('data-animal-action="selected-mice-form"')
            return markup[markup.rindex("<a", 0, start):markup.index("</a>", start)]

        # Read-only on Animals: no Add animals, and ticked rows open the summary.
        self.login(self.reader)
        response = self.client.get(reverse("lab:mice_page"))
        self.assertIn("data-animal-view-only", selection_button(response))
        self.assertIn("View selected", selection_button(response))
        self.assertNotIn("Add animals", selection_button(response))
        self.assertContains(response, f'action="{reverse("lab:view_selected_mice_all")}"')

        # A researcher on another licence's Procedures page.
        self.login(self.r1)
        response = self.client.get(reverse("lab:procedure_page_licence_protocol", kwargs={
            "licence_reference": self.ppl2.reference, "protocol_number": self.p2.protocol_number,
        }))
        self.assertIn("data-animal-view-only", selection_button(response))

        # Researchers keep Add animals on Animals and their own licence.
        response = self.client.get(reverse("lab:mice_page"))
        self.assertNotIn("data-animal-view-only", selection_button(response))
        response = self.client.get(reverse("lab:procedure_page_licence_protocol", kwargs={
            "licence_reference": self.ppl1.reference, "protocol_number": self.p1.protocol_number,
        }))
        self.assertNotIn("data-animal-view-only", selection_button(response))

    # Recordings -------------------------------------------------------------

    def experiment(self):
        kind = RecordingType.objects.create(name="Perm type", slug="perm-type")
        project = Project.objects.create(name="Perm project")
        return Experiment.objects.create(project=project, name="Perm experiment", recording_type=kind)

    def recording_form(self, user, mice, experiment=None, instance=None):
        experiment = experiment or self.experiment()
        return RecordingForm(
            data={"mice": "\n".join(mice), "recording_date": "2026-12-05", "data_paths": "", "notes": ""},
            experiment=experiment, owner=user, user=user, instance=instance,
        )

    def test_recordings_only_take_animals_from_own_licences(self):
        refused = self.recording_form(self.r1, ["PERM-M1", "PERM-M2"])
        self.assertFalse(refused.is_valid())
        self.assertIn("PERM-M2", " ".join(refused.errors["mice"]))

    def test_colleague_on_the_right_licence_can_add_the_animal(self):
        form = self.recording_form(self.r2, ["PERM-M2"])
        form.is_valid()
        self.assertNotIn("mice", form.errors)

    def test_editing_a_recording_keeps_animals_from_other_licences(self):
        experiment = self.experiment()
        recording = create_recording(
            experiment=experiment, recording_type=experiment.recording_type,
            mice=[self.m2], recording_date=timezone.localdate(),
        )
        form = self.recording_form(self.r1, ["PERM-M2", "PERM-M1"], experiment=experiment, instance=recording)
        form.is_valid()
        self.assertNotIn("mice", form.errors)

    # Inactive licences ---------------------------------------------------

    def test_inactive_or_expired_licence_is_read_only_except_for_its_manager(self):
        ProjectLicence.objects.filter(pk=self.ppl1.pk).update(active=False)
        self.login(self.r1)
        self.assertEqual(self.client.get(self.editor_url(self.m1)).status_code, 302)
        self.login(self.manager_a)
        self.assertEqual(self.client.get(self.editor_url(self.m1)).status_code, 200)

        ProjectLicence.objects.filter(pk=self.ppl1.pk).update(
            active=True, expiry_date=timezone.localdate() - timedelta(days=1),
        )
        self.login(self.r1)
        self.assertEqual(self.client.get(self.editor_url(self.m1)).status_code, 302)

    # Lab managers and administrators ---------------------------------------

    def test_lab_manager_changes_animals_only_on_their_licences(self):
        self.login(self.manager_a)
        self.assertEqual(self.client.get(self.editor_url(self.m1)).status_code, 200)
        self.assertEqual(self.client.get(self.editor_url(self.m2)).status_code, 302)
        self.ppl2.members.add(self.manager_a)
        self.assertEqual(self.client.get(self.editor_url(self.m2)).status_code, 200)

    def test_administrator_can_do_anything_and_read_only_unchanged(self):
        self.login(self.admin)
        self.assertEqual(self.client.get(self.editor_url(self.m1, self.m2)).status_code, 200)
        self.login(self.reader)
        self.assertEqual(self.client.get(self.editor_url(self.m1)).status_code, 403)

    def test_lab_manager_edits_only_their_own_licences_and_protocols(self):
        self.login(self.manager_a)
        self.assertEqual(self.client.get(reverse("lab:edit_licence_item", args=["licences", self.ppl1.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("lab:edit_licence_item", args=["licences", self.ppl2.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("lab:edit_licence_item", args=["protocols", self.p1.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("lab:edit_licence_item", args=["protocols", self.p2.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse("lab:delete_licence_item", args=["protocols", self.p2.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("lab:edit_licence_item", args=["protocols", self.shared.pk])).status_code, 200)

        table = self.client.get(reverse("lab:licence_table", args=["licences"]))
        rows = {row["record"].pk: row["can_edit"] for row in table.context["rows"]}
        self.assertEqual((rows[self.ppl1.pk], rows[self.ppl2.pk]), (True, False))

    def test_lab_manager_cannot_put_a_protocol_on_another_licence(self):
        self.login(self.manager_a)
        response = self.client.post(reverse("lab:edit_licence_item", args=["protocols", self.p1.pk]), {
            "licence": self.ppl2.pk, "protocol_number": 1, "name": "Moved", "allows_regulated_procedures": "on",
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn("licence", response.context["form"].errors)

    def test_lab_manager_shared_protocols_cannot_allow_regulated_procedures(self):
        self.login(self.manager_a)
        refused = self.client.post(reverse("lab:add_licence_item", args=["protocols"]), {
            "licence": "", "protocol_number": 96, "name": "Holding", "allows_regulated_procedures": "on",
        })
        self.assertEqual(refused.status_code, 200)
        self.assertIn("licence", refused.context["form"].errors)
        created = self.client.post(reverse("lab:add_licence_item", args=["protocols"]), {
            "licence": "", "protocol_number": 96, "name": "Holding",
        })
        self.assertEqual(created.status_code, 302)
        self.assertTrue(Protocol.objects.filter(licence__isnull=True, protocol_number=96).exists())

    def test_lab_manager_new_licence_is_managed_by_them(self):
        self.login(self.manager_a)
        self.client.post(reverse("lab:add_licence_item", args=["licences"]), {
            "reference": "PERM-NEW", "title": "", "expiry_date": "", "active": "on",
            "manager": self.manager_b.pk,
        })
        self.assertEqual(ProjectLicence.objects.get(reference="PERM-NEW").manager, self.manager_a)

    def test_licence_page_manages_members(self):
        self.login(self.manager_a)
        self.client.post(reverse("lab:edit_licence_item", args=["licences", self.ppl1.pk]), {
            "reference": "PERM-1", "title": "", "expiry_date": "", "active": "on",
            "members": [self.r1.pk, self.r2.pk],
        })
        self.assertEqual(set(self.ppl1.members.all()), {self.r1, self.r2})

    # User access --------------------------------------------------------------

    def user_access_post(self, user, licences):
        return self.client.post(reverse("lab:edit_user_access", args=[user.pk]), {
            "username": user.username, "is_active": "on", "role": "researcher", "password": "",
            "can_use_services": "on", "project_licences": [licence.pk for licence in licences],
        })

    def test_lab_manager_assigns_only_their_licences_in_user_access(self):
        self.login(self.manager_a)
        form = self.client.get(reverse("lab:edit_user_access", args=[self.r2.pk])).context["form"]
        html = str(form["project_licences"])
        self.assertIn("PERM-1", html)
        self.assertIn("PERM-2", html)

        # Adds PPL1; PPL2 is not submitted (disabled) and must be kept.
        response = self.user_access_post(self.r2, [self.ppl1])
        self.assertEqual(response.status_code, 302)
        self.assertEqual(set(self.r2.project_licences.all()), {self.ppl1, self.ppl2})

        # Submitting a licence they do not manage changes nothing.
        self.user_access_post(self.r1, [self.ppl1, self.ppl2])
        self.assertEqual(set(self.r1.project_licences.all()), {self.ppl1})

        # Removing works on licences they manage.
        self.user_access_post(self.r2, [])
        self.assertEqual(set(self.r2.project_licences.all()), {self.ppl2})

        event = HistoryEvent.objects.filter(record_type="user-access", record_id=str(self.r2.pk)).latest("pk")
        self.assertEqual(event.before["project_licences"], ["PERM-1", "PERM-2"])
        self.assertEqual(event.after["project_licences"], ["PERM-2"])

    def test_users_page_and_user_settings_show_licences(self):
        self.login(self.manager_a)
        self.assertContains(self.client.get(reverse("lab:users_page")), "Licences: PERM-1")
        self.login(self.r1)
        response = self.client.get(reverse("lab:user_settings"))
        self.assertContains(response, "data-user-licences")
        self.assertContains(response, "PERM-1")


class LicenceRolloutMigrationTests(StrictLicenceMembership, TestCase):
    def test_existing_researchers_are_registered_on_every_licence(self):
        researcher = make_user("rollout-researcher", "researcher")
        manager = make_user("rollout-manager", "lab_manager")
        reader = make_user("rollout-reader", "read_only")
        inactive = make_user("rollout-inactive", "researcher")
        inactive.is_active = False
        inactive.save()
        first = ProjectLicence.objects.create(reference="ROLL-1")
        second = ProjectLicence.objects.create(reference="ROLL-2")

        migration = import_module("lab.migrations.0098_register_researchers_on_licences")
        migration.register_researchers(django_apps, None)
        migration.register_researchers(django_apps, None)  # safe to run twice

        for licence in (first, second):
            members = set(licence.members.all())
            self.assertIn(researcher, members)
            self.assertIn(manager, members)
            self.assertNotIn(reader, members)
            self.assertNotIn(inactive, members)
