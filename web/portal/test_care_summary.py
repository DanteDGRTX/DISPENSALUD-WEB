import json
from pathlib import Path
import tempfile
import uuid
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings
from portal.private_photos.errors import PhotoError
from portal.prescription_ai.errors import ExtractionError

URL = '/api/ai/v1/care-summary/'


class CareSummaryTests(SimpleTestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        config = override_settings(AI_ENABLED=True, GEMINI_API_KEY='synthetic-provider-key-not-a-real-key',
            AI_MODEL='gemini-3.5-flash-lite', AI_LOCAL_CONFIG=False,
            AI_USAGE_DIR=Path(self.directory.name), AI_DAILY_PER_UID=2, AI_DAILY_TOTAL=5)
        config.enable()
        self.addCleanup(config.disable)
        for name, value in [('authenticate', ('account-one', 'synthetic-token')), ('authorize_patient', None)]:
            mock = patch('portal.care_summary.identity.'+name, return_value=value)
            setattr(self, name, mock.start())
            self.addCleanup(mock.stop)
        mock = patch('portal.care_summary.provider.generate_json', return_value={'summary': 'Hay 3 oportunidades: 1 registrada, 1 omitida y 1 pendiente.'})
        self.provider = mock.start()
        self.addCleanup(mock.stop)

    def payload(self):
        return {'patientId': 'patient-one', 'requestId': str(uuid.uuid4()), 'fingerprint': 'a'*64,
            'snapshot': {'date': '2026-11-25', 'activeTreatments': 1, 'due': 3, 'taken': 1, 'missed': 1, 'pending': 1, 'unreadAlerts': 0}}

    def post(self, body=None, **headers):
        return self.client.post(URL, json.dumps(self.payload() if body is None else body), content_type='application/json', **headers)

    def test_authorized_result_and_only_aggregate_counts_reach_provider(self):
        body = self.payload()
        response = self.post(body)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['fingerprint'], body['fingerprint'])
        self.assertEqual(response.json()['status'], 'ready')
        self.assertEqual(response['Cache-Control'], 'no-store, private')
        self.authorize_patient.assert_called_once_with('account-one', 'synthetic-token', 'patient-one')
        parts = self.provider.call_args.args[2]
        self.assertEqual(json.loads(parts[0]['text']), {key: value for key, value in body['snapshot'].items() if key != 'date'})
        self.assertNotIn('patient-one', json.dumps(parts))
        self.assertNotIn('account-one', json.dumps(parts))

    def test_foreign_patient_is_rejected_before_inference(self):
        self.authorize_patient.side_effect = PhotoError('not-found', 'private', 404)
        self.assertEqual(self.post().status_code, 404)
        self.provider.assert_not_called()

    def test_insufficient_data_is_explicit_and_never_generated(self):
        body = self.payload()
        body['snapshot'].update(due=0, taken=0, missed=0, pending=0)
        response = self.post(body)
        self.assertEqual(response.json()['status'], 'insufficient')
        self.assertNotIn('summary', response.json())
        self.provider.assert_not_called()

    def test_untrusted_or_inconsistent_fields_never_reach_provider(self):
        for change in ({'due': True}, {'taken': -1}, {'pending': 50001}, {'due': 9}, {'name': 'PRIVATE NAME'}):
            body = self.payload()
            body['snapshot'].update(change)
            self.assertEqual(self.post(body).status_code, 400)
        self.provider.assert_not_called()

    def test_retries_and_daily_quota_do_not_silently_repeat_inference(self):
        body = self.payload()
        self.assertEqual(self.post(body).status_code, 200)
        self.assertEqual(self.post(body).status_code, 409)
        self.assertEqual(self.post().status_code, 200)
        self.assertEqual(self.post().status_code, 429)
        self.assertEqual(self.provider.call_count, 2)

    def test_model_clinical_advice_or_invented_numbers_is_not_a_success(self):
        for text in ('Aumenta la dosis del tratamiento.', 'Hay 999 tomas registradas.'):
            self.provider.return_value = {'summary': text}
            response = self.post()
            self.assertEqual(response.status_code, 502)
            self.assertNotIn('summary', response.json())

    def test_origin_method_and_size_fail_without_inference(self):
        self.assertEqual(self.client.get(URL).status_code, 405)
        self.assertEqual(self.client.get(URL)['Allow'], 'POST')
        self.assertEqual(self.post(HTTP_ORIGIN='https://foreign.invalid').status_code, 403)
        self.assertEqual(self.client.post(URL, b'x'*4097, content_type='application/json').status_code, 413)
        self.provider.assert_not_called()

    def test_transient_provider_failure_retries_once_with_a_bounded_deadline(self):
        self.provider.side_effect = [ExtractionError('AI_UNAVAILABLE', 'Transient test double', 503, retryable=True), {'summary': 'Hay 3 oportunidades registradas.'}]
        with patch('portal.care_summary.time.sleep'):
            self.assertEqual(self.post().status_code, 200)
        self.assertEqual(self.provider.call_count, 2)
        self.assertLessEqual(self.provider.call_args.args[0].timeout, 20)

    def test_rate_limit_is_not_retried_or_shown_as_a_generated_summary(self):
        self.provider.side_effect = ExtractionError('AI_RATE_LIMITED', 'Synthetic quota', 429)
        self.assertEqual(self.post().status_code, 429)
        self.assertEqual(self.provider.call_count, 1)
