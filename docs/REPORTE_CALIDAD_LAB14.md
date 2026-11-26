# Calidad y alcance de la auditoría actual

26/11/2026. Bases auditadas: web `9fea4e0`, Android `11bc91b`. Rama de trabajo:
`codex/auditoria-cuatro-cursos-20261126`. Los commits y hashes del cierre se
registran en `build/audit-four-courses/final-audit.json`.

El producto integra Django/DRF/ORM, React, dos servicios Spring y Android.
Este reporte técnico distingue ejecución local, servicio externo e historia.
No sustituye el informe académico ni acredita reuniones, revisiones de compañeros
o cuatro sprints. La matriz detallada está en `CUMPLIMIENTO.md`.

## Pruebas locales actuales

`web/.venv/Scripts/python.exe scripts/ci.py all` terminó el 26/11/2026 a las
13:51:47 UTC. Los resultados pertenecen a la implementación auditada; los cambios
posteriores de documentación no se presentan como un nuevo análisis Sonar.

| Suite | Ejecutadas | Aprobadas | Fallidas | Omitidas |
|---|---:|---:|---:|---:|
| Django, DRF, inventario y API | 116 | 116 | 0 | 0 |
| JavaScript, clientes y DOM | 28 | 28 | 0 | 0 |
| Spring core, portal y supervisión | 23 | 23 | 0 | 0 |
| Scripts | 23 | 23 | 0 | 0 |
| Despliegue y empaquetado | 57 | 57 | 0 | 0 |
| Integración navegador, SQLite, JVM y Firebase Emulator | 21 | 21 | 0 | 0 |
| **Total web** | **268** | **268** | **0** | **0** |

Fuentes: `build/ci/all-result.json`, `summary.json`, `reports/` y `logs/`.
Los XML se cuentan por suite, sin sumar otra vez sus agregados o copias.
La cifra «142 pruebas» no describe esta ejecución.

Android tiene sus resultados separados: 191 JVM/Robolectric en Firestore Emulator
y 13 pruebas de reglas, sin omisiones, en `D:/dispensalud-antigravity/build/audit-four-courses/sync.log`.
Su construcción y lint están en `android-build.log`: 0 errores y 54 advertencias
de lint. Equipos/fotos ejecutaron dos casos instrumentados contra servicios locales
reales, cero omisiones, en `services/result.json` del mismo directorio.
Sin `--live-ai`, el runner ahora selecciona únicamente esos dos casos y no cuenta
una inferencia omitida como una prueba aprobada. La IA real y el recorrido entre
clientes se verifican aparte; sus recibos finales se enlazan desde la matriz.

## Cobertura local actual

| Fuente y denominador | Cobertura de líneas |
|---|---:|
| Python web y scripts incluidos en coverage.py | 65,22 % |
| JavaScript frontend incluido en c8 | 21,08 % |
| Java core | 92,52 % |
| Java portal | 58,41 % |
| Java supervisión | 85,71 % |

Fuente: `build/ci/summary.json` y sus reportes originales. Estos porcentajes no
son una cobertura conjunta de Android y web ni una medición de código nuevo.
La cobertura del navegador no está instrumentada; pasar un recorrido no convierte
automáticamente todas sus líneas en cobertura registrada. No se suman porcentajes.

## SonarQube ejecutado sobre el código corregido

Se ejecutó SonarScanner real en el agente aislado de AWS, con fuentes y cobertura
locales actuales. No fue un pipeline Jenkins y no desplegó la aplicación. El
análisis del proyecto `DispenSalud-PillBox-Pro`, revisión SCM
`de599a6612a757fe39ade48542472e08f74d9443`, terminó correctamente:
`d85ebffc-df11-4b3c-aeba-f5d3e6918e29`, fecha de análisis **26/11/2026
22:13:54 UTC (17:13:54 Lima)**. La computación finalizó a las 22:14:48 UTC.
La rama Git auditada es `codex/auditoria-cuatro-cursos-20261126`; se analizó el
proyecto Sonar principal, sin crear un análisis de rama separado.

| Métrica actual | Resultado | Umbral del gate cuando aplica |
|---|---:|---:|
| Bugs / vulnerabilidades / code smells pendientes | 0 / 0 / 0 | Cero incidencias nuevas |
| Security Hotspots | 0, lista de API vacía | Sin revisiones ficticias |
| Cobertura global agregada por Sonar | 50,1 % | No es la métrica nueva |
| Cobertura global de líneas | 48,9 % | No es la métrica nueva |
| Cobertura de código nuevo | **85,5 %** | Al menos 80 % |
| Líneas nuevas que cubrir | 116 | Denominador efectivo |
| Duplicación global / nueva | 0,0 % / 0,0 % | Nueva como máximo 3 % |
| Incidencias nuevas | 0 | Como máximo 0 |
| **Quality Gate** | **OK** | Condiciones evaluadas, no ignoradas |

La base de código nuevo es **PREVIOUS_VERSION `2528e6f861c0`**, del
26/11/2026 a las 04:07:05 UTC. Durante las dos iteraciones de esta auditoría se
mantuvo `projectVersion=9fea4e0e1279` para conservar esa base; la revisión SCM de
la segunda sí es `de599a6`. No se cambió manualmente la base, no se redujeron
umbrales ni se excluyó código para pasar. Las fuentes empaquetadas se identifican
por commit y SHA256 en `sonar-source.json`; los cambios posteriores de esta matriz
y reporte son documentación, no otra ejecución del producto.

