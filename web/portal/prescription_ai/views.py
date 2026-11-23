import sqlite3
import uuid

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from portal.private_photos import identity
from portal.private_photos.errors import PhotoError
from . import provider
from .config import configuration
from .contract import MAX_UPLOAD, normalize_image
from .errors import ExtractionError
from .usage import reserve


def perform(request):
    if request.method != "POST":
        raise ExtractionError("METHOD_NOT_ALLOWED", "Usa POST para analizar una imagen de receta.", 405)
    origin = request.headers.get("Origin")
    if origin and origin != request.scheme + "://" + request.get_host():
        raise ExtractionError("ACCESS_DENIED", "Origen no permitido.", 403)
    uid, token = identity.authenticate(request)
    if request.content_type != "image/jpeg":
        raise ExtractionError("UNSUPPORTED_MEDIA_TYPE", "Envía una imagen JPEG.", 415)
    patient = request.headers.get("X-Dispensalud-Patient-Id", "")
    if not identity.ID.fullmatch(patient):
        raise ExtractionError("INVALID_REQUEST", "Falta un identificador de paciente válido.")
    request_id = request.headers.get("X-Dispensalud-Request-Id", "")
    try:
        uuid.UUID(request_id)
        size = int(request.headers.get("Content-Length", "0"))
    except (ValueError, TypeError):
        raise ExtractionError("INVALID_REQUEST", "Faltan datos válidos de la solicitud.") from None
    if size <= 0 or size > MAX_UPLOAD:
        raise ExtractionError("IMAGE_TOO_LARGE", "La imagen debe tener entre 1 byte y 512 KiB.", 413)
    identity.authorize_patient(uid, token, patient)
    config = configuration()
    content = request.read(MAX_UPLOAD + 1)
    if len(content) != size:
        raise ExtractionError("INVALID_IMAGE", "No se recibió la imagen completa.", 422)
    jpeg = normalize_image(content)
    reserve(uid, request_id, content)
    # No writes to treatments/Room/Firestore: Android requires human review first.
    return provider.extract(config, jpeg)


# Header-only verified Firebase Bearer + ownership + Origin; no cookie authentication.
@csrf_exempt
def extract(request):
    try:
        response = JsonResponse(perform(request))
    except ExtractionError as error:
        response = JsonResponse({"error": {"code": error.code, "message": error.message}}, status=error.status)
    except PhotoError as error:
        messages = {401: "Inicia sesión de nuevo para analizar una receta.", 403: "Verifica tu correo para analizar una receta.",
                    404: "Paciente no disponible para tu cuenta.", 400: "La solicitud no es válida."}
        response = JsonResponse({"error": {"code": "ACCESS_DENIED", "message": messages.get(error.status, "No se pudo verificar la sesión. Reintenta más tarde.")}}, status=error.status)
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error):
        response = JsonResponse({"error": {"code": "AI_UNAVAILABLE", "message": "El análisis no está disponible. Reintenta o continúa manualmente."}}, status=503)
    response["Cache-Control"] = "no-store, private"
    response["Vary"] = "Authorization"
    response["X-Content-Type-Options"] = "nosniff"
    if response.status_code == 401:
        response["WWW-Authenticate"] = "Bearer"
    if response.status_code == 405:
        response["Allow"] = "POST"
    if response.status_code == 429:
        response["Retry-After"] = "60"
    return response
