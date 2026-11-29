from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("items", views.SupplyItemViewSet, basename="item")
router.register("suppliers", views.SupplierViewSet, basename="supplier")
router.register("movements", views.StockMovementViewSet, basename="movement")
urlpatterns = [path("overview/", views.overview, name="inventory-overview"), *router.urls]
