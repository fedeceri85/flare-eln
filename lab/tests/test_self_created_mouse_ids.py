"""Replacing an existing Animal ID with a self-created (temporary) one."""
from datetime import date
from urllib.parse import parse_qs, urlencode, urlsplit

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from ..forms import individual_mouse_field_prefix
from ..models import HistoryEvent, Mouse, MouseLine, Procedure, ProcedureType, Protocol, Species, resolve_crossing
from ..utils import mouse_id_base


@override_settings(ALLOWED_HOSTS=["testserver"])
class SelfCreatedMouseIdBase(TestCase):
    def setUp(self):
        self.client.force_login(get_user_model().objects.create_user(username="self-created-ids"))
        self.protocol = Protocol.objects.create(protocol_number=71, licence_reference="SELF", name="Self")
        species = Species.objects.create(name="Self species")
        self.line = MouseLine.objects.create(name="Selfgene", species=species)
        self.crossing, _ = resolve_crossing(species, [self.line])
        self.dob = date(2026, 3, 4)
        self.mice = [
            self.make("OFFICIAL-1", tattoo="L1"),
            self.make("OFFICIAL-2", tattoo="R1"),
        ]
        self.url = reverse("lab:edit_selected_mice_all")

    def make(self, mouse_id, **values):
        values = {"protocol": self.protocol, "status": "Alive", "date_of_birth": self.dob,
                  "breeding_pair": "BP7", "crossing_definition": self.crossing,
                  "id_status": Mouse.ID_ASSIGNED, **values}
        return Mouse.objects.create(mouse_id=mouse_id, **values)

    def expected(self, mouse, **overrides):
        values = {"date_of_birth": mouse.date_of_birth, "breeding_pair": mouse.breeding_pair,
                  "crossing": self.crossing, "tattoo": mouse.tattoo, **overrides}
        return mouse_id_base(**values)

    def payload(self, mice, generate, **extra):
        data = {"selected_mouse": [mouse.pk for mouse in mice], "apply_bulk_edit": "1", "confirm_mouse_ids": "on"}
        for mouse in mice:
            stem = individual_mouse_field_prefix(mouse)
            data[f"{stem}_mouse_id"] = mouse.pk
            if mouse in generate:
                data[f"{stem}_generate_id"] = "1"
        data.update(extra)
        return data



