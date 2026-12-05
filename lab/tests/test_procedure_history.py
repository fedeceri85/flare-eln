from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from ..history import track_procedure_changes
from ..models import HistoryEvent, Mouse, Procedure, ProcedureType, Protocol


@override_settings(ALLOWED_HOSTS=["testserver"])
class ProcedureHistoryTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="procedure-historian")
        self.client.force_login(self.user)
        self.protocol = Protocol.objects.create(
            protocol_number=982,
            licence_reference="PROCEDURE-HISTORY",
            name="Procedure history",
        )
        self.mouse = Mouse.objects.create(mouse_id="PROCEDURE-HISTORY-1", protocol=self.protocol)
        self.procedure_type = ProcedureType.objects.create(name="Surgery")

    def test_create_update_and_noop_use_append_only_procedure_events(self):
        with track_procedure_changes(actor=self.user, source="web") as history:
            procedure = Procedure.objects.create(mouse=self.mouse, procedure_type=self.procedure_type)
            history.created(procedure)

        created = HistoryEvent.objects.get(record_type="procedure")
        self.assertEqual(created.action, "create")
        self.assertEqual(created.record_id, str(procedure.pk))
        self.assertEqual(created.record_label, "Surgery")
        self.assertEqual(created.actor, self.user)

        with track_procedure_changes(actor=self.user, source="web", procedures=[procedure]):
            procedure.notes = "Post-operative observation"
            procedure.save(update_fields=["notes"])

        updated = HistoryEvent.objects.filter(record_type="procedure").first()
        self.assertEqual(updated.action, "update")
        self.assertEqual(
            updated.changes["notes"],
            {"from": "", "to": "Post-operative observation"},
        )

        count = HistoryEvent.objects.filter(record_type="procedure").count()
        with track_procedure_changes(actor=self.user, source="web", procedures=[procedure]):
            pass
        self.assertEqual(HistoryEvent.objects.filter(record_type="procedure").count(), count)

    def test_edit_and_cancellation_are_captured_and_rendered_in_animal_history(self):
        procedure = Procedure.objects.create(mouse=self.mouse, procedure_type=self.procedure_type)
        edit_url = reverse("lab:edit_mouse_procedure", args=[self.mouse.pk, procedure.pk])
        response = self.client.post(edit_url, {
            "procedure_type": self.procedure_type.pk,
            "date": "",
            "lab_member": "AB",
            "notes": "Corrected notes",
        })
        self.assertEqual(response.status_code, 302)

        cancel_url = reverse("lab:cancel_mouse_procedure", args=[self.mouse.pk, procedure.pk])
        response = self.client.post(cancel_url, {
            "cancellation_reason": "Entered against the wrong animal",
            "return_url": reverse("lab:animal_summary", args=[self.mouse.pk]),
        })
        self.assertEqual(response.status_code, 302)

        self.assertFalse(Procedure.objects.filter(pk=procedure.pk).exists())
        retained = Procedure.all_objects.get(pk=procedure.pk)
        self.assertEqual(retained.cancelled_by, self.user)
        self.assertEqual(retained.cancellation_reason, "Entered against the wrong animal")
        self.assertIsNotNone(retained.cancelled_at)
        self.assertFalse(self.mouse.procedures.exists())

        events = list(HistoryEvent.objects.filter(record_type="procedure").order_by("occurred_at"))
        self.assertEqual([event.action for event in events], ["update", "cancel"])
        self.assertEqual(events[-1].reason, "Entered against the wrong animal")

        history = self.client.get(
            reverse("lab:animal_summary", args=[self.mouse.pk]),
            {"mouse_editor_tab": "history"},
        )
        self.assertContains(history, "Procedure — Surgery")
        self.assertContains(history, "Cancelled")
        self.assertContains(history, "Entered against the wrong animal")
        self.assertEqual(history.context["procedures"], [])

    def test_cancellation_requires_a_reason_and_leaves_the_record_active_on_failure(self):
        procedure = Procedure.objects.create(mouse=self.mouse, procedure_type=self.procedure_type)
        response = self.client.post(
            reverse("lab:cancel_mouse_procedure", args=[self.mouse.pk, procedure.pk]),
            {"cancellation_reason": ""},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Procedure.objects.filter(pk=procedure.pk).exists())
        self.assertFalse(HistoryEvent.objects.filter(record_type="procedure").exists())
