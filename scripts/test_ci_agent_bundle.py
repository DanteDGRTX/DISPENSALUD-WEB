"""The CI node secret and production configuration never enter the public kit."""
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from build_ci_agent_bundle import FILES, build


class CIAgentBundleTests(unittest.TestCase):
    def test_public_files_only_and_no_private_secret(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'deploy/ci-agent'
            source.mkdir(parents=True)
            for name in FILES:
                (source / name).write_text('public source')
            (source / 'agent.secret').write_text('fake-private-should-never-enter-the-kit')
            result = build(root)
            with tarfile.open(root / 'build/ci/agent-package' / result['file']) as bundle:
                self.assertEqual(set(bundle.getnames()), {'deploy/ci-agent/' + n for n in (*FILES, 'MANIFEST.json')})
                self.assertEqual(json.load(bundle.extractfile('deploy/ci-agent/MANIFEST.json')), result['sources'])
                for member in bundle.getmembers():
                    self.assertNotIn(b'fake-private-should-never-enter-the-kit', bundle.extractfile(member).read())
