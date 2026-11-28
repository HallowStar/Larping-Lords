"""Send one small text request to Tuas AI without printing credentials."""
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from openai import APIConnectionError, APIStatusError
from tuas_client import MODEL, TuasAI


def main():
    started = time.monotonic()
    try:
        # No automatic retries in this smoke test: one execution, one API attempt.
        with TuasAI(max_retries=0) as client:
            reply = client.complete("Say hello")
    except APIStatusError as error:
        print(f"Tuas request failed: HTTP {error.status_code}. Credentials and response body omitted.", file=sys.stderr)
        return 1
    except APIConnectionError:
        print("Could not connect to Tuas AI. Check the network and try again.", file=sys.stderr)
        return 1
    except (RuntimeError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 1
    print(f"Model: {MODEL}")
    print(f"Reply: {reply}")
    print(f"Elapsed: {time.monotonic() - started:.2f} seconds")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
