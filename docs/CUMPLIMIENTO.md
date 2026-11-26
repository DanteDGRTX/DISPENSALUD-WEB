# Cumplimiento técnico de los tres cursos

Auditoría y cierre técnico del 25 de noviembre de 2026 (hora de Lima). Base `650beee`, rama
`codex/integracion-tres-cursos-20261125`. Se conservaron los cambios locales
anteriores; la auditoría inicial está en `build/audit-courses/` (ignorado).

El análisis del 23 de noviembre revisó `bb6a8ac`; no describe los módulos
React/ORM/Spring añadidos después. El Word adjunto coincide con la explicación
posterior de dispositivos. Ningún documento sustituye las pruebas del código.

Estados: **Implementado y probado**, **Implementado sin verificar**, **Parcial**,
**Ausente**, **Bloqueado por un recurso externo**. Las filas marcadas como
probadas se respaldan en las ejecuciones descritas al final; los límites externos
se registran por separado.

| Curso | Requisito | Estado actual | Evidencia en código | Corrección necesaria | Prueba de aceptación |
|---|---|---|---|---|---|
| Empresariales | Modelos ORM, relaciones y migraciones | Implementado y probado | `web/inventory/models.py`, `migrations/0001_initial.py` | Conservar el inventario como contexto propio, sin duplicar pacientes | Migrar BD nueva y CRUD con persistencia |
| Empresariales | ModelSerializer, ViewSets y CRUD | Implementado y probado | `inventory/serializers.py`, `views.py`, `urls.py` | Mantener movimientos como ledger inmutable | Crear, consultar, editar y eliminar proveedor/producto sin historial |
| Empresariales | Aislamiento y roles | Implementado y probado | `inventory/authentication.py`, `admin.py`, `tests.py` | Documentar propietario Firebase y staff Django de consulta | Dos cuentas no pueden leer, editar ni referenciar registros ajenos; staff acotado |
| Empresariales | Validación, concurrencia y errores | Implementado y probado | `inventory/services.py`, `exceptions.py` | Conservar revisiones y transacción de saldo | Campos inválidos 400, inexistente 404, conflicto 409, reintento único |
| Empresariales | Paginación, filtros y consultas | Implementado y probado | `inventory/pagination.py`, `views.py` | Ninguna migración necesaria | Búsqueda/páginas y consulta acotada con proveedores |
| Empresariales | Admin personalizado y CORS | Implementado y probado | `inventory/admin.py`, `config/settings.py` | Explicar orígenes explícitos y permisos de inspección | Admin con búsquedas/filtros y origen ajeno rechazado |
| Empresariales | React real, hooks, props y callbacks | Implementado y probado | `frontend/inventory/App.jsx`, `components.jsx`, `mount.jsx` | Conservar identidad visual | Recorrido navegador React → DRF → SQLite y recarga |
| Empresariales | Formularios y estados de fallo | Implementado y probado | `frontend/inventory/App.jsx`, `tests/inventory.browser.test.mjs` | Mantener borradores y reintento del mismo movimiento | Pérdida de respuesta y conflicto sin duplicar saldo ni perder campos |
| Web | Función Spring en navegación habitual | Implementado y probado | `portal/spring_proxy.py`, `frontend/spring.js`, `spring/portal` | Recorrido conjunto ampliado y ejecutado | Pacientes desde `/pacientes/`, mismo usuario y contrato Android |
| Web | MVC, N capas, hexagonal e inyección | Implementado y probado | `WorkspaceController`, `PatientService`, `CareRepository`, `FirestoreRepository` | Corregida propagación HTTP de errores de dominio | 404/403/409/422/503 en alta y baja, sin escritura y con borrador conservado |
| Web | Servicios ejecutables separados | Implementado y probado | `spring/portal`, `spring/supervision`, `SupervisionHttpAdapter` | Conservar contrato HTTP y token interno | Dos JVM reales; supervisión caída sin perder pacientes |
| Web | Agentes con objetivo, estado y acciones | Implementado y probado | `core/agents/AgentSystem.java`, `AgentSystemTest` | Describir agentes reactivos deterministas y sus mensajes | Pendiente vencido y duplicado generan hallazgos y traza sin cambiar dosis |
| Integración | Misma aplicación con los dos stacks | Implementado y probado | `scripts/course-services.mjs`, `tests/course.browser.test.mjs` | Activada API de equipos en demo y ampliado recorrido conjunto | Spring pacientes → React inventario → API equipo en una sesión móvil; recarga y segunda cuenta |
| Integración | Arranque con emuladores aislados | Implementado y probado | `scripts/course-environment.mjs`, `Start-Course.ps1`, `course-environment.test.mjs` | Ambos emuladores obligatorios; credenciales heredadas e IA aisladas; modo real rechaza mezcla | Arranque real de los tres servicios, acceso y plan de cuatro casillas; parada de procesos propios |
| Integración | Contratos Android y ESP32 | Implementado y probado | `frontend/contract.js`, `portal/devices`, `firmware` | Conservados formatos; corregidos mensajes de identidad de equipos | ACCESS separado de TAKEN; reintentos no duplican eventos ni stock. Acredita software, no circuito |
| Integración | Fotos privadas | Implementado y probado | `portal/private_photos`, `tests/photos.browser.test.mjs` | Conservar aislamiento | Subir, sustituir, recargar, borrar y negar otra cuenta |
| CPS | Pruebas de unidad, persistencia e integración | Implementado y probado | `scripts/ci.py`, `web/tests`, `spring/**/src/test` | Ampliar regresiones de los fallos encontrados | Suite completa local, DB nueva y JVM/emuladores reales |
| CPS | Construcción y empaquetado reproducibles | Implementado y probado | `scripts/ci.py`, `deploy/integrated`, `test_integrated.py` | Documentar ejecución y recuperación mínima | Build, paquete sin secretos y validaciones de instalador |
| CPS | Pipeline Jenkins remoto | Bloqueado por un recurso externo | `Jenkinsfile`, `.github/workflows/spring-course.yml`, `deploy/ci-agent` | Acceso guardado devuelve HTTP 401; usuario decidió dejarlo pendiente | Falta ejecución remota por SHA y webhook/SCM; la suite local no la acredita |
| CPS | Análisis estático SonarQube real | Implementado y probado | `sonar-project.properties`, pruebas y cobertura reales | Corregida clave del proyecto y estructura de prueba visual; revisión contextual de avisos documentada abajo | Scanner remoto y cómputo del servidor completos por SHA, sin modificar reglas ni gate |
| CPS | Frontera entre sesión Admin y API | Implementado y probado | `portal/test_token_boundaries.py`, `WorkspaceTest` | Añadida prueba con cookie staff válida y middleware CSRF activo | Admin accesible; POST Admin sin CSRF 403; API sin Bearer 401 antes de red/escritura |
| Operación | README y variables actuales | Implementado y probado | `README.md`, `.env.example`, `docs/CONTRATOS_API.md` | Actualizados solo ejecución/despliegue, contratos y matriz | Procedimiento de arranque ejecutado; ADC fuera del repositorio; paquete con hashes |
| Hardware | Montaje físico de Luis | Bloqueado por un recurso externo | Firmware y diagnóstico compilados; foto de referencia | Validar circuito, polaridades, LCD y cuatro casillas con Luis | Prueba sobre el ESP32 real con eventos recibidos |

