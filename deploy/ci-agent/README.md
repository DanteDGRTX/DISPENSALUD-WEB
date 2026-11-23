# Agente Jenkins: preparación de herramientas

Estado: runtime instalado en AWS por el propietario el 23/11/2026. El comando
informó AGENTE CONECTADO, phase connected y workspaceMounted true, conservando
cuatro servicios de aplicación/Nginx active y salud pública status ok.
El propietario completó el asistente Jenkins, creó dispensalud-ci y guardó su
secreto mediante entrada oculta en la PC. El controlador permanece sin ejecutores.
No se leyó ni mostró ese secreto durante las pruebas: la validación local usa
otro controlador y otro secreto, generados exclusivamente para esa prueba.

## Imagen y procedencia

Construir solo desde esta carpeta, que tiene un .dockerignore restrictivo:

    docker build -t dispensalud-ci-agent:20261123 deploy/ci-agent

toolchain-lock.json fija los digests de las imágenes oficiales de agente Jenkins,
Python 3.13, Node 24, Maven 3.9/JDK 21 y SonarScanner. Los requisitos Python son
copias verificadas contra web/requirements.txt y requirements-ci.txt. Playwright
1.65.1 y Firebase CLI 15.36.0 coinciden con el lock del frontend. El verificador
scripts/check_ci_config.py detecta cambios de esas dependencias sin sincronizar.

El usuario final es jenkins/UID 1000. Chromium, wheels Python y el JAR Firestore
se descargan al construir la imagen; no se copian cuentas ni cachés de esta PC.
El contexto no incluye .git, data, claves, fotos, .env ni código de producción.
El secreto del nodo nunca debe formar parte de Dockerfile, imagen, Git o argumentos
con su valor: Remoting admite -secret @ruta-de-archivo.

La prueba local usa red none, raíz de solo lectura, tmpfs de prueba, capacidades
eliminadas, no-new-privileges, 2 GiB y una CPU. Comprueba herramientas, SQLite,
criptografía, Chromium y operaciones Auth/Firestore de un proyecto demo ficticio.
La evidencia se conserva ignorada en build/ci/agent-validation. No representa
conexión al controlador ni una ejecución completa de pipeline o Sonar.

Resultado local aprobado: Python 3.13.18, Node 24.22.3, npm 11.19.1,
OpenJDK 21.0.13.1, Maven 3.9.16, Scanner CLI 8.4.0.16527 y Firebase CLI 15.36.0.
Con red deshabilitada y raíz de solo lectura, Chromium cargó una página local,
SQLite/criptografía funcionaron y los emuladores hicieron registro ficticio Auth
y escritura/lectura Firestore. Reporte: build/ci/agent-validation/toolchain-report.json.

## Nodo que crea el propietario en Jenkins

Usar Set up an agent o Manage Jenkins → Nodes → New Node. Nombre dispensalud-ci,
tipo Permanent Agent. Configuración pública de referencia en node-template.json:

| Campo | Valor |
| --- | --- |
| Number of executors | 1 |
| Remote root directory | /home/jenkins/agent |
| Labels | dispensalud-ci |
| Usage | Only build jobs with label expressions matching this node |
| Launch method | Launch agents by connecting it to the controller |
| WebSocket | Activar si se muestra |
| Availability | Keep this agent online as much as possible |

Guardar. Offline es el estado esperado hasta instalar el runtime y conectar el
contenedor. No compartir el secreto o comando que lo contiene en chat/capturas.
La conexión final debe utilizar la dirección accesible desde su propia red,
no el loopback de Windows ni el túnel de la interfaz del propietario.

## Runtime preparado para la EC2 existente

Una sola instancia de 8 GiB exige un ejecutor y límites medidos con el pipeline.
El runtime no monta socket Docker, datos shared, entornos de aplicación ni
credenciales AWS. Usa raíz de solo lectura y un archivo ext4 propio de 10 GiB,
montado en /srv/dispensalud-ci/workspace. Solo inicializa un archivo regular nuevo
de root bajo /var/lib/dispensalud-ci; rechaza discos ajenos, dispositivos de bloque,
enlaces y un sistema de archivos usado/corrupto. Conserva datos en reintentos.
El directorio heredado /home/jenkins/.jenkins se reemplaza por una carpeta vacía
de solo lectura fuera del workspace: se comprobó que no quedan volúmenes anónimos
de escritura que permitan escapar del límite. Los temporales van en tmpfs y su
memoria cuenta dentro del límite del contenedor.

