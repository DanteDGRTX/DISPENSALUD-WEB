"""Version 2 control and opt-in stock estimates; never clinical intake confirmations."""
import hashlib
import json
import re
import secrets
from copy import deepcopy

from . import store, hand_stock, stock_alerts, buzzer
from .domain import integer, require

PROTOCOL = 2
CAPABILITIES = ["SET_LED", "GET_STATUS", "LED_TEST", "TEST_MODE", "HARDWARE_EVENTS"]
TERMINAL = {"executed", "error", "expired", "superseded"}
ORIGINS = {"IDLE", "REMINDER", "REMOTE", "TEST", "BUTTON_TEST", "SAFETY"}
HEX = re.compile(r"[0-9a-f]{32}\Z")
BOOT = re.compile(r"[0-9a-f]{16}\Z")
CODES = {"OK", "REMINDER_ACTIVE", "EXPIRED", "STALE_SEQUENCE", "STORAGE_ERROR", "INVALID_COMMAND", "CLOCK_UNTRUSTED", "TEST_MODE_ACTIVE", "NO_ACTIVE_REMINDER", "REMINDER_CHANGED"}


def command_body(body):
    require(set(body) <= {"requestId", "action", "slot", "parameters", "expiresInMs"}, "Campos de orden no admitidos.")
    require(isinstance(body.get("requestId"), str) and HEX.fullmatch(body["requestId"]), "requestId debe contener 32 caracteres hexadecimales.")
    action, slot, params = body.get("action"), body.get("slot"), body.get("parameters", {})
    require(isinstance(action, str) and action in set(CAPABILITIES[:4]) | buzzer.CAPABILITIES and isinstance(params, dict), "Acción no admitida.")
    ttl = body.get("expiresInMs", 45000)
    require(integer(ttl, 5000, 60000), "Caducidad de 5 a 60 segundos.")
    if action in buzzer.CAPABILITIES:
        params = buzzer.parameters(action, slot, params)
    elif action == "SET_LED":
        require(integer(slot, 1, 4), "Compartimento de 1 a 4.")
        require(set(params) <= {"on", "durationMs"} and type(params.get("on")) is bool, "Indica on como booleano.")
        duration = params.get("durationMs", 30000)
        require(integer(duration, 1000, 30000), "Duración de 1 a 30 segundos.")
        params = {"on": params["on"], "durationMs": duration}
    elif action == "GET_STATUS":
        require(slot is None and not params, "Consultar estado no admite parámetros.")
    elif action == "LED_TEST":
        require(slot is None and set(params) <= {"durationMs"}, "Prueba de los cuatro LEDs.")
        duration = params.get("durationMs", 5000)
        require(integer(duration, 1000, 10000), "Prueba de LEDs de 1 a 10 segundos.")
        params = {"durationMs": duration}
    else:
        require(slot is None and set(params) <= {"enabled", "durationMs"} and type(params.get("enabled")) is bool,
                "Indica enabled como booleano.")
        duration = params.get("durationMs", 60000)
        require(integer(duration, 1000, 120000), "Modo de prueba de 1 a 120 segundos.")
        params = {"enabled": params["enabled"], "durationMs": duration}
    return {"requestId": body["requestId"], "action": action, "slot": slot, "parameters": params, "expiresInMs": ttl}


def effective(command, now):
    result = deepcopy(command)
    if result["status"] not in TERMINAL and now >= result["expiresAt"]:
        result.update(status="expired", resultCode="NO_CONFIRMATION", completedAt=None)
    return result


def resource(command):
    if command["action"] in {"SET_LED", "SILENCE_REMINDER"}:
        return "led:" + str(command["slot"])
    return command["action"]