## Fuentes y límites de la acreditación

- Criterios técnicos del pedido y `ANALISIS_DISPENSALUD_WEB (1).md` del
  23/11/2026; no se dispone de la ponderación final de 20 puntos.
- CPS: consignas COLANDA de integración (S12), Jenkins (S13) y SonarQube (S14)
  disponibles en Descargas. Sus ejercicios Petclinic y entregables académicos
  no se presentan como ejecutados por implementar una adaptación DispenSalud.
- Web: laboratorios JBEECK disponibles sobre Security, JWT, hexagonal y
  microservicios. El laboratorio S13 contiene un ejercicio Califica con Go y
  Compose; esta aplicación no acredita ese ejercicio literal. No se encontró
  una definición obligatoria de agentes con JADE u otra plataforma.
- Informe académico, PPT, diagramas, Gantt, videos y Drive quedan fuera de este
  encargo. Esta matriz no asigna una nota ni afirma cumplimiento universal.

## Verificación ejecutada

La ejecución inicial tenía 252 pruebas aprobadas. Después de las correcciones,
`web/.venv/Scripts/python.exe scripts/ci.py all` terminó con **259 aprobadas,
0 fallos, 0 omitidas**: Django 107, JavaScript 28, Spring 23, scripts 23,
despliegue 57 e integración 21. Registros: `build/ci/all-result.json` y
`summary.json`, fin 26/11/2026 04:03 UTC = 25/11/2026 23:03 Lima.

Se construyeron React y los dos JAR; se migraron bases nuevas. La integración
ejecuta navegador, Django/DRF/SQLite, dos JVM y emuladores Auth/Firestore reales
en procesos locales. Incluye CRUD, persistencia tras recarga, dos cuentas,
errores de validación/ausencia/concurrencia, caída de supervisión, agentes y
reintentos de equipos/movimientos sin duplicación. Los verificadores externos
simulados en pruebas unitarias siguen siendo dobles: no acreditan Firebase
productivo ni el proveedor IA. Las fotos privadas mantienen sus pruebas de
subida, sustitución, recarga, borrado y separación por cuenta.

Verificaciones adicionales, fuera del total anterior:

- `Start-Course.ps1 -Emulators -SkipBuild`: arranque real, autenticación local,
  inventario, Spring y alta/plan de equipo correctos; parada libera los puertos.
  Resultado en `build/audit-courses/startup-result.json`.
- Prueba visual pública: 1 prueba aprobada a 1440, 390, 320 y 768 px, sin
  desbordamiento de página, imágenes rotas ni errores del navegador.
  `build/audit-courses/public-captures/validation.json`.
- Android actual en `D:/dispensalud-antigravity`: `gradlew.bat testDebugUnitTest
  --rerun-tasks`, 164 casos: **163 aprobados, 1 omitido, 0 fallos/errores**.
  Se ejecutaron 39 tareas; no solo se reutilizó el resultado de Gradle.
  No se modificó el código Android ni se probó un teléfono/circuito físico.

