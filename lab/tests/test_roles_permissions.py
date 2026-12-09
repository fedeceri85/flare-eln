from datetime import date
from importlib import import_module

from django.apps import apps as django_apps
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from ..access import (
    can_manage_lines_crossings,
    can_manage_project_members,
    can_modify_experiment,
    can_modify_project,
    can_use_ai,
    can_use_services,
)
from ..models import Experiment, HistoryEvent, Mouse, Project, Protocol, Recording, RecordingType
from ._access_support import grant_capability, grant_role


@override_settings(ALLOWED_HOSTS=["testserver"])
class ObjectPermissionTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.owner = grant_role(User.objects.create_user(username="project-owner"), "researcher")
        self.project_member = grant_role(User.objects.create_user(username="project-member"), "researcher")
        self.experiment_member = grant_role(User.objects.create_user(username="experiment-member"), "researcher")
        self.outsider = grant_role(User.objects.create_user(username="outsider"), "researcher")
        self.manager = grant_role(User.objects.create_user(username="manager"), "lab_manager")
        self.staff_only = grant_role(
            User.objects.create_user(username="staff-only", is_staff=True), "researcher"
        )
        self.kind = RecordingType.objects.create(name="Roles type", slug="roles-type")
        self.project = Project.objects.create(name="Membership project", created_by=self.owner)
        self.project.members.set([self.owner, self.project_member])
        self.experiment = Experiment.objects.create(
            project=self.project,
            name="Membership experiment",
            recording_type=self.kind,
            created_by=self.owner,
        )
        self.experiment.members.set([self.owner, self.experiment_member])
        self.recording = Recording.objects.create(
            experiment=self.experiment,
            recording_type=self.kind,
            owner=self.outsider,
            recording_date=date(2026, 12, 1),
        )
        self.edit_url = reverse(
            "lab:edit_recording",
            args=[self.project.pk, self.experiment.pk, self.recording.pk],
        )

    def test_effective_members_and_manager_override_ignore_recording_owner(self):
        for user in (self.owner, self.project_member, self.experiment_member, self.manager):
            with self.subTest(user=user.username):
                self.assertTrue(can_modify_experiment(user, self.experiment))
                self.client.force_login(user)
                self.assertEqual(self.client.get(self.edit_url).status_code, 200)

        for user in (self.outsider, self.staff_only):
            with self.subTest(user=user.username):
                self.assertFalse(can_modify_experiment(user, self.experiment))
                self.client.force_login(user)
                self.assertEqual(self.client.get(self.edit_url).status_code, 403)

    def test_project_removal_keeps_explicit_experiment_access(self):
        self.experiment.members.add(self.project_member)
        self.project.members.remove(self.project_member)
        self.assertFalse(can_modify_project(self.project_member, self.project))
        self.assertTrue(can_modify_experiment(self.project_member, self.experiment))

    def test_researchers_can_write_services_without_membership_but_viewers_cannot(self):
        services = Project.objects.get(is_service=True)
        service_experiment = services.experiments.filter(recording_type__isnull=False).first()
        add_url = reverse(
            "lab:add_recording", args=[services.pk, service_experiment.pk],
        )
        grant_capability(self.outsider, "lab.use_services")
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(add_url).status_code, 200)
        self.assertTrue(can_modify_project(self.outsider, services))
        self.assertTrue(can_modify_experiment(self.outsider, service_experiment))

        viewer = grant_role(
            get_user_model().objects.create_user(username="service-viewer"),
            "read_only",
        )
        grant_capability(viewer, "lab.use_services")
        self.client.force_login(viewer)
        self.assertEqual(self.client.get(reverse("lab:services_page")).status_code, 200)
        self.assertEqual(self.client.get(add_url).status_code, 403)
        self.assertFalse(can_modify_experiment(viewer, service_experiment))

    def test_services_permission_gates_changes_but_not_viewing(self):
        services = Project.objects.get(is_service=True)
        service_experiment = services.experiments.filter(recording_type__isnull=False).first()
        researcher = grant_role(
            get_user_model().objects.create_user(username="no-services"), "researcher",
        )
        service_experiment.members.add(researcher)
        self.assertFalse(can_use_services(researcher))
        self.assertFalse(can_modify_project(researcher, services))
        self.assertFalse(can_modify_experiment(researcher, service_experiment))
        self.client.force_login(researcher)
        # Everyone can view Services; only the permission allows changes.
        for url in (
            reverse("lab:services_page"),
            reverse("lab:recordings_page", args=[services.pk, service_experiment.pk]),
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(
            self.client.get(
                reverse("lab:add_recording", args=[services.pk, service_experiment.pk])
            ).status_code,
            403,
        )
        self.assertContains(self.client.get(reverse("lab:home")), reverse("lab:services_page"))

        viewer = grant_role(
            get_user_model().objects.create_user(username="services-reader"), "read_only",
        )
        grant_capability(viewer, "lab.use_services")
        self.assertFalse(can_use_services(viewer))
        self.client.force_login(viewer)
        self.assertEqual(self.client.get(reverse("lab:services_page")).status_code, 200)

        manager = grant_role(
            get_user_model().objects.create_user(username="services-manager"), "lab_manager",
        )
        self.assertTrue(can_use_services(manager))

    def test_service_project_has_no_member_management(self):
        services = Project.objects.get(is_service=True)
        manager = grant_role(
            get_user_model().objects.create_user(username="members-manager"), "lab_manager",
        )
        self.assertFalse(can_manage_project_members(manager, services))
        self.client.force_login(manager)
        response = self.client.get(reverse("lab:services_page"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Manage members")
        self.assertEqual(
            self.client.get(reverse("lab:edit_project_members", args=[services.pk])).status_code,
            403,
        )

    def test_role_seeding_does_not_assign_researchers_to_existing_projects(self):
        User = get_user_model()
        researcher = User.objects.create_user(username="seeded-researcher")
        legacy_project = Project.objects.create(name="Unassigned legacy project")

        migration = import_module("lab.migrations.0084_roles_and_membership")
        migration.seed_roles(django_apps, None)

        self.assertTrue(researcher.groups.filter(name="Researchers").exists())
        self.assertFalse(legacy_project.members.filter(pk=researcher.pk).exists())

    def test_corrective_migration_clears_only_legacy_project_memberships(self):
        legacy_project = Project.objects.create(name="Previously assigned legacy project")
        legacy_project.members.add(self.outsider)
        owned_project = Project.objects.create(name="Owned project", created_by=self.owner)
        owned_project.members.add(self.owner)

        migration = import_module("lab.migrations.0089_clear_legacy_project_members")
        migration.clear_legacy_project_members(django_apps, None)

        self.assertFalse(legacy_project.members.exists())
        self.assertEqual(list(owned_project.members.all()), [self.owner])


@override_settings(ALLOWED_HOSTS=["testserver"])
class ReadOnlyPermissionTests(TestCase):
    def setUp(self):
        self.viewer = grant_role(
            get_user_model().objects.create_user(username="viewer", password="password"),
            "read_only",
        )
        self.client.force_login(self.viewer)
        self.protocol = Protocol.objects.create(
            protocol_number=990,
            licence_reference="VIEW",
            name="Viewer protocol",
        )
        self.mouse = Mouse.objects.create(mouse_id="VIEW-1", protocol=self.protocol)

    def test_viewer_can_browse_export_and_share_but_not_open_mutation_forms(self):
        self.assertEqual(self.client.get(reverse("lab:mice_page")).status_code, 200)
        self.assertEqual(self.client.get(reverse("lab:lines_crossings_page")).status_code, 200)
        self.assertEqual(self.client.get(reverse("lab:add_litter_all")).status_code, 403)
        share = self.client.post(
            reverse("lab:create_animal_share"), {"selected_mouse": [self.mouse.pk]},
        )
        self.assertEqual(share.status_code, 200)
        report = self.client.post(
            reverse("lab:animal_report"),
            {"selected_mouse": [self.mouse.pk], "format": "xlsx", "custom_line": ""},
        )
        self.assertEqual(report.status_code, 200)


# The AI URLs are only mounted when AI is enabled at startup, so use the test URLconf that always has them.
@override_settings(ALLOWED_HOSTS=["testserver"], FLARE_AI_ENABLED=True, ROOT_URLCONF="flare_ai.tests.urls")
class UserAccessAdministrationTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = grant_role(
            User.objects.create_user(username="access-admin", password="password"),
            "administrator",
        )
        self.researcher = grant_role(User.objects.create_user(username="ordinary"), "researcher")
        self.superuser = User.objects.create_superuser(username="root-user", password="password")
        self.client.force_login(self.admin)

    def test_administrator_creates_one_role_capabilities_and_audit_event(self):
        response = self.client.post(reverse("lab:add_user_access"), {
            "username": "new-viewer",
            "first_name": "New",
            "last_name": "Viewer",
            "email": "viewer@example.test",
            "is_active": "on",
            "role": "read_only",
            "can_use_ai": "on",
            "can_manage_lines_crossings": "on",
            "password": "Strong-test-password-938!",
        })
        self.assertRedirects(response, reverse("lab:users_page"))
        user = get_user_model().objects.get(username="new-viewer")
        self.assertTrue(user.has_perm("lab.role_read_only"))
        self.assertFalse(user.has_perm("lab.role_researcher"))
        self.assertTrue(user.has_perm("lab.manage_lines_crossings"))
        self.assertTrue(user.groups.filter(permissions__codename="use_assistant").exists())
        event = HistoryEvent.objects.get(record_type="user-access", record_id=str(user.pk))
        self.assertEqual(event.action, "create")
        self.assertEqual(event.actor, self.admin)
        self.assertNotIn("password", str(event.after).lower())

    def test_user_access_pages_describe_each_role(self):
        for url in (reverse("lab:users_page"), reverse("lab:add_user_access")):
            response = self.client.get(url)
            self.assertContains(response, "data-role-descriptions")
            for role in ("Read-only", "Researcher", "Lab Manager", "Administrator"):
                self.assertContains(response, f"<dt>{role}</dt>", html=True)

    def test_services_permission_defaults_on_for_new_users_and_can_be_removed(self):
        response = self.client.get(reverse("lab:add_user_access"))
        self.assertContains(response, "<legend>Permissions</legend>", html=True)
        self.assertTrue(response.context["form"]["can_use_services"].value())

        base = {
            "username": "services-toggle",
            "is_active": "on",
            "role": "researcher",
            "password": "Strong-test-password-938!",
        }
        self.client.post(reverse("lab:add_user_access"), {**base, "can_use_services": "on"})
        user = get_user_model().objects.get(username="services-toggle")
        self.assertTrue(user.has_perm("lab.use_services"))

        self.client.post(
            reverse("lab:edit_user_access", args=[user.pk]), {**base, "password": ""},
        )
        user = get_user_model().objects.get(pk=user.pk)
        self.assertFalse(user.has_perm("lab.use_services"))
        event = HistoryEvent.objects.filter(
            record_type="user-access", record_id=str(user.pk),
        ).latest("pk")
        self.assertIn("use_services", event.before["capabilities"])
        self.assertNotIn("use_services", event.after["capabilities"])

    def test_implied_permissions_are_locked_for_managers_and_preserved_on_save(self):
        manager = grant_role(
            get_user_model().objects.create_user(username="locked-manager"), "lab_manager",
        )
        response = self.client.get(reverse("lab:edit_user_access", args=[manager.pk]))
        form = response.context["form"]
        for field in ("can_use_ai", "can_manage_lines_crossings", "can_use_services"):
            with self.subTest(field=field):
                html = str(form[field])
                self.assertIn("disabled", html)
                self.assertIn("checked", html)
                self.assertIn('data-stored="false"', html)
        self.assertContains(response, "lab/user_access.js")

        # Locked boxes are not submitted; saving must not strip stored permissions.
        grant_capability(manager, "lab.use_services")
        self.client.post(reverse("lab:edit_user_access", args=[manager.pk]), {
            "username": manager.username, "is_active": "on", "role": "lab_manager", "password": "",
        })
        manager = get_user_model().objects.get(pk=manager.pk)
        self.assertTrue(manager.groups.filter(permissions__codename="use_services").exists())

        researcher_form = self.client.get(
            reverse("lab:edit_user_access", args=[self.researcher.pk])
        ).context["form"]
        self.assertNotIn("disabled", str(researcher_form["can_use_ai"]))

    def test_services_migration_grants_every_existing_account(self):
        User = get_user_model()
        users = [
            User.objects.create_user(username="legacy-researcher"),
            User.objects.create_user(username="legacy-inactive", is_active=False),
        ]
        migration = import_module("lab.migrations.0091_services_permission")
        migration.grant_services_to_existing_users(django_apps, None)
        for user in users:
            with self.subTest(user=user.username):
                self.assertTrue(user.groups.filter(permissions__codename="use_services").exists())
        self.assertTrue(can_use_services(User.objects.get(pk=users[0].pk)))

    def test_user_access_page_uses_application_table_and_protects_superusers(self):
        response = self.client.get(reverse("lab:users_page"))
        self.assertContains(response, "user-access-table")
        self.assertContains(response, "role-badge")
        self.assertContains(response, "Technical superuser")
        self.assertContains(response, "Protected")
        self.assertEqual(
            self.client.get(reverse("lab:edit_user_access", args=[self.superuser.pk])).status_code,
            403,
        )

    def test_researcher_cannot_administer_users_and_admin_cannot_demote_self(self):
        self.client.force_login(self.researcher)
        self.assertEqual(self.client.get(reverse("lab:users_page")).status_code, 403)
        self.client.force_login(self.admin)
        response = self.client.post(reverse("lab:edit_user_access", args=[self.admin.pk]), {
            "username": self.admin.username,
            "is_active": "on",
            "role": "researcher",
            "password": "",
        })
        # The role field is locked for self-edits, so the posted role is ignored.
        self.assertEqual(response.status_code, 302)
        self.admin = get_user_model().objects.get(pk=self.admin.pk)
        self.assertTrue(self.admin.has_perm("lab.role_administrator"))


@override_settings(ALLOWED_HOSTS=["testserver"])
class LabManagerUserAccessTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.manager = grant_role(User.objects.create_user(username="lm", password="password"), "lab_manager")
        self.other_manager = grant_role(User.objects.create_user(username="lm2"), "lab_manager")
        self.admin = grant_role(User.objects.create_user(username="adm"), "administrator")
        self.researcher = grant_role(User.objects.create_user(username="res"), "researcher")
        self.viewer = grant_role(User.objects.create_user(username="view"), "read_only")
        self.client.force_login(self.manager)

    def edit_url(self, user):
        return reverse("lab:edit_user_access", args=[user.pk])

    def test_lab_manager_sees_settings_card_and_users_page(self):
        response = self.client.get(reverse("lab:settings_page"))
        self.assertContains(response, reverse("lab:users_page"))
        response = self.client.get(reverse("lab:users_page"))
        self.assertEqual(response.status_code, 200)
        editable = {row["user"].username for row in response.context["rows"] if row["can_edit"]}
        self.assertEqual(editable, {"lm", "res", "view"})
        self.assertContains(response, "Administrators only")

    def test_users_page_is_sorted_by_display_name(self):
        User = get_user_model()
        User.objects.filter(pk=self.researcher.pk).update(first_name="aaron", last_name="Zed")
        User.objects.filter(pk=self.viewer.pk).update(first_name="Zoe", last_name="Able")
        response = self.client.get(reverse("lab:users_page"))
        names = [row["display_name"] for row in response.context["rows"]]
        self.assertEqual(names, sorted(names, key=str.casefold))
        self.assertEqual(names[0], "aaron Zed")
        self.assertEqual(names[-1], "Zoe Able")

    def test_lab_manager_can_only_assign_researcher_or_read_only(self):
        response = self.client.get(reverse("lab:add_user_access"))
        choices = [value for value, _ in response.context["form"].fields["role"].choices]
        self.assertEqual(choices, ["read_only", "researcher"])
        response = self.client.post(reverse("lab:add_user_access"), {
            "username": "sneaky", "is_active": "on", "role": "administrator",
            "password": "Strong-test-password-938!",
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn("role", response.context["form"].errors)
        self.assertFalse(get_user_model().objects.filter(username="sneaky").exists())

    def test_lab_manager_creates_researcher(self):
        response = self.client.post(reverse("lab:add_user_access"), {
            "username": "newbie", "is_active": "on", "role": "researcher",
            "password": "Strong-test-password-938!",
        })
        self.assertRedirects(response, reverse("lab:users_page"))
        self.assertTrue(get_user_model().objects.get(username="newbie").has_perm("lab.role_researcher"))

    def test_lab_manager_edits_and_deactivates_researcher_but_cannot_promote(self):
        response = self.client.post(self.edit_url(self.researcher), {
            "username": "res", "first_name": "Renamed", "role": "read_only", "password": "",
        })
        self.assertRedirects(response, reverse("lab:users_page"))
        user = get_user_model().objects.get(pk=self.researcher.pk)
        self.assertEqual(user.first_name, "Renamed")
        self.assertFalse(user.is_active)
        # Inactive users report no permissions, so check the role group directly.
        self.assertTrue(user.groups.filter(permissions__codename="role_read_only").exists())
        self.assertFalse(user.groups.filter(permissions__codename="role_researcher").exists())
        response = self.client.post(self.edit_url(self.viewer), {
            "username": "view", "is_active": "on", "role": "lab_manager", "password": "",
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn("role", response.context["form"].errors)

    def test_lab_manager_cannot_edit_other_managers_admins_or_superusers(self):
        root = get_user_model().objects.create_superuser(username="root", password="password")
        for user in (self.other_manager, self.admin, root):
            with self.subTest(user=user.username):
                self.assertEqual(self.client.get(self.edit_url(user)).status_code, 403)
                self.assertEqual(self.client.post(self.edit_url(user), {"username": user.username, "role": "read_only"}).status_code, 403)

    def test_lab_manager_edits_self_without_changing_role_or_deactivating(self):
        response = self.client.get(self.edit_url(self.manager))
        form = response.context["form"]
        self.assertTrue(form.fields["role"].disabled)
        self.assertTrue(form.fields["is_active"].disabled)
        response = self.client.post(self.edit_url(self.manager), {
            "username": "lm", "first_name": "Lab", "last_name": "Boss", "role": "administrator", "password": "",
        })
        self.assertRedirects(response, reverse("lab:users_page"))
        user = get_user_model().objects.get(pk=self.manager.pk)
        self.assertEqual(user.get_full_name(), "Lab Boss")
        self.assertTrue(user.is_active)
        self.assertTrue(user.has_perm("lab.role_lab_manager"))
        self.assertFalse(user.has_perm("lab.role_administrator"))


class ImpliedCapabilityTests(TestCase):
    def test_lab_managers_administrators_and_superusers_get_ai_and_lines(self):
        User = get_user_model()
        users = [
            grant_role(User.objects.create_user(username="implied-manager"), "lab_manager"),
            grant_role(User.objects.create_user(username="implied-admin"), "administrator"),
            User.objects.create_superuser(username="implied-root", password="password"),
        ]
        for user in users:
            with self.subTest(user=user.username):
                self.assertTrue(can_use_ai(user))
                self.assertTrue(can_manage_lines_crossings(user))
                self.assertTrue(can_use_services(user))

    def test_researchers_need_explicit_capabilities(self):
        user = grant_role(get_user_model().objects.create_user(username="implied-researcher"), "researcher")
        self.assertFalse(can_use_ai(user))
        self.assertFalse(can_manage_lines_crossings(user))
        self.assertFalse(can_use_services(user))
