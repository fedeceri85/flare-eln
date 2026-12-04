from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from ._access_support import grant_role


@override_settings(ALLOWED_HOSTS=["testserver"])
class UserSettingsTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = grant_role(
            User.objects.create_user(
                username="personal-settings-user",
                password="Old-password-482!",
            ),
            "read_only",
        )
        self.other = User.objects.create_user(username="other-colour-user")
        self.client.force_login(self.user)
        self.settings_url = reverse("lab:settings_page")
        self.user_settings_url = reverse("lab:user_settings")
        self.password_url = reverse("lab:password_change")

    def test_header_name_links_to_personal_settings_and_settings_page_has_no_card(self):
        home = self.client.get(reverse("lab:home"))
        self.assertContains(home, f'class="account-name" href="{self.user_settings_url}"')
        self.assertContains(home, "user-tag--custom")
        self.assertNotContains(home, f'href="{self.password_url}"')

        # The test user is read-only: Settings is hidden from the nav and closed.
        self.assertNotContains(home, f'href="{self.settings_url}"')
        self.assertEqual(self.client.get(self.settings_url).status_code, 403)

        personal = self.client.get(self.user_settings_url)
        self.assertEqual(personal.status_code, 200)
        self.assertContains(personal, 'type="color"')
        self.assertContains(personal, self.password_url)

    def test_user_can_change_only_their_own_colour(self):
        other_colour = self.other.appearance.colour
        response = self.client.post(
            self.user_settings_url,
            {"colour": "#123456", "user": self.other.pk},
            follow=True,
        )
        self.assertRedirects(response, self.user_settings_url)
        self.user.appearance.refresh_from_db()
        self.other.appearance.refresh_from_db()
        self.assertEqual(self.user.appearance.colour, "#123456")
        self.assertEqual(self.other.appearance.colour, other_colour)
        self.assertContains(response, "--user-tag-bg:#123456")

    def test_invalid_colour_is_rejected(self):
        original = self.user.appearance.colour
        response = self.client.post(self.user_settings_url, {"colour": "#12zzzz"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Choose a valid colour")
        self.user.appearance.refresh_from_db()
        self.assertEqual(self.user.appearance.colour, original)

    def test_password_change_returns_to_user_settings(self):
        response = self.client.post(self.password_url, {
            "old_password": "Old-password-482!",
            "new_password1": "New-password-593!",
            "new_password2": "New-password-593!",
        })
        self.assertRedirects(response, reverse("lab:password_change_done"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("New-password-593!"))
        done = self.client.get(reverse("lab:password_change_done"))
        self.assertContains(done, self.user_settings_url)

