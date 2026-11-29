"""Private server-only Firestore collections. No Admin key reaches a client."""
import hashlib
import json
import os
import secrets
import threading
import time
from copy import deepcopy

from .domain import DeviceError, compile_plan, identifier, require, stock_after, validate_event, validate_slots

_lock = threading.Lock()
_client = None


def client():
    global _client
    with _lock:
        if _client is None:
            require(os.environ.get("DISPENSALUD_DEVICES_ENABLED") == "1", "Integración de equipos pendiente de activar en el servidor.", 503)
            from django.conf import settings
            require(not os.environ.get("FIRESTORE_EMULATOR_HOST") or
                    (settings.DEBUG and settings.FIREBASE_EMULATORS and settings.FIREBASE_PROJECT_ID.startswith("demo-")),
                    "No se permite un emulador en el servicio público.", 503)
            if os.environ.get("FIRESTORE_EMULATOR_HOST"):
                require(os.environ["FIRESTORE_EMULATOR_HOST"] == "127.0.0.1:8089", "Emulador local no reconocido.", 503)
                from google.auth.credentials import AnonymousCredentials
                from google.cloud.firestore import Client
                _client = Client(project=settings.FIREBASE_PROJECT_ID, credentials=AnonymousCredentials())
                return _client
            import firebase_admin
            from firebase_admin import credentials, firestore
            # Dedicated named app avoids modifying any existing Firebase setup.
            try:
                app = firebase_admin.get_app("pillboxes")
            except ValueError:
                app = firebase_admin.initialize_app(credentials.ApplicationDefault(),
                    {"projectId": settings.FIREBASE_PROJECT_ID}, name="pillboxes")
            _client = firestore.client(app)
    return _client


def now_ms():
    return int(time.time() * 1000)


def documents(db, uid, kind):
    return {snap.id: snap.to_dict() for snap in db.collection("users").document(uid).collection(kind).stream()}


def assigned_documents(db, device):
    account = db.collection("users").document(device["ownerUid"])
    treatment_ids = {s["treatmentId"] for s in device["slots"] if s["treatmentId"]}
    patient_ids = {s["patientId"] for s in device["slots"] if s["patientId"]}
    treatments = {s.id: s.to_dict() for s in db.get_all(
        [account.collection("treatments").document(i) for i in treatment_ids]) if s.exists} if treatment_ids else {}
    patients = {s.id: s.to_dict() for s in db.get_all(
        [account.collection("patients").document(i) for i in patient_ids]) if s.exists} if patient_ids else {}
    return patients, treatments


def ref(db, device_id):
    require(identifier(device_id), "Equipo no disponible.", 404)
    return db.collection("pillboxes").document(device_id)


def permitted(device, uid, edit=False, owner=False):
    role = device.get("members", {}).get(uid)
    require(role in ({"owner"} if owner else {"owner", "caregiver"} if edit else {"owner", "caregiver", "viewer"}),
            "No tienes permiso para esta acción.", 403)
    require(device.get("enabled"), "Equipo desactivado.", 403)
    return role


def summary(device_id, data, uid):
    return {"id": device_id, "name": data["name"], "role": data["members"][uid],
            "ownerUid": data["ownerUid"], "revision": data["revision"], "slots": data["slots"],
            "lastSeen": data.get("lastSeen"), "enabled": data["enabled"],
            "lowStock": [s["slot"] for s in data["slots"] if s["treatmentId"] and s["stock"] <= s["threshold"]]}


def list_devices(uid):
    db = client()
    from google.cloud.firestore_v1.base_query import FieldFilter
    return [summary(s.id, s.to_dict(), uid) for s in db.collection("pillboxes").where(
        filter=FieldFilter("memberUids", "array_contains", uid)).limit(50).stream()]


