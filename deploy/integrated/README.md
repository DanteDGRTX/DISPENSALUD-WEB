# Actualización manual de la EC2 existente

El propietario ejecuta los comandos. El agente no se conectó por SSH ni modificó
AWS. El runtime subido previamente se conserva por SHA-256 y se acompaña de un
instalador pequeño e independiente.

## Actualización de una versión ya activa

Los paquetes nuevos usan un registro por SHA-256 en `/etc/dispensalud-web`.
El registro anterior, sus respaldos y la release activa se conservan. Si el
SHA corresponde a la primera instalación, se reutiliza su registro histórico.
Los pasos siguen siendo Preparar → Activar → Estado, desde PowerShell del
propietario. `-Paso Actualizar` ejecuta esos tres pasos en orden y comprueba
HTTPS al final; se detiene si falla la preparación o la activación.
Cuando la IA ya está habilitada, Preparar conserva su configuración;
no es necesario volver a introducir la clave ni crear cuentas.

Preparar valida el paquete nuevo con puertos temporales sin cambiar la versión
activa. Activar verifica que no cambiaron current ni el entorno y crea un respaldo
nuevo antes de cambiar la versión. Revertir utiliza el registro del paquete
seleccionado y conserva los datos nuevos; no borra registros de despliegues previos.
El wrapper obtiene el SHA del manifiesto público local y lo pasa a todos los pasos.
No ejecutar wrappers ni comandos SSH desde herramientas del asistente.

El propietario puede añadir `-Apk "ruta-del-APK.apk"` a `-Paso Actualizar`.
El APK se transfiere separado del código, se verifica por SHA-256 y estructura ZIP
y se coloca en los estáticos de la release preparada antes de arrancar la web.
Se muestra una URL HTTPS versionada por hash para instalarlo en el celular.
El APK no se agrega a Git ni al paquete de código web. Su firma se comprueba en
el equipo de desarrollo; el servidor verifica la identidad del archivo por hash.

## Validación realizada

Ubuntu 26.04 x86_64, Python 3.14.4 y OpenJDK 21.0.13.1. Se ejecutaron Gunicorn
y los dos JAR reales en un contenedor Linux, comprobando preparación aislada,
migración, activación HTTP, reversión manual, reversión automática tras un fallo
inyectado y reintento. Se conservaron la clave Django, un testigo SQL y una
fotografía privada ficticia. Las pruebas de utilidades/despliegue suman 42 casos
aprobados. Las 165 pruebas anteriores de aplicación corresponden al runtime cuyo
hash valida este instalador; no se presentan como una nueva suite completa.

El controlador systemd se simuló para la prueba de ciclo de vida. La sintaxis de
unidades se validó con systemd-analyze real; sandbox, cgroups, arranque y HTTPS
requieren la comprobación de AWS. No hubo inferencia ni escrituras Firebase en
estas pruebas. Evidencia: build/ci/aws-linux/linux-validation.json y
validation-reviewed.log. La regresión adicional reproduce una terminal en
/home/ubuntu con permisos 0750, interrumpe la preparación después de crear el
venv y la reanuda. Los procesos temporales usan un directorio de trabajo
explícito y los cambios de propietario no siguen los enlaces del venv hacia
Python del sistema. Evidencia adicional: linux-validation-private-home.json y
private-home-fixed.log en build/ci/aws-linux.

## 1. Dependencias: terminal Ubuntu

    sudo apt-get update
    sudo env DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=l apt-get install -y --no-install-recommends openjdk-21-jre-headless ca-certificates
    java -version

Los JAR ya están compilados. No se realiza un upgrade general ni se sustituye
Python. La EC2 ya utilizaba un venv; si el preparador informa un problema con
venv/ensurepip, revisar el paquete correspondiente a su Python antes de continuar.

## 2. Preparación: PowerShell de Windows

El kit local ya está construido. Para regenerarlo manteniendo el mismo runtime:

    D:\dispensalud-web\web\.venv\Scripts\python.exe D:\dispensalud-web\scripts\build_aws_installer.py

Subir y preparar:

    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "D:\dispensalud-web\scripts\Aws-Manual.ps1" -Paso Preparar

Usa PuTTY/PSCP, ubuntu, la IP elástica y la clave PPK existentes. Conserva la
comprobación de host SSH. ExecutionPolicy Bypass afecta solo a esa invocación.

