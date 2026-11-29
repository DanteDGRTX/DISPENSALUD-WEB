"""Credential setup and live-check guards; tests never contact Gemini."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO, BytesIO
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import configure_prescription_ai as setup
import check_prescription_ai_live as live

FAKE_KEY = "unit-test-key-not-a-real-provider-key"


class PrivateConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.target = Path(self.directory.name) / "private/ai.local.json"
        self.target_patch = patch.object(setup, "TARGET", self.target)
        self.target_patch.start()
        self.addCleanup(self.target_patch.stop)

    def test_noninteractive_setup_refuses_to_request_or_save_a_key(self):
        with patch("sys.stdin.isatty", return_value=False), patch.object(setup.getpass, "getpass") as prompt:
            with self.assertRaises(RuntimeError):
                setup.main()
        prompt.assert_not_called()
        self.assertFalse(self.target.exists())

    def test_valid_key_is_saved_privately_and_never_printed(self):
        output = StringIO()
        with patch("sys.stdin.isatty", return_value=True), patch.object(setup.getpass, "getpass", return_value=FAKE_KEY), patch("builtins.input", return_value=""), redirect_stdout(output):
            setup.main()
        saved = json.loads(self.target.read_text())
        self.assertEqual(saved["apiKey"], FAKE_KEY)
        self.assertEqual(saved["model"], setup.DEFAULT_MODEL)
        self.assertTrue(saved["enabled"])
        self.assertNotIn(FAKE_KEY, output.getvalue())

    def test_invalid_credentials_or_model_do_not_create_configuration(self):
        for key, model in [("short", ""), ("key with whitespace", ""), (FAKE_KEY, "https://other.invalid")]:
            with self.subTest(model=model), patch("sys.stdin.isatty", return_value=True), patch.object(setup.getpass, "getpass", return_value=key), patch("builtins.input", return_value=model), redirect_stdout(StringIO()):
                with self.assertRaises(RuntimeError):
                    setup.main()
                self.assertFalse(self.target.exists())

    def test_symlink_is_rejected_before_writing_credentials(self):
        with patch("sys.stdin.isatty", return_value=True), patch.object(setup.getpass, "getpass", return_value=FAKE_KEY), patch("builtins.input", return_value=""), patch.object(Path, "is_symlink", return_value=True), redirect_stdout(StringIO()):
            with self.assertRaises(RuntimeError):
                setup.main()
        self.assertFalse(self.target.exists())


class LiveCheckGuardTests(unittest.TestCase):
    def test_fictional_image_uses_the_pinned_pillow_api_without_network(self):
        from PIL import Image
        with patch("urllib.request.urlopen", side_effect=AssertionError("No network in a fixture")) as network:
            payload = live.fictional_image()
        with Image.open(BytesIO(payload)) as image:
            self.assertEqual(image.format, "JPEG")
            self.assertEqual(image.size, (1100, 650))
            image.verify()
        network.assert_not_called()

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.root_patch = patch.object(live, "ROOT", self.root)
        self.root_patch.start()
        self.addCleanup(self.root_patch.stop)

    def test_no_live_flag_refuses_before_provider_or_configuration(self):
        with patch("sys.argv", ["check_prescription_ai_live.py"]), patch("django.setup") as django_setup, redirect_stderr(StringIO()):
            with self.assertRaises(SystemExit) as error:
                live.main()
        self.assertEqual(error.exception.code, 2)
        django_setup.assert_not_called()
        self.assertFalse((self.root / "build").exists())

    def test_fixture_contains_no_metadata_and_stays_inside_android_limits(self):
        from PIL import Image
        content = live.fictional_image()
        self.assertLessEqual(len(content), 512 * 1024)
        with Image.open(BytesIO(content)) as image:
            self.assertEqual(image.format, "JPEG")
            self.assertLessEqual(max(image.size), 1280)
            self.assertEqual(dict(image.getexif()), {})

    def run_check(self, configuration=None, result=None, error=None):
        output = StringIO()
        config = SimpleNamespace(api_key=FAKE_KEY, model="gemini-3.5-flash-lite")
        with patch("sys.argv", ["check_prescription_ai_live.py", "--live"]), patch("django.setup"), patch("portal.prescription_ai.config.configuration", return_value=config, side_effect=configuration), patch("portal.prescription_ai.provider.extract", return_value=result, side_effect=error) as provider, redirect_stdout(output):
            code = live.main()
        evidence = json.loads((self.root / "build/ci/prescription-ai-live.json").read_text())
        self.assertNotIn(FAKE_KEY, output.getvalue())
        self.assertNotIn(FAKE_KEY, json.dumps(evidence))
        self.assertIn("no Android/Firebase", evidence["scope"])
        return code, evidence, provider

    def test_provider_result_and_incomplete_fixture_are_reported_honestly(self):
        valid = {"draft": {"medicamento": "MUESTRA DEMO A", "dosis": "TEXTO DEMOSTRATIVO", "horarios": ["08:00", "20:00"]}}
        code, evidence, provider = self.run_check(result=valid)
        self.assertEqual(code, 0)
        self.assertEqual(evidence["status"], "passed")
        self.assertTrue(evidence["networkAttempted"])
        provider.assert_called_once()
        code, evidence, _ = self.run_check(result={"draft": {**valid["draft"], "horarios": []}})
        self.assertEqual(code, 1)
        self.assertEqual(evidence["errorCode"], "FIXTURE_REQUIRES_REVIEW")

    def test_missing_configuration_and_provider_errors_are_reported_without_secrets(self):
        from portal.prescription_ai.errors import ExtractionError
        unavailable = ExtractionError("AI_UNAVAILABLE", "No disponible.", 503)
        code, evidence, provider = self.run_check(configuration=unavailable)
        self.assertEqual(code, 1)
        self.assertFalse(evidence["networkAttempted"])
        provider.assert_not_called()
        code, evidence, _ = self.run_check(error=unavailable)
        self.assertEqual(code, 1)
        self.assertTrue(evidence["networkAttempted"])
        self.assertEqual(evidence["errorCode"], "AI_UNAVAILABLE")