def create(uid, name):
    require(isinstance(name, str) and 1 <= len(name.strip()) <= 60, "Escribe un nombre de hasta 60 caracteres.")
    db = client()
    device_id, secret = secrets.token_hex(12), secrets.token_urlsafe(32)
    slots = [{"slot": i, "patientId": None, "treatmentId": None, "stock": 0, "stockSetAt": now_ms(), "units": 1,
              "threshold": 3, "decrementOnAccess": False} for i in range(1, 5)]
    data = {"name": name.strip(), "ownerUid": uid, "members": {uid: "owner"}, "memberUids": [uid],
            "credentialHash": hashlib.sha256(secret.encode()).hexdigest(), "enabled": True,
            "revision": 1, "slots": slots, "createdAt": now_ms(), "lastSeen": None}
    from google.cloud import firestore
    quota_ref = db.collection("pillboxOwners").document(uid)

    @firestore.transactional
    def save(tx):
        quota = quota_ref.get(transaction=tx).to_dict() or {"count": 0}
        require(quota["count"] < 10, "Máximo diez equipos por cuenta.", 429)
        tx.create(ref(db, device_id), data)
        tx.set(quota_ref, {"count": quota["count"] + 1})
    save(db.transaction())
    return {**summary(device_id, data, uid), "secret": secret}


def read(device_id, uid):
    db = client()
    snap = ref(db, device_id).get()
    require(snap.exists, "Equipo no disponible.", 404)
    data = snap.to_dict()
    permitted(data, uid)
    owner = data["ownerUid"]
    # Only patients/treatments assigned by this family's owner are exposed.
    patients, treatments = documents(db, owner, "patients"), documents(db, owner, "treatments")
    if uid != owner:
        assigned = {s["treatmentId"] for s in data["slots"] if s["treatmentId"]}
        treatments = {k: v for k, v in treatments.items() if k in assigned}
        patient_ids = {v["body"]["patientId"] for v in treatments.values()}
        patients = {k: v for k, v in patients.items() if k in patient_ids}
    events = [s.to_dict() for s in ref(db, device_id).collection("events").order_by(
        "receivedAt", direction="DESCENDING").limit(40).stream()]
    return {**summary(device_id, data, uid),
            "patients": [{"id": k, "name": v["body"]["nombre"]} for k, v in patients.items() if not v["deleted"]],
            "members": data["members"] if data["ownerUid"] == uid else {},
            "treatments": [{"id": k, "revision": v["revision"], **v["body"]} for k, v in treatments.items() if not v["deleted"]],
            "events": events}


def configure(device_id, uid, body):
    from google.cloud import firestore
    from . import stock_alerts
    db = client()
    device_ref = ref(db, device_id)
    old = device_ref.get().to_dict()
    require(old, "Equipo no disponible.", 404)
    permitted(old, uid, edit=True)
    slots = validate_slots(body.get("slots"), documents(db, old["ownerUid"], "patients"),
                           documents(db, old["ownerUid"], "treatments"))

    @firestore.transactional
    def save(tx):
        current = device_ref.get(transaction=tx).to_dict()
        require(current, "Equipo no disponible.", 404)
        permitted(current, uid, edit=True)
        if uid != current["ownerUid"]:
            require([s["treatmentId"] for s in slots] == [s["treatmentId"] for s in current["slots"]],
                    "El propietario asigna las personas y tratamientos del equipo.", 403)
        require(type(body.get("revision")) is int and current["revision"] == body["revision"],
                "Otra sesión cambió el equipo. Actualiza antes de guardar.", 409)
        fresh_treatments, fresh_patients = {}, {}
        account = db.collection("users").document(current["ownerUid"])
        for slot in slots:
            if slot["treatmentId"]:
                tr = account.collection("treatments").document(slot["treatmentId"]).get(transaction=tx).to_dict()
                require(tr and not tr["deleted"], "Tratamiento no disponible.", 409)
                fresh_treatments[slot["treatmentId"]] = tr
                patient_id = tr["body"]["patientId"]
                fresh_patients[patient_id] = account.collection("patients").document(patient_id).get(transaction=tx).to_dict()
        validate_slots(slots, fresh_patients, fresh_treatments)
        for i, slot in enumerate(slots):
            previous = current["slots"][i]
            # Older clients do not send this additive field; preserve the family's policy.
            slot["stockMode"] = body["slots"][i].get("stockMode", previous.get("stockMode", "SCHEDULED_ACCESS"))
            require(slot["stockMode"] != "HAND_ACCESS" or slot["units"] == 1,
                    "Cada entrada de mano estima una sola unidad.")
            recounted = (slot["stock"] != previous["stock"] or slot["treatmentId"] != previous["treatmentId"]
                         or body["slots"][i].get("recount") is True
                         or slot["stockMode"] != previous.get("stockMode", "SCHEDULED_ACCESS")
                         or slot["decrementOnAccess"] != previous["decrementOnAccess"])
            slot["stockSetAt"] = now_ms() if recounted else previous.get("stockSetAt", 0)
        changes = {"slots": slots, "revision": current["revision"] + 1}
        updated = {**current, **changes}
        alerts = stock_alerts.read(tx, db, device_id, updated)
        stock_alerts.write(tx, updated, alerts, now_ms())
        tx.update(device_ref, changes)
        tx.set(device_ref.collection("stockLedger").document(secrets.token_hex(16)),
               {"kind": "CAREGIVER_CORRECTION", "by": uid, "before": current["slots"],
                "after": slots, "at": now_ms()})
    save(db.transaction())
    return read(device_id, uid)


