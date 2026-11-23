"""CI safety: private input, destructive target bounds and production isolation."""
import hashlib
import importlib.util
import json
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch, MagicMock, Mock
import yaml

SPEC = importlib.util.spec_from_file_location('ci_agent_manage', Path(__file__).parent / 'ci-agent/manage.py')
agent = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(agent)


class CIAgentTests(unittest.TestCase):
    def test_secret_requires_only_bounded_hex_and_never_echoes_bad_input(self):
        self.assertEqual(agent.checked_secret(b'a' * 64 + b'\r\n'), 'a' * 64)
        for raw in [b'', b'a' * 63, b'g' * 64, b'x' * 257, b'java -secret fake-value']:
            with self.subTest(raw_length=len(raw)), self.assertRaises(agent.SetupError) as result:
                agent.checked_secret(raw)
            self.assertNotIn(raw.decode(), str(result.exception)) if raw else None

    def test_archive_manifest_and_source_integrity(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            manifest = {}
            for name in agent.FILES:
                (source / name).write_text('fixture')
                manifest[name] = hashlib.sha256(b'fixture').hexdigest()
            (source / 'MANIFEST.json').write_text(json.dumps(manifest))
            self.assertEqual(agent.validate_source(source), manifest)
            (source / 'Dockerfile').write_text('unexpected edit')
            with self.assertRaises(agent.SetupError):
                agent.validate_source(source)

    def test_cgroup_budget_preserves_host_headroom(self):
        text = agent.slice_text()
        self.assertIn('MemoryMax=5632M', text)
        self.assertIn('MemoryHigh=5120M', text)
        self.assertIn('CPUQuota=150%', text)
        self.assertIn('MemorySwapMax=0', text)

    def test_existing_foreign_systemd_unit_is_not_replaced(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'existing.slice'
            path.write_text('another course service')
            with self.assertRaises(agent.SetupError):
                agent.owned_unit(path, agent.slice_text())
            self.assertEqual(path.read_text(), 'another course service')

    def test_unregistered_symlink_block_device_and_used_corrupt_disk_are_not_formatted(self):
        cases = [({}, False, stat.S_IFREG, '/var/lib/dispensalud-ci'),
                 ({'diskCreationStarted': True}, True, stat.S_IFREG, '/var/lib/dispensalud-ci'),
                 ({'diskCreationStarted': True}, False, stat.S_IFBLK, '/var/lib/dispensalud-ci'),
                 ({'diskCreationStarted': True, 'workspaceMounted': True}, False, stat.S_IFREG, '/var/lib/dispensalud-ci'),
                 ({'diskCreationStarted': True}, False, stat.S_IFREG, '/another-project')]
        for values, symlink, kind, target in cases:
            disk = MagicMock()
            disk.exists.return_value = True
            disk.is_symlink.return_value = symlink
            disk.resolve.return_value = Path(target) / 'workspace.img'
            disk.stat.return_value = SimpleNamespace(st_uid=0, st_mode=kind | 0o600, st_size=10 * 1024**3)
            directory, mount = MagicMock(), MagicMock()
            directory.is_symlink.return_value = False
            directory.resolve.return_value = Path(target)
            mount.is_symlink.return_value = False
            mount.parent.is_symlink.return_value = False
            with self.subTest(values=values, symlink=symlink, kind=kind, target=target), patch.object(agent, 'DISK', disk), patch.object(agent, 'DISK_DIR', directory), patch.object(agent, 'MOUNT', mount), patch.object(agent, 'state', return_value=values), patch.object(agent.subprocess, 'run', return_value=Mock(stdout='')), patch.object(agent, 'command') as run:
                with self.assertRaises(agent.SetupError):
                    agent.workspace()
                run.assert_not_called()

    def test_compose_uses_only_own_project_and_explicit_environment_files(self):
        args = agent.compose('ps')
        self.assertEqual(args[args.index('-p') + 1], 'dispensalud-quality-ec2')
        self.assertIn('connected-agent', args)
        self.assertNotIn('/etc/dispensalud-web/web.env', args)

    def test_runtime_has_internal_network_readonly_root_and_limited_bind_mounts(self):
        root = Path(__file__).parent / 'ci-agent'
        config = yaml.safe_load((root / 'agent.compose.yml').read_text())
        service = config['services']['ci-agent']
        self.assertEqual(service['networks'], ['ci_private'])
        self.assertTrue(config['networks']['ci_private']['internal'])
        self.assertEqual(config['networks']['ci_private']['driver_opts']['com.docker.network.bridge.gateway_mode_ipv4'], 'isolated')
        self.assertTrue(service['read_only'])
        self.assertIn('ALL', service['cap_drop'])
        self.assertNotIn('ports', service)
        self.assertEqual(service['mem_limit'], service['memswap_limit'])
        self.assertEqual({v['target'] for v in service['volumes']}, {'/home/jenkins/agent', '/run/jenkins-agent.secret', '/home/jenkins/.jenkins'})
        self.assertTrue(service['volumes'][1]['read_only'])
        self.assertNotIn('JENKINS_SECRET', service['environment'])
        legacy = next(value for value in service['volumes'] if value['target'] == '/home/jenkins/.jenkins')
        self.assertTrue(legacy['read_only'])
        entry = (root / 'entrypoint.sh').read_text()
        self.assertIn('-secret @/run/jenkins-agent.secret', entry)
        self.assertIn('-webSocket', entry)

    def test_proxy_acl_denies_metadata_private_addresses_and_production(self):
        text = (Path(__file__).parent / 'ci-agent/squid.conf').read_text()
        for value in ['169.254.0.0/16', '127.0.0.0/8', '10.0.0.0/8', '172.16.0.0/12', '3.139.210.116/32', '.dispensalud.site']:
            self.assertIn(value, text)
        self.assertLess(text.index('http_access deny private_dst'), text.index('http_access allow ci_clients'))
        self.assertIn('access_log none', text)

    def test_application_health_checks_all_three_existing_services_and_closes_connections(self):
        connections = []
        def make(host, port, timeout):
            connection = Mock()
            connection.getresponse.return_value = Mock(status=200, read=Mock(return_value=b'{"status":"ok"}'))
            connections.append((port, connection))
            return connection
        with patch.object(agent.http.client, 'HTTPConnection', side_effect=make):
            agent.check_application_health()
        self.assertEqual([port for port, _ in connections], [8002, 8091, 8092])
        for _, connection in connections:
            connection.close.assert_called_once()

    def test_failed_application_health_blocks_setup(self):
        connection = Mock()
        connection.getresponse.return_value = Mock(status=503)
        with patch.object(agent.http.client, 'HTTPConnection', return_value=connection):
            with self.assertRaises(agent.SetupError):
                agent.check_application_health()
        connection.close.assert_called_once()
