import copy
import hashlib
from datetime import datetime, timezone
from unittest.mock import patch
from django.test import SimpleTestCase
from django.core.management import call_command, CommandError
from io import StringIO
from portal.devices import domain, store


class Snapshot:
    def __init__(self, data):
        self.exists = data is not None
        self.data = copy.deepcopy(data)
    def to_dict(self):
        return copy.deepcopy(self.data)


class Reference:
    def __init__(self, db, path):
        self.db, self.path = db, path
    def collection(self, key):
        return Reference(self.db, self.path + "/" + key)
    def document(self, key):
        return Reference(self.db, self.path + "/" + key)
    def get(self, transaction=None):
        return Snapshot(self.db.data.get(self.path))


class Transaction:
    def update(self, ref, data):
        ref.db.data[ref.path].update(copy.deepcopy(data))
    def set(self, ref, data):
        ref.db.data[ref.path] = copy.deepcopy(data)
    def create(self, ref, data):
        if ref.path in ref.db.data:
            raise AssertionError("duplicate create")
        self.set(ref, data)


class Database:
    def __init__(self, data):
        self.data = data
    def collection(self, name):
        return Reference(self, name)
    def transaction(self):
        return Transaction()


class DeviceDomainTests(SimpleTestCase):
    def setUp(self):
        self.now = int(datetime(2026, 11, 23, 13, 0, tzinfo=timezone.utc).timestamp() * 1000)
        self.day = (datetime(2026, 11, 23).date() - datetime(1970, 1, 1).date()).days
        self.patients = {"p1": {"deleted": False, "body": {"nombre": "Persona Uno"}}}
        self.treatments = {"t1": {"deleted": False, "body": {
            "patientId": "p1", "medicamento": "Contenido A", "horarios": ["08:00", "20:00"],
            "fechaInicio": self.day, "fechaFin": None, "activo": True, "compartimento": 1}}}
        self.slots = [{"slot": i, "treatmentId": "t1" if i == 1 else None, "stock": 10,
                       "units": 2, "threshold": 3, "decrementOnAccess": True} for i in range(1, 5)]

    def test_exactly_four_physical_slots(self):
        with self.assertRaises(domain.DeviceError):
            domain.validate_slots(self.slots[:3], self.patients, self.treatments)

    def test_treatment_must_match_physical_slot(self):
        self.treatments["t1"]["body"]["compartimento"] = 28
        with self.assertRaises(domain.DeviceError):
            domain.validate_slots(self.slots, self.patients, self.treatments)

    def test_deleted_patient_cannot_be_assigned(self):
        self.patients["p1"]["deleted"] = True
        with self.assertRaises(domain.DeviceError):
            domain.validate_slots(self.slots, self.patients, self.treatments)

    def test_boolean_is_not_stock_quantity(self):
        self.slots[0]["stock"] = True
        with self.assertRaises(domain.DeviceError):
            domain.validate_slots(self.slots, self.patients, self.treatments)

    def test_lima_schedule_and_label_edit_keep_identity(self):
        slots = domain.validate_slots(self.slots, self.patients, self.treatments)
        plan = domain.compile_plan("box", {"slots": slots}, self.patients, self.treatments, self.now)
        self.assertEqual(plan[0]["at"], self.now)  # 08:00 Peru is 13:00 UTC.
        self.treatments["t1"]["body"]["medicamento"] = "Etiqueta corregida"
        changed = domain.compile_plan("box", {"slots": slots}, self.patients, self.treatments, self.now)
        self.assertEqual(plan[0]["id"], changed[0]["id"])
        self.assertNotEqual(plan[0]["label"], changed[0]["label"])

    def test_inactive_treatment_creates_no_alarm(self):
        slots = domain.validate_slots(self.slots, self.patients, self.treatments)
        self.treatments["t1"]["body"]["activo"] = False
        self.assertEqual(domain.compile_plan("box", {"slots": slots}, self.patients, self.treatments, self.now), [])

    def test_stock_never_becomes_negative(self):
        self.assertEqual(domain.stock_after(1, 2), 0)

    def test_hand_estimates_require_one_unit_and_validate_even_unassigned_modes(self):
        self.slots[0]['stockMode'] = 'HAND_ACCESS'
        with self.assertRaises(domain.DeviceError):
            domain.validate_slots(self.slots, self.patients, self.treatments)
        self.slots[0]['units'] = 1
        self.assertEqual(domain.validate_slots(self.slots, self.patients, self.treatments)[0]['stockMode'], 'HAND_ACCESS')
        for invalid in ({}, [], 'UNSUPPORTED'):
            with self.subTest(invalid=invalid):
                self.slots[1]['stockMode'] = invalid
                with self.assertRaises(domain.DeviceError):
                    domain.validate_slots(self.slots, self.patients, self.treatments)

    def test_viewer_cannot_configure(self):
        with self.assertRaises(domain.DeviceError):
            store.permitted({"enabled": True, "members": {"u": "viewer"}}, "u", edit=True)

    def test_changing_presentation_does_not_grant_device_permission(self):
        with self.assertRaises(domain.DeviceError):
            store.permitted({"enabled": True, "members": {"other": "owner"}}, "u", edit=True)


