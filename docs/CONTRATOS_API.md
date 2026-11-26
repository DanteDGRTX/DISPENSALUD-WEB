# Contratos de API e integración

## Identidad y propiedad de datos

Las funciones del inventario y del pastillero utilizan Firebase ID token de
usuario con correo verificado en `Authorization: Bearer <token>`. La cuenta y
sus permisos se resuelven en el servidor; cuerpo, query string o cookie Django
no pueden sustituir ese token. La sesión del Django Admin solo sirve para la
administración autorizada. Los roles visuales de perfil no conceden privilegios.

Las API que usan Bearer no autentican por cookies; su exención de CSRF no se
extiende al Django Admin, que conserva la protección de sesión habitual.
`portal/test_token_boundaries.py` comprueba esta separación con una sesión
staff válida; Spring también rechaza cookies y tokens enviados en formularios.

| Dato | Responsable | Identidad y compatibilidad |
|---|---|---|
| Proveedores, productos y movimientos | Django ORM | InventoryAccount por UID Firebase; no replica pacientes |
| Pacientes | Firestore por cuenta; Spring usa CareRepository | IDs, body, revision, mutationId, deleted y bajas lógicas compatibles con Android |
| Tratamientos y doseEvents manuales | Contrato Firestore existente | Mismos IDs por UID; Spring modifica pacientes, no inventa tomas |
| Equipos y eventos de sensores | API Django con SDK privado Firestore | pillboxes, pillboxOwners, pillboxInvites; inaccesibles directamente al cliente |
| Supervisión | Servicio Spring independiente | Recibe una instantánea autorizada por portal, produce hallazgos/traza y no persiste dosis |

La supervisión no consulta tablas ni bases privadas del inventario. La agenda
del equipo se deriva de los tratamientos asignados; no existe una réplica ORM
de pacientes/tratamientos. El saldo de abastecimiento manual y el stock estimado
de la casilla son contextos distintos. Esta revisión no requiere migrar datos
de producción ni cambiar rutas consumidas por Android/firmware.

## Inventario React y DRF

Base: `/api/inventory/v1/`. Todos los cuerpos son JSON.

| Recurso | Operaciones | Campos de escritura principales |
|---|---|---|
| `suppliers/` y `suppliers/{uuid}/` | GET, POST; detalle GET, PUT, PATCH, DELETE | name, email, phone, notes; version al editar |
| `items/` y `items/{uuid}/` | GET, POST; detalle GET, PUT, PATCH, DELETE | name, presentation, unit, minimum_stock, notes, suppliers; version al editar |
| `movements/` y `movements/{uuid}/` | Lista/detalle GET y creación POST | item, kind IN/OUT, quantity, reason, request_id UUID |
| `overview/` | GET | Resumen de productos, proveedores, movimientos y saldo bajo |

Las listas usan `page`, `page_size` y `search`; movimientos admite `item`.
Respuesta paginada DRF: `count`, `next`, `previous`, `results`. Los límites y
errores se validan en el servidor. `owner`, `balance`, fechas y saldo resultante
son de solo lectura. Los proveedores relacionados deben pertenecer al mismo UID.

Crear proveedor/producto devuelve 201; listar, consultar o editar devuelve 200.
DELETE requiere `If-Match: "<version>"` y devuelve 204. Un recurso ajeno o ausente
devuelve 404. Un producto con movimientos no se elimina; un proveedor vinculado
requiere retirar sus relaciones. Versiones obsoletas o conflictos devuelven 409.

Un movimiento nuevo devuelve 201. Repetir el mismo request_id y contenido devuelve
200 sin volver a alterar el saldo. Reutilizarlo con contenido distinto devuelve
409. El saldo y su ledger se guardan en una transacción. El ledger es inmutable;
correcciones se registran como nuevos movimientos justificados. No confirma
ingesta ni dispensación. El cliente conserva borradores y congela el contenido
de un movimiento cuyo resultado de red es incierto antes de reintentarlo.

Códigos adicionales: 400 validación/JSON; 401 sin identidad; 403 correo no
verificado; 405 método no permitido; 415 formato; 500 inesperado con detalle
interno oculto; 503 identidad externa no disponible. CORS solo permite los
orígenes explícitos configurados en `DJANGO_CORS_ALLOWED_ORIGINS`, sin cookies.

## Spring MVC y supervisión

El navegador utiliza `/api/spring/` del mismo origen. Django solo reenvía las
rutas permitidas a `DISPENSALUD_SPRING_URL`; Spring valida el Bearer Firebase.
El proxy no acepta tokens en formularios, no sigue redirecciones y no utiliza
cookies como identidad. El contenido MVC es un fragmento Thymeleaf que la web
integra en la pantalla habitual de pacientes.

