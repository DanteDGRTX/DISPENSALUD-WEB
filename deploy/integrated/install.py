"""Manual, staged update of the existing DispenSalud service. Never edits Nginx."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import getpass
import hashlib
import http.client
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tarfile
import time
import zipfile

BASE = Path("/srv/dispensalud-web")
CFG = Path("/etc/dispensalud-web")
SYSTEMD = Path("/etc/systemd/system")
UNITS = ("dispensalud-supervision", "dispensalud-portal", "dispensalud-web")
MARKER = "# Managed-by: dispensalud-integrated-update-v1"
HOSTS = "app.dispensalud.site,www.dispensalud.site,dispensalud.site"
PUBLIC_FIREBASE_KEY = "AIzaSyC5gYbQx1b2Da1YURyBvC_r9ZW4UEtcyBY"


class UpdateError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise UpdateError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def deployment_state_path(config, deployment=None):
    legacy = config / "integrated-update.json"
    if deployment is None:
        return legacy
    require(re.fullmatch(r"[a-f0-9]{64}", deployment or ""), "Identificador de despliegue invalido.")
    scoped = config / ("integrated-update-" + deployment + ".json")
    for path in [scoped, legacy]:
        require(not path.is_symlink(), "El registro de despliegue no puede ser un enlace.")
        if path.exists():
            require(path.is_file(), "El registro de despliegue debe ser un archivo regular.")
            state = json.loads(path.read_text())
            require(isinstance(state, dict), "Registro de despliegue invalido.")
            if path == scoped:
                require(state.get("sha256") == deployment, "El registro pertenece a otro paquete.")
                return scoped
            if state.get("sha256") == deployment:
                return legacy
    return scoped


def read_env(path):
    """Strict subset shared by our old/new systemd EnvironmentFiles; never source."""
    values = {}
    require(path.is_file() and not path.is_symlink(), "Falta un EnvironmentFile regular.")
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition("=")
        require(separator and re.fullmatch(r"[A-Z][A-Z0-9_]*", key), f"Formato de entorno no admitido en linea {number}.")
        if value[:1] in {"'", '"'}:
            require(len(value) >= 2 and value[-1] == value[0], f"Comillas incompletas en linea {number}.")
            value = value[1:-1]
        require(not any(c in value for c in "\x00\r\n\\"), f"Escape no admitido en linea {number}.")
        require(key not in values, f"Variable duplicada: {key}.")
        values[key] = value
    return values


def write_env(path, values):
    text = []
    for key, value in values.items():
        require(re.fullmatch(r"[A-Z][A-Z0-9_]*", key) and isinstance(value, str), "Variable de entorno invalida.")
        require(not any(c in value for c in "\x00\r\n\\\""), "Valor de entorno no admitido.")
        text.append(f'{key}="{value}"\n')
    private_write(path, "".join(text))


def private_write(path, text):
    require(not path.is_symlink(), "No se escribe a traves de enlaces.")
    temporary = path.with_name(path.name + "." + secrets.token_hex(4))
    fd = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(text)
    os.replace(temporary, path)


def build_ownership(release, uid, gid):
    """Change the new tree's ownership without following venv interpreter links."""
    for directory, folders, files in os.walk(release, followlinks=False):
        os.chown(directory, uid, gid, follow_symlinks=False)
        for name in files:
            os.chown(Path(directory) / name, uid, gid, follow_symlinks=False)


