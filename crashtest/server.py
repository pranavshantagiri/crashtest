"""Small web server: the dashboard, the phone submission page, the demo site and a JSON API.

Only the laptop itself (localhost) may start scans or manage the queue;
phones on the Wi-Fi can only suggest public websites.
"""
import io
import json
import logging
import mimetypes
import re
import socket
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from . import DEMO_DIR, REPORTS_DIR, WEB_DIR, safety, scanner
from .profiles import select_profiles

log = logging.getLogger("crashtest")
mimetypes.add_type("font/woff2", ".woff2")
ID_RE = re.compile(r"^[A-Za-z0-9-]{1,80}$")


class App:
    def __init__(self, port: int, windows: int, headless: bool, quick: bool = False):
        self.port = port
        self.windows = windows
        self.headless = headless
        self.quick = quick
        self.lock = threading.Lock()
        self.scan: scanner.Scan | None = None
        self.queue: list[dict] = []
        self.lan_url = f"http://{lan_ip()}:{port}/submit"
        try:  # the browsers a scan will use, so the dashboard can preview them
            self.profiles = [{"id": p.id, "label": p.label, "browser": p.browser, "device": p.device,
                              "kind": p.kind, "viewport": [p.width, p.height]}
                             for p in select_profiles(windows)]
        except RuntimeError:
            self.profiles = []

    # ---------------------------------------------------------------- scans
    def start_scan(self, url: str, source: str = "presenter") -> scanner.Scan:
        with self.lock:
            if self.scan and self.scan.status in ("running", "scoring"):
                raise RuntimeError("A crash test is already running.")
            self.scan = scanner.Scan(url, self.windows, self.headless, source, self.quick)
            scan = self.scan
        threading.Thread(target=self._run, args=(scan,), daemon=True).start()
        return scan

    @staticmethod
    def _run(scan):
        try:
            scan.run()
        except Exception as err:
            log.exception("Scan failed")
            scan.fail(err)

    def state(self) -> dict:
        with self.lock:
            scan = self.scan
            queue = [{k: v for k, v in q.items() if k != "ip"} for q in self.queue if q["status"] == "waiting"]
        return {
            "scan": scan.snapshot() if scan else None,
            "queue": queue,
            "history": scanner.history(),
            "submitUrl": self.lan_url,
            "windows": self.windows,
            "profiles": self.profiles,
        }

    def submit(self, raw_url: str, nickname: str, ip: str) -> dict:
        url = safety.check_public(raw_url)
        nickname = re.sub(r"[^\w .'-]", "", nickname or "")[:20].strip()
        with self.lock:
            waiting = [q for q in self.queue if q["status"] == "waiting"]
            if len(waiting) >= 30:
                raise safety.UnsafeUrl("The queue is full. Try again in a minute!")
            if sum(1 for q in waiting if q["ip"] == ip) >= 3:
                raise safety.UnsafeUrl("You already have 3 sites in the queue.")
            if any(q["url"] == url for q in waiting):
                raise safety.UnsafeUrl("Someone already suggested that one!")
            item = {"id": uuid.uuid4().hex[:8], "url": url, "by": nickname, "ip": ip,
                    "status": "waiting", "at": time.time()}
            self.queue.append(item)
            position = len(waiting) + 1
        return {"ok": True, "position": position, "url": url}

    def queue_action(self, item_id: str, action: str):
        with self.lock:
            item = next((q for q in self.queue if q["id"] == item_id), None)
        if not item:
            raise KeyError(item_id)
        if action == "run":
            self.start_scan(item["url"], source=f"audience:{item['by'] or 'anonymous'}")
            item["status"] = "done"
        else:
            item["status"] = "rejected"