def state_body(state, capabilities=()):
    fields = {"leds", "sensors", "buttons", "reminderActive", "ledOrigins", "testModeUntil", "telemetryError"}
    sound = bool(set(capabilities) & buzzer.CAPABILITIES)
    require(isinstance(state, dict) and set(state) == fields | (buzzer.STATE_FIELDS if sound else set()),
            "Estado de hardware incompleto.")
    for key in ("leds", "reminderActive"):
        require(isinstance(state[key], list) and len(state[key]) == 4 and all(type(v) is bool for v in state[key]), "Se esperan cuatro estados booleanos.")
    for key in ("sensors", "buttons"):
        require(isinstance(state[key], list) and len(state[key]) == 4 and all(v is None or type(v) is bool for v in state[key]), "Se esperan cuatro entradas estables.")
    require(isinstance(state["ledOrigins"], list) and len(state["ledOrigins"]) == 4 and all(isinstance(v, str) and v in ORIGINS for v in state["ledOrigins"]), "Origen de LED inválido.")
    require(state["testModeUntil"] is None or integer(state["testModeUntil"], 1, 2**53 - 1), "Fin de prueba inválido.")
    require(state["telemetryError"] in (None, "HARDWARE_LOG_FULL", "HARDWARE_STORAGE_ERROR"), "Error de telemetría inválido.")
    if sound:
        buzzer.validate_state(state)
    return deepcopy(state)


def hardware_body(event, now):
    require(isinstance(event, dict) and set(event) == {"id", "bootId", "sequence", "kind", "slot", "value", "source", "observedAt", "uptimeMs"}, "Evento de hardware inválido.")
    require(isinstance(event["bootId"], str) and BOOT.fullmatch(event["bootId"]), "Arranque inválido.")
    require(integer(event["sequence"], 1, 2**32 - 1) and event["id"] == f"{event['bootId']}-{event['sequence']}", "Identidad de hardware inválida.")
    require(isinstance(event["kind"], str) and event["kind"] in {"BUTTON_PRESSED", "SENSOR_CHANGED", "LED_CHANGED", "MODE_CHANGED", "HARDWARE_ERROR", "BUZZER_CHANGED", "REMINDER_SILENCED"}, "Tipo de hardware inválido.")
    require(integer(event["slot"], 0 if event["kind"] in {"MODE_CHANGED", "HARDWARE_ERROR", "BUZZER_CHANGED"} else 1, 4), "Casilla de hardware inválida.")
    require(event["kind"] != "BUZZER_CHANGED" or event["slot"] == 0, "El buzzer es compartido.")
    require(type(event["value"]) is bool and isinstance(event["source"], str) and event["source"] in ORIGINS, "Valor u origen inválido.")
    require(event["observedAt"] is None or integer(event["observedAt"], 1, now + 120000), "Hora de hardware inválida.")
    require(integer(event["uptimeMs"], 0, 2**32 - 1), "Tiempo de actividad inválido.")
    return deepcopy(event)


def exchange_body(body, now):
    require(set(body) == {"protocol", "firmware", "capabilities", "bootId", "sessionId", "reportSequence", "uptimeMs", "state", "acks", "hardwareEvents"}, "Intercambio de control incompleto.")
    require(type(body["protocol"]) is int and body["protocol"] == PROTOCOL, "Versión de protocolo no admitida.", 409)
    require(isinstance(body["firmware"], str) and re.fullmatch(r"[A-Za-z0-9._-]{1,40}", body["firmware"]), "Versión de firmware inválida.")
    require(isinstance(body["capabilities"], list) and all(isinstance(v, str) for v in body["capabilities"]), "Capacidades no admitidas.")
    capabilities = set(body["capabilities"])
    require(len(body["capabilities"]) == len(capabilities)
            and set(CAPABILITIES) <= capabilities <= set(CAPABILITIES) | {hand_stock.CAPABILITY} | buzzer.CAPABILITIES, "Capacidades no admitidas.")
    require(all(isinstance(body[k], str) and BOOT.fullmatch(body[k]) for k in ("bootId", "sessionId")), "Sesión de equipo inválida.")
    require(integer(body["reportSequence"], 1, 2**32 - 1) and integer(body["uptimeMs"], 0, 2**32 - 1), "Secuencia de informe inválida.")
    result = deepcopy(body)
    result["state"] = state_body(body["state"], capabilities)
    require(isinstance(body["acks"], list) and len(body["acks"]) <= 8, "Máximo ocho confirmaciones.")
    for ack in body["acks"]:
        require(isinstance(ack, dict) and set(ack) == {"id", "sequence", "status", "code"}, "Confirmación inválida.")
        require(isinstance(ack["id"], str) and HEX.fullmatch(ack["id"]) and integer(ack["sequence"], 1, 2**53 - 1), "Identidad de confirmación inválida.")
        require(isinstance(ack["status"], str) and isinstance(ack["code"], str) and ack["status"] in {"received", "executed", "error", "expired"} and ack["code"] in CODES, "Resultado de confirmación inválido.")
        require((ack["status"] in {"received", "executed"}) == (ack["code"] == "OK"), "Resultado de confirmación incoherente.")
    require(len({a["id"] for a in body["acks"]}) == len(body["acks"]), "Confirmaciones repetidas.")
    require(isinstance(body["hardwareEvents"], list) and len(body["hardwareEvents"]) <= 12, "Máximo doce eventos de hardware.")
    result["hardwareEvents"] = [hardware_body(e, now) for e in body["hardwareEvents"]]
    require(len({e["id"] for e in result["hardwareEvents"]}) == len(result["hardwareEvents"]), "Eventos repetidos en un lote.")
    return result


