from django.db import IntegrityError, OperationalError
from rest_framework.exceptions import APIException
from rest_framework.response import Response
from rest_framework.views import exception_handler


class Conflict(APIException):
    status_code = 409
    default_detail = "El registro cambió. Recarga y revisa tu borrador antes de guardar."
    default_code = "conflict"


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is not None:
        return response
    if isinstance(exc, IntegrityError):
        return Response({"detail": "La operación contradice un registro existente. Revisa nombres y relaciones."}, status=409)
    if isinstance(exc, OperationalError):
        return Response({"detail": "La base de datos está ocupada o no disponible. Reintenta más tarde."}, status=503)
    # Do not expose SQL, identity tokens or tracebacks through the JSON API.
    return Response({"detail": "No se pudo completar la operación."}, status=500)
