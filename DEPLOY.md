# Despliegue de la arquitectura integrada

Actualizado el 23/11/2026. **Aplicación desplegada por el propietario en AWS.**
Release activa: cps-ai-ccd60dd95afc. Nginx, Django y los dos servicios Spring están
activos; salud pública status ok. Antigravity verificó el recorrido Android/IA
contra HTTPS. Jenkins, Sonar y el agente CI están instalados y conectados.
Faltan publicación Git, pipeline/análisis remoto, medición en carga y webhook real.
El informe/PPT/videos se preparan después del cierre funcional. Las operaciones
remotas las ejecuta el propietario; el asistente no realiza comandos SSH.

Continuación manual con preparación, claves por SSH y reversión:
[guía operativa integrada](deploy/integrated/README.md).

**Ampliación confirmada por el propietario:** Ubuntu muestra 7,6 GiB de RAM
(6,8 GiB disponibles), volumen NVMe de 50 GiB, raíz ext4 de 48,9 GiB y 43 GiB
libres en el inventario posterior a la ampliación. La raíz ya está extendida;
no requiere growpart/resize2fs adicional. Se conservó un respaldo antes de activar
la nueva release. El agente CI usa un archivo ext4 separado de 10 GiB y el conjunto
de herramientas de calidad tiene límite agregado de 5,5 GiB. Ver
[runtime CI](deploy/ci-agent/README.md) y build/ci/aws-ci-connected.json.

## Historial de preflight y dimensionamiento · 22/11/2026

Los párrafos de esta sección registran el inventario y propuestas anteriores a la
ampliación y activación. La configuración vigente está al inicio de esta guía;
no repetir paradas, snapshots ni ampliaciones por los pendientes históricos.

El propietario ejecuta manualmente la subida y los cambios en AWS. El paquete
de 93 archivos fue subido a `/home/ubuntu` y su SHA-256 pasó (`OK`). El agente
no se conectó por SSH ni cambió el servidor. Datos recibidos de su terminal:

- Ubuntu 26.04 LTS x86_64, Python 3.14.4; Java no instalado.
- RAM visible 908 MiB, disponible 250 MiB y swap 0. Disco raíz 6,7 GiB,
  libres 1,8 GiB.
- Sigue activa la release `3239f500b19ab39a94d037fab4b85729ae04886a`.
- Unidad `dispensalud-web.service`: usuario/grupo `dispensalud-web`, directorio
  `current/web`, memoria actual 78364672 bytes y límite 201326592 bytes (192 MiB).
- Gunicorn escucha en loopback 8002; los puertos 8091/8092 no aparecen ocupados.
- Nginx pasó `-t`; aviso de OCSP stapling ignorado para el certificado existente.

El siguiente paso es dimensionar recursos antes de instalar/activar los dos
servicios Java. Propuesta inicial para la aplicación: 4 GiB de RAM x86_64 y
20 GiB de disco, comprobando consumo real después; no es una garantía de capacidad
bajo cualquier carga. Mantener Jenkins/SonarQube en el host de calidad separado.
La RAM actual no ofrece margen razonable para añadir ambos procesos Spring a los
servicios existentes sin riesgo de agotamiento. No usar swap como sustituto de
ese dimensionamiento ni eliminar datos para hacer caber la nueva arquitectura.

El propietario confirmó luego `t3.micro`, IP elástica `3.139.210.116`, cuenta
nueva con créditos y un horizonte académico de dos semanas. Prefiere una única
instancia y hará manualmente las operaciones. La alternativa evaluada es
`m7i-flex.large` (x86_64, 2 vCPU, 8 GiB), elegible según la documentación del
Free Tier nuevo, comprobando disponibilidad y condiciones en su consola antes
de cambiar recursos. No se aprobó ni ejecutó una conversión a Paid plan.

Para este escenario académico se puede evaluar compartir host entre aplicación
y herramientas de calidad, con CI aislado en contenedor, un solo build a la vez
y arranque controlado de SonarQube después de las suites más pesadas. El runner
actual de integración usa 8002/8091/8092: no ejecutarlo directamente en el host
de producción porque colisionaría con sus puertos. Debe aislarse la red y los
datos del agente antes de habilitar el job. Comprobar RAM/CPU bajo carga; 8 GiB
no garantiza ejecutar todas las herramientas simultáneamente. La recomendación
de hosts separados de los apartados siguientes queda como alternativa general,
no como requisito del curso ni como única opción de despliegue.

La comparación económica regional se guardó en los archivos privados de
`build/ci`, sin versionar saldo de créditos ni datos de facturación personales.
Región confirmada por IMDS: `us-east-2`. El propietario mostró un único disco
EBS/NVMe de 8 GiB: raíz ext4 `/dev/nvme0n1p1` (6,9 GiB), `/boot` en p13,
partición p14 y EFI en p15. No formatear ni eliminar esas particiones de arranque.
Para el escenario de calidad en el mismo host, la propuesta de volumen es 50 GiB
gp3 con rendimiento base, antes de instalar herramientas pesadas. Revisar tamaño,
dispositivo y filesystem tras el arranque; extender raíz solo si hace falta.

