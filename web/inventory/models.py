import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q


MAX_STOCK = 1_000_000


class InventoryAccount(models.Model):
    uid = models.CharField(max_length=128, unique=True, editable=False)
    # Explicit, optional association for staff read access. Firebase remains the
    # only identity accepted by the application API.
    admin_user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True,
                                     on_delete=models.SET_NULL, related_name="inventory_account")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.uid


class OwnedRecord(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(InventoryAccount, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True


class Supplier(OwnedRecord):
    name = models.CharField("nombre", max_length=120)
    email = models.EmailField("correo", blank=True)
    phone = models.CharField("teléfono", max_length=40, blank=True)
    notes = models.CharField("notas", max_length=1000, blank=True)
    version = models.PositiveIntegerField(default=1, editable=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [models.UniqueConstraint(fields=["owner", "name"], name="inventory_supplier_name")]

    def __str__(self):
        return self.name


class SupplyItem(OwnedRecord):
    class Unit(models.TextChoices):
        UNIT = "UNIT", "Unidades"
        BOX = "BOX", "Cajas"
        BOTTLE = "BOTTLE", "Frascos"

    name = models.CharField("producto", max_length=120)
    presentation = models.CharField("presentación", max_length=120, blank=True)
    unit = models.CharField("unidad", choices=Unit.choices, max_length=10, default=Unit.UNIT)
    minimum_stock = models.PositiveIntegerField("mínimo", default=0)
    balance = models.PositiveIntegerField("existencias", default=0, editable=False)
    notes = models.CharField("notas", max_length=1000, blank=True)
    suppliers = models.ManyToManyField(Supplier, blank=True, related_name="items")
    version = models.PositiveIntegerField(default=1, editable=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(fields=["owner", "name", "presentation"], name="inventory_item_name"),
            models.CheckConstraint(condition=Q(balance__gte=0, balance__lte=MAX_STOCK), name="inventory_balance_bounds"),
            models.CheckConstraint(condition=Q(minimum_stock__lte=MAX_STOCK), name="inventory_minimum_bound"),
        ]

    def __str__(self):
        return self.name


class StockMovement(OwnedRecord):
    class Kind(models.TextChoices):
        IN = "IN", "Entrada"
        OUT = "OUT", "Salida"

    item = models.ForeignKey(SupplyItem, on_delete=models.PROTECT, related_name="movements")
    kind = models.CharField("tipo", choices=Kind.choices, max_length=3)
    quantity = models.PositiveIntegerField("cantidad")
    reason = models.CharField("motivo", max_length=240)
    request_id = models.UUIDField(editable=False)
    resulting_balance = models.PositiveIntegerField("saldo resultante", editable=False)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["owner", "-created_at"], name="inventory_owner_date")]
        constraints = [
            models.UniqueConstraint(fields=["owner", "request_id"], name="inventory_movement_request"),
            models.CheckConstraint(condition=Q(quantity__gte=1, quantity__lte=MAX_STOCK), name="inventory_quantity_bounds"),
            models.CheckConstraint(condition=Q(resulting_balance__lte=MAX_STOCK), name="inventory_result_bound"),
            models.CheckConstraint(condition=Q(kind__in=["IN", "OUT"]), name="inventory_movement_kind"),
        ]
