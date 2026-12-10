from datetime import date
from urllib.parse import parse_qs, urlsplit

from django.test import override_settings
from django.urls import reverse

from ..forms import individual_mouse_field_prefix
from ..models import Experiment, Mouse, Project, Protocol, RecordingType
from ..views.common import url_with_query_params
from .test_navigation import Markup
from ._access_support import grant_role
from ._support import AuthenticatedTestCase, create_recording


@override_settings(ALLOWED_HOSTS=["testserver"])
class AnimalSummaryPopupTests(AuthenticatedTestCase):
    def setUp(self):
        self.protocol = Protocol.objects.create(protocol_number=82, licence_reference="POPUP", name="Popup protocol")
        self.mice = [
            Mouse.objects.create(mouse_id=f"Popup-{index}", protocol=self.protocol, date_of_birth=date(2026, 1, 2))
            for index in range(2)
        ]
        self.summary_url = reverse("lab:animal_summary", args=[self.mice[0].pk])

    def test_full_page_summary_keeps_app_chrome(self):
        response = self.client.get(self.summary_url)
        self.assertContains(response, "data-app-header")
        self.assertContains(response, 'class="breadcrumbs"')
        self.assertNotContains(response, "data-embedded-page")
        self.assertContains(response, "lab/animal_summary_popup.js")

    def test_embedded_summary_hides_chrome_and_links_leave_the_frame(self):
        response = self.client.get(self.summary_url, {"embed": "1", "return_url": "/mice/"})
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "data-app-header")
        self.assertNotContains(response, 'class="breadcrumbs"')
        self.assertContains(response, "data-embedded-page")
        self.assertContains(response, '<base target="_top">')

    def test_summary_views_may_be_framed_by_the_same_site_only(self):
        self.assertEqual(self.client.get(self.summary_url)["X-Frame-Options"], "SAMEORIGIN")
        view_selected = reverse("lab:view_selected_mice_licence_protocol", args=["POPUP", 82])
        response = self.client.get(view_selected, {"selected_mouse": [mouse.pk for mouse in self.mice]})
        self.assertEqual(response["X-Frame-Options"], "SAMEORIGIN")
        response = self.client.get(reverse("lab:view_selected_mice_all"), {"selected_mouse": self.mice[0].pk})
        self.assertEqual(response["X-Frame-Options"], "SAMEORIGIN")
        self.assertEqual(self.client.get(reverse("lab:mice_page"))["X-Frame-Options"], "DENY")

    def test_embedded_edit_link_returns_to_the_full_summary(self):
        response = self.client.get(self.summary_url, {"embed": "1", "return_url": "/mice/"})
        edit = Markup(response.content.decode()).find("a", **{"data-mouse-summary-edit": None})[0]
        return_url = parse_qs(urlsplit(edit.attrs["href"]).query)["return_url"][0]
        self.assertNotIn("embed", parse_qs(urlsplit(return_url).query))

    def popup_edit(self, page="/procedures/?page=2"):
        """Mimic the popup: an Edit animals link whose return_url reopens the summary on `page`."""
        view_url = reverse("lab:view_selected_mice_licence_protocol", args=["POPUP", 82])
        response = self.client.get(view_url, {"selected_mouse": [mouse.pk for mouse in self.mice], "embed": "1"})
        edit_link = Markup(response.content.decode()).find("a", **{"data-mouse-summary-edit": None})[0].attrs["href"]
        summary = parse_qs(urlsplit(edit_link).query)["return_url"][0]
        return urlsplit(edit_link).path, url_with_query_params(page, summary_popup=summary), view_url

    def reopened_summary(self, result):
        self.assertEqual(result.status_code, 302)
        target = urlsplit(result.url)
        self.assertEqual(target.path, "/procedures/")
        self.assertEqual(parse_qs(target.query)["page"], ["2"])
        return urlsplit(parse_qs(target.query)["summary_popup"][0])

    def test_saving_from_the_popup_returns_to_the_page_with_the_popup_reopened(self):
        edit_path, return_url, view_url = self.popup_edit()
        result = self.client.post(edit_path, {
            "apply_bulk_edit": "1", "selected_mouse": [mouse.pk for mouse in self.mice], "return_url": return_url,
        })
        summary = self.reopened_summary(result)
        self.assertEqual(summary.path, view_url)
        self.assertNotIn("embed", parse_qs(summary.query))

    def test_popup_summary_follows_renamed_animals(self):
        edit_path, return_url, _ = self.popup_edit()
        result = self.client.post(edit_path, {
            "apply_bulk_edit": "1", "selected_mouse": [mouse.pk for mouse in self.mice],
            "return_url": return_url, "confirm_mouse_ids": "on",
            individual_mouse_field_prefix(self.mice[0]) + "_mouse_id": "Popup renamed",
        })
        summary = self.reopened_summary(result)
        self.assertEqual(parse_qs(summary.query)["selected_mouse"], ["Popup renamed", self.mice[1].pk])

    def test_popup_summary_follows_a_protocol_move_but_the_page_underneath_does_not(self):
        new_protocol = Protocol.objects.create(licence_reference="POPNEW", protocol_number=83, name="New protocol")
        edit_path, return_url, view_url = self.popup_edit(page="/procedures/?page=2")
        result = self.client.post(edit_path, {
            "apply_bulk_edit": "1", "selected_mouse": [mouse.pk for mouse in self.mice],
            "return_url": return_url, "update_protocol": "on", "protocol": new_protocol.pk,
        })
        summary = self.reopened_summary(result)
        self.assertEqual(summary.path, reverse("lab:view_selected_mice_licence_protocol", args=["POPNEW", 83]))
        self.assertEqual(self.client.get(summary.path, parse_qs(summary.query)).status_code, 200)

    def test_deleting_from_the_popup_does_not_reopen_it(self):
        edit_path, return_url, _ = self.popup_edit()
        delete_url = reverse("lab:delete_selected_mice_licence_protocol", args=["POPUP", 82])
        result = self.client.post(delete_url, {
            "selected_mouse": [mouse.pk for mouse in self.mice], "return_url": return_url, "confirm_delete": "1",
        })
        self.assertEqual(result.status_code, 302)
        self.assertNotIn("summary_popup", parse_qs(urlsplit(result.url).query))
        self.assertEqual(Mouse.objects.filter(pk__in=[mouse.pk for mouse in self.mice]).count(), 0)

    def test_reopen_marker_goes_to_the_script_and_not_into_links(self):
        # Regression: the marker was copied into rows-per-page, sort and pagination
        # links and return_url values, so later clicks reopened the popup.
        response = self.client.get(reverse("lab:mice_page"), {"per_page": "25", "summary_popup": self.summary_url})
        self.assertContains(response, f'data-summary-popup-reopen="{self.summary_url}"')
        self.assertEqual(response.content.decode().count("summary_popup"), 1)
        self.assertNotIn("summary_popup", response.wsgi_request.GET)
        self.assertNotIn("summary_popup", response.wsgi_request.get_full_path())

    def test_pages_without_the_marker_do_not_reopen_the_popup(self):
        response = self.client.get(reverse("lab:mice_page"))
        self.assertNotContains(response, "data-summary-popup-reopen")

    def test_recording_animals_summary_may_be_framed_and_embedded(self):
        kind = RecordingType.objects.get(slug="imaging")
        project = Project.objects.create(name="Popup project")
        experiment = Experiment.objects.create(project=project, name="Popup experiment", recording_type=kind)
        recording = create_recording(experiment=experiment, recording_type=kind, owner=self.user, recording_date=date(2026, 3, 4), mice=self.mice)
        url = reverse("lab:recording_animals", args=[project.pk, experiment.pk, recording.pk])
        response = self.client.get(url, {"embed": "1"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["X-Frame-Options"], "SAMEORIGIN")
        self.assertContains(response, "data-embedded-page")
        self.assertNotContains(response, "data-app-header")


@override_settings(ALLOWED_HOSTS=["testserver"])
class RecordingEditPopupTests(AuthenticatedTestCase):
    def setUp(self):
        protocol = Protocol.objects.create(protocol_number=84, licence_reference="POPREC", name="Popup recording protocol")
        self.mouse = Mouse.objects.create(mouse_id="Popup-rec", protocol=protocol)
        kind = RecordingType.objects.create(name="Popup assay", slug="popup-assay")
        project = Project.objects.create(name="Popup recording project")
        experiment = Experiment.objects.create(project=project, name="Popup recording experiment", recording_type=kind)
        self.recording = create_recording(
            experiment=experiment, recording_type=kind, owner=self.user, recording_date=date(2026, 3, 4), mice=[self.mouse],
        )
        self.edit_url = reverse("lab:edit_recording", args=[project.pk, experiment.pk, self.recording.pk])
        self.list_url = reverse("lab:recordings_page", args=[project.pk, experiment.pk]) + "?page=2"

    def data(self, **overrides):
        return {"recording_date": "2026-12-01", "mice": self.mouse.pk, "data_paths": "", "notes": "Popup note", "return_url": self.list_url, **overrides}

    def test_embedded_edit_form_posts_inside_the_frame(self):
        response = self.client.get(self.edit_url, {"embed": "1", "return_url": self.list_url})
        self.assertEqual(response["X-Frame-Options"], "SAMEORIGIN")
        self.assertContains(response, '<base target="_self">')
        self.assertContains(response, "data-embedded-page")
        self.assertNotContains(response, "data-app-header")

    def test_saving_in_the_popup_hands_the_destination_to_the_page_underneath(self):
        response = self.client.post(f"{self.edit_url}?embed=1", self.data())
        self.assertEqual(response.status_code, 200)
        markup = Markup(response.content.decode())
        self.assertEqual(markup.find("body")[0].attrs["data-next-url"], self.list_url)
        self.assertNotContains(response, "was updated successfully")
        self.recording.refresh_from_db()
        self.assertEqual(self.recording.notes, "Popup note")
        # The success message is still waiting for the page underneath.
        self.assertContains(self.client.get(self.list_url), f"Recording {self.recording.pk} was updated successfully.")

    def test_invalid_popup_edit_stays_in_the_frame(self):
        response = self.client.post(f"{self.edit_url}?embed=1", self.data(recording_date=""))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "data-embedded-page")
        self.assertNotContains(response, "data-popup-done")

    def test_full_page_edit_still_redirects(self):
        response = self.client.post(self.edit_url, self.data())
        self.assertRedirects(response, self.list_url, fetch_redirect_response=False)


