import uuid
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.core.management import call_command, CommandError
from rest_framework.test import APIClient

from portal.private_photos.errors import PhotoError
from .authentication import FirebasePrincipal
from .models import InventoryAccount, StockMovement, Supplier, SupplyItem


class InventoryAPITests(TestCase):
    def setUp(self):
        self.a = InventoryAccount.objects.create(uid="account-a")
        self.b = InventoryAccount.objects.create(uid="account-b")
        self.api = APIClient()
        self.api.force_authenticate(FirebasePrincipal(self.a.uid))
        self.base = "/api/inventory/v1/"

    def post(self, path, body):
        return self.api.post(self.base + path, body, format="json")

    def item(self, name="Producto ficticio"):
        response = self.post("items/", {"name": name, "minimum_stock": 2})
        self.assertEqual(response.status_code, 201, response.data)
        return response.json()

    def movement(self, item, kind="IN", quantity=5, request_id=None):
        return self.post("movements/", {"item": item["id"], "kind": kind, "quantity": quantity,
                                        "reason": "Prueba ficticia", "request_id": str(request_id or uuid.uuid4())})

    def test_full_crud_and_stale_version_preserves_current_data(self):
        supplier = self.post("suppliers/", {"name": "Proveedor ficticio", "email": "supply@example.test"})
        self.assertEqual(supplier.status_code, 201)
        item = self.post("items/", {"name": "Producto", "suppliers": [supplier.data["id"]]}).json()
        url = self.base + "items/" + item["id"] + "/"
        self.assertEqual(self.api.get(url).data["supplier_names"], ["Proveedor ficticio"])
        edited = self.api.put(url, {"name": "Producto actualizado", "version": 1}, format="json")
        self.assertEqual(edited.status_code, 200, edited.data)
        self.assertEqual(edited.data["version"], 2)
        self.assertEqual(self.api.put(url, {"name": "Obsoleto", "version": 1}, format="json").status_code, 409)
        self.assertEqual(self.api.get(url).data["name"], "Producto actualizado")
        self.assertEqual(self.api.delete(url).status_code, 400)
        self.assertEqual(self.api.delete(url, HTTP_IF_MATCH='"1"').status_code, 409)
        self.assertEqual(self.api.delete(url, HTTP_IF_MATCH='"2"').status_code, 204)
        self.assertEqual(self.api.get(url).status_code, 404)
        self.assertEqual(self.api.delete(self.base + f"suppliers/{supplier.data['id']}/", HTTP_IF_MATCH='"1"').status_code, 204)

    def test_supplier_update_and_relation_delete_guard(self):
        supplier = self.post("suppliers/", {"name": "Proveedor"}).json()
        url = self.base + f"suppliers/{supplier['id']}/"
        self.assertEqual(self.api.put(url, {"name": "Proveedor revisado", "phone": "000", "version": 1}, format="json").status_code, 200)
        self.post("items/", {"name": "Asociado", "suppliers": [supplier["id"]]})
        self.assertEqual(self.api.delete(url, HTTP_IF_MATCH='"2"').status_code, 409)
        self.assertEqual(Supplier.objects.get(pk=supplier["id"]).name, "Proveedor revisado")

    def test_accounts_cannot_list_read_update_delete_or_reference_each_other(self):
        foreign_supplier = Supplier.objects.create(owner=self.b, name="Privado B")
        foreign_item = SupplyItem.objects.create(owner=self.b, name="Privado B")
        for resource, row in [("suppliers", foreign_supplier), ("items", foreign_item)]:
            url = self.base + f"{resource}/{row.pk}/"
            self.assertEqual(self.api.get(url).status_code, 404)
            self.assertEqual(self.api.put(url, {"name": "Intrusión", "version": 1}, format="json").status_code, 404)
            self.assertEqual(self.api.delete(url, HTTP_IF_MATCH='"1"').status_code, 404)
            self.assertEqual(self.api.get(self.base + resource + "/").data["count"], 0)
        self.assertEqual(self.post("items/", {"name": "Cruce", "suppliers": [str(foreign_supplier.pk)]}).status_code, 400)
        self.assertEqual(self.movement({"id": str(foreign_item.pk)}).status_code, 400)
        self.assertEqual(self.post("items/", {"name": "Suplantación", "owner": self.b.pk}).status_code, 400)
        self.assertEqual(self.post("items/", {"name": "Suplantación", "uid": self.b.uid}).status_code, 400)

    def test_ledger_atomic_balance_and_idempotent_retry(self):
        item = self.item()
        key = uuid.uuid4()
        first = self.movement(item, quantity=8, request_id=key)
        self.assertEqual(first.status_code, 201, first.data)
        replay = self.movement(item, quantity=8, request_id=key)
        self.assertEqual(replay.status_code, 200)
        self.assertEqual(first.data["id"], replay.data["id"])
        self.assertEqual(self.movement(item, quantity=9, request_id=key).status_code, 409)
        self.assertEqual(self.movement(item, "OUT", 9).status_code, 409)
        self.assertEqual(self.movement(item, "OUT", 3).status_code, 201)
        self.assertEqual(SupplyItem.objects.get(pk=item["id"]).balance, 5)
        self.assertEqual(StockMovement.objects.count(), 2)
        self.assertEqual(StockMovement.objects.order_by("created_at").last().resulting_balance, 5)
        url = self.base + f"movements/{first.data['id']}/"
        self.assertEqual(self.api.put(url, {}, format="json").status_code, 405)
        self.assertEqual(self.api.delete(url).status_code, 405)
        self.assertEqual(self.api.delete(self.base + f"items/{item['id']}/", HTTP_IF_MATCH='"3"').status_code, 409)

    def test_movement_ownership_and_overview(self):
        item = self.item()
        movement = self.movement(item).json()
        summary = self.api.get(self.base + "overview/").json()
        self.assertEqual(summary, {"products": 1, "low_stock": 0, "suppliers": 0, "movements": 1})
        self.api.force_authenticate(FirebasePrincipal(self.b.uid))
        self.assertEqual(self.api.get(self.base + f"movements/{movement['id']}/").status_code, 404)
        self.assertEqual(self.api.get(self.base + "movements/").data["count"], 0)
        self.assertEqual(self.api.get(self.base + f"movements/?item={item['id']}").data["count"], 0)

    def test_bad_inputs_are_400_and_balance_is_server_owned(self):
        item = self.item()
        for values in [{"name": ""}, {"name": "x", "minimum_stock": -1}, {"name": "x", "minimum_stock": 1000001},
                       {"name": "x", "balance": 4}, {"name": "x", "unit": "ml"}, {"name": "x", "version": 1}, []]:
            self.assertEqual(self.post("items/", values).status_code, 400, values)
        self.assertEqual(self.api.put(self.base + f"items/{item['id']}/", {"name": "Sin versión"}, format="json").status_code, 400)
        for quantity in [0, -1, 1000001, 1.25, True]:
            self.assertEqual(self.movement(item, quantity=quantity).status_code, 400, quantity)
        self.assertEqual(self.post("suppliers/", {"name": "x", "email": "invalid"}).status_code, 400)
        self.assertEqual(self.api.get(self.base + "items/?token=forbidden").status_code, 400)
        self.assertEqual(self.api.get(self.base + "items/?owner=foreign").status_code, 400)
        self.assertEqual(self.api.get(self.base + "movements/?item=invalid").status_code, 400)

    def test_uniqueness_and_stock_bounds(self):
        item = self.item()
        self.assertEqual(self.post("items/", {"name": item["name"]}).status_code, 409)
        self.assertEqual(self.movement(item, quantity=1000000).status_code, 201)
        self.assertEqual(self.movement(item, quantity=1).status_code, 409)
        self.assertEqual(SupplyItem.objects.get(pk=item["id"]).balance, 1000000)
        self.assertEqual(self.api.patch(self.base + f"items/{item['id']}/", {"unit": "BOX", "version": 2}, format="json").status_code, 400)

    def test_search_pagination_and_bounded_query_count(self):
        supplier = Supplier.objects.create(owner=self.a, name="Proveedor")
        for n in range(25):
            item = SupplyItem.objects.create(owner=self.a, name=f"Ficticio {n:02d}")
            item.suppliers.add(supplier)
        with CaptureQueriesContext(connection) as queries:
            response = self.api.get(self.base + "items/")
        self.assertLessEqual(len(queries), 5)
        self.assertEqual(response.data["count"], 25)
        self.assertEqual(len(response.data["results"]), 20)
        self.assertEqual(len(self.api.get(self.base + "items/?page=2").data["results"]), 5)
        self.assertEqual(self.api.get(self.base + "items/?search=Ficticio%2003").data["count"], 1)

    def test_json_size_content_type_and_syntax_limits(self):
        self.assertEqual(self.api.post(self.base + "items/", '{"name":', content_type="application/json").status_code, 400)
        self.assertEqual(self.api.post(self.base + "items/", '{"name":"' + 'x' * 65536 + '"}', content_type="application/json").status_code, 400)
        self.assertEqual(self.api.post(self.base + "items/", 'name=x', content_type="text/plain").status_code, 415)

    @override_settings(DEBUG=False, FIREBASE_EMULATORS=False)
    def test_demo_command_cannot_create_production_administrators(self):
        with self.assertRaises(CommandError):
            call_command("seed_inventory_demo", uid=self.a.uid, output="forbidden.json")
        self.assertEqual(get_user_model().objects.count(), 0)

    @override_settings(CORS_ALLOWED_ORIGINS=["http://localhost:5173"])
    def test_cors_allowlist_and_no_cookie_identity(self):
        allowed = self.api.options(self.base + "items/", HTTP_ORIGIN="http://localhost:5173", HTTP_ACCESS_CONTROL_REQUEST_METHOD="PUT", HTTP_ACCESS_CONTROL_REQUEST_HEADERS="authorization,content-type,if-match")
        self.assertEqual(allowed.headers["Access-Control-Allow-Origin"], "http://localhost:5173")
        self.assertNotIn("Access-Control-Allow-Credentials", allowed.headers)
        rejected = self.api.options(self.base + "items/", HTTP_ORIGIN="https://foreign.example", HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST")
        self.assertNotIn("Access-Control-Allow-Origin", rejected.headers)
        admin = get_user_model().objects.create_user("admin-test", password="Only-fictitious-2026", is_staff=True)
        self.api.force_authenticate(user=None)
        self.api.force_login(admin)
        self.assertEqual(self.api.get(self.base + "items/").status_code, 401)

    @patch("inventory.authentication.identity.authenticate")
    def test_shared_verifier_and_auth_failures(self, authenticate):
        self.api.force_authenticate(user=None)
        for code in [401, 403, 503]:
            authenticate.side_effect = PhotoError("test", "Ignored photo-specific text", code)
            response = self.api.get(self.base + "items/")
            self.assertEqual(response.status_code, code)
            self.assertNotIn("foto", response.json()["detail"])
        authenticate.side_effect = None
        authenticate.return_value = (self.a.uid, "not-returned-to-client")
        self.assertEqual(self.api.get(self.base + "items/?search=ficticio").status_code, 200)
        authenticate.assert_called_with(self.api.get(self.base + "items/").renderer_context["request"], allow_query=True)

    @patch("inventory.views.SupplyItem.objects.filter", side_effect=RuntimeError("private detail"))
    def test_unexpected_failure_has_safe_500_json(self, query):
        response = self.api.get(self.base + "items/")
        self.assertEqual(response.status_code, 500)
        self.assertNotIn("private detail", response.content.decode())


class InventoryAdminTests(TestCase):
    def test_staff_is_read_only_and_scoped_to_linked_firebase_account(self):
        user = get_user_model().objects.create_user("inventory-staff", password="Fictitious-only-2026", is_staff=True)
        user.user_permissions.add(*Permission.objects.filter(content_type__app_label="inventory", codename__startswith="view_"))
        a = InventoryAccount.objects.create(uid="staff-account", admin_user=user)
        b = InventoryAccount.objects.create(uid="other-account")
        item_a = SupplyItem.objects.create(owner=a, name="VISIBLE FICTICIO")
        item_b = SupplyItem.objects.create(owner=b, name="HIDDEN FICTICIO")
        self.client.force_login(user)
        response = self.client.get("/administracion/inventory/supplyitem/")
        self.assertContains(response, "VISIBLE FICTICIO")
        self.assertNotContains(response, "HIDDEN FICTICIO")
        self.assertContains(response, "searchbar")
        self.assertContains(response, "changelist-filter")
        self.assertEqual(self.client.get(f"/administracion/inventory/supplyitem/{item_b.pk}/change/").status_code, 302)
        self.assertEqual(self.client.post(f"/administracion/inventory/supplyitem/{item_a.pk}/change/", {"balance": 999}).status_code, 403)
        self.assertEqual(self.client.get("/administracion/inventory/supplyitem/add/").status_code, 403)
        self.assertEqual(SupplyItem.objects.get(pk=item_a.pk).balance, 0)