def authenticate_device(device_id, secret):
    db = client()
    data = ref(db, device_id).get().to_dict()
    require(isinstance(secret, str) and 30 <= len(secret) <= 128 and data and data.get("enabled") and
            secrets.compare_digest(data["credentialHash"], hashlib.sha256(secret.encode()).hexdigest()),
            "Credencial de equipo inválida.", 401)
    return db, data


def get_plan(device_id, secret):
    db, data = authenticate_device(device_id, secret)
    now = now_ms()
    window = now // 3600000 * 3600000
    patients, treatments = assigned_documents(db, data)
    rows = compile_plan(device_id, data, patients, treatments, window)
    device_ref = ref(db, device_id)
    batch = db.batch()
    pending = False
    digest = hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()
    for row in rows if data.get("planDigest") != digest else []:
        # Immutable identity excludes plan revision so editing a label cannot repeat an alert.
        # Snapshot is replaced only for future occurrences; past access uses its original assignment.
        occurrence_ref = device_ref.collection("occurrences").document(row["id"])
        if row["at"] >= now or not occurrence_ref.get().exists:
            batch.set(occurrence_ref, row)
            pending = True
    if data.get("planDigest") != digest or not data.get("lastSeen") or now - data["lastSeen"] >= 300000:
        batch.update(device_ref, {"lastSeen": now, "planDigest": digest})
        pending = True
    if pending:
        batch.commit()
    stocks = [{"stock": s["stock"], "threshold": s["threshold"]} for s in data["slots"]]
    status_digest = hashlib.sha256((digest + json.dumps(stocks, sort_keys=True)).encode()).hexdigest()
    wire_rows = [{key: row[key] for key in ("id", "slot", "at")} |
                 {"label": row["label"][:16], "person": row["person"][:16]} for row in rows]
    return {"schema": 1, "serverNow": now, "validUntil": window + 86400000, "digest": status_digest, "stocks": stocks,
            "revision": data["revision"], "occurrences": wire_rows}


