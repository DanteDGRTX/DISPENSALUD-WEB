"""Regression: CI packaging includes new courses without bundling local data."""
from pathlib import Path
import tempfile
import unittest
from ci import package_files


class PackagePolicyTests(unittest.TestCase):
    def test_includes_inventory_migrations_static_and_spring_without_private_data(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            wanted = ["web/inventory/models.py", "web/inventory/migrations/0001_initial.py",
                      "web/portal/private_photos/views.py", "web/portal/static/portal/firebase/app.js",
                      "web/portal/prescription_ai/views.py", "web/portal/devices/views.py",
                      "spring/portal/target/portal-1.0.0-SNAPSHOT.jar",
                      "spring/supervision/target/supervision-1.0.0-SNAPSHOT.jar"]
            unwanted = ["web/portal/tests.py", "web/portal/test_private_photos.py",
                        "web/portal/data/secret.py", "web/portal/__pycache__/module.pyc",
                        "web/inventory/.env", "web/inventory/private.key", "web/data/sessions.sqlite3",
                        "data/ai.local.json", "docs/IA_RECETAS_BACKEND.md", "DEPLOY.md", "README.md"]
            for name in wanted + unwanted:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("fixture", encoding="utf-8")
            actual = {path.relative_to(root).as_posix() for path in package_files(root)}
            self.assertEqual(actual, set(wanted))

    def test_refuses_package_without_spring_artifacts(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(RuntimeError):
                list(package_files(Path(folder)))
