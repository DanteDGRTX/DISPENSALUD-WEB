"""Build the owner-uploaded quality kit; no credentials or application data."""
import hashlib
import io
import json
from pathlib import Path
import tarfile

ROOT = Path(__file__).resolve().parents[1]
FILES = ('compose.yml', 'jenkins.Dockerfile', 'init-ec2.groovy', 'jenkins-plugins.txt', 'manage.py')


def build(root=ROOT):
    source = root / 'deploy/quality-ec2'
    output = root / 'build/ci/quality-package'
    output.mkdir(parents=True, exist_ok=True)
    files = {}
    for name in FILES:
        path = source / name
        if not path.is_file() or path.is_symlink():
            raise ValueError('Quality source must be a regular file: ' + name)
        files[name] = path.read_bytes()
    manifest = {name: hashlib.sha256(content).hexdigest() for name, content in files.items()}
    archive = output / 'dispensalud-calidad.tar.gz'
    with tarfile.open(archive, 'w:gz') as bundle:
        for name, content in {**files, 'MANIFEST.json': json.dumps(manifest, indent=2).encode()}.items():
            info = tarfile.TarInfo('deploy/quality-ec2/' + name)
            info.mode, info.size = 0o644, len(content)
            bundle.addfile(info, io.BytesIO(content))
    sha = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix(archive.suffix + '.sha256').write_text(sha + '  ' + archive.name + '\n', encoding='utf-8')
    metadata = {'file': archive.name, 'sha256': sha, 'sources': manifest}
    (output / 'quality-upload.json').write_text(json.dumps(metadata, indent=2), encoding='utf-8')
    print('Kit de calidad preparado. No se ejecutaron conexiones ni cambios AWS.')
    return metadata


if __name__ == '__main__':
    build()
