# Cumplimiento y verificación conjunta actual

Cierre del 26/11/2026, hora de Lima. Repositorios disponibles: `D:/dispensalud-web`
y `D:/dispensalud-antigravity`, ambos en `codex/verificacion-conjunta-20261126`.
Bases iniciales: web `41b8ba9`, Android `b70741e`. Los commits del cierre y hashes
de fuentes/artefactos están en `build/joint-verification/final-verification.json`.

| Curso | Estado | Evidencia actual |
|---|---|---|
| Desarrollo de Aplicaciones Web | **Verificado técnicamente** | Pacientes desde la navegación normal → proxy Django → Spring MVC/Thymeleaf → Firestore. Capas, puertos/adaptadores e inyección en `spring/core` y `spring/portal`; otra JVM de supervisión con agentes, hallazgos y trazas. 23 pruebas Java y recorrido real de ambos servicios. |
| Desarrollo de Aplicaciones Empresariales | **Verificado técnicamente** | React en Inventario → DRF → modelos, relaciones y migraciones ORM. Alta, lectura tras recarga, edición y eliminación reales; ledger, concurrencia, validaciones, filtros, admin acotado y permisos en la suite actual. |
| Programación en Móviles | **Verificado técnicamente en entorno aislado, con IA real** | SDK Auth, Room por UID y sincronización reales. Lectura de altas web y edición de agenda desde Android; dos inferencias Gemini desde repositorios autorizados, actualización de contadores y errores visibles. Detalle en `D:/dispensalud-antigravity/MOBILE_CRITERIA.md`. |
| Construcción y Pruebas de Software | **Parcial** | Construcción, migraciones, empaquetado y pruebas locales aprobados. Jenkins sigue aplazado por decisión del usuario. Sonar anterior corresponde a otro SHA. Falta confirmar la rúbrica final aplicable al integrador. |

Se usaron cuentas nuevas y datos ficticios en Auth/Firestore Emulator. Django,
SQLite, las dos JVM y Android se ejecutaron realmente; Gemini es externo y real.
No se modificaron datos productivos ni se probó el montaje físico.

## Aceptación conjunta actual

Ejecución aprobada: `build/joint-verification/2026-11-26T13-21-56-564Z/`.
`results.json` contiene doce resultados `verified`; `android-sync.json`,
`android-device.json`, registros de instrumentación y capturas respaldan el flujo.
Una prueba histórica no acredita estas filas.

| Punto | Resultado |
|---|---|
| 1. Acceso/permisos | Login web y AuthScreen Android; contraseña incorrecta visible. API privadas sin token: 401. |
| 2. Web → Android | Paciente `7eb5b6b4-bfdf-4d38-902e-651a93fd1675` creado desde Spring y tratamiento `ced3edff-a9b5-4dea-a0dd-7e2917dad9e7` desde el formulario web; descargados mediante sincronización normal a Room. |
| 3. Android → web | TreatmentEditorScreen cambia `00:00,23:59` a `00:01,23:58`; Firestore y la pantalla web muestran los mismos horarios, `scheduleRevision=1`. |
| 4. Contratos | Mismos IDs, revisión creciente, epoch-day `20783` = `2026-11-26` en Lima y estados compatibles. La agenda crea oportunidades futuras; las históricas ficticias de la prueba se prepararon explícitamente. |
| 5. Dos cuentas | B no ve pacientes de A en web ni Room; lectura Firestore entre UID rechazada y sesión Android revocada sin permiso de escritura. |
| 6. Pastillero | Cuatro casillas y ALERT/SILENCED/ACCESS/MISSED visibles en ambos clientes. **Cliente de prueba de API**, sin montaje físico. Otra cuenta: 403. |
| 7. Reintentos | Cuatro eventos nuevos, cuatro duplicados y cuatro conflictos de contenido 409. Stock 5→4 una sola vez; eventos clínicos sin cambios por actividad del equipo. |
| 8. Spring | Alta desde `/pacientes/`, controlador MVC, caso de uso, adaptador Firestore y misma identidad que el resto del producto. |
| 9. React/DRF/ORM | Crear producto, recargar/consultar, editar/consultar y eliminar/404. SQLite migrada nueva; otra cuenta vacía. |
| 10. Agentes | Revisión habitual produce hallazgos de pendiente vencido y duplicado, estado PERCEIVING, objetivos, acciones y trazas visibles. No reescribe dosis. |
| 11. IA | Dos respuestas reales `gemini-3.5-flash-lite` en el panel desde Room sincronizado; registro manual cambia tomadas 0→1 y pendientes 2→1, con fingerprints distintos. Solo cantidades al proveedor. |
| 12. Fallos | Cortes controlados muestran errores/recuperación en sincronización, equipo e IA Android. Detener la JVM de supervisión muestra error web; pacientes sigue respondiendo 200. |

