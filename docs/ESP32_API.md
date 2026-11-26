# Contrato de integración de equipos v1

Base HTTPS: https://www.dispensalud.site/api/devices/v1/

Todas las solicitudes de escritura usan Content-Type: application/json.
Nunca pasar credenciales en parámetros de URL. Respuestas privadas no-store.
La integración está desactivada por defecto hasta configurar el servidor.

## Peticiones humanas

Authorization: Bearer <Firebase ID token de cuenta con correo verificado>.
El servidor verifica firma, proyecto, expiración, cuenta y revocación.

| Método y ruta relativa | Entrada | Resultado |
|---|---|---|
| GET / | Sin cuerpo | devices: lista de equipos autorizados |
| POST / | name | Equipo, ID y secret visible una vez. Máximo diez por cuenta |
| GET /{id}/ | Sin cuerpo | Casillas, tratamientos autorizados, actividad y stock bajo |
| PUT /{id}/ | revision, slots[4] | Configuración actualizada y ledger de corrección/reposición |
| POST /{id}/schedule/ | treatmentId, revision, horarios[], fechaInicio, fechaFin, activo | Actualiza el tratamiento original y su scheduleRevision |
| POST /{id}/credential/ | Objeto vacío | Nueva clave. Solo propietario |
| POST /{id}/invitations/ | role: caregiver o viewer | Invitación privada de un uso, una hora |
| POST /accept/ | invitation | Agrega miembro autorizado |
| POST /{id}/remove-member/ | memberUid | Retira acceso. Solo propietario |

Cada casilla contiene slot (1..4), treatmentId o null, units (1..100), stock
(0..10000), threshold (0..10000) y decrementOnAccess (booleano). patientId se
resuelve desde el tratamiento. El propietario asigna tratamientos; cuidador
ajusta stock/horarios de asignaciones vigentes. El usuario de consulta solo lee.
Las fechas mantienen el epoch-day del contrato actual; las horas son HH:mm Perú.
recount=true en una casilla indica recuento/reposición física, incluso si el número
no cambió. stockSetAt lo fija el servidor; no se acepta desde el cliente.
revision impide sobrescribir cambios concurrentes, incluidos descuentos de stock.
Los miembros invitados no reciben datos de pacientes ajenos al equipo asignado.

## Peticiones ESP32

Authorization: Bearer <clave de este equipo>. Nunca token de administrador.
El ID del equipo es 24 caracteres hexadecimales y la clave es aleatoria de 256 bits.

- GET /{id}/plan/: schema=1, serverNow, validUntil (epoch milisegundos), digest,
  revision, stocks[4] y occurrences. Cada ocurrencia contiene id SHA256, slot,
  at, label y person. Hasta 192 ocurrencias entre 24 h previas y 24 h futuras.
- POST /{id}/events/: id, occurrenceId, kind, slot, observedAt, uptimeMs, bootId.
  kind es ALERT, SILENCED, ACCESS o MISSED.
  id debe ser occurrenceId + "-" + kind; es inmutable.
  observedAt admite null únicamente para conservar un evento sin reloj confiable.
  uptimeMs es monotónico dentro del arranque y bootId identifica ese arranque.

Respuesta de evento: accepted (ID exacto) y duplicate (booleano). El ESP32 no
avanza su cursor hasta recibir ese ID. Una identidad repetida con contenido
distinto devuelve 409. ACCESS puede generar un descuento estimado único por
transacción, únicamente si fue habilitado y la asignación de tratamiento sigue
coincidiendo. observedAt desconocido se presenta como tal; receivedAt es hora
del servidor, no una hora de acceso reconstruida. late señala acceso posterior
al plazo de 60 s cuando hay hora de observación conocida.
Si el acceso ocurrió antes de un recuento posterior, o no hay hora de observación,
no descuenta y stockReviewRequired=true indica revisión manual.

El backend no convierte estos eventos en doseEvents/TAKEN ni modifica el
historial manual. Una petición autenticada por el dispositivo no permite
editar horarios, invitar personas, cambiar stock arbitrariamente o leer otros equipos.

## Errores

400 entrada inválida; 401 identidad/clave inválida; 403 sin permiso; 404 no
disponible; 409 conflicto o evento que requiere revisión; 413 tamaño; 415 formato;
429 máximo de equipos; 503 servicio/configuración no disponible.
Los errores no contienen claves ni detalles sensibles del proveedor. Un evento
rechazado no se elimina silenciosamente del diario local.
