from datetime import date
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse
from .test_navigation import Markup
from ..models import (
    Experiment,
    Mouse,
    Project,
    Protocol,
    Recording,
    RecordingField,
    RecordingType,
    genotype_category_labels,
)
from ._support import AuthenticatedTestCase, create_recording, create_test_crossing, crossing_post_data, grant_role


@override_settings(ALLOWED_HOSTS=["testserver", "localhost"])
class RecordingsPageTests(AuthenticatedTestCase):
    def setUp(self):
        self.imaging_type = RecordingType.objects.get(slug="imaging")
        self.protocol = Protocol.objects.create(
            protocol_number=1001,
            licence_reference="licence-1001",
            name="Protocol 1001",
        )
        self.mouse_1 = Mouse.objects.create(
            mouse_id="REC-PAGE-M1",
            protocol=self.protocol,
        )
        self.mouse_2 = Mouse.objects.create(
            mouse_id="REC-PAGE-M2",
            protocol=self.protocol,
        )
        self.project = Project.objects.create(
            name="Recording project",
            created_by=self.user,
        )
        self.project.members.add(self.user)
        self.experiment = Experiment.objects.create(
            project=self.project,
            name="Recording experiment",
            recording_type=self.imaging_type,
            created_by=self.user,
        )
        self.experiment.members.add(self.user)
        Project.objects.filter(is_service=True).first().members.add(self.user)
        self.recordings_url = reverse(
            "lab:recordings_page",
            args=[self.project.pk, self.experiment.pk],
        )
        self.add_recording_url = reverse(
            "lab:add_recording",
            args=[self.project.pk, self.experiment.pk],
        )
        self.select_mouse_url = reverse(
            "lab:select_recording_mouse",
            args=[self.project.pk, self.experiment.pk],
        )
        self.delete_selected_url = reverse("lab:delete_selected_recordings", args=[self.project.pk, self.experiment.pk])
        self.sequence_field = RecordingField.objects.get(recording_type=self.imaging_type, key="sequence_number")
        self.objective_field = RecordingField.objects.get(
            recording_type=self.imaging_type,
            key="objective",
        )
        self.fps_field = RecordingField.objects.get(
            recording_type=self.imaging_type,
            key="fps",
        )
        self.frames_field = RecordingField.objects.get(
            recording_type=self.imaging_type,
            key="frames",
        )
        self.discarded_field = RecordingField.objects.get(
            recording_type=self.imaging_type,
            key="discarded",
        )
        self.newer_recording = create_recording(
            owner=self.user,
            mouse=self.mouse_1,
            experiment=self.experiment,
            recording_type=self.imaging_type,
            recording_date=date(2026, 7, 25),
            data_paths=["/data/imaging/newer"],
            notes="responsive cell",
            values={
                "sequence_number": 2,
                "objective": "20x",
                "fps": 30.0,
                "frames": 600,
                "discarded": False,
            },
        )
        self.older_recording = create_recording(
            owner=self.user,
            mouse=self.mouse_2,
            experiment=self.experiment,
            recording_type=self.imaging_type,
            recording_date=date(2026, 7, 10),
            data_paths=["/data/imaging/older"],
            notes="baseline run",
            values={
                "sequence_number": 1,
                "objective": "40x",
                "fps": 15.0,
                "frames": 300,
                "discarded": True,
            },
        )
        self.edit_newer_recording_url = reverse(
            "lab:edit_recording",
            args=[
                self.project.pk,
                self.experiment.pk,
                self.newer_recording.pk,
            ],
        )
        self.delete_newer_recording_url = reverse(
            "lab:delete_recording",
            args=[
                self.project.pk,
                self.experiment.pk,
                self.newer_recording.pk,
            ],
        )

    def assign_crossing_to_mouse(self, mouse, crossing):
        mouse.crossing_definition = crossing
        mouse.crossing = crossing.display_name
        mouse.crossing_type = crossing.inferred_crossing_type
        mouse.save(
            update_fields=[
                "crossing_definition",
                "crossing",
                "crossing_type",
            ],
        )

    def genotyping_recording_setup(self):
        genotyping_type = RecordingType.objects.get(slug="genotyping")
        genotyping_experiment = Experiment.objects.get(
            project__is_service=True,
            name="Genotyping",
            recording_type=genotyping_type,
        )
        add_url = reverse(
            "lab:add_recording",
            args=[
                genotyping_experiment.project_id,
                genotyping_experiment.pk,
            ],
        )

        return genotyping_type, genotyping_experiment, add_url

    def test_experiment_name_links_to_recordings_page(self):
        response = self.client.get(
            reverse("lab:experiments_page", args=[self.project.pk]),
        )

        self.assertEqual(response.status_code, 200)
        self.assert_contextual_link(
            response, self.recordings_url,
            reverse("lab:experiments_page", args=[self.project.pk]),
        )

    def test_recordings_page_renders_sorted_table_and_actions(self):
        response = self.client.get(self.recordings_url)
        content = response.content.decode()

        self.assertEqual(response.status_code, 200)
        self.assertLess(
            content.index(self.newer_recording.data_paths[0]),
            content.index(self.older_recording.data_paths[0]),
        )

        for label in (
            "Date",
            "Added by",
            "Animals",
            "Sequence",
            "Objective",
            "FPS",
            "Frames",
            "Discarded",
            "Recording Paths",
            "Notes",
        ):
            self.assertContains(response, label)

        self.assertNotContains(response, "Recording ID")
        self.assertContains(response, 'href="/"')
        self.assertContains(response, "Back to Experiments")
        self.assertContains(response, "Add one recording")
        self.assertNotContains(response, "Duplicate selected recording")
        self.assertContains(response, 'name="selected_recording"')
        self.assertContains(response, self.add_recording_url)
        self.assertContains(response, self.edit_newer_recording_url)
        self.assertNotContains(response, self.delete_newer_recording_url)
        self.assertContains(response, "Delete selected")
        self.assertContains(response, f'formaction="{self.delete_selected_url}"')
        self.assertContains(response, "data-select-all")
        self.assertNotContains(response, "data-table-select-all-button")
        self.assertContains(response, 'aria-label="Select all recordings"')
        self.assertContains(response, "data-sticky-header")
        self.assertContains(response, 'name="per_page"')
        self.assertEqual(response.context["page_size_control"]["current"], 25)
        for page_size in (25, 50, 100, 150, 200):
            self.assertContains(response, f'value="{page_size}"')

    def test_recording_animal_ages_show_inline_and_as_a_collapsed_range(self):
        self.mouse_1.date_of_birth = date(2026, 5, 30)
        self.mouse_1.save(update_fields=["date_of_birth"])
        self.mouse_2.date_of_birth = date(2026, 5, 20)
        self.mouse_2.save(update_fields=["date_of_birth"])
        self.newer_recording.mice.add(self.mouse_2)
        row_id = f"recording-{self.newer_recording.pk}"

        response = self.client.get(self.recordings_url)
        markup = Markup(response.content.decode())
        newer_row = markup.find("tr", id=row_id)[0]
        # The collapsed animal cell keeps the count and the age range.
        self.assertIn("2 animals", newer_row.text)
        self.assertIn("P56–P66", newer_row.text)
        self.assertIn("P56", newer_row.text)
        self.assertIn("P66", newer_row.text)
        # Per-animal age badges expand into the child rows under the columns.
        child_rows = [
            node for node in markup.find("tr")
            if node.attrs.get("data-animal-rows") == row_id
        ]
        self.assertEqual(len(child_rows), 2)
        badges = [
            node for node in markup.find("span")
            if "animal-age" in (node.attrs.get("class", "") or "").split()
            and "animal-age-summary" not in (node.attrs.get("class", "") or "").split()
            and node.within("tr", **{"data-animal-rows": row_id})
        ]
        self.assertEqual(len(badges), 2)
        self.assertTrue(any(node.attrs.get("aria-label") == "Postnatal day 56" for node in badges))
        self.assertTrue(any(node.attrs.get("aria-label") == "Postnatal day 66" for node in badges))

        self.imaging_type.show_animal_age = False
        self.imaging_type.save(update_fields=["show_animal_age"])
        response = self.client.get(self.recordings_url)
        markup = Markup(response.content.decode())
        row = markup.find("tr", id=row_id)[0]
        child_rows = [
            node for node in markup.find("tr")
            if node.attrs.get("data-animal-rows") == row_id
        ]
        self.assertNotIn("P56", row.text)
        self.assertNotIn("P66", row.text)
        self.assertFalse(any("P56" in tr.text or "P66" in tr.text for tr in child_rows))

    def test_recording_animal_age_summary_reports_unknown_ages(self):
        self.mouse_1.date_of_birth = date(2026, 5, 30)
        self.mouse_1.save(update_fields=["date_of_birth"])
        self.newer_recording.mice.add(self.mouse_2)
        row_id = f"recording-{self.newer_recording.pk}"
        response = self.client.get(self.recordings_url)
        markup = Markup(response.content.decode())
        row = markup.find("tr", id=row_id)[0]
        self.assertIn("P56 · 1 unknown", row.text)
        # The per-animal "Age unknown" badge now lives in the child row.
        child_rows = [
            node for node in markup.find("tr")
            if node.attrs.get("data-animal-rows") == row_id
        ]
        self.assertTrue(any("Age unknown" in tr.text for tr in child_rows))

    def test_recordings_page_honours_page_size(self):
        for index in range(30):
            create_recording(
                owner=self.user,
                mouse=self.mouse_1,
                experiment=self.experiment,
                recording_type=self.imaging_type,
                recording_date=date(2026, 7, 11),
                values={"sequence_number": index + 10},
                data_paths=[f"/data/imaging/page-size-{index}"],
            )

        response = self.client.get(f"{self.recordings_url}?per_page=50")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["record_count"]["end"], 32)
        self.assertEqual(response.context["page_size_control"]["current"], 50)

    def table_recording_ids(self, response):
        return [int(row["id"].removeprefix("recording-")) for row in response.context["table"]["rows"]]

    def test_date_headers_toggle_order_and_show_newest_first_by_default(self):
        response = self.client.get(self.recordings_url)
        self.assertEqual(self.table_recording_ids(response), [self.newer_recording.pk, self.older_recording.pk])
        column = response.context["table"]["columns"][1]
        self.assertEqual(column["sort_state"], "desc")
        self.assertEqual(parse_qs(urlsplit(column["sort_url"]).query)["direction"], ["asc"])
        self.assertContains(response, 'aria-sort="descending"')
        response = self.client.get(self.recordings_url, {"sort": "recording_date", "direction": "asc"})
        self.assertEqual(self.table_recording_ids(response), [self.older_recording.pk, self.newer_recording.pk])
        self.assertContains(response, 'aria-sort="ascending"')
        column = response.context["table"]["columns"][1]
        self.assertEqual(parse_qs(urlsplit(column["sort_url"]).query)["direction"], ["desc"])

    def test_configured_columns_sort_by_their_types_in_both_directions(self):
        acquired = RecordingField.objects.create(recording_type=self.imaging_type, key="acquired", label="Acquired", data_type="date")
        mode = RecordingField.objects.create(recording_type=self.imaging_type, key="mode", label="Mode", data_type="choice", choices=["high", "low"])
        unusual = RecordingField.objects.create(recording_type=self.imaging_type, key="run__number", label="Run number", data_type="integer")
        cases = [
            (self.sequence_field, 2, 10), (self.frames_field, 2, 10), (self.fps_field, 2.5, 10.5),
            (self.objective_field, "Alpha", "zebra"), (self.discarded_field, False, True),
            (acquired, "2025-12-31", "2026-01-01"), (mode, "high", "low"), (unusual, 2, 10),
        ]
        for field, low, high in cases:
            with self.subTest(field=field.key):
                for recording, value in [(self.newer_recording, low), (self.older_recording, high)]:
                    recording.values[field.key] = value
                    recording.save(update_fields=["values"])
                for direction, expected in [("asc", [self.newer_recording.pk, self.older_recording.pk]), ("desc", [self.older_recording.pk, self.newer_recording.pk])]:
                    response = self.client.get(self.recordings_url, {"sort": f"field:{field.key}", "direction": direction})
                    self.assertEqual(self.table_recording_ids(response), expected)

    def test_missing_null_and_blank_values_sort_last_in_both_directions(self):
        self.newer_recording.values["frames"] = 2
        self.older_recording.values["frames"] = 10
        self.newer_recording.save(update_fields=["values"])
        self.older_recording.save(update_fields=["values"])
        missing, null, blank = [Recording.objects.create(
            experiment=self.experiment, recording_type=self.imaging_type,
            recording_date=date(2026, 7, 25), values=values,
        ) for values in ({}, {"frames": None}, {"frames": ""})]
        for direction, populated in [("asc", [self.newer_recording.pk, self.older_recording.pk]), ("desc", [self.older_recording.pk, self.newer_recording.pk])]:
            response = self.client.get(self.recordings_url, {"sort": "field:frames", "direction": direction})
            self.assertEqual(self.table_recording_ids(response), [*populated, blank.pk, null.pk, missing.pk])

    def test_animal_sort_uses_first_displayed_id_without_duplicating_group_recordings(self):
        self.newer_recording.mice.add(self.mouse_2)
        for direction, expected in [("asc", [self.newer_recording.pk, self.older_recording.pk]), ("desc", [self.older_recording.pk, self.newer_recording.pk])]:
            response = self.client.get(self.recordings_url, {"sort": "mice", "direction": direction, "mouse": self.mouse_2.pk})
            self.assertEqual(self.table_recording_ids(response), expected)
            self.assertEqual(response.context["record_count"]["count"], 2)

    def test_notes_and_paths_sort_case_insensitively(self):
        self.newer_recording.notes, self.older_recording.notes = "Alpha", "zebra"
        self.newer_recording.data_paths, self.older_recording.data_paths = ["/Alpha", "/z"], ["/zebra"]
        self.newer_recording.save(update_fields=["notes", "data_paths"])
        self.older_recording.save(update_fields=["notes", "data_paths"])
        for key in ("notes", "data_paths"):
            for direction, expected in [("asc", [self.newer_recording.pk, self.older_recording.pk]), ("desc", [self.older_recording.pk, self.newer_recording.pk])]:
                response = self.client.get(self.recordings_url, {"sort": key, "direction": direction})
                self.assertEqual(self.table_recording_ids(response), expected)

        self.newer_recording.values["objective"] = "null"
        self.older_recording.values["objective"] = "zebra"
        self.newer_recording.save(update_fields=["values"])
        self.older_recording.save(update_fields=["values"])
        missing = Recording.objects.create(experiment=self.experiment, recording_type=self.imaging_type,
                                           recording_date=date(2026, 7, 25), values={"objective": None})
        for direction, expected in [("asc", [self.newer_recording.pk, self.older_recording.pk]), ("desc", [self.older_recording.pk, self.newer_recording.pk])]:
            response = self.client.get(self.recordings_url, {"sort": "field:objective", "direction": direction})
            self.assertEqual(self.table_recording_ids(response), [*expected, missing.pk])

    def test_sort_links_preserve_filters_and_page_size_and_reset_page(self):
        response = self.client.get(self.recordings_url, {"mouse": "REC-PAGE", "page": "2", "per_page": "50", "sort": "field:frames", "direction": "desc"})
        for column in response.context["table"]["columns"]:
            if "sort_url" not in column:
                continue
            query = parse_qs(urlsplit(column["sort_url"]).query)
            self.assertEqual(query["mouse"], ["REC-PAGE"])
            self.assertEqual(query["per_page"], ["50"])
            self.assertNotIn("page", query)
        hidden = {field["name"]: field["value"] for field in response.context["filter_form"]["hidden_fields"]}
        self.assertEqual((hidden["sort"], hidden["direction"]), ("field:frames", "desc"))
        hidden = {field["name"]: field["value"] for field in response.context["page_size_control"]["hidden_fields"]}
        self.assertEqual((hidden["sort"], hidden["direction"]), ("field:frames", "desc"))

    def test_invalid_or_hidden_sort_fields_fall_back_to_newest_date(self):
        hidden = RecordingField.objects.create(recording_type=self.imaging_type, key="hidden", label="Hidden", data_type="text", display_in_table=False)
        inactive = RecordingField.objects.create(recording_type=self.imaging_type, key="inactive", label="Inactive", data_type="text", active=False)
        for key in ("owner__username", "field:missing", f"field:{hidden.key}", f"field:{inactive.key}"):
            with self.subTest(sort=key):
                response = self.client.get(self.recordings_url, {"sort": key, "direction": "asc"})
                self.assertEqual(self.table_recording_ids(response), [self.newer_recording.pk, self.older_recording.pk])
                self.assertContains(response, 'aria-sort="descending"')
        response = self.client.get(self.recordings_url, {"sort": "recording_date", "direction": "invalid"})
        self.assertEqual(self.table_recording_ids(response), [self.newer_recording.pk, self.older_recording.pk])

    def test_selected_recording_page_follows_custom_order_including_missing_values(self):
        for index in range(25):
            create_recording(owner=self.user, experiment=self.experiment, recording_type=self.imaging_type,
                             recording_date=date(2026, 7, 11), values={"frames": index})
        for direction, expected_page in [("asc", 2), ("desc", 1)]:
            response = self.client.get(self.recordings_url, {"sort": "field:frames", "direction": direction, "selected_recording": self.older_recording.pk})
            self.assertEqual(response.context["pagination"]["number"], expected_page)
            self.assertIn(self.older_recording.pk, self.table_recording_ids(response))
        self.older_recording.values.pop("frames")
        self.older_recording.save(update_fields=["values"])
        for direction in ("asc", "desc"):
            response = self.client.get(self.recordings_url, {"sort": "field:frames", "direction": direction, "selected_recording": self.older_recording.pk})
            self.assertEqual(response.context["pagination"]["number"], 2)
            self.assertIn(self.older_recording.pk, self.table_recording_ids(response))

    def test_recordings_page_filters(self):
        cases = [
            (
                "date_from=2026-07-20&date_to=2026-07-30",
                self.newer_recording,
                self.older_recording,
            ),
            (
                "mouse=PAGE-M2",
                self.older_recording,
                self.newer_recording,
            ),
            (
                "notes=responsive",
                self.newer_recording,
                self.older_recording,
            ),
        ]

        for query_string, expected, unexpected in cases:
            with self.subTest(query_string=query_string):
                response = self.client.get(f"{self.recordings_url}?{query_string}")

                self.assertEqual(response.status_code, 200)
                self.assertContains(response, expected.data_paths[0])
                self.assertNotContains(response, unexpected.data_paths[0])
                self.assertEqual(response.context["record_count"]["count"], 1)

    def test_recording_filters_expand_when_filters_are_active(self):
        for query, expanded in (({}, False), ({"per_page": 50}, False), ({"mouse": self.mouse_1.pk}, True)):
            with self.subTest(query=query):
                response = self.client.get(self.recordings_url, query)
                markup = Markup(response.content.decode())
                panel = next(node for node in markup.find("details") if "recordings-filters" in node.attrs.get("class", ""))
                self.assertEqual("open" in panel.attrs, expanded)
                self.assertTrue(any("filter-form--compact" in node.attrs.get("class", "") for node in markup.find("form")))

    def test_recordings_page_filters_filterable_text_recording_fields(self):
        self.objective_field.filterable = True
        self.objective_field.save(update_fields=["filterable"])

        response = self.client.get(
            self.recordings_url,
            {
                f"field_{self.objective_field.pk}": "20",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'name="field_{self.objective_field.pk}"')
        self.assertContains(response, self.newer_recording.data_paths[0])
        self.assertNotContains(response, self.older_recording.data_paths[0])
        self.assertEqual(response.context["record_count"]["count"], 1)

    def test_crossing_filter_uses_crossing_autocomplete(self):
        _, genotyping_experiment, _ = self.genotyping_recording_setup()
        recordings_url = reverse(
            "lab:recordings_page",
            args=[genotyping_experiment.project_id, genotyping_experiment.pk],
        )

        response = self.client.get(recordings_url)
        crossing_filter = next(
            field
            for field in response.context["filter_form"]["fields"]
            if field["name"] == "crossing"
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["filter_form"]["has_autocomplete"])
        self.assertEqual(
            crossing_filter["autocomplete"],
            {
                "url": reverse("lab:crossing_lookup"),
                "value_key": "display_name",
                "label_key": "label",
            },
        )
        self.assertContains(response, 'name="crossing"')
        self.assertContains(response, 'data-filter-autocomplete-input="true"')
        self.assertContains(response, 'data-autocomplete-value-key="display_name"')

    def test_recordings_page_filters_filterable_boolean_recording_fields(self):
        self.discarded_field.filterable = True
        self.discarded_field.save(update_fields=["filterable"])

        response = self.client.get(
            self.recordings_url,
            {
                f"field_{self.discarded_field.pk}": "true",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'name="field_{self.discarded_field.pk}"')
        self.assertContains(response, self.older_recording.data_paths[0])
        self.assertNotContains(response, self.newer_recording.data_paths[0])
        self.assertEqual(response.context["record_count"]["count"], 1)

    def test_recordings_page_invalid_numeric_recording_field_filter_matches_none(
        self,
    ):
        self.fps_field.filterable = True
        self.fps_field.save(update_fields=["filterable"])

        response = self.client.get(
            self.recordings_url,
            {
                f"field_{self.fps_field.pk}": "fast",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, self.newer_recording.data_paths[0])
        self.assertNotContains(response, self.older_recording.data_paths[0])
        self.assertEqual(response.context["record_count"]["count"], 0)

    def test_recordings_page_opens_page_containing_selected_recording(self):
        for index in range(25):
            create_recording(
                owner=self.user,
                mouse=self.mouse_1,
                experiment=self.experiment,
                recording_type=self.imaging_type,
                recording_date=date(2026, 7, 11),
                values={"sequence_number": index + 10},
                data_paths=[f"/data/imaging/filler-{index}"],
            )

        response = self.client.get(
            f"{self.recordings_url}?selected_recording={self.older_recording.pk}"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["pagination"]["number"], 2)
        self.assertContains(response, self.older_recording.data_paths[0])
        self.assertNotContains(response, self.newer_recording.data_paths[0])
        self.assertContains(
            response,
            f'id="recording-{self.older_recording.pk}"',
        )
        self.assertNotContains(response, "table-row-selected")
        self.assertContains(response, "checked")

    def test_add_recording_form_renders_read_only_mouse_selector(self):
        response = self.client.get(self.add_recording_url)
        content = response.content.decode()

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Add animals")
        self.assertContains(response, 'name="recording_action"')
        self.assertContains(response, 'value="select_mice"')
        self.assertContains(response, 'formnovalidate')
        self.assertContains(response, "No animals selected")
        paths = Markup(content).find("textarea", name="data_paths")
        self.assertEqual(len(paths), 1)
        self.assertEqual(paths[0].attrs.get("rows"), "2")
        self.assertContains(response, "Recording paths")
        self.assertContains(response, 'name="data_paths"')
        self.assertContains(response, 'type="hidden" name="mice"')
        self.assertNotContains(response, reverse("lab:mouse_lookup"))
        self.assertNotContains(response, 'data-mouse-lookup-input="true"')
        self.assertNotContains(response, 'data-mouse-lookup-results')
        self.assertNotContains(response, "Mouse page")
        self.assertNotContains(response, "Add new mouse")
        self.assertNotContains(response, "return_with_mouse=1")
        self.assertNotContains(response, 'list="mouse-options"')
        self.assertLess(
            content.index('name="mice"'),
            content.index("Add animals"),
        )
        self.assertLess(
            content.index("Add animals"),
            content.index('name="recording_date"'),
        )

    def test_select_recording_mouse_page_honours_page_size(self):
        for index in range(30):
            Mouse.objects.create(
                mouse_id=f"REC-PAGE-SELECT-{index}",
                protocol=self.protocol,
            )

        response = self.client.get(f"{self.select_mouse_url}?per_page=50")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["record_count"]["end"], 32)
        self.assertEqual(response.context["page_size_control"]["current"], 50)
        self.assertContains(response, 'name="per_page"')
        for page_size in (25, 50, 100, 150, 200):
            self.assertContains(response, f'value="{page_size}"')

    def test_mouse_lookup_returns_partial_matches(self):
        response = self.client.get(
            reverse("lab:mouse_lookup"),
            {
                "q": "PAGE-M1",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "results": [
                    {
                        "id": self.mouse_1.pk,
                        "label": self.mouse_1.mouse_id,
                    },
                ],
            },
        )

    def test_select_recording_mouse_page_filters_and_links_back(self):
        response = self.client.get(
            self.select_mouse_url,
            {
                "return_url": self.add_recording_url,
                "mouse_id": "PAGE-M2",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Select animals")
        self.assertContains(response, "Back to Add recording")
        self.assertContains(response, f'href="{self.add_recording_url}"')
        self.assertContains(response, "Add animals")
        self.assertContains(response, "Add selected animals")
        self.assertContains(response, reverse("lab:add_litter_all"))
        self.assertContains(response, "return_with_mouse=1")
        self.assertNotContains(response, "Mouse page")
        self.assertNotContains(response, "Add new mouse")
        self.assertContains(response, 'name="selected_mouse"')
        self.assertContains(response, self.mouse_2.mouse_id)
        self.assertNotContains(response, self.mouse_1.mouse_id)
        self.assertNotContains(response, "Use mouse")

    def test_select_recording_mouse_page_adds_multiple_selected_mice(self):
        response = self.client.post(
            self.select_mouse_url,
            {
                "return_url": self.add_recording_url,
                "selected_mouse": [self.mouse_1.pk, self.mouse_2.pk],
            },
        )

        self.assertEqual(response.status_code, 302)
        query = parse_qs(urlsplit(response["Location"]).query)
        self.assertEqual(response["Location"].split("?")[0], self.add_recording_url)
        self.assertEqual(
            query["mice"],
            [f"{self.mouse_1.pk},{self.mouse_2.pk}"],
        )

    def test_add_recording_prefills_mouse_from_selection_query(self):
        response = self.client.get(
            self.add_recording_url,
            {
                "mice": f"{self.mouse_1.pk}\n{self.mouse_2.pk}",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'type="hidden" name="mice"')
        self.assertContains(
            response,
            self.mouse_1.pk,
        )
        self.assertContains(
            response,
            self.mouse_2.pk,
        )

    def test_genotyping_records_save_with_mixed_crossing_animals(self):
        """Genotyping is no longer special-cased: the crossing is derived
        from the animals, so mixed-crossing animals save like any type."""
        _, _, add_url = self.genotyping_recording_setup()
        crossing, _ = create_test_crossing(("Genotyping Mut",))
        other_crossing, _ = create_test_crossing(("Other Mut",))
        self.assign_crossing_to_mouse(self.mouse_1, crossing)
        self.assign_crossing_to_mouse(self.mouse_2, other_crossing)

        response = self.client.post(
            add_url,
            {
                "return_url": self.recordings_url,
                "mice": f"{self.mouse_1.pk}\n{self.mouse_2.pk}",
                "recording_date": "2026-08-02",
                "data_paths": "/data/genotyping/mixed-crossing",
            },
        )

        self.assertEqual(response.status_code, 302)
        recording = Recording.objects.get(
            data_paths=["/data/genotyping/mixed-crossing"]
        )
        self.assertNotIn("crossing", recording.values)
        self.assertEqual(
            list(
                recording.mice.order_by("mouse_id").values_list(
                    "mouse_id",
                    flat=True,
                )
            ),
            [self.mouse_1.pk, self.mouse_2.pk],
        )

    def test_add_mouse_from_selector_opens_summary_with_recording_return_link(self):
        crossing, lines = create_test_crossing(("Recording mouse",))
        response = self.client.post(
            reverse("lab:add_litter_all"),
            {
                "return_url": self.add_recording_url,
                "return_with_mouse": "1",
                "mouse_id_prefix": "REC-NEW-MOUSE",
                "date_of_birth": "",
                "tattoo": "",
                "genotype": "New recording mouse",
                "crossing": "",
                "crossing_type": "",
                "sex": "",
                "status": "Alive",
                "protocol_start_date": "",
                "cull_date": "",
                "custom_metadata": "{}",
                "protocol": str(self.protocol.pk),
                "severity": "",
                "notes": "",
                **crossing_post_data(crossing, lines),
            },
        )

        self.assertEqual(response.status_code, 302)
        parts = urlsplit(response["Location"])
        self.assertEqual(parts.path, reverse("lab:view_selected_mice_all"))
        query = parse_qs(parts.query)
        self.assertEqual(query["selected_mouse"], ["REC-NEW-MOUSE"])
        self.assertEqual(query["return_url"], [f"{self.add_recording_url}?mice=REC-NEW-MOUSE"])
        summary = self.client.get(response["Location"])
        self.assertEqual(summary.status_code, 200)
        self.assertEqual(summary.context["return_url"], query["return_url"][0])
        self.assertTrue(Mouse.objects.filter(pk="REC-NEW-MOUSE").exists())

    def test_add_recording_creates_recording_with_experiment_type(self):
        response = self.client.post(
            self.add_recording_url,
            {
                "return_url": self.recordings_url,
                "mice": "REC-PAGE-M1",
                "recording_date": "2026-08-01",
                f"value_{self.sequence_field.pk}": "3",
                "data_paths": "/data/imaging/added",
                "notes": "added note",
                f"value_{self.objective_field.pk}": "60x",
                f"value_{self.fps_field.pk}": "45.5",
                f"value_{self.frames_field.pk}": "1200",
                f"value_{self.discarded_field.pk}": "on",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], self.recordings_url)

        recording = Recording.objects.get(data_paths=["/data/imaging/added"])
        self.assertEqual(recording.owner, self.user)
        self.assertEqual(recording.experiment, self.experiment)
        self.assertEqual(recording.recording_type, self.imaging_type)
        self.assertEqual(list(recording.mice.all()), [self.mouse_1])
        self.assertEqual(recording.recording_date, date(2026, 8, 1))
        self.assertEqual(recording.values["sequence_number"], 3)
        self.assertEqual(recording.notes, "added note")
        self.assertEqual(recording.values["objective"], "60x")
        self.assertEqual(recording.values["fps"], 45.5)
        self.assertEqual(recording.values["frames"], 1200)
        self.assertTrue(recording.values["discarded"])

    def test_add_recording_allows_empty_paths(self):
        response = self.client.post(
            self.add_recording_url,
            {
                "return_url": self.recordings_url,
                "mice": self.mouse_1.pk,
                "recording_date": "2026-08-03",
                f"value_{self.sequence_field.pk}": "5",
                "data_paths": "",
                "notes": "no path yet",
            },
        )

        self.assertEqual(response.status_code, 302)
        recording = Recording.objects.get(
            experiment=self.experiment,
            recording_date=date(2026, 8, 3),
            values__sequence_number=5,
        )
        self.assertEqual(recording.data_paths, [])

    def test_add_recording_parses_quoted_windows_paths(self):
        pasted_paths = (
            '  "C:\\recordings\\first folder"  \r\n'
            '\r\n'
            '"\\\\server\\share\\second"\r\n'
            '"\\\\server\\share\\second"'
        )
        response = self.client.post(
            self.add_recording_url,
            {
                "return_url": self.recordings_url,
                "mice": self.mouse_1.pk,
                "recording_date": "2026-08-04",
                f"value_{self.sequence_field.pk}": "6",
                "data_paths": pasted_paths,
                "notes": "Windows paste",
            },
        )

        self.assertEqual(response.status_code, 302)
        recording = Recording.objects.get(
            experiment=self.experiment,
            recording_date=date(2026, 8, 4),
            values__sequence_number=6,
        )
        self.assertEqual(
            recording.data_paths,
            [
                r"C:\recordings\first folder",
                r"\\server\share\second",
                r"\\server\share\second",
            ],
        )

    def test_add_recording_can_attach_multiple_mice(self):
        response = self.client.post(
            self.add_recording_url,
            {
                "return_url": self.recordings_url,
                "mice": f"{self.mouse_1.pk}\n{self.mouse_2.pk}",
                "recording_date": "2026-08-01",
                f"value_{self.sequence_field.pk}": "3",
                "data_paths": "/data/genotyping/group-gel",
                "notes": "group gel",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], self.recordings_url)

        recording = Recording.objects.get(
            data_paths=["/data/genotyping/group-gel"]
        )
        self.assertEqual(
            list(
                recording.mice.order_by("mouse_id").values_list(
                    "mouse_id",
                    flat=True,
                )
            ),
            [self.mouse_1.pk, self.mouse_2.pk],
        )

        response = self.client.get(self.recordings_url)
        self.assertContains(
            response,
            reverse("lab:animal_summary", args=[self.mouse_1.pk]),
        )
        self.assertContains(
            response,
            reverse("lab:animal_summary", args=[self.mouse_2.pk]),
        )
        markup = Markup(response.content.decode())
        row_id = f"recording-{recording.pk}"
        child_rows = [
            node for node in markup.find("tr")
            if node.attrs.get("data-animal-rows") == row_id
        ]
        self.assertEqual(len(child_rows), 2)

        def is_descendant(node, ancestor):
            while node is not None:
                if node.parent is ancestor:
                    return True
                node = node.parent
            return False

        child_links = [
            node for node in markup.find("a", **{"class": "mouse-link"})
            if any(is_descendant(node, tr) for tr in child_rows)
        ]
        self.assertEqual(len(child_links), 2)
        child_text = " ".join(tr.text for tr in child_rows)
        self.assertIn(self.mouse_1.pk, child_text)
        self.assertIn(self.mouse_2.pk, child_text)

    def test_add_recording_rejects_ambiguous_mouse_partial_match(self):
        response = self.client.post(
            self.add_recording_url,
            {
                "return_url": self.recordings_url,
                "mice": "REC-PAGE",
                "recording_date": "2026-08-01",
                f"value_{self.sequence_field.pk}": "3",
                "data_paths": "/data/imaging/ambiguous-mouse",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "Select registered animal IDs: REC-PAGE.",
        )
        self.assertFalse(
            Recording.objects.filter(
                data_paths=["/data/imaging/ambiguous-mouse"],
            ).exists()
        )


    def test_edit_form_joins_multiple_paths_with_newlines(self):
        self.newer_recording.data_paths = [
            r"C:\recordings\first",
            r"\\server\share\second",
        ]
        self.newer_recording.save(update_fields=["data_paths"])
        expected_initial = (
            "C:\\recordings\\first\n"
            "\\\\server\\share\\second"
        )

        edit_response = self.client.get(self.edit_newer_recording_url)

        self.assertEqual(
            edit_response.context["form"].fields["data_paths"].initial,
            expected_initial,
        )

    def test_recordings_page_renders_paths_on_separate_escaped_lines(self):
        self.newer_recording.data_paths = [
            r"C:\recordings\first",
            "<script>alert('path')</script>",
        ]
        self.newer_recording.save(update_fields=["data_paths"])

        response = self.client.get(self.recordings_url)
        content = response.content.decode()

        self.assertIn(r"C:\recordings\first<br>", content)
        self.assertIn(
            "&lt;script&gt;alert(&#x27;path&#x27;)&lt;/script&gt;",
            content,
        )
        self.assertNotIn("<script>alert('path')</script>", content)

    def test_recordings_page_uses_empty_marker_when_paths_are_absent(self):
        self.newer_recording.data_paths = []
        self.newer_recording.save(update_fields=["data_paths"])

        response = self.client.get(self.recordings_url)
        row = next(
            row
            for row in response.context["table"]["rows"]
            if row["id"] == f"recording-{self.newer_recording.pk}"
        )
        path_cell = next(
            cell
            for cell in row["cells"]
            if cell["class"] == "path-cell"
        )

        self.assertEqual(str(path_cell["value"]), "&mdash;")

    def test_genotype_is_split_into_crossing_and_zygosity_columns(self):
        from ..forms import sync_mouse_structured_genetics
        crossing, _ = create_test_crossing(("Alpha", "Beta"))
        zygosity = {
            line.pk: value
            for line, value in zip(crossing.ordered_lines(), ("het", "hom"))
        }
        sync_mouse_structured_genetics(self.mouse_1, crossing, zygosity)
        self.mouse_1.refresh_from_db()
        self.assertEqual(self.mouse_1.genetics_genotype_display, "Alpha: Het; Beta: Hom")
        self.assertEqual(self.mouse_1.genetics_genotype_zygosity_display, "Het; Hom")

        response = self.client.get(self.recordings_url)
        row = next(
            row
            for row in response.context["table"]["rows"]
            if row["id"] == f"recording-{self.newer_recording.pk}"
        )
        classes = [cell["class"] for cell in row["cells"]]
        values = {cell["class"]: cell.get("value") for cell in row["cells"]}
        self.assertIn("recording-crossing-cell", classes)
        self.assertIn("recording-genotype-cell", classes)
        self.assertLess(
            classes.index("recording-animals-cell"),
            classes.index("recording-crossing-cell"),
        )
        self.assertLess(
            classes.index("recording-crossing-cell"),
            classes.index("recording-genotype-cell"),
        )
        self.assertLess(
            classes.index("recording-genotype-cell"),
            classes.index("recording-field-cell"),
        )
        self.assertEqual(values["recording-crossing-cell"], "Alpha x Beta")
        self.assertEqual(values["recording-genotype-cell"], "Het; Hom")
        self.assertNotIn("Alpha:", values["recording-genotype-cell"])
        # A single animal's genetics are not repeated in the animal cell --
        # the dedicated Crossing/Genotype columns already carry them.
        self.assertNotIn("Alpha x Beta", str(values["recording-animals-cell"]))

        # With several animals the animal cell collapses to an expand toggle and
        # each animal's crossing/zygosity move into the hidden child rows.
        self.newer_recording.mice.add(self.mouse_2)
        response = self.client.get(self.recordings_url)
        row = next(
            row
            for row in response.context["table"]["rows"]
            if row["id"] == f"recording-{self.newer_recording.pk}"
        )
        animals_value = str(
            next(cell["value"] for cell in row["cells"] if cell["class"] == "recording-animals-cell")
        )
        self.assertIn("animal-expand-toggle", animals_value)
        self.assertIn("2 animals", animals_value)
        self.assertNotIn("Alpha x Beta", animals_value)
        animals_cell = next(
            cell for cell in row["cells"] if cell["class"] == "recording-animals-cell"
        )
        self.assertEqual(animals_cell["secondary_action"]["value"], "Summary")

        def child_value(child, cell_class):
            return str(next(cell["value"] for cell in child["cells"] if cell["class"] == cell_class))

        children = row["children"]
        self.assertEqual(len(children), 2)
        mouse_1_url = reverse("lab:animal_summary", args=[self.mouse_1.pk])
        mouse_1_child = next(
            child for child in children if mouse_1_url in child_value(child, "recording-animals-cell")
        )
        self.assertIn("Alpha x Beta", child_value(mouse_1_child, "recording-crossing-cell"))
        self.assertEqual(child_value(mouse_1_child, "recording-genotype-cell"), "Het; Hom")

    def test_compact_genotype_preserves_missing_call_positions(self):
        from ..forms import sync_mouse_structured_genetics

        crossing, lines = create_test_crossing(("Alpha missing", "Beta present"))
        sync_mouse_structured_genetics(
            self.mouse_1,
            crossing,
            {lines[0].pk: "het", lines[1].pk: "hom"},
        )
        self.mouse_1.genotype_calls.filter(mouse_line=lines[0]).delete()
        self.mouse_1.refresh_from_db()

        self.assertEqual(
            self.mouse_1.genetics_genotype_zygosity_display,
            "—; Hom",
        )
        response = self.client.get(self.recordings_url)
        row = next(
            row
            for row in response.context["table"]["rows"]
            if row["id"] == f"recording-{self.newer_recording.pk}"
        )
        genotype = next(
            cell["value"]
            for cell in row["cells"]
            if cell["class"] == "recording-genotype-cell"
        )
        self.assertEqual(genotype, "—; Hom")

    def test_recording_crossing_comes_only_from_linked_animals(self):
        self.mouse_1.crossing = "Linked animal crossing"
        self.mouse_1.save(update_fields=["crossing"])
        self.newer_recording.values["crossing"] = "Obsolete recording crossing"
        self.newer_recording.save(update_fields=["values"])

        response = self.client.get(self.recordings_url)
        row = next(
            row
            for row in response.context["table"]["rows"]
            if row["id"] == f"recording-{self.newer_recording.pk}"
        )
        crossing = next(
            cell["value"]
            for cell in row["cells"]
            if cell["class"] == "recording-crossing-cell"
        )
        self.assertEqual(crossing, "Linked animal crossing")
        self.assertNotIn("Obsolete recording crossing", str(crossing))

    def test_crossing_sort_supports_structured_legacy_and_missing_values(self):
        self.mouse_1.crossing = "Zulu legacy"
        self.mouse_1.save(update_fields=["crossing"])
        self.mouse_2.crossing = "Alpha legacy"
        self.mouse_2.save(update_fields=["crossing"])
        crossing, _ = create_test_crossing(("Middle structured",))
        structured_mouse = Mouse.objects.create(
            mouse_id="REC-PAGE-M3",
            protocol=self.protocol,
            crossing_definition=crossing,
        )
        structured_recording = create_recording(
            owner=self.user,
            mouse=structured_mouse,
            experiment=self.experiment,
            recording_type=self.imaging_type,
            recording_date=date(2026, 7, 15),
        )
        missing_mouse = Mouse.objects.create(
            mouse_id="REC-PAGE-M4",
            protocol=self.protocol,
        )
        missing_recording = create_recording(
            owner=self.user,
            mouse=missing_mouse,
            experiment=self.experiment,
            recording_type=self.imaging_type,
            recording_date=date(2026, 7, 16),
        )

        def row_ids(direction):
            response = self.client.get(
                self.recordings_url,
                {"sort": "crossing", "direction": direction},
            )
            return [row["id"] for row in response.context["table"]["rows"]]

        self.assertEqual(
            row_ids("asc"),
            [
                f"recording-{self.older_recording.pk}",
                f"recording-{structured_recording.pk}",
                f"recording-{self.newer_recording.pk}",
                f"recording-{missing_recording.pk}",
            ],
        )
        self.assertEqual(
            row_ids("desc"),
            [
                f"recording-{self.newer_recording.pk}",
                f"recording-{structured_recording.pk}",
                f"recording-{self.older_recording.pk}",
                f"recording-{missing_recording.pk}",
            ],
        )

    def test_expandable_children_are_sorted_and_load_labels_once(self):
        from ..forms import sync_mouse_structured_genetics

        crossing, lines = create_test_crossing(("Expandable",))
        first = Mouse.objects.create(mouse_id="REC-PAGE-A", protocol=self.protocol)
        last = Mouse.objects.create(mouse_id="rec-page-z", protocol=self.protocol)
        for mouse in (first, self.mouse_1, last):
            sync_mouse_structured_genetics(
                mouse,
                crossing,
                {lines[0].pk: "het"},
            )
        self.newer_recording.mice.set([last, self.mouse_1, first])

        with patch(
            "lab.ui.genotype_category_labels",
            wraps=genotype_category_labels,
        ) as labels:
            response = self.client.get(self.recordings_url)

        self.assertEqual(labels.call_count, 1)
        row = next(
            row
            for row in response.context["table"]["rows"]
            if row["id"] == f"recording-{self.newer_recording.pk}"
        )
        animal_values = [
            str(next(
                cell["value"]
                for cell in child["cells"]
                if cell["class"] == "recording-animals-cell"
            ))
            for child in row["children"]
        ]
        self.assertTrue(first.mouse_id in animal_values[0])
        self.assertTrue(self.mouse_1.mouse_id in animal_values[1])
        self.assertTrue(last.mouse_id in animal_values[2])

    def test_edit_recording_requires_experiment_membership_or_manager_role(self):
        response = self.client.post(
            self.edit_newer_recording_url,
            {
                "return_url": self.recordings_url,
                "mice": self.mouse_2.pk,
                "recording_date": "2026-08-02",
                f"value_{self.sequence_field.pk}": "4",
                "data_paths": "/data/imaging/edited",
                "notes": "edited note",
                f"value_{self.objective_field.pk}": "60x",
                f"value_{self.fps_field.pk}": "50.0",
                f"value_{self.frames_field.pk}": "900",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], self.recordings_url)

        self.newer_recording.refresh_from_db()
        self.assertEqual(self.newer_recording.owner, self.user)
        self.assertEqual(list(self.newer_recording.mice.all()), [self.mouse_2])
        self.assertEqual(
            self.newer_recording.data_paths,
            ["/data/imaging/edited"],
        )
        self.assertEqual(self.newer_recording.values["objective"], "60x")
        self.assertEqual(self.newer_recording.values["sequence_number"], 4)

        User = get_user_model()
        other_user = User.objects.create_user(
            username="other-recording-user",
            password="password",
        )
        self.client.force_login(other_user)

        response = self.client.get(self.edit_newer_recording_url)

        self.assertEqual(response.status_code, 403)

        staff_user = User.objects.create_user(
            username="recording-staff",
            password="password",
            is_staff=True,
        )
        grant_role(staff_user, "lab_manager")
        self.client.force_login(staff_user)

        response = self.client.get(self.edit_newer_recording_url)

        self.assertEqual(response.status_code, 200)

    def test_delete_recording_requires_experiment_membership(self):
        User = get_user_model()
        other_user = User.objects.create_user(
            username="delete-other-user",
            password="password",
        )
        self.client.force_login(other_user)

        response = self.client.post(
            self.delete_newer_recording_url,
            {
                "return_url": self.recordings_url,
            },
        )

        self.assertEqual(response.status_code, 403)
        self.assertTrue(
            Recording.objects.filter(pk=self.newer_recording.pk).exists()
        )

        self.client.force_login(self.user)
        response = self.client.post(
            self.delete_newer_recording_url,
            {
                "return_url": self.recordings_url,
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], self.recordings_url)
        self.assertFalse(
            Recording.objects.filter(pk=self.newer_recording.pk).exists()
        )

    def test_delete_selected_requires_post_and_confirmation(self):
        self.assertEqual(self.client.get(self.delete_selected_url).status_code, 405)
        response = self.client.post(self.delete_selected_url, {
            "selected_recording": [self.newer_recording.pk, self.older_recording.pk],
            "return_url": self.recordings_url + "?per_page=50&mouse=REC",
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Delete 2 recordings")
        self.assertContains(response, self.newer_recording.data_paths[0])
        self.assertContains(response, self.older_recording.data_paths[0])
        self.assertContains(response, 'name="confirm_delete" value="yes"')
        self.assertEqual(Recording.objects.filter(experiment=self.experiment).count(), 2)

    def test_delete_selected_only_removes_selected_recordings_and_preserves_animals(self):
        response = self.client.post(self.delete_selected_url, {
            "selected_recording": [self.newer_recording.pk], "confirm_delete": "yes",
            "return_url": self.recordings_url + "?per_page=50&mouse=REC",
        })
        self.assertRedirects(response, self.recordings_url + "?per_page=50&mouse=REC")
        self.assertFalse(Recording.objects.filter(pk=self.newer_recording.pk).exists())
        self.assertTrue(Recording.objects.filter(pk=self.older_recording.pk).exists())
        self.assertTrue(Mouse.objects.filter(pk=self.mouse_1.pk).exists())

    def test_delete_selected_is_not_restricted_by_recording_owner(self):
        data = {"selected_recording": [self.newer_recording.pk, self.older_recording.pk]}
        self.assertEqual(self.client.post(self.delete_selected_url, data).status_code, 200)
        other = get_user_model().objects.create_user(username="bulk-delete-other")
        Recording.objects.filter(pk=self.older_recording.pk).update(owner=other)
        response = self.client.post(self.delete_selected_url, {**data, "confirm_delete": "yes"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Recording.objects.filter(experiment=self.experiment).count(), 0)

    def test_staff_can_delete_multiple_recordings(self):
        staff = get_user_model().objects.create_user(username="bulk-delete-staff", is_staff=True)
        grant_role(staff, "lab_manager")
        self.client.force_login(staff)
        response = self.client.post(self.delete_selected_url, {
            "selected_recording": [self.newer_recording.pk, self.older_recording.pk], "confirm_delete": "yes",
        })
        self.assertRedirects(response, self.recordings_url)
        self.assertEqual(Recording.objects.filter(experiment=self.experiment).count(), 0)
        self.assertEqual(Mouse.objects.filter(pk__in=[self.mouse_1.pk, self.mouse_2.pk]).count(), 2)

    def test_delete_selected_rejects_invalid_missing_and_other_experiment_records(self):
        other_experiment = Experiment.objects.create(project=self.project, name="Other", recording_type=self.imaging_type)
        other = create_recording(experiment=other_experiment, recording_type=self.imaging_type, owner=self.user, recording_date=date(2026, 7, 1))
        for invalid in ("bad", "-1", "999999", str(other.pk)):
            with self.subTest(invalid=invalid):
                response = self.client.post(self.delete_selected_url, {
                    "selected_recording": [self.newer_recording.pk, invalid], "confirm_delete": "yes",
                })
                self.assertEqual(response.status_code, 404)
                self.assertTrue(Recording.objects.filter(pk=self.newer_recording.pk).exists())
                self.assertTrue(Recording.objects.filter(pk=other.pk).exists())

    def test_delete_selected_handles_empty_and_duplicate_selection_and_safe_return_url(self):
        response = self.client.post(self.delete_selected_url, {"confirm_delete": "yes", "return_url": "https://example.com/"})
        self.assertRedirects(response, self.recordings_url)
        self.assertEqual(Recording.objects.filter(experiment=self.experiment).count(), 2)
        response = self.client.post(self.delete_selected_url, {"selected_recording": [self.newer_recording.pk, self.newer_recording.pk]})
        self.assertContains(response, "Delete 1 recording")
        self.assertEqual(len(response.context["recordings"]), 1)

    def test_delete_selected_rolls_back_all_deletions_if_one_fails(self):
        original = Recording.delete
        calls = []
        def fail_second(recording, *args, **kwargs):
            calls.append(recording.pk)
            if len(calls) == 2:
                raise RuntimeError("Deletion failed")
            return original(recording, *args, **kwargs)
        with patch.object(Recording, "delete", autospec=True, side_effect=fail_second):
            with self.assertRaisesMessage(RuntimeError, "Deletion failed"), self.assertLogs("django.request", "ERROR"):
                self.client.post(self.delete_selected_url, {
                    "selected_recording": [self.newer_recording.pk, self.older_recording.pk], "confirm_delete": "yes",
                })
        self.assertEqual(Recording.objects.filter(experiment=self.experiment).count(), 2)
        self.assertEqual(self.newer_recording.mice.count(), 1)


    def test_removed_duplicate_route_is_unavailable(self):
        url = self.recordings_url.rstrip('/') + '/duplicate/'
        count = Recording.objects.count()
        response = self.client.post(url, {'selected_recording': [self.newer_recording.pk]})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(Recording.objects.count(), count)

    def test_old_duplicate_query_does_not_prefill_new_recording(self):
        response = self.client.get(self.add_recording_url, {'duplicate': self.newer_recording.pk})
        self.assertEqual(response.status_code, 200)
        form = response.context['form']
        self.assertFalse(form['notes'].value())
        self.assertFalse(form['data_paths'].value())
        self.assertEqual(form.selected_mouse_ids(), [])
