import json
import secrets
import uuid
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from inventory.models import InventoryAccount, Supplier, SupplyItem
from inventory.services import record_movement
from portal.private_photos.identity import ID


class Command(BaseCommand):
    help = "Prepara inventario y consulta administrativa ficticios; exclusivamente en emuladores locales."

    def add_arguments(self, parser):
        parser.add_argument("--uid", required=True)
        parser.add_argument("--output", required=True)

    def handle(self, *args, **options):
        if not (settings.DEBUG and settings.FIREBASE_EMULATORS and settings.FIREBASE_PROJECT_ID == "demo-dispensalud-web"):
            raise CommandError("Este comando no puede ejecutarse con Firebase real ni en producción.")
        uid = options["uid"]
        if not ID.fullmatch(uid):
            raise CommandError("UID de demostración no válido.")
        output = Path(options["output"]).resolve()
        if not output.is_relative_to((settings.BASE_DIR / "build").resolve()):
            raise CommandError("Guarda el acceso ficticio solo en web/build, excluido de Git.")
        password = secrets.token_urlsafe(28)
        username = "inventario-demo-" + uid
        with transaction.atomic():
            user, _ = get_user_model().objects.get_or_create(username=username, defaults={"is_staff": True})
            user.set_password(password)
            user.save()
            user.user_permissions.set(Permission.objects.filter(content_type__app_label="inventory", codename__startswith="view_"))
            account, _ = InventoryAccount.objects.get_or_create(uid=uid)
            account.admin_user = user
            account.save(update_fields=["admin_user"])
            supplier, _ = Supplier.objects.get_or_create(owner=account, name="FICTICIO · Proveedor de demostración", defaults={"email": "insumos@example.test"})
            for name, quantity, minimum in [("FICTICIO · Insumo de organización", 12, 4), ("FICTICIO · Recambio de ejemplo", 2, 4)]:
                item, created = SupplyItem.objects.get_or_create(owner=account, name=name, presentation="Envase de demostración", defaults={"minimum_stock": minimum, "notes": "Información ficticia para la demostración local."})
                if created:
                    item.suppliers.add(supplier)
                    record_movement(account, {"item": item, "kind": "IN", "quantity": quantity,
                                             "reason": "Entrada ficticia de demostración", "request_id": uuid.uuid4()})
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps({"emuladorLocal": True, "username": username, "password": password,
                                      "ruta": "/administracion/", "nota": "Consulta de solo lectura de esta cuenta ficticia. Archivo excluido de Git."}, ensure_ascii=False, indent=2), encoding="utf-8")
        self.stdout.write("Inventario ficticio preparado. Acceso administrativo local: " + str(output))