class DeviceEventTests(SimpleTestCase):
    def setUp(self):
        self.secret = "test-device-secret-with-at-least-thirty-characters"
        self.device_id = "b" * 24
        self.occurrence = {"id": "a"*64, "at": 1000000, "slot": 1,
                           "patientId": "p1", "treatmentId": "t1", "units": 2, "decrementOnAccess": True}
        self.event = {"id": "a"*64+"-ACCESS", "occurrenceId": "a"*64, "slot": 1,
                      "kind": "ACCESS", "observedAt": 1001000, "uptimeMs": 250, "bootId": "boot-1"}
        self.path = "pillboxes/" + self.device_id
        self.db = Database({self.path: {"enabled": True, "credentialHash": hashlib.sha256(self.secret.encode()).hexdigest(),
            "revision": 1, "slots": [{"treatmentId": "t1", "stock": 10}]},
            self.path + "/occurrences/" + self.occurrence["id"]: self.occurrence})
        self.client_patch = patch.object(store, "client", return_value=self.db)
        self.tx_patch = patch("google.cloud.firestore.transactional", side_effect=lambda fn: fn)
        self.time_patch = patch.object(store, "now_ms", return_value=2000000)
        self.client_patch.start(); self.tx_patch.start(); self.time_patch.start()
        self.addCleanup(self.client_patch.stop); self.addCleanup(self.tx_patch.stop); self.addCleanup(self.time_patch.stop)

    def test_retry_does_not_decrement_stock_twice(self):
        first = store.ingest(self.device_id, self.secret, self.event)
        second = store.ingest(self.device_id, self.secret, self.event)
        self.assertFalse(first["duplicate"])
        self.assertTrue(second["duplicate"])
        self.assertEqual(self.db.data[self.path]["slots"][0]["stock"], 8)
        self.assertEqual(len([p for p in self.db.data if "/stockLedger/" in p]), 1)

    def test_same_identity_with_changed_payload_is_rejected(self):
        store.ingest(self.device_id, self.secret, self.event)
        with self.assertRaises(domain.DeviceError):
            store.ingest(self.device_id, self.secret, {**self.event, "observedAt": 1002000})
        self.assertEqual(self.db.data[self.path]["slots"][0]["stock"], 8)

    def test_sensor_access_does_not_write_manual_dose_events(self):
        store.ingest(self.device_id, self.secret, self.event)
        self.assertFalse(any("/doseEvents/" in p for p in self.db.data))

    def test_scheduled_access_does_not_debit_again_when_hand_mode_is_enabled(self):
        self.db.data[self.path]['slots'][0]['stockMode'] = 'HAND_ACCESS'
        saved = store.ingest(self.device_id, self.secret, self.event)
        self.assertFalse(saved['duplicate'])
        self.assertEqual(self.db.data[self.path]['slots'][0]['stock'], 10)
        self.assertFalse(any('/stockLedger/' in path or '/doseEvents/' in path for path in self.db.data))

    def test_no_decrement_without_opt_in(self):
        self.db.data[self.path+"/occurrences/"+self.occurrence["id"]]["decrementOnAccess"] = False
        store.ingest(self.device_id, self.secret, self.event)
        self.assertEqual(self.db.data[self.path]["slots"][0]["stock"], 10)

    def test_reassignment_does_not_decrement_another_treatment(self):
        self.db.data[self.path]["slots"][0]["treatmentId"] = "t2"
        store.ingest(self.device_id, self.secret, self.event)
        self.assertEqual(self.db.data[self.path]["slots"][0]["stock"], 10)

    def test_wrong_secret_rejected(self):
        with self.assertRaises(domain.DeviceError):
            store.ingest(self.device_id, "x"*40, self.event)

    def test_unknown_schedule_kept_for_review(self):
        with self.assertRaises(domain.DeviceError):
            store.ingest(self.device_id, self.secret, {**self.event, "occurrenceId": "c"*64})

    def test_offline_reboot_without_clock_stores_unknown_observed_time(self):
        store.ingest(self.device_id, self.secret, {**self.event, "observedAt": None})
        saved = self.db.data[self.path+"/events/"+self.event["id"]]
        self.assertIsNone(saved["observedAt"])
        self.assertEqual(saved["receivedAt"], 2000000)
        self.assertTrue(saved["stockReviewRequired"])
        self.assertEqual(self.db.data[self.path]["slots"][0]["stock"], 10)

    def test_delayed_event_before_recount_does_not_decrement_new_inventory(self):
        self.db.data[self.path]["slots"][0]["stockSetAt"] = 1500000
        store.ingest(self.device_id, self.secret, self.event)
        self.assertEqual(self.db.data[self.path]["slots"][0]["stock"], 10)
        self.assertTrue(self.db.data[self.path+"/events/"+self.event["id"]]["stockReviewRequired"])

    def test_late_access_is_labelled_without_confirming_ingestion(self):
        store.ingest(self.device_id, self.secret, {**self.event, "observedAt": 1100000})
        self.assertTrue(self.db.data[self.path+"/events/"+self.event["id"]]["late"])

    def test_silencing_does_not_decrement_stock(self):
        event = {**self.event, "kind": "SILENCED", "id": self.occurrence["id"]+"-SILENCED"}
        store.ingest(self.device_id, self.secret, event)
        self.assertEqual(self.db.data[self.path]["slots"][0]["stock"], 10)


