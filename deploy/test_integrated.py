"""Update safety: immutable artifacts, literal secrets, scope and recoverable state."""
import hashlib
from io import BytesIO
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
import zipfile
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).parent / "integrated"))
import install as update


class IntegratedDeviceConfigTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.patch = patch.object(update, "CFG", self.root)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.pending = self.root / "pending"
        self.pending.mkdir()
        self.env = self.pending / "web.env"
        update.write_env(self.env, {"GEMINI_API_KEY": "fixture-preserved-ai"})
        self.identity = self.root / "firebase-device-service.json"
        self.identity.write_text(json.dumps({"type": "service_account", "project_id": "dispensalud-130f5"}))
        self.identity.chmod(0o600)
        self.installer = update.Installer.__new__(update.Installer)
        self.installer.state = {"phase": "prepared", "pending": str(self.pending), "release": str(self.root / "release")}
        self.installer.owned_run = Mock()

    def test_device_activation_preserves_ai_and_checks_firestore_before_writing(self):
        self.installer.configure_devices(self.identity)
        values = update.read_env(self.env)
        self.assertEqual(values["GEMINI_API_KEY"], "fixture-preserved-ai")
        self.assertEqual(values["DISPENSALUD_DEVICES_ENABLED"], "1")
        self.assertEqual(values["GOOGLE_APPLICATION_CREDENTIALS"], self.identity.resolve().as_posix())
        self.assertIn("check_devices", self.installer.owned_run.call_args.args[1])

    def test_failed_firestore_check_keeps_the_prepared_environment(self):
        before = self.env.read_bytes()
        self.installer.owned_run.side_effect = update.UpdateError("fixture read denied")
        with self.assertRaises(update.UpdateError):
            self.installer.configure_devices(self.identity)
        self.assertEqual(self.env.read_bytes(), before)

    def test_wrong_project_or_public_identity_path_cannot_activate(self):
        self.identity.write_text(json.dumps({"type": "service_account", "project_id": "other-project"}))
        with self.assertRaises(update.UpdateError):
            self.installer.configure_devices(self.identity)
        public = self.pending / "public.json"
        public.write_text("{}")
        with self.assertRaises(update.UpdateError):
            self.installer.configure_devices(public)
        self.installer.owned_run.assert_not_called()

class IntegratedUpdateTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)

    def archive(self, change=None, extra=None):
        files = {n: b"fixture" for n in ["web/manage.py", "web/config/urls.py", "web/requirements.txt",
            "web/inventory/migrations/0001_initial.py", "web/portal/prescription_ai/views.py",
            "spring/portal/target/portal-1.0.0-SNAPSHOT.jar",
            "spring/supervision/target/supervision-1.0.0-SNAPSHOT.jar"]}
        if change:
            files.update(change)
        manifest = {"files": {n: hashlib.sha256(b).hexdigest() for n, b in files.items()}}
        p = self.root / "runtime.tar.gz"
        with tarfile.open(p, "w:gz") as bundle:
            for name, content in {**files, "SOURCE_MANIFEST.json": json.dumps(manifest).encode()}.items():
                info = tarfile.TarInfo(name)
                info.size = len(content)
                bundle.addfile(info, BytesIO(content))
            if extra:
                bundle.addfile(extra)
        return p, update.digest(p)

    def test_valid_complete_runtime_is_accepted_without_extraction(self):
        archive, sha = self.archive()
        result = update.checked_archive(archive, sha)
        self.assertIn("web/portal/prescription_ai/views.py", result["files"])
        self.assertFalse((self.root / "web").exists())

    def test_wrong_release_checksum_fails_before_extraction(self):
        archive, _ = self.archive()
        with self.assertRaises(update.UpdateError):
            update.checked_archive(archive, "0" * 64)

    def test_traversal_absolute_and_private_paths_are_rejected(self):
        for name in ["../outside", "/etc/private", "web/data/account.json", "web/.venv/site.py", "web\\evil"]:
            with self.subTest(name=name):
                archive, sha = self.archive({name: b"private"})
                with self.assertRaises(update.UpdateError):
                    update.checked_archive(archive, sha)

    def test_symlink_hardlink_and_duplicate_members_are_rejected(self):
        for kind in [tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.REGTYPE]:
            extra = tarfile.TarInfo("web/manage.py")
            extra.type = kind
            extra.linkname = "/etc/private"
            archive, sha = self.archive(extra=extra)
            with self.subTest(kind=kind), self.assertRaises(update.UpdateError):
                update.checked_archive(archive, sha)

    def test_missing_component_or_extra_unmanifested_file_is_rejected(self):
        archive, sha = self.archive()
        with tarfile.open(archive) as source:
            payload = {m.name: source.extractfile(m).read() for m in source.getmembers()}
        for name in ["web/manage.py", "SOURCE_MANIFEST.json"]:
            p = self.root / (name.replace("/", "-") + ".tar")
            with tarfile.open(p, "w") as bundle:
                for n, content in payload.items():
                    if n != name:
                        info = tarfile.TarInfo(n)
                        info.size = len(content)
                        bundle.addfile(info, BytesIO(content))
            with self.assertRaises(update.UpdateError):
                update.checked_archive(p, update.digest(p))

    def test_literal_environment_roundtrip_does_not_execute_substitution(self):
        path = self.root / "web.env"
        values = {"DJANGO_SECRET_KEY": "literal-$(touch UNEXPECTED)-$HOME-'quoted'", "EMPTY": ""}
        update.write_env(path, values)
        self.assertEqual(update.read_env(path), values)
        self.assertFalse((self.root / "UNEXPECTED").exists())

    def test_duplicate_and_unsupported_environment_syntax_fail_closed(self):
        path = self.root / "web.env"
        for text in ["A=1\nA=2", "export A=secret", 'A="unterminated', "A=secret\\escape"]:
            path.write_text(text)
            with self.subTest(text=text), self.assertRaises(update.UpdateError):
                update.read_env(path)

    def test_configuration_preserves_django_identity_and_rejects_missing_key(self):
        original = {"DJANGO_SECRET_KEY": "existing-" * 10, "DJANGO_DATA_DIR": str(update.BASE / "shared"),
            "DISPENSALUD_SUPERVISION_TOKEN": "server-only", "OTHER_COURSE_VALUE": "preserve",
            "FIRESTORE_EMULATOR_HOST": "127.0.0.1:8089"}
        result = update.candidate_environment(original)
        self.assertEqual(result["DJANGO_SECRET_KEY"], original["DJANGO_SECRET_KEY"])
        self.assertEqual(result["OTHER_COURSE_VALUE"], "preserve")
        self.assertNotIn("DISPENSALUD_SUPERVISION_TOKEN", result)
        self.assertNotIn("FIRESTORE_EMULATOR_HOST", result)
        self.assertEqual(result["DISPENSALUD_FIREBASE_EMULATORS"], "false")
        self.assertEqual(result["DISPENSALUD_SPRING_URL"], "http://127.0.0.1:8091")
        with self.assertRaises(update.UpdateError):
            update.candidate_environment({**original, "DJANGO_SECRET_KEY": ""})
        with self.assertRaises(update.UpdateError):
            update.candidate_environment({**original, "DJANGO_DATA_DIR": "/other-course"})

    def test_service_scope_separates_secrets_and_keeps_loopback_upstream(self):
        portal, supervisor, web = [update.unit_text(n) for n in ["portal", "supervision", "web"]]
        self.assertIn("DynamicUser=yes", portal)
        self.assertIn("portal.env", portal)
        self.assertNotIn("web.env", portal)
        self.assertIn("supervision.env", supervisor)
        self.assertIn("MemoryMax=512M", supervisor)
        self.assertIn("web.env", web)
        self.assertIn("MemoryMax=384M", web)
        self.assertIn("/shared", web)
        for text in [portal, supervisor, web]:
            self.assertNotIn("nginx.service", text)
            self.assertNotIn("mosquitto", text)
            self.assertNotIn("GEMINI_API_KEY=", text)
            self.assertIn("ProtectSystem=strict", text)

    def test_http_smoke_rejects_failed_auth_boundary(self):
        with patch.object(update, "http_status", return_value=(200, b"")):
            with self.assertRaisesRegex(update.UpdateError, "HTTP"):
                update.smoke(18002)

    def test_ai_stdin_cannot_modify_active_configuration(self):
        obj = object.__new__(update.Installer)
        obj.state = {"phase": "active"}
        with self.assertRaises(update.UpdateError):
            obj.configure_ai(True)

    def test_modified_live_environment_blocks_activation_before_stop(self):
        obj = object.__new__(update.Installer)
        obj.state = {"phase": "prepared", "previous": str(self.root), "previousEnvSha256": "old"}
        (self.root / "web.env").write_text("EXAMPLE=changed")
        with patch.object(update, "CFG", self.root), patch.object(obj, "current", return_value=self.root), patch.object(obj, "check_units"), patch.object(obj, "check_ports"), patch.object(obj, "run") as run:
            with self.assertRaisesRegex(update.UpdateError, "entorno activo"):
                obj.activate()
        run.assert_not_called()

    def test_changed_current_blocks_rollback_before_stopping_services(self):
        obj = object.__new__(update.Installer)
        obj.state = {"backupReady": True, "previous": "/old", "release": "/candidate"}
        with patch.object(obj, "current", return_value=Path("/someone-else")), patch.object(obj, "run") as run:
            with self.assertRaises(update.UpdateError):
                obj.rollback()
        run.assert_not_called()

    def test_working_directory_is_explicit_for_subprocesses(self):
        obj = object.__new__(update.Installer)
        obj.log = self.root / "install.log"
        with patch.object(update, "BASE", self.root), patch.object(update.subprocess, "run", return_value=Mock(returncode=0)) as run:
            obj.run("validate", ["program"])
        self.assertEqual(run.call_args.kwargs["cwd"], self.root)

    def test_venv_link_ownership_cannot_change_interpreter_target(self):
        folder = self.root / "release"
        folder.mkdir()
        (folder / "python").write_text("interpreter link fixture")
        outside_owner = {"uid": 0}
        def chown(path, uid, gid, follow_symlinks=True):
            if Path(path).name == "python" and follow_symlinks:
                outside_owner["uid"] = uid
        with patch.object(update.os, "chown", side_effect=chown, create=True):
            update.build_ownership(folder, 1001, 1001)
        self.assertEqual(outside_owner["uid"], 0)

    def test_diagnostics_remove_env_credentials_and_bearer_tokens(self):
        value = "a-private-env-secret-value"
        raw = "Failure at /home/ubuntu\n" + value + "\nAuthorization: Bearer abc123\nAQ." + "x" * 25
        output = update.redact_log(raw, [value])
        self.assertNotIn(value, output)
        self.assertNotIn("abc123", output)
        self.assertNotIn("AQ.", output)
        self.assertIn("/home/ubuntu", output)


class DeploymentStateTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.config = Path(self.folder.name)
        self.old_sha, self.new_sha = "a" * 64, "b" * 64
        self.legacy = self.config / "integrated-update.json"
        self.original = {"phase": "active", "sha256": self.old_sha,
                         "release": "/srv/dispensalud-web/releases/old", "backup": "preserved"}
        self.legacy.write_text(json.dumps(self.original))

    def test_old_commands_and_existing_package_keep_legacy_record(self):
        self.assertEqual(update.deployment_state_path(self.config), self.legacy)
        self.assertEqual(update.deployment_state_path(self.config, self.old_sha), self.legacy)

    def test_next_package_gets_independent_state_without_changing_previous(self):
        previous = self.legacy.read_bytes()
        next_path = update.deployment_state_path(self.config, self.new_sha)
        self.assertFalse(next_path.exists())
        next_path.write_text(json.dumps({"phase": "prepared", "sha256": self.new_sha}))
        self.assertEqual(update.deployment_state_path(self.config, self.new_sha), next_path)
        self.assertEqual(self.legacy.read_bytes(), previous)
        self.assertEqual(json.loads(self.legacy.read_text()), self.original)

    def test_scoped_state_takes_priority_when_legacy_record_has_other_version(self):
        scoped = self.config / ("integrated-update-" + self.new_sha + ".json")
        scoped.write_text(json.dumps({"phase": "rolled-back", "sha256": self.new_sha}))
        self.assertEqual(update.deployment_state_path(self.config, self.new_sha), scoped)

    def test_wrong_package_record_is_rejected(self):
        scoped = self.config / ("integrated-update-" + self.new_sha + ".json")
        scoped.write_text(json.dumps({"phase": "active", "sha256": self.old_sha}))
        with self.assertRaisesRegex(update.UpdateError, "otro paquete"):
            update.deployment_state_path(self.config, self.new_sha)

    def test_invalid_identifiers_cannot_select_paths(self):
        for value in ["../other", "A" * 64, "b" * 63, "", "b" * 65]:
            with self.subTest(value=value), self.assertRaises(update.UpdateError):
                update.deployment_state_path(self.config, value)

    def test_state_symlink_is_rejected(self):
        with patch.object(Path, "is_symlink", return_value=True):
            with self.assertRaisesRegex(update.UpdateError, "enlace"):
                update.deployment_state_path(self.config, self.new_sha)

    def test_selected_package_mismatch_is_rejected_before_extraction(self):
        installer = object.__new__(update.Installer)
        installer.deployment = self.new_sha
        with patch.object(update, "checked_archive") as check:
            with self.assertRaisesRegex(update.UpdateError, "no coincide"):
                installer.prepare(self.config / "runtime.tar.gz", self.old_sha)
        check.assert_not_called()


class AndroidDownloadTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.sha = "c" * 64
        self.release = self.root / "releases" / ("cps-ai-" + self.sha[:12])
        (self.release / "web/staticfiles/portal").mkdir(parents=True)
        self.source = self.root / "phone.apk"
        with zipfile.ZipFile(self.source, "w") as archive:
            archive.writestr("AndroidManifest.xml", "fixture")
            archive.writestr("classes.dex", "fixture")
        self.apk_sha = update.digest(self.source)
        self.installer = object.__new__(update.Installer)
        self.installer.state = {"phase": "prepared", "sha256": self.sha, "release": str(self.release)}
        self.installer.state_path = self.root / "state.json"
        patcher = patch.object(update, "BASE", self.root)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_public_binary_is_exact_and_does_not_enter_application_source(self):
        self.installer.publish_apk(self.source, self.apk_sha)
        target = self.release / "web/staticfiles/portal/downloads" / ("dispensalud-" + self.apk_sha[:12] + ".apk")
        self.assertEqual(target.read_bytes(), self.source.read_bytes())
        self.assertTrue(self.installer.state["androidApk"]["url"].startswith("https://www.dispensalud.site/static/"))
        self.assertFalse((self.release / "web/portal/static/portal/downloads").exists())

    def test_same_active_apk_is_idempotent_and_different_one_is_rejected(self):
        self.installer.publish_apk(self.source, self.apk_sha)
        self.installer.state["phase"] = "active"
        self.installer.publish_apk(self.source, self.apk_sha)
        with zipfile.ZipFile(self.source, "a") as archive:
            archive.writestr("new-resource", "another-version")
        with self.assertRaisesRegex(update.UpdateError, "release preparada nueva"):
            self.installer.publish_apk(self.source, update.digest(self.source))

    def test_hash_mismatch_cannot_publish(self):
        with self.assertRaisesRegex(update.UpdateError, "Hash"):
            self.installer.publish_apk(self.source, "0" * 64)
        self.assertNotIn("androidApk", self.installer.state)

    def test_non_apk_file_is_rejected(self):
        self.source.write_bytes(b"not an apk")
        with self.assertRaisesRegex(update.UpdateError, "APK valido"):
            self.installer.publish_apk(self.source, update.digest(self.source))
        self.assertNotIn("androidApk", self.installer.state)

    def test_unprepared_or_unrecognized_release_cannot_publish(self):
        self.installer.state["phase"] = "preparing"
        with self.assertRaises(update.UpdateError):
            self.installer.publish_apk(self.source, self.apk_sha)
        self.installer.state.update(phase="prepared", release=str(self.root / "unrelated"))
        with self.assertRaisesRegex(update.UpdateError, "no reconocida"):
            self.installer.publish_apk(self.source, self.apk_sha)
