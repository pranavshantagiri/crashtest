"""A tiny website full of known faults. Every fault has a healthy twin, to catch false alarms.

localhost and 127.0.0.1 are the same computer but count as different sites, so one can play the outside service."""
import asyncio
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

TEXT = "<p>" + "Plain words that every visitor should be able to read. " * 8 + "</p>"
HEAD = ('<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
        '<title>Test</title><link rel="icon" href="data:,"><style>body{margin:16px;font:16px sans-serif;background:#fff;color:#111}%s</style></head><body><h1>Heading</h1>')
LINKS = "".join(f'<p><a href="/ok?{i}">Go to place number {i}</a></p>' for i in range(8))
FILL = f"document.getElementById('app').innerHTML = {TEXT!r}"


def page(body, css=""):
    return HEAD % css + body + "</body></html>"


PAGES = {
    "/ok": page(TEXT + LINKS),
    "/outside-bad": page('<div id="app"></div><script src="http://127.0.0.1:{port}/fill.js"></script>'),
    "/outside-good": page(TEXT + '<script src="http://127.0.0.1:{port}/nothing.js"></script>'),
    "/api-bad": page('<div id="app"></div><script>fetch("/data").then(r => r.text()).then(t => app.innerHTML = t)</script>'),
    "/api-good": page(TEXT + '<div id="app"></div><script>fetch("/data").then(r => r.text()).then(t => app.innerHTML = "ok").catch(() => {{}})</script>'),
    "/script-bad": page('<div id="app"></div><script src="/fill.js"></script>'),
    "/zoom-bad": page(TEXT + '<div style="width:350px;background:#eee">Fixed width</div>'),
    "/zoom-good": page(TEXT + '<div style="overflow-x:auto"><div style="width:900px">Scrolls inside its own box</div></div>'),
    "/long-bad": page(TEXT + '<div class="b">Short label here</div><div class="b">Another label</div><div class="b">Third label too</div>',
                      ".b{width:120px;height:22px;overflow:hidden;white-space:nowrap;margin:8px}"),
    "/dark-bad": page(TEXT + "<p class=x>Dark text left behind</p>", ".x{color:#222}@media(prefers-color-scheme:dark){body{background:#111;color:#eee}}"),
    "/dark-good": page(TEXT, "@media(prefers-color-scheme:dark){body{background:#111;color:#eee}}"),
    "/keys-bad": page(TEXT + LINKS, "a:focus{outline:none}"),
    "/trap": page(TEXT + LINKS + '<input id="t" aria-label="t"><a href="/ok">After</a><script>t.onkeydown = e => {{ if (e.key == "Tab") e.preventDefault() }}</script>'),
    "/firefox-bad": page(TEXT + "<button id=buy>Buy the thing</button><script>if (/Firefox/.test(navigator.userAgent)) buy.style.display = 'none'</script>"),
    "/random": page(TEXT + "<button id=ad>Changing advert</button><script>ad.style.marginLeft = Math.random() * 900 + 'px'</script>"),
    "/wide-hidden": page(TEXT + '<div style="width:2000px">Wide but cannot be scrolled to</div>', "html{overflow-x:hidden}"),
    "/evil": page(TEXT + '<img src="/x.png" alt="&lt;/script&gt;&lt;img src=x onerror=window.pwned=1&gt;" width=50 height=50><script>throw new Error("</scr" + "ipt><img src=x onerror=window.pwned=1>")</script>'),
    "/wall": HEAD % "" + "Verify you are human</body></html>",
}


class Site(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        path = self.path.split("?")[0]
        port = self.server.server_address[1]
        kind, body = "text/html", None
        if path in PAGES:
            body = PAGES[path].replace("{port}", str(port)).replace("{{", "{").replace("}}", "}")
        elif path == "/fill.js":
            kind, body = "text/javascript", FILL
        elif path == "/nothing.js":
            kind, body = "text/javascript", ""
        elif path == "/data":
            body = TEXT
        self.send_response(200 if body is not None else 404)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.end_headers()
        self.wfile.write((body or "gone").encode())
    do_HEAD = do_GET


@pytest.fixture(scope="session")
def base():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://localhost:{httpd.server_address[1]}"
    httpd.shutdown()


@pytest.fixture(scope="session")
def scan(tmp_path_factory):
    """Run a complete test with the given options; results are kept per address."""
    from crashtest.run import Options, Run
    root, done = tmp_path_factory.mktemp("runs"), {}

    def go(url, again=False, **options):
        key = (url, str(options))
        if again or key not in done:
            r = Run(url, Options(**{"pages": 1, "stress": False, "speed": False, **options}))
            r.folder = root / (r.id + ("-2" if again else ""))
            done[key] = (asyncio.run(r.execute()), r.folder)
        return done[key]
    return go
