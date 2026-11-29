from datetime import date
from io import BytesIO
import re
import warnings

from PIL import Image, ImageOps, UnidentifiedImageError

from .errors import ExtractionError

MAX_UPLOAD = 512 * 1024
TIME = re.compile(r"(?:[01]\d|2[0-3]):[0-5]\d\Z")
REVIEW = "Revisa medicamento, dosis y horarios frente a la receta original antes de guardar."


def normalize_image(content):
    if not content or len(content) > MAX_UPLOAD:
        raise ExtractionError("IMAGE_TOO_LARGE", "Selecciona una imagen JPEG de hasta 512 KiB.", 413)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(content)) as image:
                if image.format != "JPEG":
                    raise ExtractionError("INVALID_IMAGE", "El contenido debe ser una imagen JPEG.", 415)
                if max(image.size) > 1280 or min(image.size) < 1:
                    raise ExtractionError("INVALID_IMAGE", "La receta debe tener como máximo 1280 píxeles por lado.", 422)
                image.verify()
            with Image.open(BytesIO(content)) as image:
                oriented = ImageOps.exif_transpose(image).convert("RGB")
                clean = Image.frombytes("RGB", oriented.size, oriented.tobytes())
                for quality in (90, 80, 70):
                    output = BytesIO()
                    clean.save(output, "JPEG", quality=quality)
                    if output.tell() <= MAX_UPLOAD:
                        return output.getvalue()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ExtractionError("INVALID_IMAGE", "La imagen de la receta está dañada o no es válida.", 422) from None
    raise ExtractionError("INVALID_IMAGE", "No se pudo preparar la imagen dentro del tamaño permitido.", 422)


def optional_text(value, maximum=200):
    if value is None:
        return None
    if not isinstance(value, str) or len(value) > maximum:
        raise ValueError("invalid text")
    return value.strip() or None


def optional_date(value):
    if value is None:
        return None
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("invalid date")
    return date.fromisoformat(value).isoformat()


def draft_response(raw, model):
    try:
        if not isinstance(raw, dict):
            raise ValueError("invalid draft")
        draft = {name: optional_text(raw.get(name)) for name in ("medicamento", "dosis")}
        times = raw.get("horarios", [])
        if not isinstance(times, list) or len(times) > 24 or any(not isinstance(t, str) or not TIME.fullmatch(t) for t in times) or len(set(times)) != len(times):
            raise ValueError("invalid times")
        draft["horarios"] = sorted(times)
        draft.update({name: optional_date(raw.get(name)) for name in ("fechaInicio", "fechaFin")})
        if draft["fechaInicio"] and draft["fechaFin"] and draft["fechaFin"] < draft["fechaInicio"]:
            raise ValueError("invalid date range")
        notices = raw.get("warnings", [])
        if not isinstance(notices, list) or len(notices) > 9 or any(not isinstance(v, str) or not v.strip() or len(v) > 300 for v in notices):
            raise ValueError("invalid warnings")
    except (ValueError, TypeError):
        raise ExtractionError("AI_INVALID_RESPONSE", "El servicio devolvió datos que requieren una nueva lectura. Reintenta o usa el registro manual.", 502) from None
    if not any(draft.get(name) for name in ("medicamento", "dosis", "horarios")):
        raise ExtractionError("UNREADABLE_PRESCRIPTION", "No se distinguieron medicamento, dosis u horarios. Usa otra imagen o completa el registro manual.", 422)
    missing = [name for name in ("medicamento", "dosis", "horarios") if not draft[name]]
    return {"schemaVersion": 1, "status": "partial" if missing else "complete", "provider": model,
            "draft": draft, "missingFields": missing, "warnings": [*notices, REVIEW]}