class DeviceEndpointTests(SimpleTestCase):
    def test_missing_authentication_rejected(self):
        response = self.client.get("/api/devices/v1/")
        self.assertEqual(response.status_code, 401)
        self.assertIn("equipos", response.json()["error"])
        self.assertNotIn("fotos", response.json()["error"])

    @patch("portal.devices.views.authenticate")
    def test_identity_failures_preserve_status_without_photo_or_upstream_details(self, auth):
        from portal.private_photos.errors import PhotoError
        for status in [403, 503]:
            auth.side_effect = PhotoError("identity", "private-photo-provider-detail", status)
            response = self.client.get("/api/devices/v1/")
            self.assertEqual(response.status_code, status)
            self.assertNotIn("private-photo-provider-detail", response.json()["error"])
            self.assertNotIn("fotos", response.json()["error"])

    def test_device_tokens_not_accepted_in_query_string(self):
        self.assertEqual(self.client.get("/api/devices/v1/box/plan/?secret=example").status_code, 400)

    @patch("portal.devices.views.authenticate", return_value=("u", "token"))
    def test_disabled_integration_does_not_fall_back_to_open_storage(self, auth):
        with patch.dict("os.environ", {"DISPENSALUD_DEVICES_ENABLED": "0"}):
            with patch.object(store, "_client", None):
                self.assertEqual(self.client.get("/api/devices/v1/").status_code, 503)

    @patch("portal.devices.views.authenticate", return_value=("u", "token"))
    def test_invalid_json_rejected(self, auth):
        self.assertEqual(self.client.post("/api/devices/v1/", "[", content_type="application/json").status_code, 400)


class DeviceDeploymentCheckTests(SimpleTestCase):
    @patch("portal.management.commands.check_devices.client")
    def test_read_only_check_does_not_print_documents(self, client):
        client.return_value.collection.return_value.limit.return_value.stream.return_value = [{"secret": "private-example"}]
        output = StringIO()
        call_command("check_devices", stdout=output)
        self.assertIn("lectura de Firestore autorizada", output.getvalue())
        self.assertNotIn("private-example", output.getvalue())
        client.return_value.collection.assert_called_once_with("pillboxes")
        client.return_value.collection.return_value.limit.assert_called_once_with(1)
        client.return_value.collection.return_value.document.assert_not_called()

    @patch("portal.management.commands.check_devices.client", side_effect=RuntimeError("sensitive-detail"))
    def test_upstream_failure_hides_sensitive_details(self, client):
        with self.assertRaises(CommandError) as error:
            call_command("check_devices")
        self.assertNotIn("sensitive-detail", str(error.exception))

    @patch("portal.management.commands.check_devices.client", side_effect=domain.DeviceError("Integración desactivada.", 503))
    def test_configuration_failure_is_reported(self, client):
        with self.assertRaisesMessage(CommandError, "Integración desactivada."):
            call_command("check_devices")
