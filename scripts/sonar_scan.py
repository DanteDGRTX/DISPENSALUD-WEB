"""Run a real SonarScanner and wait for the gate; tokens stay in the environment."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = ["build/ci/coverage/python.xml", "build/ci/coverage/js/lcov.info"]
REQUIRED += [f"spring/{module}/target/site/jacoco/jacoco.xml" for module in ["core", "portal", "supervision"]]


def main():
    if not os.environ.get("SONAR_TOKEN") or not os.environ.get("SONAR_HOST_URL"):
        raise RuntimeError("Set SONAR_TOKEN and SONAR_HOST_URL in your local process or Jenkins credentials.")
    for name in REQUIRED:
        if not (ROOT / name).is_file():
            raise RuntimeError(f"Run scripts/ci.py test first. Missing real report: {name}")
    scanner = os.environ.get("SONAR_SCANNER") or shutil.which("sonar-scanner")
    if not scanner:
        raise RuntimeError("Install SonarScanner CLI or set SONAR_SCANNER. See docs/GUIA_LAB14_SONARQUBE_EC2.md.")
    return subprocess.run([scanner, "-Dsonar.qualitygate.wait=true"], cwd=ROOT).returncode


if __name__ == "__main__":
    try:
        sys.exit(main())
    except RuntimeError as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
