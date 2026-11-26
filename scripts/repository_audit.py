"""Inspect versionable files without printing credential values or changing Git."""
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SECRET_PATTERNS = {
    "private-key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "github-token": re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{50,})\b"),
    "aws-access-key": re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    "sonar-token": re.compile(r"\bsq[apu]_[a-f0-9]{40}\b"),
}
TEXT_SUFFIXES = {".py", ".java", ".js", ".jsx", ".mjs", ".json", ".xml", ".properties", ".yml", ".yaml", ".md", ".toml", ".ino", ".h", ".ps1", ".txt"}


def audit():
    names = subprocess.check_output(["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"], cwd=ROOT).decode().split("\0")
    findings = []
    for name in sorted(set(filter(None, names))):
        path = Path(name)
        forbidden = any(part in {"node_modules", ".venv", "__pycache__", ".aws", "credentials"} for part in path.parts)
        forbidden |= path.name.startswith(".env") and path.name != ".env.example"
        forbidden |= path.suffix.lower() in {".pem", ".ppk", ".key", ".secret", ".p12", ".pfx", ".jks", ".keystore", ".apk", ".aab", ".sqlite3", ".db"}
        forbidden |= path.name in {"local.properties", "google-services.json"} or "firebase-adminsdk" in path.name
        if forbidden:
            findings.append({"file": name, "kind": "private-or-generated-file"})
        local = ROOT / path
        if not local.is_file() or local.is_symlink() or path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        for number, line in enumerate(local.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            for kind, pattern in SECRET_PATTERNS.items():
                if pattern.search(line):
                    findings.append({"file": name, "line": number, "kind": kind})
    result = {"filesChecked": len(set(filter(None, names))), "findings": findings,
              "scope": "working versionable files; pattern scan, not a complete history/security audit",
              "firebaseClientConfig": "public identifiers; not administrative credentials"}
    output = ROOT / "build/ci"
    output.mkdir(parents=True, exist_ok=True)
    (output / "repository-audit.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return bool(findings)


if __name__ == "__main__":
    sys.exit(audit())