def ingest(device_id, secret, event):
    from google.cloud import firestore
    db, _ = authenticate_device(device_id, secret)
    require(isinstance(event, dict) and isinstance(event.get("occurrenceId"), str) and
            len(event["occurrenceId"]) == 64 and all(c in "0123456789abcdef" for c in event["occurrenceId"]),
            "Identidad inválida.")
    device_ref = ref(db, device_id)
    occurrence_ref = device_ref.collection("occurrences").document(event["occurrenceId"])
    now = now_ms()

    @firestore.transactional
    def save(tx):
        device = device_ref.get(transaction=tx).to_dict()
        require(device and device["enabled"] and secrets.compare_digest(
            device["credentialHash"], hashlib.sha256(secret.encode()).hexdigest()), "Equipo desactivado.", 401)
        occurrence = occurrence_ref.get(transaction=tx).to_dict()
        require(occurrence, "Horario desconocido; conserva el evento local.", 409)
        validated = validate_event(event, occurrence, now)
        event_ref = device_ref.collection("events").document(validated["id"])
        previous = event_ref.get(transaction=tx)
        if previous.exists:
            require(all(previous.to_dict().get(k) == v for k, v in validated.items()),
                    "La clave de reintento tiene otro contenido.", 409)
            return {"accepted": validated["id"], "duplicate": True}
        validated.update({"receivedAt": now, "patientId": occurrence["patientId"],
                          "treatmentId": occurrence["treatmentId"], "stockApplied": False,
                          "late": (validated["observedAt"] - occurrence["at"] >= 60000)
                                  if event["kind"] == "ACCESS" and validated["observedAt"] is not None else None,
                          "meaning": "ACCESS_DETECTED" if event["kind"] == "ACCESS" else event["kind"]})
        slot = deepcopy(device["slots"][occurrence["slot"] - 1])
        auto = (event["kind"] == "ACCESS" and occurrence.get("decrementOnAccess")
                and slot.get("stockMode", "SCHEDULED_ACCESS") != "HAND_ACCESS")
        known_after_recount = validated["observedAt"] is not None and validated["observedAt"] >= slot.get("stockSetAt", 0)
        validated["stockReviewRequired"] = bool(auto and (not known_after_recount or slot["treatmentId"] != occurrence["treatmentId"]))
        if auto and known_after_recount and slot["treatmentId"] == occurrence["treatmentId"]:
            before = slot["stock"]
            slot["stock"] = stock_after(before, occurrence["units"])
            slots = deepcopy(device["slots"])
            slots[occurrence["slot"] - 1] = slot
            tx.update(device_ref, {"slots": slots, "revision": device["revision"] + 1, "lastSeen": now})
            tx.set(device_ref.collection("stockLedger").document(validated["id"]),
                   {"kind": "ESTIMATED_ACCESS", "before": before, "after": slot["stock"],
                    "units": occurrence["units"], "at": now, "slot": occurrence["slot"]})
            validated["stockApplied"] = True
        tx.create(event_ref, validated)
        return {"accepted": validated["id"], "duplicate": False}
    return save(db.transaction())


def rotate(device_id, uid):
    from google.cloud import firestore
    db, secret = client(), secrets.token_urlsafe(32)
    device_ref = ref(db, device_id)

    @firestore.transactional
    def save(tx):
        data = device_ref.get(transaction=tx).to_dict()
        require(data, "Equipo no disponible.", 404)
        permitted(data, uid, owner=True)
        tx.update(device_ref, {"credentialHash": hashlib.sha256(secret.encode()).hexdigest(),
                              "revision": data["revision"] + 1})
    save(db.transaction())
    return {"id": device_id, "secret": secret}


def invite(device_id, uid, role):
    db = client()
    data = ref(db, device_id).get().to_dict()
    require(data, "Equipo no disponible.", 404)
    permitted(data, uid, owner=True)
    require(role in {"caregiver", "viewer"}, "Rol inválido.")
    token = secrets.token_urlsafe(24)
    db.collection("pillboxInvites").document(hashlib.sha256(token.encode()).hexdigest()).create({
        "deviceId": device_id, "role": role, "ownerUid": uid, "expiresAt": now_ms() + 3600000, "used": False})
    return {"invitation": token, "expiresInSeconds": 3600}


