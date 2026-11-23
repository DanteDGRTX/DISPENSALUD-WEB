# Lab 13 — Jenkins y CI

## Validación local preparada

Con Docker Desktop/Engine activo, desde la raíz:

```powershell
web/.venv/Scripts/python.exe scripts/quality_local.py start
web/.venv/Scripts/python.exe scripts/quality_local.py lint
```

Jenkins solo escucha en `127.0.0.1:8080`, con contraseña aleatoria almacenada en
`build/quality/local.env` (ignorado). No comparte socket Docker ni credenciales
AWS. Este controlador tiene cero ejecutores: valida el Jenkinsfile, no simula una
ejecución del pipeline. `build/quality/jenkins-linter.txt` contiene su respuesta.
Las 69 versiones de plugins verificadas localmente quedan fijadas en
`deploy/quality/jenkins-plugins.txt` para reproducir la instalación posterior.

## EC2 actual y restricción de presupuesto · 23/11/2026

El propietario usa una única m7i-flex.large de 8 GiB con raíz gp3 de 50 GiB.
La aplicación ya está activa en esa EC2 y el recorrido móvil HTTPS fue reportado
por Antigravity y contrastado con los artefactos locales. El propietario también
arrancó Jenkins/Sonar/PostgreSQL mediante el kit EC2, completó el asistente y
conectó el agente CI. El pipeline y webhook siguen pendientes. No crear otra instancia ni cambiar de plan
desde esta guía.

El inventario previo debe comprobar memoria libre, Docker, Java, puertos 8080/9000
y parámetros Linux. El agente CI requiere aislamiento de datos y red de producción,
sin montar shared, entornos privados, claves AWS ni socket Docker. Un único
ejecutor y builds serializados son condiciones del diseño; la memoria disponible
debe medirse durante la ejecución antes de declarar viable la concurrencia.

