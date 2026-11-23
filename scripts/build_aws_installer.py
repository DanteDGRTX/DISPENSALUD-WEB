"""Package only the reviewed installer files. Never connects to AWS."""
import hashlib
import io
import json
from pathlib import Path
import tarfile

ROOT = Path(__file__).resolve().parents[1]
FILES = ("install.py", "verify.py", "gunicorn.conf.py")


def build(root=ROOT):
    destination = root / "build/ci/package"
    runtime = destination / "dispensalud-local.tar.gz"
    if not runtime.is_file():
        raise RuntimeError("Run scripts/ci.py package first.")
    runtime_sha = hashlib.sha256(runtime.read_bytes()).hexdigest()
    if runtime_sha != runtime.with_suffix(runtime.suffix + ".sha256").read_text().split()[0]:
        raise RuntimeError("Runtime checksum does not match.")
    kit = destination / "dispensalud-instalador.tar.gz"
    hashes = {}
    with tarfile.open(kit, "w:gz") as bundle:
        for name in FILES:
            relative = "deploy/integrated/" + name
            path = root / relative
            if path.is_symlink():
                raise RuntimeError("Installer sources must be regular files.")
            data = path.read_bytes()
            hashes[relative] = hashlib.sha256(data).hexdigest()
            info = tarfile.TarInfo(relative)
            info.mode, info.size = 0o644, len(data)
            bundle.addfile(info, io.BytesIO(data))
    kit_sha = hashlib.sha256(kit.read_bytes()).hexdigest()
    kit.with_suffix(kit.suffix + ".sha256").write_text(kit_sha + "  " + kit.name + "\n", encoding="utf-8")
    metadata = {"runtime": {"file": runtime.name, "sha256": runtime_sha},
                "installer": {"file": kit.name, "sha256": kit_sha}, "installerFiles": hashes,
                "deploymentState": "sha256",
                "scope": "manual upload; building this kit never connects to AWS"}
    (destination / "aws-upload.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print("Prepared installer + checksums. Runtime source snapshot is preserved. No AWS actions.")
    return metadata


if __name__ == "__main__":
    build()