El preparador verifica checksums, extrae una release nueva, conserva la clave
Django y crea entornos privados pendientes. Instala wheels fijados como usuario
limitado y valida migraciones sobre una base aislada. Comprueba HTTP real en
18002/18091/18092, sin cambiar current, el entorno activo ni los datos compartidos.

Si una preparación anterior quedó incompleta con el mismo paquete, repetir
Preparar conserva la release activa y retoma la validación. No eliminar la
carpeta pendiente ni la release manualmente. Un fallo de preparación muestra
las últimas líneas del log con las credenciales conocidas filtradas. También
se puede solicitar ese diagnóstico desde Windows:

    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "D:\dispensalud-web\scripts\Aws-Manual.ps1" -Paso Diagnostico

## 3. Configuración privada de Gemini: PowerShell de Windows

    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "D:\dispensalud-web\scripts\Aws-Manual.ps1" -Paso ConfigurarIA

Lee el JSON local ignorado y envía su contenido por stdin del canal SSH cifrado
a un comando fijo. No imprime la clave, no la pone en argumentos, no sube ese
JSON al home remoto y no lo empaqueta. Se guarda en el EnvironmentFile pendiente
root-only. Este paso no realiza inferencias.

## 4. Activación: PowerShell de Windows

    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "D:\dispensalud-web\scripts\Aws-Manual.ps1" -Paso Activar

Comprueba que current, el entorno y los archivos preparados sigan coincidiendo.
Rechaza overrides systemd no revisados y puertos ocupados por otros procesos.
Después detiene exclusivamente los servicios propios, respalda shared completo,
entornos y unidades, aplica la migración aditiva de inventario, instala las
unidades y cambia current de forma atómica. Arranca supervisión, portal y web,
comprueba salud y límites de autenticación y habilita su arranque con el servidor.

Los respaldos quedan privados bajo /srv/dispensalud-web/backups. La web conserva
127.0.0.1:8002; Spring escucha solo en loopback 8091/8092. No modifica Nginx,
DNS, certificados, Firebase Rules, Node-RED, Mosquitto ni otros servicios.
Los procesos Java usan identidades dinámicas y reciben solo su configuración;
Gemini y la clave Django permanecen en el entorno del proceso web.

## 5. Comprobación pública: terminal Ubuntu

    sudo python3 /home/ubuntu/dispensalud-instalador/deploy/integrated/install.py estado
    curl -fsS --max-time 15 https://www.dispensalud.site/salud/
    curl -sS --max-time 15 -o /dev/null -w '%{http_code}\n' https://www.dispensalud.site/api/ai/v1/prescriptions/extract/

Salud debe devolver status ok. El GET de IA devuelve 405: el análisis exige POST,
sesión Firebase verificada y autorización del paciente. Estas comprobaciones no
acreditan por sí solas inferencia ni guardado.

Verificar pacientes/Spring, tratamientos, inventario, fotos y aislamiento entre
cuentas. Si hace falta una cuenta staff para Django Admin, distinta de Firebase:

    sudo python3 /home/ubuntu/dispensalud-instalador/deploy/integrated/install.py crear-admin

El propietario introduce los datos y contraseña en esa terminal. No se crean
contraseñas fijas ni se piden por chat.

Antigravity debe compilar Android desde b6a7f6d sin photoApiBaseUrl local,
actualizar conservando datos y repetir el recorrido contra HTTPS usando la receta
ficticia. El servicio gratuito de Gemini requiere imágenes de prueba sin datos
personales o sensibles.

## Reversión

    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "D:\dispensalud-web\scripts\Aws-Manual.ps1" -Paso Revertir

Si falla un arranque o smoke check durante la activación, el instalador intenta
la reversión y comunica el fallo. Restaura versión, unidades y entornos; conserva
las tablas aditivas de inventario y los datos nuevos. No restaura automáticamente
una copia antigua de la base sobre datos recientes. El respaldo completo está
disponible para una recuperación revisada.

Si un comando falla, conservar su diagnóstico y revisar el log privado antes de
repetir. No publicar entornos, respaldos ni logs privados.

Esta fase despliega la aplicación. Jenkins/webhook, SonarQube remoto, agente CI
aislado, PR reales del equipo e informe/PPT/videos conservan sus pendientes.
El agente CI debe aislar red/datos y serializar las tareas para compartir EC2.
