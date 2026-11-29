from rest_framework import serializers

from .models import MAX_STOCK, StockMovement, Supplier, SupplyItem
from .services import update_record


class StrictSerializer(serializers.ModelSerializer):
    def to_internal_value(self, data):
        if not isinstance(data, dict):
            raise serializers.ValidationError({"non_field_errors": ["Envía un objeto JSON con los campos del registro."]})
        unknown = set(data) - set(self.fields)
        readonly = {name for name in data if name in self.fields and self.fields[name].read_only}
        if unknown or readonly:
            raise serializers.ValidationError({name: "Campo no editable o desconocido." for name in unknown | readonly})
        return super().to_internal_value(data)

    def validate(self, attrs):
        if self.instance and "version" not in attrs:
            raise serializers.ValidationError({"version": "Indica la versión que estás editando."})
        if not self.instance and "version" in attrs:
            raise serializers.ValidationError({"version": "La versión inicial la asigna el servidor."})
        return attrs

    def update(self, instance, validated_data):
        return update_record(instance, validated_data)


class SupplierSerializer(StrictSerializer):
    version = serializers.IntegerField(min_value=1, required=False)
    item_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Supplier
        fields = ["id", "name", "email", "phone", "notes", "version", "item_count", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]
        validators = []  # owner is always server supplied; SQL enforces scoped uniqueness.


class SupplyItemSerializer(StrictSerializer):
    version = serializers.IntegerField(min_value=1, required=False)
    minimum_stock = serializers.IntegerField(min_value=0, max_value=MAX_STOCK, required=False)
    suppliers = serializers.PrimaryKeyRelatedField(many=True, queryset=Supplier.objects.none(), required=False)
    supplier_names = serializers.SerializerMethodField()
    low_stock = serializers.SerializerMethodField()
    has_movements = serializers.BooleanField(read_only=True, default=False)

    class Meta:
        model = SupplyItem
        fields = ["id", "name", "presentation", "unit", "minimum_stock", "balance", "notes", "suppliers",
                  "supplier_names", "low_stock", "has_movements", "version", "created_at", "updated_at"]
        read_only_fields = ["id", "balance", "created_at", "updated_at"]
        validators = []

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        owner = self.context.get("owner")
        if owner:
            self.fields["suppliers"].child_relation.queryset = Supplier.objects.filter(owner=owner)

    def get_supplier_names(self, instance):
        return [supplier.name for supplier in instance.suppliers.all()]

    def get_low_stock(self, instance):
        return instance.balance <= instance.minimum_stock

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if (self.instance and attrs.get("unit", self.instance.unit) != self.instance.unit
                and self.instance.movements.exists()):
            raise serializers.ValidationError({"unit": "Un producto con movimientos debe conservar su unidad de conteo."})
        if len(attrs.get("suppliers", [])) > 20:
            raise serializers.ValidationError({"suppliers": "Máximo 20 proveedores por producto."})
        if len({s.pk for s in attrs.get("suppliers", [])}) != len(attrs.get("suppliers", [])):
            raise serializers.ValidationError({"suppliers": "No repitas proveedores."})
        return attrs


class StockMovementSerializer(StrictSerializer):
    item = serializers.PrimaryKeyRelatedField(queryset=SupplyItem.objects.none())
    item_name = serializers.CharField(source="item.name", read_only=True)
    unit = serializers.CharField(source="item.unit", read_only=True)
    quantity = serializers.IntegerField(min_value=1, max_value=MAX_STOCK)
    request_id = serializers.UUIDField()

    class Meta:
        model = StockMovement
        fields = ["id", "item", "item_name", "unit", "kind", "quantity", "reason", "request_id", "resulting_balance", "created_at"]
        read_only_fields = ["id", "resulting_balance", "created_at"]
        validators = []

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        owner = self.context.get("owner")
        if owner:
            self.fields["item"].queryset = SupplyItem.objects.filter(owner=owner)
