import re

from django.db import transaction
from django.db.models import Count, Exists, F, OuterRef, Q
from django.db.models.deletion import ProtectedError
from django.shortcuts import get_object_or_404
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .exceptions import Conflict
from .models import InventoryAccount, StockMovement, Supplier, SupplyItem
from .serializers import StockMovementSerializer, SupplierSerializer, SupplyItemSerializer
from .services import record_movement


class OwnedViewSet(viewsets.GenericViewSet):
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        allowed = {"page", "page_size", "search"} | ({"item"} if self.basename == "movement" else set())
        if set(request.query_params) - allowed or any(len(v) > 160 for v in request.query_params.values()):
            raise serializers.ValidationError("Parámetros de búsqueda no válidos.")
        self.owner, _ = InventoryAccount.objects.get_or_create(uid=request.user.uid)

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "owner": self.owner}

    def perform_create(self, serializer):
        limit = 200 if serializer.Meta.model is Supplier else 1000
        if serializer.Meta.model.objects.filter(owner=self.owner).count() >= limit:
            raise serializers.ValidationError("Se alcanzó el límite de registros de esta cuenta.")
        serializer.save(owner=self.owner)


class MutableViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                     mixins.UpdateModelMixin, mixins.DestroyModelMixin, OwnedViewSet):
    def perform_create(self, serializer):
        with transaction.atomic():
            OwnedViewSet.perform_create(self, serializer)

    def perform_destroy(self, instance):
        # Optimistic concurrency also applies to delete, and relation checks run
        # within the same transaction as deletion.
        match = self.request.headers.get("If-Match", "")
        if not re.fullmatch(r'"[1-9][0-9]{0,9}"', match):
            raise serializers.ValidationError("Para eliminar, envía If-Match con la versión entre comillas.")
        with transaction.atomic():
            current = get_object_or_404(type(instance).objects.filter(owner=self.owner).select_for_update(), pk=instance.pk)
            if current.version != int(match.strip('"')):
                raise Conflict()
            if isinstance(current, Supplier) and current.items.exists():
                raise Conflict("El proveedor tiene productos asociados. Retira primero esas relaciones.")
            try:
                current.delete()
            except ProtectedError:
                raise Conflict("El producto tiene movimientos. Conserva su historial; no se puede eliminar.") from None


class SupplierViewSet(MutableViewSet):
    serializer_class = SupplierSerializer

    def get_queryset(self):
        query = Supplier.objects.filter(owner=self.owner).annotate(item_count=Count("items"))
        search = self.request.query_params.get("search", "").strip()
        return query.filter(Q(name__icontains=search) | Q(email__icontains=search)).order_by("name", "id")


class SupplyItemViewSet(MutableViewSet):
    serializer_class = SupplyItemSerializer

    def get_queryset(self):
        query = SupplyItem.objects.filter(owner=self.owner).prefetch_related("suppliers").annotate(
            has_movements=Exists(StockMovement.objects.filter(item_id=OuterRef("pk"))))
        search = self.request.query_params.get("search", "").strip()
        return query.filter(Q(name__icontains=search) | Q(presentation__icontains=search))


class StockMovementViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, OwnedViewSet):
    serializer_class = StockMovementSerializer

    def get_queryset(self):
        query = StockMovement.objects.filter(owner=self.owner).select_related("item")
        if item := self.request.query_params.get("item"):
            uuid_field = serializers.UUIDField()
            query = query.filter(item_id=uuid_field.run_validation(item))
        search = self.request.query_params.get("search", "").strip()
        return query.filter(Q(reason__icontains=search) | Q(item__name__icontains=search))

    def create(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        movement, created = record_movement(self.owner, serializer.validated_data)
        return Response(self.get_serializer(movement).data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


@api_view(["GET"])
def overview(request):
    if request.query_params:
        raise serializers.ValidationError("Este resumen no admite parámetros.")
    items = SupplyItem.objects.filter(owner__uid=request.user.uid)
    counts = items.aggregate(products=Count("id"), low_stock=Count("id", filter=Q(balance__lte=F("minimum_stock"))))
    return Response({**counts, "suppliers": Supplier.objects.filter(owner__uid=request.user.uid).count(),
                     "movements": StockMovement.objects.filter(owner__uid=request.user.uid).count()})
