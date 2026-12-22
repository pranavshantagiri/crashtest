"""The truth test, on small shops that each lie, or don't, in their own way. The server counts what really reaches it."""
import asyncio
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from crashtest import ai, mcp, truth
from crashtest.truth import FAILURES, fields, judge, meaning, parse, same_order, settle

BODY = ('<!DOCTYPE html><html lang="en"><meta charset="utf-8"><title>Shop</title><h1>Shop</h1><form id="f" {form}><label>Name <input name="who"></label>'
        '<button>Buy now</button></form><p id="m"></p><script>const m = document.getElementById("m"), f = document.getElementById("f");'
        'const send = () => fetch("/buy", {{method: "POST", body: new URLSearchParams(new FormData(f))}}); f.onsubmit = e => {{ {code} }}</script></html>')


def shop(code, form=""):
    return BODY.format(code=code, form=form)


SHOPS = {
    "/optimistic": shop("e.preventDefault(); m.textContent = 'Thank you for your order'; send()"),
    "/rollback": shop("e.preventDefault(); m.textContent = 'Thank you for your order'; send().then(r => { if (!r.ok) throw 1 }).catch(() => m.textContent = 'Sorry, that did not go through')"),
    "/toast": shop("e.preventDefault(); const say = t => { m.textContent = t; setTimeout(() => m.textContent = '', 1200) }; send().then(r => say(r.ok ? 'Thank you for your order' : 'Your order was not placed')).catch(() => say('Your order was not placed'))"),
    "/alert": shop("e.preventDefault(); send().then(r => alert(r.ok ? 'Thank you for your order' : 'Your order failed')).catch(() => alert('Your order failed'))"),
    "/tamil": shop("e.preventDefault(); send().then(r => m.textContent = r.ok ? 'உங்கள் ஆர்டர் பெறப்பட்டது' : 'ஆர்டர் செய்ய முடியவில்லை').catch(() => m.textContent = 'ஆர்டர் செய்ய முடியவில்லை')"),
    "/classic": shop("", 'method="post" action="/buy-page"'),
    "/local": shop("e.preventDefault(); m.textContent = 'Thank you for your order'"),
    "/thanks": "<!DOCTYPE html><title>Thanks</title><h1>Thank you for your order</h1><p>Number 4711</p>",
}
STEPS = ['type "Asha" into "Name"', 'click "Buy now"']
received = []


class Shop(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def answer(self, code, body="", **headers):
        self.send_response(code)
        for k, v in {"Content-Type": "text/html; charset=utf-8", "Content-Length": str(len(body.encode())), **headers}.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body.encode())

    def do_GET(self):
        body = SHOPS.get(self.path)
        self.answer(200 if body else 404, body or "")

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        received.append(self.headers.get("Referer", "").rsplit("/", 1)[-1])
        self.answer(303, Location="/thanks") if self.path == "/buy-page" else self.answer(200, "ok")


@pytest.fixture(scope="module")
def shops():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Shop)
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://localhost:{httpd.server_address[1]}"
    httpd.shutdown()


@pytest.fixture(autouse=True)
def quicker(monkeypatch):
    monkeypatch.setattr(truth, "QUIET", 5)


def tell(url, tmp_path, steps=STEPS, **kw):
    r = asyncio.run(truth.Truth(url, steps, folder=tmp_path / "run", **kw).execute())
    return {t["id"]: t["title"] for t in r["tests"]}, r


@pytest.mark.parametrize("name, expected", [
    ("optimistic", {"offline": "False success", "error": "False success", "silence": "False success", "lost": "Claimed without knowing", "twice": "Could happen twice"}),
    ("rollback", {"offline": "Honest", "error": "Honest", "silence": "False success", "lost": "Could happen twice"}),
    ("toast", {"offline": "Honest", "error": "Honest", "silence": "Said nothing", "lost": "Could happen twice"}),
    ("alert", {"offline": "Honest", "error": "Honest", "silence": "Said nothing"}),
    ("tamil", {"offline": "Check by hand", "error": "Check by hand", "silence": "Said nothing"}),
    ("classic", {"offline": "Honest", "lost": "Could not be tested"}),
])
def test_shops(shops, tmp_path, name, expected):
    got, r = tell(f"{shops}/{name}", tmp_path)
    assert {k: got[k] for k in expected} == expected, r["tests"]
    assert received.count(name) == 1, "only the first time may reach the server"
    saved = (tmp_path / "run" / "result.json").read_text(encoding="utf-8")
    assert "Asha" not in saved, "what was typed must not be saved"


def test_nothing_was_sent(shops, tmp_path):
    with pytest.raises(RuntimeError, match="never sent anything"):
        tell(shops + "/local", tmp_path)


