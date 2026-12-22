"""The local app. It listens on this computer only."""
import asyncio
import json
import mimetypes
import re
import shutil
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from . import DEMO_DIR, RUNS_DIR, WEB_DIR, run as runs, safety

mimetypes.add_type("image/webp", ".webp")
mimetypes.add_type("text/javascript", ".js")
ID = re.compile(r"^\d{8}-\d{6}-[A-Za-z0-9-]{1,40}$")


class App:
    def __init__(self):
        self.current: runs.Run | None = None
        self.lock = threading.Lock()

    def start(self, url: str, options: runs.Options) -> runs.Run:
        with self.lock:
            if self.current and self.current.state == "running":
                raise RuntimeError("A crash test is already running.")
            self.current = r = runs.Run(url, options)

        def work():
            try:
                asyncio.run(r.execute())
            except Exception as err:
                if r.state == "running":
                    r.state, r.error = "error", str(err)[:300]
        threading.Thread(target=work, daemon=True).start()
        return r


def handler(app: App, port: int):
    hosts = {f"localhost:{port}", f"127.0.0.1:{port}"}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, code, body, kind="application/json; charset=utf-8"):
            if not isinstance(body, bytes):
                body = json.dumps(body).encode()
            self.send_response(code)
            for k, v in (("Content-Type", kind), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"),
                         ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer")):
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def file(self, root: Path, name: str):
            root = root.resolve()
            p = (root / unquote(name)).resolve()
            if p.is_dir():
                p = p / "index.html"
            if root not in p.parents or not p.is_file():
                return self.send(404, b"<h1>Not found</h1>", "text/html; charset=utf-8")
            kind = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
            self.send(200, p.read_bytes(), kind + ("; charset=utf-8" if kind.startswith("text/") else ""))

        def allowed(self) -> bool:
            """Other websites must not be able to drive this app from the visitor's browser."""
            origin = self.headers.get("Origin")
            return self.headers.get("Host") in hosts and (origin is None or urlsplit(origin).netloc in hosts)

        def do_GET(self):
            if not self.allowed():
                return self.send(403, {"error": "Forbidden"})
            path = urlsplit(self.path).path
            if path == "/":
                return self.file(WEB_DIR, "index.html")
            if path.startswith("/demo/"):
                return self.file(DEMO_DIR, path[6:])
            if path.startswith("/web/"):
                return self.file(WEB_DIR, path[5:])
            if path.startswith("/runs/"):
                return self.file(RUNS_DIR, path[6:])
            if path == "/api/live":
                return self.send(200, app.current.live() if app.current else {"state": "idle"})
            if path == "/api/history":
                return self.send(200, runs.history())
            if path.startswith("/api/frame/"):
                jpg = app.current and app.current.frames.get(path[11:])
                return self.send(200, jpg, "image/jpeg") if jpg else self.send(404, {"error": "No picture yet"})
            self.send(404, {"error": "Not found"})

        do_HEAD = do_GET

        def do_POST(self):
            # Read it even when refusing: hanging up on unread data resets the connection on Windows
            try:
                body = self.rfile.read(max(0, min(int(self.headers.get("Content-Length") or 0), 65536)))
            except ValueError:
                body = b""
            if not self.allowed() or "application/json" not in (self.headers.get("Content-Type") or ""):
                return self.send(403, {"error": "Forbidden"})
            try:
                data = json.loads(body or b"{}")
                if self.path == "/api/run":
                    url = safety.normalise(str(data.get("url", "")))
                    o = runs.Options(pages=max(1, min(25, int(data.get("pages", 3)))), stress=bool(data.get("stress", True)), speed=bool(data.get("speed", True)))
                    return self.send(200, {"id": app.start(url, o).id})
                if self.path == "/api/delete":
                    name = str(data.get("id", ""))
                    if not ID.match(name) or not runs.read(RUNS_DIR / name):
                        return self.send(404, {"error": "Not found"})
                    shutil.rmtree(RUNS_DIR / name)
                    return self.send(200, {"ok": True})
            except (ValueError, TypeError) as err:
                return self.send(400, {"error": str(err) if isinstance(err, safety.UnsafeUrl) else "That request wasn't understood."})
            except RuntimeError as err:
                return self.send(409, {"error": str(err)})
            self.send(404, {"error": "Not found"})
    return Handler


def serve(port: int) -> tuple[ThreadingHTTPServer, App]:
    app = App()
    ThreadingHTTPServer.request_queue_size = 64
    httpd = ThreadingHTTPServer(("127.0.0.1", port), handler(app, port))
    if port == 0:
        httpd.RequestHandlerClass = handler(app, httpd.server_address[1])
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, app
