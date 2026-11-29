"""Serve the local interface, Tuas recognition and the optional USB controller."""
import argparse
import base64
import binascii
import json
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading
from urllib.parse import unquote, urlsplit
import webbrowser
from hardware import ESP32Bridge, DecisionTickets, HardwareError, list_ports

ROOT = Path(__file__).resolve().parent
VISION_LOCK = threading.BoundedSemaphore(1)
HARDWARE = ESP32Bridge()
TICKETS = DecisionTickets()


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        if urlsplit(self.path).path == '/api/hardware':
            return self.send_json(200, {**HARDWARE.status(), 'ports': list_ports()})
        if urlsplit(self.path).path == '/api/samples':
            manifest = json.loads((ROOT / 'samples/vision/manifest.json').read_text())
            return self.send_json(200, {"samples": [{"id": row["id"], "title": row["title"],
                                                     "url": '/' + row["file"]} for row in manifest["samples"]]})
        parts = Path(unquote(urlsplit(self.path).path)).parts
        if any(part.startswith('.') and part not in {'.', '..'} for part in parts):
            self.send_error(404)
            return
        return super().do_GET()

    def send_json(self, status, payload):
        body = json.dumps(payload).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_POST(self):
        path = urlsplit(self.path).path
        hardware_request = path in {'/api/hardware/connect', '/api/hardware/disconnect', '/api/hardware/sort', '/api/hardware/stop'}
        if path != '/api/recognize' and not hardware_request:
            return self.send_json(404, {"error": "Unknown endpoint."})
        port = self.server.server_address[1]
        origin = self.headers.get('Origin')
        allowed = {f'http://127.0.0.1:{port}', f'http://localhost:{port}'}
        expected_header = 'hardware-control' if hardware_request else 'photo-upload'
        if (self.headers.get('X-SortLah-Request') != expected_header or origin and origin not in allowed
                or self.headers.get('Host') not in {f'127.0.0.1:{port}', f'localhost:{port}'}):
            return self.send_json(403, {"error": "Use the local SortLah app."})
        if self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
            return self.send_json(415, {"error": "Use a JSON request."})
        try:
            length = int(self.headers.get('Content-Length', '0'))
        except ValueError:
            return self.send_json(400, {"error": "Invalid request length."})
        if length <= 0 or length > 12 * 1024 * 1024:
            return self.send_json(413, {"error": "Choose an image no larger than 8 MiB."})
        if hardware_request:
            try:
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict):
                    raise ValueError('Use a JSON object.')
                if path.endswith('/connect'):
                    if set(data) != {'port'} or data['port'] not in {p['device'] for p in list_ports()}:
                        raise ValueError('Choose an available USB serial port.')
                    return self.send_json(200, HARDWARE.connect(data['port']))
                if path.endswith('/sort'):
                    if set(data) != {'token'}:
                        raise ValueError('A server-issued decision token is required.')
                    return self.send_json(202, {'command': TICKETS.execute(data['token'], HARDWARE)})
                if data:
                    raise ValueError('This operation takes no parameters.')
                if path.endswith('/stop'):
                    return self.send_json(202, {'command': HARDWARE.stop()})
                HARDWARE.disconnect()
                return self.send_json(200, HARDWARE.status())
            except (ValueError, TypeError):
                return self.send_json(400, {'error': 'Invalid hardware request. Choose a listed port or a fresh decision token.'})
            except HardwareError as error:
                return self.send_json(409, {'error': str(error)})
        if not VISION_LOCK.acquire(blocking=False):
            return self.send_json(429, {"error": "Another photo is being identified. Please wait."})
        try:
            try:
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict) or not isinstance(data.get('image'), str):
                    raise ValueError('An encoded photo is required.')
                prefix, encoded = data['image'].split(',', 1)
                if prefix not in {'data:image/jpeg;base64', 'data:image/png;base64', 'data:image/webp;base64'}:
                    raise ValueError('Use a JPEG, PNG or WebP image.')
                image = base64.b64decode(encoded, validate=True)
                source = data.get('capture_source', 'photo')
                if not isinstance(source, str) or source not in {'photo', 'live'}:
                    raise ValueError('Invalid capture source.')
            except (ValueError, binascii.Error):
                return self.send_json(400, {"error": "The uploaded image is invalid. Use JPEG, PNG or WebP."})
            # Lazy imports keep the static interface usable without API dependencies.
            try:
                # Bind the result to the connection present BEFORE the AI call.
                session = HARDWARE.status()['session'] if data.get('capture_source') == 'live' else None
                from openai import APIConnectionError, APIStatusError
                from vision import recognize_image
            except ImportError:
                return self.send_json(503, {"error": "Start the app with .venv/bin/python server.py after installing requirements.txt."})
            try:
                local_count = None
                context = data.get('sorting_context')
                if context is not None:
                    from sorting import SortingContext
                    # Browser supplies image-derived region count only. Physical
                    # sensor/fault/fullness values require a future trusted adapter.
                    if not isinstance(context, dict) or set(context) - {'blob_count'}:
                        raise ValueError('Invalid image-derived sorting context.')
                    validated_context = SortingContext.model_validate(context)
                    local_count = validated_context.blob_count
                    result = recognize_image(image, context=validated_context)
                else:
                    result = recognize_image(image)
            except APIStatusError as error:
                return self.send_json(502, {"error": f"Tuas rejected the image request (HTTP {error.status_code}). No decision accepted."})
            except APIConnectionError:
                return self.send_json(502, {"error": "Could not reach Tuas. No decision accepted; try again when the connection returns."})
            except (ValueError, RuntimeError) as error:
                return self.send_json(422, {"error": str(error)})
            result['actuation_token'] = TICKETS.issue(result, session, local_count=local_count)
            return self.send_json(200, result)
        finally:
            VISION_LOCK.release()

    def end_headers(self):
        self.send_header('Cache-Control', 'no-cache')
        self.send_header('X-Content-Type-Options', 'nosniff')
        super().end_headers()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=5173)
    parser.add_argument('--open', action='store_true')
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    try:
        server = ThreadingHTTPServer(('127.0.0.1', args.port), partial(Handler, directory=str(root)))
    except OSError as error:
        raise SystemExit(f'Cannot start SortLah on port {args.port}: {error}. Try --port 5174.')
    url = f'http://127.0.0.1:{args.port}/'
    print(f'SortLah: {url}\nPhoto identification uses Tuas AI. Connect USB from Connections to enable hardware. Ctrl-C stops the server.', flush=True)
    if args.open:
        threading.Timer(.4, webbrowser.open, args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        HARDWARE.disconnect()
        server.server_close()


if __name__ == '__main__':
    main()
