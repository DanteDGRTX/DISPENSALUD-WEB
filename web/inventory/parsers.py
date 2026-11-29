import json

from rest_framework.exceptions import ParseError
from rest_framework.parsers import BaseParser


class InventoryJSONParser(BaseParser):
    media_type = "application/json"

    def parse(self, stream, media_type=None, parser_context=None):
        data = stream.read(65537)
        if len(data) > 65536:
            raise ParseError("La petición supera el límite de 64 KiB.")
        try:
            return json.loads(data.decode("utf-8"))
        except (ValueError, UnicodeError, RecursionError):
            raise ParseError("El cuerpo debe ser JSON válido en UTF-8.") from None
