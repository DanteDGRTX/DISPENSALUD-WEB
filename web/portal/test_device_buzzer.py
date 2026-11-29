import copy
from django.test import SimpleTestCase
from portal.devices import control, domain
from portal import test_device_control as fixtures


class DeviceBuzzerTests(SimpleTestCase):
    # Reuse the isolated store fixture, without inheriting and recounting its tests.
    exchange = fixtures.DeviceControlTests.exchange

    def setUp(self):
        fixtures.DeviceControlTests.setUp(self)
        self.message['capabilities'] = control.CAPABILITIES + ['SILENCE_REMINDER', 'BUZZER_TEST']
        self.message['firmware'] = '2.2.0-buzzer'
        self.message['state'].update(activeOccurrences=['a'*64, 'b'*64, None, None],
            reminderSilenced=[False]*4,
            buzzer={'active': True, 'output': False, 'source': 'REMINDER',
                    'activeSlots': [True, True, False, False], 'testUntil': None})
        self.message['state']['reminderActive'] = [True, True, False, False]

    def command(self, action='SILENCE_REMINDER', request_id='a'*32, **changes):
        body = {'requestId': request_id, 'action': action, 'slot': 1,
                'parameters': {'occurrenceId': 'a'*64}, **changes}
        return control.create_command(self.device_id, 'owner', body)

    def silence_state(self):
        state = copy.deepcopy(self.message['state'])
        state['reminderActive'][0] = False
        state['reminderSilenced'][0] = True
        state['buzzer']['activeSlots'][0] = False
        return state

    def test_shared_buzzer_keeps_other_slot_active_without_stock_or_intake_changes(self):
        self.exchange()
        command = self.command()['command']
        before = copy.deepcopy(self.db.data[self.path]['slots'])
        self.exchange(reportSequence=2, state=self.silence_state(), acks=[
            {'id': command['id'], 'sequence': 1, 'status': 'executed', 'code': 'OK'}])
        state = control.status(self.device_id, 'owner')
        self.assertEqual(state['commands'][0]['status'], 'executed')
        self.assertFalse(state['desired']['1']['on'])
        self.assertTrue(state['reported']['reminderSilenced'][0])
        self.assertTrue(state['reported']['buzzer']['activeSlots'][1])
        self.assertTrue(state['reported']['buzzer']['active'])
        self.assertEqual(self.db.data[self.path]['slots'], before)
        self.assertFalse(any('/doseEvents/' in p or '/stockLedger/' in p for p in self.db.data))
        self.now += 70000
        self.assertEqual(control.status(self.device_id, 'owner')['commands'][0]['status'], 'executed')

    def test_duplicate_mute_preserves_identity_and_led_resource_supersedes_older_intent(self):
        self.exchange()
        control.create_command(self.device_id, 'owner', {'requestId': 'b'*32,
            'action': 'SET_LED', 'slot': 1, 'parameters': {'on': False}})
        first = self.command()['command']
        duplicate = self.command()
        self.assertTrue(duplicate['duplicate'])
        self.assertEqual(first['sequence'], duplicate['command']['sequence'])
        self.assertEqual(control.status(self.device_id, 'owner')['commands'][1]['status'], 'superseded')
        with self.assertRaises(domain.DeviceError):
            self.command(parameters={'occurrenceId': 'c'*64})

    def test_new_occurrence_cancels_pending_mute_and_old_payload_cannot_silence_new_alarm(self):
        self.exchange()
        self.command()
        state = copy.deepcopy(self.message['state'])
        state['activeOccurrences'][0] = 'c'*64
        self.exchange(reportSequence=2, state=state)
        result = control.status(self.device_id, 'owner')['commands'][0]
        self.assertEqual((result['status'], result['resultCode']), ('error', 'REMINDER_CHANGED'))
        self.assertEqual(self.exchange(reportSequence=3)['commands'], [])
        with self.assertRaises(domain.DeviceError):
            self.command(request_id='d'*32)

    def test_offline_expiry_and_new_session_do_not_replay_sound(self):
        self.exchange()
        self.command(expiresInMs=5000)
        self.now += 5001
        self.assertEqual(self.exchange(reportSequence=2)['commands'], [])
        self.assertEqual(control.status(self.device_id, 'owner')['commands'][0]['status'], 'expired')
        self.command(request_id='b'*32)
        self.exchange(sessionId='c'*16, reportSequence=1)
        self.assertEqual(control.status(self.device_id, 'owner')['commands'][0]['resultCode'], 'CONNECTION_RESET')
        self.now += 90000
        with self.assertRaises(domain.DeviceError):self.command(request_id='c'*32)

    def test_test_pulse_is_bounded_and_active_reminders_take_priority(self):
        self.exchange()
        with self.assertRaises(domain.DeviceError):
            self.command('BUZZER_TEST', slot=None, parameters={'durationMs': 500})
        state = copy.deepcopy(self.message['state'])
        state.update(activeOccurrences=[None]*4, reminderActive=[False]*4)
        state['buzzer'].update(active=False, source='IDLE', activeSlots=[False]*4)
        self.exchange(reportSequence=2, state=state)
        for duration in (0, 99, 2001, True):
            with self.subTest(duration=duration), self.assertRaises(domain.DeviceError):
                self.command('BUZZER_TEST', slot=None, parameters={'durationMs': duration})
        result = self.command('BUZZER_TEST', slot=None, parameters={})
        self.assertEqual(result['command']['parameters'], {'durationMs': 500})

    def test_permissions_legacy_reports_and_strict_new_telemetry(self):
        self.exchange()
        with self.assertRaises(domain.DeviceError) as error:
            control.create_command(self.device_id, 'reader', {'requestId': 'a'*32,
                'action': 'SILENCE_REMINDER', 'slot': 1, 'parameters': {'occurrenceId': 'a'*64}})
        self.assertEqual(error.exception.status, 403)
        state = copy.deepcopy(self.message['state'])
        state['buzzer']['output'] = 1
        with self.assertRaises(domain.DeviceError):self.exchange(reportSequence=2, state=state)
        for field in ['activeOccurrences', 'reminderSilenced', 'buzzer']:self.message['state'].pop(field, None)
        self.message.update(capabilities=control.CAPABILITIES, acks=[])
        self.exchange(reportSequence=3)
        with self.assertRaises(domain.DeviceError):self.command()

    def test_sound_hardware_events_are_deduplicated_and_cannot_debit_inventory(self):
        self.exchange()
        events = [{'id': self.message['bootId']+'-'+str(i), 'bootId': self.message['bootId'],
            'sequence': i, 'kind': kind, 'slot': slot, 'value': True, 'source': 'REMOTE',
            'observedAt': self.now, 'uptimeMs': 1000+i}
            for i, kind, slot in [(1, 'REMINDER_SILENCED', 1), (2, 'BUZZER_CHANGED', 0)]]
        self.exchange(reportSequence=2, hardwareEvents=events)
        self.exchange(reportSequence=3)
        self.assertEqual(len(control.status(self.device_id, 'owner')['hardwareEvents']), 2)
        self.assertEqual([s['stock'] for s in self.db.data[self.path]['slots']], [5]*4)
        self.assertFalse(any('/doseEvents/' in p or '/stockLedger/' in p for p in self.db.data))
