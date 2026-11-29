import copy
import hashlib
from unittest.mock import patch
from django.test import SimpleTestCase
from portal.devices import control, domain, store
from portal.test_devices import Database


class DeviceControlTests(SimpleTestCase):
    def setUp(self):
        self.device_id, self.secret = 'c' * 24, 'fictitious-device-secret-for-control-tests'
        self.path = 'pillboxes/' + self.device_id
        self.db = Database({self.path: {'name': 'Fictitious hardware', 'enabled': True, 'ownerUid':'owner',
            'credentialHash': hashlib.sha256(self.secret.encode()).hexdigest(),
            'members': {'owner': 'owner', 'carer': 'caregiver', 'reader': 'viewer'},
            'slots': [{'stock': 5} for _ in range(4)], 'lastSeen': None}})
        self.now = 2000000
        for context in (patch.object(store, 'client', return_value=self.db),
                        patch.object(store, 'now_ms', side_effect=lambda: self.now),
                        patch('google.cloud.firestore.transactional', side_effect=lambda fn: fn)):
            context.start(); self.addCleanup(context.stop)
        self.message = {'protocol': 2, 'firmware': '2.0.0-control', 'capabilities': control.CAPABILITIES,
            'bootId': '1234567890abcdef', 'sessionId': 'abcdef1234567890', 'reportSequence': 1,
            'uptimeMs': 1000, 'acks': [], 'hardwareEvents': [],
            'state': {'leds': [False]*4, 'sensors': [None]*4, 'buttons': [False]*4,
                      'reminderActive': [False]*4, 'ledOrigins': ['IDLE']*4,
                      'testModeUntil': None, 'telemetryError': None}}

    def exchange(self, **changes):
        self.message.update(changes)
        return control.exchange(self.device_id, self.secret, self.message)

    def enable_hand_stock(self):
        self.db.data[self.path]['revision'] = 1
        self.db.data[self.path]['slots'] = [dict(slot=i, stock=5, stockSetAt=1000000,
            threshold=3, treatmentId='t'+str(i), patientId='p1', units=1,
            decrementOnAccess=True, stockMode='HAND_ACCESS') for i in range(1,5)]
        self.message['capabilities'] = control.CAPABILITIES + ['HAND_ACCESS_ESTIMATE']

    def hand(self, sequence, value, **changes):
        return {'id':self.message['bootId']+'-'+str(sequence), 'bootId':self.message['bootId'],
                'sequence':sequence, 'kind':'SENSOR_CHANGED', 'slot':1, 'value':value,
                'source':'IDLE', 'observedAt':self.now-100, 'uptimeMs':1000+sequence, **changes}

    def test_each_armed_hand_entry_estimates_one_unit_and_retries_do_not_duplicate(self):
        self.enable_hand_stock()
        events = [self.hand(1,False),self.hand(2,True)]
        self.exchange(hardwareEvents=events)
        self.exchange(reportSequence=2,hardwareEvents=events)
        self.assertEqual(self.db.data[self.path]['slots'][0]['stock'],4)
        self.assertEqual(len([p for p in self.db.data if '/stockLedger/' in p]),1)
        self.exchange(reportSequence=3,hardwareEvents=[self.hand(3,False),self.hand(4,True)])
        state = control.status(self.device_id,'reader')
        self.assertEqual(state['inventory'][0]['stock'],3)
        self.assertTrue(state['inventory'][0]['lowStock'])
        self.assertTrue(state['inventory'][0]['handAccessSupported'])
        alerts = [doc for path,doc in self.db.data.items() if '/alerts/' in path]
        self.assertEqual(len(alerts),1)
        self.assertEqual(alerts[0]['body']['tipo'],'STOCK_BAJO')
        self.assertEqual(alerts[0]['ownerUid'],'owner')
        self.assertFalse(any('/doseEvents/' in p for p in self.db.data))

    def test_held_hand_at_boot_does_not_estimate_a_new_withdrawal(self):
        self.enable_hand_stock()
        self.exchange(hardwareEvents=[self.hand(1,True)])
        self.assertEqual(self.db.data[self.path]['slots'][0]['stock'],5)
        self.assertTrue(control.status(self.device_id,'owner')['hardwareEvents'][0]['stockReviewRequired'])

    def test_hand_events_from_tests_unknown_time_or_before_restock_do_not_change_stock(self):
        for changes in ({'source':'TEST'},{'observedAt':None},{'observedAt':500000}):
            with self.subTest(changes=changes):
                self.enable_hand_stock()
                self.db.data.pop(self.path+'/runtime/control',None)
                for name in [p for p in self.db.data if '/hardwareEvents/' in p]:self.db.data.pop(name)
                self.message.update(reportSequence=1,acks=[])
                self.exchange(hardwareEvents=[self.hand(1,False),self.hand(2,True,**changes)])
                self.assertEqual(self.db.data[self.path]['slots'][0]['stock'],5)

    def test_legacy_firmware_and_out_of_order_hand_events_cannot_debit_new_inventory(self):
        self.enable_hand_stock()
        self.exchange(hardwareEvents=[self.hand(5,False)])
        self.exchange(reportSequence=2,hardwareEvents=[self.hand(4,True)])
        self.assertEqual(self.db.data[self.path]['slots'][0]['stock'],5)
        self.message['capabilities'] = control.CAPABILITIES.copy()
        self.exchange(reportSequence=3,hardwareEvents=[self.hand(6,True)])
        self.assertEqual(self.db.data[self.path]['slots'][0]['stock'],5)

    def test_hand_inventory_never_becomes_negative_and_other_slots_are_preserved(self):
        self.enable_hand_stock()
        self.db.data[self.path]['slots'][0]['stock']=1
        self.exchange(hardwareEvents=[self.hand(1,False),self.hand(2,True),self.hand(3,False),self.hand(4,True)])
        self.assertEqual([s['stock'] for s in self.db.data[self.path]['slots']],[0,5,5,5])

    def command(self, **changes):
        self.now += 300
        body = {'requestId': 'a'*32, 'action': 'SET_LED', 'slot': 1,
                'parameters': {'on': True, 'durationMs': 30000}, **changes}
        return control.create_command(self.device_id, 'owner', body)

    def test_legacy_firmware_remains_unknown_and_cannot_receive_commands(self):
        state = control.status(self.device_id, 'reader')
        self.assertEqual(state['connection']['status'], 'unknown')
        with self.assertRaises(domain.DeviceError) as result:
            self.command()
        self.assertEqual(result.exception.status, 409)

    def test_reports_are_not_requested_led_states(self):
        self.exchange()
        result = self.command()
        state = control.status(self.device_id, 'owner')
        self.assertTrue(state['desired']['1']['on'])
        self.assertFalse(state['reported']['leds'][0])
        self.assertEqual(result['command']['status'], 'pending')

    def test_duplicate_command_preserves_identity_and_rejects_changed_payload(self):
        self.exchange()
        first, duplicate = self.command(), self.command()
        self.assertTrue(duplicate['duplicate'])
        self.assertEqual(first['command']['sequence'], duplicate['command']['sequence'])
        with self.assertRaises(domain.DeviceError):
            self.command(parameters={'on': False})

    def test_permissions_are_server_memberships(self):
        self.exchange()
        body = {'requestId': 'a'*32, 'action': 'GET_STATUS'}
        for uid in ('reader', 'stranger'):
            with self.assertRaises(domain.DeviceError) as error:
                control.create_command(self.device_id, uid, body)
            self.assertEqual(error.exception.status, 403)
        self.assertEqual(control.create_command(self.device_id, 'carer', body)['command']['requestedByUid'], 'carer')

    def test_client_cannot_spoof_requester_timestamp_or_unlimited_lease(self):
        self.exchange()
        for changes in ({'requestedByUid': 'carer'}, {'createdAt': 0}, {'parameters': {'on': True, 'durationMs': 999999}}):
            with self.assertRaises(domain.DeviceError):self.command(**changes)

    def test_newer_same_slot_supersedes_old_and_other_slots_are_preserved(self):
        self.exchange()
        self.command()
        self.command(requestId='b'*32, slot=2)
        self.command(requestId='d'*32, parameters={'on': False})
        result = self.exchange(reportSequence=2)
        self.assertEqual([c['sequence'] for c in result['commands']], [2, 3])
        state = control.status(self.device_id, 'owner')
        self.assertEqual(state['commands'][-1]['status'], 'superseded')

    def test_lost_ack_retry_is_idempotent_and_old_report_cannot_overwrite(self):
        self.exchange(); self.command()
        state = copy.deepcopy(self.message['state']);state['leds'][0] = True
        ack = {'id': 'a'*32, 'sequence': 1, 'status': 'executed', 'code': 'OK'}
        result = self.exchange(reportSequence=3, state=state, acks=[ack])
        self.assertEqual(result['acknowledgedCommandIds'], ['a'*32])
        self.exchange(reportSequence=4)
        old = copy.deepcopy(state);old['leds'][0] = False
        self.assertFalse(self.exchange(reportSequence=2, state=old)['reportAccepted'])
        current = control.status(self.device_id, 'owner')
        self.assertTrue(current['reported']['leds'][0])
        self.assertEqual(current['commands'][0]['status'], 'executed')

    def test_offline_and_expiry_never_claim_execution(self):
        self.exchange();self.command();self.now += 100000
        state = control.status(self.device_id, 'owner')
        self.assertEqual(state['connection']['status'], 'offline')
        self.assertEqual(state['commands'][0]['status'], 'expired')
        self.assertIsNone(state['commands'][0]['completedAt'])
        self.assertEqual(self.exchange(reportSequence=2)['commands'], [])

    def test_delayed_received_ack_does_not_downgrade_executed_command(self):
        self.exchange();self.command()
        ack={'id':'a'*32,'sequence':1,'status':'executed','code':'OK'}
        self.exchange(reportSequence=2,acks=[ack])
        self.exchange(reportSequence=3,acks=[{**ack,'status':'received'}])
        self.assertEqual(control.status(self.device_id,'owner')['commands'][0]['status'],'executed')

    def test_reboot_or_reconnection_cancels_queued_manual_tests_and_retires_session(self):
        self.exchange();self.command(action='TEST_MODE',slot=None,parameters={'enabled': True})
        old = self.message['sessionId']
        result = self.exchange(sessionId='f'*16, reportSequence=1)
        self.assertEqual(result['sequenceFloor'], 1)
        self.assertEqual(result['commands'], [])
        self.assertEqual(control.status(self.device_id,'owner')['commands'][0]['resultCode'],'CONNECTION_RESET')
        with self.assertRaises(domain.DeviceError):self.exchange(sessionId=old,reportSequence=2)

    def test_general_hardware_events_need_no_occurrence_and_change_no_stock(self):
        event = {'id':'1234567890abcdef-1','bootId':'1234567890abcdef','sequence':1,'kind':'BUTTON_PRESSED',
                 'slot':1,'value':True,'source':'IDLE','observedAt':None,'uptimeMs':1000}
        before = copy.deepcopy(self.db.data[self.path]['slots'])
        self.exchange(hardwareEvents=[event]);self.exchange(reportSequence=2)
        self.assertEqual(len([p for p in self.db.data if '/hardwareEvents/' in p]),1)
        self.assertEqual(self.db.data[self.path]['slots'],before)
        self.assertFalse(any('/doseEvents/' in p or '/stockLedger/' in p for p in self.db.data))
        altered = {**event,'value':False}
        with self.assertRaises(domain.DeviceError):self.exchange(reportSequence=3,hardwareEvents=[altered])

    def test_all_four_slots_and_device_rejection_are_visible(self):
        self.exchange()
        for slot in range(1,5):self.command(requestId=str(slot)*32,slot=slot)
        acks=[{'id':str(i)*32,'sequence':i,'status':'error','code':'REMINDER_ACTIVE'} for i in range(1,5)]
        self.exchange(reportSequence=2,acks=acks)
        state=control.status(self.device_id,'reader')
        self.assertEqual([c['resultCode'] for c in state['commands']],['REMINDER_ACTIVE']*4)

    def test_malformed_ack_and_sensor_values_fail_as_validation_errors(self):
        for change in ({'acks':[{'id':'a'*32,'sequence':1,'status':{},'code':'OK'}]},
                       {'state':{**self.message['state'],'sensors':[1,False,False,False]}}):
            with self.assertRaises(domain.DeviceError):self.exchange(**change)

    def test_pending_commands_are_not_evicted_by_terminal_history(self):
        commands=[{'sequence':i,'status':'pending' if i==1 else 'executed'} for i in range(1,40)]
        recent=control.bounded_recent(commands)
        self.assertEqual(len(recent),16)
        self.assertEqual(recent[0]['sequence'],1)

    def test_revoked_member_cannot_leave_an_executable_pending_command(self):
        self.exchange()
        control.create_command(self.device_id,'carer',{'requestId':'b'*32,'action':'SET_LED','slot':1,'parameters':{'on':True}})
        self.db.data[self.path]['members'].pop('carer')
        self.assertEqual(self.exchange(reportSequence=2)['commands'],[])
        self.assertEqual(control.status(self.device_id,'owner')['commands'][0]['resultCode'],'ACCESS_REVOKED')
