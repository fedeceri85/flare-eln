from datetime import date

from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse
from django.utils.html import strip_tags

from ..animal_summary import build_animal_summary
from ..forms.recordings import RecordingForm
from ..history import recording_snapshot
from ..models import (
    Experiment, Mouse, Project, Protocol, Recording, RecordingField, RecordingType,
)
from ..recording_reports import recording_report_data
from ..spreadsheet_import.mapping import typed_value
from ._support import AuthenticatedTestCase


@override_settings(ALLOWED_HOSTS=["testserver"])
class UserFullNameFieldTests(AuthenticatedTestCase):
    """"User (full name) or text" behaves like "User or text" but shows full names."""

    def setUp(self):
        self.person = get_user_model().objects.create_user(
            username="ada", first_name="Ada", last_name="Lovelace",
        )
        self.kind = RecordingType.objects.create(name="Named", slug="named")
        self.field = RecordingField.objects.create(
            recording_type=self.kind,
            key="operator",
            label="Operator",
            data_type=RecordingField.USER_FULLNAME_OR_TEXT,
            display_in_table=True,
            filterable=True,
        )
        self.project = Project.objects.create(name="Named project")
        self.experiment = Experiment.objects.create(
            project=self.project, name="Named experiment", recording_type=self.kind,
        )
        self.url = reverse("lab:recordings_page", args=[self.project.pk, self.experiment.pk])

    def create(self, value):
        form = RecordingForm(
            data={
                "mice": "",
                "recording_date": "2026-12-04",
                "data_paths": "",
                "notes": "",
                f"value_{self.field.pk}": value,
            },
            experiment=self.experiment,
            owner=self.user,
        )
        self.assertTrue(form.is_valid(), form.errors)
        return form.save()

    def test_linked_user_is_stored_and_shown_by_full_name(self):
        recording = self.create("ada")
        self.assertEqual(recording.values["operator"], {
            "user_id": self.person.pk,
            "text": "Ada Lovelace",
            "username": "ada",
        })
        response = self.client.get(self.url)
        self.assertContains(response, ">Ada Lovelace</span>", html=False)

        edit_form = RecordingForm(experiment=self.experiment, instance=recording)
        self.assertIn('value="ada"', str(edit_form[f"value_{self.field.pk}"]))
        snapshot, _labels = recording_snapshot(recording)
        self.assertEqual(snapshot["value:operator"], "Ada Lovelace (ada)")

    def test_free_text_filter_sort_export_and_import(self):
        linked = self.create("ada")
        text = self.create("External scientist")

        filtered = self.client.get(self.url, {f"field_{self.field.pk}": "Lovelace"})
        ids = [int(row["id"].removeprefix("recording-")) for row in filtered.context["table"]["rows"]]
        self.assertEqual(ids, [linked.pk])

        report = recording_report_data(self.experiment, [linked, text])
        index = report["headings"].index("Operator")
        self.assertEqual(
            [row[index] for row in report["rows"]],
            ["Ada Lovelace", "External scientist"],
        )

        field = RecordingForm(experiment=self.experiment).fields[f"value_{self.field.pk}"]
        self.assertEqual(typed_value("ada", field, "DMY")["text"], "Ada Lovelace")
        self.assertEqual(typed_value("Visitor", field, "DMY"), "Visitor")


@override_settings(ALLOWED_HOSTS=["testserver"])
class AddedByInitialsTests(AuthenticatedTestCase):
    """Every "Added by" column shows initials rather than names or logins."""

    def setUp(self):
        self.user.first_name, self.user.last_name = "Grace", "Hopper"
        self.user.save(update_fields=["first_name", "last_name"])
        self.kind = RecordingType.objects.create(name="Plain", slug="plain")
        self.project = Project.objects.create(name="Plain project")
        self.experiment = Experiment.objects.create(
            project=self.project, name="Plain experiment", recording_type=self.kind,
        )
        self.recording = Recording.objects.create(
            experiment=self.experiment,
            recording_type=self.kind,
            owner=self.user,
            recording_date=date(2026, 12, 4),
        )
        self.protocol = Protocol.objects.first() or Protocol.objects.create(
            licence_reference="PP0000000", protocol_number=1, name="Test protocol",
        )
        self.mouse = Mouse.objects.create(
            mouse_id="GH-001", protocol=self.protocol, added_by=self.user,
        )

    def added_by_values(self, response):
        table = response.context["table"]
        index = [column.get("label") for column in table["columns"]].index("Added by")
        return [strip_tags(str(row["cells"][index]["value"])) for row in table["rows"]]

    def test_recordings_table_and_export_use_initials(self):
        response = self.client.get(
            reverse("lab:recordings_page", args=[self.project.pk, self.experiment.pk]),
        )
        self.assertEqual(self.added_by_values(response), ["GH"])
        report = recording_report_data(self.experiment, [self.recording])
        self.assertEqual(report["rows"][0][report["headings"].index("Added by")], "GH")

    def test_animals_table_and_summary_use_initials(self):
        response = self.client.get(reverse("lab:mice_page"), {"show_current_year": "0"})
        self.assertEqual(self.added_by_values(response), ["GH"])
        summary = build_animal_summary([self.mouse])
        added_by = next(
            field for group in summary["summary_groups"] for field in group["fields"]
            if field["label"] == "Added by"
        )
        self.assertIn("GH", str(added_by))
        self.assertNotIn("Grace Hopper", str(added_by))
