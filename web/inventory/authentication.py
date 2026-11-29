from dataclasses import dataclass

from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import APIException

from portal.private_photos import identity
from portal.private_photos.errors import PhotoError


@dataclass(frozen=True)
class FirebasePrincipal:
    uid: str
    is_authenticated: bool = True


class FirebaseAuthentication(BaseAuthentication):
    def authenticate(self, request):
        # Query strings are exclusively filters/pagination. Never accept URL tokens.
        if any(key.lower() in {"token", "access_token", "idtoken", "authorization", "uid", "owner"}
               for key in request.query_params):
            error = APIException("No se admiten credenciales ni identidades en la URL.")
            error.status_code = 400
            raise error
        try:
            uid, _ = identity.authenticate(request, allow_query=True)
        except PhotoError as source:
            messages = {401: "Inicia sesión de nuevo para acceder al inventario.",
                        403: "Verifica tu correo para acceder al inventario."}
            error = APIException(messages.get(source.status, "Identidad no disponible. Reintenta más tarde."))
            error.status_code = source.status
            raise error from None
        return FirebasePrincipal(uid), None

    def authenticate_header(self, request):
        return "Bearer"
