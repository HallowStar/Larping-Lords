"""Server-side Tuas AI client; never import credentials into the browser app."""
import os
import base64
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from openai import OpenAI

BASE_URL = "https://cloud.tuas.ai/v1"
MODEL = "deepseek-v4.1-flash"
ENV_FILE = Path(__file__).resolve().parent / ".env"


class TuasAI:
    """Every complete() call is a new logical request with a fresh billing UUID.

    SDK retries of the same logical request retain its original Idempotency-Key.
    An existing process environment value takes precedence over the local .env.
    """

    def __init__(self, *, http_client=None, max_retries=2):
        load_dotenv(ENV_FILE, override=False)
        api_key = os.environ.get("TUAS_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("Set TUAS_API_KEY in your environment or local .env file before making a request.")
        self._client = OpenAI(
            base_url=BASE_URL,
            api_key=api_key,
            timeout=30.0,
            max_retries=max_retries,
            http_client=http_client,
        )

    def complete(self, prompt: str, *, max_tokens: int = 512) -> str:
        if not prompt.strip():
            raise ValueError("The prompt must not be empty.")
        response = self._client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=max_tokens,
            extra_headers={"Idempotency-Key": str(uuid4())},
        )
        if not response.choices or not response.choices[0].message.content:
            raise RuntimeError("Tuas returned no text reply.")
        # Avoid exposing a credential even if a remote response accidentally repeats it.
        return response.choices[0].message.content.replace(self._client.api_key, "[REDACTED]")

    def describe_image(self, image: bytes, mime_type: str, prompt: str, *, max_tokens: int = 2048) -> str:
        """Submit actual image pixels, not a filename, using the same Tuas model."""
        if mime_type not in {"image/jpeg", "image/png", "image/webp"}:
            raise ValueError("Use a JPEG, PNG or WebP image.")
        if not image or len(image) > 8 * 1024 * 1024:
            raise ValueError("Image must be nonempty and at most 8 MiB.")
        encoded = base64.b64encode(image).decode("ascii")
        response = self._client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "user", "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{encoded}"}},
            ]}],
            max_tokens=max_tokens,
            extra_body={"thinking": {"type": "disabled"}},
            extra_headers={"Idempotency-Key": str(uuid4())},
        )
        if not response.choices or not response.choices[0].message.content:
            raise RuntimeError("Tuas returned no image recognition text.")
        return response.choices[0].message.content.replace(self._client.api_key, "[REDACTED]")

    def close(self):
        self._client.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
