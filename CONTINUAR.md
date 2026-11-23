# Dispensalud proyect — punto para retomar

## Estado actual · 23 de noviembre de 2026

Prioridad explícita: servidor/Internet y APK disponible. El propietario decidió
OMITIR las pruebas en su celular; no volver a exigirlas como condición del cierre
de despliegue. No consta que haya instalado el APK. Revisiones de compañeros,
fusiones, Jenkins/Sonar y entregables van después.

El propietario ejecutó correctamente `Aws-Manual.ps1 -Paso Actualizar -Apk ...`.
Release activa: `/srv/dispensalud-web/releases/cps-ai-c0d1b7bb0081`.
SHA-256: c0d1b7bb0081b348b600f4b9eb9db3b4f38c4b1b33e5ea7436d7061e6eefcac7.
Anterior: `/srv/dispensalud-web/releases/cps-ai-ccd60dd95afc`.
Respaldo: `/srv/dispensalud-web/backups/20261123T172851Z-c0d1b7bb0081-f2f643`.
Estado compartido por el propietario: phase active, current coincide, tres
servicios de aplicación y nginx activos, salud pública status ok. IA existente
conservada; migraciones aplicadas con respaldo.

Comprobación independiente posterior por HTTPS: 30/30 correctas. Salud, páginas
públicas, acceso administrativo, redirección HTTP a HTTPS y protección de APIs
sin sesión correctos. Los 12 JS/CSS publicados coinciden por SHA-256 con el
manifiesto del paquete; el HTML usa la versión 20261123-integrado. GET de IA
devuelve 405 esperado, lo que no equivale a ejecutar inferencia autenticada.
El recorrido autenticado Android/IA contra HTTPS previo fue reportado por
Antigravity; no se repitió en esta comprobación pública.

APK HTTPS b6a7f6d PUBLICADO y descargado completamente para verificarlo:
https://www.dispensalud.site/static/portal/downloads/dispensalud-a49d3b63d268.apk
27 502 987 bytes; SHA-256
a49d3b63d26851fce0590134eaf8be8c0998335ace4f2247a916725fc0d48e59.
Evidencia local ignorada: build/ci/aws-update-linux/public-https-validation.json
y owner-active-state.json. La publicación no instala la app en el celular.

El instalador conserva un registro por SHA-256 y los respaldos anteriores. El
paquete original ccd60dd95afc está en build/ci/preserved/ccd60dd95afc. Validación
local previa: 78 pruebas Django, 76 de utilidades, cinco escenarios PowerShell y
ciclos Linux con servicios reales/reversión (systemctl simulado en local).
Nuevo código de actualización y versión de caché aún pendientes de commit.
El propietario ejecuta los comandos remotos; no ejecutar wrappers AWS ni SSH
desde herramientas del agente. No repetir el despliegue ya completado.

Los apartados siguientes conservan el historial anterior; ante diferencias,
prevalece el estado de despliegue y la prioridad registrados arriba.

Actualización vigente de Git/PR: el propietario publicó la web en
`feat/cps-ci-sonar-docs`, `5ea0763`, y Android en `feature/android-ai-draft`,
`b6a7f6d`. Ambos worktrees quedaron limpios tras la publicación. Creó `main` web
desde `bb6a8ac` y abrió web PR #2 hacia `main` y Android PR #3 hacia `master`.
Los dos PR estaban abiertos, sin conflictos y sin revisiones al consultarlos.
Actions web 45195282103 pasó estáticos, build y pruebas/cobertura, pero falló
integración por overflow móvil del historial (19/20). Se reprodujo en Chromium
Linux aislado: 398/390 px; al continuar apareció panel A+ 405/390 px. El ajuste
de columnas de fechas y accesos rápidos ampliados pasó las cuatro pruebas de
diseño Linux. Hay corrección local pendiente de commit/push del propietario;
no fusionar el PR web como si ese Actions hubiera aprobado. Ver el reporte Lab14.
Las instrucciones antiguas de publicación que siguen son historial; no repetir
la creación de rama ni el commit grande ya publicado. No se ha verificado una
ejecución del job Jenkins. El propietario confirmó proyecto Sonar y credenciales,
y priorizó repositorios y APK. APK HTTPS listo en
`C:\Users\Admin\Downloads\DispenSalud-actualizacion-2026-11-23\DispenSalud-HTTPS-b6a7f6d.apk`;
el propietario confirmó que todavía no lo instaló en su celular. No editar
Android desde aquí ni ejecutar los wrappers/SSH de AWS desde herramientas.

