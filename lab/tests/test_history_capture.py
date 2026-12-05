from django.contrib.auth import get_user_model
from django.db import transaction
from django.test import TestCase, override_settings
from django.urls import reverse

from ..forms import individual_mouse_field_prefix
from ..history import track_animal_changes
from ..models import HistoryEvent, Mouse, Protocol
from ..views.mice import rename_mouse_identity


@override_settings(ALLOWED_HOSTS=["testserver"])
class AnimalHistoryCaptureTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="history-actor")
        self.client.force_login(self.user)
        self.protocol = Protocol.objects.create(
            protocol_number=981,
            licence_reference="HISTORY",
            name="History capture",
        )

    def test_create_update_noop_and_rollback(self):
        with track_animal_changes(actor=self.user, source="web") as history:
            mouse = Mouse.objects.create(mouse_id="HISTORY-1", protocol=self.protocol)
            history.created(mouse)

        created = HistoryEvent.objects.get()
        self.assertEqual(created.action, "create")
        self.assertIsNone(created.before)
        self.assertEqual(created.after["mouse_id"], "HISTORY-1")
        self.assertEqual(created.actor, self.user)
        self.assertEqual(created.actor_name, "history-actor")

        with track_animal_changes(actor=self.user, source="web", mice=[mouse]):
            mouse.notes = "Recorded change"
            mouse.save(update_fields=["notes"])

        updated = HistoryEvent.objects.first()
        self.assertEqual(updated.action, "update")
        self.assertEqual(
            updated.changes["notes"],
            {"from": "", "to": "Recorded change"},
        )

        count = HistoryEvent.objects.count()
        with track_animal_changes(actor=self.user, source="web", mice=[mouse]):
            pass
        self.assertEqual(HistoryEvent.objects.count(), count)

        try:
            with track_animal_changes(actor=self.user, source="web", mice=[mouse]):
                mouse.notes = "Rolled back"
                mouse.save(update_fields=["notes"])
                raise ValueError("rollback")
        except ValueError:
            pass
        mouse.refresh_from_db()
        self.assertEqual(mouse.notes, "Recorded change")
        self.assertEqual(HistoryEvent.objects.count(), count)

    def test_rename_keeps_one_identity_and_records_only_final_id(self):
        mouse = Mouse.objects.create(mouse_id="OLD-ID", protocol=self.protocol)

        renamed = rename_mouse_identity(
            mouse.pk,
            "NEW-ID",
            actor=self.user,
            source="web",
        )

        event = HistoryEvent.objects.get()
        self.assertEqual(event.action, "update")
        self.assertEqual(
            event.changes["mouse_id"],
            {"from": "OLD-ID", "to": "NEW-ID"},
        )
        self.assertNotIn("rename-", str(event.before))
        self.assertNotIn("rename-", str(event.after))
        self.assertEqual(event.record_id, str(renamed.sharing_identity.pk))

    def test_parent_deletion_records_parent_and_direct_child_in_one_batch(self):
        parent = Mouse.objects.create(mouse_id="PARENT", protocol=self.protocol, sex="F")
        child = Mouse.objects.create(
            mouse_id="CHILD",
            protocol=self.protocol,
            mother=parent,
        )

        with track_animal_changes(
            actor=self.user,
            source="web",
            mice=[parent],
            include_children=True,
        ):
            parent.delete()

        events = list(HistoryEvent.objects.order_by("record_label"))
        self.assertEqual([event.record_label for event in events], ["CHILD", "PARENT"])
        self.assertEqual({event.batch_id for event in events}, {events[0].batch_id})
        child_event, parent_event = events
        self.assertEqual(parent_event.action, "delete")
        self.assertIsNone(parent_event.after)
        self.assertEqual(
            child_event.changes["mother"],
            {"from": "PARENT", "to": None},
        )
        child.refresh_from_db()
        self.assertIsNone(child.mother_id)

    def test_web_id_swap_has_one_event_per_animal_and_authenticated_actor(self):
        first = Mouse.objects.create(mouse_id="FIRST", protocol=self.protocol)
        second = Mouse.objects.create(mouse_id="SECOND", protocol=self.protocol)
        data = {
            "selected_mouse": [first.pk, second.pk],
            "apply_bulk_edit": "1",
            "confirm_mouse_ids": "on",
            f"{individual_mouse_field_prefix(first)}_mouse_id": second.pk,
            f"{individual_mouse_field_prefix(second)}_mouse_id": first.pk,
        }

        response = self.client.post(reverse("lab:edit_selected_mice_all"), data)

        self.assertEqual(response.status_code, 302)
        events = list(HistoryEvent.objects.order_by("record_id"))
        self.assertEqual(len(events), 2)
        self.assertEqual({event.actor_id for event in events}, {self.user.pk})
        self.assertEqual({event.source for event in events}, {"web"})
        self.assertEqual(len({event.batch_id for event in events}), 1)
        self.assertEqual(
            {event.changes["mouse_id"]["from"] for event in events},
            {"FIRST", "SECOND"},
        )
        self.assertFalse(any("rename-" in str(event.after) for event in events))

    def test_outer_transaction_rollback_removes_written_history(self):
        mouse = Mouse.objects.create(mouse_id="OUTER-ROLLBACK", protocol=self.protocol)

        try:
            with transaction.atomic():
                with track_animal_changes(actor=self.user, source="web", mice=[mouse]):
                    mouse.notes = "Temporary"
                    mouse.save(update_fields=["notes"])
                self.assertEqual(HistoryEvent.objects.count(), 1)
                raise ValueError("rollback outer transaction")
        except ValueError:
            pass

        mouse.refresh_from_db()
        self.assertEqual(mouse.notes, "")
        self.assertFalse(HistoryEvent.objects.exists())
