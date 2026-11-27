import json
import logging
from functools import wraps
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from portal.private_photos.identity import authenticate
from portal.private_photos.errors import PhotoError
from . import store, control
from .domain import DeviceError, require

log = logging.getLogger(__name__)


def endpoint(methods, device=False):
    def decorate(fn):
        @csrf_exempt
        @wraps(fn)
        def dispatch(request, **kwargs):
            try:
                require(request.method in methods, "Método no permitido.", 405)
                require(not request.GET, "No se admiten parámetros en la URL.")
                require(len(request.body) <= 16384, "Solicitud demasiado grande.", 413)
                body = {}
                if request.method != "GET":
                    require(request.content_type == "application/json", "Envía JSON.", 415)
                    try:
                        body = json.loads(request.body)
                    except (ValueError, UnicodeError):
                        raise DeviceError("JSON inválido.") from None
                    require(isinstance(body, dict), "Envía un objeto JSON.")
                if device:
                    header = request.headers.get("Authorization", "")
                    require(header.startswith("Bearer ") and len(header) <= 140, "Credencial inválida.", 401)
                    identity = header[7:]
                else:
                    identity, _ = authenticate(request)
                result = fn(request, identity, body, **kwargs)
                response = JsonResponse(result, json_dumps_params={"ensure_ascii": False})
            except PhotoError as error:
                messages = {401: "Inicia sesión para acceder a tus equipos.",
                            403: "Verifica tu correo para acceder a tus equipos."}
                response = JsonResponse({"error": messages.get(error.status, "No se pudo verificar la identidad para acceder al equipo.")},
                                        status=error.status)
            except DeviceError as error:
                response = JsonResponse({"error": getattr(error, "message", str(error))}, status=getattr(error, "status", 400))
            except Exception:
                # No exception messages: upstream errors can include credential paths.
                log.error("Device integration request failed (%s)", request.method)
                response = JsonResponse({"error": "Servicio de equipos no disponible. Revisa la configuración del servidor."}, status=503)
            response["Cache-Control"] = "no-store"
            response["X-Content-Type-Options"] = "nosniff"
            return response
        return dispatch
    return decorate


@endpoint({"GET", "POST"})
def index(request, uid, body):
    return {"devices": store.list_devices(uid)} if request.method == "GET" else store.create(uid, body.get("name"))


@endpoint({"GET", "PUT"})
def detail(request, uid, body, device_id):
    return store.read(device_id, uid) if request.method == "GET" else store.configure(device_id, uid, body)


@endpoint({"GET"}, device=True)
def plan(request, secret, body, device_id):
    return store.get_plan(device_id, secret)


@endpoint({"POST"}, device=True)
def events(request, secret, body, device_id):
    return store.ingest(device_id, secret, body)


@endpoint({"POST"})
def rotate(request, uid, body, device_id):
    return store.rotate(device_id, uid)


@endpoint({"POST"})
def invitation(request, uid, body, device_id):
    return store.invite(device_id, uid, body.get("role"))


@endpoint({"POST"})
def accept(request, uid, body):
    return store.accept(uid, body.get("invitation"))


@endpoint({"POST"})
def remove_member(request, uid, body, device_id):
    return store.remove_member(device_id, uid, body.get("memberUid"))


@endpoint({"POST"})
def schedule(request, uid, body, device_id):
    return store.schedule(device_id, uid, body)


@endpoint({"GET"})
def control_status(request, uid, body, device_id):
    return control.status(device_id, uid)


@endpoint({"POST"})
def commands(request, uid, body, device_id):
    return control.create_command(device_id, uid, body)


@endpoint({"POST"}, device=True)
def exchange(request, secret, body, device_id):
    return control.exchange(device_id, secret, body)
