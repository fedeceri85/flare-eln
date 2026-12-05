from datetime import date

from django.test import override_settings
from django.urls import reverse

from ..forms import RecordingForm
from ..models import Experiment, HistoryEvent, Mouse, Procedure, ProcedureType, Project, Protocol, RecordingType
from ..views.reports import build_home_office_return_report
from ._support import AuthenticatedTestCase, create_recording


@override_settings(ALLOWED_HOSTS=["testserver", "localhost"])
class MouseArchivalTests(AuthenticatedTestCase):
    def setUp(self):
        self.protocol = Protocol.objects.create(
            protocol_number=984,
            licence_reference="ARCHIVE",
            name="Archive protocol",
        )
        self.mouse = Mouse.objects.create(
            mouse_id="ARCHIVE-1",
            protocol=self.protocol,
            status="Deceased",
            protocol_start_date=date(2026, 1, 1),
        )
        self.procedure = Procedure.objects.create(
            mouse=self.mouse,
            procedure_type=ProcedureType.objects.create(name="Archive surgery"),
        )
        self.recording_type = RecordingType.objects.get(slug="imaging")
        self.project = Project.objects.create(name="Archive project")
        self.experiment = Experiment.objects.create(
            project=self.project,
            name="Archive experiment",
            recording_type=self.recording_type,
        )
        self.recording = create_recording(
            mouse=self.mouse,
            experiment=self.experiment,
            recording_type=self.recording_type,
            recording_date=date(2026, 1, 2),
        )

    def delete(self):
        return self.client.post(
            reverse("lab:delete_mouse", args=[self.mouse.pk]),
            {"confirm_mouse_id": self.mouse.pk, "return_url": reverse("lab:mice_page")},
        )

    def test_delete_archives_related_record_and_creates_history(self):
        response = self.delete()

        self.assertEqual(response.status_code, 302)
        self.assertFalse(Mouse.objects.filter(pk=self.mouse.pk).exists())
        archived = Mouse.all_objects.get(pk=self.mouse.pk)
        self.assertIsNotNone(archived.archived_at)
        self.assertTrue(Procedure.objects.filter(pk=self.procedure.pk).exists())
        self.assertTrue(self.recording.mice(manager="all_objects").filter(pk=self.mouse.pk).exists())
        event = HistoryEvent.objects.get(record_type="animal", action="delete")
        self.assertEqual(event.actor, self.user)
        self.assertIsNotNone(event.changes["archived_at"]["to"])

    def test_archived_summary_is_read_only_and_restore_preserves_status(self):
        self.delete()

        summary = self.client.get(reverse("lab:animal_summary", args=[self.mouse.pk]))
        self.assertEqual(summary.status_code, 200)
        self.assertContains(summary, "Deleted animal")
        self.assertContains(summary, "Restore animal")
        self.assertNotContains(summary, "Edit animals")

        response = self.client.post(
            reverse("lab:restore_mouse", args=[self.mouse.pk]),
            {"return_url": reverse("lab:archived_mice")},
        )
        self.assertEqual(response.status_code, 302)
        restored = Mouse.objects.get(pk=self.mouse.pk)
        self.assertIsNone(restored.archived_at)
        self.assertEqual(restored.status, "Deceased")
        self.assertTrue(Procedure.objects.filter(pk=self.procedure.pk).exists())
        self.assertTrue(self.recording.mice.filter(pk=self.mouse.pk).exists())
        self.assertEqual(
            list(HistoryEvent.objects.filter(record_type="animal").order_by("occurred_at").values_list("action", flat=True)),
            ["delete", "restore"],
        )

    def test_archive_page_filters_and_recording_display_label_deleted_animal(self):
        self.delete()

        archive = self.client.get(reverse("lab:archived_mice"), {"animal_id": "ARCHIVE-1"})
        self.assertContains(archive, "ARCHIVE-1")
        self.assertContains(archive, "Archive protocol")
        absent = self.client.get(reverse("lab:archived_mice"), {"animal_id": "not-present"})
        self.assertNotContains(absent, "ARCHIVE-1")

        recordings = self.client.get(
            reverse("lab:recordings_page", args=[self.project.pk, self.experiment.pk]),
        )
        self.assertContains(recordings, "<s>ARCHIVE-1</s>", html=True)
        self.assertContains(recordings, "Deleted")

    def test_recording_form_preserves_existing_archived_link_but_new_forms_exclude_it(self):
        self.delete()

        edit_form = RecordingForm(experiment=self.experiment, instance=self.recording)
        self.assertEqual(edit_form.selected_mouse_ids(), [self.mouse.pk])
        self.assertEqual([mouse.pk for mouse in edit_form.selected_mice_for_display()], [self.mouse.pk])
        self.assertTrue(edit_form.mouse_queryset.filter(pk=self.mouse.pk).exists())
        add_form = RecordingForm(experiment=self.experiment)
        self.assertFalse(add_form.mouse_queryset.filter(pk=self.mouse.pk).exists())

    def test_archived_animal_is_excluded_from_home_office_return(self):
        active_report = build_home_office_return_report(
            self.protocol.licence_reference,
            date(2026, 1, 1),
            date(2026, 12, 31),
            "table",
        )
        self.assertEqual(active_report["total"]["total"], 1)

        self.delete()
        archived_report = build_home_office_return_report(
            self.protocol.licence_reference,
            date(2026, 1, 1),
            date(2026, 12, 31),
            "table",
        )
        self.assertEqual(archived_report["total"]["total"], 0)
