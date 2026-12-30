r"""Serves the Approval Desk page and its small JSON API on this computer only.

Run it from the repository folder:
    .\.venv\Scripts\python -m desk
Then open http://127.0.0.1:8765 in your browser.

Uses only Python's built-in web server, so nothing needs installing. It listens
on 127.0.0.1, so other computers cannot reach it.
"""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from desk.desk import Desk

HOST, PORT = "127.0.0.1", 8765
PAGE = Path(__file__).with_name("page.html")
MAX_BODY = 64 * 1024  # bytes
MAX_MESSAGE = 4000  # characters


def make_handler(desk):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, status, body, content_type):
            data = body if isinstance(body, bytes) else body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'self' 'unsafe-inline'")
            self.end_headers()
            self.wfile.write(data)

        def _json(self, status, payload):
            self._send(status, json.dumps(payload), "application/json")

        def _read_json(self):
            try:
                length = int(self.headers.get("Content-Length", 0))
                if not 0 < length <= MAX_BODY:
                    return None
                body = json.loads(self.rfile.read(length))
                return body if isinstance(body, dict) else None
            except (ValueError, json.JSONDecodeError):
                return None

        def do_GET(self):
            if self.path == "/":
                self._send(200, PAGE.read_bytes() if PAGE.exists() else "Approval Desk page is not built yet.", "text/html; charset=utf-8")
            elif self.path == "/api/state":
                self._json(200, desk.state())
            else:
                self._json(404, {"error": "not found"})

        def do_POST(self):
            body = self._read_json()
            if body is None:
                self._json(400, {"error": "send a small JSON object"})
            elif self.path == "/api/submit":
                message = body.get("message")
                customer = body.get("customer_id") or None
                if not isinstance(message, str) or not message.strip() or len(message) > MAX_MESSAGE:
                    self._json(400, {"error": "message must be 1 to 4000 characters"})
                elif customer is not None and not isinstance(customer, str):
                    self._json(400, {"error": "customer_id must be text"})
                else:
                    self._json(200, {"job_id": desk.submit(message, customer).id})
            elif self.path == "/api/decide":
                approval_id, approve = body.get("id"), body.get("approve")
                if not isinstance(approval_id, int) or not isinstance(approve, bool):
                    self._json(400, {"error": "send an id and true or false"})
                else:
                    self._json(200, {"ok": desk.decide(approval_id, approve)})
            else:
                self._json(404, {"error": "not found"})

        def log_message(self, format, *args):
            pass  # keep the console quiet

    return Handler


def main():
    desk = Desk()
    server = ThreadingHTTPServer((HOST, PORT), make_handler(desk))
    print(f"Approval Desk is running at http://{HOST}:{PORT}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")


if __name__ == "__main__":
    main()
