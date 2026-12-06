from pathlib import Path
import tempfile

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from .test_recording_images import upload
from ..history import build_animal_history_tables
from ..models import (
    Experiment,
    HistoryEvent,
    Mouse,
    Project,
    Protocol,
    Recording,
    RecordingField,
    RecordingType,
)


@override_settings(ALLOWED_HOSTS=["testserver"])
class RecordingHistoryTests(TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.media_root = Path(self.directory.name).resolve() / "recordings"
        self.settings_override = override_settings(
            RECORDING_MEDIA_ROOT=self.media_root,
            RECORDING_MEDIA_BOUNDARY="",
        )
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.user = get_user_model().objects.create_user(username="recording-historian")
        self.client.force_login(self.user)
        self.protocol = Protocol.objects.create(
            protocol_number=986,
            licence_reference="RECORDING-HISTORY",
            name="Recording history",
        )
        self.mouse_1 = Mouse.objects.create(mouse_id="RECORDING-HISTORY-1", protocol=self.protocol)
        self.mouse_2 = Mouse.objects.create(mouse_id="RECORDING-HISTORY-2", protocol=self.protocol)
        self.recording_type = RecordingType.objects.create(name="Assay", slug="history-assay")
        self.measurement = RecordingField.objects.create(
            recording_type=self.recording_type,
            key="measurement",
            label="Measurement",
            units="mV",
            data_type=RecordingField.FLOAT,
        )
        self.project = Project.objects.create(name="Recording history project")
        self.experiment = Experiment.objects.create(
            project=self.project,
            name="Recording history experiment",
            recording_type=self.recording_type,
        )
        self.add_url = reverse(
            "lab:add_recording",
            args=[self.project.pk, self.experiment.pk],
        )

    def recording_data(self, *, mice=None, notes="Initial note", measurement="2.5"):
        return {
            "recording_date": "2026-12-01",
            "mice": "\n".join(mouse.pk for mouse in (mice or [self.mouse_1, self.mouse_2])),
            "data_paths": "/data/assay/run-1",
            "notes": notes,
            f"value_{self.measurement.pk}": measurement,
        }

    def create_through_view(self, **overrides):
        data = self.recording_data(**overrides)
        response = self.client.post(self.add_url, data)
        self.assertEqual(response.status_code, 302)
        return Recording.objects.get()

    def test_web_create_records_complete_history_and_animal_links(self):
        recording = self.create_through_view()
        event = HistoryEvent.objects.get(record_type="recording")

        self.assertEqual(event.action, "create")
        self.assertEqual(event.actor, self.user)
        self.assertEqual(event.source, "web")
        self.assertEqual(event.after["animals"], [self.mouse_1.pk, self.mouse_2.pk])
        self.assertEqual(event.changes["value:measurement"]["label"], "Measurement (mV)")
        self.assertEqual(
            set(event.animal_identities.values_list("mouse_id", flat=True)),
            {self.mouse_1.pk, self.mouse_2.pk},
        )

        edit_url = reverse(
            "lab:edit_recording",
            args=[self.project.pk, self.experiment.pk, recording.pk],
        )
        edit_page = self.client.get(edit_url)
        self.assertContains(edit_page, 'id="recording-history-title"')
        self.assertContains(edit_page, "Measurement (mV)")
        self.assertContains(edit_page, "2.5")
        recordings_page = self.client.get(reverse("lab:recordings_page", args=[self.project.pk, self.experiment.pk]))
        self.assertNotContains(recordings_page, f"/recordings/{recording.pk}/history/")
        self.assertNotContains(recordings_page, ">History<")

    def test_edit_tracks_only_changes_and_links_removed_animals(self):
        recording = self.create_through_view()
        edit_url = reverse(
            "lab:edit_recording",
            args=[self.project.pk, self.experiment.pk, recording.pk],
        )
        response = self.client.post(
            edit_url,
            self.recording_data(mice=[self.mouse_2], notes="Corrected note"),
        )
        self.assertEqual(response.status_code, 302)
        updated = HistoryEvent.objects.filter(record_type="recording", action="update").get()
        self.assertEqual(set(updated.changes), {"animals", "notes"})
        self.assertEqual(
            set(updated.animal_identities.values_list("mouse_id", flat=True)),
            {self.mouse_1.pk, self.mouse_2.pk},
        )

        count = HistoryEvent.objects.filter(record_type="recording").count()
        self.assertEqual(
            self.client.post(
                edit_url,
                self.recording_data(mice=[self.mouse_2], notes="Corrected note"),
            ).status_code,
            302,
        )
        self.assertEqual(HistoryEvent.objects.filter(record_type="recording").count(), count)
        removed_mouse_history = self.client.get(
            reverse("lab:animal_summary", args=[self.mouse_1.pk]),
            {"mouse_editor_tab": "history"},
        )
        self.assertContains(removed_mouse_history, "Corrected note")

    def test_attachment_add_and_remove_store_metadata_not_file_content(self):
        recording = self.create_through_view(mice=[self.mouse_1])
        images_url = reverse(
            "lab:recording_images",
            args=[self.project.pk, self.experiment.pk, recording.pk],
        )
        response = self.client.post(
            images_url,
            {"action": "upload", "images": [upload(name="trace.png")]},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 200)
        image = recording.images.get()
        added = HistoryEvent.objects.filter(record_type="recording", action="update").latest("occurred_at")
        self.assertEqual(added.changes["images"]["to"][0]["name"], "trace.png")
        self.assertNotIn("content", added.changes["images"]["to"][0])

        response = self.client.post(
            images_url,
            {"action": "remove", "image_id": image.pk},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 200)
        removed = HistoryEvent.objects.filter(record_type="recording", action="update").latest("occurred_at")
        self.assertEqual(removed.changes["images"]["from"][0]["name"], "trace.png")
        self.assertEqual(removed.changes["images"]["to"], [])

        # The animal's History tab can label attachment changes (images is a
        # reverse relation without a verbose_name).
        [table] = build_animal_history_tables([self.mouse_1])
        labels = {change["label"] for event in table["events"] for change in event["changes"]}
        self.assertIn("Images", labels)

    def test_physical_delete_retains_event_in_animal_history(self):
        recording = self.create_through_view(mice=[self.mouse_1])
        recording_id = recording.pk
        response = self.client.post(reverse(
            "lab:delete_recording",
            args=[self.project.pk, self.experiment.pk, recording.pk],
        ))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Recording.objects.filter(pk=recording_id).exists())
        deleted = HistoryEvent.objects.get(
            record_type="recording",
            record_id=str(recording_id),
            action="delete",
        )
        self.assertEqual(
            list(deleted.animal_identities.values_list("mouse_id", flat=True)),
            [self.mouse_1.pk],
        )
        animal_history = self.client.get(
            reverse("lab:animal_summary", args=[self.mouse_1.pk]),
            {"mouse_editor_tab": "history"},
        )
        self.assertContains(animal_history, "Recording — Assay")
        self.assertContains(animal_history, "Deleted")

    def test_bulk_delete_uses_one_batch_and_one_event_per_recording(self):
        first = self.create_through_view(mice=[self.mouse_1])
        second = Recording.objects.create(
            owner=self.user,
            experiment=self.experiment,
            recording_type=self.recording_type,
            recording_date="2026-12-02",
        )
        second.mice.add(self.mouse_2)
        url = reverse(
            "lab:delete_selected_recordings",
            args=[self.project.pk, self.experiment.pk],
        )
        response = self.client.post(url, {
            "selected_recording": [first.pk, second.pk],
            "confirm_delete": "yes",
        })
        self.assertEqual(response.status_code, 302)
        deleted = list(HistoryEvent.objects.filter(record_type="recording", action="delete"))
        self.assertEqual(len(deleted), 2)
        self.assertEqual(len({event.batch_id for event in deleted}), 1)
