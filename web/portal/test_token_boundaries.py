"""Regression for the CSRF review: an actual admin session is not an API token."""
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings


@override_settings(SPRING_API_URL="http://127.0.0.1:8091")
class TokenBoundaryTests(TestCase):
    def test_valid_admin_cookie_cannot_authorize_any_header_only_api(self):
        staff = get_user_model().objects.create_user("fictitious-boundary-staff", is_staff=True)
        client = Client(enforce_csrf_checks=True)
        client.force_login(staff)
        self.assertEqual(client.get("/administracion/").status_code, 200)
        # The session-authenticated admin retains normal Django CSRF protection.
        self.assertEqual(client.post("/administracion/password_change/", {}).status_code, 403)
        cases = [
            ("POST", "/api/devices/v1/", "application/json"),
            ("PUT", "/api/photos/v1/profile/", "image/jpeg"),
            ("POST", "/api/ai/v1/prescriptions/extract/", "image/jpeg"),
            ("POST", "/api/ai/v1/care-summary/", "application/json"),
            ("POST", "/api/spring/patients", "application/x-www-form-urlencoded"),
        ]
        with patch("portal.private_photos.identity.remote_json") as remote, patch("portal.devices.store.client") as database:
            for method, path, content_type in cases:
                with self.subTest(path=path):
                    response = client.generic(method, path, b"{}", content_type=content_type)
                    self.assertEqual(response.status_code, 401)
            remote.assert_not_called()
            database.assert_not_called()
