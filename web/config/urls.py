from django.contrib import admin
from django.urls import include, path

from portal import views, firebase_views as firebase
from portal.private_photos import views as photos
from portal import spring_proxy
from portal import care_summary
from portal.prescription_ai import views as prescription_ai
from portal.devices import views as devices


urlpatterns = [
    path("api/devices/v1/", devices.index),
    path("api/devices/v1/accept/", devices.accept),
    path("api/devices/v1/<str:device_id>/", devices.detail),
    path("api/devices/v1/<str:device_id>/plan/", devices.plan),
    path("api/devices/v1/<str:device_id>/events/", devices.events),
    path("api/devices/v1/<str:device_id>/credential/", devices.rotate),
    path("api/devices/v1/<str:device_id>/invitations/", devices.invitation),
    path("api/devices/v1/<str:device_id>/remove-member/", devices.remove_member),
    path("api/devices/v1/<str:device_id>/schedule/", devices.schedule),
    path("api/devices/v1/<str:device_id>/control/", devices.control_status),
    path("api/devices/v1/<str:device_id>/commands/", devices.commands),
    path("api/devices/v1/<str:device_id>/exchange/", devices.exchange),
    path("administracion/", admin.site.urls),
    path("api/inventory/v1/", include("inventory.urls")),
    path("api/ai/v1/prescriptions/extract/", prescription_ai.extract),
    path("api/ai/v1/care-summary/", care_summary.summarize),
    path("inventario/", firebase.shell, {"page": "inventory"}, name="inventory"),
    path("gestion/", firebase.shell, {"page": "patients"}, name="spring_management"),
    path("api/spring/<path:endpoint>", spring_proxy.forward),
    path("api/photos/v1/", photos.index),
    path("api/photos/v1/profile/", photos.subject),
    path("api/photos/v1/patients/<str:patient_id>/", photos.subject),
    path("api/photos/v1/files/<str:photo_id>/", photos.file),
    path("salud/", firebase.health, name="health"),
    path("", views.home, name="home"),
    path("panel/", firebase.shell, name="dashboard"),
    path("cuenta/crear/", firebase.shell, {"page":"register"}, name="register"),
    path("ingresar/", firebase.shell, {"page":"login"}, name="login"),
    path("cuenta/recuperar/", firebase.shell, {"page":"reset"}, name="reset"),
    path("cuenta/verificar/", firebase.shell, {"page":"verify"}, name="verify"),
    path("salir/", firebase.shell, {"page":"logout"}, name="logout"),
    path("pacientes/", firebase.shell, {"page":"patients"}, name="patients"),
    path("tratamientos/", firebase.shell, {"page":"treatments"}, name="treatments"),
    path("historial/", firebase.shell, {"page":"history"}, name="history"),
    path("alertas/", firebase.shell, {"page":"alerts"}, name="alerts"),
    path("equipo/", firebase.shell, {"page":"device"}, name="device"),
    path("equipo/control/", firebase.shell, {"page":"device"}, name="device_control"),
    path("perfil/", firebase.shell, {"page":"profile"}, name="profile"),
]