| Ruta relativa | Entrada | Resultado |
|---|---|---|
| GET `workspace` | Sin cuerpo | Pacientes, formulario y resumen de tratamientos autorizados |
| POST `patients` | Formulario id, revision, mutationId, nombre, edad, notas, contactoEmergencia | Validación, alta/edición y vista con borrador o confirmación |
| POST `patients/delete` | Formulario id, revision, mutationId | Baja lógica; rechazo si tiene tratamientos/historial |
| POST `supervision` | Sin datos clínicos enviados por el navegador | Portal obtiene instantánea autorizada y solicita informe al otro servicio |

HTTP: 200 éxito, 400 entrada incompatible, 401 sin identidad, 403 prohibido,
404 ausente, 409 revisión/relación en conflicto, 422 formulario/límite y
503 dependencia no disponible. El borrador no se sustituye al fallar una edición.

Servicio de supervisión: GET `/health`, POST `/inspect`. Solo acepta el token
interno `DISPENSALUD_SUPERVISION_TOKEN`. JSON de entrada:
`{doses: [{id, patientId, treatmentId, scheduledAt, state}], now}`; estados
manuales PENDING, TAKEN, LATE o MISSED, máximo 5000 registros. Respuesta:
`{runId, state, findings, trace}`. El agente pending detecta pendientes vencidas;
duplicates detecta tratamiento/instante repetido. Cada agente tiene objetivo,
observaciones y estados WAITING, PERCEIVING, COMPLETED. OBSERVE, STATE, DONE y
los hallazgos quedan en el buzón/traza. La acción comprobable es emitir el
hallazgo operativo presentado al usuario; no diagnostica ni cambia medicación.

## Equipos fotos y configuración

### Resumen operativo Android con IA

`POST /api/ai/v1/care-summary/` requiere Bearer Firebase verificado, JSON de
máximo 4096 bytes y los campos `patientId`, `requestId` UUID, `fingerprint`
(64 hex) y `snapshot`. Se comprueba propiedad del paciente mediante el token.
El snapshot contiene `date` ISO y enteros `activeTreatments`, `due`, `taken`,
`missed`, `pending`, `unreadAlerts` (0..50000); due = taken + missed + pending.

Son contadores de los repositorios locales de la cuenta Android; el servidor
no los presenta como una lectura actual del Firestore remoto. Al modelo se
envían solo los seis contadores, sin fecha, IDs, nombres, medicamentos, contactos
ni fotos. Si no hay tratamientos activos u oportunidades vencidas se devuelve
`{schemaVersion:1,status:"insufficient",fingerprint}` sin inferencia.

Éxito: `{schemaVersion:1,status:"ready",summary,provider,generatedAt,fingerprint}`.
`generatedAt` es UTC ISO con Z y representa generación, no última sincronización.
El cliente descarta respuestas de otro snapshot, paciente o sesión; muestra el
origen local de sus registros, la fecha del resultado y errores sin simular IA.

Se comparte la cuota persistente de recetas (por defecto 5 solicitudes/UID/día
y 20 globales/día UTC). Un requestId repetido se rechaza con 409; no se repite
silenciosamente la inferencia de esa petición. Solo un fallo transitorio HTTP
500/502/503/504 admite un reintento interno, dentro de 28 s de presupuesto del
proveedor; 429 y errores de validación no se reintentan automáticamente. No se
escribe ningún tratamiento, dosis ni evento de hardware.

Errores JSON siguen `{error:{code,message}}`: 400 validación, 401/403 identidad,
404 paciente ajeno/ausente, 405 método, 409 repetición, 413 tamaño, 415 formato,
429 cuota, 502 respuesta inválida y 503 indisponibilidad. Todas las respuestas
son privadas `no-store`. La configuración privada usa las mismas variables de
proveedor que recetas; ninguna clave va al APK.

El contrato de `/api/devices/v1/` se mantiene en [ESP32_API.md](ESP32_API.md).
El humano usa su token; el ESP32 usa la clave propia del equipo. La agenda se
consulta periódicamente y los eventos conservan `id`, `occurrenceId`, `slot`,
`kind`, `observedAt`, `uptimeMs` y `bootId`. La aceptación requiere el ID exacto.
ALERT, SILENCED, ACCESS y MISSED permanecen separados del historial manual.
El stock estimado opcional se aplica una vez por evento válido, considerando
reasignaciones, reposiciones y observaciones con hora desconocida.

Fotos: [FOTOS_PRIVADAS_CONTRATO.md](FOTOS_PRIVADAS_CONTRATO.md). No se modifican
sus rutas, propiedad por cuenta ni eliminación/recuperación.

Las variables de despliegue están en `.env.example`. El secreto Django, token
interno, ADC de Firestore y clave del proveedor IA se configuran fuera del código.
La demo usa ambos emuladores en loopback y proyecto demo; limpia credenciales
privadas heredadas y desactiva el proveedor IA. El modo real rechaza variables
de emuladores mezcladas. Las pruebas con dobles, integración local y comprobación
externa se distinguen en [CUMPLIMIENTO.md](CUMPLIMIENTO.md).
