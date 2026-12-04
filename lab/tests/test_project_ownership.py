from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from ..access import can_manage_project_members
from ..models import Project
from ._access_support import grant_role


@override_settings(ALLOWED_HOSTS=["testserver"])
class ProjectOwnershipTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.alice = grant_role(User.objects.create_user(username="alice"), "researcher")
        self.bob = grant_role(User.objects.create_user(username="bob"), "researcher")
        self.carol = grant_role(User.objects.create_user(username="carol"), "researcher")
        self.manager = grant_role(User.objects.create_user(username="manager"), "lab_manager")
        self.orphan = Project.objects.create(name="Legacy project")

    def post(self, user, project, members, **extra):
        self.client.force_login(user)
        data = {
            "return_url": reverse("lab:projects_page"),
            "name": project.name,
            "active": "on",
            "members": [member.pk for member in members],
            **extra,
        }
        return self.client.post(reverse("lab:edit_project", args=[project.pk]), data)

    def refresh(self, project):
        project.refresh_from_db()
        return project

    def test_new_project_is_owned_by_its_creator(self):
        project = Project.objects.create(name="Fresh", created_by=self.alice)
        self.assertEqual(project.owner, self.alice)

    def test_researcher_who_saves_ownerless_members_becomes_owner_and_keeps_control(self):
        response = self.post(self.alice, self.orphan, [self.alice])
        self.assertEqual(response.status_code, 302)
        project = self.refresh(self.orphan)
        self.assertEqual(project.owner, self.alice)
        self.assertIsNone(project.created_by)
        self.assertTrue(can_manage_project_members(self.alice, project))

        response = self.post(self.alice, project, [self.alice, self.bob], owner=self.alice.pk)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(set(project.members.all()), {self.alice, self.bob})
        self.assertFalse(can_manage_project_members(self.bob, self.refresh(project)))

    def test_editing_details_without_members_does_not_claim(self):
        response = self.post(self.alice, self.orphan, [], description="Notes")
        self.assertEqual(response.status_code, 302)
        self.assertIsNone(self.refresh(self.orphan).owner)

    def test_omitting_owner_field_keeps_current_owner(self):
        project = Project.objects.create(name="Owned", created_by=self.alice)
        project.members.add(self.alice, self.bob)
        response = self.post(self.manager, project, [self.alice, self.bob])
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.refresh(project).owner, self.alice)

    def test_claiming_researcher_is_always_kept_as_member(self):
        self.post(self.alice, self.orphan, [self.bob])
        project = self.refresh(self.orphan)
        self.assertEqual(project.owner, self.alice)
        self.assertEqual(set(project.members.all()), {self.alice, self.bob})

    def test_outsider_cannot_claim_ownerless_project_that_has_members(self):
        self.orphan.members.add(self.bob)
        self.assertFalse(can_manage_project_members(self.carol, self.orphan))
        self.assertTrue(can_manage_project_members(self.bob, self.orphan))

    def test_owner_cannot_leave_without_handing_over(self):
        project = Project.objects.create(name="Owned", created_by=self.alice)
        project.members.add(self.alice, self.bob)
        response = self.post(self.alice, project, [self.bob], owner=self.alice.pk)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Choose another member as owner", str(response.context["form"].errors["owner"]))
        self.assertIn(self.alice, project.members.all())

        response = self.post(self.alice, project, [self.alice, self.bob], owner="")
        self.assertEqual(response.status_code, 200)
        self.assertIn("owner", response.context["form"].errors)
        self.assertEqual(self.refresh(project).owner, self.alice)

    def test_owner_hands_over_then_leaves(self):
        project = Project.objects.create(name="Owned", created_by=self.alice)
        project.members.add(self.alice, self.bob)
        response = self.post(self.alice, project, [self.bob], owner=self.bob.pk)
        self.assertEqual(response.status_code, 302)
        project = self.refresh(project)
        self.assertEqual(project.owner, self.bob)
        self.assertEqual(project.created_by, self.alice)
        self.assertEqual(set(project.members.all()), {self.bob})
        self.assertFalse(can_manage_project_members(self.alice, project))

    def test_member_who_is_not_owner_gets_no_owner_field(self):
        project = Project.objects.create(name="Owned", created_by=self.alice)
        project.members.add(self.alice, self.bob)
        self.client.force_login(self.bob)
        response = self.client.get(reverse("lab:edit_project", args=[project.pk]))
        self.assertNotIn("members", response.context["form"].fields)
        self.assertNotIn("owner", response.context["form"].fields)

    def test_lab_manager_sets_owner_on_ownerless_project(self):
        response = self.post(self.manager, self.orphan, [self.bob], owner=self.bob.pk)
        self.assertEqual(response.status_code, 302)
        project = self.refresh(self.orphan)
        self.assertEqual(project.owner, self.bob)
        self.assertTrue(can_manage_project_members(self.bob, project))

    def test_lab_manager_saving_without_owner_leaves_project_ownerless(self):
        response = self.post(self.manager, self.orphan, [self.bob])
        self.assertEqual(response.status_code, 302)
        project = self.refresh(self.orphan)
        self.assertIsNone(project.owner)
        self.assertEqual(set(project.members.all()), {self.bob})

    def test_lab_manager_removing_owner_must_choose_new_owner_or_none(self):
        project = Project.objects.create(name="Owned", created_by=self.alice)
        project.members.add(self.alice, self.bob)
        response = self.post(self.manager, project, [self.bob], owner=self.alice.pk)
        self.assertEqual(response.status_code, 200)
        self.assertIn("No owner", str(response.context["form"].errors["owner"]))

        response = self.post(self.manager, project, [self.bob], owner="")
        self.assertEqual(response.status_code, 302)
        project = self.refresh(project)
        self.assertIsNone(project.owner)
        self.assertEqual(set(project.members.all()), {self.bob})
        # Ownerless again: the remaining member can claim it.
        self.assertTrue(can_manage_project_members(self.bob, project))

    def test_owner_change_is_recorded_in_history(self):
        from ..models import HistoryEvent
        project = Project.objects.create(name="Owned", created_by=self.alice)
        project.members.add(self.alice, self.bob)
        self.post(self.alice, project, [self.alice, self.bob], owner=self.bob.pk)
        event = HistoryEvent.objects.filter(record_type="project", record_id=str(project.pk)).latest("pk")
        self.assertEqual(event.changes["owner"], {"from": self.alice.pk, "to": self.bob.pk})

    def test_project_owner_manages_experiment_members(self):
        from ..access import can_manage_experiment_members
        from ..models import Experiment, RecordingType
        kind = RecordingType.objects.create(name="Owner type", slug="owner-type")
        project = Project.objects.create(name="Owned", created_by=self.alice)
        project.owner = self.bob
        project.save()
        experiment = Experiment.objects.create(project=project, name="Exp", recording_type=kind)
        self.assertTrue(can_manage_experiment_members(self.bob, experiment))
        self.assertFalse(can_manage_experiment_members(self.alice, experiment))

    def test_member_and_owner_fields_render_as_searchable_pickers(self):
        project = Project.objects.create(name="Owned", created_by=self.alice)
        project.members.add(self.alice)
        self.client.force_login(self.manager)
        response = self.client.get(reverse("lab:edit_project", args=[project.pk]))
        self.assertContains(response, 'data-user-picker="multiple"')
        self.assertContains(response, 'data-user-picker="single"')
        self.assertContains(response, "lab/user_picker.js")
        form = response.context["form"]
        owner_html = str(form["owner"])
        self.assertIn('<option value="">No owner</option>', owner_html)
        self.assertIn("data-bg=", owner_html)
