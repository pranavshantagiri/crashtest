"""The built-in shop: the healthy version must pass and every planted bug must be found."""
import pytest

from crashtest import server


@pytest.fixture(scope="module")
def shop():
    httpd, _ = server.serve(0)
    yield f"http://localhost:{httpd.server_address[1]}/demo/"
    httpd.shutdown()


def test_healthy_shop(shop, scan):
    r, _ = scan(shop, stress=True)
    assert r["overall"] >= 97, r["findings"]
    assert [t["name"] for t in r["stress"] if t["state"] == "failed"] == []


def test_broken_shop(shop, scan):
    r, _ = scan(shop + "?bug=1", stress=True)
    planted = {"js-error", "broken-image", "broken-link", "too-wide", "axe-image-alt", "axe-color-contrast",
               "looks-different", "stress-third_parties", "stress-keyboard"}
    assert planted <= {f["rule"] for f in r["findings"]}
    assert r["grade"] in ("D", "F")