La red es interna y usa gateway_mode_ipv4=isolated, sin dirección del host en ese
bridge. Una pasarela HTTP solo conecta Jenkins/Sonar; Squid permite descargas
públicas y rechaza CIDR privados, metadata EC2 y producción. El agente usa UID/GID
1000, capacidades eliminadas y no-new-privileges. Tiene un ejecutor, 2304 MiB y una
CPU. Jenkins, Sonar, PostgreSQL y CI comparten dispensaludquality.slice con máximo
5632 MiB, MemoryHigh 5120 MiB y CPUQuota 150 %. La aplicación conserva sus propios
servicios y recursos. El instalador exige driver systemd/cgroup v2 y comprueba
procesos dentro del slice y memory.max real después de arrancar.

Se conservan los archivos y volúmenes iniciales de calidad; se aplica un overlay
que reinicia brevemente esas herramientas. Las cuentas, nodo y datos persistidos
no se regeneran. Ante fallo de conexión/salud se detienen solo los servicios CI
nuevos y se restaura el Compose inicial de calidad. El disco CI se conserva,
nunca se restaura una base antigua ni se borran volúmenes automáticamente.

## Ejecución por el propietario

El secreto ya fue guardado con scripts/Store-JenkinsAgentSecret.ps1, en un archivo
ignorado y protegido por ACL bajo data/aws-quality-private. No copiarlo al chat.
Para reconstruir el paquete público, sin leer el secreto ni conectar AWS:

    D:\dispensalud-web\web\.venv\Scripts\python.exe D:\dispensalud-web\scripts\build_ci_agent_bundle.py

Después, PowerShell de Windows:

    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "D:\dispensalud-web\scripts\Aws-CI.ps1" -Paso Preparar

Sube solo fuentes públicas y checksums. Envía el secreto por stdin de SSH cifrado
a un comando fijo, sin su valor en argumentos. El servidor lo guarda privado,
legible solo por el agente mediante su montaje de solo lectura. No queda en imagen
ni en el home de ubuntu. Construye las herramientas, prepara el disco/slice,
valida red antes de conectar y espera Connected por WebSocket. Comprueba salud
de los tres servicios web y que current/EnvironmentFile sigan coincidiendo.
El wrapper comprueba también HTTPS al final. La instancia no se amplía.

Después consultar estado; si falla, conservar diagnóstico filtrado:

    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "D:\dispensalud-web\scripts\Aws-CI.ps1" -Paso Estado
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "D:\dispensalud-web\scripts\Aws-CI.ps1" -Paso Diagnostico

Una vez registrado CI, Aws-Calidad.ps1 Preparar se detiene para conservar el
overlay y los límites. El túnel y la recuperación de accesos siguen funcionando.
No usar Docker logs sin filtrar ni compartir secretos/comandos que los contengan.

## Comprobaciones realizadas y pendientes

Prueba Docker local real: agente conectado por WebSocket, etiqueta correcta y un
ejecutor consultados por API Jenkins; sin volúmenes anónimos, raíz de solo lectura,
montajes restringidos y red privada. Las conexiones directas a internet, producción
y metadata fallaron; el proxy devolvió 403 para destinos privados/producción y
permitió npm, PyPI, Maven y GitHub. npm ping y una descarga Maven real funcionaron.
El Jenkinsfile actualizado pasó el linter Jenkins real. Evidencia ignorada:
build/ci/agent-validation/runtime/runtime-report.json y archivos vecinos.

Una prueba Linux desechable comprobó mkfs del archivo regular de 10 GiB, montaje
loop, permisos y reintento conservando un testigo sin reformatear. Usó archivo
disperso para la prueba local; AWS usa fallocate para reservarlo. systemd-analyze
validó unidades reales, pero la activación systemd y el slice agregado se verifican
en la EC2 del propietario. Evidencia: workspace-report.json. No se ha ejecutado
el instalador raíz completo en AWS desde herramientas del agente.

La ejecución en AWS informó slice MemoryCurrent=3088609280,
MemoryHigh=5368709120 y MemoryMax=5905580032. El espacio CI ext4 mostró 9,8 GiB
y 9,3 GiB libres. Evidencia recibida del propietario, sin SSH desde herramientas:
build/ci/aws-ci-connected.json. Estas medidas son de conexión, sin pipeline en carga.
Faltan publicar rama Git real, credencial SCM de lectura, token Sonar limitado al proyecto,
job y pipeline completo con gate, y finalmente webhook HTTPS. Jenkinsfile usa
http://ci-gateway:9000 como origen por defecto desde esta red privada. Estas pruebas
no se presentan como pipeline remoto, análisis Sonar del proyecto o PR del equipo.

Referencias: [agentes Jenkins](https://www.jenkins.io/doc/book/using/using-agents/),
[Remoting y secreto en archivo](https://github.com/jenkinsci/remoting/blob/master/docs/inbound-agent.md).
