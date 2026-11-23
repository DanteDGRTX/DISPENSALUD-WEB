"""Owner-executed CI agent setup. Production paths are checked, never modified."""
import argparse
from contextlib import closing, contextmanager
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import subprocess
import sys
import time

BASE = Path('/opt/dispensalud-ci')
CFG = Path('/etc/dispensalud-ci')
QUALITY = Path('/opt/dispensalud-quality')
QUALITY_CFG = Path('/etc/dispensalud-quality')
DISK_DIR = Path('/var/lib/dispensalud-ci')
DISK = DISK_DIR / 'workspace.img'
MOUNT = Path('/srv/dispensalud-ci/workspace')
SYSTEMD = Path('/etc/systemd/system')
SLICE = 'dispensaludquality.slice'
MARKER = '# Managed-by: dispensalud-ci-v1'
PROJECT = 'dispensalud-quality-ec2'
FILES = ('Dockerfile', '.dockerignore', 'Dockerfile.proxy', 'requirements.txt', 'requirements-ci.txt',
         'toolchain-lock.json', 'runtime-lock.json', 'node-template.json', 'maven-settings.xml',
         'squid.conf', 'gateway.conf', 'agent.compose.yml', 'entrypoint.sh', 'manage.py', 'check_runtime.py')


class SetupError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise SetupError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def private_write(path, text, mode=0o600):
    require(not path.is_symlink(), 'Se rechaza escritura mediante enlace.')
    temporary = path.with_name(path.name + '.' + secrets.token_hex(4))
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as stream:
        stream.write(text)
    temporary.chmod(mode)
    os.replace(temporary, path)


def validate_source(source):
    manifest = json.loads((source / 'MANIFEST.json').read_text())
    require(set(manifest) == set(FILES), 'Manifiesto del agente incompleto.')
    for name, sha in manifest.items():
        path = source / name
        require(path.is_file() and not path.is_symlink() and digest(path) == sha, 'Fuente del agente modificada: ' + name)
    return manifest


def state():
    path = CFG / 'state.json'
    return json.loads(path.read_text()) if path.is_file() else {}


def save(values):
    private_write(CFG / 'state.json', json.dumps(values, indent=2))


def command(label, args):
    print(label, flush=True)
    with (CFG / 'install.log').open('ab') as stream:
        result = subprocess.run(list(map(str, args)), cwd=BASE, stdin=subprocess.DEVNULL,
                                stdout=stream, stderr=subprocess.STDOUT)
    require(result.returncode == 0, label + ' fallo. Conservar el diagnostico filtrado.')


def compose(*args):
    return ['docker', 'compose', '-p', PROJECT, '--profile', 'connected-agent', '--env-file', str(QUALITY_CFG / 'quality.env'),
            '--env-file', str(CFG / 'runtime.env'), '-f', str(QUALITY / 'compose.yml'),
            '-f', str(BASE / 'agent.compose.yml'), *args]


def base_compose(*args):
    return ['docker', 'compose', '-p', PROJECT, '--env-file', str(QUALITY_CFG / 'quality.env'),
            '-f', str(QUALITY / 'compose.yml'), *args]


def production_identity():
    return {'current': str(Path('/srv/dispensalud-web/current').resolve(strict=True)),
            'environmentSha256': digest(Path('/etc/dispensalud-web/web.env'))}


def check_application_health():
    for port, path in [(8002, '/salud/'), (8091, '/health'), (8092, '/health')]:
        try:
            with closing(http.client.HTTPConnection('127.0.0.1', port, timeout=10)) as connection:
                connection.request('GET', path, headers={'Host': 'www.dispensalud.site', 'X-Forwarded-Proto': 'https'})
                response = connection.getresponse()
                require(response.status == 200 and json.loads(response.read(65536)).get('status') == 'ok',
                        f'Salud de aplicacion incorrecta en puerto {port}.')
        except (OSError, ValueError, http.client.HTTPException):
            raise SetupError(f'No se pudo comprobar salud de aplicacion en puerto {port}.') from None


