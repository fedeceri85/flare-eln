from datetime import date

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import override_settings
from django.urls import reverse

from ..forms.recordings import RecordingForm
from ..history import recording_snapshot
from ..models import Experiment, Project, Recording, RecordingField, RecordingType
from ..recording_reports import recording_report_data
from ..spreadsheet_import.mapping import typed_value
from ._support import AuthenticatedTestCase


@override_settings(ALLOWED_HOSTS=["testserver"])
class RecordingUserFieldTests(AuthenticatedTestCase):
    def setUp(self):
        self.person = get_user_model().objects.create_user(
            username="ada", first_name="Ada", last_name="Lovelace",
        )
        self.person.appearance.colour = "#663399"
        self.person.appearance.save(update_fields=["colour"])
        self.kind = RecordingType.objects.create(name="Attributed", slug="attributed")
        self.field = RecordingField.objects.create(
            recording_type=self.kind,
            key="operator",
            label="Operator",
            data_type=RecordingField.USER_OR_TEXT,
            display_in_table=True,
            filterable=True,
        )
        self.project = Project.objects.create(name="Attributed project")
        self.experiment = Experiment.objects.create(
            project=self.project, name="Attributed experiment", recording_type=self.kind,
        )
        self.url = reverse("lab:recordings_page", args=[self.project.pk, self.experiment.pk])

    def form(self, value, instance=None):
        return RecordingForm(
            data={
                "mice": "",
                "recording_date": "2026-12-04",
                "data_paths": "",
                "notes": "",
                f"value_{self.field.pk}": value,
            },
            experiment=self.experiment,
            instance=instance,
            owner=self.user,
        )

    def create(self, value):
        form = self.form(value)
        self.assertTrue(form.is_valid(), form.errors)
        return form.save()

    def test_username_is_stored_as_linked_value_and_renders_as_initials_tag(self):
        form = self.form("ada")
        self.assertTrue(form.is_valid(), form.errors)
        recording = form.save()
        self.assertEqual(recording.values["operator"], {
            "user_id": self.person.pk,
            "text": "AL",
            "username": "ada",
        })

        response = self.client.get(self.url)
        self.assertContains(response, "Operator")
        self.assertContains(response, ">AL</span>", html=False)
        self.assertContains(response, "--user-tag-bg:#663399")

        edit_form = RecordingForm(experiment=self.experiment, instance=recording)
        self.assertIn('value="ada"', str(edit_form[f"value_{self.field.pk}"]))
        snapshot, _labels = recording_snapshot(recording)
        self.assertEqual(snapshot["value:operator"], "AL (ada)")

    def test_unmatched_text_uses_white_neutral_tag_and_remains_text(self):
        form = self.form("External scientist")
        self.assertTrue(form.is_valid(), form.errors)
        recording = form.save()
        self.assertEqual(recording.values["operator"], "External scientist")
        response = self.client.get(self.url)
        self.assertContains(response, "user-tag--neutral")
        self.assertContains(response, "External scientist")

    def test_deleted_linked_user_falls_back_to_the_stored_white_tag(self):
        recording = self.create("ada")
        self.person.delete()
        recording.refresh_from_db()
        self.assertEqual(recording.values["operator"]["text"], "AL")
        response = self.client.get(self.url)
        self.assertContains(response, "user-tag--neutral")
        self.assertContains(response, ">AL</span>", html=False)

    def test_spreadsheet_values_resolve_exact_username_or_remain_text(self):
        field = RecordingForm(experiment=self.experiment).fields[f"value_{self.field.pk}"]
        self.assertEqual(typed_value("ada", field, "DMY")["user_id"], self.person.pk)
        self.assertEqual(typed_value("Visiting scientist", field, "DMY"), "Visiting scientist")

    def test_filter_sort_and_export_use_the_human_readable_value(self):
        linked = self.create("ada")
        text = self.create("External scientist")

        filtered = self.client.get(self.url, {f"field_{self.field.pk}": "ada"})
        ids = [int(row["id"].removeprefix("recording-")) for row in filtered.context["table"]["rows"]]
        self.assertEqual(ids, [linked.pk])

        sorted_page = self.client.get(self.url, {"sort": "field:operator", "direction": "asc"})
        ids = [int(row["id"].removeprefix("recording-")) for row in sorted_page.context["table"]["rows"]]
        self.assertEqual(ids, [linked.pk, text.pk])

        report = recording_report_data(self.experiment, [linked, text])
        operator_index = report["headings"].index("Operator")
        self.assertEqual([row[operator_index] for row in report["rows"]], ["AL", "External scientist"])

    def test_invalid_structured_values_are_rejected(self):
        recording = Recording(
            experiment=self.experiment,
            recording_type=self.kind,
            owner=self.user,
            recording_date=date(2026, 12, 4),
            values={"operator": {"user_id": "not-an-id", "text": "AL"}},
        )
        with self.assertRaises(ValidationError):
            recording.full_clean()
