# Jenkins y SonarQube en la EC2 existente

El propietario ejecuta los pasos remotos. Esta fase conserva la aplicación activa
y los servicios de otros cursos. No cambia Nginx, certificados, reglas AWS ni DNS.
El kit no contiene credenciales; crea claves nuevas en la EC2.

## Alcance y recursos

Jenkins LTS/JDK 21, SonarQube Community Build y PostgreSQL están fijados por digest.
Las versiones de plugins Jenkins están fijadas en jenkins-plugins.txt. El servidor
comparte una m7i-flex.large/8 GiB, gp3/50 GiB. Se limita SonarQube a 4 GiB, Jenkins
a 768 MiB y PostgreSQL a 384 MiB, con límites de CPU/PID/swap y rotación de logs.
Esos límites no prueban que el pipeline completo quepa simultáneamente: falta el
agente y medir sus builds. No ejecutar builds en el controlador.

Los volúmenes propios de Docker conservan PostgreSQL, Sonar y Jenkins. No se
montan shared, claves AWS, configuración Gemini, código Android, ni socket Docker.
La base está en una red interna sin puerto publicado. Las interfaces web solo
escuchan en loopback 8080/9000. El aislamiento de red adicional del futuro agente
CI se configura antes de permitirle ejecutar código de ramas.

El asistente inicial de Jenkins sigue habilitado y el controlador tiene cero
ejecutores. No se reutiliza la cuenta dispensalud-local. El instalador cambia la
contraseña Sonar admin/admin por una aleatoria privada y conserva su valor para
reintentos. El asistente Jenkins creará la cuenta del propietario.

## Validación del kit

La prueba local real arrancó Jenkins 2.580.2, SonarQube 26.11.0.134175 y PostgreSQL,
con login Jenkins accesible y estado Sonar UP. Se comprobó cero ejecutores,
renovación y reutilización de la contraseña Sonar, rechazo de admin/admin,
volúmenes propios, puertos loopback y límites Docker efectivos. Evidencia ignorada:
build/ci/quality-ec2-validation/validation.json. El registro inicial mostró
aproximadamente 144 MiB de PostgreSQL, 460 MiB de Jenkins y 2,27 GiB de Sonar;
no representa un análisis ni un build, y no dimensiona por sí solo el agente.
Las pruebas de utilidades/despliegue complementan este arranque con manifiestos,
protección de credenciales, reintentos y rechazo de fuentes/puertos ajenos.
El propietario después ejecutó el instalador raíz completo en AWS: CALIDAD LISTA,
phase ready y los tres contenedores running, manteniendo cuatro servicios de
aplicación/Nginx active y salud status ok. Evidencia ignorada:
build/ci/aws-quality-ready.json. El propietario completó después el asistente y
conectó el nodo dispensalud-ci con el kit CI; faltan SCM, análisis y webhook. Todavía
no se ha ejecutado el pipeline remoto.

## Preparación local y ejecución manual

El kit preparado está en build/ci/quality-package. Para reconstruirlo:

    D:\dispensalud-web\web\.venv\Scripts\python.exe D:\dispensalud-web\scripts\build_quality_bundle.py

Desde PowerShell de Windows, el propietario ejecuta:

    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "D:\dispensalud-web\scripts\Aws-Calidad.ps1" -Paso Preparar

Sube solo el kit y checksum por PuTTY/PSCP, usando IP elástica y PPK existentes.
El servidor comprueba SHA-256 y manifiesto, instala fuentes root-only bajo
/opt/dispensalud-quality y configura el entorno privado en /etc/dispensalud-quality.
Rechaza puertos ajenos y otra versión de fuentes ya instalada. Conserva los
secretos en reintentos. Descarga las imágenes, construye Jenkins y arranca su
proyecto Compose. Comprueba salud y muestra consumo y estado sin claves; verifica
también los cuatro servicios de aplicación/Nginx y la salud pública de DispenSalud.

Un fallo muestra diagnóstico filtrado. No publicar logs Docker sin filtrar:
Jenkins imprime su clave inicial al arrancar. Diagnóstico y estado seguros:

    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "D:\dispensalud-web\scripts\Aws-Calidad.ps1" -Paso Diagnostico
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "D:\dispensalud-web\scripts\Aws-Calidad.ps1" -Paso Estado

## Acceso desde Windows

En una terminal adicional mantener abierto el túnel:

    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "D:\dispensalud-web\scripts\Aws-Calidad.ps1" -Paso Tunel

Abrir Jenkins http://127.0.0.1:18080 y SonarQube http://127.0.0.1:19000.
Si otro programa ocupa un puerto local, detener ese túnel y revisar antes de
cambiar enlaces. No interpretar estas URLs como servicios de esta PC: son los
servidores AWS a través del canal SSH. No hay webhook público en esta fase.

En otra PowerShell recuperar accesos sin imprimirlos:

    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "D:\dispensalud-web\scripts\Aws-Calidad.ps1" -Paso Accesos
    notepad "D:\dispensalud-web\data\aws-quality-private\access.json"

El archivo está ignorado y protegido con ACL para propietario y SYSTEM. No enviar
su contenido al chat, capturas, Git ni informes. jenkinsInitialPassword desbloquea
el asistente: crear después la cuenta propia. Para Sonar, usuario admin y
sonarAdminPassword. Las credenciales AWS no se copian al contenedor ni al kit.

En Instance Configuration, la URL inicial del acceso actual es
http://127.0.0.1:18080/ mediante el túnel. Guardar y finalizar el asistente.
Esta dirección es provisional; antes de configurar enlaces compartidos y webhook,
actualizar Jenkins URL a su origen HTTPS revisado. La URL interna del futuro
agente se configura según su red, no copiando el loopback de Windows.

## Siguiente fase y evidencias

El asistente ya fue finalizado por el propietario y dispensalud-ci está conectado.
El propietario ejecutó [el kit CI](../ci-agent/README.md) mediante
scripts/Aws-CI.ps1, con phase connected y salud pública status ok. Usar ese wrapper para conservar el
overlay, límite de memoria agregado y almacenamiento propio. El preparador
inicial de calidad se bloquea cuando existe el estado de CI; Tunel/Accesos
mantienen su uso. El Compose base y sus volúmenes se conservan.

Faltan publicar la rama Git real, crear credencial SCM de lectura,
token Sonar limitado al proyecto, job from SCM,
acceso webhook HTTPS revisado y entrega GitHub real que genere un build del mismo
commit. El agente debe usar una URL Sonar accesible desde su red; localhost del
agente no representa al host ni a otro contenedor. El Jenkinsfile usa
http://ci-gateway:9000 desde la red privada preparada.

Guardar versiones, métricas, memoria en carga, gate y reportes de ejecución real.
Arrancar los servidores no acredita Labs 13/14 ni el cierre completo de cursos.

Referencias: [Jenkins Docker](https://www.jenkins.io/doc/book/installing/docker/),
[Sonar Docker](https://docs.sonarsource.com/sonarqube-community-build/server-installation/from-docker-image/set-up-and-start-container),
[recursos Sonar](https://docs.sonarsource.com/sonarqube-community-build/server-installation/server-host-requirements).
