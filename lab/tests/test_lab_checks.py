from datetime import date, timedelta
from urllib.parse import parse_qs, urlsplit

from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from ..lab_checks import build_lab_checks, count_problem_animals
from ..models import Mouse, Protocol
from ._support import AuthenticatedTestCase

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

    def test_temporary_or_unknown_id_after_p21(self):
        self.mouse("TEMP-P22", 22, id_status=Mouse.ID_TEMPORARY)
        self.mouse("UNKNOWN-P22", 22, id_status=Mouse.ID_UNKNOWN)
        self.mouse("TEMP-P21", 21, id_status=Mouse.ID_TEMPORARY)
        self.mouse("ASSIGNED-P30", 30)
        self.mouse("TEMP-DEAD", 30, id_status=Mouse.ID_TEMPORARY, status="Deceased", cull_date=TODAY)
        self.mouse("TEMP-NO-DOB", id_status=Mouse.ID_TEMPORARY)
        self.assertEqual(self.ids("temporary-id"), {"TEMP-P22", "UNKNOWN-P22"})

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
