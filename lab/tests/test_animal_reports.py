from datetime import date, datetime
from io import BytesIO

from django.test import Client, override_settings
from django.urls import reverse
from openpyxl import load_workbook

from ..animal_reports import HEADINGS, report_groups, render_excel, render_pdf
from ..models import GenotypeCategory, Mouse, MouseGenotype, Protocol, SharedLink
from ..sharing import share_animals
from ._support import AuthenticatedTestCase, create_test_crossing


@override_settings(ALLOWED_HOSTS=["testserver"])
class AnimalReportTests(AuthenticatedTestCase):
    def setUp(self):
        self.protocol = Protocol.objects.create(protocol_number=91, licence_reference="REPORT", name="Report protocol")
        self.crossing, self.lines = create_test_crossing(("Report gene",))
        self.dad = Mouse.objects.create(mouse_id="DAD-1", protocol=self.protocol)
        self.mouse = Mouse.objects.create(
            mouse_id="Animal / 001", tattoo="007", sex="F", colour="Black and white",
            date_of_birth=date(2026, 1, 2), breeding_pair="Pair A", father=self.dad,
            mother_external_id="External mum", protocol=self.protocol, crossing_definition=self.crossing,
            status="Deceased", cull_date=date(2026, 10, 29), notes="Café <healthy> & calm",
        )
        MouseGenotype.objects.create(mouse=self.mouse, mouse_line=self.lines[0], zygosity="het", is_uncertain=True)
        self.other = Mouse.objects.create(mouse_id="Other strain", crossing="Legacy strain", genotype="Legacy call", protocol=self.protocol)
        self.url = reverse("lab:animal_report")

    def test_report_requires_login_and_csrf(self):
        self.client.logout()
        self.assertEqual(self.client.get(self.url, {"selected_mouse": self.mouse.pk}).status_code, 302)
        self.assertEqual(self.client.post(self.url, {"selected_mouse": self.mouse.pk, "format": "pdf"}).status_code, 302)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(client.post(self.url, {"selected_mouse": self.mouse.pk, "format": "pdf"}).status_code, 403)
        self.assertFalse(SharedLink.objects.exists())

    def test_options_preserve_selection_without_allocating_share_code(self):
        response = self.client.get(self.url, {"selected_mouse": [self.other.pk, self.mouse.pk], "return_url": "https://outside.example/"})
        self.assertContains(response, "PDF")
        self.assertContains(response, "Excel (.xlsx)")
        self.assertEqual([mouse.pk for mouse in response.context["selected_mice"]], [self.other.pk, self.mouse.pk])
        self.assertTrue(response.context["return_url"].startswith(reverse("lab:view_selected_mice_all")))
        self.assertFalse(SharedLink.objects.exists())

    def test_invalid_selection_and_format_do_not_allocate_share_codes(self):
        for payload, status in (({}, 400), ({"selected_mouse": "Missing"}, 404),
                                ({"selected_mouse": self.mouse.pk, "format": "csv"}, 400),
                                ({"selected_mouse": [f"Mouse-{i}" for i in range(501)]}, 400)):
            with self.subTest(payload=payload):
                self.assertEqual(self.client.post(self.url, payload).status_code, status)
        self.assertFalse(SharedLink.objects.exists())

    def test_excel_matches_reference_fields_and_reuses_share_code(self):
        link = share_animals([self.mouse.pk, self.other.pk], "family", self.user)
        response = self.client.post(self.url, {"selected_mouse": [self.mouse.pk, self.other.pk, self.mouse.pk], "format": "xlsx"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        self.assertIn('.xlsx"', response["Content-Disposition"])
        self.assertEqual(response["Cache-Control"], "private, no-store")
        workbook = load_workbook(BytesIO(response.content))
        self.assertEqual(len(workbook.worksheets), 2)
        sheet = workbook.worksheets[0]
        self.assertIn(self.crossing.display_name, sheet["A2"].value)
        self.assertIn(link.code, sheet["F2"].value)
        self.assertEqual([cell.value for cell in sheet[3]], list(HEADINGS))
        self.assertEqual(sheet["H4"].value, "Report gene")
        self.assertIn("A3:A4", str(sheet.merged_cells))
        row = [cell.value for cell in sheet[5]]
        self.assertEqual(row[:3], ["Animal / 001 - 007", "F", "Black and white"])
        rich_sheet = load_workbook(BytesIO(response.content), rich_text=True).worksheets[0]
        self.assertEqual(rich_sheet["A5"].value[0], self.mouse.pk)
        self.assertEqual(rich_sheet["A5"].value[1].text, " - 007")
        self.assertEqual(rich_sheet["A5"].value[1].font.color.rgb, "00808080")
        self.assertEqual(workbook.worksheets[1]["A5"].value, self.other.pk)
        self.assertEqual(row[3], datetime(2026, 1, 2))
        self.assertEqual(row[4:7], ["Pair A", "DAD-1", "External mum"])
        self.assertIn("(uncertain)", row[7])
        self.assertEqual(row[8], self.mouse.notes)
        self.assertEqual(sheet["D5"].number_format, "dd/mm/yyyy")
        for cell in (sheet["A1"], sheet["A3"], sheet["A5"], sheet["B5"], sheet["I5"]):
            self.assertEqual(cell.alignment.horizontal, "center")
            self.assertEqual(cell.alignment.vertical, "center")
        self.assertEqual(sheet.freeze_panes, "B5")
        self.assertEqual(workbook.worksheets[1]["H5"].value, "Legacy call")
        self.assertEqual(SharedLink.objects.count(), 1)

    def test_genotype_subcolumns_follow_line_order_with_unknown_and_uncertain_calls(self):
        crossing, lines = create_test_crossing(("Line A", "Line B", "Line C"))
        self.mouse.genotype_calls.all().delete()
        self.mouse.crossing_definition = crossing
        self.mouse.save()
        MouseGenotype.objects.create(mouse=self.mouse, mouse_line=lines[0], zygosity="het", is_uncertain=True)
        MouseGenotype.objects.create(mouse=self.mouse, mouse_line=lines[2], zygosity="hom")
        response = self.client.post(self.url, {"selected_mouse": self.mouse.pk, "format": "xlsx"})
        sheet = load_workbook(BytesIO(response.content)).active
        self.assertEqual([sheet.cell(4, col).value for col in range(8, 11)], ["Line A", "Line B", "Line C"])
        self.assertEqual(sheet["H3"].value, "Genotype")
        self.assertIn("H3:J3", str(sheet.merged_cells))
        self.assertIn("K3:K4", str(sheet.merged_cells))
        self.assertEqual(sheet["K3"].value, "Notes")
        self.assertIn("(uncertain)", sheet["H5"].value)
        self.assertIsNone(sheet["I5"].value)
        self.assertTrue(sheet["J5"].value)
        self.assertTrue(render_pdf(report_groups([self.mouse]), "m-maple-otter").startswith(b"%PDF-"))

    def test_id_column_grows_to_cap_and_returns_unused_width_to_notes(self):
        for mouse_id, local_id, expected_width in (("M1", "007", 12), ("M" * 23, "L" * 7, 35), ("M" * 80, "L" * 7, 35)):
            with self.subTest(mouse_id=mouse_id):
                groups = report_groups([self.mouse])
                group = groups[0]
                group["rows"][0] = (mouse_id, *group["rows"][0][1:])
                group["local_identifiers"] = {mouse_id: local_id}
                sheet = load_workbook(BytesIO(render_excel(groups, "m-maple-otter"))).active
                self.assertEqual(sheet.column_dimensions["A"].width, expected_width)
                self.assertEqual(sheet.column_dimensions["A"].width + sheet.column_dimensions["I"].width, 86)
                self.assertEqual(sheet["A5"].value, f"{mouse_id} - {local_id}")
                self.assertTrue(sheet["A5"].alignment.wrap_text)
                if len(mouse_id) > 35:
                    self.assertGreater(sheet.row_dimensions[5].height, 23)

    def test_common_missing_result_synonyms_are_blank_but_real_results_remain(self):
        category = GenotypeCategory.objects.create(code="test-result", label="Placeholder")
        call = self.mouse.genotype_calls.get()
        call.zygosity = category.code
        call.save()
        for label in ("Unknown", "Undetermined", "None", "N/A", "n.a.", "Not done", "Not genotyped", "Not tested", "Pending", "Not available"):
            with self.subTest(label=label):
                # Unknown already exists; exercise automatic recognition by code too.
                category.label = "Placeholder" if label == "Unknown" else label
                category.save()
                call.zygosity = "unknown" if label == "Unknown" else category.code
                call.save()
                self.assertEqual(report_groups([Mouse.objects.get(pk=self.mouse.pk)])[0]["rows"][0][7], "")
        for label in ("Negative", "Null", "Wild type"):
            category.code = "test-result"
            category.label = label
            category.save()
            call.zygosity = category.code
            call.save()
            self.assertEqual(report_groups([Mouse.objects.get(pk=self.mouse.pk)])[0]["rows"][0][7], label + " (uncertain)")

    def test_excel_treats_formula_like_identifiers_and_parents_as_text(self):
        self.mouse.father = None
        self.mouse.father_external_id = '=HYPERLINK("https://example.invalid")'
        self.mouse.save()
        response = self.client.post(self.url, {"selected_mouse": self.mouse.pk, "format": "xlsx"})
        sheet = load_workbook(BytesIO(response.content)).active
        self.assertEqual(sheet["F5"].value, self.mouse.father_external_id)
        self.assertEqual(sheet["F5"].data_type, "s")

    def test_pdf_download_contains_a_real_pdf_and_selection_share_code(self):
        response = self.client.post(self.url, {"selected_mouse": self.mouse.pk, "format": "pdf"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertIn('.pdf"', response["Content-Disposition"])
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertTrue(response.content.startswith(b"%PDF-"))
        self.assertEqual(SharedLink.objects.get().animals.get().mouse_id, self.mouse.pk)

    def test_pdf_paginates_notes_longer_than_one_page(self):
        groups = report_groups([self.mouse])
        groups[0]["rows"][0] = (*groups[0]["rows"][0][:-1], "Long notes with <tags> & accents café.\n" * 150)
        self.assertTrue(render_pdf(groups, "m-maple-otter").startswith(b"%PDF-"))

    def test_form_offers_optional_custom_line_field(self):
        response = self.client.get(self.url, {"selected_mouse": self.mouse.pk})
        self.assertEqual(response.status_code, 200)
        self.assertIn("custom_line", response.context["form"].fields)
        field = response.context["form"].fields["custom_line"]
        self.assertFalse(field.required)
        self.assertLessEqual(field.max_length, 255)
        self.assertContains(response, "Custom line")

    def test_excel_custom_line_appears_between_metadata_and_table(self):
        custom = "All animals were bred in-house, cohort 2026-01"
        response = self.client.post(
            self.url, {"selected_mouse": self.mouse.pk, "format": "xlsx", "custom_line": custom},
        )
        self.assertEqual(response.status_code, 200)
        sheet = load_workbook(BytesIO(response.content)).active
        self.assertEqual(sheet["A3"].value, custom)
        self.assertIn("A3:E3", str(sheet.merged_cells))
        self.assertEqual(sheet["A3"].alignment.horizontal, "center")
        self.assertEqual([cell.value for cell in sheet[4]], list(HEADINGS))
        self.assertEqual(sheet["H5"].value, "Report gene")
        self.assertEqual(sheet["A6"].value, "Animal / 001 - 007")
        self.assertEqual(sheet.freeze_panes, "B6")
        self.assertEqual(sheet.print_title_rows, "$1:$5")

    def test_excel_blank_custom_line_adds_no_row(self):
        for value in ("", "   "):
            with self.subTest(value=value):
                response = self.client.post(
                    self.url, {"selected_mouse": self.mouse.pk, "format": "xlsx", "custom_line": value},
                )
                self.assertEqual(response.status_code, 200)
                sheet = load_workbook(BytesIO(response.content)).active
                self.assertEqual([cell.value for cell in sheet[3]], list(HEADINGS))
                self.assertEqual(sheet["H4"].value, "Report gene")
                self.assertEqual(sheet["A5"].value, "Animal / 001 - 007")
                self.assertEqual(sheet.freeze_panes, "B5")
                self.assertEqual(sheet.print_title_rows, "$1:$4")

    def test_pdf_custom_line_is_printed_only_when_set(self):
        import pymupdf

        custom = "Cohort 2026-01, all bred in-house"
        groups = report_groups([self.mouse])
        with_line = render_pdf(groups, "m-maple-otter", custom_line=custom)
        without_line = render_pdf(groups, "m-maple-otter")
        self.assertTrue(with_line.startswith(b"%PDF-"))
        self.assertTrue(without_line.startswith(b"%PDF-"))
        text_with = pymupdf.open(stream=with_line).load_page(0).get_text()
        text_without = pymupdf.open(stream=without_line).load_page(0).get_text()
        self.assertIn(custom, text_with)
        self.assertNotIn(custom, text_without)