AWS: el propietario ejecuta las operaciones. Amplió manualmente su EC2 a
m7i-flex.large/8 GiB y gp3/50 GiB. Ejecutó Preparar → ConfigurarIA → Activar
y compartió PREPARADA, IA configurada y ACTIVA con los tres servicios arrancados.
La preparación se corrigió tras reproducir el cwd privado de /home/ubuntu;
la reanudación conserva el propietario del Python del sistema. Las 42 pruebas
de utilidades/despliegue pasan, además del ciclo Linux con JAR y Gunicorn reales
(controlador systemd simulado, sintaxis validada).
La comprobación pública HTTPS posterior pasó 9 rutas: salud 200/status ok,
ingreso/inventario/admin/JS 200, GET IA 405 y APIs privadas 401 sin sesión.
Evidencia ignorada: build/ci/aws-public-validation.json. El propietario también
compartió Estado: phase active, SHA ccd60dd95afc08eb9a71020b6435277f0d47e7ee5e5bfc579895fa361088d0b6,
tres ActiveState=active, memoria conjunta 321,6 MiB y respaldo privado registrado.
Evidencia ignorada: build/ci/aws-active-state.json.
Antigravity ya completó el recorrido Android/IA contra HTTPS, descrito
abajo; las rutas públicas no validan todos los módulos autenticados.
Continuar con deploy/integrated/README.md.
El propietario pidió realizar
personalmente subida/despliegue: no ejecutar ese wrapper desde herramientas
del agente. Conservar clave Django, datos y servicios de los otros cursos.

Trabajar en `D:\dispensalud-web`, rama `codex/enterprise-inventory`, base `aa099e5`.
Se integró localmente Construcción y Pruebas de Software sobre Desarrollo Web
(React/inventario Django/DRF) y Empresariales (Spring MVC y supervisión), manteniendo
Firebase y fotos privadas. Cambios locales sin push; runtime desplegado por el
propietario mediante paquete local validado. Conservar cambios e historia.
Leer `docs/INTEGRACION_CPS.md`, `docs/REPORTE_CALIDAD_LAB14.md` y `DEPLOY.md`.

Comprobación reproducible: `web/.venv/Scripts/python.exe scripts/ci.py all`.
Última suite: 165 pruebas aprobadas, cero fallos/omisiones; reportes en
`build/ci/summary.json`. Jenkinsfile validado por Jenkins local; SonarQube local
real con 92,9 % de cobertura de código nuevo y revisión de hallazgos. No confundir linter con pipeline o
webhook GitHub, que siguen pendientes hasta la publicación autorizada.

Android sigue a cargo de Antigravity. El cliente IA está en
`D:\dispensalud-antigravity`, `feature/android-ai-draft`, `8c6cc03`.
El backend Django y la clave local ya están configurados; una llamada real Gemini
con imagen ficticia pasó en 2,88 s. Antigravity comprobó luego el recorrido móvil
local en `b6a7f6d` (158 pruebas aprobadas, 1 omitida, Git limpio), conservando
persistencia y sincronización Firebase. El 23/11 actualizó el APK al HTTPS público
y reportó extracción real, revisión, guardado, sincronización y reapertura sin
errores. Se verificaron BuildConfig, Git limpio, cero túneles adb reverse, cuatro
capturas y SHA-256 a49d3b63d26851fce0590134eaf8be8c0998335ace4f2247a916725fc0d48e59.
Leer `docs/VALIDACION_ANDROID_IA_LOCAL.md`; evidencia ignorada de revisión en
`build/ci/android-aws-validation.json`.
La clave está en `data/ai.local.json`, ignorado:
no leerla/imprimirla ni copiarla al APK. Falta la captura de lectura visual desde
la web con esa cuenta (Antigravity la reporta sin captura). Leer `docs/IA_RECETAS_BACKEND.md` y
`docs/ANTIGRAVITY_ANDROID_CIERRE.md`, sin editar Android desde esta integración.
El propietario autorizó y realizó el despliegue de la aplicación e instaló
Jenkins/Sonar remotos con agente conectado. Pipeline, análisis Sonar remoto,
PR reales y cierre Android conservan sus pendientes. Informe, PPT, Drive
`Spring4` y videos son posteriores. El texto del 16/11 debajo es historial.