Cobertura de líneas local: Python 64,16%; JavaScript 21,08% (navegador sin
instrumentar); Java core 92,52%, portal 58,41%, supervision 85,71%.
La cobertura no equivale a porcentaje de cumplimiento académico.

Producción inspeccionada en lectura: release `cps-ai-92d28961846b`, nginx y los
tres servicios activos. No se publicó código ni se ejecutaron migraciones reales.

## SonarQube y revisión contextual

El servidor analizó el proyecto existente `DispenSalud-PillBox-Pro`. Se corrigió
la diferencia de mayúsculas de la configuración; no se creó otro proyecto para
obtener un resultado limpio. Se enviaron fuentes, clases y cobertura local real,
sin secretos ni datos de usuarios, desde un snapshot identificado por commit.
La credencial temporal de análisis se revocó al terminar cada ejecución.

Se corrigieron once avisos S8784 encapsulando las comprobaciones visuales en
un caso `node:test` ejecutable, manteniendo sus aserciones y haciéndolo portable.
Ocho avisos se revisaron individualmente como falsos positivos, con comentario
y evidencia en el servidor; no representan ocho fallos de producto reparados:

- S930: `ImageFont.load_default(size=...)` es válido en Pillow 13.0.0 fijado;
  una prueba genera y decodifica el JPEG sin red. Ver
  [firma oficial](https://pillow.readthedocs.io/en/stable/reference/ImageFont.html#PIL.ImageFont.load_default).
- Cinco S4502: esas API requieren Bearer explícito y no aceptan cookies.
  Spring deshabilita HTTP Basic y formulario; el Admin Django conserva CSRF.
  Se añadió la regresión con sesión staff válida. La justificación depende
  de estos controles concretos; una aplicación sin estado puede seguir siendo
  vulnerable si autentica mediante cookies o Basic. Ver
  [criterio de Spring Security](https://docs.spring.io/spring-security/reference/features/exploits/csrf.html).
- S3752: el método POST ya se exige en `perform`, antes de autenticar o llamar
  al proveedor; los demás métodos reciben JSON 405 y `Allow: POST`, comprobado
  por `test_prescription_ai.py`. Se conserva el contrato de Android.
- S6845: `tabindex=0`, región y nombre accesible permiten desplazar por teclado
  la tabla de trazas. Se conserva la accesibilidad siguiendo
  [la recomendación de MDN](https://developer.mozilla.org/en-US/docs/Web/CSS/Reference/Properties/overflow#accessibility).

Análisis final de código `2528e6f861c0b3aed4c6526c87e3b537fe739f6f`:
scanner exit 0, cómputo SUCCESS, análisis
`49d9db4d-1da9-49bb-82e7-ec55138b573c`, Quality Gate OK. Tras la corrección y
las ocho revisiones justificadas: 0 avisos abiertos, 0 bugs, 0 vulnerabilidades
y 0 code smells registrados por el servidor. No es una certificación de seguridad.

El Quality Gate predeterminado «Sonar way» se conserva. La primera ejecución
devolvió `conditions: []`; la segunda evaluó 0 incidencias nuevas y 0% duplicación
nueva respecto de `23c4375cc2ff`. No evaluó cobertura nueva: había 0 líneas nuevas
que cubrir. Por tanto, **no se acredita alcanzar el 80% de cobertura**. La
cobertura combinada global es 49,2% y la de líneas global 48,0%; queda mejora
medible pendiente. Se conserva la distinción entre correcciones y revisiones.

Los resultados remotos por SHA están en `build/audit-courses/sonar-result.json`,
`sonar-metrics.json` y `sonar-review.json` (ignorados); las fuentes archivadas
tienen SHA-256 `5805e2528bd07d2bd63e935e4a83898bdfdc9e0cc5d0e5f160c280f47d827588`.
Esto acredita SonarScanner real, **no Jenkins**.

## Actualización de integración Android del 26/11/2026

Se añadió `/api/ai/v1/care-summary/` para el panel Android, con identidad Firebase,
propiedad del paciente y contadores mínimos sin identificadores enviados al
proveedor. Los contratos y formatos previos se conservan. La suite completa
posterior terminó con **268 aprobadas, sin fallos ni omisiones**: Django 116,
JavaScript 28, Spring 23, scripts 23, despliegue 57 e integración 21.

El commit de código `b557731` se preparó y activó con respaldo como release
`cps-ai-134f7b5d0fe6`. Se comprobaron salud HTTPS 200 y rechazo 401 de las API
privadas, así como una inferencia real con contadores sintéticos desde AWS.
La app ejecutó además dos inferencias reales con Room, Django y Firebase
emulados localmente. No se probó una nueva sesión productiva autenticada ni el
circuito físico; no se publicaron reglas Firebase. Jenkins sigue aplazado.
El análisis Sonar anterior corresponde al SHA indicado arriba y no se atribuye
a este nuevo endpoint. Esta nota actualiza el estado operativo, sin cambiar
la acreditación histórica ni inventar una nota de los cursos.