def control_ref(db, device_id):
    return store.ref(db, device_id).collection("runtime").document("control")


def bounded_recent(commands):
    pending = [c for c in commands if c["status"] not in TERMINAL]
    terminal = [c for c in commands if c["status"] in TERMINAL]
    return sorted(pending + terminal[-(16 - len(pending)):], key=lambda c: c["sequence"])


def status(device_id, uid):
    db = store.client()
    device = store.ref(db, device_id).get().to_dict()
    require(device, "Equipo no disponible.", 404)
    role = store.permitted(device, uid)
    control = control_ref(db, device_id).get().to_dict() or {}
    now, seen = store.now_ms(), control.get("lastReportAt")
    return {"schema": PROTOCOL, "serverNow": now, "deviceId": device_id, "name": device["name"], "role": role,
            "connection": {"status": "unknown" if seen is None else "online" if now - seen < 90000 else "offline",
                           "lastCommunicationAt": seen or device.get("lastSeen"), "lastReportAt": seen, "staleAfterMs": 90000},
            "protocol": control.get("protocol"), "firmware": control.get("firmware"), "capabilities": control.get("capabilities", []),
            "reported": control.get("reported"), "desired": control.get("desired", {}), "lastSequence": control.get("nextSequence", 0),
            "commands": [effective(c, now) for c in reversed(control.get("recentCommands", []))],
            "hardwareEvents": list(reversed(control.get("recentHardware", []))),
            "inventory": hand_stock.inventory(device, control.get("capabilities", [])),
            "pollAfterMs": 5000, "expectedLatencyMs": 25000, "gpioFeedback": "REPORTED_OUTPUT_NOT_PHYSICAL_PROOF"}