@override_settings(ALLOWED_HOSTS=["testserver"])
class ProjectAndExperimentEditPopupTests(AuthenticatedTestCase):
    def setUp(self):
        grant_role(self.user, "lab_manager")
        self.kind = RecordingType.objects.create(name="Popup project assay", slug="popup-project-assay")
        self.project = Project.objects.create(name="Popup editable project", owner=self.user)
        self.experiment = Experiment.objects.create(project=self.project, name="Popup editable experiment", recording_type=self.kind)
        self.projects_url = reverse("lab:projects_page") + "?page=2"
        self.experiments_url = reverse("lab:experiments_page", args=[self.project.pk]) + "?status=current"
        self.forms = {
            "project": (
                reverse("lab:edit_project", args=[self.project.pk]), self.projects_url,
                {"name": "Popup renamed project", "active": "on", "members": [self.user.pk]},
                "Project Popup renamed project was updated successfully.",
            ),
            "experiment": (
                reverse("lab:edit_experiment", args=[self.project.pk, self.experiment.pk]), self.experiments_url,
                {"name": "Popup renamed experiment", "recording_type_query": self.kind.name},
                "Experiment Popup renamed experiment was updated successfully.",
            ),
        }

    def test_embedded_edit_forms_post_inside_the_frame(self):
        for name, (url, list_url, _, _) in self.forms.items():
            with self.subTest(name):
                response = self.client.get(url, {"embed": "1", "return_url": list_url})
                self.assertEqual(response["X-Frame-Options"], "SAMEORIGIN")
                self.assertContains(response, '<base target="_self">')
                self.assertNotContains(response, "data-app-header")

    def test_saving_in_the_popup_hands_the_destination_to_the_page_underneath(self):
        for name, (url, list_url, data, message) in self.forms.items():
            with self.subTest(name):
                response = self.client.post(f"{url}?embed=1", {"return_url": list_url, **data})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(Markup(response.content.decode()).find("body")[0].attrs["data-next-url"], list_url)
                self.assertContains(self.client.get(list_url), message)

    def test_full_page_edits_still_redirect(self):
        for name, (url, list_url, data, _) in self.forms.items():
            with self.subTest(name):
                response = self.client.post(url, {"return_url": list_url, **data})
                self.assertRedirects(response, list_url, fetch_redirect_response=False)
