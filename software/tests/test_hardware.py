import base64
import copy
import http.client
from http.server import ThreadingHTTPServer
import json
import os
import threading
import time
import unittest
from unittest.mock import patch

from hardware import DecisionTickets, ESP32Bridge, HardwareError
from server import Handler


def result(category='general', action='SORT', **updates):
    value = {'ai_available': True, 'observation': {'item_count': 1, 'hand_visible': False},
             'decision': {'category': category, 'action': action, 'hardware_command_sent': False}}
    value.update(updates)
    return value


class Wire:
    def __init__(self):
        self.writes = []
    def write(self, data):
        self.writes.append(data)
        return len(data)
    def close(self):
        pass


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.
        self.bridge = ESP32Bridge(clock=lambda: self.now)
        self.wire = Wire()
        self.bridge._serial = self.wire
        self.bridge._connected_at = self.now
        self.bridge.session = 'session'
        self.bridge._receive('PONG')

    def ready(self):
        self.bridge._receive('HAND 0')
        self.now += 1.1
        self.bridge._receive('HAND 0')
        self.bridge._receive('PONG')

    def test_no_motion_without_fresh_sensor_state_and_clear_interval(self):
        with self.assertRaises(HardwareError): self.bridge.sort('deposit', 'session')
        self.bridge._receive('HAND 0')
        with self.assertRaises(HardwareError): self.bridge.sort('deposit', 'session')
        self.ready()
        self.assertTrue(self.bridge.status()['ready'])
        self.now += 4.1
        self.bridge._receive('PONG')
        self.assertFalse(self.bridge.status()['ready'])  # heartbeat cannot replace IR freshness

    def test_three_routes_complete_only_on_matching_done(self):
        self.ready()
        for category, command in [('deposit', 'SORT D'), ('recyclables', 'SORT R'), ('general', 'SORT G')]:
            entry = self.bridge.sort(category, 'session')
            self.assertEqual(self.wire.writes[-1], (command + '\n').encode())
            self.assertEqual(entry['state'], 'moving')
            self.bridge._receive('PONG')
            self.assertTrue(self.bridge.status()['busy'])
            self.bridge._receive('DONE ' + command)
            self.assertEqual(self.bridge.commands[entry['id']]['state'], 'done')

    def test_no_overlapping_commands_and_no_wrong_session(self):
        self.ready()
        with self.assertRaises(HardwareError): self.bridge.sort('general', 'old-session')
        self.bridge.sort('general', 'session')
        with self.assertRaises(HardwareError): self.bridge.sort('deposit', 'session')
        self.assertEqual(self.wire.writes, [b'SORT G\n'])

    def test_ir_interruption_stops_and_requires_reconnection(self):
        self.ready()
        entry = self.bridge.sort('deposit', 'session')
        self.bridge._receive('HAND 1')
        self.assertEqual(self.wire.writes, [b'SORT D\n', b'STOP\n'])
        self.assertEqual(self.bridge.commands[entry['id']]['state'], 'error')
        self.ready()
        self.bridge._receive('DONE STOP')
        self.assertFalse(self.bridge.status()['ready'])

    def test_reset_error_locked_wrong_ack_and_flame_cannot_complete_sort(self):
        for line in ['READY', 'ERR BUSY SORT R', 'LOCKED', 'DONE SORT R', 'FLAME 1']:
            with self.subTest(line=line):
                self.setUp(); self.ready()
                entry = self.bridge.sort('deposit', 'session')
                self.bridge._receive(line)
                self.assertTrue(self.bridge.fault)
                self.assertEqual(self.bridge.commands[entry['id']]['state'], 'error')
                self.assertEqual(self.wire.writes[-1], b'STOP\n')

    def test_timeout_never_retries_sort(self):
        self.ready()
        entry = self.bridge.sort('general', 'session')
        self.now += 21
        self.bridge._receive('PONG')
        status = self.bridge.status()
        self.assertIn('timed out', status['fault'])
        self.assertEqual(self.bridge.commands[entry['id']]['state'], 'error')
        self.assertEqual(self.wire.writes, [b'SORT G\n', b'STOP\n'])

    def test_heartbeat_loss_and_partial_write_fail_closed(self):
        self.ready()
        self.now += 4.1
        self.assertIn('heartbeat lost', self.bridge.status()['fault'])
        self.setUp(); self.ready()
        self.wire.write = lambda data: len(data) - 1
        with self.assertRaises(HardwareError): self.bridge.sort('general', 'session')
        self.assertTrue(self.bridge.fault)

    def test_stop_invalidates_old_decisions_and_cancels_active_motion(self):
        self.ready()
        tickets = DecisionTickets(clock=lambda: self.now)
        token = tickets.issue(result(), 'session')
        entry = self.bridge.sort('general', 'session')
        stop = self.bridge.stop()
        self.assertEqual(self.bridge.commands[entry['id']]['state'], 'cancelled')
        self.bridge._receive('DONE STOP')
        self.assertEqual(self.bridge.commands[stop['id']]['state'], 'done')
        with self.assertRaises(HardwareError): tickets.execute(token, self.bridge)

    def test_unavailable_fallback_only_issues_general_and_keeps_wire_interlocks(self):
        from sorting import plan_sort, SortingContext
        fallback = {'ai_available': False, 'observation': None,
                    'decision': plan_sort(None, SortingContext(blob_count=1), ai_available=False)}
        tickets = DecisionTickets(clock=lambda: self.now)
        self.assertIsNone(tickets.issue(fallback, 'session'))
        for count in [0, 1, 2, 8]:
            self.assertIsNotNone(tickets.issue(fallback, 'session', local_count=count))
        self.assertIsNone(tickets.issue(fallback, None, local_count=1))
        for count in [None]:
            self.assertIsNone(tickets.issue(fallback, 'session', local_count=count))
        for category in ['deposit', 'recyclables']:
            wrong = copy.deepcopy(fallback); wrong['decision']['category'] = category
            self.assertIsNone(tickets.issue(wrong, 'session', local_count=1))
        token = tickets.issue(fallback, 'session', local_count=1)
        self.assertIsNotNone(token)
        with self.assertRaises(HardwareError): tickets.execute(token, self.bridge)  # IR not ready
        self.ready()
        token = tickets.issue(fallback, 'session', local_count=1)
        tickets.execute(token, self.bridge)
        self.assertEqual(self.wire.writes, [b'SORT G\n'])
        with self.assertRaises(HardwareError): tickets.execute(token, self.bridge)
        self.bridge._receive('DONE SORT G')
        token = tickets.issue(fallback, 'session', local_count=1); self.now += 31
        with self.assertRaises(HardwareError): tickets.execute(token, self.bridge)

    def test_decisions_one_use_expire_and_do_not_allow_non_sort_actions(self):
        self.ready()
        tickets = DecisionTickets(clock=lambda: self.now)
        for action in ['WAIT', 'HOLD', 'ALARM', 'ALERT', 'FAULT', 'IGNORE', 'PEEL_PLAN']:
            self.assertIsNone(tickets.issue(result(action=action), 'session'))
        self.assertIsNone(tickets.issue(result(ai_available=False), 'session'))
        self.assertIsNone(tickets.issue(result(observation={'item_count': 2}), 'session'))
        mismatch = result(); mismatch['decision']['n'] = 2
        self.assertIsNone(tickets.issue(mismatch, 'session'))
        self.assertIsNone(tickets.issue(result(), None))
        token = tickets.issue(result(), 'session')
        tickets.execute(token, self.bridge)
        with self.assertRaises(HardwareError): tickets.execute(token, self.bridge)
        expired = tickets.issue(result(), 'session')
        self.now += 31
        with self.assertRaises(HardwareError): tickets.execute(expired, self.bridge)