def create_command(device_id, uid, body):
    from google.cloud import firestore
    request = command_body(body)
    db, now = store.client(), store.now_ms()
    device_ref, runtime_ref = store.ref(db, device_id), control_ref(db, device_id)
    command_ref = device_ref.collection("commands").document(request["requestId"])
    fingerprint = hashlib.sha256(json.dumps({**request, "requestedByUid": uid}, sort_keys=True).encode()).hexdigest()

    @firestore.transactional
    def save(tx):
        device = device_ref.get(transaction=tx).to_dict()
        runtime = runtime_ref.get(transaction=tx).to_dict() or {}
        previous = command_ref.get(transaction=tx).to_dict()
        require(device, "Equipo no disponible.", 404)
        store.permitted(device, uid, edit=True)
        if previous:
            require(previous["fingerprint"] == fingerprint, "requestId ya se usó con otro contenido o usuario.", 409)
            return {"command": effective(previous, now), "duplicate": True}
        require(runtime.get("protocol") == PROTOCOL and request["action"] in runtime.get("capabilities", []), "Este firmware todavía no admite control remoto. Actualízalo con Luis.", 409)
        if request["action"] in buzzer.CAPABILITIES:
            buzzer.validate_target(runtime, request, now)
        window = now // 60000
        count = runtime.get("commandWindowCount", 0) if runtime.get("commandWindow") == window else 0
        require(count < 30, "Máximo treinta órdenes por minuto y equipo. Espera antes de reintentar.", 429)
        recent = [effective(c, now) for c in runtime.get("recentCommands", [])]
        require(sum(c["status"] not in TERMINAL for c in recent) < 8, "Hay ocho órdenes sin confirmar. Espera o deja que caduquen.", 429)
        sequence = runtime.get("nextSequence", 0) + 1
        command = {"id": request["requestId"], "deviceId": device_id, "sequence": sequence, "action": request["action"],
                   "slot": request["slot"], "parameters": request["parameters"], "requestedByUid": uid, "createdAt": now,
                   "expiresAt": now + request["expiresInMs"], "status": "pending", "receivedAt": None, "completedAt": None,
                   "resultCode": None, "fingerprint": fingerprint, "sessionId": runtime.get("sessionId")}
        originals = {c["id"]: c for c in runtime.get("recentCommands", [])}
        for old in recent:
            if old["status"] not in TERMINAL and resource(old) == resource(command):
                old.update(status="superseded", completedAt=now, resultCode="NEWER_COMMAND")
            if originals.get(old["id"]) != old:
                tx.set(device_ref.collection("commands").document(old["id"]), old)
        recent.append(command)
        desired = deepcopy(runtime.get("desired", {}))
        if command["action"] in {"SET_LED", "SILENCE_REMINDER"}:
            desired[str(command["slot"])] = {"on": command["parameters"].get("on", False), "commandId": command["id"], "sequence": sequence, "requestedAt": now, "expiresAt": command["expiresAt"]}
        runtime.update(nextSequence=sequence, commandWindow=window, commandWindowCount=count + 1,
                       recentCommands=bounded_recent(recent), desired=desired)
        tx.create(command_ref, command)
        tx.set(runtime_ref, runtime)
        return {"command": command, "duplicate": False}
    return save(db.transaction())


