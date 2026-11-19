from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone

from .exceptions import Conflict
from .models import MAX_STOCK, StockMovement, SupplyItem


def check_replay(previous, values):
    if (previous.item_id != values["item"].id or previous.kind != values["kind"] or
            previous.quantity != values["quantity"] or previous.reason != values["reason"]):
        raise Conflict("Ese identificador de envío ya se usó con otros datos.")
    return previous, False


def record_movement(owner, values):
    # The ledger and balance commit together. Retrying an uncertain HTTP result
    # with the same request_id cannot apply a second movement.
    previous = StockMovement.objects.filter(owner=owner, request_id=values["request_id"]).first()
    if previous:
        return check_replay(previous, values)
    try:
        with transaction.atomic():
            quantity = values["quantity"]
            candidates = SupplyItem.objects.filter(owner=owner, pk=values["item"].pk)
            if values["kind"] == StockMovement.Kind.OUT:
                candidates = candidates.filter(balance__gte=quantity)
                delta = -quantity
            else:
                candidates = candidates.filter(balance__lte=MAX_STOCK - quantity)
                delta = quantity
            if candidates.update(balance=F("balance") + delta, version=F("version") + 1,
                                 updated_at=timezone.now()) != 1:
                previous = StockMovement.objects.filter(owner=owner, request_id=values["request_id"]).first()
                if previous:
                    return check_replay(previous, values)
                raise Conflict("Existencias insuficientes o límite de almacenamiento alcanzado. Recarga el producto.")
            item = SupplyItem.objects.get(owner=owner, pk=values["item"].pk)
            movement = StockMovement.objects.create(owner=owner, **values, resulting_balance=item.balance)
            return movement, True
    except IntegrityError:
        # A concurrent replay may win the unique constraint; its transaction
        # already updated the balance. Our entire transaction was rolled back.
        previous = StockMovement.objects.filter(owner=owner, request_id=values["request_id"]).first()
        if previous:
            return check_replay(previous, values)
        raise


def update_record(instance, values):
    version = values.pop("version")
    suppliers = values.pop("suppliers", None)
    with transaction.atomic():
        changed = type(instance).objects.filter(pk=instance.pk, owner=instance.owner, version=version).update(
            **values, version=F("version") + 1, updated_at=timezone.now())
        if changed != 1:
            raise Conflict()
        if suppliers is not None:
            instance.suppliers.set(suppliers)
        instance.refresh_from_db()
        return instance
