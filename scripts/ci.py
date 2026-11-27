"""Local/CI build, tests and packaging. No push, deployment or cloud mutations."""
import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import time

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
OUTPUT = ROOT / "build/ci"
PYTHON = Path(os.environ.get("DISPENSALUD_PYTHON") or WEB / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python"))
STEPS = []


def environment():
    env = os.environ.copy()
    studio = Path("C:/Program Files/Android/Android Studio/jbr")
    java_home = env.get("DISPENSALUD_JAVA_HOME") or env.get("JAVA_HOME")
    if not java_home and os.name == "nt" and studio.is_dir():
        java_home = str(studio)
    if java_home:
        env["JAVA_HOME"] = java_home
        env["PATH"] = str(Path(java_home) / "bin") + os.pathsep + env.get("PATH", "")
        env["DISPENSALUD_JAVA"] = str(Path(java_home) / "bin" / ("java.exe" if os.name == "nt" else "java"))
    env.update(DJANGO_DEBUG="1", DJANGO_SETTINGS_MODULE="config.ci_settings",
               DISPENSALUD_AI_ENABLED="0", DISPENSALUD_AI_LOCAL_CONFIG="0", GEMINI_API_KEY="",
               DJANGO_DATA_DIR=str(OUTPUT / "state"), DISPENSALUD_FIREBASE_EMULATORS="0",
               DISPENSALUD_SPRING_URL="", PYTHONUNBUFFERED="1", PYTHONUTF8="1",
               DISPENSALUD_PYTHON=str(PYTHON))
    return env


def maven():
    installed = os.environ.get("DISPENSALUD_MAVEN") or shutil.which("mvn")
    if installed:
        return installed
    cached = sorted((Path.home() / ".m2/wrapper/dists").glob("**/bin/mvn.cmd"), reverse=True)
    if os.name == "nt" and cached:
        return str(cached[0])
    raise RuntimeError("Install Maven 3.9+ or set DISPENSALUD_MAVEN.")


def npm():
    executable = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not executable:
        raise RuntimeError("Install Node.js 24 LTS with npm.")
    return executable


def run(label, command, cwd=ROOT, env=None):
    log = OUTPUT / "logs" / (label + ".log")
    log.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    print(f"{label}: running (log: {log.relative_to(ROOT)})", flush=True)
    with log.open("w", encoding="utf-8") as stream:
        result = subprocess.run([str(value) for value in command], cwd=cwd,
                                env=env or environment(), stdout=stream, stderr=subprocess.STDOUT)
    step = {"name": label, "exitCode": result.returncode,
            "seconds": round(time.monotonic() - started, 2), "log": log.relative_to(ROOT).as_posix()}
    STEPS.append(step)
    if result.returncode:
        print(log.read_text(encoding="utf-8", errors="replace")[-10000:], flush=True)
        raise RuntimeError(f"{label} failed ({result.returncode}).")
    print(f"{label}: PASS ({step['seconds']} s)", flush=True)


def check():
    run("repository-audit", [PYTHON, "scripts/repository_audit.py"])
    run("python-static", [PYTHON, "-m", "ruff", "check", "web", "scripts", "deploy"])
    run("javascript-static", [npm(), "run", "lint"], WEB)
    run("configuration", [PYTHON, "scripts/check_ci_config.py"])
    run("dependency-audit", [npm(), "audit", "--audit-level=high"], WEB)


def build():
    run("frontend-build", [npm(), "run", "build"], WEB)
    run("spring-build", [maven(), "-B", "-ntp", "-f", "spring/pom.xml", "-DskipTests", "package"])


def test():
    # Remove only this runner's generated reports; prevents stale/duplicate results
    # when Jenkins reuses a workspace. Resolve and bound every recursive target.
    for name in ["reports", "coverage"]:
        target = (OUTPUT / name).resolve()
        if not target.is_relative_to(OUTPUT.resolve()) or target == OUTPUT.resolve():
            raise RuntimeError("Refusing an output cleanup outside build/ci.")
        if target.exists():
            shutil.rmtree(target)
    (OUTPUT / ".coverage").unlink(missing_ok=True)
    (OUTPUT / "reports").mkdir(parents=True, exist_ok=True)
    (OUTPUT / "coverage").mkdir(parents=True, exist_ok=True)
    env = environment()
    # Source paths remain repository-relative for Linux/Windows SonarScanner imports.
    env["PYTHONPATH"] = str(WEB)
    run("django-tests", [PYTHON, "-m", "coverage", "run", "web/manage.py", "test", "portal", "inventory"], env=env)
    run("scripts-tests", [PYTHON, "-m", "coverage", "run", "--append", "-m", "xmlrunner", "discover", "-s", "scripts", "-p", "test_*.py", "-o", "build/ci/reports/scripts"], env=env)
    run("python-coverage", [PYTHON, "-m", "coverage", "xml"], env=env)
    run("deployment-tests", [PYTHON, "-m", "xmlrunner", "discover", "-s", "deploy", "-p", "test_*.py", "-o", "build/ci/reports/deploy"])
    run("javascript-tests", [npm(), "run", "test:coverage"], WEB)
    lcov = OUTPUT / "coverage/js/lcov.info"
    # c8 runs in web/, whereas SonarScanner runs at the repository root.
    lcov.write_text(lcov.read_text(encoding="utf-8").replace("SF:frontend/", "SF:web/frontend/"), encoding="utf-8")
    run("spring-tests", [maven(), "-B", "-ntp", "-f", "spring/pom.xml", "-Pquality", "clean", "verify"])


def integration():
    env = environment()
    env["NODE_V8_COVERAGE"] = str(OUTPUT / "coverage/js/tmp")
    run("integration-tests", [npm(), "run", "test:ci:integration"], WEB, env)
    run("javascript-integration-coverage", [npm(), "exec", "--", "c8", "report", "--all", "--allow-external",
        "--src", "frontend", "--src", "../scripts", "--extension", ".js", "--extension", ".jsx", "--extension", ".mjs",
        "--reporter=lcov", "--reporter=json-summary", "--reports-dir=../build/ci/coverage/js"], WEB)
    # Integration collects actual V8 coverage from Node Firestore clients into
    # c8's existing unit coverage directory. Normalize its freshly merged paths.
    lcov = OUTPUT / "coverage/js/lcov.info"
    lcov.write_text(lcov.read_text(encoding="utf-8").replace("SF:frontend/", "SF:web/frontend/").replace("SF:../scripts/", "SF:scripts/"), encoding="utf-8")


def package_files(root=ROOT):
    """Explicit runtime allowlist; private data and local environments never enter a tar."""
    for directory in ["web/config", "web/portal", "web/inventory"]:
        for path in sorted((root / directory).rglob("*")):
            if not path.is_file() or path.is_symlink():
                continue
            relative = path.relative_to(root)
            if any(part in {"__pycache__", "tests", "build", "data", ".venv", "node_modules"} for part in relative.parts):
                continue
            if path.name.startswith("test") or path.name in {"ci_settings.py", "legacy_urls.py"}:
                continue
            if path.suffix.lower() in {".py", ".html", ".js", ".css", ".png", ".jpg", ".webp", ".svg", ".woff2", ".txt"}:
                yield path
    for name in ["web/manage.py", "web/requirements.txt", ".env.example"]:
        path = root / name
        if path.is_file():
            yield path
    for module in ["portal", "supervision"]:
        path = root / f"spring/{module}/target/{module}-1.0.0-SNAPSHOT.jar"
        if not path.is_file():
            raise RuntimeError(f"Build the Spring artifact first: {path}")
        yield path


def package():
    destination = OUTPUT / "package"
    destination.mkdir(parents=True, exist_ok=True)
    archive = destination / "dispensalud-local.tar.gz"
    files = list(package_files())
    manifest = {"sourceCommit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                "worktreeDirty": bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT)),
                "deploymentExecuted": False,
                "files": {path.relative_to(ROOT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in files}}
    with tarfile.open(archive, "w:gz") as bundle:
        for path in files:
            bundle.add(path, arcname=path.relative_to(ROOT).as_posix(), recursive=False)
        data = json.dumps(manifest, indent=2).encode()
        info = tarfile.TarInfo("SOURCE_MANIFEST.json")
        info.size = len(data)
        bundle.addfile(info, io.BytesIO(data))
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix(archive.suffix + ".sha256").write_text(digest + "  " + archive.name + "\n", encoding="utf-8")
    print(f"Package: {archive.relative_to(ROOT)} ({len(files)} files). No deployment executed.", flush=True)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["check", "build", "test", "integration", "package", "all"])
    args = parser.parse_args()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    status = "passed"
    try:
        for action in ([check, build, test, integration, package] if args.stage == "all" else [globals()[args.stage]]):
            action()
        if args.stage == "all":
            from summarize_ci import summarize
            summarize()
    except (RuntimeError, OSError) as error:
        status = "failed"
        print(str(error), file=sys.stderr)
    finally:
        (OUTPUT / f"{args.stage}-result.json").write_text(json.dumps({
            "stage": args.stage, "status": status, "finishedUtc": datetime.now(timezone.utc).isoformat(),
            "steps": STEPS, "deploymentExecuted": False}, indent=2), encoding="utf-8")
    return 0 if status == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
