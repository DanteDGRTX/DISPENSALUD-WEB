"""Package reviewed CI sources only. Never uploads or reads the node secret."""
import hashlib
import io
import json
from pathlib import Path
import tarfile

ROOT = Path(__file__).resolve().parents[1]
FILES = ('Dockerfile', '.dockerignore', 'Dockerfile.proxy', 'requirements.txt', 'requirements-ci.txt',
         'toolchain-lock.json', 'runtime-lock.json', 'node-template.json', 'maven-settings.xml',
         'squid.conf', 'gateway.conf', 'agent.compose.yml', 'entrypoint.sh', 'manage.py', 'check_runtime.py')


def build(root=ROOT):
    source = root / 'deploy/ci-agent'
    output = root / 'build/ci/agent-package'
    output.mkdir(parents=True, exist_ok=True)
    payload = {}
    for name in FILES:
        path = source / name
        if not path.is_file() or path.is_symlink():
            raise ValueError('CI source must be a regular file: ' + name)
        payload[name] = path.read_bytes()
    manifest = {name: hashlib.sha256(raw).hexdigest() for name, raw in payload.items()}
    archive = output / 'dispensalud-ci-agent.tar.gz'
    with tarfile.open(archive, 'w:gz') as bundle:
        for name, raw in {**payload, 'MANIFEST.json': json.dumps(manifest, indent=2).encode()}.items():
            item = tarfile.TarInfo('deploy/ci-agent/' + name)
            item.size, item.mode = len(raw), 0o644
            bundle.addfile(item, io.BytesIO(raw))
    sha = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix(archive.suffix + '.sha256').write_text(sha + '  ' + archive.name + '\n', encoding='utf-8')
    result = {'file': archive.name, 'sha256': sha, 'sources': manifest}
    (output / 'agent-upload.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print('Kit publico del agente preparado. Secreto y datos no incluidos; sin conexiones AWS.')
    return result


if __name__ == '__main__':
    build()
