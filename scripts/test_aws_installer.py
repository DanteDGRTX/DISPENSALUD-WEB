"""Artifact policy: uploading installer files must not include private configuration."""
import hashlib
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from build_aws_installer import build, FILES


class InstallerBundleTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.output = self.root / "build/ci/package"
        self.output.mkdir(parents=True)
        runtime = self.output / "dispensalud-local.tar.gz"
        runtime.write_bytes(b"runtime fixture")
        runtime.with_suffix(runtime.suffix + ".sha256").write_text(hashlib.sha256(runtime.read_bytes()).hexdigest() + "  " + runtime.name)
        source = self.root / "deploy/integrated"
        source.mkdir(parents=True)
        for name in FILES:
            (source / name).write_text("public fixture")
        (source / "private.json").write_text('{"apiKey":"fake-private-test-value"}')

    def test_only_allowlisted_installer_sources_are_distributed(self):
        metadata = build(self.root)
        with tarfile.open(self.output / metadata["installer"]["file"]) as bundle:
            self.assertEqual(set(bundle.getnames()), {"deploy/integrated/" + n for n in FILES})
            for member in bundle.getmembers():
                content = bundle.extractfile(member).read()
                self.assertNotIn(b"fake-private-test-value", content)
                self.assertEqual(hashlib.sha256(content).hexdigest(), metadata["installerFiles"][member.name])
        self.assertEqual(json.loads((self.output / "aws-upload.json").read_text()), metadata)
        self.assertEqual(metadata["deploymentState"], "sha256")

    def test_wrong_runtime_checksum_prevents_creation_of_installer(self):
        (self.output / "dispensalud-local.tar.gz.sha256").write_text("0" * 64)
        with self.assertRaises(RuntimeError):
            build(self.root)
        self.assertFalse((self.output / "dispensalud-instalador.tar.gz").exists())