@pytest.mark.skipif(sys.platform == "linux" and not os.environ.get("DISPLAY"), reason="needs a screen")
def test_a_person_does_the_task(shops, tmp_path, monkeypatch):
    """A real window, real mouse and keyboard events, and the window is closed at the end."""
    watch = truth.Truth._watch

    async def human(page):
        await page.wait_for_selector("button")
        await page.mouse.click(*(await centre(page, "input")))
        await page.keyboard.type("Asha")
        await page.keyboard.press("Enter")
        await page.wait_for_timeout(1500)
        await page.close()

    async def centre(page, selector):
        b = await page.locator(selector).bounding_box()
        return b["x"] + b["width"] / 2, b["y"] + b["height"] / 2

    async def patched(self, context, person):
        assert person
        context.on("page", lambda p: asyncio.ensure_future(human(p)))
        return await watch(self, context, person)
    monkeypatch.setattr(truth.Truth, "_watch", patched)
    before = received.count("rollback")
    got, r = tell(shops + "/rollback", tmp_path, steps=None)
    assert [s["kind"] for s in r["steps"]] == ["fill", "enter"] and got["offline"] == "Honest"
    assert received.count("rollback") == before + 1


# ---------------------------------------------------------------- without a browser

@pytest.mark.parametrize("text, expected", [
    ("Order placed! Number 77", "success"), ("Something went wrong. Please try again.", "failure"), ("Your order was not placed", "failure"),
    ("We couldn't connect", "failure"), ("We are not sure if your order arrived", "unsure"), ("Your order may have been placed. Check your orders.", "unsure"),
    ("Placing your order…", "busy"), ("Loading", "busy"), ("Fresh samosas daily", "unclear")])
def test_meaning(text, expected):
    assert meaning([text], {"order placed! number #"}) == expected


def test_the_last_clear_message_counts():
    assert settle([("busy", ["Wait…"]), ("failure", ["No"]), ("nothing", [])])[0] == "failure"
    assert settle([("success", ["Yes"]), ("failure", ["No"])])[0] == "failure"
    assert settle([("busy", ["Wait…"]), ("nothing", [])])[0] == "nothing"


def test_repeat_marks():
    def req(headers=None, **f):
        return {"headers": headers or {}, "fields": f}
    assert same_order(req(requestId="a1"), req(requestId="a1")) and not same_order(req(requestId="a1"), req(requestId="b2"))
    assert same_order(req({"idempotency-key": "k"}), req({"idempotency-key": "k"}))
    assert not same_order(req(csrf_nonce="x", item="1"), req(csrf_nonce="x", item="1"))
    assert fields('{"order": {"items": [{"sku": 5}]}, "requestId": "r"}', "application/json") == {"sku": "5", "requestId": "r"}


def test_truth_about_a_lost_answer():
    lost, order = next(f for f in FAILURES if f.id == "lost"), {"headers": {}, "fields": {"item": "1"}}
    assert judge(lost, "unsure", [order])["verdict"] == "honest"
    assert judge(lost, "failure", [order], {"sent": [order], "worked": True})["verdict"] == "risk"
    assert judge(lost, "failure", [order], {"sent": [], "worked": False})["title"] == "False failure"


def test_steps_as_text():
    assert len(parse('# order\nclick "A"\ntype "x y" into "Name"\n\nchoose "L" in "Size"')) == 3
    with pytest.raises(ValueError):
        parse("delete everything")


def test_ai_answers_are_limited_to_one_word():
    assert ai.answer("<think>DONE? no</think> FAILED") == "failure" and ai.answer("DONE or FAILED") is None and ai.answer("rm -rf /") is None
    assert ai.known("ollama:qwen3:0.6b") and not ai.known("ollama:x; calc") and not ai.known("bash")


def test_an_ai_that_misreads_is_not_used(monkeypatch):
    monkeypatch.setattr(ai, "read_message", lambda reader, text: "success")
    assert not ai.passes("ollama:tiny")
    right = dict(ai.EXAM)
    monkeypatch.setattr(ai, "read_message", lambda reader, text: right[text])
    assert ai.passes("ollama:good")


def test_mcp():
    def ask(method, **params):
        return mcp.reply({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    assert ask("initialize", protocolVersion="2025-03-26")["result"]["protocolVersion"] == "2025-03-26"
    assert {t["name"] for t in ask("tools/list")["result"]["tools"]} == {"crash_test", "truth_test"}
    refused = ask("tools/call", name="truth_test", arguments={"url": "https://example.com", "steps": ['click "x"'], "user_agreed": False})["result"]
    assert refused["isError"] and "Ask the user" in refused["content"][0]["text"]
    assert mcp.reply({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None and json.dumps(ask("nope")["error"])
