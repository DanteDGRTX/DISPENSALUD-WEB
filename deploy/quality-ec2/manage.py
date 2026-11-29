"""Owner-executed EC2 quality setup. Does not change the application or Nginx."""
import argparse
import base64
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE = Path('/opt/dispensalud-quality')
CFG = Path('/etc/dispensalud-quality')
FILES = ('compose.yml', 'jenkins.Dockerfile', 'init-ec2.groovy', 'jenkins-plugins.txt', 'manage.py')
PROJECT = 'dispensalud-quality-ec2'


class SetupError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise SetupError(message)


def private_write(path, value):
    require(not path.is_symlink(), 'No se escribe mediante enlaces.')
    temporary = path.with_name(path.name + '.' + secrets.token_hex(4))
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as stream:
        stream.write(value)
    os.replace(temporary, path)


def validate_source(source):
    source = source.resolve(strict=True)
    manifest = json.loads((source / 'MANIFEST.json').read_text())
    require(set(manifest) == set(FILES), 'Manifiesto de calidad incompleto.')
    for name in FILES:
        path = source / name
        require(path.is_file() and not path.is_symlink(), 'Archivo de calidad no regular.')
        require(hashlib.sha256(path.read_bytes()).hexdigest() == manifest[name], 'Hash de calidad incorrecto.')
    return manifest


def compose_args(*args):
    return ['docker', 'compose', '-p', PROJECT, '--env-file', str(CFG / 'quality.env'),
            '-f', str(BASE / 'compose.yml'), *args]


def run(label, args):
    print(label, flush=True)
    with (CFG / 'install.log').open('ab') as log:
        result = subprocess.run(args, cwd=BASE, stdout=log, stderr=subprocess.STDOUT)
    require(result.returncode == 0, label + ' fallo; conservar el log privado de calidad.')


def http_json(path, password=None, data=None):
    headers = {}
    if password is not None:
        headers['Authorization'] = 'Basic ' + base64.b64encode(('admin:' + password).encode()).decode()
    payload = None if data is None else urlencode(data).encode()
    if payload is not None:
        headers['Content-Type'] = 'application/x-www-form-urlencoded'
    request = Request('http://127.0.0.1:9000' + path, data=payload, headers=headers)
    with urlopen(request, timeout=10) as response:
        raw = response.read(16384)
    return json.loads(raw) if raw else {}


