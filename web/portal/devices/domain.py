"""Pure validation and schedule compilation shared by the device API tests."""
import hashlib
import re
from datetime import datetime, timedelta, timezone

LIMA = timezone(timedelta(hours=-5))
IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}\Z")
KINDS = {"ALERT", "SILENCED", "ACCESS", "MISSED"}
STOCK_MODES = {"SCHEDULED_ACCESS", "HAND_ACCESS"}


class DeviceError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def require(ok, message, status=400):
    if not ok:
        raise DeviceError(message, status)


def integer(value, minimum, maximum):
    return type(value) is int and minimum <= value <= maximum


def identifier(value):
    return isinstance(value, str) and IDENTIFIER.fullmatch(value) is not None


def validate_slots(slots, patients, treatments):
    require(isinstance(slots, list) and len(slots) == 4, "Configura exactamente cuatro casillas.")
    result, used = [], set()
    for index, slot in enumerate(slots, 1):
        require(isinstance(slot, dict) and type(slot.get("slot")) is int and slot.get("slot") == index, "Casillas ordenadas de 1 a 4.")
        if "stockMode" in slot:
            require(isinstance(slot["stockMode"], str) and slot["stockMode"] in STOCK_MODES, "Modo de inventario inválido.")
        treatment_id = slot.get("treatmentId")
        require(treatment_id is None or isinstance(treatment_id, str), "Tratamiento inválido.")
        if not treatment_id:
            result.append({"slot": index, "treatmentId": None, "patientId": None,
                           "units": 1, "stock": 0, "threshold": 3, "decrementOnAccess": False})
            continue
        require(identifier(treatment_id) and treatment_id not in used, "Tratamiento repetido o inválido.")
        treatment = treatments.get(treatment_id)
        require(treatment and not treatment.get("deleted"), "Tratamiento no disponible.")
        body = treatment["body"]
        patient = patients.get(body["patientId"])
        require(patient and not patient.get("deleted"), "Paciente no disponible.")
        require(body["compartimento"] == index, "El compartimento del tratamiento debe coincidir con la casilla física.")
        require(integer(slot.get("units"), 1, 100), "Indica unidades por acceso de 1 a 100.")
        require(integer(slot.get("stock"), 0, 10000), "Cantidad cargada inválida.")
        require(integer(slot.get("threshold"), 0, 10000), "Umbral inválido.")
        require(type(slot.get("decrementOnAccess")) is bool, "Selecciona cómo estimar el stock.")
        require(type(slot.get("recount", False)) is bool, "Recuento inválido.")
        if "stockMode" in slot:
            require(slot["stockMode"] != "HAND_ACCESS" or slot["units"] == 1,
                    "Cada entrada de mano estima una sola unidad.")
        used.add(treatment_id)
        result.append({key: slot[key] for key in ("slot", "treatmentId", "units", "stock", "threshold", "decrementOnAccess")})
        result[-1]["patientId"] = body["patientId"]
        if "stockMode" in slot:
            result[-1]["stockMode"] = slot["stockMode"]
    return result


def compile_plan(device_id, device, patients, treatments, now):
    """A rolling 24-hour future + 24-hour late-access window, at most 192 rows."""
    rows = []
    for slot in device["slots"]:
        if not slot["treatmentId"]:
            continue
        treatment = treatments.get(slot["treatmentId"])
        patient = patients.get(slot["patientId"])
        if not treatment or treatment.get("deleted") or not patient or patient.get("deleted"):
            continue
        body = treatment["body"]
        require(body["patientId"] == slot["patientId"], "Actualiza la persona asignada a la casilla.", 409)
        if not body["activo"]:
            continue
        require(body["compartimento"] == slot["slot"], "Actualiza la asignación de la casilla.", 409)
        for day_offset in (-1, 0, 1):
            date = datetime.fromtimestamp(now / 1000, LIMA).date() + timedelta(days=day_offset)
            epoch_day = (date - datetime(1970, 1, 1).date()).days
            if epoch_day < body["fechaInicio"] or (body["fechaFin"] is not None and epoch_day > body["fechaFin"]):
                continue
            for hour in body["horarios"]:
                require(isinstance(hour, str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", hour), "Horario inválido.", 409)
                h, m = map(int, hour.split(":"))
                at = int(datetime(date.year, date.month, date.day, h, m, tzinfo=LIMA).timestamp() * 1000)
                if not now - 86400000 <= at < now + 86400000:
                    continue
                key = hashlib.sha256(f"v1|{device_id}|{slot['treatmentId']}|{at}".encode()).hexdigest()
                rows.append({"id": key, "slot": slot["slot"], "at": at,
                             "patientId": slot["patientId"], "treatmentId": slot["treatmentId"],
                             "label": body["medicamento"][:32],
                             "person": patient["body"]["nombre"][:32],
                             "units": slot["units"], "decrementOnAccess": slot["decrementOnAccess"]})
    require(len(rows) <= 192, "Demasiados horarios para este equipo.", 409)
    return sorted(rows, key=lambda row: (row["at"], row["slot"]))


def validate_event(event, occurrence, now):
    require(isinstance(event, dict), "Evento inválido.")
    require(event.get("kind") in KINDS, "Tipo de evento inválido.")
    require(event.get("occurrenceId") == occurrence["id"], "Horario no disponible.", 409)
    require(event.get("id") == occurrence["id"] + "-" + event["kind"], "Identidad de evento inválida.")
    require(event.get("slot") == occurrence["slot"], "Casilla inválida.")
    # Timestamp may be absent after reboot without a trustworthy clock.
    observed = event.get("observedAt")
    require(observed is None or integer(observed, occurrence["at"], now + 60000), "Hora del evento inválida.")
    require(integer(event.get("uptimeMs"), 0, 0xFFFFFFFF), "Tiempo monotónico inválido.")
    require(identifier(event.get("bootId")), "Identificador de arranque inválido.")
    require(now >= occurrence["at"] - 60000, "Horario todavía no vigente.", 409)
    # Old offline events remain auditable; they do not silently become a new dose.
    return {key: event[key] for key in ("id", "occurrenceId", "slot", "kind", "observedAt", "uptimeMs", "bootId")}


def stock_after(stock, units):
    require(integer(stock, 0, 10000) and integer(units, 1, 100), "Stock inválido.")
    return max(0, stock - units)
