from dataclasses import dataclass, field
import json
from pathlib import Path
import re

from django.conf import settings

from .errors import ExtractionError


@dataclass(frozen=True)
class ExtractionConfig:
    api_key: str = field(repr=False)
    model: str
    timeout: int = 20


def configuration():
    enabled, key, model = settings.AI_ENABLED, settings.GEMINI_API_KEY, settings.AI_MODEL
    if settings.DEBUG and not settings.FIREBASE_EMULATORS and settings.AI_LOCAL_CONFIG and not key:
        path = Path(settings.AI_LOCAL_CONFIG_PATH)
        if path.is_file() and not path.is_symlink():
            try:
                values = json.loads(path.read_text(encoding="utf-8"))
                enabled, key, model = values.get("enabled") is True, values.get("apiKey"), values.get("model")
            except (OSError, ValueError, AttributeError):
                raise ExtractionError("AI_UNAVAILABLE", "Revisa la configuración privada del servicio de recetas.", 503) from None
    if not enabled or not isinstance(key, str) or not 16 <= len(key) <= 512 or any(c.isspace() for c in key):
        raise ExtractionError("AI_UNAVAILABLE", "El servicio de recetas aún no está configurado. Puedes registrar el tratamiento manualmente.", 503)
    if not isinstance(model, str) or not re.fullmatch(r"gemini-[a-z0-9][a-z0-9._-]{1,100}", model):
        raise ExtractionError("AI_UNAVAILABLE", "El modelo del servicio de recetas no está configurado correctamente.", 503)
    return ExtractionConfig(key, model)
