import asyncio
import http.client
import json

import pytest

from crashtest import crawl, film, rules, safety, server, speed
from crashtest.engine import site
from crashtest.run import compare


def test_speed_curves_match_lighthouse_control_points():
    for value, expected in ((2500, .9), (4000, .5)):
        assert speed.curve(value, 2500, 4000) == pytest.approx(expected, abs=.005)
    assert speed.curve(0, .1, .25) == 1


@pytest.mark.parametrize("url, expected", [
    ("https://www.example.com/a", "example.com"), ("https://cdn.shop.co.uk/", "shop.co.uk"), ("https://x.annauniv.ac.in", "annauniv.ac.in"), ("http://127.0.0.1:80", "127.0.0.1")])
def test_site(url, expected):
    assert site(url) == expected


def test_same_error_in_different_browsers():
    words = ["Cannot read properties of undefined (reading 'fn')", "TypeError: can't access property \"fn\", t is undefined"]
    assert len({rules.same_error(w) for w in words}) == 1


def test_crawler_picks_varied_and_harmless_pages(monkeypatch):
    import asyncio
    from urllib.robotparser import RobotFileParser
    rp = RobotFileParser()
    rp.parse(["User-agent: *", "Disallow: /private"])
    monkeypatch.setattr(crawl, "_robots", lambda o: rp)
    links = [{"url": "https://a.com" + p, "sameOrigin": True} for p in
             ("/index.html", "/logout", "/private/x", "/news/one", "/news/two", "/about", "/file.pdf", "/item/1234", "/item/9876")]
    got = asyncio.run(crawl.choose("https://a.com/", links, 3))
    assert got == ["https://a.com/news/one", "https://a.com/about", "https://a.com/item/1234"]


def finding(i, sev="serious", cat="works", pages=("/",), sure=True):
    return {"id": i, "severity": sev, "category": cat, "pages": list(pages), "sure": sure, "title": i, "detail": ""}


def test_scores():
    assert rules.grade([], 1, [], True)["overall"] == 100
    assert rules.grade([finding("a", "critical")], 1, [], True)["grade"] == "F"
    one, many = rules.grade([finding("a")], 5, [], True), rules.grade([finding("a", pages=map(str, range(5)))], 5, [], True)
    assert one["scores"]["works"] > many["scores"]["works"]
    assert "speed" not in one["scores"] and "resilience" not in rules.grade([], 1, [], False)["scores"]


def test_each_problem_knows_what_fixing_it_is_worth():
    fs = [{**finding("a", "critical"), "rule": "http-error"}, {**finding("b", "minor", "find"), "rule": "no-preview"}, {**finding("c", cat="speed"), "rule": "slow"}]
    rules.worth(fs, 1, [], False)
    assert fs[0]["gain"] > fs[1]["gain"] > 0 and fs[2]["gain"] is None and fs[1]["quick"] and not fs[0]["quick"]
    assert rules.grade(fs, 1, [], False)["capped"] and sum(rules.grade([], 1, [], True)["weights"].values()) == pytest.approx(100, abs=.5)


def test_film_covers_the_load_and_shows_what_was_on_screen():
    assert film.moments(3.7) == [.5, 1, 1.5, 2, 2.5, 3, 3.5, 4] and film.moments(.5)[-1] == .5
    assert film.pick([(.4, b"a"), (1.2, b"b")], [.3, .5, 1, 1.5]) == [None, b"a", b"a", b"b"]


def test_downloads_are_added_up_by_kind_and_company():
    req = lambda u, k, n: {"url": u, "kind": k, "bytes": n, "start": 0, "end": 1, "status": 200}
    s = film.summary([req("https://a.com/", "page", 10), req("https://cdn.a.com/x.js", "script", 500), req("https://www.google-analytics.com/g.js", "script", 70)], "https://a.com/")
    assert s["kinds"][0] == {"kind": "script", "count": 2, "bytes": 570} and s["total"] == 3
    assert s["others"] == [{"site": "google-analytics.com", "what": "Visitor statistics", "count": 1, "bytes": 70}]


def test_protection_list_accepts_the_modern_framing_rule():
    on = {p["name"]: p["on"] for p in rules.protection("https://a.com/", {"content-security-policy": "frame-ancestors 'none'"})}
    assert on["Encrypted connection"] and on["Can't be hidden inside another site"] and not on["Always uses encryption"]