def redact_log(text, values):
    for value in sorted(set(values), key=len, reverse=True):
        if len(value) >= 4:
            text = text.replace(value, "[OCULTO]")
    text = re.sub(r"\b(?:AIza[A-Za-z0-9_-]{20,}|AQ\.[A-Za-z0-9_-]{20,})", "[CLAVE OCULTA]", text)
    text = re.sub(r"(?i)Bearer\s+[^\s\"']+", "Bearer [OCULTO]", text)
    text = re.sub(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b", "[JWT OCULTO]", text)
    return text


def candidate_environment(original):
    result = dict(original)
    require(len(result.get("DJANGO_SECRET_KEY", "")) >= 50, "Falta la clave Django existente; no se regenera.")
    require(result.get("DJANGO_DATA_DIR") == str(BASE / "shared"), "Directorio persistente distinto del revisado.")
    result.update(DJANGO_SETTINGS_MODULE="config.settings", DJANGO_DEBUG="0", DJANGO_BEHIND_PROXY="1", DISPENSALUD_HOSTED_DEMO="0",
                  DISPENSALUD_FIREBASE_EMULATORS="false", DJANGO_ALLOWED_HOSTS=HOSTS,
                  DJANGO_CSRF_TRUSTED_ORIGINS=",".join("https://" + h for h in HOSTS.split(",")),
                  DJANGO_CORS_ALLOWED_ORIGINS="", DISPENSALUD_SPRING_URL="http://127.0.0.1:8091",
                  DISPENSALUD_AI_LOCAL_CONFIG="0")
    # Only the web process receives the Gemini/Django secrets.
    for key in list(result):
        if key.startswith(("FIRESTORE_EMULATOR", "FIREBASE_AUTH_EMULATOR")) or key in {
            "SPRING_PROFILES_ACTIVE", "DISPENSALUD_SUPERVISION_TOKEN",
            "JAVA_TOOL_OPTIONS", "JDK_JAVA_OPTIONS", "_JAVA_OPTIONS",
        }:
            result.pop(key)
    result.setdefault("DISPENSALUD_AI_ENABLED", "0")
    result.setdefault("DISPENSALUD_AI_MODEL", "gemini-3.5-flash-lite")
    result.setdefault("DISPENSALUD_AI_DAILY_PER_UID", "5")
    result.setdefault("DISPENSALUD_AI_DAILY_TOTAL", "20")
    return result


def checked_archive(archive, expected):
    require(re.fullmatch(r"[a-f0-9]{64}", expected or ""), "Se requiere el SHA-256 esperado.")
    require(archive.is_file() and not archive.is_symlink() and digest(archive) == expected, "SHA-256 del paquete incorrecto.")
    with tarfile.open(archive) as bundle:
        members = bundle.getmembers()
        names = [m.name for m in members]
        require(len(names) == len(set(names)), "Paquete con rutas duplicadas.")
        for member in members:
            path = PurePosixPath(member.name)
            require(not path.is_absolute() and ".." not in path.parts and "\\" not in member.name,
                    "Ruta de paquete no permitida.")
            require(member.isfile() and member.size <= 150 * 1024 * 1024, "Tipo o tamano de archivo no permitido.")
        require(sum(m.size for m in members) <= 512 * 1024 * 1024, "Paquete demasiado grande.")
        require("SOURCE_MANIFEST.json" in names, "Falta el manifiesto.")
        manifest = json.load(bundle.extractfile("SOURCE_MANIFEST.json"))
        files = manifest.get("files", {})
        require(isinstance(files, dict) and set(names) == set(files) | {"SOURCE_MANIFEST.json"}, "Manifiesto incompleto.")
        required = {"web/manage.py", "web/config/urls.py", "web/requirements.txt",
                    "web/inventory/migrations/0001_initial.py", "web/portal/prescription_ai/views.py",
                    "spring/portal/target/portal-1.0.0-SNAPSHOT.jar",
                    "spring/supervision/target/supervision-1.0.0-SNAPSHOT.jar"}
        require(required <= set(files), "Faltan componentes de la arquitectura integrada.")
        for name, checksum in files.items():
            require(not any(p in {"data", ".venv", "node_modules", ".aws", "__pycache__"} for p in PurePosixPath(name).parts),
                    "Datos o entornos privados en el paquete.")
            require(hashlib.sha256(bundle.extractfile(name).read()).hexdigest() == checksum, "Hash de archivo incorrecto.")
    return manifest


def unit_text(name):
    common = f"""{MARKER}
[Unit]
Description=DispenSalud {name}
After=network.target
StartLimitIntervalSec=300
StartLimitBurst=3

[Service]
Type=simple
WorkingDirectory={BASE}/current
Environment=PYTHONDONTWRITEBYTECODE=1
Environment=PYTHONUNBUFFERED=1
Environment=MALLOC_ARENA_MAX=2
Environment=PYTHONNOUSERSITE=1
Restart=on-failure
RestartSec=10
TimeoutStopSec=35
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
UMask=0077
MemoryAccounting=true
MemorySwapMax=0
CPUWeight=20
IOWeight=20
TasksMax=96
LogRateLimitIntervalSec=30s
LogRateLimitBurst=20
"""
    if name == "web":
        special = f"""User=dispensalud-web
Group=dispensalud-web
WorkingDirectory={BASE}/current/web
EnvironmentFile={CFG}/web.env
ExecStartPre={BASE}/current/.venv/bin/python {BASE}/current/deploy/integrated/verify.py
ExecStart={BASE}/current/.venv/bin/gunicorn --config {BASE}/current/deploy/integrated/gunicorn.conf.py config.wsgi:application
RuntimeDirectory=dispensalud-web
RuntimeDirectoryMode=0700
ReadWritePaths={BASE}/shared /run/dispensalud-web
MemoryHigh=256M
MemoryMax=384M
"""
    else:
        module = "portal" if name == "portal" else "supervision"
        heap = 192 if name == "portal" else 160
        special = f"""DynamicUser=yes
EnvironmentFile={CFG}/{module}.env
Environment=SERVER_TOMCAT_THREADS_MAX=16
Environment=SERVER_TOMCAT_THREADS_MINSPARE=2
Environment=SERVER_TOMCAT_MAXCONNECTIONS=64
Environment=SERVER_TOMCAT_ACCEPTCOUNT=16
ExecStart=/usr/bin/java -Xms32m -Xmx{heap}m -XX:MaxMetaspaceSize=192m -XX:ReservedCodeCacheSize=48m -Xss512k -jar {BASE}/current/spring/{module}/target/{module}-1.0.0-SNAPSHOT.jar
MemoryHigh=384M
MemoryMax=512M
"""
    return common + special + "\n[Install]\nWantedBy=multi-user.target\n"


def http_status(port, path):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request("GET", path, headers={"Host": "www.dispensalud.site", "X-Forwarded-Proto": "https"})
        response = connection.getresponse()
        return response.status, response.read(65536)
    finally:
        connection.close()


def wait_health(port, process=None):
    for _ in range(90):
        if process is not None and process.poll() is not None:
            raise UpdateError(f"El servicio temporal {port} termino antes de estar listo (salida {process.returncode}).")
        try:
            status, body = http_status(port, "/salud/" if port in {8002, 18002} else "/health")
            if status == 200 and json.loads(body).get("status") == "ok":
                return
        except (OSError, ValueError, http.client.HTTPException):
            pass
        time.sleep(1)
    raise UpdateError(f"El servicio local {port} no respondio a salud.")


def smoke(port):
    for path, expected in [("/salud/", 200), ("/ingresar/", 200), ("/inventario/", 200),
                           ("/administracion/login/", 200), ("/api/ai/v1/prescriptions/extract/", 405),
                           ("/api/photos/v1/", 401), ("/api/spring/workspace", 401),
                           ("/api/inventory/v1/items/", 401), ("/api/devices/v1/", 401),
                           ("/static/portal/firebase/app.js", 200)]:
        status, _ = http_status(port, path)
        require(status == expected, f"Validacion HTTP no satisfactoria: {path}, estado {status}.")


class Installer:
    def __init__(self, deployment=None):
        require(sys.platform == "linux" and os.geteuid() == 0, "Ejecutar en Ubuntu mediante sudo python3.")
        require((3, 14, 4) <= sys.version_info[:3] < (3, 15), "Se requiere el Python 3.14.4+ revisado.")
        require(BASE.is_dir() and not BASE.is_symlink(), "Falta el directorio de la instalacion existente.")
        require(CFG.is_dir() and not CFG.is_symlink(), "Falta la configuracion existente.")
        require((BASE / "shared").is_dir() and not (BASE / "shared").is_symlink(), "Datos persistentes no reconocidos.")
        import pwd
        self.account = pwd.getpwnam("dispensalud-web")
        self.deployment = deployment
        self.state_path = deployment_state_path(CFG, deployment)
        self.state = json.loads(self.state_path.read_text()) if self.state_path.exists() else {}
        self.log = CFG / "integrated-update.log"
        os.umask(0o077)

    def save(self):
        private_write(self.state_path, json.dumps(self.state, indent=2))

    def run(self, label, command, env=None, user=False, check=True):
        if user:
            command = ["/usr/sbin/runuser", "-u", "dispensalud-web", "--", *map(str, command)]
        print(label, flush=True)
        with self.log.open("ab") as stream:
            result = subprocess.run(list(map(str, command)), env=env, cwd=BASE, stdout=stream, stderr=subprocess.STDOUT)
        if check:
            require(result.returncode == 0, f"{label} fallo. Log privado: {self.log}")
        return result.returncode

    def property(self, unit, name):
        return subprocess.check_output(["systemctl", "show", unit + ".service", "-p", name, "--value"], text=True).strip()

    def current(self):
        path = BASE / "current"
        require(path.is_symlink(), "current debe ser el enlace existente.")
        resolved = path.resolve(strict=True)
        require(resolved.is_relative_to(BASE / "releases") and resolved != BASE / "releases", "Release activa fuera de la instalacion.")
        return resolved

    def check_units(self):
        for unit in UNITS:
            require(not self.property(unit, "DropInPaths"), "Hay overrides systemd; revisar antes de continuar.")
            path = SYSTEMD / (unit + ".service")
            require(not path.is_symlink(), "Unidad systemd mediante enlace no revisada.")
            if path.exists() and unit != "dispensalud-web":
                require(MARKER in path.read_text(), "Una unidad de nombre coincidente pertenece a otra instalacion.")
        require(self.property("dispensalud-web", "User") == "dispensalud-web", "Usuario del servicio distinto del revisado.")

    def check_ports(self):
        for unit, port, service in [("dispensalud-portal", 8091, "dispensalud-management"),
                                     ("dispensalud-supervision", 8092, "dispensalud-supervision")]:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=1):
                    pass
            except ConnectionRefusedError:
                continue
            path = SYSTEMD / (unit + ".service")
            require(path.is_file() and MARKER in path.read_text() and self.property(unit, "ActiveState") == "active",
                    f"El puerto {port} pertenece a otro proceso; no se detiene.")
            status, body = http_status(port, "/health")
            require(status == 200 and json.loads(body).get("service") == service, "Servicio de puerto no reconocido.")

    def owned_run(self, label, command, env):
        return self.run(label, command, env={**os.environ, **env, "PYTHONDONTWRITEBYTECODE": "1",
                                             "PYTHONNOUSERSITE": "1", "PYTHONUNBUFFERED": "1"}, user=True)

    def prepare(self, archive, sha):
        require(getattr(self, "deployment", None) in {None, sha}, "El paquete no coincide con el despliegue seleccionado.")
        manifest = checked_archive(archive, sha)
        self.check_units()
        self.check_ports()
        previous = self.current()
        require(shutil.disk_usage(BASE).free >= 4 * 1024**3, "Se requieren al menos 4 GiB libres.")
        memory = int(next(line.split()[1] for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemTotal:")))
        require(memory >= 4 * 1024**2, "Se requieren al menos 4 GiB de RAM para preparar los servicios.")
        version = subprocess.run(["/usr/bin/java", "-version"], capture_output=True, text=True)
        require(version.returncode == 0 and re.search(r'version "(?:21|25)[.\"]', version.stderr + version.stdout), "Instalar Java 21 o 25 antes de preparar.")
        require(Path(sys.executable).resolve().stat().st_uid == 0, "Revisar propietario del ejecutable Python del sistema antes de continuar.")
        require(not self.state or self.state.get("sha256") == sha, "Existe otro despliegue registrado; revisar su estado.")
        if self.state.get("phase") in {"prepared", "active", "rolled-back"}:
            print("Esta version ya esta " + self.state["phase"] + ".")
            return
        release = BASE / "releases" / ("cps-ai-" + sha[:12])
        resuming = self.state.get("phase") == "preparing" and str(previous) == self.state.get("previous")
        if release.exists():
            require(resuming, "La release de destino ya existe; no se sobrescribe.")
            require(all((release / n).is_file() and digest(release / n) == d for n, d in manifest["files"].items()),
                    "Las fuentes de la preparacion incompleta cambiaron; revisar.")
        else:
            release.mkdir(mode=0o755)
            with tarfile.open(archive) as bundle:
                for member in bundle.getmembers():
                    target = release / member.name
                    target.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
                    target.write_bytes(bundle.extractfile(member).read())
                    target.chmod(0o644)
        ops = release / "deploy/integrated"
        ops.mkdir(parents=True, mode=0o755, exist_ok=True)
        for path in Path(__file__).parent.iterdir():
            if path.is_file() and path.name in {"install.py", "verify.py", "gunicorn.conf.py"}:
                shutil.copyfile(path, ops / path.name)
                (ops / path.name).chmod(0o644)
        require(all((ops / name).is_file() for name in ["install.py", "verify.py", "gunicorn.conf.py"]), "Faltan archivos del instalador.")
        for unit in UNITS:
            (ops / (unit + ".service")).write_text(unit_text(unit.removeprefix("dispensalud-")), encoding="utf-8")
        pending = CFG / ("pending-" + sha[:12])
        pending.mkdir(mode=0o700, exist_ok=resuming)
        original = read_env(CFG / "web.env")
        web = candidate_environment(original)
        token = original.get("DISPENSALUD_SUPERVISION_TOKEN", "")
        if len(token) < 32 or token.startswith("REEMPLAZAR"):
            token = secrets.token_urlsafe(48)
        if not resuming:
            write_env(pending / "web.env", web)
            write_env(pending / "supervision.env", {"DISPENSALUD_SUPERVISION_TOKEN": token, "DISPENSALUD_SUPERVISION_PORT": "8092"})
            write_env(pending / "portal.env", {"DISPENSALUD_SUPERVISION_TOKEN": token,
                "DISPENSALUD_SUPERVISION_URL": "http://127.0.0.1:8092", "DISPENSALUD_SPRING_PORT": "8091",
                "DISPENSALUD_FIREBASE_EMULATORS": "false", "FIREBASE_PROJECT_ID": "dispensalud-130f5",
                "FIREBASE_WEB_API_KEY": original.get("FIREBASE_WEB_API_KEY") or PUBLIC_FIREBASE_KEY})
            self.state = {"phase": "preparing", "sha256": sha, "release": str(release), "pending": str(pending),
                          "previous": str(previous), "previousEnvSha256": digest(CFG / "web.env")}
            self.save()
        web = read_env(pending / "web.env")
        build_ownership(release, self.account.pw_uid, self.account.pw_gid)
        self.owned_run("Crear entorno Python de la nueva release", [sys.executable, "-m", "venv", release / ".venv"], {})
        python = release / ".venv/bin/python"
        self.owned_run("Instalar dependencias fijadas", [python, "-m", "pip", "install", "--only-binary=:all:", "--no-cache-dir",
            "--disable-pip-version-check", "--timeout", "30", "--retries", "2", "-r", release / "web/requirements.txt"], {})
        validation = release / ".validation"
        validation.mkdir(mode=0o700, exist_ok=True)
        os.chown(validation, self.account.pw_uid, self.account.pw_gid)
        stage_env = {**web, "DJANGO_DATA_DIR": str(validation), "DISPENSALUD_SPRING_URL": "http://127.0.0.1:18091"}
        for label, args in [("Validar configuracion de produccion", ["check", "--deploy"]),
                            ("Validar migraciones sobre base aislada", ["migrate", "--noinput"]),
                            ("Recopilar estaticos de la release", ["collectstatic", "--noinput"])]:
            self.owned_run(label, [python, release / "web/manage.py", *args], stage_env)
        self.stage(stage_env)
        self.run("Validar sintaxis de unidades systemd", ["systemd-analyze", "verify", *[ops / (u + ".service") for u in UNITS]])
        for directory, folders, files in os.walk(release):
            os.chown(directory, 0, 0)
            os.chmod(directory, 0o755)
            for file in files:
                path = Path(directory) / file
                os.chown(path, 0, 0, follow_symlinks=False)
                if not path.is_symlink():
                    path.chmod(0o644 | (path.stat().st_mode & 0o111))
        self.state["phase"] = "prepared"
        self.state["installerFiles"] = {p.name: digest(p) for p in ops.iterdir() if p.is_file()}
        self.save()
        if web.get("DISPENSALUD_AI_ENABLED") == "1" and len(web.get("GEMINI_API_KEY", "")) >= 16:
            print("PREPARADA: validacion Linux y tres servicios temporales correctos. IA existente conservada; lista para activar.")
        else:
            print("PREPARADA: validacion Linux y tres servicios temporales correctos. Configurar IA antes de activar.")

    def stage(self, web):
        release, pending = Path(self.state["release"]), Path(self.state["pending"])
        specs = [(18092, ["/usr/bin/java", "-Xms32m", "-Xmx160m", "-jar", release / "spring/supervision/target/supervision-1.0.0-SNAPSHOT.jar"],
                  {**read_env(pending / "supervision.env"), "DISPENSALUD_SUPERVISION_PORT": "18092"}),
                 (18091, ["/usr/bin/java", "-Xms32m", "-Xmx192m", "-jar", release / "spring/portal/target/portal-1.0.0-SNAPSHOT.jar"],
                  {**read_env(pending / "portal.env"), "DISPENSALUD_SPRING_PORT": "18091", "DISPENSALUD_SUPERVISION_URL": "http://127.0.0.1:18092"}),
                 (18002, [release / ".venv/bin/gunicorn", "--chdir", release / "web", "--bind", "127.0.0.1:18002",
                          "--workers", "1", "--timeout", "60", "config.wsgi:application"], web)]
        children = []
        try:
            for port, command, env in specs:
                print(f"Validar servicio temporal {port}", flush=True)
                with socket.socket() as probe:
                    probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                    probe.bind(("127.0.0.1", port))
                log = self.log.open("ab")
                process = subprocess.Popen(["/usr/sbin/runuser", "-u", "dispensalud-web", "--", *map(str, command)],
                    env={**os.environ, **env, "PYTHONDONTWRITEBYTECODE": "1"}, cwd=release,
                    stdout=log, stderr=log, start_new_session=True)
                log.close()
                children.append(process)
                wait_health(port, process)
            smoke(18002)
        finally:
            for process in reversed(children):
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGTERM)
                    try:
                        process.wait(timeout=12)
                    except subprocess.TimeoutExpired:
                        os.killpg(process.pid, signal.SIGKILL)
                        process.wait(timeout=5)

    def configure_ai(self, stdin):
        require(self.state.get("phase") in {"prepared", "rolled-back"}, "Preparar la release antes de configurar IA.")
        if stdin:
            raw = sys.stdin.buffer.read(4097)
            require(len(raw) <= 4096, "Entrada demasiado grande.")
            data = json.loads(raw.decode("utf-8-sig"))
            require(isinstance(data, dict), "Se requiere un objeto JSON de configuracion.")
            key, model = data.get("apiKey"), data.get("model")
        else:
            require(sys.stdin.isatty(), "Usar una terminal propia o --stdin.")
            key = getpass.getpass("Clave Gemini (oculta): ").strip()
            model = "gemini-3.5-flash-lite"
        require(isinstance(key, str) and 16 <= len(key) <= 512 and not any(c.isspace() for c in key), "Formato de clave invalido.")
        require(isinstance(model, str) and re.fullmatch(r"gemini-[a-z0-9][a-z0-9._-]{1,100}", model), "Modelo no valido.")
        path = Path(self.state["pending"]) / "web.env"
        values = read_env(path)
        values.update(GEMINI_API_KEY=key, DISPENSALUD_AI_MODEL=model, DISPENSALUD_AI_ENABLED="1")
        write_env(path, values)
        print("IA configurada en el entorno pendiente root-only. Clave no mostrada. No se hizo inferencia.")

    def configure_devices(self, credentials):
        require(self.state.get("phase") == "prepared", "Preparar la nueva release antes de configurar el pastillero.")
        require(credentials is not None and credentials.is_file() and not credentials.is_symlink(), "Indicar un archivo privado regular con --credentials.")
        require(credentials.resolve().parent == CFG.resolve(), "La identidad debe estar en /etc/dispensalud-web, fuera del sitio publico.")
        if os.name != "nt":
            require(credentials.stat().st_mode & 0o007 == 0, "La identidad no puede ser legible por otros usuarios.")
        identity = json.loads(credentials.read_text(encoding="utf-8-sig"))
        require(identity.get("type") == "service_account" and identity.get("project_id") == "dispensalud-130f5",
                "Se requiere una identidad de servicio del proyecto Firebase vigente.")
        path = Path(self.state["pending"]) / "web.env"
        values = read_env(path)
        values.update(DISPENSALUD_DEVICES_ENABLED="1", GOOGLE_APPLICATION_CREDENTIALS=credentials.resolve().as_posix())
        release = Path(self.state["release"])
        self.owned_run("Comprobar lectura privada de Firestore", [release / ".venv/bin/python",
            release / "web/manage.py", "check_devices"], values)
        write_env(path, values)
        print("PASTILLERO CONFIGURADO: lectura Firestore comprobada; entorno pendiente guardado. Falta activar y probar escritura/ESP32.")

    def switch(self, target):
        require(target.is_dir() and target.is_relative_to(BASE / "releases"), "Destino current no permitido.")
        self.current()
        temporary = BASE / (".current-" + secrets.token_hex(6))
        temporary.symlink_to(target)
        os.replace(temporary, BASE / "current")

    def publish_apk(self, source, expected):
        require(self.state.get("phase") in {"prepared", "active", "rolled-back"}, "Preparar la release antes del APK.")
        require(re.fullmatch(r"[a-f0-9]{64}", expected or ""), "SHA-256 del APK invalido.")
        require(source.is_file() and not source.is_symlink(), "Se requiere un APK regular.")
        with source.open("rb") as stream:
            raw = stream.read(150 * 1024 * 1024 + 1)
        require(len(raw) <= 150 * 1024 * 1024 and hashlib.sha256(raw).hexdigest() == expected, "Hash o tamano del APK incorrecto.")
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                require({"AndroidManifest.xml", "classes.dex"} <= set(archive.namelist()), "El archivo no tiene estructura APK.")
        except zipfile.BadZipFile as error:
            raise UpdateError("El archivo no es un APK valido.") from error
        release = Path(self.state["release"])
        require(release == BASE / "releases" / ("cps-ai-" + self.state["sha256"][:12]), "Release del APK no reconocida.")
        directory = release / "web/staticfiles/portal/downloads"
        for parent in [release, release / "web", release / "web/staticfiles", directory.parent]:
            require(parent.is_dir() and not parent.is_symlink(), "No publicar APK fuera de estaticos preparados.")
        require(not directory.is_symlink(), "No publicar APK a traves de enlaces.")
        filename = "dispensalud-" + expected[:12] + ".apk"
        target = directory / filename
        require(not target.is_symlink(), "Destino APK no permitido.")
        url = "https://www.dispensalud.site/static/portal/downloads/" + filename
        if self.state["phase"] == "active":
            require(self.state.get("androidApk", {}).get("sha256") == expected and target.is_file() and digest(target) == expected,
                    "Un APK diferente requiere una release preparada nueva.")
        else:
            directory.mkdir(mode=0o755, parents=True, exist_ok=True)
            directory.chmod(0o755)
            if target.exists():
                require(target.is_file() and digest(target) == expected, "El APK de destino cambio.")
            else:
                with target.open("xb") as stream:
                    stream.write(raw)
                target.chmod(0o644)
            self.state["androidApk"] = {"sha256": expected, "url": url}
            self.save()
        print("APK listo para descarga HTTPS al activar: " + url)

    def activate(self):
        if self.state.get("phase") == "active":
            require(str(self.current()) == self.state["release"], "El registro activo no coincide con current.")
            smoke(8002)
            print("ACTIVA: esta version ya esta funcionando; no se repite la activacion.")
            return
        require(self.state.get("phase") in {"prepared", "rolled-back"}, "Se requiere una release preparada.")
        self.check_units()
        self.check_ports()
        require(str(self.current()) == self.state["previous"], "La release activa cambio desde la preparacion.")
        require(digest(CFG / "web.env") == self.state["previousEnvSha256"], "El entorno activo cambio; conservar esos cambios antes de continuar.")
        release, pending = Path(self.state["release"]), Path(self.state["pending"])
        require(all(digest(release / "deploy/integrated" / n) == d for n, d in self.state.get("installerFiles", {}).items())
                and bool(self.state.get("installerFiles")), "El instalador o las unidades preparadas cambiaron.")
        values = read_env(pending / "web.env")
        require(candidate_environment(values) == values, "Revisar el entorno pendiente antes de activar.")
        require(values["DJANGO_SECRET_KEY"] == read_env(CFG / "web.env")["DJANGO_SECRET_KEY"], "La clave Django debe conservarse.")
        key = values.get("GEMINI_API_KEY", "")
        require(values.get("DISPENSALUD_AI_ENABLED") == "1" and 16 <= len(key) <= 512 and not any(c.isspace() for c in key),
                "Configurar Gemini antes de activar.")
        self.state["previousActive"] = {u: self.property(u, "ActiveState") == "active" for u in UNITS}
        self.state["previousEnabled"] = {u: subprocess.run(["systemctl", "is-enabled", u + ".service"], capture_output=True, text=True).stdout.strip() for u in UNITS}
        backup = BASE / "backups" / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + self.state["sha256"][:12] + "-" + secrets.token_hex(3))
        backup.mkdir(mode=0o700, parents=True)
        self.state.update(backup=str(backup), phase="activating", backupReady=False)
        self.save()
        try:
            for unit in reversed(UNITS):
                if (SYSTEMD / (unit + ".service")).exists():
                    self.run("Detener " + unit, ["systemctl", "stop", unit + ".service"])
            for path in [CFG / "web.env", CFG / "portal.env", CFG / "supervision.env", *[SYSTEMD / (u + ".service") for u in UNITS]]:
                if path.exists():
                    shutil.copy2(path, backup / path.name)
            with tarfile.open(backup / "shared.tar.gz", "w:gz", dereference=False) as bundle:
                bundle.add(BASE / "shared", arcname="shared")
            self.state["backupReady"] = True
            self.save()
            self.owned_run("Aplicar migraciones con respaldo completo", [release / ".venv/bin/python", release / "web/manage.py", "migrate", "--noinput"], values)
            for name in ["web.env", "portal.env", "supervision.env"]:
                private_write(CFG / name, (pending / name).read_text())
            for unit in UNITS:
                path = SYSTEMD / (unit + ".service")
                private_write(path, (release / "deploy/integrated" / path.name).read_text())
                path.chmod(0o644)
            self.switch(release)
            self.run("Recargar solo definiciones systemd", ["systemctl", "daemon-reload"])
            for unit, port in zip(UNITS, [8092, 8091, 8002]):
                self.run("Arrancar " + unit, ["systemctl", "start", unit + ".service"])
                wait_health(port)
            smoke(8002)
            if self.state.get("androidApk"):
                filename = "dispensalud-" + self.state["androidApk"]["sha256"][:12] + ".apk"
                apk = release / "web/staticfiles/portal/downloads" / filename
                require(apk.is_file() and not apk.is_symlink() and digest(apk) == self.state["androidApk"]["sha256"], "El APK preparado cambio.")
                status, body = http_status(8002, "/static/portal/downloads/" + filename)
                require(status == 200 and body[:2] == b"PK", "La descarga HTTP del APK no responde.")
            self.run("Habilitar arranque de los tres servicios", ["systemctl", "enable", *[u + ".service" for u in UNITS]])
            self.state["phase"] = "active"
            self.save()
            print("ACTIVA: salud y rutas HTTP locales correctas. Falta comprobacion publica HTTPS y Android.")
        except Exception:
            if self.state.get("backupReady"):
                self.rollback(automatic=True)
            else:
                for unit in UNITS:
                    if self.state["previousActive"].get(unit):
                        self.run("Restaurar servicio anterior " + unit, ["systemctl", "start", unit + ".service"], check=False)
                self.state["phase"] = "prepared"
                self.save()
            raise

    def rollback(self, automatic=False):
        require(self.state.get("backupReady"), "No hay respaldo de activacion.")
        require(str(self.current()) in {self.state["release"], self.state["previous"]}, "current cambio fuera de este despliegue.")
        backup = Path(self.state["backup"])
        require(backup.is_relative_to(BASE / "backups") and backup.is_dir(), "Respaldo no reconocido.")
        for unit in reversed(UNITS):
            self.run("Detener durante reversion " + unit, ["systemctl", "stop", unit + ".service"], check=False)
        for path in [CFG / "web.env", CFG / "portal.env", CFG / "supervision.env", *[SYSTEMD / (u + ".service") for u in UNITS]]:
            old = backup / path.name
            if old.exists():
                private_write(path, old.read_text())
                if path.suffix == ".service":
                    path.chmod(0o644)
            elif path.exists():
                if path.suffix == ".service":
                    self.run("Retirar habilitacion nueva " + path.stem, ["systemctl", "disable", path.name], check=False)
                path.unlink()
        self.switch(Path(self.state["previous"]))
        self.run("Recargar unidades restauradas", ["systemctl", "daemon-reload"])
        for unit in UNITS:
            if self.state.get("previousEnabled", {}).get(unit) == "enabled":
                self.run("Restaurar habilitacion " + unit, ["systemctl", "enable", unit + ".service"], check=False)
            elif self.state.get("previousEnabled", {}).get(unit) == "disabled" and (SYSTEMD / (unit + ".service")).exists():
                self.run("Restaurar estado deshabilitado " + unit, ["systemctl", "disable", unit + ".service"], check=False)
            if self.state.get("previousActive", {}).get(unit):
                self.run("Arrancar version anterior " + unit, ["systemctl", "start", unit + ".service"])
        wait_health(8002)
        # Inventory migration is additive; never overwrite new user data blindly.
        self.state["phase"] = "rolled-back"
        self.save()
        print("REVERTIDA: version/unidades/entorno anteriores restaurados. Datos y tablas nuevas conservados; respaldo privado disponible.")

    def status(self):
        summary = {k: v for k, v in self.state.items() if k in {"phase", "release", "previous", "sha256", "backup", "androidApk"}}
        summary.update(current=str(self.current()), record=self.state_path.name)
        print(json.dumps(summary, indent=2))
        for unit in UNITS:
            subprocess.run(["systemctl", "show", unit + ".service", "-p", "ActiveState", "-p", "MemoryCurrent", "-p", "MemoryPeak"])

    def diagnostics(self):
        values = []
        for path in [*CFG.glob("*.env"), *CFG.glob("pending-*/*.env")]:
            for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                key, separator, value = line.strip().partition("=")
                if separator and re.search("SECRET|TOKEN|PASSWORD|KEY|URL|DSN", key):
                    values.append(value.strip().strip("'\""))
        if self.log.is_file():
            tail = "\n".join(self.log.read_text(encoding="utf-8", errors="replace").splitlines()[-90:])
            print("Diagnostico filtrado del instalador:")
            print(redact_log(tail, values))
        print("Propietario del Python del sistema:", Path(sys.executable).resolve().stat().st_uid)

    def create_admin(self):
        require(self.state.get("phase") == "active" and sys.stdin.isatty(), "Ejecutar en una terminal Ubuntu despues de activar.")
        values = read_env(CFG / "web.env")
        release = self.current()
        result = subprocess.run(["/usr/sbin/runuser", "-u", "dispensalud-web", "--",
            str(release / ".venv/bin/python"), str(release / "web/manage.py"), "createsuperuser"],
            env={**os.environ, **values}, cwd=release / "web")
        require(result.returncode == 0, "No se completo la creacion interactiva del administrador.")


