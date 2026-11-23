"""Isolated automated checks; never use this settings module for a deployment."""
from .settings import *  # noqa: F403
from pathlib import Path

TEST_RUNNER = "xmlrunner.extra.djangotestrunner.XMLTestRunner"
TEST_OUTPUT_DIR = str(Path(__file__).resolve().parents[2] / "build/ci/reports/django")
TEST_OUTPUT_VERBOSE = 1
