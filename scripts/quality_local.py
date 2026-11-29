"""Local SonarQube analysis and Jenkins DSL validation; never contacts AWS/GitHub."""
import argparse
import base64
import hashlib
from http.cookiejar import CookieJar
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import build_opener, HTTPCookieProcessor, Request

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "build/quality"
ENV_FILE = STATE / "local.env"
ACCESS = STATE / "access.json"
SCANNER = "sonarsource/sonar-scanner-cli@sha256:6e6eca4d552695a98fb7dab84f0c1bd0885ebbfe272654d1552e24bd7f452d51"
KEY = "dispensalud-pillbox-pro"


def settings():
    STATE.mkdir(parents=True, exist_ok=True)
    if not ENV_FILE.exists():
        values = {name: secrets.token_urlsafe(36) for name in ["SONAR_DB_PASSWORD", "JENKINS_LOCAL_PASSWORD", "SONAR_LOCAL_PASSWORD"]}
        ENV_FILE.write_text("".join(f"{key}={value}\n" for key, value in values.items()), encoding="utf-8")
    return dict(line.split("=", 1) for line in ENV_FILE.read_text(encoding="utf-8").splitlines() if "=" in line)


def compose(*args):
    settings()
    subprocess.run(["docker", "compose", "--env-file", str(ENV_FILE), "-f", str(ROOT / "deploy/quality/compose.yml"), *args], check=True)


def request(url, user=None, password="", data=None, opener=None, headers=None):
    values = dict(headers or {})
    if user is not None:
        values["Authorization"] = "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()
    payload = urlencode(data).encode() if data is not None else None
    if payload is not None:
        values["Content-Type"] = "application/x-www-form-urlencoded"
    with (opener or build_opener()).open(Request(url, data=payload, headers=values), timeout=20) as response:
        return response.read()


def sonar_access():
    values = settings()
    base = "http://127.0.0.1:9000"
    password = values["SONAR_LOCAL_PASSWORD"]
    try:
        request(base + "/api/authentication/validate", "admin", password)
        valid = json.loads(request(base + "/api/authentication/validate", "admin", password))["valid"]
    except HTTPError:
        valid = False
    if not valid:
        request(base + "/api/users/change_password", "admin", "admin", {"login": "admin", "previousPassword": "admin", "password": password})
    if ACCESS.exists():
        return json.loads(ACCESS.read_text(encoding="utf-8"))
    try:
        request(base + "/api/projects/create", "admin", password, {"project": KEY, "name": "DispenSalud PillBox Pro"})
    except HTTPError as error:
        if error.code != 400:
            raise
    token = json.loads(request(base + "/api/user_tokens/generate", "admin", password, {"name": "dispensalud-local-" + secrets.token_hex(5), "type": "PROJECT_ANALYSIS_TOKEN", "projectKey": KEY}))["token"]
    access = {"sonarToken": token}
    ACCESS.write_text(json.dumps(access), encoding="utf-8")
    return access


def wait():
    for _ in range(180):
        try:
            sonar = json.loads(request("http://127.0.0.1:9000/api/system/status"))
            if sonar["status"] == "UP":
                sonar_access()
                print(f"SonarQube {sonar['version']} ready at localhost:9000; local credentials stay in build/quality.")
                return
        except (HTTPError, URLError, TimeoutError):
            pass
        time.sleep(1)
    raise RuntimeError("SonarQube did not become ready. Inspect docker compose logs; do not disable Elasticsearch checks.")


def lint():
    values = settings()
    opener = build_opener(HTTPCookieProcessor(CookieJar()))
    base = "http://127.0.0.1:8080"
    for _ in range(120):
        try:
            crumb = json.loads(request(base + "/crumbIssuer/api/json", "dispensalud-local", values["JENKINS_LOCAL_PASSWORD"], opener=opener))
            break
        except (HTTPError, URLError, TimeoutError):
            time.sleep(1)
    else:
        raise RuntimeError("Jenkins did not become ready.")
    response = request(base + "/pipeline-model-converter/validate", "dispensalud-local", values["JENKINS_LOCAL_PASSWORD"],
                       data={"jenkinsfile": (ROOT / "Jenkinsfile").read_text(encoding="utf-8")}, opener=opener,
                       headers={crumb["crumbRequestField"]: crumb["crumb"]}).decode()
    (STATE / "jenkins-linter.txt").write_text(response, encoding="utf-8")
    print(response.strip())
    if "Jenkinsfile successfully validated" not in response:
        raise RuntimeError("Jenkins rejected the pipeline DSL.")