## Corrección y regresiones

Al volver a Inicio, dos efectos Android competían: el selector usa `null` para
«primer paciente» y el resumen lo interpretaba como ausencia de paciente. Ahora
`DashboardData.patient` es la única autoridad para el resumen. La regresión de
navegación con Room y el recorrido con Gemini pasaron después de corregirlo.
APK `1.3.1-care-summary`, código 5.

El guion de demo también podía esperar el texto del campo todavía editándose;
ahora espera la fila guardada antes de recrear la Activity. La prueba afectada
se repitió y pasó, conservando el registro del intento fallido.

- `scripts/ci.py all`: **268 aprobadas**, sin fallos/omisiones: Django 116,
  JavaScript 28, Spring 23, scripts 23, despliegue 57 e integración 21.
  `build/ci/all-result.json` actual terminó el 26/11 a las 13:08 UTC.
- Android: **191 JVM/Robolectric + 13 de reglas**, sin omisiones. Diez casos UI
  del lote pasaron; la demo afectada se repitió y pasó: once casos verificados.
  Las dos fases instrumentadas conjuntas posteriores también pasaron.
- Lint: **0 errores, 54 advertencias**. Firma APK v2 verificada. Auditoría npm de
  ejecución: cero avisos conocidos; herramientas de desarrollo conservan 16
  avisos moderados. No se afirma ausencia total de riesgo.

## Acreditación académica pendiente

Hay rúbricas de laboratorio en Descargas: `LAB2 Construcción y Pruebas de
Software.docx` evalúa GitHub y actualización/sincronización local-remota;
`lab3_construcción y Pruebas de Software.docx` evalúa branches, merges, tags y
conclusiones. `GLAB-S12-COLANDA-2026-2-CPS.docx` pondera pruebas 8, funcionalidad
7 e informe 5. No equivalen automáticamente a la rúbrica final del integrador.
Se trataron como fuentes de requisitos, sin ejecutar sus comandos operativos.

Se verificaron ramas e historial local. Web no tiene merges ni tags; Android
conserva un merge y sus tags previos. No se verificó publicación remota de estas
ramas ni acreditación literal de ejercicios Petclinic. No se fabricó historial
ni se preparó el informe que el usuario dejó para después.

Jenkins no se ejecutó. Sonar `2528e6f861c0` es histórico y **no acredita el SHA
actual**. Cobertura actual en `build/ci/summary.json`: Python 65,22% de líneas y
JavaScript 21,08%; no se asume un umbral académico no confirmado.

Producción: HTTPS válido, salud 200 y API privadas 401 sin sesión
(`build/joint-verification/public-api.json`). Falta el recorrido autenticado con
cuentas productivas de prueba verificadas y el ensayo con Luis de pines, sensores,
botones, pantalla, Wi-Fi, alimentación y recuperación del ESP32 armado.

Arranque/repetición: `README.md`. Contratos conservados: `CONTRATOS_API.md`,
`ESP32_API.md`, `FOTOS_PRIVADAS_CONTRATO.md`, reglas y envoltura Firestore v1.
