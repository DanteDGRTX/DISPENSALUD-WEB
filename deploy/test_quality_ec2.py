"""Quality installer boundaries, resumable credentials and production isolation."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
from urllib.error import HTTPError
import yaml

SPEC = importlib.util.spec_from_file_location('quality_ec2_manage', Path(__file__).parent / 'quality-ec2/manage.py')
quality = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(quality)


class QualityEC2Tests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)

    def sources(self):
        for name in quality.FILES:
            (self.root / name).write_text('fixture')
        manifest = {name: hashlib.sha256((self.root / name).read_bytes()).hexdigest() for name in quality.FILES}
        (self.root / 'MANIFEST.json').write_text(json.dumps(manifest))
        return manifest

    def test_unreviewed_or_modified_source_is_rejected(self):
        manifest = self.sources()
        self.assertEqual(quality.validate_source(self.root), manifest)
        (self.root / 'manage.py').write_text('modified')
        with self.assertRaisesRegex(quality.SetupError, 'Hash'):
            quality.validate_source(self.root)

    def test_manifest_cannot_add_private_files(self):
        manifest = self.sources()
        manifest['private.env'] = 'anything'
        (self.root / 'MANIFEST.json').write_text(json.dumps(manifest))
        with self.assertRaises(quality.SetupError):
            quality.validate_source(self.root)

    def test_wrong_password_401_is_not_an_initialization_crash(self):
        with patch.object(quality, 'http_json', side_effect=HTTPError('local', 401, 'Unauthorized', {}, None)):
            self.assertFalse(quality.valid_password('fake'))

    def test_bootstrap_saves_password_before_request_and_is_resumable(self):
        def http(path, password=None, data=None):
            saved = json.loads((self.root / 'access.json').read_text())
            if path == '/api/authentication/validate':
                return {'valid': password == 'admin'}
            self.assertEqual(data['password'], saved['sonarAdminPassword'])
            return {}
        result = Mock(returncode=0, stdout='fake-initial-admin-password\n')
        with patch.object(quality, 'CFG', self.root), patch.object(quality, 'http_json', side_effect=http), patch.object(quality.subprocess, 'run', return_value=result):
            quality.bootstrap_access()
        saved = json.loads((self.root / 'access.json').read_text())
        with patch.object(quality, 'CFG', self.root), patch.object(quality, 'http_json', return_value={'valid': True}), patch.object(quality.subprocess, 'run', return_value=result):
            quality.bootstrap_access()
        self.assertEqual(json.loads((self.root / 'access.json').read_text()), saved)

    def test_existing_foreign_password_is_never_overwritten(self):
        with patch.object(quality, 'CFG', self.root), patch.object(quality, 'http_json', return_value={'valid': False}) as http:
            with self.assertRaisesRegex(quality.SetupError, 'otra clave'):
                quality.bootstrap_access()
        self.assertTrue(all(call.args[0] != '/api/users/change_password' for call in http.call_args_list))

    def test_running_foreign_port_is_not_stopped(self):
        probe = Mock()
        probe.__enter__ = Mock(return_value=probe)
        probe.__exit__ = Mock(return_value=False)
        probe.connect_ex.return_value = 0
        with patch.object(quality.socket, 'socket', return_value=probe), patch.object(quality.subprocess, 'run', return_value=Mock(returncode=0, stdout='')) as run:
            with self.assertRaisesRegex(quality.SetupError, 'ocupado'):
                quality.owned_ports()
        self.assertEqual(run.call_count, 1)

    def test_actual_compose_has_memory_caps_persistent_data_and_loopback_only(self):
        compose = yaml.safe_load((Path(__file__).parent / 'quality-ec2/compose.yml').read_text())
        self.assertTrue(compose['networks']['database']['internal'])
        self.assertNotIn('ports', compose['services']['database'])
        for service in compose['services'].values():
            self.assertEqual(service['mem_limit'], service['memswap_limit'])
            self.assertIn('pids_limit', service)
            self.assertIn('max-size', service['logging']['options'])
            for port in service.get('ports', []):
                self.assertTrue(port.startswith('127.0.0.1:'))
            for volume in service.get('volumes', []):
                self.assertNotIn('/srv/', volume)
                self.assertNotIn('docker.sock', volume)
            self.assertNotIn('privileged', service)
        self.assertIn('jenkins_home', compose['volumes'])

    def test_jenkins_wizard_is_preserved_without_local_test_identity(self):
        source = Path(__file__).parent / 'quality-ec2'
        content = (source / 'init-ec2.groovy').read_text() + (source / 'jenkins.Dockerfile').read_text()
        self.assertIn('setNumExecutors(0)', content)
        self.assertNotIn('createAccount', content)
        self.assertNotIn('runSetupWizard=false', content)
        self.assertNotIn('init-local', content)

    def test_failure_diagnostics_hide_known_password_and_jenkins_unlock_secret(self):
        secret = 'private-sonar-db-test-value'
        unlock = '1234567890abcdef1234567890abcdef'
        output = quality.redact('ERROR startup ' + secret + ' ' + unlock + ' Bearer demo-token', [secret])
        self.assertNotIn(secret, output)
        self.assertNotIn(unlock, output)
        self.assertNotIn('demo-token', output)
        self.assertIn('ERROR startup', output)

    def test_prepare_retry_preserves_environment_and_stops_before_replacing_changed_sources(self):
        source = self.root / 'source'
        source.mkdir()
        for name in quality.FILES:
            (source / name).write_text('fixture')
        manifest = {name: hashlib.sha256((source / name).read_bytes()).hexdigest() for name in quality.FILES}
        (source / 'MANIFEST.json').write_text(json.dumps(manifest))
        base, cfg = self.root / 'installed', self.root / 'private'
        base.mkdir()
        cfg.mkdir()
        with patch.object(quality, 'BASE', base), patch.object(quality, 'CFG', cfg), patch.object(quality, 'preflight'), patch.object(quality, 'owned_ports'), patch.object(quality, 'run') as run, patch.object(quality, 'wait_ready', return_value={'version': 'test'}), patch.object(quality, 'bootstrap_access'), patch('builtins.print'):
            quality.prepare(source)
            original_env = (cfg / 'quality.env').read_bytes()
            quality.prepare(source)
            self.assertEqual((cfg / 'quality.env').read_bytes(), original_env)
            (source / 'manage.py').write_text('changed source')
            manifest['manage.py'] = hashlib.sha256((source / 'manage.py').read_bytes()).hexdigest()
            (source / 'MANIFEST.json').write_text(json.dumps(manifest))
            run.reset_mock()
            with self.assertRaisesRegex(quality.SetupError, 'otra version'):
                quality.prepare(source)
            run.assert_not_called()
            self.assertEqual((cfg / 'quality.env').read_bytes(), original_env)