def accept(uid, token):
    from google.cloud import firestore
    require(isinstance(token, str) and 30 <= len(token) <= 64, "Invitación inválida.")
    db = client()
    invite_ref = db.collection("pillboxInvites").document(hashlib.sha256(token.encode()).hexdigest())

    @firestore.transactional
    def save(tx):
        invitation = invite_ref.get(transaction=tx).to_dict()
        require(invitation and not invitation["used"] and invitation["expiresAt"] > now_ms(), "Invitación vencida o usada.", 403)
        device_ref = ref(db, invitation["deviceId"])
        data = device_ref.get(transaction=tx).to_dict()
        require(data and data["enabled"] and data["ownerUid"] == invitation["ownerUid"], "Equipo no disponible.", 403)
        require(uid != data["ownerUid"], "Ya eres propietario de este equipo.", 409)
        members = {**data["members"], uid: invitation["role"]}
        require(len(members) <= 10, "Máximo diez integrantes por equipo.", 409)
        tx.update(device_ref, {"members": members, "memberUids": list(members), "revision": data["revision"] + 1})
        tx.update(invite_ref, {"used": True, "usedBy": uid})
        return {"id": invitation["deviceId"]}
    return save(db.transaction())


def remove_member(device_id, uid, member):
    from google.cloud import firestore
    db = client()
    device_ref = ref(db, device_id)

    @firestore.transactional
    def save(tx):
        data = device_ref.get(transaction=tx).to_dict()
        require(data, "Equipo no disponible.", 404)
        permitted(data, uid, owner=True)
        require(identifier(member) and member != data["ownerUid"], "No se puede retirar al propietario.")
        members = {k: v for k, v in data["members"].items() if k != member}
        tx.update(device_ref, {"members": members, "memberUids": list(members), "revision": data["revision"] + 1})
    save(db.transaction())
    return {"removed": member}


def schedule(device_id, uid, body):
    from google.cloud import firestore
    import uuid
    from .domain import integer
    db = client()
    device_ref = ref(db, device_id)
    require(identifier(body.get("treatmentId")), "Tratamiento inválido.")
    hours = body.get("horarios")
    require(isinstance(hours, list) and 1 <= len(hours) <= 24 and
            all(isinstance(h, str) for h in hours) and len(set(hours)) == len(hours),
            "Indica de 1 a 24 horarios diferentes.")
    import re
    require(all(re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", h) for h in hours), "Usa horarios HH:mm.")
    require(integer(body.get("fechaInicio"), -719162, 2932896), "Fecha inicial inválida.")
    require(body.get("fechaFin") is None or integer(body["fechaFin"], body["fechaInicio"], 2932896), "Fecha final inválida.")
    require(type(body.get("activo")) is bool, "Estado inválido.")

    @firestore.transactional
    def save(tx):
        device = device_ref.get(transaction=tx).to_dict()
        require(device, "Equipo no disponible.", 404)
        permitted(device, uid, edit=True)
        require(any(s["treatmentId"] == body["treatmentId"] for s in device["slots"]), "Tratamiento no asignado.", 403)
        tr = db.collection("users").document(device["ownerUid"]).collection("treatments").document(body["treatmentId"])
        old = tr.get(transaction=tx).to_dict()
        require(old and not old["deleted"], "Tratamiento no disponible.", 404)
        patient = db.collection("users").document(device["ownerUid"]).collection("patients").document(
            old["body"]["patientId"]).get(transaction=tx).to_dict()
        require(patient and not patient["deleted"], "Paciente no disponible.", 409)
        require(type(body.get("revision")) is int and old["revision"] == body["revision"], "El horario cambió; actualiza.", 409)
        next_body = {**old["body"], **{k: body[k] for k in ("horarios", "fechaInicio", "fechaFin", "activo")}}
        next_body["horarios"] = sorted(hours)
        changed = set(hours) != set(old["body"]["horarios"]) or any(next_body[k] != old["body"][k] for k in ("fechaInicio", "fechaFin", "activo"))
        next_body["scheduleRevision"] = old["body"].get("scheduleRevision", 0) + int(changed)
        tx.update(tr, {"body": next_body, "revision": old["revision"] + 1,
                       "mutationId": str(uuid.uuid4()), "updatedAt": firestore.SERVER_TIMESTAMP})
    save(db.transaction())
    return read(device_id, uid)