def check_base():
    for name in ['fallocate', 'mkfs.ext4', 'blkid', 'losetup', 'findmnt', 'systemd-escape', 'systemd-analyze']:
        require(shutil.which(name) is not None, 'Falta herramienta del sistema: ' + name)
    values = json.loads((QUALITY_CFG / 'state.json').read_text())
    require(values.get('phase') == 'ready', 'Preparar calidad antes de conectar el agente.')
    for name, sha in values['sources'].items():
        require((QUALITY / name).is_file() and digest(QUALITY / name) == sha, 'La instalacion base de calidad cambio; revisar.')
    info = json.loads(subprocess.check_output(['docker', 'info', '--format', '{"driver":{{json .CgroupDriver}},"version":{{json .CgroupVersion}}}'], text=True))
    require(info.get('driver') == 'systemd' and info.get('version') == '2',
            'Se requiere Docker con cgroups v2 y controlador systemd.')
    mem = int(next(line.split()[1] for line in Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemTotal:')))
    require(mem >= 7 * 1024**2, 'Se requieren al menos 7 GiB reales de RAM.')


def checked_secret(raw):
    require(len(raw) <= 256, 'Entrada del secreto demasiado grande.')
    value = raw.decode('ascii').strip()
    require(re.fullmatch(r'[a-fA-F0-9]{64}', value) is not None, 'Se requiere solo el secreto hexadecimal de 64 caracteres.')
    return value


def slice_text():
    return f'''{MARKER}
[Unit]
Description=DispenSalud quality and CI resource budget
[Slice]
MemoryAccounting=true
MemoryHigh=5120M
MemoryMax=5632M
MemorySwapMax=0
CPUQuota=150%
CPUWeight=20
IOWeight=20
[Install]
WantedBy=multi-user.target
'''


def owned_unit(path, text):
    require(not path.is_symlink(), 'Unidad mediante enlace no revisada.')
    if path.exists():
        require(MARKER in path.read_text(), 'Una unidad existente pertenece a otra instalacion.')
    private_write(path, text, 0o644)


def mount_name():
    name = subprocess.check_output(['systemd-escape', '--path', '--suffix=mount', str(MOUNT)], text=True).strip()
    require('/' not in name and name.endswith('.mount'), 'Nombre de unidad de montaje invalido.')
    return name


def workspace():
    for path in [DISK_DIR, MOUNT.parent, MOUNT]:
        require(not path.is_symlink(), 'Ruta de espacio CI mediante enlace.')
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    values = state()
    require(DISK.resolve() == DISK_DIR.resolve() / 'workspace.img' and DISK_DIR.resolve() == Path('/var/lib/dispensalud-ci'),
            'Disco de CI fuera de la ruta registrada.')
    if not DISK.exists():
        require(shutil.disk_usage(DISK_DIR).free >= 24 * 1024**3, 'Se requieren 24 GiB libres antes de crear disco e imagenes CI.')
        fd = os.open(DISK, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.close(fd)
        values['diskCreationStarted'] = True
        save(values)
        command('Reservar disco CI de 10 GiB', ['fallocate', '-l', '10G', DISK])
    require(not DISK.is_symlink() and stat.S_ISREG(DISK.stat().st_mode) and DISK.stat().st_uid == 0,
            'El disco CI debe ser un archivo regular de root.')
    require(values.get('diskCreationStarted') and DISK.stat().st_size == 10 * 1024**3,
            'Disco CI existente sin registro o tamano distinto; no se modifica.')
    probe = subprocess.run(['blkid', '-p', '-s', 'TYPE', '-o', 'value', str(DISK)], capture_output=True, text=True)
    if not probe.stdout.strip():
        require(not values.get('workspaceMounted'), 'Disco CI usado con sistema de archivos no reconocido; no se reformatea.')
        # Fixed regular file only; never a block device or a computed external path.
        command('Inicializar exclusivamente el archivo de disco CI nuevo', ['mkfs.ext4', '-q', '-F', '-L', 'dispensalud-ci', DISK])
    else:
        require(probe.stdout.strip() == 'ext4', 'Sistema de archivos CI distinto del registrado.')
    label = subprocess.check_output(['blkid', '-p', '-s', 'LABEL', '-o', 'value', str(DISK)], text=True).strip()
    require(label == 'dispensalud-ci', 'Etiqueta del disco CI distinta de la registrada.')
    name = mount_name()
    text = f'''{MARKER}
[Unit]
Description=DispenSalud bounded CI workspace
[Mount]
What={DISK}
Where={MOUNT}
Type=ext4
Options=loop,nosuid,nodev,noatime
[Install]
WantedBy=multi-user.target
'''
    owned_unit(SYSTEMD / name, text)
    owned_unit(SYSTEMD / SLICE, slice_text())
    command('Validar unidades propias de CI', ['systemd-analyze', 'verify', SYSTEMD / name, SYSTEMD / SLICE])
    command('Recargar definiciones systemd', ['systemctl', 'daemon-reload'])
    mounted = subprocess.run(['findmnt', '-rn', '--mountpoint', str(MOUNT), '-o', 'SOURCE'], capture_output=True, text=True)
    if mounted.returncode != 0:
        require(not any(MOUNT.iterdir()), 'Punto de montaje CI con archivos ajenos; no se ocultan.')
    command('Montar espacio CI y activar presupuesto de calidad', ['systemctl', 'enable', '--now', name, SLICE])
    actual = subprocess.check_output(['findmnt', '-rn', '--mountpoint', str(MOUNT), '-o', 'SOURCE'], text=True).strip()
    loops = subprocess.check_output(['losetup', '--noheadings', '--output', 'NAME', '-j', str(DISK)], text=True).split()
    require(actual in loops, 'El montaje CI no corresponde al archivo registrado.')
    require(os.statvfs(MOUNT).f_blocks * os.statvfs(MOUNT).f_frsize <= 10 * 1024**3, 'Espacio CI fuera del limite.')
    os.chown(MOUNT, 1000, 1000)
    MOUNT.chmod(0o700)
    values = state()
    values['workspaceMounted'] = True
    save(values)


def wait_tools():
    for _ in range(120):
        try:
            with closing(http.client.HTTPConnection('127.0.0.1', 9000, timeout=5)) as connection:
                connection.request('GET', '/api/system/status')
                response = connection.getresponse()
                sonar_ready = response.status == 200 and json.loads(response.read()).get('status') == 'UP'
            with closing(http.client.HTTPConnection('127.0.0.1', 8080, timeout=5)) as connection:
                connection.request('GET', '/login')
                response = connection.getresponse()
                jenkins_ready = response.status == 200
                response.read()
            if sonar_ready and jenkins_ready:
                return
        except (OSError, ValueError, http.client.HTTPException):
            pass
        time.sleep(3)
    raise SetupError('Las herramientas no recuperaron salud tras aplicar limites.')


def verify_containers():
    ids = subprocess.check_output(compose('ps', '-q'), text=True).split()
    require(len(ids) >= 6, 'Falta un contenedor de calidad/CI.')
    for container in ids:
        view = '{"State":{{json .State}},"HostConfig":{{json .HostConfig}},"Config":{"User":{{json .Config.User}},"Labels":{{json .Config.Labels}}},"NetworkSettings":{"Networks":{{json .NetworkSettings.Networks}}},"Mounts":{{json .Mounts}}}'
        item = json.loads(subprocess.check_output(['docker', 'inspect', '--format', view, container], text=True))
        require(item['HostConfig']['CgroupParent'] == SLICE, 'Contenedor fuera del presupuesto agregado.')
        pid = item['State']['Pid']
        require(pid > 0 and SLICE in Path(f'/proc/{pid}/cgroup').read_text(), 'Proceso fuera del cgroup real de calidad.')
        if item['Config']['Labels'].get('com.docker.compose.service') == 'ci-agent':
            require(set(item['NetworkSettings']['Networks']) == {PROJECT + '_ci_private'}, 'Red del agente no aislada.')
            require(item['Config']['User'] in {'jenkins', '1000', '1000:1000'}, 'El agente no usa UID sin privilegios.')
            require(item['HostConfig']['ReadonlyRootfs'] and 'ALL' in item['HostConfig']['CapDrop'], 'Faltan restricciones del agente.')
            binds = {m['Destination']: m for m in item['Mounts'] if m['Type'] == 'bind'}
            require(not any(m['Type'] == 'volume' for m in item['Mounts']), 'Volumen de imagen heredado sin limite; revisar.')
            require(set(binds) == {'/home/jenkins/agent', '/run/jenkins-agent.secret', '/home/jenkins/.jenkins'}, 'Montajes CI distintos de los revisados.')
            require(binds['/home/jenkins/agent']['Source'] == str(MOUNT) and binds['/home/jenkins/agent']['RW'], 'Workspace CI no registrado.')
            require(binds['/run/jenkins-agent.secret']['Source'] == str(CFG / 'agent.secret') and not binds['/run/jenkins-agent.secret']['RW'], 'Montaje de secreto no registrado.')
            require(binds['/home/jenkins/.jenkins']['Source'] == str(BASE / 'empty-jenkins-home') and not binds['/home/jenkins/.jenkins']['RW'], 'Volumen heredado no reemplazado por carpeta vacia de solo lectura.')
    group = subprocess.check_output(['systemctl', 'show', SLICE, '-p', 'ControlGroup', '--value'], text=True).strip()
    path = Path('/sys/fs/cgroup') / group.lstrip('/') / 'memory.max'
    require(path.is_file() and path.read_text().strip() == str(5632 * 1024**2), 'Limite agregado de memoria no aplicado.')


def prepare(source, raw):
    require(sys.platform == 'linux' and os.geteuid() == 0, 'Ejecutar con sudo en Ubuntu.')
    manifest = validate_source(source)
    check_base()
    original = production_identity()
    check_application_health()
    key = checked_secret(raw)
    for path in [BASE, CFG]:
        require(not path.is_symlink(), 'Directorio CI mediante enlace no revisado.')
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    values = state()
    if values:
        require(values['sources'] == manifest, 'Existe otra version de CI; revisar antes de sustituirla.')
    else:
        require(not any(BASE.iterdir()), 'Directorio CI con archivos ajenos.')
        for name in FILES:
            shutil.copyfile(source / name, BASE / name)
            (BASE / name).chmod(0o755 if name == 'entrypoint.sh' else 0o644)
        values = {'phase': 'preparing', 'sources': manifest, 'productionIdentity': original}
        save(values)
    require(all(digest(BASE / name) == sha for name, sha in manifest.items()), 'Fuentes CI instaladas modificadas.')
    empty = BASE / 'empty-jenkins-home'
    require(not empty.is_symlink(), 'Carpeta vacia de CI mediante enlace.')
    empty.mkdir(mode=0o555, exist_ok=True)
    empty.chmod(0o555)
    require(not any(empty.iterdir()), 'Carpeta heredada CI no vacia; revisar.')
    secret_path = CFG / 'agent.secret'
    if secret_path.exists():
        require(not secret_path.is_symlink(), 'Secreto mediante enlace no revisado.')
        if secret_path.read_text().strip() != key:
            require(values.get('phase') != 'connected', 'El secreto de un agente conectado no se sobrescribe.')
            active = subprocess.run(compose('ps', '--status', 'running', '--services'), capture_output=True, text=True)
            require(active.returncode == 0 and 'ci-agent' not in active.stdout.split(), 'El agente esta activo; revisar antes de sustituir el secreto.')
            private_write(secret_path, key, 0o440)
            os.chown(secret_path, 0, 1000)
    else:
        private_write(secret_path, key, 0o440)
        os.chown(secret_path, 0, 1000)
    private_write(CFG / 'runtime.env', '\n'.join(['CI_SOURCE=' + str(BASE), 'CI_WORKSPACE=' + str(MOUNT),
        'CI_SECRET_PATH=' + str(secret_path), 'CI_CGROUP_PARENT=' + SLICE, '']))
    if values.get('phase') == 'connected':
        verify_containers()
        print('AGENTE YA PREPARADO: usar Estado. Se conserva el trabajo en curso.')
        return
    command('Validar configuracion completa del agente', compose('config', '--quiet'))
    command('Descargar pasarela CI', compose('pull', 'ci-gateway'))
    command('Construir herramientas y proxy CI (puede tardar varios minutos)', compose('build', 'ci-agent', 'outbound-proxy'))
    workspace()
    changed_quality = False
    try:
        changed_quality = True
        command('Aplicar presupuesto de memoria preservando volumenes Jenkins/Sonar', compose('up', '-d', '--wait', '--wait-timeout', '360', 'database', 'jenkins', 'sonarqube', 'ci-gateway', 'outbound-proxy'))
        wait_tools()
        command('Comprobar red aislada antes de conectar el agente', compose('run', '--rm', '--no-deps', '--entrypoint', '/opt/ci/venv/bin/python', 'ci-agent', '/opt/ci/check_runtime.py'))
        command('Conectar dispensalud-ci por WebSocket', compose('up', '-d', 'ci-agent'))
        for _ in range(60):
            result = subprocess.run(compose('logs', '--no-color', '--tail', '70', 'ci-agent'), capture_output=True, text=True)
            if re.search(r'\bConnected\b', result.stdout + result.stderr):
                break
            time.sleep(2)
        else:
            raise SetupError('El agente no informo Connected; revisar nombre y secreto en Jenkins.')
        verify_containers()
        require(production_identity() == original, 'La identidad de la aplicacion cambio; revisar antes de continuar.')
        check_application_health()
        command('Comprobar servicios de aplicacion conservados', ['systemctl', 'is-active', 'nginx', 'dispensalud-web', 'dispensalud-portal', 'dispensalud-supervision'])
        values = state()
        values['phase'] = 'connected'
        save(values)
        print('AGENTE CONECTADO: red comprobada, disco CI 10 GiB y presupuesto agregado 5,5 GiB. Falta pipeline real con SCM/Sonar.')
    except Exception:
        if changed_quality:
            command('Detener solo nuevos servicios CI durante recuperacion', compose('stop', 'ci-agent', 'ci-gateway', 'outbound-proxy'))
            command('Restaurar configuracion inicial de herramientas', base_compose('up', '-d'))
        raise


def status():
    values = state()
    print(json.dumps({k: v for k, v in values.items() if k in {'phase', 'workspaceMounted'}}, indent=2))
    ids = subprocess.check_output(compose('ps', '-q'), text=True).split()
    if ids:
        subprocess.run(['docker', 'stats', '--no-stream', '--format', '{{.Name}} | {{.MemUsage}} | {{.CPUPerc}}', *ids], check=True)
    subprocess.run(['systemctl', 'show', SLICE, '-p', 'MemoryCurrent', '-p', 'MemoryMax', '-p', 'MemoryHigh'], check=True)
    subprocess.run(['df', '-h', str(MOUNT)], check=True)


def diagnostics():
    private_values = []
    for path in [CFG / 'agent.secret', QUALITY_CFG / 'quality.env']:
        if path.is_file():
            for line in path.read_text().splitlines():
                private_values.append(line.partition('=')[2] if '=' in line else line)
    access = QUALITY_CFG / 'access.json'
    if access.is_file():
        private_values.extend(str(value) for value in json.loads(access.read_text()).values())
    def filtered(text):
        for value in private_values:
            if len(value) >= 4:
                text = text.replace(value, '[OCULTO]')
        return re.sub(r'\b[a-fA-F0-9]{32,64}\b', '[TOKEN OCULTO]', text)
    log = CFG / 'install.log'
    if log.is_file():
        print(filtered('\n'.join(log.read_text(errors='replace').splitlines()[-55:])))
    if (CFG / 'runtime.env').is_file():
        result = subprocess.run(compose('logs', '--no-color', '--tail', '30', 'ci-agent', 'ci-gateway', 'outbound-proxy'), capture_output=True, text=True)
        print(filtered(result.stdout + result.stderr))


@contextmanager
def lock():
    import fcntl
    with (CFG / 'install.lock').open('a') as stream:
        os.chmod(CFG / 'install.lock', 0o600)
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['preparar', 'estado', 'diagnostico'])
    parser.add_argument('--secret-stdin', action='store_true')
    parser.add_argument('--source', type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    try:
        require(sys.platform == 'linux' and os.geteuid() == 0, 'Usar sudo en Ubuntu.')
        require(not CFG.is_symlink(), 'Directorio CI privado mediante enlace.')
        CFG.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.umask(0o077)
        with lock():
            if args.action == 'preparar':
                require(args.secret_stdin, 'Se requiere la entrada privada del secreto por stdin.')
                prepare(args.source.resolve(strict=True), sys.stdin.buffer.read(257))
            elif args.action == 'estado':
                status()
            else:
                diagnostics()
        return 0
    except (SetupError, OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print('DETENIDO: ' + (str(error) if isinstance(error, SetupError) else type(error).__name__), file=sys.stderr)
        try:
            diagnostics()
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
        return 1


if __name__ == '__main__':
    sys.exit(main())