Inventario de calidad recibido: 6,5 GiB de RAM disponible, 43 GiB de disco libre,
Java 21.0.13.1, puertos 8080/9000/50000 libres, vm.max_map_count=1048576 y
fs.file-max=9223372036854775807. Docker faltaba en ese inventario. Evidencia ignorada:
build/ci/aws-quality-preflight.json. El propietario instaló Docker 29.10.0 y
Compose 5.8.0 desde el repositorio oficial de Ubuntu Resolute/amd64. Compartió
hello-world correcto, cuatro servicios active y salud pública status ok.
El agente no ejecutó esa instalación ni se conectó por SSH.
Una única EC2 es la restricción vigente del propietario; las instrucciones antiguas
de otra instancia no la sustituyen. No asumir capacidad concurrente de builds y
Sonar por el bajo consumo actual de los tres servicios web.

Kit nuevo de calidad: deploy/quality-ec2 y scripts/Aws-Calidad.ps1; ver su README.
El propietario ejecutó Preparar desde Windows: CALIDAD LISTA, phase ready,
Sonar 26.11.0.134175, PostgreSQL healthy y tres contenedores running. Consumo
observado: PostgreSQL 110,1 MiB, Jenkins 404,7 MiB y Sonar 1,773 GiB. Los cuatro
servicios de aplicación/Nginx siguen active y salud pública status ok.
Evidencia ignorada: build/ci/aws-quality-ready.json.
El kit es independiente del runtime activo y no modifica Nginx. No ejecutar los
wrappers desde herramientas del agente. Siguiente paso: el propietario abre
Tunel en una PowerShell y Accesos en otra; el JSON privado se abre solo localmente.
Desbloquear el asistente Jenkins con jenkinsInitialPassword y crear su propia
cuenta. No pedir ni mostrar ese JSON en chat. Faltan asistente, agente CI,
publicación SCM, tokens, análisis real remoto y webhook HTTPS real.
El propietario finalizó el asistente y compartió el panel ¡Bienvenido a Jenkins!,
con Create a job y Set up an agent. URL inicial de su túnel:
http://127.0.0.1:18080/. Todavía no hay origen HTTPS Jenkins configurado.
El propietario creó dispensalud-ci y compartió la lista Nodes con el agente
desconectado. Guardó su secreto mediante scripts/Store-JenkinsAgentSecret.ps1,
entrada oculta y ACL privada, en data/aws-quality-private/agent.secret; no se leyó
ni mostró ese valor desde herramientas. Preparado el runtime y wrapper
scripts/Aws-CI.ps1 para que el propietario ejecute Preparar. No ejecutar ese
wrapper ni otros comandos SSH desde herramientas del agente.
Ver deploy/ci-agent/README.md: agente UID/GID 1000, WebSocket, un ejecutor,
raíz RO, sin volúmenes anónimos, workspace propio en ext4/loop de 10 GiB,
red interna isolated, pasarela Jenkins/Sonar y proxy público con ACL. No monta
producción/socket Docker. Todo calidad/CI queda bajo slice de 5632 MiB y 150 % CPU;
el agente tiene 2304 MiB. Se reinician brevemente las herramientas de calidad
para aplicar ese presupuesto, conservando volúmenes y cuentas. El propietario
ya instaló el runtime en AWS y compartió AGENTE CONECTADO, phase connected y
workspaceMounted true. El instalador comprobó salud de los tres servicios
web antes/después y que current/entorno de aplicación sigan coincidiendo.
Prueba local real aprobada: WebSocket conectado con etiqueta/un ejecutor por API,
metadata/red privada/producción bloqueados, descargas públicas npm/PyPI/Maven/GitHub
permitidas, clientes npm y Maven reales correctos y linter Jenkinsfile aprobado.
Jenkinsfile ahora usa http://ci-gateway:9000 por defecto. Archivo ext4 de 10 GiB y
montaje loop/reintento con testigo probados en contenedor Linux desechable; fixture
disperso, systemctl simulado y systemd-analyze real. Slice agregado requiere
comprobación en EC2. Reportes ignorados en build/ci/agent-validation/runtime.
64 pruebas de utilidades/despliegue pasan; no son una nueva suite completa de app.
Evidencia recibida el 23/11: slice MemoryCurrent=3088609280,
MemoryHigh=5368709120 y MemoryMax=5905580032; workspace ext4 de 9,8 GiB con
9,3 GiB disponibles. Cuatro servicios active y salud pública status ok.
Reporte ignorado: build/ci/aws-ci-connected.json. Es resultado del comando
ejecutado por el propietario, sin conexión SSH desde herramientas del agente.
Faltan SCM real/publicación Git, token Sonar de proyecto, pipeline completo,
medición en carga, acceso HTTPS/webhook y evidencias PR. No declarar cursos cerrados.
La prueba offline local ya pasó como UID 1000, raíz de solo lectura y red none,
con 2 GiB/una CPU: herramientas, Chromium, SQLite/criptografía, registro Auth y
lectura/escritura Firestore ficticios. Evidencia: build/ci/agent-validation/toolchain-report.json.
Versiones observadas: Python 3.13.18, Node 24.22.3, Java 21.0.13.1,
Maven 3.9.16, Scanner 8.4.0.16527 y Firebase CLI 15.36.0. No subir el runtime de
aplicación nuevamente: su archivo SHA ccd60dd95afc... sigue congelado y activo.
Prueba local Docker del kit: Jenkins 2.580.2, Sonar 26.11.0.134175, PostgreSQL
persistente; contraseñas renovadas, asistente intacto, cero ejecutores, límites
de recursos y puertos loopback comprobados. Evidencia ignorada:
build/ci/quality-ec2-validation/validation.json. No es evidencia de pipeline AWS.