@contextmanager
def deploy_lock():
    import fcntl
    with (CFG / "integrated-update.lock").open("a") as lock:
        os.chmod(CFG / "integrated-update.lock", 0o600)
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["preparar", "configurar-ia", "configurar-equipo", "activar", "estado", "revertir", "crear-admin", "diagnostico", "publicar-apk"])
    parser.add_argument("--archive", type=Path, default=Path("/home/ubuntu/dispensalud-local.tar.gz"))
    parser.add_argument("--sha256")
    parser.add_argument("--deployment", help="SHA-256 del paquete: conserva un registro independiente por actualizacion.")
    parser.add_argument("--stdin", action="store_true")
    parser.add_argument("--apk", type=Path)
    parser.add_argument("--apk-sha256")
    parser.add_argument("--credentials", type=Path)
    args = parser.parse_args()
    try:
        with deploy_lock():
            installer = Installer(args.deployment)
            if args.action == "preparar":
                installer.prepare(args.archive.absolute(), args.sha256)
            elif args.action == "configurar-ia":
                installer.configure_ai(args.stdin)
            elif args.action == "configurar-equipo":
                installer.configure_devices(args.credentials)
            elif args.action == "publicar-apk":
                require(args.apk is not None, "Indicar --apk.")
                installer.publish_apk(args.apk, args.apk_sha256)
            else:
                {"activar": installer.activate, "estado": installer.status, "revertir": installer.rollback,
                 "crear-admin": installer.create_admin, "diagnostico": installer.diagnostics}[args.action]()
        return 0
    except (UpdateError, OSError, ValueError, KeyError, TypeError, tarfile.TarError) as error:
        # Configuration/provider values are never included in this diagnostic.
        message = str(error) if isinstance(error, UpdateError) else type(error).__name__
        print("DETENIDO: " + message, file=sys.stderr)
        if "installer" in locals() and args.action == "preparar":
            try:
                installer.diagnostics()
            except (OSError, ValueError):
                print("Diagnostico no disponible; conservar el log privado en el servidor.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