@override_settings(ALLOWED_HOSTS=["testserver"])
class SelfCreatedMouseIdTests(SelfCreatedMouseIdBase):
    def test_single_animal_gets_temporary_self_created_id_and_keeps_its_records(self):
        mouse = self.mice[0]
        kind = ProcedureType.objects.create(name="Self procedure")
        procedure = Procedure.objects.create(mouse=mouse, procedure_type=kind)
        response = self.client.post(self.url, self.payload([mouse], [mouse]))
        self.assertEqual(response.status_code, 302)
        new_id = self.expected(mouse)
        self.assertFalse(Mouse.all_objects.filter(pk="OFFICIAL-1").exists())
        renamed = Mouse.objects.get(pk=new_id)
        self.assertEqual((renamed.id_status, renamed.tattoo), (Mouse.ID_TEMPORARY, "L1"))
        procedure.refresh_from_db()
        self.assertEqual(procedure.mouse_id, new_id)
        event = HistoryEvent.objects.filter(record_type="animal").first()
        self.assertIsNotNone(event)
        self.assertIn("id_status", str(event.changes))

    def test_multiple_animals_get_distinct_ids_even_when_bases_match(self):
        first, second = self.mice
        Mouse.objects.filter(pk=second.pk).update(tattoo="L1", marking_type="tattoo")
        second.refresh_from_db()
        response = self.client.post(self.url, self.payload(self.mice, self.mice))
        self.assertEqual(response.status_code, 302)
        base = self.expected(first)
        self.assertEqual(
            set(Mouse.objects.values_list("pk", "id_status")),
            {(base, Mouse.ID_TEMPORARY), (base + "_01", Mouse.ID_TEMPORARY)},
        )

    def test_only_flagged_animals_change(self):
        first, second = self.mice
        response = self.client.post(self.url, self.payload(self.mice, [second]))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Mouse.objects.get(pk=first.pk).id_status, Mouse.ID_ASSIGNED)
        self.assertTrue(Mouse.objects.filter(pk=self.expected(second), id_status=Mouse.ID_TEMPORARY).exists())

    def test_generated_id_uses_details_changed_in_the_same_save(self):
        mouse = self.mice[0]
        new_dob = date(2026, 5, 6)
        response = self.client.post(self.url, self.payload(
            [mouse], [mouse], update_date_of_birth="on", date_of_birth=new_dob.isoformat(),
        ))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Mouse.objects.filter(pk=self.expected(mouse, date_of_birth=new_dob), date_of_birth=new_dob).exists())

    def test_missing_details_or_confirmation_never_write(self):
        mouse = self.mice[0]
        Mouse.objects.filter(pk=mouse.pk).update(tattoo="")
        mouse.refresh_from_db()
        response = self.client.post(self.url, self.payload([mouse], [mouse]))
        self.assertEqual(response.status_code, 200)
        self.assertIn("local identifier", str(response.context["form"].errors))
        other = self.mice[1]
        response = self.client.post(self.url, self.payload([other], [other], confirm_mouse_ids=""))
        self.assertEqual(response.status_code, 200)
        self.assertIn("confirm_mouse_ids", response.context["form"].errors)
        self.assertEqual(set(Mouse.objects.values_list("pk", flat=True)), {"OFFICIAL-1", "OFFICIAL-2"})

    def test_clash_with_existing_temporary_animal_is_a_form_error(self):
        mouse = self.mice[0]
        self.make("TEMP-TWIN", tattoo="L1", id_status=Mouse.ID_TEMPORARY)
        response = self.client.post(self.url, self.payload([mouse], [mouse]))
        self.assertEqual(response.status_code, 200)
        self.assertIn("local identifier is already used", str(response.context["form"].errors))
        self.assertTrue(Mouse.objects.filter(pk="OFFICIAL-1", id_status=Mouse.ID_ASSIGNED).exists())

    def test_editor_shows_button_for_every_animal_with_saved_preview(self):
        Mouse.objects.filter(pk=self.mice[1].pk).update(tattoo="")
        response = self.client.get(self.url, {"selected_mouse": [mouse.pk for mouse in self.mice]})
        self.assertContains(response, f'data-generate-id="{self.expected(self.mice[0])}"')
        self.assertContains(response, 'data-generate-id=""')
        self.assertContains(response, "data-generate-id=", count=2)
        self.assertNotContains(response, "data-generate-all-ids")

    def test_preview_uses_unsaved_local_identifier_and_writes_nothing(self):
        first, second = self.mice
        Mouse.objects.filter(pk=first.pk).update(tattoo="")
        first.refresh_from_db()
        stem = individual_mouse_field_prefix(first)
        data = self.payload(self.mice, [first], preview_generated_ids="1",
                            **{f"{stem}_present": "on", f"{stem}_local_identifier": "N9"})
        data.pop("apply_bulk_edit")
        response = self.client.post(self.url, data, HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        self.assertEqual(response.status_code, 200)
        previews = response.json()["previews"]
        self.assertEqual(previews[first.pk], {"id": self.expected(first, tattoo="N9"), "error": ""})
        self.assertEqual(previews[second.pk]["id"], self.expected(second))
        first.refresh_from_db()
        self.assertEqual((first.pk, first.tattoo, first.id_status), ("OFFICIAL-1", "", Mouse.ID_ASSIGNED))

    def test_preview_reports_missing_details(self):
        mouse = self.mice[0]
        Mouse.objects.filter(pk=mouse.pk).update(tattoo="", breeding_pair="")
        response = self.client.post(self.url, self.payload([mouse], [mouse], preview_generated_ids="1"))
        self.assertEqual(response.json()["previews"][mouse.pk],
                         {"id": "", "error": "Needs breeding pair, local identifier."})

    def test_saving_with_unsaved_local_identifier_creates_the_id_in_one_step(self):
        mouse = self.mice[0]
        Mouse.objects.filter(pk=mouse.pk).update(tattoo="")
        mouse.refresh_from_db()
        stem = individual_mouse_field_prefix(mouse)
        response = self.client.post(self.url, self.payload(
            [mouse], [mouse], **{f"{stem}_present": "on", f"{stem}_local_identifier": "N9"}))
        self.assertEqual(response.status_code, 302)
        renamed = Mouse.objects.get(pk=self.expected(mouse, tattoo="N9"))
        self.assertEqual((renamed.tattoo, renamed.id_status), ("N9", Mouse.ID_TEMPORARY))


@override_settings(ALLOWED_HOSTS=["testserver"])
class RenameRedirectTests(SelfCreatedMouseIdBase):
    """After any rename, saving leaves the editor in one step and follows the new IDs."""

    def post_with_return(self, return_url, generate=True, **extra):
        mouse = self.mice[0]
        data = self.payload([mouse], [mouse] if generate else [], return_url=return_url, **extra)
        return self.client.post(self.url, data)

    def test_return_to_animal_summary_follows_the_new_id(self):
        mouse = self.mice[0]
        response = self.post_with_return(reverse("lab:animal_summary", args=[mouse.pk]))
        self.assertRedirects(response, reverse("lab:animal_summary", args=[self.expected(mouse)]),
                             fetch_redirect_response=False)

    def test_ids_in_return_url_query_and_nested_return_url_are_renamed(self):
        mouse, other = self.mice
        nested = f"/recordings/?mice={mouse.pk},{other.pk}"
        response = self.post_with_return("/mice/?" + urlencode({"selected_mouse": mouse.pk, "return_url": nested}))
        location = urlsplit(response["Location"])
        query = parse_qs(location.query)
        new_id = self.expected(mouse)
        self.assertEqual(location.path, "/mice/")
        self.assertEqual(query["selected_mouse"], [new_id])
        self.assertEqual(parse_qs(urlsplit(query["return_url"][0]).query)["mice"], [f"{new_id},{other.pk}"])

    def test_typed_rename_also_leaves_the_editor(self):
        mouse = self.mice[0]
        stem = individual_mouse_field_prefix(mouse)
        response = self.post_with_return("/mice/", generate=False, **{f"{stem}_mouse_id": "HAND-TYPED"})
        self.assertRedirects(response, "/mice/", fetch_redirect_response=False)
        self.assertTrue(Mouse.objects.filter(pk="HAND-TYPED", id_status=Mouse.ID_ASSIGNED).exists())
