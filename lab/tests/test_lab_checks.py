from datetime import date, timedelta
from urllib.parse import parse_qs, urlsplit

from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from ..lab_checks import build_lab_checks, count_problem_animals
from django.contrib.auth import get_user_model

from ..models import Experiment, Mouse, Procedure, ProcedureType, Project, Protocol, RecordingType
from ._support import AuthenticatedTestCase, create_recording

TODAY = date(2026, 6, 1)


@override_settings(ALLOWED_HOSTS=["testserver"])
class LabChecksTests(AuthenticatedTestCase):
    def setUp(self):
        self.regulated = Protocol.objects.create(protocol_number=401, name="Surgery")
        self.breeding = Protocol.objects.create(
            protocol_number=402, name="Breeding", allows_regulated_procedures=False,
        )

    def mouse(self, mouse_id, age_days=None, protocol=None, **fields):
        fields.setdefault("id_status", Mouse.ID_ASSIGNED)
        if age_days is not None:
            fields["date_of_birth"] = TODAY - timedelta(days=age_days)
        return Mouse.objects.create(mouse_id=mouse_id, protocol=protocol or self.breeding, **fields)

    def section(self, key):
        return next(section for section in build_lab_checks(TODAY) if section["key"] == key)

    def ids(self, key):
        return {mouse_id for group in self.section(key)["groups"] for mouse_id in group["mouse_ids"]}

    def test_temporary_id_after_p21(self):
        self.mouse("TEMP-P22", 22, id_status=Mouse.ID_TEMPORARY)
        self.mouse("UNKNOWN-P22", 22, id_status=Mouse.ID_UNKNOWN)
        self.mouse("TEMP-P21", 21, id_status=Mouse.ID_TEMPORARY)
        self.mouse("ASSIGNED-P30", 30)
        self.mouse("TEMP-DEAD", 30, id_status=Mouse.ID_TEMPORARY, status="Deceased", cull_date=TODAY)
        self.mouse("TEMP-NO-DOB", id_status=Mouse.ID_TEMPORARY)
        # Unknown means the animal predates ID statuses; it cannot be fixed, so it is not listed.
        self.assertEqual(self.ids("temporary-id"), {"TEMP-P22"})

    def test_not_culled_after_180_days_on_regulated_protocols(self):
        self.mouse("OLD-REGULATED", 181, self.regulated)
        self.mouse("P180-REGULATED", 180, self.regulated)
        self.mouse("OLD-BREEDING", 181, self.breeding)
        self.mouse("OLD-CULLED", 181, self.regulated, status="Deceased", cull_date=TODAY)
        self.assertEqual(self.ids("not-culled"), {"OLD-REGULATED"})

    def test_deceased_without_cull_date(self):
        self.mouse("DEAD-NO-DATE", 40, status="Deceased")
        self.mouse("DEAD-NO-DOB", status="Deceased")
        self.mouse("DEAD-DATED", 40, status="Deceased", cull_date=TODAY)
        self.assertEqual(self.ids("missing-cull-date"), {"DEAD-NO-DATE", "DEAD-NO-DOB"})

    def test_alive_with_cull_date(self):
        self.mouse("ALIVE-DATED", 40, cull_date=TODAY)
        self.mouse("ALIVE-DATED-NO-DOB", cull_date=TODAY)
        self.mouse("ALIVE-NO-DATE", 40)
        self.mouse("DEAD-DATED", 40, status="Deceased", cull_date=TODAY)
        self.mouse("ARCHIVED-DATED", 40, cull_date=TODAY, archived_at=timezone.now())
        self.assertEqual(self.ids("alive-with-cull-date"), {"ALIVE-DATED", "ALIVE-DATED-NO-DOB"})
        self.assertEqual(count_problem_animals(TODAY), 2)
        self.assertContains(self.client.get(reverse("lab:lab_checks")), "Alive with a cull date (2)")

    def test_procedures_without_severity(self):
        kind = ProcedureType.objects.create(name="Injection")
        for mouse_id, fields in [
            ("NO-SEVERITY", {}),
            ("NO-SEVERITY-DEAD", {"status": "Deceased", "cull_date": TODAY}),
            ("HAS-SEVERITY", {"severity": "Mild"}),
            ("ONLY-CANCELLED", {}),
        ]:
            mouse = self.mouse(mouse_id, 40, self.regulated, **fields)
            Procedure.objects.create(
                mouse=mouse, procedure_type=kind,
                cancelled_at=timezone.now() if mouse_id == "ONLY-CANCELLED" else None,
            )
        self.mouse("NO-PROCEDURES", 40, self.regulated)
        self.assertEqual(self.ids("missing-severity"), {"NO-SEVERITY", "NO-SEVERITY-DEAD"})

    def test_archived_animals_are_not_checked(self):
        self.mouse("ARCHIVED-DEAD", 40, status="Deceased", archived_at=timezone.now())
        self.assertEqual(self.ids("missing-cull-date"), set())
        self.assertEqual(count_problem_animals(TODAY), 0)

    def test_groups_by_date_of_birth_and_crossing_with_summary_link(self):
        for mouse_id in ("LITTER-1", "LITTER-2"):
            self.mouse(mouse_id, 40, crossing="Line A", status="Deceased")
        self.mouse("OTHER-CROSSING", 40, crossing="Line B", status="Deceased")
        self.mouse("OTHER-DOB", 41, crossing="Line A", status="Deceased")

        groups = self.section("missing-cull-date")["groups"]
        self.assertEqual(
            [(group["date_of_birth"], group["crossing"], group["mouse_ids"]) for group in groups],
            [
                (TODAY - timedelta(days=41), "Line A", ["OTHER-DOB"]),
                (TODAY - timedelta(days=40), "Line A", ["LITTER-1", "LITTER-2"]),
                (TODAY - timedelta(days=40), "Line B", ["OTHER-CROSSING"]),
            ],
        )
        parts = urlsplit(groups[1]["summary_url"])
        query = parse_qs(parts.query)
        self.assertEqual(parts.path, reverse("lab:view_selected_mice_all"))
        self.assertEqual(query["selected_mouse"], ["LITTER-1", "LITTER-2"])
        self.assertEqual(query["return_url"], [reverse("lab:lab_checks")])

    def test_animal_with_several_problems_is_counted_once(self):
        self.mouse("TWO-PROBLEMS", 200, self.regulated, id_status=Mouse.ID_TEMPORARY)
        self.mouse("ONE-PROBLEM", 40, status="Deceased")
        self.assertEqual(count_problem_animals(TODAY), 2)

    def test_needs_attention_is_in_the_top_navigation(self):
        page = self.client.get(reverse("lab:lab_checks")).content.decode()
        nav = page.split('class="primary-nav"')[1].split("</nav>")[0]
        self.assertIn(f'<a href="{reverse("lab:lab_checks")}" class="active" aria-current="true">Needs attention</a>', nav)
        self.assertLess(nav.index(">Reports<"), nav.index(">Needs attention<"))
        crumbs = page.split('class="breadcrumbs"')[1].split("</nav>")[0]
        self.assertIn('<span aria-current="page">Needs attention</span>', crumbs)
        self.assertNotIn("Animals", crumbs)
        self.assertNotIn("back-link", page)
        home = self.client.get(reverse("lab:home")).content.decode()
        self.assertIn(f'<a href="{reverse("lab:lab_checks")}">Needs attention</a>', home.split('class="primary-nav"')[1].split("</nav>")[0])

    def test_home_card_and_page(self):
        empty = self.client.get(reverse("lab:home"))
        self.assertContains(empty, "Needs attention")
        self.assertContains(empty, "No lab book problems found.")
        self.assertContains(self.client.get(reverse("lab:lab_checks")), "No problems found.")

        self.mouse("DEAD-NO-DATE", 40, status="Deceased", crossing="Line A")
        home = self.client.get(reverse("lab:home"))
        self.assertContains(home, "1 animal with lab book problems to fix.")
        self.assertContains(home, 'href="%s"' % reverse("lab:lab_checks"))
        page = self.client.get(reverse("lab:lab_checks"))
        self.assertContains(page, "Deceased without a cull date (1)")
        self.assertContains(page, "Line A")
        # A single animal links straight to its summary, without a toggle.
        single = reverse("lab:animal_summary", args=["DEAD-NO-DATE"])
        self.assertContains(page, f'<a class="mouse-link" href="{single}?return_url=')
        self.assertNotContains(page, "animal-expand-toggle")
        self.assertNotContains(page, ">View</a>")

    def test_groups_expand_to_individual_animals_like_recordings(self):
        for mouse_id in ("LITTER-1", "LITTER-2"):
            self.mouse(mouse_id, 40, crossing="Line A", status="Deceased")
        self.mouse("LITTER-3", 40, self.regulated, crossing="Line A", status="Deceased")
        page = self.client.get(reverse("lab:lab_checks")).content.decode()
        group = build_lab_checks()[2]["groups"][0]
        self.assertEqual([mouse["mouse_id"] for mouse in group["mice"]], ["LITTER-1", "LITTER-2", "LITTER-3"])
        self.assertIn(
            '<button type="button" class="animal-expand-toggle" data-animal-toggle="missing-cull-date-1" '
            'aria-expanded="false">3 animals</button>',
            page,
        )
        # Summary opens all of them together; the View column is gone.
        self.assertIn(f'<a href="{group["summary_url"].replace("&", "&amp;")}">Summary</a>', page)
        self.assertNotIn(">View</a>", page)
        self.assertNotIn("Actions</span></th>", page)
        # Hidden child rows, one per animal, each linking to its own summary.
        self.assertEqual(page.count('data-animal-rows="missing-cull-date-1" hidden'), 3)
        for mouse in group["mice"]:
            self.assertIn(f'<a class="mouse-link" href="{mouse["url"].replace("&", "&amp;")}">{mouse["mouse_id"]}</a>', page)
        # The group mixes protocols, so each animal shows its own.
        self.assertEqual([mouse["protocol"] for mouse in group["mice"]][2], str(self.regulated))

    def test_people_column_lists_everyone_linked_to_the_animals(self):
        people = {
            name: get_user_model().objects.create_user(username=name, first_name=name.title(), last_name="Person")
            for name in ("adder", "surgeon", "recorder", "canceller", "elsewhere")
        }
        first = self.mouse("PEOPLE-1", 40, crossing="Line A", status="Deceased", added_by=people["adder"])
        second = self.mouse("PEOPLE-2", 40, crossing="Line A", status="Deceased")
        unrelated = self.mouse("NOT-A-PROBLEM", 40, crossing="Line A", status="Alive")
        kind = ProcedureType.objects.create(name="Surgery kind")
        Procedure.objects.create(mouse=second, procedure_type=kind, performed_by=people["surgeon"])
        Procedure.objects.create(
            mouse=second, procedure_type=kind, performed_by=people["canceller"], cancelled_at=timezone.now(),
        )
        project = Project.objects.create(name="People study", created_by=self.user)
        recording_type = RecordingType.objects.create(name="People recording", slug="people-recording")
        experiment = Experiment.objects.create(name="People exp", project=project, recording_type=recording_type)
        create_recording(
            mice=[first, second], experiment=experiment, recording_type=recording_type,
            owner=people["recorder"], recording_date=TODAY,
        )
        create_recording(
            mouse=unrelated, experiment=experiment, recording_type=recording_type,
            owner=people["elsewhere"], recording_date=TODAY,
        )

        group = self.section("missing-cull-date")["groups"][0]
        usernames = lambda users: [user.username for user in users]
        # The group lists everyone once, by name; cancelled procedures don't count.
        self.assertEqual(usernames(group["people"]), ["adder", "recorder", "surgeon"])
        by_mouse = {mouse["mouse_id"]: usernames(mouse["people"]) for mouse in group["mice"]}
        self.assertEqual(by_mouse, {"PEOPLE-1": ["adder", "recorder"], "PEOPLE-2": ["recorder", "surgeon"]})

        page = self.client.get(reverse("lab:lab_checks"))
        self.assertContains(page, "<th>People</th>", html=True)
        self.assertContains(page, "Surgeon Person · Login name: surgeon")  # initials tag, full name on hover
        self.assertNotContains(page, "Login name: canceller")
        self.assertNotContains(page, "Login name: elsewhere")

    def test_people_column_is_a_dash_when_nobody_is_recorded(self):
        self.mouse("NOBODY", 40, status="Deceased")
        self.assertEqual(self.section("missing-cull-date")["groups"][0]["people"], [])
        page = self.client.get(reverse("lab:lab_checks")).content.decode()
        self.assertIn('<td class="lab-check-people">—</td>', page)
