import base64
import functools
import http.client
from http.server import ThreadingHTTPServer
import io
import json
import os
import threading
import unittest
from unittest.mock import patch
from uuid import UUID

import httpx2
from PIL import Image

from server import Handler
from tuas_client import TuasAI
from vision import Observation, ItemObservation, parse_observation, prepare_image, recognize_image, suggest_destination


def observation(**updates):
    result = dict(scene="single_item", primary_item="paper", description="Printed paper flyer.", material="paper", item_count=1,
                  visibly_contaminated=False, liquid_visible=False, crushed_or_damaged=False, hazard_visible=False,
                  hand_visible=False, uncertain=False, deposit_mark_visible=False)
    result.update(updates)
    if result['item_count'] == 1:
        result['items'] = [ItemObservation(kind=result['primary_item'], empty_visible=True, clean_dry_visible=True,
                                          **(dict(item_type='metal_drink_can' if result['primary_item']=='beverage_can' else 'single_use_plastic_drink_bottle', deposit_mark='visible', barcode='readable', condition='appears_empty_or_clean') if result['primary_item'] in {'beverage_can','plastic_drink_bottle'} else {}),
                                          uncertain=result['uncertain'], liquid_visible=result['liquid_visible'], visibly_contaminated=result['visibly_contaminated'])]
    return Observation(**result)


def image_bytes():
    output = io.BytesIO()
    Image.new('RGB', (48, 32), 'white').save(output, format='PNG')
    return output.getvalue()


class VisionTests(unittest.TestCase):
    def test_file_contents_are_encoded_and_billing_uuid_changes(self):
        requests = []
        def handle(request):
            requests.append(request)
            return httpx2.Response(200, request=request, json={"id": "vision-test", "object": "chat.completion", "created": 0,
                "model": "deepseek-v4.1-flash", "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": observation().model_dump_json()}}]})
        with patch.dict(os.environ, {"TUAS_API_KEY": "test-only-credential"}), patch('tuas_client.load_dotenv'):
            with TuasAI(http_client=httpx2.Client(transport=httpx2.MockTransport(handle))) as client:
                first = recognize_image(image_bytes(), client)
                recognize_image(image_bytes(), client)
        self.assertEqual(first['decision']['category'], 'recyclables')
        self.assertFalse(first['decision']['hardware_command_sent'])
        keys = []
        for request in requests:
            body = json.loads(request.content)
            self.assertEqual(body['thinking'], {'type': 'disabled'})
            content = body['messages'][0]['content']
            self.assertEqual(content[1]['type'], 'image_url')
            payload = base64.b64decode(content[1]['image_url']['url'].split(',', 1)[1])
            self.assertTrue(payload.startswith(b'\xff\xd8\xff'))
            self.assertNotIn('expected_type', content[0]['text'])
            keys.append(request.headers['Idempotency-Key'])
            self.assertEqual(UUID(keys[-1]).version, 4)
        self.assertNotEqual(*keys)

    def test_invalid_image_never_reaches_the_provider(self):
        with patch('vision.TuasAI') as client:
            with self.assertRaises(ValueError):
                recognize_image(b'TUAS_API_KEY=not-an-image')
            client.assert_not_called()

    def test_invalid_ai_answer_returns_explicit_general_fallback(self):
        class InvalidAI:
            def describe_image(self, *args): return 'not valid JSON'
        result = recognize_image(image_bytes(), InvalidAI())
        self.assertFalse(result['ai_available'])
        self.assertIsNone(result['observation'])
        self.assertEqual(result['decision']['rule'], 'no_ai')
        self.assertEqual(result['decision']['category'], 'general')
        self.assertFalse(result['decision']['hardware_command_sent'])

    def test_resize_preserves_aspect_ratio_and_removes_metadata(self):
        output = io.BytesIO()
        Image.new('RGB', (2000, 1000), 'white').save(output, format='PNG')
        data, meta = prepare_image(output.getvalue())
        self.assertEqual((meta['width'], meta['height']), (1280, 640))
        with Image.open(io.BytesIO(data)) as image:
            self.assertEqual(len(image.getexif()), 0)

    def test_inconsistent_or_malformed_results_are_rejected(self):
        for value in ['{}', 'not json', observation(scene='empty').model_dump_json(), observation(item_count=2).model_dump_json()]:
            with self.assertRaises(ValueError):
                parse_observation(value)

    def test_mixed_hazard_and_uncertain_results_fall_back_and_hands_wait(self):
        for updates in [dict(scene='multiple_items', item_count=2), dict(hazard_visible=True), dict(uncertain=True)]:
            self.assertEqual(suggest_destination(observation(**updates))['category'], 'general')
        result = suggest_destination(observation(primary_item='tissue', hand_visible=True))
        self.assertEqual(result['category'], 'general')
        self.assertEqual(result['action'], 'WAIT')

    def test_candidate_routes_do_not_claim_deposit_verification(self):
        cases = [('beverage_can', 'deposit'), ('plastic_drink_bottle', 'deposit'), ('glass_bottle', 'recyclables'), ('tissue', 'general'), ('wrapper', 'general')]
        for item, expected in cases:
            result = suggest_destination(observation(primary_item=item))
            self.assertEqual(result['category'], expected)
            self.assertFalse(result['deposit_eligibility_verified'])
            self.assertTrue(result['advisory_only'])
        self.assertEqual(suggest_destination(observation(primary_item='beverage_can', crushed_or_damaged=True))['category'], 'deposit')
        self.assertEqual(suggest_destination(observation(primary_item='paper', visibly_contaminated=True))['category'], 'recyclables')


