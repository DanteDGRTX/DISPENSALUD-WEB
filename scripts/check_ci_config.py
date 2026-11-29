"""Validate YAML/XML structure locally; Jenkins validates its own DSL separately."""
import json
from pathlib import Path
import xml.etree.ElementTree as ET
import yaml

ROOT = Path(__file__).resolve().parents[1]


def main():
    workflow = yaml.load((ROOT / ".github/workflows/spring-course.yml").read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    if not {"push", "pull_request", "workflow_dispatch"} <= workflow["on"].keys():
        raise ValueError("CI must support push, PR and manual runs.")
    commands = "\n".join(step.get("run", "") for step in workflow["jobs"]["verify"]["steps"])
    for stage in ["check", "build", "test", "integration", "package"]:
        if f"scripts/ci.py {stage}" not in commands:
            raise ValueError(f"Missing CI stage: {stage}")
    for name in ["spring/pom.xml", "spring/core/pom.xml", "spring/portal/pom.xml", "spring/supervision/pom.xml"]:
        ET.parse(ROOT / name)
    properties = (ROOT / "sonar-project.properties").read_text(encoding="utf-8")
    for key in ["sonar.python.coverage.reportPaths", "sonar.javascript.lcov.reportPaths", "sonar.coverage.jacoco.xmlReportPaths", "sonar.java.binaries"]:
        if key + "=" not in properties:
            raise ValueError(f"Missing analysis property: {key}")
    compose_path = ROOT / "deploy/quality/compose.yml"
    if compose_path.exists():
        compose = yaml.safe_load(compose_path.read_text(encoding="utf-8"))
        for service in compose["services"].values():
            for port in service.get("ports", []):
                if not str(port).startswith("127.0.0.1:"):
                    raise ValueError("Local quality services must bind only to loopback.")
    agent = ROOT / "deploy/ci-agent"
    if (agent / "Dockerfile").exists():
        dockerfile = (agent / "Dockerfile").read_text(encoding="utf-8")
        for dependency_file in ["requirements.txt", "requirements-ci.txt"]:
            if (agent / dependency_file).read_bytes() != (ROOT / "web" / dependency_file).read_bytes():
                raise ValueError("Agent Python requirements differ from application CI requirements.")
        lock = json.loads((agent / "toolchain-lock.json").read_text(encoding="utf-8"))
        for value in lock.values():
            image = value["image"].removeprefix("library/")
            if "@sha256:" not in image or image not in dockerfile:
                raise ValueError("Agent image does not match its pinned toolchain manifest.")
        packages = json.loads((ROOT / "web/package.json").read_text(encoding="utf-8"))["devDependencies"]
        for package, key in [("firebase-tools", "firebase-tools"), ("playwright", "@playwright/test")]:
            if package + "@" + packages[key] not in dockerfile:
                raise ValueError("Agent browser/emulator version differs from application CI.")
    print("Workflow YAML, Maven XML and analysis paths validated. Jenkins DSL requires its linter.")


if __name__ == "__main__":
    main()
