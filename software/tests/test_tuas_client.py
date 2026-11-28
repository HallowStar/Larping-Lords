import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import UUID

import httpx2

from tuas_client import MODEL, TuasAI


def reply(request):
    return httpx2.Response(200, request=request, json={
        "id": "test-completion", "object": "chat.completion", "created": 0,
        "model": MODEL,
        "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "Hello!"}}],
    })


class TuasClientTests(unittest.TestCase):
    def test_endpoint_model_and_fresh_uuid_for_each_new_request(self):
        requests = []

        def handle(request):
            requests.append(request)
            return reply(request)

        with patch.dict(os.environ, {"TUAS_API_KEY": "test-only-credential"}), patch("tuas_client.load_dotenv"):
            with TuasAI(http_client=httpx2.Client(transport=httpx2.MockTransport(handle))) as client:
                self.assertEqual(client.complete("Say hello"), "Hello!")
                client.complete("Say hello")
        self.assertEqual(len(requests), 2)
        keys = []
        for request in requests:
            self.assertEqual(str(request.url), "https://cloud.tuas.ai/v1/chat/completions")
            self.assertEqual(request.headers["Authorization"], "Bearer test-only-credential")
            body = json.loads(request.content)
            self.assertEqual(body["model"], MODEL)
            self.assertEqual(body["messages"], [{"role": "user", "content": "Say hello"}])
            keys.append(request.headers["Idempotency-Key"])
            self.assertEqual(UUID(keys[-1]).version, 4)
        self.assertNotEqual(*keys)

    def test_retry_reuses_the_original_billing_uuid(self):
        keys = []

        def handle(request):
            keys.append(request.headers["Idempotency-Key"])
            if len(keys) == 1:
                return httpx2.Response(500, request=request, headers={"retry-after-ms": "1"}, json={"error": {"message": "test retry"}})
            return reply(request)

        with patch.dict(os.environ, {"TUAS_API_KEY": "test-only-credential"}), patch("tuas_client.load_dotenv"):
            with TuasAI(http_client=httpx2.Client(transport=httpx2.MockTransport(handle)), max_retries=1) as client:
                self.assertEqual(client.complete("Say hello"), "Hello!")
        self.assertEqual(len(keys), 2)
        self.assertEqual(keys[0], keys[1])

    def test_missing_key_stops_before_a_client_is_created(self):
        with patch.dict(os.environ, {}, clear=True), patch("tuas_client.load_dotenv"), patch("tuas_client.OpenAI") as sdk:
            with self.assertRaisesRegex(RuntimeError, "Set TUAS_API_KEY"):
                TuasAI()
            sdk.assert_not_called()

    def test_local_env_file_loads_without_overwriting_an_existing_key(self):
        with tempfile.TemporaryDirectory() as temp:
            env_file = Path(temp) / ".env"
            env_file.write_text("TUAS_API_KEY=file-test-credential\n")
            with patch("tuas_client.ENV_FILE", env_file), patch.dict(os.environ, {}, clear=True):
                with TuasAI():
                    self.assertEqual(os.environ["TUAS_API_KEY"], "file-test-credential")
            with patch("tuas_client.ENV_FILE", env_file), patch.dict(os.environ, {"TUAS_API_KEY": "environment-test-credential"}):
                with TuasAI():
                    self.assertEqual(os.environ["TUAS_API_KEY"], "environment-test-credential")


if __name__ == "__main__":
    unittest.main()