La primera ejecución de la implementación `9fea4e0` **falló**:
análisis `e66b7b2e-e012-4794-b4b7-c45c5ebe19d3`, 16 incidencias nuevas aunque
la cobertura nueva ya era 85,5 %. Se conservaron ese resultado y su log:

- Quince `javascript:S8784`: el guion conjunto contenía aserciones fuera de un
  caso reconocido. El commit `de599a6` lo convirtió en un `node:test` real y
  cerró navegador/SDK antes de detener emuladores. La repetición completa aprobó
  un caso contenedor, 12 comprobaciones y cero omisiones; las incidencias
  desaparecieron en el nuevo análisis, sin suprimir la regla.
- Una `python:S4502` en `care_summary.py`: se revisó específicamente el
  endpoint. Solo acepta identidad mediante cabecera Bearer validada y
  pertenencia del paciente; no usa cookies, `request.user`, Basic ni token en
  formulario/URL. `TokenBoundaryTests` con CSRF enforcement confirmó que una
  cookie Admin válida no autoriza ninguna de las cinco API y que Admin conserva
  protección CSRF. El hallazgo se clasificó **FALSE-POSITIVE**, con comentario
  y recibo `csrf-review.json`. Es revisión técnica del asistente, no aprobación
  de un compañero ni afirmación general sobre todas las API sin sesión. Se
  contrastó con [Django CSRF](https://docs.djangoproject.com/en/5.2/ref/csrf/) y
  [DRF SessionAuthentication](https://www.django-rest-framework.org/api-guide/authentication/#sessionauthentication).

Recibos ignorados por Git en `build/audit-four-courses/`:
`sonar-execution.log`, `sonar-execution-fixed.log`, `sonar-current-metrics.json`,
`csrf-review.json`, `boundary-rerun.xml` y `sonar-source.json`. La credencial
temporal de análisis se revocó al finalizar; no se imprimió ni se incluyó en el
paquete. La repetición focal de CSRF no se suma otra vez a las 116 de Django.

**La afirmación 80,5 % no corresponde a una métrica actual acreditada.** El valor
actual es 85,5 % con el alcance/base anteriores. El 92,9 % de un reporte previo
y el análisis histórico `2528e6f` no se trasladan al commit nuevo. La cobertura
Sonar no incluye Android ni líneas de navegador no instrumentadas. Sigue sin
haber evidencia actual de SonarLint/IDE.

## Aceptación conjunta del código corregido

`build/joint-verification/2026-11-26T22-13-40-587Z/results.json` contiene las doce
comprobaciones verificadas. Ejecución exacta web `de599a6`, Android `b4cab5c`;
Node informa **1 passed, 0 failed, 0 skipped**. Ese contenedor y sus dos fases
Android no se agregan como doce nuevas pruebas unitarias a los totales anteriores.
La ejecución interrumpida por el usuario no se cuenta como aprobada.

Se verificaron login/errores, paciente y tratamiento web→Room, agenda
Android→web, IDs/fechas Lima, aislamiento, fotos/equipo por API, reintentos sin
duplicar stock, React→DRF→ORM, Spring/decisiones de agentes y fallos visibles.
Dos respuestas Gemini remotas cambiaron al persistir otro registro manual
autorizado: tomadas 0→1 y pendientes 2→1, con fingerprints diferentes. Auth y
Firestore fueron emuladores locales; Gemini fue proveedor real. El ESP32 fue un
cliente de prueba de API. Faltan recorrido cloud autenticado y ensayo físico.

## GitHub, Jenkins y entregables

La web tiene dos destinos: `origin` es el repositorio público del equipo,
`luisgustavosalcedo53-sys/dispensalud-proyect`; `personal` es
`DanteDGRTX/DISPENSALUD-WEB`, privado. Sus ramas principales no contienen todavía
la implementación local auditada: el origen público no tiene los módulos actuales
de inventario React/ORM ni los dos módulos `spring/`.

Los PR personales web #1/#2 y Android #3 consultados están abiertos; no tienen
revisiones registradas. El repositorio público del equipo no devolvió PR.
Las menciones a PR #101–#206 en hojas académicas no quedan acreditadas por esos
repositorios. `main`/`master` consultadas indican `protected=false`; el conector
no permite administrar protección y el endpoint de rulesets privados devolvió 403.
No se cambiaron visibilidad, permisos, ramas principales ni revisiones ajenas.

Jenkins y su agente están activos en AWS; el controlador ejecuta Java 21.0.13.
Eso verifica infraestructura, **no un pipeline**. Jenkins sigue aplazado por
decisión del usuario. Jenkinsfile y workflow tienen Checkout/Build/Test/Package,
propagan errores y archivan resultados; falta acreditar ejecución automática de
estos commits por push, entregas de webhook y sus artefactos remotos.

Informes, diagramas, Gantt, carpeta Spring4 y tres videos mantienen pendientes
de vigencia/entrega en la matriz. No se generaron esos entregables pospuestos,
no se inventaron ceremonias o participación y no se alteró producción.