## Estado vigente · 16 de noviembre de 2026

Trabajar en `D:\dispensalud-web`, rama `feature/firebase-web`. La web activa usa
Django para páginas/estáticos y Firebase Authentication/Firestore para cuentas y
datos compatibles con Android. No requiere Spring Boot ni Supabase. Los perfiles
Usuario/Cuidador no dan acceso a otras cuentas.

Se recuperó la presentación web original: portada, logotipo, cabecera, pie,
tipografía, tarjetas y distribución. Se conservan los flujos Firebase; se añaden
el dispensador y los iconos de perfil/navegación. `landing.css` se elimina
intencionalmente porque sobrescribía el diseño global; no quedan enlaces a ella.

Leer [recuperación del diseño](docs/RECUPERACION_DISENO_WEB.md),
[web/README.md](web/README.md) y [contrato Firebase](docs/FIREBASE_WEB.md).
Iniciar con `.\scripts\Start-Web.ps1`; revisar http://localhost:8000/ y
http://localhost:8000/ingresar/. Validación actual y comandos en la guía de
recuperación. Las pruebas reales web↔Android y el hardware siguen pendientes.

Al retomar, conservar los archivos modificados/nuevos y consultar `git status`.
`D:\dispensalud-web-original` es una referencia de solo lectura. Esta entrega es
local: sin push, merge ni despliegue. Capturas e informes temporales se conservan
localmente, excluidos del commit; no guardar secretos ni datos de usuarios en Git.

## Historial anterior · arquitectura Spring Boot

Los apartados siguientes documentan etapas previas, no el acceso ni los pendientes
de la rama Firebase actual. Sus autorizaciones de publicación no se aplican a esta
entrega local.

Actualización de acceso del 3 de noviembre: se retiró la ventana del navegador `revision` por solicitud de Gustavo. La portada es pública y los paneles conservan el inicio de sesión personal y sus permisos. Se cambiaron las contraseñas de las dos cuentas demo alojadas; no escribirlas en Git ni suponer que coinciden con la variable de creación inicial de cuentas. El registro público permanece cerrado. Ver `docs/ACCESO_PERSONAL.md`.

## Último incremento: interfaz del equipo, noviembre de 2026

Actualizado el 3 de noviembre: paneles de cuidador y persona usuaria unificados con la portada azul oscuro; etiquetas de evaluación retiradas; limpieza selectiva del contenido inicial con V4. 58 pruebas aprobadas. Revisar `docs/INTEGRACION_INTERFAZ.md` y las capturas `previews/panel-*.png`. Aplicación local activa en http://127.0.0.1:8000/panel/ al terminar esta sesión. La nube conserva el despliegue anterior.

Leer primero `docs/INTEGRACION_INTERFAZ.md`. Portada del aporte APAG integrada, Mi cuenta separada y registro local controlado en la API. Panel trasladado a `/panel/`, manteniendo compatibilidad con marcadores anteriores. 56 pruebas aprobadas y prueba HTTP real local. Esta integración está en la carpeta local y el respaldo, NO publicada en Render ni enviada a GitHub. Rotación de las claves compartidas anteriormente sigue pendiente; no escribirlas en documentación ni en el chat. Los estados y pendientes de apartados antiguos deben leerse como historial, no como verificación actual de la nube.

