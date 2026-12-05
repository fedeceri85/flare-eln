import uuid

from django.contrib.auth import get_user_model
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase

from ..models import HistoryEvent


class HistoryEventModelTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="history-user")

    def event(self, **overrides):
        values = {
            "record_type": "animal",
            "record_id": str(uuid.uuid4()),
            "record_label": "MOUSE-1",
            "action": "update",
            "source": "web",
            "actor": self.user,
            "actor_name": self.user.get_username(),
            "before": {"notes": "Before"},
            "after": {"notes": "After"},
            "changes": {"notes": {"from": "Before", "to": "After"}},
        }
        values.update(overrides)
        return HistoryEvent.objects.create(**values)

    def test_stores_generic_record_history_and_orders_newest_first(self):
        first = self.event(record_label="MOUSE-1")
        second = self.event(record_label="MOUSE-2", action="create", before=None)

        self.assertEqual(list(HistoryEvent.objects.all()), [second, first])
        self.assertEqual(second.actor, self.user)
        self.assertEqual(second.actor_name, "history-user")
        self.assertIsNone(second.before)
        self.assertEqual(str(second), f"animal {second.record_id}: create")

    def test_actor_name_survives_user_deletion(self):
        event = self.event()

        self.user.delete()
        event.refresh_from_db()

        self.assertIsNone(event.actor)
        self.assertEqual(event.actor_name, "history-user")

    def test_saved_events_cannot_be_changed_or_deleted(self):
        event = self.event()
        event.reason = "Changed later"

        with self.assertRaisesRegex(TypeError, "append-only"):
            event.save()
        with self.assertRaisesRegex(TypeError, "append-only"):
            event.delete()
        with self.assertRaisesRegex(TypeError, "append-only"):
            HistoryEvent.objects.filter(pk=event.pk).update(reason="Changed")
        with self.assertRaisesRegex(TypeError, "append-only"):
            HistoryEvent.objects.filter(pk=event.pk).delete()
        with self.assertRaisesRegex(TypeError, "append-only"):
            HistoryEvent.objects.bulk_update([event], ["reason"])

        event.refresh_from_db()
        self.assertEqual(event.reason, "")


class HistoryIdentityMigrationTests(TransactionTestCase):
    migrate_from = [("lab", "0079_workspacesettings")]
    migrate_to = [("lab", "0080_historyevent")]

    def setUp(self):
        super().setUp()
        self.executor = MigrationExecutor(connection)
        self.latest = self.executor.loader.graph.leaf_nodes()
        self.executor.migrate(self.migrate_from)
        old_apps = self.executor.loader.project_state(self.migrate_from).apps
        Protocol = old_apps.get_model("lab", "Protocol")
        Mouse = old_apps.get_model("lab", "Mouse")
        SharedAnimalIdentity = old_apps.get_model("lab", "SharedAnimalIdentity")
        protocol = Protocol.objects.create(
            protocol_number=980,
            licence_reference="HISTORY-MIGRATION",
            name="History migration",
        )
        shared_mouse = Mouse.objects.create(mouse_id="SHARED", protocol=protocol)
        Mouse.objects.create(mouse_id="UNSHARED", protocol=protocol)
        self.existing_identity_id = uuid.uuid4()
        SharedAnimalIdentity.objects.create(
            id=self.existing_identity_id,
            mouse=shared_mouse,
        )

    def tearDown(self):
        self.executor.loader.build_graph()
        self.executor.migrate(self.latest)
        super().tearDown()

    def test_backfills_missing_identities_without_replacing_existing_ones(self):
        self.executor.loader.build_graph()
        self.executor.migrate(self.migrate_to)
        apps = self.executor.loader.project_state(self.migrate_to).apps
        SharedAnimalIdentity = apps.get_model("lab", "SharedAnimalIdentity")
        HistoryEvent = apps.get_model("lab", "HistoryEvent")

        identities = {
            identity.mouse_id: identity.pk
            for identity in SharedAnimalIdentity.objects.exclude(mouse_id=None)
        }

        self.assertEqual(set(identities), {"SHARED", "UNSHARED"})
        self.assertEqual(identities["SHARED"], self.existing_identity_id)
        self.assertNotEqual(identities["UNSHARED"], self.existing_identity_id)
        self.assertFalse(HistoryEvent.objects.exists())


