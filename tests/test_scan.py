"""End to end: CrashTest must pass the clean demo and catch every planted bug."""
import pytest

from crashtest.scanner import Scan


# Two separate scans, so `pytest -k clean` and `pytest -k buggy` can run on their own.
@pytest.fixture(scope="module")
def clean(base_url):
    return Scan(base_url + "/demo/", windows=6, headless=True).run()


@pytest.fixture(scope="module")
def buggy(base_url):
    return Scan(base_url + "/demo/?bug=1", windows=6, headless=True).run()


def test_clean_demo_gets_an_a(clean):
    assert clean["grade"] in ("A", "A+"), clean["issues"]
    assert all(w["status"] == "ok" for w in clean["windows"]), clean["windows"]


def test_buggy_demo_fails(buggy):
    assert buggy["grade"] in ("D", "F")


@pytest.mark.parametrize("category, words", [
    ("stability", "JavaScript error"),
    ("content", "Broken image"),
    ("content", "Broken link"),
    ("mobile", "wider than the phone"),
    ("accessibility", "alternative text"),
    ("speed", "Slow to load"),
    ("consistency", "Looks different"),
])
def test_buggy_demo_reveals_each_planted_bug(buggy, category, words):
    titles = [i["title"] for i in buggy["issues"] if i["category"] == category]
    assert any(words in t for t in titles), titles