def analysis_snapshot():
    """Copy actual sources/reports only; avoid walking venv/node_modules in sensors."""
    destination = (STATE / "scan-source").resolve()
    if not destination.is_relative_to(STATE.resolve()) or destination == STATE.resolve():
        raise RuntimeError("Invalid analysis snapshot directory.")
    if destination.exists():
        shutil.rmtree(destination)
    destination.mkdir(parents=True)
    configuration = (ROOT / "sonar-project.properties").read_text(encoding="utf-8")
    properties = dict(line.split("=", 1) for line in configuration.splitlines() if "=" in line and not line.startswith("#"))
    files = [ROOT / "sonar-project.properties"]
    for directory in (properties["sonar.sources"] + "," + properties["sonar.tests"]).split(","):
        base = (ROOT / directory).resolve()
        if not base.is_relative_to(ROOT) or not base.is_dir():
            raise RuntimeError("Source directory outside the project or missing.")
        for path in base.rglob("*"):
            relative = path.relative_to(ROOT)
            if path.is_file() and not path.is_symlink() and not any(part in {"__pycache__", "node_modules", ".venv", "build", "target"} for part in relative.parts) and not relative.as_posix().startswith("web/portal/static/"):
                files.append(path)
    files.extend(ROOT / name for name in ["build/ci/coverage/python.xml", "build/ci/coverage/js/lcov.info"])
    for module in ["core", "portal", "supervision"]:
        base = ROOT / f"spring/{module}/target"
        for name in ["classes", "test-classes", "sonar-libs", "site/jacoco"]:
            files.extend(path for path in (base / name).rglob("*") if path.is_file() and not path.is_symlink() and path.suffix in {".class", ".jar", ".xml"})
    manifest = {}
    for path in sorted(set(files)):
        relative = path.relative_to(ROOT)
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
        manifest[relative.as_posix()] = hashlib.sha256(target.read_bytes()).hexdigest()
    (STATE / "scan-source-manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Analysis snapshot: {len(manifest)} actual files, recorded hashes, no local environments.", flush=True)
    return destination


def scan():
    from sonar_scan import REQUIRED
    for name in REQUIRED:
        if not (ROOT / name).is_file():
            raise RuntimeError(f"Missing real coverage report: {name}; run scripts/ci.py test.")
    env = os.environ.copy()
    env.update(SONAR_TOKEN=sonar_access()["sonarToken"], SONAR_HOST_URL="http://sonarqube:9000")
    snapshot = analysis_snapshot()
    subprocess.run(["docker", "run", "--rm", "--network", "dispensalud-quality-local_default",
                    "-e", "SONAR_TOKEN", "-e", "SONAR_HOST_URL", "-v", f"{snapshot}:/usr/src", "-w", "/usr/src", SCANNER,
                    "-Dsonar.working.directory=/usr/src/.scannerwork",
                    "-Dsonar.scm.disabled=true", "-Dsonar.qualitygate.wait=true"], env=env, check=True)


def report():
    values = settings()
    base = "http://127.0.0.1:9000"
    def get(path):
        return json.loads(request(base + path, "admin", values["SONAR_LOCAL_PASSWORD"]))
    result = {"server": get("/api/system/status"),
              "qualityGate": get("/api/qualitygates/project_status?projectKey=" + KEY),
              "measures": get("/api/measures/component?component=" + KEY + "&metricKeys=bugs,vulnerabilities,code_smells,coverage,duplicated_lines_density,security_hotspots"),
              "issues": get("/api/issues/search?componentKeys=" + KEY + "&resolved=false&ps=100"),
              "scope": "local working copy; no remote webhook, AWS execution or Android analysis"}
    (STATE / "sonar-report.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({"version": result["server"]["version"], "qualityGate": result["qualityGate"]["projectStatus"]["status"], "metrics": result["measures"]["component"].get("measures", [])}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["start", "wait", "lint", "scan", "report", "stop"])
    action = parser.parse_args().action
    if action == "start":
        compose("up", "-d", "--build")
    elif action == "stop":
        compose("stop")
    else:
        globals()[action]()


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, subprocess.CalledProcessError) as error:
        print(type(error).__name__ + ": operation failed; inspect local logs (credentials are not printed).", file=sys.stderr)
        sys.exit(1)
