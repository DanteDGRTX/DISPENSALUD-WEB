"""Operational summaries from minimal account-authorized client repository snapshots."""
from datetime import datetime, timezone
from dataclasses import replace
import json
import logging
import re
import time
import uuid

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from portal.private_photos import identity
from portal.private_photos.errors import PhotoError
from portal.prescription_ai.config import configuration
from portal.prescription_ai.errors import ExtractionError
from portal.prescription_ai.usage import reserve
from portal.prescription_ai import provider

COUNTS = {'activeTreatments', 'due', 'taken', 'missed', 'pending', 'unreadAlerts'}
PROMPT = """Resume en español estos contadores de registros manuales de un solo día.
Escribe entre una y tres frases informativas, máximo 600 caracteres. Menciona
solo hechos presentes en los números, sin inventar causas, registros o porcentajes.
Las pendientes son oportunidades vencidas sin confirmar; no son omisiones.
Los registros manuales no acreditan ingestión ni dispensación física. No des
diagnósticos, recomendaciones clínicas, cambios de dosis, horarios o tratamientos.
No añadas información médica general ni instrucciones al usuario. No recibes
nombres, medicamentos, contactos ni imágenes. Devuelve exclusivamente {"summary": texto}."""
SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['summary'],
          'properties': {'summary': {'type': 'string', 'maxLength': 600}}}
log = logging.getLogger(__name__)


def validated(body):
    if not isinstance(body, dict) or set(body) != {'patientId', 'requestId', 'fingerprint', 'snapshot'}:
        raise ValueError()
    if not isinstance(body['patientId'], str) or not identity.ID.fullmatch(body['patientId']):
        raise ValueError()
    uuid.UUID(body['requestId'])
    if not isinstance(body['fingerprint'], str) or not re.fullmatch('[a-f0-9]{64}', body['fingerprint']):
        raise ValueError()
    snapshot = body['snapshot']
    if not isinstance(snapshot, dict) or set(snapshot) != COUNTS | {'date'}:
        raise ValueError()
    day = datetime.strptime(snapshot['date'], '%Y-%m-%d').date()
    if day.isoformat() != snapshot['date']:
        raise ValueError()
    if any(type(snapshot[k]) is not int or not 0 <= snapshot[k] <= 50000 for k in COUNTS):
        raise ValueError()
    if snapshot['due'] != snapshot['taken'] + snapshot['missed'] + snapshot['pending']:
        raise ValueError()
    return snapshot


# Explicit Bearer only. No session/cookie identity; the Admin retains normal CSRF.
@csrf_exempt
def summarize(request):
    try:
        if request.method != 'POST':
            raise ExtractionError('METHOD_NOT_ALLOWED', 'Usa POST para solicitar el resumen.', 405)
        origin = request.headers.get('Origin')
        if origin and origin != request.scheme + '://' + request.get_host():
            raise ExtractionError('ACCESS_DENIED', 'Origen no permitido.', 403)
        uid, token = identity.authenticate(request)
        if request.content_type != 'application/json':
            raise ExtractionError('INVALID_REQUEST', 'Envía JSON.', 415)
        raw = request.read(4097)
        if len(raw) > 4096:
            raise ExtractionError('INVALID_REQUEST', 'Solicitud demasiado grande.', 413)
        body = json.loads(raw)
        snapshot = validated(body)
        identity.authorize_patient(uid, token, body['patientId'])
        if snapshot['due'] == 0 or snapshot['activeTreatments'] == 0:
            response = {'schemaVersion': 1, 'status': 'insufficient', 'fingerprint': body['fingerprint']}
        else:
            config = configuration()
            reserve(uid, body['requestId'], raw)
            # IDs, tokens and free text are deliberately excluded from the model input.
            model_input = {key: snapshot[key] for key in sorted(COUNTS)}
            started = time.monotonic()
            try:
                generated = provider.generate_json(config, PROMPT, [{'text': json.dumps(model_input)}], SCHEMA)
            except ExtractionError as error:
                if not error.retryable or time.monotonic() - started >= 26:
                    raise
                time.sleep(0.5)
                remaining = max(1, min(config.timeout, int(28 - (time.monotonic() - started))))
                generated = provider.generate_json(replace(config, timeout=remaining), PROMPT, [{'text': json.dumps(model_input)}], SCHEMA)
            text = generated.get('summary') if isinstance(generated, dict) else None
            if not isinstance(text, str) or not 1 <= len(text.strip()) <= 600:
                raise ExtractionError('AI_INVALID_RESPONSE', 'La IA no devolvió un resumen válido.', 502)
            if re.search(r'diagn[oó]stic|prescrib|recomiend|(?:aument|reduc|cambi|ajust).{0,45}(?:dosis|medic|tratamiento)', text, re.I):
                raise ExtractionError('AI_INVALID_RESPONSE', 'La respuesta excedió el alcance informativo. Puedes reintentar.', 502)
            numbers = {int(value) for value in re.findall(r'\b\d+\b', text)}
            if not numbers <= {snapshot[k] for k in COUNTS}:
                raise ExtractionError('AI_INVALID_RESPONSE', 'El resumen incluyó cifras no presentes en los registros.', 502)
            response = {'schemaVersion': 1, 'status': 'ready', 'summary': text.strip(),
                'provider': config.model, 'generatedAt': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
                'fingerprint': body['fingerprint']}
        result = JsonResponse(response)
    except PhotoError as error:
        result = JsonResponse({'error': {'code': 'ACCESS_DENIED', 'message': 'No se pudo autorizar el resumen para esta cuenta.'}}, status=error.status)
    except ExtractionError as error:
        # Only our fixed public message; never model output, input, tokens or credentials.
        log.warning('Care summary unavailable: %s', error.message)
        result = JsonResponse({'error': {'code': error.code, 'message': error.message}}, status=error.status)
    except (ValueError, TypeError, KeyError, AttributeError):
        result = JsonResponse({'error': {'code': 'INVALID_REQUEST', 'message': 'Los datos del resumen no son válidos.'}}, status=400)
    except Exception:
        result = JsonResponse({'error': {'code': 'AI_UNAVAILABLE', 'message': 'El resumen no está disponible. Tus demás funciones siguen disponibles.'}}, status=503)
    result['Cache-Control'] = 'no-store, private'
    result['Vary'] = 'Authorization'
    result['X-Content-Type-Options'] = 'nosniff'
    if result.status_code == 405:
        result['Allow'] = 'POST'
    if result.status_code == 401:
        result['WWW-Authenticate'] = 'Bearer'
    return result
