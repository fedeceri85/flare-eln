from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from ._access_support import grant_role

DEMO = override_settings(ALLOWED_HOSTS=["testserver"], FLARE_DEMO_MODE=True, FLARE_DEMO_USERNAME="viewer")


class DemoModeOffTests(TestCase):
    @override_settings(ALLOWED_HOSTS=["testserver"])
    def test_off_by_default(self):
        self.assertEqual(self.client.post(reverse("lab:demo_login")).status_code, 404)
        page = self.client.get(reverse("lab:login"))
        self.assertContains(page, 'name="password"')
        self.assertNotContains(page, "demo-banner")


@DEMO
class DemoModeTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.viewer = grant_role(User.objects.create_user(username="viewer", password="public-demo-pw"), "read_only")
        self.admin = grant_role(User.objects.create_user(username="admin-person", password="public-demo-pw"), "administrator")
        self.superuser = User.objects.create_superuser(username="demo", password="public-demo-pw")

    def demo_login(self):
        return self.client.post(reverse("lab:demo_login"))

    def test_login_page_offers_only_the_demo_button(self):
        page = self.client.get(reverse("lab:login"))
        self.assertContains(page, "data-demo-login")
        self.assertContains(page, "demo-banner")
        self.assertNotContains(page, 'name="password"')

    def test_one_click_sign_in_as_the_read_only_account(self):
        response = self.demo_login()
        self.assertRedirects(response, reverse("lab:home"))
        home = self.client.get(reverse("lab:home"))
        self.assertEqual(home.wsgi_request.user, self.viewer)
        self.assertContains(home, "demo-banner")

    def test_next_stays_on_this_site(self):
        response = self.client.post(reverse("lab:demo_login"), {"next": reverse("lab:lab_checks")})
        self.assertRedirects(response, reverse("lab:lab_checks"))
        response = self.client.post(reverse("lab:demo_login"), {"next": "https://example.com/"})
        self.assertRedirects(response, reverse("lab:home"))

    @override_settings(FLARE_DEMO_USERNAME="admin-person")
    def test_demo_account_must_be_read_only(self):
        response = self.demo_login()
        self.assertRedirects(response, reverse("lab:login"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_normal_sign_in_is_refused_even_with_the_public_passwords(self):
        for username in ("admin-person", "demo"):
            response = self.client.post(reverse("lab:login"), {"username": username, "password": "public-demo-pw"})
            self.assertEqual(response.status_code, 403)
            self.assertNotIn("_auth_user_id", self.client.session)

    def test_other_signed_in_accounts_are_signed_out(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse("lab:home"))
        self.assertEqual(response.status_code, 302)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_changes_are_refused(self):
        self.demo_login()
        attempts = [
            (reverse("lab:password_change"),
             {"old_password": "public-demo-pw", "new_password1": "Another-pw-9182!", "new_password2": "Another-pw-9182!"}),
            (reverse("lab:user_settings"), {"colour": "#000000"}),
            (reverse("lab:create_animal_share"), {"mice": "X"}),
        ]
        for url, data in attempts:
            with self.subTest(url=url):
                response = self.client.post(url, data)
                self.assertEqual(response.status_code, 403)
                self.assertContains(response, "Not available in the demo", status_code=403)
        self.viewer.refresh_from_db()
        self.assertTrue(self.viewer.check_password("public-demo-pw"))

    def test_admin_is_closed(self):
        self.assertEqual(self.client.get("/admin/").status_code, 403)
        self.assertEqual(self.client.post("/admin/login/", {"username": "demo", "password": "public-demo-pw"}).status_code, 403)

    def test_reports_and_sign_out_still_work(self):
        self.demo_login()
        report = self.client.post(reverse("lab:animal_report"), {})
        self.assertNotEqual(report.status_code, 403)
        self.client.post(reverse("lab:logout"))
        self.assertNotIn("_auth_user_id", self.client.session)