El código está guardado en esta carpeta. Abre `DispenSalud.code-workspace` en Visual Studio Code.

## Acuerdos del proyecto

- Dos cuentas y permisos distintos: cuidador y persona adulta mayor.
- El cuidador configura medicamentos, indicaciones y horarios; la persona mayor recibe una experiencia sencilla, legible y con controles grandes.
- Por ahora se usan exclusivamente datos ficticios. El diseño toma como referencia el Figma documentado en `docs/DISENO.md`.
- Django sirve el portal Bootstrap; Spring Boot mantiene la API, autenticación, permisos y datos de negocio.
- Android se desarrollará en Kotlin. PostgreSQL externo en Supabase sigue siendo la base objetivo.
- El ESP32 deberá poder ejecutar una programación previamente sincronizada y vigente sin Internet; su implementación y validación siguen pendientes.

## Avance guardado

Web local funcional con cuentas separadas, medicamentos e indicaciones editables, horarios diarios con pausa/reactivación, historial, solicitudes de ayuda, buscador y vista previa de la persona mayor. Hay trece pruebas de API, diecinueve de Django y seis del supervisor aprobadas. Consulta `docs/ESTADO.md` para los detalles y límites actuales.

## Volver a ejecutar

Desde esta carpeta, en dos terminales PowerShell:

```powershell
.\scripts\Start-Api.ps1
```

```powershell
.\scripts\Start-Web.ps1
```

Abre http://127.0.0.1:8000. Si los servicios ya están ejecutándose, basta con abrir esa dirección. Los accesos ficticios de esta laptop están en `data/acceso-local.json`, excluido de Git y del ZIP. Al extraer el ZIP en una carpeta nueva, el script de la API genera nuevos accesos locales.

## Próximos pasos

Se preparó un asistente local adicional en `scripts/Prepare-Supabase.ps1` y `scripts/prepare_supabase.py` para crear y verificar dos usuarios limitados de la demo sin guardar ni compartir la contraseña administradora. Cinco pruebas unitarias aprobadas. Este asistente aún NO se ejecutó contra Supabase: requiere entrada oculta del propietario en una terminal local. No asumir que ya existen los usuarios ni que está conectado el portal. Archivos del asistente y esta documentación están pendientes de respaldo remoto; los secretos generados seguirán fuera de Git.

Preparación Render en `docs/DESPLEGAR_RENDER.md`: Docker de Django/Gunicorn + API Java interna, sesiones PostgreSQL separadas, control HTTP Basic adicional para una demo restringida, comprobación de salud y cierre coordinado. Se generó `data/render.env` local, ignorado por Git y Docker. Faltan credenciales JDBC/portal, certificado, build real Docker y prueba del despliegue. El propietario autorizó commit y push de este incremento, NO contratar recursos ni publicar automáticamente.

El refuerzo de acceso está en `docs/CUENTAS_Y_PUBLICACION.md`. Se creó `dispensalud-demo` en Supabase en la organización confirmada por el propietario, con cotización de creación de $0/mes. Falta configurar las credenciales JDBC y probar la aplicación contra esa base. Registro, recuperación e invitaciones todavía no están implementados. No afirmar que existe una demo pública ni que la aplicación ya usa PostgreSQL. Los cambios de código de este incremento son locales hasta realizar un respaldo remoto autorizado.

1. Incorporar las observaciones del usuario sobre el diseño y los flujos.
2. Completar edición de horarios, registro/recuperación de cuentas y vínculos cuidador-persona.
3. Conectar y comprobar Supabase; la conexión externa todavía no está realizada.
4. Implementar Android Kotlin y notificaciones usando la misma API.
5. Implementar estados de dosis e integración offline del ESP32 con pruebas del mecanismo.
6. Mantener sincronizado el repositorio privado https://github.com/luisgustavosalcedo53-sys/dispensalud-proyect, vinculado como `origin` a la rama `main`. La cuenta se autentica mediante Git Credential Manager de esta laptop.

No es necesario rehacer la estructura ni empezar desde cero. Retomar leyendo este archivo y `docs/ESTADO.md` antes de editar.
