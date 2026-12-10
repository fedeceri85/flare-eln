from datetime import date
from urllib.parse import parse_qs, urlencode, urlsplit
from django.test import override_settings
from django.contrib.auth import get_user_model
from django.urls import reverse
from ..models import Experiment, HistoryEvent, Project, Recording, RecordingType
from ._support import AuthenticatedTestCase


@override_settings(ALLOWED_HOSTS=["testserver", "localhost"])
class ProjectsPageTests(AuthenticatedTestCase):
    def setUp(self):
        self.projects_url = reverse("lab:projects_page")
        self.add_project_url = reverse("lab:add_project")
        self.active_project = Project.objects.create(
            name="Auditory Cortex Mapping",
            lab_member="Alice",
            description="Two-photon mapping",
            start_date=date(2026, 1, 10),
            end_date=date(2026, 7, 30),
            active=True,
        )
        self.other_active_project = Project.objects.create(
            name="Vestibular Pilot",
            lab_member="Bob",
            description="Pilot recordings",
            start_date=date(2026, 2, 1),
            active=True,
        )
        self.inactive_project = Project.objects.create(
            name="Archived Calcium Imaging",
            lab_member="Alice",
            description="Completed analysis",
            start_date=date(2025, 3, 5),
            end_date=date(2025, 12, 20),
            active=False,
        )
        self.service_project = Project.objects.create(
            name="Sequencing Service",
            description="Shared lab service",
            active=True,
            is_service=True,
        )
        self.alice = get_user_model().objects.create_user(username="alice")
        self.bob = get_user_model().objects.create_user(username="bob")
        self.active_project.members.add(self.alice, self.user)
        self.inactive_project.members.add(self.alice, self.user)
        self.other_active_project.members.add(self.bob, self.user)

    def test_home_page_renders_active_projects_card(self):
        response = self.client.get(reverse("lab:home"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Projects")
        self.assertContains(response, f'href="{self.projects_url}"')

    def test_home_page_renders_services_card(self):
        response = self.client.get(reverse("lab:home"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Services")
        self.assertContains(response, f'href="{reverse("lab:services_page")}"')

    def test_projects_page_defaults_to_active_projects(self):
        response = self.client.get(self.projects_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["status"], "active")
        self.assertContains(response, self.active_project.name)
        self.assertContains(response, self.other_active_project.name)
        self.assertNotContains(response, self.inactive_project.name)
        self.assertNotContains(response, self.service_project.name)
        self.assertEqual(response.context["record_count"]["count"], 2)

    def test_projects_page_excludes_service_projects(self):
        response = self.client.get(self.projects_url)

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, self.service_project.name)
        self.assertNotContains(
            response,
            reverse("lab:edit_project", args=[self.service_project.pk]),
        )

    def test_projects_page_renders_columns_and_actions(self):
        response = self.client.get(self.projects_url)

        self.assertEqual(response.status_code, 200)
        for label in (
            "Name",
            "Members",
            "Description",
            "Start Date",
            "End Date",
            "Actions",
        ):
            self.assertContains(response, label)

        self.assertContains(response, "Add a project")
        self.assertContains(
            response,
            f'href="{self.add_project_url}?return_url=',
        )
        self.assertContains(response, "Edit")
        self.assertContains(
            response,
            reverse("lab:edit_project", args=[self.active_project.pk]),
        )
        self.assertContains(
            response,
            reverse("lab:experiments_page", args=[self.active_project.pk]),
        )

    def test_projects_page_inactive_tab_shows_inactive_projects_only(self):
        response = self.client.get(f"{self.projects_url}?status=inactive")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["status"], "inactive")
        self.assertContains(response, self.inactive_project.name)
        self.assertNotContains(response, self.active_project.name)
        self.assertNotContains(response, self.other_active_project.name)
        self.assertNotContains(response, self.service_project.name)
        self.assertEqual(response.context["record_count"]["count"], 1)

    def test_projects_page_filters_by_partial_name(self):
        response = self.client.get(f"{self.projects_url}?name=cortex")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.active_project.name)
        self.assertNotContains(response, self.other_active_project.name)
        self.assertNotContains(response, self.inactive_project.name)
        self.assertEqual(response.context["record_count"]["count"], 1)

    def test_projects_page_filters_by_partial_member(self):
        response = self.client.get(f"{self.projects_url}?member=ali")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.active_project.name)
        self.assertNotContains(response, self.other_active_project.name)
        self.assertNotContains(response, self.inactive_project.name)
        self.assertEqual(response.context["record_count"]["count"], 1)

    def test_inactive_projects_page_filters_by_partial_member(self):
        response = self.client.get(
            f"{self.projects_url}?status=inactive&member=ali"
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.inactive_project.name)
        self.assertNotContains(response, self.active_project.name)
        self.assertNotContains(response, self.other_active_project.name)
        self.assertEqual(response.context["record_count"]["count"], 1)

    def test_projects_page_filters_members_by_first_and_last_name(self):
        self.alice.first_name, self.alice.last_name = "Ada", "Lovelace"
        self.alice.save()
        for term in ("lovelace", "Ada Love", "ada alice"):
            response = self.client.get(self.projects_url, {"member": term})
            self.assertContains(response, self.active_project.name, msg_prefix=term)
            self.assertNotContains(response, self.other_active_project.name, msg_prefix=term)
        # Every word must match the same person.
        response = self.client.get(self.projects_url, {"member": "Ada bob"})
        self.assertEqual(response.context["record_count"]["count"], 0)

    def test_projects_page_shows_only_my_projects_when_ticked(self):
        mine = Project.objects.create(name="Owned elsewhere", active=True, owner=self.user)
        not_mine = Project.objects.create(name="Unrelated study", active=True)
        not_mine.members.add(self.bob)
        response = self.client.get(self.projects_url)
        self.assertContains(response, not_mine.name)
        self.assertContains(response, "Show only my projects")
        self.assertFalse(response.context["has_active_filters"])
        self.assertNotContains(response, "procedure-filters\" open")
        response = self.client.get(self.projects_url, {"mine": "1"})
        self.assertContains(response, mine.name)
        self.assertContains(response, self.active_project.name)
        self.assertNotContains(response, not_mine.name)
        self.assertTrue(response.context["has_active_filters"])

    def test_add_project_creates_project(self):
        response = self.client.post(
            self.add_project_url,
            {
                "return_url": self.projects_url,
                "name": "New Synapse Project",
                "description": "New project description",
                "start_date": "2026-04-01",
                "end_date": "2026-09-01",
                "active": "on",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], self.projects_url)

        project = Project.objects.get(name="New Synapse Project")
        self.assertEqual(project.created_by, self.user)
        self.assertIn(self.user, project.members.all())
        self.assertEqual(project.description, "New project description")
        self.assertEqual(project.start_date, date(2026, 4, 1))
        self.assertEqual(project.end_date, date(2026, 9, 1))
        self.assertTrue(project.active)
        event = HistoryEvent.objects.get(record_type="project", record_id=str(project.pk))
        self.assertEqual(event.action, "create")
        self.assertEqual(event.actor, self.user)
        self.assertEqual(event.source, "web")

    def test_edit_project_updates_fields(self):
        response = self.client.post(
            reverse("lab:edit_project", args=[self.active_project.pk]),
            {
                "return_url": self.projects_url,
                "name": "Updated Cortex Mapping",
                "description": "Updated description",
                "start_date": "2026-05-01",
                "end_date": "2026-10-01",
                "active": "on",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], self.projects_url)

        self.active_project.refresh_from_db()
        self.assertEqual(self.active_project.name, "Updated Cortex Mapping")
        self.assertEqual(self.active_project.description, "Updated description")
        self.assertEqual(self.active_project.start_date, date(2026, 5, 1))
        self.assertEqual(self.active_project.end_date, date(2026, 10, 1))
        self.assertTrue(self.active_project.active)
        event = HistoryEvent.objects.get(
            record_type="project",
            record_id=str(self.active_project.pk),
        )
        self.assertEqual(event.action, "update")
        self.assertEqual(event.changes["name"]["to"], "Updated Cortex Mapping")

    def test_edit_project_can_mark_project_inactive(self):
        response = self.client.post(
            reverse("lab:edit_project", args=[self.active_project.pk]),
            {
                "return_url": self.projects_url,
                "name": self.active_project.name,
                "lab_member": self.active_project.lab_member,
                "description": self.active_project.description,
                "start_date": "2026-01-10",
                "end_date": "2026-07-30",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.active_project.refresh_from_db()
        self.assertFalse(self.active_project.active)
        event = HistoryEvent.objects.get(
            record_type="project",
            record_id=str(self.active_project.pk),
        )
        self.assertEqual(event.action, "deactivate")
        self.assertEqual(event.changes["active"], {"from": True, "to": False})

        response = self.client.get(self.projects_url)
        active_project_names = [
            str(row["cells"][0]["value"])
            for row in response.context["table"]["rows"]
        ]
        self.assertNotIn(self.active_project.name, active_project_names)

        response = self.client.get(f"{self.projects_url}?status=inactive")
        self.assertContains(response, self.active_project.name)

    def test_edit_project_can_reactivate_and_noop_creates_no_event(self):
        url = reverse("lab:edit_project", args=[self.inactive_project.pk])
        data = {
            "name": self.inactive_project.name,
            "lab_member": self.inactive_project.lab_member,
            "description": self.inactive_project.description,
            "start_date": "2025-03-05",
            "end_date": "2025-12-20",
            "active": "on",
        }
        self.assertEqual(self.client.post(url, data).status_code, 302)
        event = HistoryEvent.objects.get(
            record_type="project",
            record_id=str(self.inactive_project.pk),
        )
        self.assertEqual(event.action, "reactivate")

        self.assertEqual(self.client.post(url, data).status_code, 302)
        self.assertEqual(
            HistoryEvent.objects.filter(
                record_type="project",
                record_id=str(self.inactive_project.pk),
            ).count(),
            1,
        )


@override_settings(ALLOWED_HOSTS=["testserver", "localhost"])
class ExperimentsPageTests(AuthenticatedTestCase):
    def setUp(self):
        self.imaging_type = RecordingType.objects.get(slug="imaging")
        self.abr_type = RecordingType.objects.get(slug="abr")
        self.project = Project.objects.create(
            name="Auditory Project",
            lab_member="Alice",
            active=True,
        )
        self.other_project = Project.objects.create(
            name="Other Project",
            lab_member="Bob",
            active=True,
        )
        self.experiments_url = reverse(
            "lab:experiments_page",
            args=[self.project.pk],
        )
        self.add_experiment_url = reverse(
            "lab:add_experiment",
            args=[self.project.pk],
        )
        self.current_experiment = Experiment.objects.create(
            project=self.project,
            name="Tone Mapping",
            recording_type=self.imaging_type,
            description="Frequency response mapping",
            start_date=date(2026, 1, 10),
            end_date=date(2026, 7, 30),
            archived=False,
        )
        self.other_current_experiment = Experiment.objects.create(
            project=self.project,
            name="Noise Pilot",
            recording_type=self.imaging_type,
            description="Pilot noise responses",
            start_date=date(2026, 2, 1),
            archived=False,
        )
        self.archived_experiment = Experiment.objects.create(
            project=self.project,
            name="Archived ABR",
            recording_type=self.abr_type,
            description="Completed ABR analysis",
            start_date=date(2025, 3, 5),
            end_date=date(2025, 12, 20),
            archived=True,
        )
        self.other_project_experiment = Experiment.objects.create(
            project=self.other_project,
            name="Other Project Experiment",
            recording_type=self.imaging_type,
            archived=False,
        )

    def test_project_name_links_to_experiments_page(self):
        response = self.client.get(reverse("lab:projects_page"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.project.name)
        self.assert_contextual_link(
            response, self.experiments_url, reverse("lab:projects_page"),
        )

    def drilldown_cells(self, response):
        table = response.context["table"]
        labels = [column.get("label") for column in table["columns"]]
        index = labels.index("Experiments" if "Experiments" in labels else "Recordings")
        self.assertEqual(index, 1)
        return [row["cells"][index] for row in table["rows"]]

    def test_project_rows_link_to_experiments_with_current_count(self):
        archived_only = Project.objects.create(name="Finished Project", active=True)
        Experiment.objects.create(
            project=archived_only, name="Old", recording_type=self.abr_type, archived=True,
        )
        empty = Project.objects.create(name="Empty Project", active=True)
        # A member filter joins members; the counts must not multiply.
        for project in (self.project, self.other_project, archived_only, empty):
            project.members.add(self.user)

        response = self.client.get(reverse("lab:projects_page"), {"mine": "1"})

        cells = {
            row["cells"][0]["value"]: row["cells"][1]
            for row in response.context["table"]["rows"]
        }
        self.drilldown_cells(response)
        self.assertEqual(cells[self.project.name]["value"], "2 experiments")
        self.assertEqual(cells[self.project.name]["url"], self.experiments_url)
        self.assertEqual(cells[self.other_project.name]["value"], "1 experiment")
        self.assertEqual(cells[archived_only.name]["value"], "1 archived experiment")
        self.assertEqual(
            cells[archived_only.name]["url"],
            reverse("lab:experiments_page", args=[archived_only.pk]) + "?status=archived",
        )
        self.assertEqual(cells[empty.name]["value"], "No experiments yet")
        self.assertIn("is-empty", cells[empty.name]["link_class"])
        self.assertContains(response, 'class="drilldown-link"')
        self.assertContains(response, 'title="Open this project&#x27;s experiments"')

    def test_experiment_rows_link_to_recordings_with_count(self):
        for day in (1, 2, 3):
            Recording.objects.create(
                experiment=self.current_experiment,
                recording_type=self.imaging_type,
                recording_date=date(2026, 7, day),
            )

        response = self.client.get(self.experiments_url)

        cells = {
            row["cells"][0]["value"]: row["cells"][1]
            for row in response.context["table"]["rows"]
        }
        self.drilldown_cells(response)
        self.assertEqual(cells[self.current_experiment.name]["value"], "3 recordings")
        self.assertEqual(
            cells[self.current_experiment.name]["url"],
            reverse("lab:recordings_page", args=[self.project.pk, self.current_experiment.pk]),
        )
        self.assertEqual(cells[self.other_current_experiment.name]["value"], "No recordings yet")
        self.assertContains(response, 'title="Open this experiment&#x27;s recordings"')

    def test_experiments_page_defaults_to_current_project_experiments(self):
        response = self.client.get(self.experiments_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["project"], self.project)
        self.assertEqual(response.context["status"], "current")
        self.assertContains(response, self.current_experiment.name)
        self.assertContains(response, self.other_current_experiment.name)
        self.assertNotContains(response, self.archived_experiment.name)
        self.assertNotContains(response, self.other_project_experiment.name)
        self.assertEqual(response.context["record_count"]["count"], 2)

    def test_experiments_page_renders_columns_actions_and_back_buttons(self):
        self.current_experiment.members.add(self.user)
        response = self.client.get(self.experiments_url)

        self.assertEqual(response.status_code, 200)
        for label in (
            "Name",
            "Type",
            "Members",
            "Description",
            "Start Date",
            "End Date",
            "Actions",
        ):
            self.assertContains(response, label)

        table = response.context["table"]
        member_index = [column.get("label") for column in table["columns"]].index("Members")
        member_values = [str(row["cells"][member_index]["value"]) for row in table["rows"]]
        self.assertTrue(any("user-tag" in value for value in member_values))

        self.assertContains(response, 'href="/"')
        self.assertContains(response, f'href="{reverse("lab:projects_page")}"')
        self.assertContains(response, "Add an experiment")
        self.assertContains(
            response,
            f'href="{self.add_experiment_url}?return_url=',
        )
        self.assertContains(response, "Edit")
        self.assertContains(
            response,
            reverse(
                "lab:edit_experiment",
                args=[self.project.pk, self.current_experiment.pk],
            ),
        )
        self.assertContains(
            response,
            reverse(
                "lab:recordings_page",
                args=[self.project.pk, self.current_experiment.pk],
            ),
        )

    def test_experiments_page_archived_tab_shows_archived_only(self):
        response = self.client.get(f"{self.experiments_url}?status=archived")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["status"], "archived")
        self.assertContains(response, self.archived_experiment.name)
        self.assertNotContains(response, self.current_experiment.name)
        self.assertNotContains(response, self.other_current_experiment.name)
        self.assertNotContains(response, self.other_project_experiment.name)
        self.assertEqual(response.context["record_count"]["count"], 1)

    def test_experiments_page_filters_by_partial_name(self):
        response = self.client.get(f"{self.experiments_url}?name=tone")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.current_experiment.name)
        self.assertNotContains(response, self.other_current_experiment.name)
        self.assertNotContains(response, self.archived_experiment.name)
        self.assertEqual(response.context["record_count"]["count"], 1)

    def test_experiments_page_filters_by_member_type_description_and_start(self):
        person = get_user_model().objects.create_user(
            username="cg", first_name="Carla", last_name="Gomez",
        )
        self.current_experiment.members.add(person)
        cases = [
            ({"member": "carla gomez"}, self.current_experiment),
            ({"type": self.abr_type.name, "status": "archived"}, self.archived_experiment),
            ({"description": "pilot noise"}, self.other_current_experiment),
            ({"started_from": "2026-01-20"}, self.other_current_experiment),
            ({"started_to": "2026-01-20"}, self.current_experiment),
        ]
        for params, expected in cases:
            response = self.client.get(self.experiments_url, params)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.context["record_count"]["count"], 1, params)
            self.assertContains(response, expected.name, msg_prefix=str(params))
        response = self.client.get(self.experiments_url, {"started_from": "not-a-date"})
        self.assertEqual(response.context["record_count"]["count"], 2)

    def test_experiments_page_shows_only_my_experiments_when_ticked(self):
        self.current_experiment.members.add(self.user)
        response = self.client.get(self.experiments_url)
        self.assertFalse(response.context["has_active_filters"])
        self.assertEqual(response.context["record_count"]["count"], 2)
        response = self.client.get(self.experiments_url, {"mine": "1"})
        self.assertEqual(response.context["record_count"]["count"], 1)
        self.assertContains(response, self.current_experiment.name)
        self.project.members.add(self.user)
        response = self.client.get(self.experiments_url, {"mine": "1"})
        self.assertEqual(response.context["record_count"]["count"], 2)

    def test_add_experiment_creates_experiment_for_project(self):
        response = self.client.post(
            self.add_experiment_url,
            {
                "return_url": self.experiments_url,
                "name": "New Experiment",
                "recording_type_query": "imag",
                "description": "New experiment description",
                "start_date": "2026-04-01",
                "end_date": "2026-09-01",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], self.experiments_url)

        experiment = Experiment.objects.get(name="New Experiment")
        self.assertEqual(experiment.project, self.project)
        self.assertEqual(experiment.recording_type, self.imaging_type)
        self.assertEqual(experiment.description, "New experiment description")
        self.assertEqual(experiment.start_date, date(2026, 4, 1))
        self.assertEqual(experiment.end_date, date(2026, 9, 1))
        self.assertFalse(experiment.archived)
        event = HistoryEvent.objects.get(record_type="experiment", record_id=str(experiment.pk))
        self.assertEqual(event.action, "create")
        self.assertEqual(event.actor, self.user)
        self.assertEqual(event.source, "web")

    def test_add_experiment_from_animal_picker_preselects_type_and_restores_destination(self):
        editor_url = reverse("lab:edit_selected_mice_all") + "?" + urlencode({
            "selected_mouse": "Mouse 1",
            "mouse_editor_tab": "services",
            "return_url": reverse("lab:mice_page"),
        })
        workflow_url = self.add_experiment_url + "?" + urlencode({
            "recording_type": self.imaging_type.pk,
            "resume_recording": "1",
            "return_url": editor_url,
        })
        response = self.client.get(workflow_url)
        self.assertEqual(
            response.context["form"]["recording_type_query"].value(),
            self.imaging_type.name,
        )

        response = self.client.post(workflow_url, {
            "return_url": editor_url,
            "name": "Picker-created experiment",
            "recording_type_query": self.imaging_type.name,
        })
        experiment = Experiment.objects.get(name="Picker-created experiment")
        self.assertEqual(response.status_code, 302)
        destination = urlsplit(response["Location"])
        self.assertEqual(destination.path, reverse("lab:edit_selected_mice_all"))
        query = parse_qs(destination.query)
        self.assertEqual(query["selected_mouse"], ["Mouse 1"])
        self.assertEqual(query["mouse_editor_tab"], ["services"])
        self.assertEqual(query["recording_recording_type"], [str(self.imaging_type.pk)])
        self.assertEqual(query["recording_project"], [str(self.project.pk)])
        self.assertEqual(query["recording_experiment"], [str(experiment.pk)])

    def test_invalid_preselected_recording_type_is_ignored(self):
        response = self.client.get(
            self.add_experiment_url,
            {"recording_type": "not-an-id", "resume_recording": "1"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["form"]["recording_type_query"].value())

    def test_edit_experiment_updates_fields(self):
        response = self.client.post(
            reverse(
                "lab:edit_experiment",
                args=[self.project.pk, self.current_experiment.pk],
            ),
            {
                "return_url": self.experiments_url,
                "name": "Updated Tone Mapping",
                "recording_type_query": self.abr_type.name,
                "description": "Updated description",
                "start_date": "2026-05-01",
                "end_date": "2026-10-01",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], self.experiments_url)

        self.current_experiment.refresh_from_db()
        self.assertEqual(self.current_experiment.name, "Updated Tone Mapping")
        self.assertEqual(
            self.current_experiment.description,
            "Updated description",
        )
        self.assertEqual(self.current_experiment.recording_type, self.abr_type)
        self.assertEqual(self.current_experiment.start_date, date(2026, 5, 1))
        self.assertEqual(self.current_experiment.end_date, date(2026, 10, 1))
        self.assertFalse(self.current_experiment.archived)
        event = HistoryEvent.objects.get(
            record_type="experiment",
            record_id=str(self.current_experiment.pk),
        )
        self.assertEqual(event.action, "update")
        self.assertEqual(event.changes["name"]["to"], "Updated Tone Mapping")

    def test_edit_experiment_can_archive_experiment(self):
        response = self.client.post(
            reverse(
                "lab:edit_experiment",
                args=[self.project.pk, self.current_experiment.pk],
            ),
            {
                "return_url": self.experiments_url,
                "name": self.current_experiment.name,
                "recording_type_query": self.current_experiment.recording_type.name,
                "description": self.current_experiment.description,
                "start_date": "2026-01-10",
                "end_date": "2026-07-30",
                "archived": "on",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.current_experiment.refresh_from_db()
        self.assertTrue(self.current_experiment.archived)
        event = HistoryEvent.objects.get(
            record_type="experiment",
            record_id=str(self.current_experiment.pk),
        )
        self.assertEqual(event.action, "archive")
        self.assertEqual(event.changes["archived"], {"from": False, "to": True})

        response = self.client.get(self.experiments_url)
        current_experiment_names = [
            str(row["cells"][0]["value"])
            for row in response.context["table"]["rows"]
        ]
        self.assertNotIn(
            self.current_experiment.name,
            current_experiment_names,
        )

        response = self.client.get(f"{self.experiments_url}?status=archived")
        self.assertContains(response, self.current_experiment.name)

    def test_edit_experiment_can_restore_archived_experiment(self):
        response = self.client.post(
            reverse(
                "lab:edit_experiment",
                args=[self.project.pk, self.archived_experiment.pk],
            ),
            {
                "name": self.archived_experiment.name,
                "recording_type_query": self.archived_experiment.recording_type.name,
                "description": self.archived_experiment.description,
                "start_date": "2025-03-05",
                "end_date": "2025-12-20",
            },
        )
        self.assertEqual(response.status_code, 302)
        event = HistoryEvent.objects.get(
            record_type="experiment",
            record_id=str(self.archived_experiment.pk),
        )
        self.assertEqual(event.action, "restore")
        self.assertEqual(event.changes["archived"], {"from": True, "to": False})

    def test_edit_experiment_is_project_scoped(self):
        response = self.client.get(
            reverse(
                "lab:edit_experiment",
                args=[self.other_project.pk, self.current_experiment.pk],
            )
        )

        self.assertEqual(response.status_code, 404)


@override_settings(ALLOWED_HOSTS=["testserver", "localhost"])
class ServicesPageTests(AuthenticatedTestCase):
    def setUp(self):
        self.services_url = reverse("lab:services_page")
        self.services_project = Project.objects.get(
            name="Services",
            is_service=True,
        )
        self.genotyping_type = RecordingType.objects.get(slug="genotyping")
        self.genotyping_experiment = Experiment.objects.get(
            project=self.services_project,
            name="Genotyping",
        )

    def test_services_page_renders_service_experiment_cards(self):
        response = self.client.get(self.services_url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Genotyping")
        self.assertContains(
            response,
            reverse(
                "lab:recordings_page",
                args=[
                    self.services_project.pk,
                    self.genotyping_experiment.pk,
                ],
            ),
        )
        self.assertNotContains(response, "Add an experiment")
        self.assertNotContains(response, "experiments-table")
        self.assertNotContains(response, "Archived")

    def test_services_page_hides_archived_services(self):
        archived_experiment = Experiment.objects.create(
            project=self.services_project,
            name="Retired assay",
            recording_type=self.genotyping_type,
            archived=True,
        )

        response = self.client.get(self.services_url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.genotyping_experiment.name)
        self.assertNotContains(response, archived_experiment.name)
        self.assertNotContains(response, "Archived")

        response = self.client.get(f"{self.services_url}?status=archived")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.genotyping_experiment.name)
        self.assertNotContains(response, archived_experiment.name)
        self.assertNotContains(response, "Archived")

    def test_services_page_repairs_builtin_services_project(self):
        Project.objects.filter(pk=self.services_project.pk).update(
            active=False,
            is_service=False,
            description="",
        )

        response = self.client.get(self.services_url)

        self.assertEqual(response.status_code, 200)
        self.services_project.refresh_from_db()
        self.assertTrue(self.services_project.active)
        self.assertTrue(self.services_project.is_service)
        self.assertTrue(self.services_project.description)
        self.assertContains(response, self.genotyping_experiment.name)

    def test_public_project_routes_hide_service_project(self):
        response = self.client.get(
            reverse("lab:experiments_page", args=[self.services_project.pk])
        )

        self.assertRedirects(response, self.services_url)

        response = self.client.get(
            reverse("lab:add_experiment", args=[self.services_project.pk])
        )

        self.assertEqual(response.status_code, 404)

        response = self.client.get(
            reverse(
                "lab:edit_experiment",
                args=[
                    self.services_project.pk,
                    self.genotyping_experiment.pk,
                ],
            )
        )

        self.assertEqual(response.status_code, 404)

        response = self.client.get(
            reverse("lab:edit_project", args=[self.services_project.pk])
        )

        self.assertEqual(response.status_code, 404)

    def test_service_recordings_page_links_back_to_services(self):
        response = self.client.get(
            reverse(
                "lab:recordings_page",
                args=[
                    self.services_project.pk,
                    self.genotyping_experiment.pk,
                ],
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'href="{self.services_url}"')
        self.assertContains(response, "Services")
        self.assertNotContains(response, "Experiment Page")