def exchange(device_id, secret, body):
    from google.cloud import firestore
    now = store.now_ms()
    message = exchange_body(body, now)
    db, _ = store.authenticate_device(device_id, secret)
    device_ref, runtime_ref = store.ref(db, device_id), control_ref(db, device_id)

    @firestore.transactional
    def save(tx):
        device = device_ref.get(transaction=tx).to_dict()
        runtime = runtime_ref.get(transaction=tx).to_dict() or {}
        require(device and device.get("enabled") and secrets.compare_digest(device["credentialHash"], hashlib.sha256(secret.encode()).hexdigest()), "Credencial de equipo inválida.", 401)
        # All transactional reads precede writes, including outbox deduplication.
        ack_docs = {a["id"]: device_ref.collection("commands").document(a["id"]).get(transaction=tx).to_dict() for a in message["acks"]}
        hardware_docs = {e["id"]: device_ref.collection("hardwareEvents").document(e["id"]).get(transaction=tx).to_dict() for e in message["hardwareEvents"]}
        may_debit = any(e['kind'] == 'SENSOR_CHANGED' and e['value'] and e['source'] == 'IDLE'
                        and not hardware_docs[e['id']]
                        and device['slots'][e['slot'] - 1].get('stockMode') == 'HAND_ACCESS'
                        for e in message['hardwareEvents'])
        alerts = stock_alerts.read(tx, db, device_id, device) if may_debit else []
        new_session = runtime.get("sessionId") != message["sessionId"]
        require(message["sessionId"] not in runtime.get("retiredSessions", []), "Sesión de control retirada.", 409)
        if new_session:
            require(message["reportSequence"] == 1 and not message["acks"], "Inicia una nueva sesión sin confirmaciones antiguas.", 409)
        else:
            require(runtime.get("bootId") == message["bootId"], "El arranque no coincide con la sesión.", 409)
        recent = [effective(c, now) for c in runtime.get("recentCommands", [])]
        if new_session:
            for command in recent:
                if command["status"] not in TERMINAL:
                    command.update(status="expired", completedAt=now, resultCode="CONNECTION_RESET")
            runtime["sequenceFloor"] = runtime.get("nextSequence", 0)
            runtime["retiredSessions"] = (runtime.get("retiredSessions", []) + ([runtime["sessionId"]] if runtime.get("sessionId") else []))[-32:]
            runtime["reportSequence"] = 0
        for command in recent:
            if command["status"] not in TERMINAL and device.get("members", {}).get(command["requestedByUid"]) not in {"owner", "caregiver"}:
                command.update(status="expired", completedAt=now, resultCode="ACCESS_REVOKED")
        by_id = {c["id"]: c for c in recent}
        acknowledged = []
        for ack in message["acks"]:
            command = by_id.get(ack["id"]) or ack_docs[ack["id"]]
            require(command and command["sequence"] == ack["sequence"], "Confirmación de orden desconocida.", 409)
            if command["status"] in {"executed", "error"}:
                require(ack["status"] == "received" or (command["status"] == ack["status"] and command["resultCode"] == ack["code"]), "Confirmación contradictoria.", 409)
            elif command["status"] not in TERMINAL:
                require(command["sessionId"] == message["sessionId"], "La orden pertenece a otra sesión.", 409)
                command.update(status=ack["status"], resultCode=ack["code"], receivedAt=command.get("receivedAt") or now,
                               completedAt=now if ack["status"] in TERMINAL else None)
            by_id[ack["id"]] = command
            acknowledged.append(ack["id"])
        recent = [by_id[c["id"]] for c in recent]
        if message["reportSequence"] > runtime.get("reportSequence", 0) and set(message["capabilities"]) & buzzer.CAPABILITIES:
            for command in recent:
                buzzer.cancel_changed_occurrence(command, message["state"], now)
        for command in recent:
            # A lost/late ACK can never resurrect an expired or superseded command.
            old = next((c for c in runtime.get("recentCommands", []) if c["id"] == command["id"]), None)
            if old != command:
                tx.set(device_ref.collection("commands").document(command["id"]), command)
        history = runtime.get("recentHardware", [])
        accepted_events = []
        stock_changed = False
        for event in sorted(message["hardwareEvents"], key=lambda entry: entry["sequence"]):
            previous = hardware_docs[event["id"]]
            if previous:
                require(all(previous.get(k) == value for k, value in event.items()), "Evento de hardware repetido con otro contenido.", 409)
            else:
                estimate, ledger = hand_stock.apply(event, device, runtime, message, now)
                saved = {**event, "receivedAt": now, **estimate}
                tx.create(device_ref.collection("hardwareEvents").document(event["id"]), saved)
                if ledger:
                    tx.create(device_ref.collection("stockLedger").document("hand-" + event["id"]), ledger)
                    stock_changed = True
                history.append(saved)
            accepted_events.append(event["id"])
        report_accepted = message["reportSequence"] > runtime.get("reportSequence", 0)
        if report_accepted:
            runtime.update(protocol=PROTOCOL, firmware=message["firmware"], capabilities=message["capabilities"], bootId=message["bootId"],
                           sessionId=message["sessionId"], reportSequence=message["reportSequence"], lastReportAt=now,
                           reported={**message["state"], "bootId": message["bootId"], "sessionId": message["sessionId"],
                                     "reportSequence": message["reportSequence"], "uptimeMs": message["uptimeMs"], "receivedAt": now})
        runtime.update(recentCommands=bounded_recent(recent), recentHardware=history[-24:])
        tx.set(runtime_ref, runtime)
        if stock_changed:
            stock_alerts.write(tx, device, alerts, now)
            tx.update(device_ref, {"slots": device["slots"], "revision": device["revision"] + 1, "lastSeen": now})
        elif now - (device.get("lastSeen") or 0) >= 60000:
            tx.update(device_ref, {"lastSeen": now})
        pending = sorted((c for c in recent if c["status"] not in TERMINAL and c["sessionId"] == message["sessionId"]), key=lambda c: c["sequence"])
        return {"schema": PROTOCOL, "serverNow": now, "pollAfterMs": 15000, "sessionId": message["sessionId"],
                "reportAccepted": report_accepted, "sequenceFloor": runtime.get("sequenceFloor", 0), "commands": pending,
                "acknowledgedCommandIds": acknowledged, "acceptedHardwareIds": accepted_events}
    return save(db.transaction())
