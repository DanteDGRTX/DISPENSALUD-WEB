"""The quality kit must never pick up local credentials or runtime data."""
import hashlib
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from build_quality_bundle import FILES, build


class QualityBundleTests(unittest.TestCase):
    def test_allowlist_excludes_credentials_and_includes_verified_manifest(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'deploy/quality-ec2'
            source.mkdir(parents=True)
            for name in FILES:
                (source / name).write_text('public fixture')
            (source / 'quality.env').write_text('PRIVATE_KEY=fake-private-test-value')
            result = build(root)
            archive = root / 'build/ci/quality-package' / result['file']
            self.assertEqual(hashlib.sha256(archive.read_bytes()).hexdigest(), result['sha256'])
            with tarfile.open(archive) as bundle:
                self.assertEqual(set(bundle.getnames()), {'deploy/quality-ec2/' + n for n in (*FILES, 'MANIFEST.json')})
                manifest = json.load(bundle.extractfile('deploy/quality-ec2/MANIFEST.json'))
                for name, sha in manifest.items():
                    raw = bundle.extractfile('deploy/quality-ec2/' + name).read()
                    self.assertEqual(hashlib.sha256(raw).hexdigest(), sha)
                    self.assertNotIn(b'fake-private-test-value', raw)
