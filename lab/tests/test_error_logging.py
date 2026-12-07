import io
import logging

from django.test import SimpleTestCase, override_settings
from django.urls import path


def broken_view(request):
    raise RuntimeError("summary exploded")


urlpatterns = [path("broken/", broken_view)]


@override_settings(ROOT_URLCONF=__name__, ALLOWED_HOSTS=["testserver"], DEBUG=False)
class ServerErrorLoggingTests(SimpleTestCase):
    """With DEBUG off, a 500 must reach the console so `docker-compose logs`
    shows the traceback (Django's default only emails ADMINS)."""

    def test_server_error_traceback_is_written_to_the_console(self):
        [handler] = logging.getLogger("django").handlers
        self.assertIsInstance(handler, logging.StreamHandler)
        stream = io.StringIO()
        previous = handler.setStream(stream)
        try:
            self.client.raise_request_exception = False
            response = self.client.get("/broken/")
        finally:
            handler.setStream(previous)
        self.assertEqual(response.status_code, 500)
        output = stream.getvalue()
        self.assertIn("ERROR django.request: Internal Server Error: /broken/", output)
        self.assertIn("Traceback (most recent call last)", output)
        self.assertIn("RuntimeError: summary exploded", output)

    def test_refused_and_missing_pages_stay_out_of_the_log_by_default(self):
        [handler] = logging.getLogger("django").handlers
        stream = io.StringIO()
        previous = handler.setStream(stream)
        try:
            self.assertEqual(self.client.get("/missing/").status_code, 404)
        finally:
            handler.setStream(previous)
        self.assertEqual(stream.getvalue(), "")