def preflight():
    require(sys.platform == 'linux' and os.geteuid() == 0, 'Ejecutar con sudo en Ubuntu.')
    require(shutil.which('docker') is not None, 'Instalar Docker primero.')
    require(not BASE.is_symlink() and not CFG.is_symlink(), 'Directorios mediante enlaces no revisados.')
    BASE.mkdir(mode=0o755, parents=True, exist_ok=True)
    CFG.mkdir(mode=0o700, exist_ok=True)
    CFG.chmod(0o700)
    for name, minimum in [('vm.max_map_count', 524288), ('fs.file-max', 131072)]:
        actual = int(subprocess.check_output(['sysctl', '-n', name], text=True))
        require(actual >= minimum, 'Revisar parametro Linux ' + name)
    available = int(next(line.split()[1] for line in Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:')))
    # On an initialized installation, existing quality processes already use RAM.
    initialized = (CFG / 'state.json').is_file()
    require(initialized or available >= 5 * 1024**2, 'Se necesitan 5 GiB disponibles para la instalacion inicial.')
    require(shutil.disk_usage(BASE).free >= 12 * 1024**3, 'Se necesitan al menos 12 GiB libres.')


def owned_ports():
    result = subprocess.run(compose_args('ps', '--status', 'running', '--services'), capture_output=True, text=True)
    require(result.returncode == 0, 'No se pudo consultar el proyecto de calidad.')
    running = set(result.stdout.split())
    for name, port in [('jenkins', 8080), ('sonarqube', 9000)]:
        with socket.socket() as probe:
            occupied = probe.connect_ex(('127.0.0.1', port)) == 0
        require(not occupied or name in running, f'Puerto {port} ocupado por otro servicio; no se detiene.')


def wait_ready():
    print('Esperar salud de Jenkins y SonarQube (puede tardar varios minutos)', flush=True)
    for _ in range(120):
        try:
            sonar = http_json('/api/system/status')
            with urlopen('http://127.0.0.1:8080/login', timeout=5) as response:
                jenkins_ready = response.status == 200
            if sonar.get('status') == 'UP' and jenkins_ready:
                return sonar
        except (HTTPError, URLError, OSError, ValueError):
            pass
        time.sleep(3)
    raise SetupError('Una herramienta no alcanzo salud; no cambiar Nginx ni puertos publicos.')


def bootstrap_access():
    """Keep generated credentials out of logs, process arguments and chat output."""
    access_path = CFG / 'access.json'
    if access_path.exists():
        access = json.loads(access_path.read_text())
    else:
        access = {'sonarUser': 'admin', 'sonarAdminPassword': 'Ds9-' + secrets.token_urlsafe(36) + '!'}
        private_write(access_path, json.dumps(access))
    password = access['sonarAdminPassword']
    valid = valid_password(password)
    if not valid:
        # A crash after changing the password is recoverable because it was saved first.
        require(valid_password('admin'), 'Sonar usa otra clave; no se sobrescribe.')
        http_json('/api/users/change_password', 'admin', {'login': 'admin', 'previousPassword': 'admin', 'password': password})
    result = subprocess.run(compose_args('exec', '-T', 'jenkins', 'cat', '/var/jenkins_home/secrets/initialAdminPassword'), capture_output=True, text=True)
    if result.returncode == 0:
        access['jenkinsInitialPassword'] = result.stdout.strip()
    private_write(access_path, json.dumps(access, indent=2))


def valid_password(password):
    try:
        return bool(http_json('/api/authentication/validate', password).get('valid'))
    except HTTPError as error:
        if error.code == 401:
            return False
        raise


def prepare(source):
    preflight()
    manifest = validate_source(source)
    state_path = CFG / 'state.json'
    if state_path.exists():
        state = json.loads(state_path.read_text())
        require(state['sources'] == manifest, 'Existe otra version de calidad; revisar antes de sustituirla.')
    else:
        require(not any(BASE.iterdir()), 'La carpeta de destino ya tiene archivos no registrados.')
        for name in FILES:
            shutil.copyfile(source / name, BASE / name)
            (BASE / name).chmod(0o644)
        private_write(CFG / 'quality.env', 'SONAR_DB_PASSWORD=' + secrets.token_urlsafe(48) + '\n')
        private_write(state_path, json.dumps({'phase': 'preparing', 'sources': manifest}))
    require(all(hashlib.sha256((BASE / name).read_bytes()).hexdigest() == value for name, value in manifest.items()), 'Los archivos instalados cambiaron.')
    owned_ports()
    run('Validar Compose de calidad', compose_args('config', '--quiet'))
    run('Descargar imagenes SonarQube y PostgreSQL', compose_args('pull', 'database', 'sonarqube'))
    run('Construir Jenkins con plugins fijados', compose_args('build', 'jenkins'))
    run('Arrancar exclusivamente las herramientas de calidad', compose_args('up', '-d'))
    sonar = wait_ready()
    bootstrap_access()
    private_write(state_path, json.dumps({'phase': 'ready', 'sources': manifest, 'sonarVersion': sonar.get('version')}))
    print('CALIDAD LISTA: interfaces privadas 8080/9000; falta configurar administrador Jenkins, agente, SCM, tokens y webhook.')


def status():
    state = json.loads((CFG / 'state.json').read_text())
    print(json.dumps({k: v for k, v in state.items() if k in {'phase', 'sonarVersion'}}, indent=2))
    result = subprocess.run(compose_args('ps', '--format', 'json'), capture_output=True, text=True, check=True)
    for line in result.stdout.splitlines():
        rows = json.loads(line)
        for row in rows if isinstance(rows, list) else [rows]:
            print(json.dumps({k: row.get(k) for k in ['Service', 'State', 'Health']}))
    ids = subprocess.check_output(compose_args('ps', '-q'), text=True).split()
    if ids:
        subprocess.run(['docker', 'stats', '--no-stream', '--format', '{{.Name}} | {{.MemUsage}} | {{.CPUPerc}}', *ids], check=True)


def redact(text, values):
    for value in sorted(set(values), key=len, reverse=True):
        if len(value) >= 4:
            text = text.replace(value, '[OCULTO]')
    # Jenkins prints its initial unlock secret before bootstrap can read it.
    text = re.sub(r'\b[a-fA-F0-9]{32}\b', '[CLAVE INICIAL OCULTA]', text)
    text = re.sub(r'(?i)Bearer\s+[^\s"\x27]+', 'Bearer [OCULTO]', text)
    return text


def diagnostics():
    values = []
    env = CFG / 'quality.env'
    if env.is_file():
        values.extend(line.partition('=')[2] for line in env.read_text().splitlines() if '=' in line)
    access = CFG / 'access.json'
    if access.is_file():
        values.extend(value for value in json.loads(access.read_text()).values() if isinstance(value, str))
    install_log = CFG / 'install.log'
    if install_log.is_file():
        print(redact('\n'.join(install_log.read_text(errors='replace').splitlines()[-35:]), values))
    if (BASE / 'compose.yml').is_file() and env.is_file():
        result = subprocess.run(compose_args('logs', '--no-color', '--tail', '35'), capture_output=True, text=True)
        print(redact(result.stdout, values))


@contextmanager
def lock():
    import fcntl
    with (CFG / 'manage.lock').open('a') as stream:
        os.chmod(CFG / 'manage.lock', 0o600)
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['preparar', 'estado', 'accesos', 'diagnostico'])
    parser.add_argument('--source', type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    try:
        require(sys.platform == 'linux' and os.geteuid() == 0, 'Usar sudo en Ubuntu.')
        require(not CFG.is_symlink(), 'Directorio privado mediante enlace.')
        CFG.mkdir(mode=0o700, exist_ok=True)
        CFG.chmod(0o700)
        os.umask(0o077)
        with lock():
            if args.action == 'preparar':
                prepare(args.source.resolve(strict=True))
            elif args.action == 'estado':
                status()
            elif args.action == 'diagnostico':
                diagnostics()
            else:
                require((CFG / 'access.json').is_file(), 'Preparar herramientas antes de leer accesos.')
                print((CFG / 'access.json').read_text())
        return 0
    except (SetupError, OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print('DETENIDO: ' + (str(error) if isinstance(error, SetupError) else type(error).__name__), file=sys.stderr)
        if args.action == 'preparar':
            try:
                diagnostics()
            except (OSError, ValueError, subprocess.SubprocessError):
                print('Conservar el log privado de calidad para revisar el fallo.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
