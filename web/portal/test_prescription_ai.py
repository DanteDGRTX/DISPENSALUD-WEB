import base64
from contextlib import closing
from io import BytesIO
import json
from pathlib import Path
import sqlite3
import tempfile
import time
import uuid
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from cryptography.hazmat.primitives.asymmetric import rsa
from django.test import SimpleTestCase, override_settings
import jwt
from PIL import Image

from portal.prescription_ai.config import configuration
from portal.prescription_ai.errors import ExtractionError
from portal.private_photos.errors import PhotoError

ENDPOINT = "/api/ai/v1/prescriptions/extract/"
FAKE_KEY = "unit-test-credential-not-a-live-api-key"
COMPLETE = {"medicamento": "Medicamento ficticio", "dosis": "Texto ficticio de receta",
            "horarios": ["20:00", "08:00"], "fechaInicio": "2026-11-22", "fechaFin": None, "warnings": []}


def image(format="JPEG", size=(320, 200), exif=False):
    output = BytesIO()
    source = Image.new("RGB", size, (40, 100, 160))
    metadata = Image.Exif()
    if exif:
        metadata[270] = "Private metadata must not leave the server"
    source.save(output, format, **({"exif": metadata} if exif else {}))
    return output.getvalue()


class ProviderResponse(BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class PrescriptionExtractionTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.override = override_settings(AI_ENABLED=True, GEMINI_API_KEY=FAKE_KEY,
            AI_MODEL="gemini-3.5-flash-lite", AI_LOCAL_CONFIG=False,
            AI_LOCAL_CONFIG_PATH=self.root / "private.json", AI_USAGE_DIR=self.root / "usage",
            AI_DAILY_PER_UID=5, AI_DAILY_TOTAL=20, FIREBASE_EMULATORS=False,
            FIREBASE_PROJECT_ID="dispensalud-130f5")
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.patch = patch("portal.private_photos.identity.public_key", return_value=self.key.public_key())
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.identity = patch("portal.private_photos.identity.remote_json", side_effect=self.upstream)
        self.identity.start()
        self.addCleanup(self.identity.stop)
        self.opener = patch("portal.prescription_ai.provider.build_opener")
        self.network = self.opener.start()
        self.addCleanup(self.opener.stop)
        self.output = dict(COMPLETE)
        self.failure = None
        self.network.return_value.open.side_effect = self.reply

    def token(self, uid="accountA", **changes):
        now = int(time.time())
        claims = {"sub": uid, "aud": "dispensalud-130f5", "iss": "https://securetoken.google.com/dispensalud-130f5",
                  "iat": now, "exp": now + 3600, "auth_time": now, "email_verified": True, **changes}
        return jwt.encode(claims, self.key, algorithm="RS256", headers={"kid": "test-key"})

    def upstream(self, url, token=None, body=None):
        if "accounts:lookup" in url:
            claims = jwt.decode(body["idToken"], options={"verify_signature": False})
            return {"users": [{"localId": claims["sub"], "emailVerified": True, "validSince": "0"}]}
        self.assertIsNone(body, "Extraction must never write a Firestore treatment")
        uid = jwt.decode(token, options={"verify_signature": False})["sub"]
        patient = "patientA" if uid == "accountA" else "patientB"
        if not url.endswith("/patients/" + patient):
            raise PhotoError("not-found", "No disponible.", 404)
        return {"fields": {"ownerUid": {"stringValue": uid}, "id": {"stringValue": patient}, "deleted": {"booleanValue": False}}}

    def reply(self, request, timeout):
        if self.failure:
            raise self.failure
        body = {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": json.dumps(self.output)}]}}]}
        return ProviderResponse(json.dumps(body).encode())

    def post(self, data=None, uid="accountA", patient="patientA", request_id=None, **headers):
        defaults = {"HTTP_AUTHORIZATION": "Bearer " + self.token(uid), "HTTP_X_DISPENSALUD_PATIENT_ID": patient,
                    "HTTP_X_DISPENSALUD_REQUEST_ID": request_id or str(uuid.uuid4())}
        defaults.update(headers)
        return self.client.post(ENDPOINT, image() if data is None else data, content_type="image/jpeg", **defaults)

    def test_complete_contract_is_review_only_and_provider_never_receives_identity(self):
        response = self.post(data=image(exif=True))
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result["schemaVersion"], 1)
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["draft"]["horarios"], ["08:00", "20:00"])
        self.assertEqual(result["draft"]["fechaInicio"], "2026-11-22")
        self.assertEqual(result["missingFields"], [])
        self.assertIn("Revisa", result["warnings"][-1])
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(response["Vary"], "Authorization")
        request = self.network.return_value.open.call_args.args[0]
        self.assertTrue(request.full_url.startswith("https://generativelanguage.googleapis.com/v1beta/models/"))
        self.assertNotIn(FAKE_KEY, request.full_url)
        self.assertEqual(request.get_header("X-goog-api-key"), FAKE_KEY)
        self.assertIsNone(request.get_header("Authorization"))
        payload = json.loads(request.data)
        self.assertNotIn("accountA", request.data.decode())
        self.assertNotIn("patientA", request.data.decode())
        jpeg = base64.b64decode(payload["contents"][0]["parts"][0]["inlineData"]["data"])
        with Image.open(BytesIO(jpeg)) as prepared:
            self.assertEqual(dict(prepared.getexif()), {})
        self.assertFalse(any(self.root.rglob("*.jpg")))

    def test_partial_does_not_invent_hours_from_dose_frequency(self):
        self.output = {**COMPLETE, "dosis": "Cada 12 horas", "horarios": [], "fechaInicio": None}
        response = self.post()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "partial")
        self.assertEqual(response.json()["missingFields"], ["horarios"])
        self.assertEqual(response.json()["draft"]["horarios"], [])
        self.assertIsNone(response.json()["draft"]["fechaInicio"])

    def test_empty_extraction_is_an_actionable_error(self):
        self.output = {"medicamento": None, "dosis": None, "horarios": []}
        response = self.post()
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["error"]["code"], "UNREADABLE_PRESCRIPTION")

    def test_invalid_and_unverified_tokens_are_rejected_before_provider(self):
        for changes, expected in [({"exp": 1}, 401), ({"aud": "foreign"}, 401), ({"email_verified": False}, 403)]:
            with self.subTest(changes=changes):
                self.assertEqual(self.post(HTTP_AUTHORIZATION="Bearer " + self.token(**changes)).status_code, expected)
        self.assertEqual(self.post(HTTP_AUTHORIZATION="").status_code, 401)
        self.network.assert_not_called()

    def test_cookie_and_query_credentials_cannot_authorize_requests(self):
        self.client.cookies["sessionid"] = "fictitious"
        self.client.cookies["csrftoken"] = "fictitious"
        self.assertEqual(self.post(HTTP_AUTHORIZATION="").status_code, 401)
        self.assertEqual(self.client.post(ENDPOINT + "?token=fictitious", image(), content_type="image/jpeg", HTTP_AUTHORIZATION="Bearer " + self.token()).status_code, 400)
        self.network.assert_not_called()

    def test_foreign_patient_and_cross_origin_never_reach_provider(self):
        self.assertEqual(self.post(uid="accountB", patient="patientA").status_code, 404)
        self.assertEqual(self.post(HTTP_ORIGIN="https://other.invalid").status_code, 403)
        self.network.assert_not_called()

    def test_method_header_and_upload_limits(self):
        for method in ("get", "put", "delete"):
            response = getattr(self.client, method)(ENDPOINT)
            self.assertEqual(response.status_code, 405)
            self.assertEqual(response["Allow"], "POST")
        self.assertEqual(self.post(patient="../bad").status_code, 400)
        self.assertEqual(self.post(request_id="not-a-uuid").status_code, 400)
        self.assertEqual(self.client.generic("POST", ENDPOINT, b"", content_type="image/jpeg",
            CONTENT_TYPE="image/jpeg", CONTENT_LENGTH="0",
            HTTP_AUTHORIZATION="Bearer " + self.token(), HTTP_X_DISPENSALUD_PATIENT_ID="patientA",
            HTTP_X_DISPENSALUD_REQUEST_ID=str(uuid.uuid4())).status_code, 413)
        self.assertEqual(self.post(data=b"x" * 524289).status_code, 413)
        self.assertEqual(self.post(CONTENT_LENGTH="invalid").status_code, 400)
        self.assertEqual(self.client.post(ENDPOINT, b"{}", content_type="application/json", HTTP_AUTHORIZATION="Bearer " + self.token()).status_code, 415)
        self.network.assert_not_called()

    def test_corrupt_png_and_oversized_dimensions_are_rejected(self):
        for data, status in [(b"not-a-jpeg", 422), (image(format="PNG"), 415), (image(size=(1281, 20)), 422)]:
            with self.subTest(status=status):
                self.assertEqual(self.post(data=data).status_code, status)
        self.network.assert_not_called()

    def test_provider_errors_and_timeouts_never_disclose_key_or_raw_details(self):
        for error, status in [(HTTPError("https://provider.invalid", 429, "private detail", {}, None), 429),
                              (HTTPError("https://provider.invalid", 403, FAKE_KEY, {}, None), 503),
                              (HTTPError("https://provider.invalid", 302, FAKE_KEY, {}, None), 503),
                              (URLError(FAKE_KEY), 503), (TimeoutError(FAKE_KEY), 503)]:
            self.failure = error
            with self.subTest(status=status):
                response = self.post()
                self.assertEqual(response.status_code, status)
                self.assertNotIn(FAKE_KEY, response.content.decode())
                self.assertNotIn("private detail", response.content.decode())

    def test_invalid_provider_drafts_are_rejected(self):
        variants = [[], {**COMPLETE, "medicamento": "x" * 201}, {**COMPLETE, "horarios": ["25:00"]},
                    {**COMPLETE, "horarios": ["08:00", "08:00"]}, {**COMPLETE, "horarios": None},
                    {**COMPLETE, "fechaInicio": "2026-99-01"}, {**COMPLETE, "fechaInicio": "20261122"},
                    {**COMPLETE, "fechaInicio": "2026-11-22", "fechaFin": "2026-11-21"},
                    {**COMPLETE, "warnings": ["x"] * 10}, {**COMPLETE, "warnings": [""]}]
        with override_settings(AI_DAILY_PER_UID=100, AI_DAILY_TOTAL=100):
            for value in variants:
                self.output = value
                with self.subTest(value=value):
                    self.assertEqual(self.post().status_code, 502)

    def test_malformed_truncated_or_oversized_provider_envelopes(self):
        bodies = [b"not json", b"x" * 65537, b'{}', b'{"candidates":[1]}',
                  b'{"candidates":[{"finishReason":"MAX_TOKENS"}]}']
        with override_settings(AI_DAILY_PER_UID=100, AI_DAILY_TOTAL=100):
            for raw in bodies:
                self.network.return_value.open.side_effect = lambda *args, raw=raw, **kw: ProviderResponse(raw)
                with self.subTest(raw=raw[:50]):
                    self.assertEqual(self.post().status_code, 502)

    def test_replay_does_not_invoke_provider_twice(self):
        request_id = str(uuid.uuid4())
        self.assertEqual(self.post(request_id=request_id).status_code, 200)
        self.assertEqual(self.post(request_id=request_id).status_code, 409)
        self.assertEqual(self.network.return_value.open.call_count, 1)

    def test_daily_limits_are_shared_and_store_no_prescription_text(self):
        with override_settings(AI_DAILY_PER_UID=1, AI_DAILY_TOTAL=1):
            self.assertEqual(self.post().status_code, 200)
            self.assertEqual(self.post().status_code, 429)
            self.assertEqual(self.post(uid="accountB", patient="patientB").status_code, 429)
        self.assertEqual(self.network.return_value.open.call_count, 1)
        with closing(sqlite3.connect(self.root / "usage/usage.sqlite3")) as db:
            rows = db.execute("SELECT * FROM requests").fetchall()
        self.assertEqual(len(rows), 1)
        self.assertNotIn("accountA", str(rows))
        self.assertNotIn(COMPLETE["medicamento"], str(rows))

    def test_disabled_missing_key_or_unsafe_model_is_unavailable(self):
        for change in [{"AI_ENABLED": False}, {"GEMINI_API_KEY": ""}, {"GEMINI_API_KEY": "key with whitespace"}, {"AI_MODEL": "https://other.invalid"}]:
            with self.subTest(change=change), override_settings(**change):
                self.assertEqual(self.post().status_code, 503)
        self.network.assert_not_called()
        self.assertFalse((self.root / "usage").exists())

    def test_local_key_configuration_is_debug_only_and_invalid_files_fail_closed(self):
        file = self.root / "private.json"
        file.write_text(json.dumps({"enabled": True, "apiKey": FAKE_KEY, "model": "gemini-3.5-flash-lite"}), encoding="utf-8")
        with override_settings(DEBUG=True, GEMINI_API_KEY="", AI_LOCAL_CONFIG=True, AI_ENABLED=False):
            self.assertEqual(configuration().api_key, FAKE_KEY)
            with override_settings(DEBUG=False):
                with self.assertRaises(ExtractionError):
                    configuration()
            with override_settings(FIREBASE_EMULATORS=True):
                with self.assertRaises(ExtractionError):
                    configuration()
            for content in ("not json", "[]", "null"):
                file.write_text(content, encoding="utf-8")
                with self.assertRaises(ExtractionError):
                    configuration()
