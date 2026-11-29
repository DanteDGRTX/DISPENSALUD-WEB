"""Additive sound control: scoped to an occurrence, never a clinical confirmation."""
import re
from copy import deepcopy

from .domain import integer, require

CAPABILITIES = {"SILENCE_REMINDER", "BUZZER_TEST"}
STATE_FIELDS = {"buzzer", "activeOccurrences", "reminderSilenced"}
OCCURRENCE = re.compile(r"[0-9a-f]{64}\Z")


def parameters(action, slot, params):
    if action == "SILENCE_REMINDER":
        require(integer(slot, 1, 4) and set(params) == {"occurrenceId"}, "Indica la casilla y su aviso actual.")
        require(isinstance(params["occurrenceId"], str) and OCCURRENCE.fullmatch(params["occurrenceId"]),
                "Identidad de aviso inválida.")
        return deepcopy(params)
    require(slot is None and set(params) <= {"durationMs"}, "La prueba del buzzer es compartida.")
    duration = params.get("durationMs", 500)
    require(integer(duration, 100, 2000), "Prueba de sonido de 100 a 2.000 milisegundos.")
    return {"durationMs": duration}


def boolean_slots(value):
    return isinstance(value, list) and len(value) == 4 and all(type(v) is bool for v in value)


def validate_state(state):
    occurrences, silenced, sound = state["activeOccurrences"], state["reminderSilenced"], state["buzzer"]
    require(isinstance(occurrences, list) and len(occurrences) == 4 and
            all(v is None or isinstance(v, str) and OCCURRENCE.fullmatch(v) for v in occurrences),
            "Se esperan cuatro identidades de aviso o null.")
    require(boolean_slots(silenced), "Se esperan cuatro estados de silencio.")
    require(isinstance(sound, dict) and set(sound) == {"active", "output", "source", "activeSlots", "testUntil"},
            "Estado del buzzer incompleto.")
    require(type(sound["active"]) is bool and type(sound["output"]) is bool and boolean_slots(sound["activeSlots"]),
            "Estado de sonido inválido.")
    require(isinstance(sound["source"], str) and sound["source"] in {"IDLE", "REMINDER", "TEST", "SAFETY"}, "Origen del buzzer inválido.")
    require(sound["testUntil"] is None or integer(sound["testUntil"], 1, 2**53 - 1), "Fin de sonido inválido.")
    require(not sound["output"] or sound["active"], "Salida de sonido incoherente.")
    require(sound["active"] == (any(sound["activeSlots"]) or sound["source"] == "TEST"),
            "Actividad de sonido incoherente.")
    require(not any(sound["activeSlots"]) or sound["source"] == "REMINDER", "Origen de aviso incoherente.")
    for index in range(4):
        require(not silenced[index] or occurrences[index] and not state["reminderActive"][index],
                "Silencio de aviso incoherente.")
        require(not sound["activeSlots"][index] or occurrences[index] and
                state["reminderActive"][index] and not silenced[index], "Casilla audible incoherente.")


def validate_target(runtime, request, now):
    seen = runtime.get("lastReportAt")
    require(seen is not None and now - seen < 90000, "Espera una comunicación reciente del equipo.", 409)
    state = runtime.get("reported", {})
    if request["action"] == "BUZZER_TEST":
        require(not any(state.get("reminderActive", [])), "Hay un recordatorio activo. Tiene prioridad.", 409)
        return
    index = request["slot"] - 1
    occurrences = state.get("activeOccurrences", [None] * 4)
    require(occurrences[index] == request["parameters"]["occurrenceId"] and state["reminderActive"][index],
            "El aviso cambió o ya fue silenciado. Actualiza antes de enviar otra orden.", 409)


def cancel_changed_occurrence(command, state, now):
    if command["action"] != "SILENCE_REMINDER" or command["status"] not in {"pending", "received"}:
        return
    current = state["activeOccurrences"][command["slot"] - 1]
    if current != command["parameters"]["occurrenceId"]:
        command.update(status="error", resultCode="REMINDER_CHANGED" if current else "NO_ACTIVE_REMINDER", completedAt=now)
