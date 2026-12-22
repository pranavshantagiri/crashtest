"""Complete runs on pages with known faults."""
import json
import os
import xml.etree.ElementTree as ET

import pytest
from playwright.sync_api import sync_playwright

from crashtest import export


def titles(r):
    return [f["title"] for f in r["findings"]]


def test_healthy_page_has_no_real_findings(base, scan):
    r, _ = scan(base + "/ok")
    assert [f for f in r["findings"] if f["severity"] != "minor" and f["rule"] != "no-description"] == []
    assert r["overall"] >= 95


def test_a_fault_in_one_browser_is_found(base, scan):
    r, _ = scan(base + "/firefox-bad")
    f = next(f for f in r["findings"] if f["rule"] == "looks-different")
    assert f["title"] == "Looks different in Firefox" and "Buy the thing" in f["detail"]


def test_random_content_is_not_a_browser_fault(base, scan):
    r, _ = scan(base + "/random")
    assert "looks-different" not in [f["rule"] for f in r["findings"]]


def test_hidden_overflow_is_not_sideways_scrolling(base, scan):
    r, _ = scan(base + "/wide-hidden")
    assert "too-wide" not in [f["rule"] for f in r["findings"]]


def test_bot_wall_is_not_graded(base, scan):
    r, _ = scan(base + "/wall")
    assert r["outcome"] == "blocked" and r["overall"] is None and r["findings"] == []


def test_dead_address_is_reported(scan):
    r, _ = scan("http://localhost:9/")
    assert r["outcome"] == "unreachable"


def test_hostile_page_cannot_run_code_in_the_report(base, scan):
    r, folder = scan(base + "/evil")
    assert "JavaScript error" in titles(r) and "Broken image" in titles(r)
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        page = b.new_page()
        problems = []
        page.on("pageerror", lambda e: problems.append(str(e)))
        page.goto((folder / "report.html").as_uri())
        page.wait_for_timeout(400)
        assert page.locator(".finding").count() == len(r["findings"])
        assert page.evaluate("window.pwned") is None and problems == []
        b.close()


def test_exports_are_valid(base, scan):
    r, _ = scan(base + "/evil")
    s = json.loads(export.sarif(r))
    assert len(s["runs"][0]["results"]) == len(r["findings"])
    x = ET.fromstring(export.junit(r, r["findings"][:1]).split("\n", 1)[1])
    assert x.get("failures") == "1"


def test_second_run_shows_what_changed(base, scan, monkeypatch):
    import conftest
    first, _ = scan(base + "/zoom-good")
    assert first["compare"] is None
    monkeypatch.setitem(conftest.PAGES, "/zoom-good", conftest.page(conftest.TEXT + "<script>brokenThing()</script>"))
    second, _ = scan(base + "/zoom-good", again=True)
    new = [f["title"] for f in second["findings"] if f.get("new")]
    assert new == ["JavaScript error"], second["compare"]
    assert second["compare"]["overall"] == first["overall"]


@pytest.mark.skipif(not os.environ.get("CI"), reason="Safari's engine is optional on a personal computer")
def test_iphone_visitor_really_runs(base, scan):
    """A missing engine is left out quietly, so make sure that isn't what happens in CI."""
    for path in ("/ok", "/evil"):
        r, _ = scan(base + path)
        phone = next(v for v in r["pages"][0]["visits"] if v["device"] == "webkit-iphone")
        assert phone["state"] == "ok" and phone["shot"], phone
    error = next(f for f in r["findings"] if f["rule"] == "js-error")
    assert any("Safari" in w for w in error["where"]), error["where"]


def test_full_report_has_every_part_and_no_leftovers(base, scan):
    r, folder = scan(base + "/evil", speed=True, stress=True)
    assert [bool(s["film"]["strip"]) and s["film"]["total"] > 0 for s in r["speed"]] == [True, True]
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        page = b.new_page(viewport={"width": 390, "height": 800})
        problems = []
        page.on("pageerror", lambda e: problems.append(str(e)))
        page.goto((folder / "report.html").as_uri())
        text = page.inner_text("main")
        assert [page.locator("#" + i).count() for i in ("overview", "fixes", "crash", "speed", "weight", "others", "find", "pages", "limits")] == [1] * 9
        assert not [w for w in ("undefined", "NaN", "[object", "\nfalse", "\nnull") if w in text]
        assert page.evaluate("document.documentElement.scrollWidth") <= 390 and problems == []
        b.close()