def lan_ip() -> str:
    """The laptop's address on the Wi-Fi (no traffic is sent)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def qr_svg(text: str) -> bytes:
    import qrcode
    import qrcode.image.svg
    img = qrcode.make(text, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=2)
    buf = io.BytesIO()
    img.save(buf)
    return buf.getvalue()


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        server_version = "CrashTest/1.0"

        def log_message(self, fmt, *args):
            pass  # keep the terminal clean for the demo

        @property
        def local(self) -> bool:
            return self.client_address[0] in ("127.0.0.1", "::1")

        # ------------------------------------------------------------ helpers
        def send(self, code: int, body: bytes, ctype: str, cache: bool = False):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "max-age=60" if cache else "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def json(self, data, code: int = 200):
            self.send(code, json.dumps(data).encode(), "application/json; charset=utf-8")

        def file(self, root: Path, rel: str):
            root = root.resolve()
            path = (root / unquote(rel)).resolve()
            if path.is_dir():
                path = path / "index.html"
            if root not in path.parents and path != root or not path.is_file():
                return self.send(404, b"<h1>404 - Not found</h1>", "text/html; charset=utf-8")
            ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype in ("application/javascript",):
                ctype += "; charset=utf-8"
            self.send(200, path.read_bytes(), ctype, cache=root != WEB_DIR.resolve())

        def body(self) -> dict:
            length = min(int(self.headers.get("Content-Length") or 0), 4096)
            try:
                return json.loads(self.rfile.read(length) or b"{}")
            except ValueError:
                return {}

        # ------------------------------------------------------------ routes
        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            path = urlsplit(self.path).path
            if path in ("/", "/index.html"):
                if not self.local:  # phones land on the submission page
                    return self.file(WEB_DIR, "submit.html")
                return self.file(WEB_DIR, "index.html")
            if path == "/submit":
                return self.file(WEB_DIR, "submit.html")
            if path.startswith("/static/"):
                return self.file(WEB_DIR, path[len("/static/"):])
            if path == "/demo":
                self.send_response(301)
                self.send_header("Location", "/demo/")
                return self.end_headers()
            if path.startswith("/demo/"):
                return self.file(DEMO_DIR, path[len("/demo/"):])
            if path.startswith("/reports/") and self.local:
                return self.file(REPORTS_DIR, path[len("/reports/"):])
            if path == "/api/state":
                return self.json(app.state())
            if path == "/api/qr.svg":
                return self.send(200, qr_svg(app.lan_url), "image/svg+xml")
            if path.startswith("/api/result/") and self.local:
                scan_id = path.rsplit("/", 1)[-1]
                result = scanner.load(scan_id) if ID_RE.match(scan_id) else None
                if app.scan and app.scan.id == scan_id and app.scan.result:
                    result = app.scan.result
                return self.json(result or {"error": "not found"}, 200 if result else 404)
            self.send(404, b"<h1>404 - Not found</h1>", "text/html; charset=utf-8")

        def do_POST(self):
            path = urlsplit(self.path).path
            data = self.body()
            try:
                if path == "/api/submit":
                    return self.json(app.submit(str(data.get("url", "")), str(data.get("name", "")),
                                                self.client_address[0]))
                if not self.local:
                    return self.json({"error": "Only the presenter's laptop can do that."}, 403)
                if path == "/api/scan":
                    url = safety.normalise(str(data.get("url", "")))
                    scan = app.start_scan(url)
                    return self.json({"ok": True, "id": scan.id})
                m = re.match(r"^/api/queue/([a-f0-9]{8})/(run|reject)$", path)
                if m:
                    app.queue_action(m.group(1), m.group(2))
                    return self.json({"ok": True})
            except safety.UnsafeUrl as err:
                return self.json({"error": str(err)}, 400)
            except RuntimeError as err:
                return self.json({"error": str(err)}, 409)
            except KeyError:
                return self.json({"error": "Not found"}, 404)
            self.json({"error": "Not found"}, 404)

    return Handler


def serve(port: int, windows: int, headless: bool, quick: bool = False) -> tuple[ThreadingHTTPServer, App]:
    app = App(port, windows, headless, quick)
    ThreadingHTTPServer.request_queue_size = 64  # the dashboard loads several screenshots at once
    httpd = ThreadingHTTPServer(("0.0.0.0", port), make_handler(app))
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, app
