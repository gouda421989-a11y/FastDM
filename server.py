"""Local API used by the browser extension (127.0.0.1 only)."""
import json, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 9614
ALLOWED_HEADERS = {"referer": "Referer", "cookie": "Cookie", "user-agent": "User-Agent"}


def start_server(manager, port=PORT):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _origin_ok(self):
            return self.headers.get("Origin", "").startswith(
                ("chrome-extension://", "moz-extension://"))

        def _send(self, code, obj=None):
            body = json.dumps(obj or {}).encode()
            self.send_response(code)
            if self._origin_ok():
                self.send_header("Access-Control-Allow-Origin", self.headers["Origin"])
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-FastDM")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self):
            self._send(200 if self._origin_ok() else 403)

        def do_GET(self):
            self._send(200, {"app": "FastDM"}) if self.path == "/ping" else self._send(404)

        def do_POST(self):
            if self.path != "/add" or not self._origin_ok() or not self.headers.get("X-FastDM"):
                return self._send(403)
            try:
                n = min(int(self.headers.get("Content-Length", 0)), 1_000_000)
                data = json.loads(self.rfile.read(n) or b"{}")
                hdrs = {ALLOWED_HEADERS[k.lower()]: v for k, v in (data.get("headers") or {}).items()
                        if k.lower() in ALLOWED_HEADERS}
                manager.add(data["url"], headers=hdrs, video=bool(data.get("video")))
                self._send(200, {"ok": True})
            except Exception as e:
                self._send(400, {"ok": False, "error": str(e)})

    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
