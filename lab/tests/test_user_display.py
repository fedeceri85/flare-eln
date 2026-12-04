from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from ..forms.procedures import ProcedureCreateForm
from ..forms.projects import ProjectForm
from ..models import HistoryEvent, Project, UserAppearance
from ..user_display import HEX_COLOUR, procedure_user_tag_html, user_display_name, user_tag_html
from ._access_support import grant_role


@override_settings(ALLOWED_HOSTS=["testserver"])
class UserDisplayTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = grant_role(
            User.objects.create_user(
                username="access-admin",
                first_name="Ada",
                last_name="Lovelace",
                password="password",
            ),
            "administrator",
        )
        self.researcher = grant_role(
            User.objects.create_user(username="login-only"),
            "researcher",
        )

    def test_display_name_falls_back_to_login_and_new_users_receive_a_colour(self):
        self.assertEqual(user_display_name(self.admin), "Ada Lovelace")
        self.assertEqual(user_display_name(self.researcher), "login-only")
        self.assertRegex(self.admin.appearance.colour, HEX_COLOUR)
        self.assertRegex(self.researcher.appearance.colour, HEX_COLOUR)

    def test_tag_uses_display_name_colour_and_unambiguous_login_title(self):
        self.admin.appearance.colour = "#663399"
        self.admin.appearance.save(update_fields=["colour"])
        tag = str(user_tag_html(self.admin))
        self.assertIn("user-tag--custom", tag)
        self.assertIn("--user-tag-bg:#663399", tag)
        self.assertIn("--user-tag-fg:#ffffff", tag)
        self.assertIn("Ada Lovelace", tag)
        self.assertIn("Login name: access-admin", tag)
        self.assertIn("user-tag--neutral", str(user_tag_html(None, "Deleted user")))
        procedure_tag = str(procedure_user_tag_html(self.admin))
        self.assertIn(">AL</span>", procedure_tag)
        self.assertIn("Ada Lovelace · Login name: access-admin", procedure_tag)
        self.assertIn(">login-only</span>", str(procedure_user_tag_html(self.researcher)))

    def test_procedure_selector_shows_full_names_and_carries_initials_for_tables(self):
        form = ProcedureCreateForm()
        procedure_field = form.fields["performed_by"]
        project_field = ProjectForm().fields["members"]
        label = procedure_field.label_from_instance(self.admin)
        self.assertIn(self.admin.get_full_name(), label)
        self.assertIn(self.admin.username, label)
        rendered = str(form["performed_by"])
        self.assertIn('data-user-picker="single"', rendered)
        self.assertIn('data-initials="AL"', rendered)
        self.assertIn(">Not recorded<", rendered)
        self.assertEqual(project_field.label_from_instance(self.researcher), "login-only")

    def test_administrator_changes_colour_and_the_change_is_audited(self):
        self.client.force_login(self.admin)
        edit_url = reverse("lab:edit_user_access", args=[self.researcher.pk])
        self.assertContains(self.client.get(edit_url), 'type="color"')
        response = self.client.post(
            edit_url,
            {
                "username": self.researcher.username,
                "first_name": "Grace",
                "last_name": "Hopper",
                "email": "",
                "is_active": "on",
                "role": "researcher",
                "colour": "#12a594",
                "password": "",
            },
        )
        self.assertRedirects(response, reverse("lab:users_page"))
        appearance = UserAppearance.objects.get(user=self.researcher)
        self.assertEqual(appearance.colour, "#12a594")
        event = HistoryEvent.objects.filter(
            record_type="user-access", record_id=str(self.researcher.pk), action="update",
        ).latest("occurred_at")
        self.assertEqual(event.after["display_name"], "Grace Hopper")
        self.assertEqual(event.after["colour"], "#12a594")

    def test_project_table_and_user_access_page_render_user_tags(self):
        project = Project.objects.create(name="Tagged project", created_by=self.admin)
        project.members.set([self.admin, self.researcher])
        self.client.force_login(self.admin)
        projects = self.client.get(reverse("lab:projects_page"))
        self.assertContains(projects, "user-tag--")
        self.assertContains(projects, "Ada Lovelace")
        users = self.client.get(reverse("lab:users_page"))
        self.assertContains(users, "user-tag--")
        self.assertContains(users, "Ada Lovelace")