class QuietHandler(Handler):
    def log_message(self, *args):
        pass


class EndpointTests(unittest.TestCase):
    def setUp(self):
        self.bridge = ESP32Bridge()
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), QuietHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.patches = [patch('server.HARDWARE', self.bridge), patch('server.TICKETS', DecisionTickets()),
                        patch('server.list_ports', return_value=[{'device': 'test-usb', 'description': 'Test ESP32'}])]
        for p in self.patches: p.start()
        self.thread.start()

    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join()
        self.bridge.disconnect()
        for p in reversed(self.patches): p.stop()

    def post(self, path, data, headers=None):
        connection = http.client.HTTPConnection('127.0.0.1', self.server.server_address[1], timeout=5)
        h = {'Content-Type': 'application/json', 'X-SortLah-Request': 'hardware-control'}
        h.update(headers or {})
        connection.request('POST', path, json.dumps(data), h)
        response = connection.getresponse()
        value = response.status, json.loads(response.read()); connection.close()
        return value

    def test_unavailable_endpoint_fallback_is_live_only_with_one_region(self):
        from sorting import plan_sort
        from test_vision import image_bytes
        self.bridge.session = 'endpoint-session'
        def unavailable(image, context=None):
            return {'ai_available': False, 'observation': None,
                    'decision': plan_sort(None, context, ai_available=False)}
        data = {'image': 'data:image/png;base64,' + base64.b64encode(image_bytes()).decode()}
        with patch('vision.recognize_image', side_effect=unavailable):
            for source in ['photo', 'live']:
                for count in [None, 0, 1, 2]:
                    body = dict(data, capture_source=source)
                    if count is not None: body['sorting_context'] = {'blob_count': count}
                    status, response = self.post('/api/recognize', body, {'X-SortLah-Request': 'photo-upload'})
                    self.assertEqual(status, 200)
                    self.assertEqual(bool(response['actuation_token']), source == 'live' and count is not None)
                    self.assertEqual(response['decision']['category'], 'general')
                    self.assertFalse(response['ai_available'])

    def test_spoofed_bins_cross_origin_host_and_unlisted_ports_rejected(self):
        self.assertEqual(self.post('/api/hardware/sort', {'category': 'deposit'})[0], 400)
        self.assertEqual(self.post('/api/hardware/sort', {'token': 'fake'})[0], 409)
        self.assertEqual(self.post('/api/hardware/connect', {'port': '/etc/passwd'})[0], 400)
        for headers in [{'Origin': 'https://evil.example'}, {'X-SortLah-Request': ''}, {'Host': 'evil.example'}]:
            self.assertEqual(self.post('/api/hardware/stop', {}, headers)[0], 403)

    def test_photo_recognition_cannot_issue_motion_ticket(self):
        self.bridge.session = 'session'
        for source, expected in [('photo', False), ('live', True)]:
            with patch('vision.recognize_image', return_value=copy.deepcopy(result())):
                status, data = self.post('/api/recognize', {'image': 'data:image/png;base64,' + base64.b64encode(b'image').decode(),
                    'capture_source': source}, {'X-SortLah-Request': 'photo-upload'})
            self.assertEqual(status, 200)
            self.assertEqual(bool(data['actuation_token']), expected)
            self.assertFalse(data['decision']['hardware_command_sent'])

    def test_http_ticket_to_usb_command_and_duplicate_rejection(self):
        self.bridge._serial = Wire(); self.bridge.session = 'session'
        self.bridge._connected_at = time.monotonic()
        self.bridge._receive('HAND 0'); self.bridge._receive('PONG')
        self.bridge._clear_since -= 2
        with patch('vision.recognize_image', return_value=result('recyclables')):
            status, data = self.post('/api/recognize', {'image': 'data:image/png;base64,aW1hZ2U=', 'capture_source': 'live'},
                                     {'X-SortLah-Request': 'photo-upload'})
        self.assertEqual(status, 200)
        request = {'token': data['actuation_token']}
        status, response = self.post('/api/hardware/sort', request)
        self.assertEqual(status, 202)
        self.assertEqual(self.bridge._serial.writes, [b'SORT R\n'])
        self.assertEqual(self.post('/api/hardware/sort', request)[0], 409)
        self.bridge._receive('DONE SORT R')
        self.assertEqual(self.bridge.commands[response['command']['id']]['state'], 'done')