def test_untested_pages_are_not_called_fixed():
    old = {"id": "o", "when": "", "overall": 1, "grade": "F", "scores": {}, "findings": [finding("gone", pages=["/a"]), finding("unseen", pages=["/b"])], "pages": [{"path": "/a"}, {"path": "/b"}]}
    new = {"findings": [finding("n", pages=["/a"])], "pages": [{"path": "/a"}]}
    c = compare(old, new)
    assert [f["title"] for f in c["fixed"]] == ["gone"] and c["new"] == ["n"]


@pytest.mark.parametrize("bad", ["", "ftp://a.com", "nonsense", "https://u:p@a.com", "javascript:alert(1)"])
def test_bad_addresses(bad):
    with pytest.raises(safety.UnsafeUrl):
        safety.normalise(bad)


def test_other_websites_cannot_drive_the_app():
    httpd, app = server.serve(0)
    port = httpd.server_address[1]

    def call(method, path, body=None, **headers):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        c.request(method, path, body, {"Host": f"localhost:{port}", **headers})
        return c.getresponse().status
    body, kind = json.dumps({"url": "https://example.com"}), {"Content-Type": "application/json"}
    assert call("GET", "/") == 200
    assert call("GET", "/", Host="evil.com") == 403
    assert call("POST", "/api/run", body, Origin="https://evil.com", **kind) == 403
    assert call("POST", "/api/run", body, **{"Content-Type": "text/plain"}) == 403
    assert call("GET", "/web/..%2fcrashtest%2frun.py") == 404
    assert call("POST", "/api/delete", json.dumps({"id": "../crashtest"}), **kind) == 404
    assert app.current is None
    httpd.shutdown()


def test_app_reports_itself_and_quits():
    import urllib.request
    from crashtest.__main__ import already_open
    httpd, app = server.serve(0)
    port = httpd.server_address[1]
    assert already_open(port) and not already_open(9)
    req = urllib.request.Request(f"http://localhost:{port}/api/quit", b"{}", {"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=5).read()
    assert app.quit.wait(2)
    httpd.shutdown()


def test_app_keeps_connections_open():
    import http.client
    httpd, _ = server.serve(0)
    c = http.client.HTTPConnection("localhost", httpd.server_address[1], timeout=5)
    for _ in range(3):  # one connection for everything
        c.request("GET", "/")
        r = c.getresponse()
        assert r.version == 11 and not r.will_close and b"Crash it" in r.read()
    c.request("POST", "/api/run", b"nonsense", {"Content-Type": "application/json"})
    r = c.getresponse()
    assert r.status == 400 and r.read()
    c.request("GET", "/api/about")  # the refused body was read, so the connection still works
    assert c.getresponse().status == 200
    httpd.shutdown()


def test_a_wandering_advert_is_almost_never_blamed_on_a_browser(monkeypatch):
    """2000 made-up pages with an advert at a random place, and 50 with a real fault in Firefox."""
    import random
    from crashtest import run as runs
    from crashtest.devices import DEVICES
    dice = random.Random(7)

    def seen(device, real):
        left = 900 * (device.browser == "firefox") if real else dice.random() * 900
        return {"device": device.id, "label": device.label, "state": "ok", "finished": True, "width": device.width, "shot": None, "errors": [],
                "probe": {"chars": 500, "anchors": {"#ad": {"r": [left, 100, 200, 40], "v": True, "t": "button", "x": "Advert", "h": ""}}}}

    class Browsers:
        async def available(self):
            return DEVICES

    async def alarms(real, times):
        async def visit(b, device, url, **kw):
            return seen(device, real)
        monkeypatch.setattr(runs, "visit", visit)
        monkeypatch.setattr(rules, "page_findings", lambda *a: None)
        found = 0
        for _ in range(times):
            fs = rules.Findings()
            r = runs.Run.__new__(runs.Run)
            r.url = "https://a.com/"
            await r._differences(Browsers(), r.url, [seen(d, real) for d in DEVICES if d.width == 1366], fs)
            found += bool(fs.list())
        return found

    assert asyncio.run(alarms(True, 50)) == 50
    assert asyncio.run(alarms(False, 2000)) <= 10