class QuietHandler(Handler):
    def log_message(self, *args):
        pass


class PhotoEndpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), QuietHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown(); cls.server.server_close(); cls.thread.join()

    def request(self, method, path, data=None, extra_headers=None):
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_address[1], timeout=5)
        headers = {'Content-Type': 'application/json', 'X-SortLah-Request': 'photo-upload'}
        headers.update(extra_headers or {})
        conn.request(method, path, body=json.dumps(data or {}), headers=headers)
        response = conn.getresponse(); status = response.status; body = response.read(); conn.close()
        return status, body

    def test_upload_calls_server_side_recognition(self):
        payload = image_bytes()
        with patch('vision.recognize_image', return_value={'decision': {'category': 'general', 'hardware_command_sent': False}}) as identify:
            status, body = self.request('POST', '/api/recognize', {'image': 'data:image/png;base64,' + base64.b64encode(payload).decode()})
        self.assertEqual(status, 200)
        identify.assert_called_once_with(payload)
        self.assertFalse(json.loads(body)['decision']['hardware_command_sent'])

    def test_cross_origin_and_invalid_payloads_are_rejected(self):
        with patch('vision.recognize_image') as identify:
            self.assertEqual(self.request('POST', '/api/recognize', {}, {'Origin': 'https://unrelated.example'})[0], 403)
            self.assertEqual(self.request('POST', '/api/recognize', {'image': 'not-an-image'})[0], 400)
            identify.assert_not_called()

    def test_provider_errors_do_not_expose_credentials_or_accept_a_decision(self):
        with patch('vision.recognize_image', side_effect=ValueError('Invalid observation.')):
            status, body = self.request('POST', '/api/recognize', {'image': 'data:image/png;base64,' + base64.b64encode(image_bytes()).decode()})
        self.assertEqual(status, 422)
        self.assertNotIn('decision', json.loads(body))
        self.assertNotIn('TUAS_API_KEY', body.decode())

    def test_samples_endpoint_excludes_expected_answers(self):
        status, body = self.request('GET', '/api/samples')
        self.assertEqual(status, 200)
        samples = json.loads(body)['samples']
        self.assertEqual(len(samples), 8)
        self.assertNotIn('expected_type', body.decode())

    def test_browser_cannot_invent_physical_sensor_values(self):
        with patch('vision.recognize_image') as identify:
            status, _ = self.request('POST', '/api/recognize', {
                'image': 'data:image/png;base64,' + base64.b64encode(image_bytes()).decode(),
                'sorting_context': {'hand_sensor': False}})
        self.assertEqual(status, 422)
        identify.assert_not_called()


if __name__ == '__main__':
    unittest.main()
