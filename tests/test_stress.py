"""Each crash test must fail on the broken page and pass on its healthy twin."""
import asyncio

import pytest

from crashtest.devices import LAPTOP
from crashtest.engine import Browsers, visit
from crashtest.stress import Stress

CASES = [
    ("third_parties", "/outside-bad", "failed"), ("third_parties", "/outside-good", "passed"), ("third_parties", "/ok", "skipped"),
    ("api_down", "/api-bad", "failed"), ("api_down", "/api-good", "passed"),
    ("no_script", "/script-bad", "failed"), ("no_script", "/ok", "passed"),
    ("zoomed", "/zoom-bad", "failed"), ("zoomed", "/zoom-good", "passed"),
    ("longer_text", "/long-bad", "failed"), ("longer_text", "/ok", "passed"),
    ("dark_mode", "/dark-bad", "failed"), ("dark_mode", "/dark-good", "passed"), ("dark_mode", "/ok", "skipped"),
    ("keyboard", "/keys-bad", "failed"), ("keyboard", "/trap", "failed"), ("keyboard", "/ok", "passed"),
]


@pytest.fixture(scope="module")
def results(base):
    async def everything():
        async with Browsers() as b:
            async def one(test, path):
                v = await visit(b, LAPTOP, base + path, axe=True)
                return await getattr(Stress(b, base + path, v, None), test)()
            return await asyncio.gather(*(one(t, p) for t, p, _ in CASES))
    return dict(zip([c[:2] for c in CASES], asyncio.run(everything())))


@pytest.mark.parametrize("test, path, expected", CASES)
def test_crash_test(results, test, path, expected):
    r = results[(test, path)]
    assert r["state"] == expected, r["text"]


def test_names_the_service_to_blame(results):
    assert "127.0.0.1" in results[("third_parties", "/outside-bad")]["text"]