SonarQube documenta 4 GB de RAM para iniciar y 8 GB recomendados en producción;
el presupuesto de memoria debe sumar controlador, agente, base y aplicación.
Ver [requisitos oficiales](https://docs.sonarsource.com/sonarqube-community-build/server-installation/server-host-requirements).

### Inventario recibido y siguiente dependencia

El propietario compartió 6,5 GiB de RAM disponible y 43 GiB de disco libre,
Java 21.0.13.1, puertos 8080/9000/50000 libres y Docker no instalado.
vm.max_map_count=1048576 y fs.file-max=9223372036854775807 ya superan los mínimos
publicados. Los límites nofile/nproc del proceso Sonar deben configurarse además
en sus contenedores. Evidencia ignorada: build/ci/aws-quality-preflight.json.

La instalación manual siguiente usa el repositorio oficial Docker para
Ubuntu Resolute 26.04/amd64, paquetes docker-ce, docker-ce-cli, containerd.io,
docker-buildx-plugin y docker-compose-plugin. No aplicar un upgrade general;
usar apt-get --no-remove para detenerse si el resolvedor pretende retirar
paquetes existentes. NEEDRESTART_MODE=l evita reinicios automáticos por
needrestart. Comprobar Docker/Compose, hello-world y salud de DispenSalud después.
No agregar usuarios de aplicación/CI al grupo docker ni concederles el socket.
Ver [instalación oficial](https://docs.docker.com/engine/install/ubuntu/).

Docker por sí solo no acredita el pipeline. El Compose local y su usuario
dispensalud-local son de validación local; preparar configuración EC2, límites,
credenciales nuevas, agente y acceso antes de iniciar las herramientas remotas.

Docker 29.10.0 y Compose 5.8.0 quedaron instalados por el propietario. Compartió
hello-world correcto y DispenSalud activo/salud ok después de instalarlos.
El kit revisado para el siguiente paso está en
[quality-ec2/README.md](../deploy/quality-ec2/README.md), con subida manual mediante
scripts/Aws-Calidad.ps1. La prueba local de ese kit arrancó los tres contenedores
reales, cambió la contraseña Sonar y verificó cero ejecutores y asistente Jenkins.
Los accesos EC2 se generan nuevos en el servidor; no reutilizar los de pruebas.
El propietario ya ejecutó Preparar: CALIDAD LISTA y tres contenedores running,
manteniendo salud de DispenSalud. Evidencia: build/ci/aws-quality-ready.json.
Continuar con el túnel SSH y el asistente; no presentar el arranque como un build.
El asistente ya está finalizado y el nodo dispensalud-ci creado, inicialmente
desconectado. El runtime preparado está en [ci-agent/README.md](../deploy/ci-agent/README.md),
con upload manual, secreto por SSH stdin, proxy/red aislada, disco CI limitado
y presupuesto agregado. La conexión WebSocket y restricciones se probaron en
Docker local. El propietario ejecutó después Aws-CI.ps1 Preparar y compartió
AGENTE CONECTADO, phase connected, disco CI montado y presupuesto agregado
de 5,5 GiB efectivo. Cuatro servicios de aplicación/Nginx siguieron active y
salud pública status ok. Evidencia: build/ci/aws-ci-connected.json.
El pipeline real, SCM y webhook no quedan acreditados por conectar el cliente.

## Referencia de instalación mediante apt (no ejecutada)

El bloque siguiente era la referencia de una instalación separada. No constituye
el instalador revisado para la EC2 compartida Ubuntu 26.04; adaptar recursos,
escucha privada, agente y acceso HTTPS después del inventario real.
Jenkins se ejecuta con JDK 21/25; los builds del proyecto tienen target Java 17.
En Ubuntu 24.04, configurar el repositorio oficial:

```bash
sudo apt-get update
sudo apt-get install -y fontconfig openjdk-21-jre curl ca-certificates
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://pkg.jenkins.io/debian-stable/jenkins.io-2026.key | sudo tee /etc/apt/keyrings/jenkins-keyring.asc >/dev/null
printf '%s\n' 'deb [signed-by=/etc/apt/keyrings/jenkins-keyring.asc] https://pkg.jenkins.io/debian-stable binary/' | sudo tee /etc/apt/sources.list.d/jenkins.list
sudo apt-get update
sudo apt-get install -y jenkins
sudo systemctl enable --now jenkins
```

Verificar la clave y los comandos con la [guía oficial vigente](https://www.jenkins.io/doc/book/installing/linux/)
antes de ejecutar. Inicializar una cuenta propia, instalar Pipeline, Git, GitHub,
JUnit y Credentials Binding. No copiar la cuenta de pruebas local a producción.

Configurar un agente Linux con etiqueta `dispensalud-ci`, un único ejecutor y:
JDK 21, Maven 3.9+, Python 3.13 con venv, Node 24 LTS, Git y las dependencias Linux
de Chromium (`npx playwright install --with-deps chromium` dentro de `web`).
La versión Python 3.12 del sistema de Ubuntu 24.04 no sustituye Python 3.13 del
proyecto: instalar el runtime 3.13 en el agente sin reemplazar el Python del SO.
Instalar SonarScanner CLI en PATH y verificar `sonar-scanner --version`.

Crear una credencial de lectura del repositorio privado y una credencial Secret
text `dispensalud-sonar` con token de análisis limitado al proyecto. No ponerlas en
Jenkinsfile, URLs, informes o capturas. Configurar un job Pipeline from SCM con la
rama revisada real y Script Path `Jenkinsfile`. No asumir que la rama publicada
actual ya es `main`.

## Webhook posterior

Publicar Jenkins mediante HTTPS en un host de CI autorizado; restringir la interfaz
de administración. El endpoint GitHub es `https://HOST_CI/github-webhook/`, payload
`application/json`, evento push, secreto compartido configurado en ambos extremos.
Si la práctica exige `http://IP:8080/github-webhook/`, usarlo solo en su entorno
académico y no convertirlo automáticamente en la exposición de producción.

El Jenkinsfile incluye `githubPush()`. Tras el push autorizado, comprobar entrega
HTTP satisfactoria en GitHub y un build nuevo del mismo commit en Jenkins. Guardar
commit, hora, entrega webhook, etapas, JUnit y artefacto. `RUN_SONAR=false` sirve
solo para diagnóstico; no acredita Lab 14. Ninguna etapa hace deploy.

El [workflow alternativo](../.github/workflows/spring-course.yml) tiene permisos de
lectura y ejecuta las mismas etapas al hacer push/PR o al lanzarlo manualmente.
Configurar protección de la rama de entrega y revisiones reales después de
publicar; la presencia del YAML no demuestra que GitHub Actions ya haya corrido.
