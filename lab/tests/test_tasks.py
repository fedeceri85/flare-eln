from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from ..access import can_assign_tasks
from ..models import Mouse, Protocol, Task
from ..tasks import open_task_count
from ..views.mice import rename_mouse_identity
from ._access_support import grant_capability, grant_role


@override_settings(ALLOWED_HOSTS=["testserver"])
class TaskTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.manager = grant_role(User.objects.create_user(username="task-manager"), "lab_manager")
        self.researcher = grant_role(User.objects.create_user(username="task-researcher"), "researcher")
        self.other = grant_role(User.objects.create_user(username="task-other"), "researcher")
        self.viewer = grant_role(User.objects.create_user(username="task-viewer"), "read_only")
        self.protocol = Protocol.objects.create(protocol_number=501, name="Breeding", allows_regulated_procedures=False)
        born = timezone.localdate() - timedelta(days=30)
        # Two animals with temporary IDs past P21, added by the researcher.
        self.mice = [
            Mouse.objects.create(
                mouse_id=f"TASK-{index}", protocol=self.protocol, date_of_birth=born,
                id_status=Mouse.ID_TEMPORARY, added_by=self.researcher,
            )
            for index in range(2)
        ]

    def page(self, user):
        self.client.force_login(user)
        return self.client.get(reverse("lab:lab_checks"))

    def group(self, response, key="temporary-id"):
        return next(s for s in response.context["sections"] if s["key"] == key)["groups"][0]

    def assign_problem(self, people=None, mice=None):
        """Assign the temporary-ID group as a manager would from the page."""
        self.client.force_login(self.manager)
        return self.client.post(reverse("lab:create_task"), {
            "check": "temporary-id",
            "mouse": [mouse.pk for mouse in (mice or self.mice)],
            "people": [person.pk for person in (people or [self.other])],
            "title": "Temporary ID after P21",
            "note": "Before Friday, please",
        })

    def free_task(self, *people, title="Check cage cards"):
        task = Task.objects.create(title=title, assigned_by=self.manager)
        task.people.set(people or [self.researcher])
        return task

    def test_permission_follows_role_and_capability(self):
        self.assertTrue(can_assign_tasks(self.manager))
        self.assertFalse(can_assign_tasks(self.researcher))
        grant_capability(self.researcher, "lab.assign_tasks")
        self.assertTrue(can_assign_tasks(self.researcher))
        # A permission never lifts the Read-only restriction.
        grant_capability(self.viewer, "lab.assign_tasks")
        self.assertFalse(can_assign_tasks(self.viewer))

    def test_problems_alone_do_not_notify_anyone(self):
        # The researcher is linked to the animals (People) but has no task.
        group = self.group(self.page(self.researcher))
        self.assertEqual(group["people"], [self.researcher])
        self.assertEqual(group["task_people"], [])
        self.assertEqual(open_task_count(self.researcher), 0)

    def test_people_without_the_permission_cannot_assign_or_dismiss(self):
        task = self.free_task()
        self.client.force_login(self.researcher)
        self.assertEqual(self.client.get(reverse("lab:create_task")).status_code, 403)
        self.assertEqual(self.client.post(reverse("lab:dismiss_task", args=[task.pk])).status_code, 403)
        page = self.page(self.researcher)
        for text in ("New task", "task-assign-link", "Dismiss"):
            self.assertNotContains(page, text)
        task.refresh_from_db()
        self.assertTrue(task.is_open)

    def test_assign_link_on_each_group_prefills_the_form(self):
        group = self.group(self.page(self.manager))
        query = parse_qs(urlsplit(group["assign_url"]).query)
        self.assertEqual(query["check"], ["temporary-id"])
        self.assertEqual(sorted(query["mouse"]), ["TASK-0", "TASK-1"])
        form_page = self.client.get(group["assign_url"])
        self.assertEqual(form_page.status_code, 200)
        self.assertEqual(form_page.context["form"]["title"].value(), "Temporary ID after P21")
        self.assertContains(form_page, "TASK-0, TASK-1")

    def test_assigning_a_problem_creates_a_task_for_several_people(self):
        response = self.assign_problem(people=[self.other, self.researcher])
        self.assertRedirects(response, reverse("lab:lab_checks") + "#tasks", fetch_redirect_response=False)
        task = Task.objects.get()
        self.assertEqual((task.check_key, task.assigned_by), ("temporary-id", self.manager))
        self.assertEqual(set(task.people.all()), {self.other, self.researcher})
        self.assertEqual(set(task.mice.values_list("pk", flat=True)), {"TASK-0", "TASK-1"})
        self.assertEqual(open_task_count(self.other), 1)

        group = self.group(self.page(self.manager))
        self.assertEqual(group["task_people"], [self.other, self.researcher])
        page = self.page(self.other)
        self.assertEqual([row["task"] for row in page.context["tasks"]], [task])
        self.assertTrue(page.context["tasks"][0]["is_mine"])
        self.assertContains(page, "Before Friday, please")

    def test_only_researchers_and_above_can_be_assigned(self):
        self.assign_problem(people=[self.viewer])
        self.assertFalse(Task.objects.exists())

    def test_problem_task_closes_itself_once_every_animal_is_fixed(self):
        self.assign_problem()
        task = Task.objects.get()
        Mouse.objects.filter(pk="TASK-0").update(id_status=Mouse.ID_ASSIGNED)
        row = self.page(self.other).context["tasks"][0]
        self.assertEqual((row["remaining_ids"], row["total_count"]), (["TASK-1"], 2))

        Mouse.objects.filter(pk="TASK-1").update(id_status=Mouse.ID_ASSIGNED)
        self.assertEqual(open_task_count(self.other), 0)
        task.refresh_from_db()
        self.assertEqual((task.close_reason, task.closed_by), (Task.FIXED, None))
        self.assertEqual(list(self.page(self.other).context["closed_tasks"]), [task])

    def test_badge_without_problem_tasks_does_not_run_the_checks(self):
        self.free_task()
        with CaptureQueriesContext(connection) as queries:
            self.assertEqual(open_task_count(self.researcher), 1)
        self.assertLessEqual(len(queries), 2)
        self.assertFalse(any("lab_mouse" in query["sql"] for query in queries))

    def test_free_text_task_stays_open_until_dismissed(self):
        task = self.free_task()
        self.page(self.researcher)
        task.refresh_from_db()
        self.assertTrue(task.is_open)

        self.client.force_login(self.manager)
        response = self.client.post(reverse("lab:dismiss_task", args=[task.pk]))
        self.assertRedirects(response, reverse("lab:lab_checks") + "#tasks", fetch_redirect_response=False)
        task.refresh_from_db()
        self.assertEqual((task.close_reason, task.closed_by), (Task.DISMISSED, self.manager))
        self.assertEqual(open_task_count(self.researcher), 0)

    def test_researcher_with_the_permission_assigns_and_dismisses_any_task(self):
        grant_capability(self.researcher, "lab.assign_tasks")
        theirs = self.free_task(self.other, title="Someone else's")
        self.client.force_login(self.researcher)
        self.client.post(reverse("lab:create_task"), {"people": [self.manager.pk], "title": "Order food"})
        created = Task.objects.get(title="Order food")
        self.assertEqual((created.check_key, list(created.people.all())), ("", [self.manager]))
        page = self.page(self.researcher)
        self.assertEqual({row["task"] for row in page.context["tasks"]}, {theirs, created})
        self.client.post(reverse("lab:dismiss_task", args=[theirs.pk]))
        theirs.refresh_from_db()
        self.assertFalse(theirs.is_open)

    def test_non_assigners_see_only_their_own_tasks(self):
        mine = self.free_task(self.researcher, title="Mine")
        self.free_task(self.other, title="Theirs")
        self.assertEqual([row["task"] for row in self.page(self.researcher).context["tasks"]], [mine])

    def test_header_badge_counts_open_tasks(self):
        self.assign_problem(people=[self.researcher])
        self.free_task()
        self.client.force_login(self.researcher)
        home = self.client.get(reverse("lab:home"))
        self.assertContains(home, '<span class="task-badge-count">2</span>', html=True)
        self.client.force_login(self.other)
        home = self.client.get(reverse("lab:home"))
        self.assertContains(home, "data-task-badge")
        self.assertNotContains(home, "task-badge-count")

    def test_renaming_an_animal_keeps_it_in_the_task(self):
        self.assign_problem()
        rename_mouse_identity("TASK-0", "FINAL-0")
        task = Task.objects.get()
        self.assertEqual(set(task.mice.values_list("pk", flat=True)), {"FINAL-0", "TASK-1"})


@override_settings(ALLOWED_HOSTS=["testserver"])
class TaskPermissionCheckboxTests(TestCase):
    def test_user_access_saves_the_assign_tasks_permission(self):
        User = get_user_model()
        admin = grant_role(User.objects.create_user(username="tasks-admin"), "administrator")
        self.client.force_login(admin)
        base = {"username": "tasks-toggle", "is_active": "on", "role": "researcher", "password": "Strong-test-password-938!"}
        self.client.post(reverse("lab:add_user_access"), {**base, "can_assign_tasks": "on"})
        user = User.objects.get(username="tasks-toggle")
        self.assertTrue(can_assign_tasks(user))
        self.client.post(reverse("lab:edit_user_access", args=[user.pk]), {**base, "password": ""})
        self.assertFalse(can_assign_tasks(User.objects.get(pk=user.pk)))
