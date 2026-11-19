from django.contrib import admin

from .models import InventoryAccount, StockMovement, Supplier, SupplyItem


class AccountScopedAdmin(admin.ModelAdmin):
    # Inspection is allowed here; changes go through the validated ledger API.
    # Staff cannot edit ownership or bypass its concurrency and balance rules.
    def get_queryset(self, request):
        query = super().get_queryset(request).select_related("owner")
        if request.user.is_superuser:
            return query
        return query.filter(owner__admin_user=request.user)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_view_permission(self, request, obj=None):
        allowed = super().has_view_permission(request, obj)
        return allowed and (obj is None or request.user.is_superuser or obj.owner.admin_user_id == request.user.pk)


@admin.register(Supplier)
class SupplierAdmin(AccountScopedAdmin):
    list_display = ["name", "email", "phone", "version", "updated_at"]
    search_fields = ["name", "email"]
    list_filter = ["created_at"]
    readonly_fields = [field.name for field in Supplier._meta.fields]


@admin.register(SupplyItem)
class SupplyItemAdmin(AccountScopedAdmin):
    list_display = ["name", "presentation", "unit", "balance", "minimum_stock", "version"]
    list_filter = ["unit", "created_at"]
    search_fields = ["name", "presentation"]
    readonly_fields = [field.name for field in SupplyItem._meta.fields] + ["suppliers"]


@admin.register(StockMovement)
class StockMovementAdmin(AccountScopedAdmin):
    list_display = ["item", "kind", "quantity", "resulting_balance", "created_at"]
    list_filter = ["kind", "created_at"]
    search_fields = ["item__name", "reason"]
    readonly_fields = [field.name for field in StockMovement._meta.fields]

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("item")


@admin.register(InventoryAccount)
class InventoryAccountAdmin(admin.ModelAdmin):
    list_display = ["uid", "admin_user", "created_at"]
    search_fields = ["uid", "admin_user__username"]
    readonly_fields = ["uid", "created_at"]

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.site_header = "Dispensalud · Administración"
admin.site.site_title = "Administración Dispensalud"
admin.site.index_title = "Consulta de inventario manual"
