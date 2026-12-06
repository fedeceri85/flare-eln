from datetime import date, datetime, timezone as dt_timezone

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from pydantic import ValidationError

from flare_ai.schemas import MouseSearchInput
from flare_ai.tools.change_history import matching_field_keys, matching_people
from flare_ai.tools.mice import filter_mice, search_mice
from lab.history import track_animal_changes
from lab.models import (
    HistoryEvent, Mouse, Procedure, ProcedureType, Protocol, SharedAnimalIdentity,
)


class HistoryFilterInputTests(SimpleTestCase):
    def test_history_filters_alone_are_valid(self):
        for fields in ({"changed_by": "Federico"}, {"changed_by_id": 3},
                       {"changed_from": date(2026, 12, 1)}, {"changed_field": "genotype"},
                       {"change_record": "procedure"}, {"change_action": "cancel"}):
            with self.subTest(fields=fields):
                MouseSearchInput(**fields)

    def test_invalid_history_filters_are_rejected(self):
        for fields in ({"changed_from": date(2026, 12, 2), "changed_to": date(2026, 12, 1)},
                       {"change_record": "project"}, {"change_action": "rename"},
                       {"changed_by_id": 0}, {"changed_by": "  "}):
            with self.subTest(fields=fields), self.assertRaises(ValidationError):
                MouseSearchInput(**fields)


class HistoryFilterSearchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.federico = User.objects.create_user(
            username="md1xxx", first_name="Federico", last_name="Ceriani",
        )
        cls.tom = User.objects.create_user(username="tok", first_name="Tom", last_name="Okafor")
        cls.tomasz = User.objects.create_user(username="tnowak", first_name="Tomasz", last_name="Nowak")
        cls.nameless = User.objects.create_user(username="lab-tech-7")
        cls.protocol = Protocol.objects.create(
            protocol_number=7301, licence_reference="AI-HISTORY", name="History protocol",
        )
        cls.p2y1 = Mouse.objects.create(
            mouse_id="P2Y1-001", protocol=cls.protocol, genotype="P2y1: Het", status="Alive",
        )
        cls.p2y1_other = Mouse.objects.create(mouse_id="P2Y1-002", protocol=cls.protocol, genotype="P2y1: Hom")
        cls.unrelated = Mouse.objects.create(mouse_id="WT-001", protocol=cls.protocol, genotype="WT")
        cls.procedure_type = ProcedureType.objects.create(name="Ear biopsy")

    def event(self, mouse=None, *, record_type="animal", actor=None, actor_name=None,
              action="update", changes=None, when=None, record_id=None, reason=""):
        if record_type == "animal":
            record_id = str(SharedAnimalIdentity.objects.get_or_create(mouse=mouse)[0].pk)
        event = HistoryEvent.objects.create(
            record_type=record_type, record_id=record_id or "0", record_label="label",
            action=action, source="web", actor=actor,
            actor_name=actor.get_username() if actor else (actor_name or ""),
            changes=changes or {}, reason=reason,
        )
        if record_type == "recording":
            event.animal_identities.add(SharedAnimalIdentity.objects.get_or_create(mouse=mouse)[0])
        if when:
            HistoryEvent.all_objects.filter(pk=event.pk).update(
                occurred_at=datetime(*when, 12, tzinfo=dt_timezone.utc)
            )
        return event

    def ids(self, **fields):
        return set(filter_mice(MouseSearchInput(**fields)).values_list("mouse_id", flat=True))

    def test_people_match_login_names_full_names_and_initials(self):
        for text in ("md1xxx", "Federico", "ceriani", "Federico Ceriani", "FC", "fc"):
            with self.subTest(text=text):
                self.assertEqual(matching_people(text), [self.federico])
        self.assertEqual(matching_people("lab-tech"), [self.nameless])
        self.assertEqual(matching_people("Federico Okafor"), [])

    def test_animal_procedure_and_recording_changes_all_count(self):
        self.event(self.p2y1, actor=self.federico, changes={"status": {"from": "Alive", "to": "Deceased"}})
        procedure = Procedure.objects.create(mouse=self.p2y1_other, procedure_type=self.procedure_type)
        self.event(record_type="procedure", record_id=str(procedure.pk), actor=self.federico, action="create")
        self.event(self.unrelated, record_type="recording", record_id="91", actor=self.federico)
        self.event(self.unrelated, actor=self.tom)

        self.assertEqual(self.ids(changed_by="Federico"), {"P2Y1-001", "P2Y1-002", "WT-001"})
        self.assertEqual(self.ids(changed_by="Federico", genotype="P2y1"), {"P2Y1-001", "P2Y1-002"})
        self.assertEqual(self.ids(changed_by="md1xxx", change_record="procedure"), {"P2Y1-002"})
        self.assertEqual(self.ids(changed_by="FC", change_record="recording"), {"WT-001"})
        self.assertEqual(self.ids(changed_by="Okafor"), {"WT-001"})

    def test_dates_actions_and_fields_narrow_the_changes(self):
        self.event(self.p2y1, actor=self.federico, when=(2026, 11, 3),
                   changes={"genotype": {"from": "P2y1: Het", "to": "P2y1: Hom"}})
        self.event(self.p2y1_other, actor=self.federico, when=(2026, 12, 2), action="archive",
                   changes={"archived_at": {"from": None, "to": "2026-12-02"}})

        self.assertEqual(self.ids(changed_from=date(2026, 12, 1)), {"P2Y1-002"})
        self.assertEqual(self.ids(changed_to=date(2026, 11, 30)), {"P2Y1-001"})
        self.assertEqual(self.ids(changed_from=date(2026, 11, 3), changed_to=date(2026, 11, 3)), {"P2Y1-001"})
        self.assertEqual(self.ids(change_action="archive"), {"P2Y1-002"})
        self.assertEqual(self.ids(changed_field="genotype"), {"P2Y1-001"})
        self.assertEqual(self.ids(changed_field="Deleted at"), {"P2Y1-002"})
        self.assertEqual(self.ids(changed_field="no such field"), set())

    def test_field_labels_and_recording_custom_values_resolve_to_keys(self):
        self.assertIn("tattoo", matching_field_keys("local identifier"))
        self.assertIn("genotype", matching_field_keys("Genotype"))
        self.assertIn("data_paths", matching_field_keys("data paths"))

    def test_project_and_user_access_events_are_never_searched(self):
        HistoryEvent.objects.create(
            record_type="project", record_id=str(self.p2y1.pk), action="update",
            source="web", actor=self.federico, actor_name="md1xxx",
        )
        self.assertEqual(self.ids(changed_by="Federico"), set())

    def test_deleted_accounts_match_their_saved_login_name(self):
        self.event(self.p2y1, actor_name="gone-user")
        result = search_mice(MouseSearchInput(changed_by="gone-user"))
        self.assertEqual([row["mouse_id"] for row in result["mice"]], ["P2Y1-001"])
        self.assertEqual(result["changed_by_people"], [])
        self.assertIn("No current account", result["message"])
        self.assertEqual(result["mice"][0]["matching_changes"][0]["by"], "gone-user")

    def test_unattributed_changes_do_not_match_a_person(self):
        self.event(self.p2y1)
        self.assertEqual(self.ids(changed_by="Federico"), set())
        self.assertEqual(self.ids(change_action="update"), {"P2Y1-001"})

    def test_ambiguous_people_are_returned_for_the_user_to_choose(self):
        self.event(self.p2y1, actor=self.tom)
        self.event(self.p2y1_other, actor=self.tomasz)
        result = search_mice(MouseSearchInput(changed_by="Tom"))
        self.assertEqual(result["status"], "ambiguous_person")
        self.assertNotIn("mice", result)
        self.assertEqual({person["username"] for person in result["people"]}, {"tok", "tnowak"})
        pinned = search_mice(MouseSearchInput(changed_by_id=self.tom.pk))
        self.assertEqual([row["mouse_id"] for row in pinned["mice"]], ["P2Y1-001"])
        self.assertEqual(pinned["changed_by_people"][0]["name"], "Tom Okafor")
        self.assertEqual(search_mice(MouseSearchInput(changed_by_id=999999))["status"], "unknown_person")

    def test_results_explain_the_matching_changes(self):
        self.event(self.p2y1, actor=self.federico, when=(2026, 12, 3),
                   changes={"genotype": {"from": "P2y1: Het", "to": "P2y1: Hom"}})
        self.event(self.p2y1, actor=self.tom, when=(2026, 12, 4), changes={"notes": {"from": "", "to": "x"}})
        procedure = Procedure.objects.create(mouse=self.p2y1, procedure_type=self.procedure_type)
        self.event(record_type="procedure", record_id=str(procedure.pk), actor=self.federico,
                   action="cancel", when=(2026, 12, 5), reason="Animal unwell")

        result = search_mice(MouseSearchInput(changed_by="Federico"))
        [row] = result["mice"]
        self.assertEqual(row["matching_change_count"], 2)
        latest, earlier = row["matching_changes"]
        self.assertEqual((latest["action"], latest["reason"], latest["by"]),
                         ("Cancelled", "Animal unwell", "Federico Ceriani"))
        self.assertEqual(earlier["changes"], [{"field": "Genotype", "before": "P2y1: Het", "after": "P2y1: Hom"}])
        self.assertTrue(earlier["when"].startswith("2026-12-03"))
        self.assertNotIn("matching_changes", search_mice(MouseSearchInput(mouse_id="P2Y1-001"))["mice"][0])

    def test_changes_recorded_by_the_real_tracker_are_found(self):
        with track_animal_changes(actor=self.federico, source="web", mice=[self.p2y1]):
            self.p2y1.status = "Deceased"
            self.p2y1.save()
        self.assertEqual(self.ids(changed_by="Federico", changed_field="status"), {"P2Y1-001"})