class ProcedureCancellationMigrationTests(TransactionTestCase):
    migrate_from = [("lab", "0080_historyevent")]
    migrate_to = [("lab", "0081_procedure_cancellation")]

    def setUp(self):
        super().setUp()
        self.executor = MigrationExecutor(connection)
        self.latest = self.executor.loader.graph.leaf_nodes()
        self.executor.migrate(self.migrate_from)
        old_apps = self.executor.loader.project_state(self.migrate_from).apps
        protocol = old_apps.get_model("lab", "Protocol").objects.create(
            protocol_number=983,
            licence_reference="PROCEDURE-CANCELLATION-MIGRATION",
            name="Procedure cancellation migration",
        )
        mouse = old_apps.get_model("lab", "Mouse").objects.create(
            mouse_id="PROCEDURE-CANCELLATION-MIGRATION-1",
            protocol=protocol,
        )
        procedure_type = old_apps.get_model("lab", "ProcedureType").objects.create(
            name="Existing procedure",
        )
        self.procedure_id = old_apps.get_model("lab", "Procedure").objects.create(
            mouse=mouse,
            procedure_type=procedure_type,
        ).pk

    def tearDown(self):
        self.executor.loader.build_graph()
        self.executor.migrate(self.latest)
        super().tearDown()

    def test_existing_procedures_remain_active_without_synthetic_history(self):
        self.executor.loader.build_graph()
        self.executor.migrate(self.migrate_to)
        apps = self.executor.loader.project_state(self.migrate_to).apps
        procedure = apps.get_model("lab", "Procedure").objects.get(pk=self.procedure_id)

        self.assertIsNone(procedure.cancelled_at)
        self.assertIsNone(procedure.cancelled_by_id)
        self.assertEqual(procedure.cancellation_reason, "")
        self.assertFalse(apps.get_model("lab", "HistoryEvent").objects.exists())


class MouseArchivalMigrationTests(TransactionTestCase):
    migrate_from = [("lab", "0081_procedure_cancellation")]
    migrate_to = [("lab", "0082_mouse_archival")]

    def setUp(self):
        super().setUp()
        self.executor = MigrationExecutor(connection)
        self.latest = self.executor.loader.graph.leaf_nodes()
        self.executor.migrate(self.migrate_from)
        old_apps = self.executor.loader.project_state(self.migrate_from).apps
        protocol = old_apps.get_model("lab", "Protocol").objects.create(
            protocol_number=985,
            licence_reference="MOUSE-ARCHIVAL-MIGRATION",
            name="Mouse archival migration",
        )
        self.mouse_id = old_apps.get_model("lab", "Mouse").objects.create(
            mouse_id="MOUSE-ARCHIVAL-MIGRATION-1",
            protocol=protocol,
        ).pk

    def tearDown(self):
        self.executor.loader.build_graph()
        self.executor.migrate(self.latest)
        super().tearDown()

    def test_existing_mice_remain_active_without_synthetic_history(self):
        self.executor.loader.build_graph()
        self.executor.migrate(self.migrate_to)
        apps = self.executor.loader.project_state(self.migrate_to).apps
        mouse = apps.get_model("lab", "Mouse").objects.get(pk=self.mouse_id)

        self.assertIsNone(mouse.archived_at)
        self.assertFalse(apps.get_model("lab", "HistoryEvent").objects.exists())


class RecordingHistoryMigrationTests(TransactionTestCase):
    migrate_from = [("lab", "0082_mouse_archival")]
    migrate_to = [("lab", "0083_historyevent_animal_identities")]

    def setUp(self):
        super().setUp()
        self.executor = MigrationExecutor(connection)
        self.latest = self.executor.loader.graph.leaf_nodes()
        self.executor.migrate(self.migrate_from)
        old_apps = self.executor.loader.project_state(self.migrate_from).apps
        recording_type = old_apps.get_model("lab", "RecordingType").objects.create(
            name="Existing recording type",
            slug="existing-recording-history-type",
        )
        project = old_apps.get_model("lab", "Project").objects.create(name="Existing project")
        experiment = old_apps.get_model("lab", "Experiment").objects.create(
            project=project,
            name="Existing experiment",
            recording_type=recording_type,
        )
        self.recording_id = old_apps.get_model("lab", "Recording").objects.create(
            experiment=experiment,
            recording_type=recording_type,
            recording_date="2026-12-01",
        ).pk

    def tearDown(self):
        self.executor.loader.build_graph()
        self.executor.migrate(self.latest)
        super().tearDown()

    def test_existing_recordings_remain_without_synthetic_history(self):
        self.executor.loader.build_graph()
        self.executor.migrate(self.migrate_to)
        apps = self.executor.loader.project_state(self.migrate_to).apps

        self.assertTrue(apps.get_model("lab", "Recording").objects.filter(pk=self.recording_id).exists())
        self.assertFalse(apps.get_model("lab", "HistoryEvent").objects.exists())