@unittest.skipUnless(os.name == 'posix', 'Pseudo-terminal requires POSIX')
class SerialIntegrationTests(unittest.TestCase):
    def test_real_pyserial_reader_assembles_fragmented_firmware_messages(self):
        import pty
        master, slave = pty.openpty()
        bridge = ESP32Bridge()
        try:
            bridge.connect(os.ttyname(slave))
            self.assertEqual(os.read(master, 100), b'PING\n')
            os.write(master, b'HAN'); time.sleep(.12)
            self.assertIsNone(bridge.status()['hand'])
            os.write(master, b'D 0\nPONG\n')
            deadline = time.monotonic() + 2
            while not bridge.status()['ready'] and time.monotonic() < deadline:
                time.sleep(.05)
            self.assertTrue(bridge.status()['ready'])
            entry = bridge.sort('deposit', bridge.session)
            self.assertEqual(os.read(master, 100), b'SORT D\n')
            os.write(master, b'DONE SO'); time.sleep(.12)
            self.assertTrue(bridge.status()['busy'])
            os.write(master, b'RT D\r\n')
            deadline = time.monotonic() + 2
            while bridge.status()['busy'] and time.monotonic() < deadline:
                time.sleep(.05)
            self.assertEqual(bridge.commands[entry['id']]['state'], 'done')
        finally:
            bridge.disconnect(); os.close(master); os.close(slave)


if __name__ == '__main__':
    unittest.main()
