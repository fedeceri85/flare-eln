"""Saved dates must render in ISO format so <input type="date"> shows them.

Django renders dates in the locale format (DD/MM/YYYY for en-gb), which a
browser date picker treats as empty, so saving the edit form erased the date.
"""

from datetime import date

from django.test import override_settings
from django.urls import reverse

from ..models import Experiment, Project, Recording, RecordingField, RecordingType
from ._support import AuthenticatedTestCase


@override_settings(ALLOWED_HOSTS=["testserver"])
class DateInputRenderingTests(AuthenticatedTestCase):
    def setUp(self):
        self.kind = RecordingType.objects.create(name="Dated", slug="dated")
        self.field = RecordingField.objects.create(
            recording_type=self.kind,
            key="surgery_date",
            label="Surgery date",
            data_type=RecordingField.DATE,
        )
        self.project = Project.objects.create(
            name="Dated project",
            start_date=date(2026, 1, 15),
            end_date=date(2027, 6, 30),
        )
        self.experiment = Experiment.objects.create(
            project=self.project, name="Dated experiment", recording_type=self.kind,
        )
        self.recording = Recording.objects.create(
            experiment=self.experiment,
            recording_type=self.kind,
            recording_date=date(2026, 12, 4),
            values={"surgery_date": "2026-11-20"},
        )
        self.edit_url = reverse(
            "lab:edit_recording",
            args=[self.project.pk, self.experiment.pk, self.recording.pk],
        )

    def test_edit_recording_shows_saved_custom_date(self):
        response = self.client.get(self.edit_url)
        self.assertContains(
            response,
            f'name="value_{self.field.pk}" value="2026-11-20"',
            html=False,
        )
        self.assertNotContains(response, "20/11/2026")

    def test_resaving_edit_recording_keeps_custom_date(self):
        response = self.client.get(self.edit_url)
        form = response.context["form"]

        def submitted(bound_field):
            # Post what a browser sends: the rendered value, except that an
            # <input type="date"> discards anything that is not YYYY-MM-DD.
            html = bound_field.as_widget()
            value = html.split('value="', 1)[1].split('"', 1)[0] if 'value="' in html else ""
            if 'type="date"' in html:
                try:
                    date.fromisoformat(value)
                except ValueError:
                    return ""
            return value

        data = {name: submitted(form[name]) for name in form.fields}
        self.client.post(self.edit_url, data)
        self.recording.refresh_from_db()
        self.assertEqual(self.recording.values.get("surgery_date"), "2026-11-20")

    def test_edit_project_shows_saved_dates(self):
        response = self.client.get(reverse("lab:edit_project", args=[self.project.pk]))
        self.assertContains(response, 'value="2026-01-15"', html=False)
        self.assertContains(response, 'value="2027-06-30"', html=False)
