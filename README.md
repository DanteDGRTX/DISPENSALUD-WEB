# DispenSalud

Aplicación web y Android para organizar tratamientos y consultar un pastillero de cuatro casillas con ESP32 DevKit V1.

Repositorio oficial de entrega: [DanteDGRTX/DISPENSALUD-WEB](https://github.com/DanteDGRTX/DISPENSALUD-WEB), público y con `main` como rama predeterminada.
Web publicada: [www.dispensalud.site](https://www.dispensalud.site/).
Administración Django: [administracion](https://www.dispensalud.site/administracion/), con cuenta administrativa privada distinta del login Firebase.

El cierre técnico del 29/11/2026 acredita el software requerido por Desarrollo
de Aplicaciones Empresariales y Desarrollo de Aplicaciones Web. El código
ejecutable evaluado y desplegado es `de4a218`; el PR #3 lo integra en `main`.
Los cambios posteriores de estos documentos no cambian ese código. Informe,
PPT, diagramas, Gantt, Drive, videos y sustentación constituyen la fase académica
posterior y no se presentan como entregados.

El retiro es manual. Los sensores registran acceso; el stock del equipo es una
estimación y sus eventos no confirman ingesta.

## Responsabilidad de cada servicio

| Contexto | Tecnología y entrada habitual | Persistencia y permisos |
|---|---|---|
| Identidad | Firebase Authentication | UID verificado; no se acepta identidad enviada en el cuerpo |
| Inventario de insumos | React en `/inventario/` → DRF `/api/inventory/v1/` | Django ORM: proveedores, productos y ledger manual, aislados por propietario |
| Pacientes | `/pacientes/` → proxy Django → Spring MVC y Thymeleaf | Mismos documentos Firestore por UID y contrato de Android; sin réplica SQL |
| Seguimiento operativo | Spring portal → Spring supervision | Servicio independiente, sin base propia; agentes reactivos detectan pendientes y duplicados |
| Tratamientos e historial manual | Portal y Android | Contrato Firestore existente por UID |
| Pastillero | App/web y ESP32 → `/api/devices/v1/` | Colecciones privadas Firestore; permisos owner/caregiver/viewer y credencial propia de equipo |
| Fotos y extracción de recetas | API Django privada | Aislamiento por cuenta; la extracción requiere revisión humana |

El inventario ORM es un contexto de negocio real para abastecimiento. Su saldo
manual y el estimado del compartimento son medidas distintas: no hay escrituras
dobles ni sincronización automática entre ellas. Se conserva Firestore como
fuente de pacientes, tratamientos y eventos compatibles con Android/ESP32.
Los agentes de supervisión son deterministas, basados en reglas y mensajes;
no son modelos generativos ni modifican tratamientos o resultados de dosis.

`spring/core` contiene dominio, casos de uso y puertos sin depender de Spring;
`spring/portal` contiene adaptadores HTTP/Firestore y MVC; `spring/supervision`
es el segundo ejecutable. `api/` y `android/` conservan código anterior y no son
los servicios actuales que inicia la demostración.

## Iniciar la solución completa con datos aislados

Requisitos verificados: Python 3.13, Node.js 24, JDK 17 o superior y Maven 3.9.
Las versiones de bibliotecas están fijadas en `web/requirements*.txt`,
`web/package-lock.json` y los POM. Para los navegadores de las pruebas:

```powershell
cd D:\dispensalud-web
.\scripts\Start-Course.ps1 -Emulators
```

El script prepara dependencias, construye, migra el ORM e inicia Django, dos JVM
y los emuladores de Auth/Firestore. No sustituye ni detiene procesos ajenos que
ocupen los puertos. También habilita la API de equipos dentro del emulador,
sin identidad Admin de producción ni llamadas al proveedor de IA.

En Linux/macOS, con las herramientas instaladas:

```sh
bash scripts/start-course.sh --emulators
```

Abra `http://localhost:8000/ingresar/`. El acceso ficticio está en
`web/build/course-local/acceso-ficticio.json`; la cuenta administrativa local,
en `administracion-ficticia.json` del mismo directorio ignorado. No son accesos
de producción. La administración de inventario está en `/administracion/`:
staff solo consulta su cuenta vinculada; las modificaciones pasan por la API
validada. No se crea un perfil web «móvil».

Recorrido: crear un paciente desde Spring; crear proveedor/producto desde React;
registrar entrada y salida; recargar para comprobar persistencia; crear un
equipo en Mi pastillero y asignarle un tratamiento. Revisar registros muestra
hallazgos y la traza de agentes. Actualizar datos consulta la actividad del equipo.

Puertos de demostración: Django 8000, Spring portal 8091, supervisión 8092,
Firestore 8089 y Auth 9098. `Ctrl+C` detiene los procesos propios. En Windows
también se puede usar `scripts/Stop-Course.ps1`. Con JAR ya construidos, el
arranque acepta `-SkipBuild` o `--skip-build`.

## Construcción y pruebas

Con las dependencias de ejecución preparadas:

```powershell
.\web\.venv\Scripts\python.exe -m pip install -r web/requirements-ci.txt
cd web
npm ci
npx playwright install chromium
cd ..
.\web\.venv\Scripts\python.exe scripts/ci.py all
```

En Linux use `web/.venv/bin/python`. El runner admite `check`, `build`, `test`,
`integration` y `package` por separado. Crea bases aisladas, compila React y los
dos JAR, ejecuta pruebas de Django/DRF, Java y JavaScript, y recorridos reales de
navegador con SQLite, dos JVM y Auth/Firestore emulados. No equivale a probar
Firebase real, el proveedor externo, Jenkins remoto ni el montaje físico.

Resultados: `build/ci/all-result.json`, `summary.json`, `reports/`, `logs/` y
`coverage/`. El paquete `build/ci/package/dispensalud-local.tar.gz` contiene
solo código, estáticos, migraciones, JAR y configuración de ejemplo; excluye
datos, secretos y documentos. `SOURCE_MANIFEST.json` registra commit y hashes.
Jenkins y GitHub Actions ejecutan estos mismos pasos. `RUN_SONAR=false` no
acredita SonarQube. No se inventa un umbral de rúbrica ni se confunde cobertura
unitaria con cobertura de los recorridos de navegador.

Base verificada de este cierre: Jenkins #17, 309 pruebas aprobadas sin fallos ni
omisiones; GitHub Actions [push](https://github.com/DanteDGRTX/DISPENSALUD-WEB/actions/runs/46275312184)
y [PR](https://github.com/DanteDGRTX/DISPENSALUD-WEB/actions/runs/46275316776)
aprobados sobre `de4a218`. SonarQube: gate OK, 88 % de cobertura nueva y 60,2 %
global, cero incidencias abiertas. La aceptación pública del 29/11 verificó
login, aislamiento, CRUD React/DRF/ORM persistido, Spring y agentes. La prueba
de carga local autenticada usó 10 usuarios durante 30 segundos: 6.408 solicitudes,
cero errores y p95 de 33,49 ms; no es una medida de capacidad de AWS.

Para repetir la aceptación conjunta, construya Android y abra un AVD de pruebas
aislado. Deje libres 8005, 8091, 8092, 8089 y 9098; el runner inicia y detiene sus
propios servicios. `emulator-5560` debe ser el número del AVD de pruebas activo.
La opción `--live-ai` exige una credencial privada del servidor en
`data/ai.local.json` (`apiKey`, `model`) o `GEMINI_API_KEY`; solo Django la recibe.

```powershell
cd D:\dispensalud-antigravity
.\gradlew.bat assembleDebug assembleDebugAndroidTest
cd D:\dispensalud-web
node web/tests/joint.product.mjs --android-root D:\dispensalud-antigravity --serial emulator-5560 --live-ai
```

El resultado y las capturas quedan en `build/joint-verification/<ejecución>/`.
Se prueban dos cuentas de Auth/Firestore Emulator, las pantallas web/Android,
Room, Spring, DRF/ORM y dos inferencias reales. Los eventos del ESP32 proceden
de un **cliente de prueba de API**; no acreditan sensores ni montaje físico.
Las inferencias respetan el intervalo mínimo de un minuto y utilizan cantidades
de registros ficticios persistidos, sin enviar nombres ni medicamentos al modelo.

## Configuración y despliegue

`.env.example` describe las variables; no se carga automáticamente. La
configuración se proporciona en el proceso o mediante EnvironmentFile del
servicio. En producción: `DJANGO_DEBUG=0`, secreto Django aleatorio, dominios y
orígenes explícitos, HTTPS detrás de nginx y directorio de datos persistente.
Spring y supervisión se mantienen en loopback y comparten un token interno.
La configuración pública Firebase identifica el proyecto y no es una clave Admin.

Para habilitar equipos: `DISPENSALUD_DEVICES_ENABLED=1` y
`GOOGLE_APPLICATION_CREDENTIALS` con la ruta absoluta de una identidad privada
de `dispensalud-130f5`, fuera del repositorio/directorio público, con acceso
Firestore `roles/datastore.user`. El usuario del servicio debe poder recorrer
el directorio y leer el archivo; otros usuarios no deben poder leerlo.
`manage.py check_devices` comprueba lectura, sin publicar documentos ni claves.

El procedimiento AWS utiliza una release nueva, validaciones y copia de
recuperación. Primero ejecute las pruebas y el empaquetado; después:

```powershell
.\web\.venv\Scripts\python.exe scripts/build_aws_installer.py
.\scripts\Aws-Manual.ps1 -Paso Preparar
```

Preparar instala dependencias, valida migraciones sobre una base aislada y
prueba los tres servicios temporales; no activa la release. Si hay que habilitar
equipos en una instalación nueva, el instalador acepta `configurar-equipo`
con `--credentials` y `--deployment` identificando la release preparada.
Con la preparación revisada, `Aws-Manual.ps1 -Paso Activar` aplica la actualización
con respaldo; `-Paso Revertir` recupera la release y su estado previo. Conserve
los registros por SHA y no restaure datos reales manualmente sobre otra release.

La release activa verificada el 29/11/2026 es `cps-ai-44067e793aa6`, con código
ejecutable `de4a218`, respaldo, 101 archivos de runtime contrastados por hash,
migraciones del inventario y comprobación HTTPS. Django, Spring portal y
supervisión están administrados por systemd y nginx publica HTTPS. Los datos
del ORM sobrevivieron al reinicio del despliegue. La clave del proveedor y la
identidad privada Firestore permanecen en la configuración del servidor.
El contrato está en `docs/CONTRATOS_API.md`.
El ESP32 debe configurarse y verificarse con Luis: Wi-Fi, ID/clave, pines,
polaridad, sensores, botones, LEDs, buzzer y LCD. Compilar no acredita el circuito.
El control remoto del sonido aún necesita ampliar la API y el firmware; no se
presenta como función disponible. Las cuatro luces, el inventario estimado y
los eventos sí tienen contrato publicado. El acceso real al Django Admin,
sus cuatro modelos, búsqueda y filtros se verificaron por HTTPS el 29/11/2026;
sus credenciales permanecen fuera de Git.

Contratos: [API e integración](docs/CONTRATOS_API.md),
[ESP32](docs/ESP32_API.md), [fotos](docs/FOTOS_PRIVADAS_CONTRATO.md).
Evidencia y límites por curso: [matriz de cumplimiento](docs/CUMPLIMIENTO.md).

La entrega y su CI utilizan exclusivamente `DanteDGRTX/DISPENSALUD-WEB`.
`origin` apunta a este repositorio; `personal` es un alias del mismo destino.
Jenkins sigue `main`, y GitHub Actions comprueba los push y PR configurados.
El PR #3 integra la implementación preservando sus commits. La integración
autorizada no se atribuye a una revisión humana de un compañero. La matriz y
el reporte de calidad separan este cierre técnico de la fase académica posterior.