Falta comprobar disponibilidad/plan en consola y tomar snapshot privado de la
raíz con la instancia detenida antes de cambiar recursos. El cambio exige parada:
interrumpe los servicios de esa instancia y puede cambiar la IPv4 pública cuando
no es elástica. La ampliación del volumen requiere snapshot previo y revisar
`lsblk`/`findmnt` para usar el dispositivo y filesystem reales; no asumir nombres.

Referencias: [cambio de tipo EC2](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/change-instance-type-of-ebs-backed-instance.html),
[volumen y filesystem](https://docs.aws.amazon.com/ebs/latest/userguide/recognize-expanded-volume-linux.html)
y [requisitos SonarQube](https://docs.sonarsource.com/sonarqube-community-build/server-installation/server-host-requirements).

## Arquitectura que debe desplegarse

Nginx/HTTPS → Django/Gunicorn (páginas, fotos privadas, API DRF/inventario) y
proxy interno a Spring MVC `portal` → servicio `supervision`. Firebase existente
mantiene Authentication/Firestore. Android comparte esos datos y fotos; el
inventario manual se almacena en Django, no en el stock de un dispensador físico.
Spring no sustituye Firebase. No se añaden Supabase, firmware ni IA ficticia.

La receta histórica `deploy/release/prepare_release.py` no cubre esta ampliación
(omite inventario y sus dependencias). No utilizarla como paquete de esta versión.
`scripts/ci.py package` empaqueta los módulos ampliados y sus JAR con manifiesto
y checksum, sin `.env`, bases, fotografías, cachés ni claves. Es un artefacto para
revisión, no un instalador automático ni una release ya publicada.

## 1. Compilar y verificar en el equipo de desarrollo

Python 3.13, Node 24 LTS, Maven 3.9+, JDK 21/25; target Spring Java 17.

```powershell
web/.venv/Scripts/python.exe -m pip install -r web/requirements-ci.txt
cd web
npm ci
npx playwright install chromium
cd ..
web/.venv/Scripts/python.exe scripts/ci.py all
web/.venv/Scripts/python.exe scripts/quality_local.py scan
```

El último comando requiere SonarQube local inicializado según la
[guía Lab 14](docs/GUIA_LAB14_SONARQUBE_EC2.md). Revisar resultados, deuda y gate.
Conservar `build/ci/package/dispensalud-local.tar.gz` y su `.sha256`. Antes de una
entrega definitiva, revisar y guardar cambios en Git desde cuentas reales y
regenerar el paquete desde la versión exacta. No usar un manifiesto con
`worktreeDirty=true` como evidencia de una release reproducible de un commit.

## 2. Preparar un servidor Linux autorizado

Planificar recursos para Django + dos JVM y BD local; medir la carga y no asumir
que la RAM de la entrega antigua alcanza. En la EC2 académica actual,
Jenkins/SonarQube usan contenedores limitados y el agente CI tiene red y datos
aislados; un host de calidad separado es una alternativa general.
Instalar JDK 21, Python 3.13 con venv, Nginx, CA y Certbot; Node/Maven
solo se necesitan si se compila en el servidor. No reemplazar el Python del SO.
Mantener los servicios y subdominios existentes de otros cursos.

Para una **instalación nueva**, crear el usuario de servicio `dispensalud-web`,
`/srv/dispensalud-web/releases`, `/srv/dispensalud-web/shared` y
`/etc/dispensalud-web`. Para una actualización conservar usuario, claves, hosts,
datos y las unidades anteriores. Respaldar antes de migrar inventario.

Verificar el SHA-256 recibido y revisar `tar -tzf dispensalud-local.tar.gz`.
Extraer bajo una release NUEVA, nunca encima de `shared` ni de la versión activa:

```bash
sha256sum -c dispensalud-local.tar.gz.sha256
sudo -u dispensalud-web mkdir /srv/dispensalud-web/releases/RELEASE_REVISADA
sudo -u dispensalud-web tar -xzf dispensalud-local.tar.gz -C /srv/dispensalud-web/releases/RELEASE_REVISADA
cd /srv/dispensalud-web/releases/RELEASE_REVISADA
sudo -u dispensalud-web python3.13 -m venv web/.venv
sudo -u dispensalud-web web/.venv/bin/python -m pip install -r web/requirements.txt
```

Los paquetes fijados constan en `web/requirements.txt`; la compatibilidad del
Linux/Python elegido debe verificarse en staging. La prueba Windows no acredita
por sí sola Gunicorn, systemd, HTTPS ni un despliegue Linux.

## 3. Variables y persistencia

Tomar `.env.example` como plantilla para `/etc/dispensalud-web/web.env`.
No se carga automáticamente en desarrollo. systemd debe leerlo con
`EnvironmentFile=/etc/dispensalud-web/web.env`. Restringir propietario/permisos.

- `DJANGO_DEBUG=0`, clave Django estable, hosts/CSRF exactos y proxy HTTPS.
- `DJANGO_DATA_DIR=/srv/dispensalud-web/shared`: conserva SQLite e índice/archivos
  privados de fotos entre releases. Respaldar de forma coherente con el servicio
  detenido; no copiar solo una BD mientras existen escrituras/WAL.
- Django usa SQLite en este modo. Las migraciones crean inventario y tablas de
  autenticación; Firestore mantiene pacientes/tratamientos/dosis/alertas por UID.
- `DISPENSALUD_SPRING_URL=http://127.0.0.1:8091` y supervisión en `127.0.0.1:8092`.
  Compartir un token de supervisión aleatorio entre ambos procesos Java.
- Configuración pública Firebase del proyecto existente; no usar cuentas Admin.
- IA de recetas: clave Gemini únicamente en el EnvironmentFile del servidor,
  `DISPENSALUD_AI_LOCAL_CONFIG=0`; ver [configuración y prueba real](docs/IA_RECETAS_BACKEND.md).
  Mantener deshabilitada hasta verificar proveedor y condiciones para los datos.
- Emuladores desactivados, sin `FIRESTORE_EMULATOR_HOST`,
  `FIREBASE_AUTH_EMULATOR_HOST` ni perfil `course-emulator` en producción.
- CORS vacío si React/API se sirven desde el mismo origen. La administración
  usa cuentas Django staff y permisos propios; el API utiliza Bearer Firebase.

Ejecutar, bajo el usuario/env de servicio, antes de activar la nueva release:

```bash
web/.venv/bin/python web/manage.py check --deploy
web/.venv/bin/python web/manage.py migrate --noinput
web/.venv/bin/python web/manage.py collectstatic --noinput
```

Estos comandos requieren el entorno anterior cargado; no ejecutarlos con DEBUG
por defecto ni con una ruta de datos temporal. Si se necesita una cuenta staff,
usar `manage.py createsuperuser` de forma interactiva. Nunca usar el seeder demo
ni fijar credenciales en scripts para un servidor real.

## 4. Servicios y Nginx

Crear/revisar unidades systemd bajo el usuario limitado y EnvironmentFile común:

| Servicio | WorkingDirectory | ExecStart |
|---|---|---|
| Supervisión | release actual | `/usr/bin/java -jar spring/supervision/target/supervision-1.0.0-SNAPSHOT.jar` |
| Gestión MVC | release actual | `/usr/bin/java -jar spring/portal/target/portal-1.0.0-SNAPSHOT.jar` |
| Web | `release/web` | `.venv/bin/gunicorn config.wsgi:application --bind 127.0.0.1:8002 --workers 1 --timeout 60` |

En las unidades, resolver `ExecStart` con **rutas absolutas** bajo
`/srv/dispensalud-web/current`, añadir reinicio controlado y límites de memoria
comprobados en staging. No usar `runserver`, el lanzador de desarrollo o DEBUG.
La caída de supervisión no debe detener la web ni borrar borradores.

Configurar exclusivamente el bloque Nginx del host autorizado. En `location /`:

```nginx
proxy_pass http://127.0.0.1:8002;
proxy_set_header Host $host;
proxy_set_header X-Forwarded-Proto $scheme;
proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
client_max_body_size 3m;
```

No publicar 8091/8092 ni crear un alias público de `shared/private-photos`.
Verificar DNS, certificado/renovación Certbot, `nginx -t`, HTTPS y los dominios
permitidos en Firebase Auth. No alterar reglas Firestore como parte de desplegar.

## 5. Activación y reversión posterior

Con respaldo y ventana acordada, detener solo las unidades de DispenSalud,
activar el enlace `current` hacia la release revisada, arrancar supervisión,
gestión y web, y revisar logs/consumo. Conservar la release anterior y el respaldo
de BD. Una migración incompatible requiere su plan de reversión; cambiar solo
el enlace no revierte automáticamente una migración.

Comprobar `/salud/`, inicio de sesión, pacientes con Spring, tratamientos,
registro manual/historial, fotos privadas web↔Android, inventario y administración
con otra cuenta. Comprobar aislamiento, reintento y reinicio/persistencia.
Solo tras esas verificaciones se puede declarar desplegada esta arquitectura.

## Android y exposición

Android se compila y verifica por Antigravity desde su proyecto independiente:
`gradlew.bat testDebugUnitTest lintDebug assembleDebug` y pruebas instrumentadas.
El cliente IA ya está implementado; clave local y llamada real al proveedor
verificadas. El recorrido local se comprobó en `b6a7f6d`. Antigravity actualizó
después el APK a https://www.dispensalud.site, quitó los túneles adb reverse y
comprobó extracción real, revisión humana, guardado, sincronización y reapertura.
Se contrastaron APK, configuración y capturas. Ver
[evidencia Android local y HTTPS](docs/VALIDACION_ANDROID_IA_LOCAL.md)
y [estado Android](docs/ANTIGRAVITY_ANDROID_CIERRE.md)
y [backend de recetas](docs/IA_RECETAS_BACKEND.md).
Un APK debug no acredita una release Play Store. La exposición exige video narrado
móvil de 3–5 minutos y los perfiles web/admin, README y evidencias reales del equipo.
