"""Speed lab. Loads run one at a time, with nothing else open, on a simulated connection."""
import asyncio
import logging
import math
import time
from statistics import median
from urllib.parse import urlsplit

from playwright.async_api import Error, TimeoutError as PwTimeout

from . import film, js
from .devices import LAPTOP, PHONE

log = logging.getLogger("crashtest")
RUNS, MAX_RUNS = 3, 5
BUDGET = 40  # seconds per simulated visitor, after which no further load starts
# Connection and processor slowdowns that Lighthouse applies through DevTools.
CONDITIONS = [
    {"id": "phone", "label": "Mid-range phone, slow 4G", "device": PHONE, "latency": 562.5, "down": 1474.6, "up": 675, "cpu": 4},
    {"id": "laptop", "label": "Laptop, broadband", "device": LAPTOP, "latency": 150, "down": 9216, "up": 9216, "cpu": 1},
]
# Lighthouse 10+ scoring curves: (value that scores 90, value that scores 50, weight).
# Its Speed Index (weight 10) needs video analysis and is left out.
CURVES = {
    "phone": {"fcp": (1800, 3000, 10), "lcp": (2500, 4000, 25), "tbt": (200, 600, 30), "cls": (.1, .25, 25)},
    "laptop": {"fcp": (934, 1600, 10), "lcp": (1200, 2400, 25), "tbt": (150, 350, 30), "cls": (.1, .25, 25)},
}


def curve(value: float, p10: float, mid: float) -> float:
    """Lighthouse's log-normal score, 0 to 1."""
    if value <= 0:
        return 1.0
    x = math.log(value / mid) * 0.9061938024368232 / -math.log(p10 / mid)
    return max(0.0, min(1.0, (1 - math.erf(x)) / 2))


def score(result: dict) -> int:
    parts = [(curve(result[k], a, b) if result[k] is not None else 0, w) for k, (a, b, w) in CURVES[result["id"]].items()]
    return round(100 * sum(s * w for s, w in parts) / sum(w for _, w in parts))


def parts(result: dict) -> dict:
    """Each measurement with its own 0 to 100 score and the limits for good and poor."""
    return {k: {"score": round(100 * curve(result[k], a, b)) if result[k] is not None else 0, "good": a, "poor": b} for k, (a, b, _) in CURVES[result["id"]].items()}


async def throttle(cdp, cond):
    await cdp.send("Network.enable")
    await cdp.send("Network.emulateNetworkConditions", {
        "offline": False, "latency": cond["latency"],
        "downloadThroughput": cond["down"] * 1024 / 8, "uploadThroughput": cond["up"] * 1024 / 8})
    await cdp.send("Emulation.setCPUThrottlingRate", {"rate": cond["cpu"]})


async def measure(browsers, url: str, step=lambda t: None, album=None) -> list[dict]:
    out = []
    for cond in CONDITIONS:
        try:
            r = await _condition(browsers, url, cond, step)
            if r:
                out.append({**r, "score": score(r), "parts": parts(r), "film": None})
                if album:
                    step(f"{cond['label']}: filming one more load")
                    out[-1]["film"] = await film.shoot(browsers, url, cond, album, r)
        except (Error, RuntimeError) as err:  # speed is one part: never lose the whole run over it
            log.info("Speed lab skipped (%s): %s", cond["id"], str(err)[:150])
    return out


async def _condition(browsers, url, cond, step):
    runs, problems, began = [], 0, time.monotonic()
    while len(runs) < RUNS or len(runs) < MAX_RUNS and _disagree(runs):
        if runs and time.monotonic() - began > BUDGET:
            break
        step(f"{cond['label']}: load {len(runs) + 1}")
        try:
            runs.append(await asyncio.wait_for(_load(browsers, url, cond), 60))
        except (Error, asyncio.TimeoutError) as err:  # a crashed tab costs one load, not all of them
            problems += 1
            log.info("Speed load failed (%s): %s", cond["id"], str(err)[:100])
            if problems == 2:
                break
            continue
        if not runs[-1]["finished"]:
            break  # repeats of a page this slow only cost minutes
    if not runs:
        return None
    mid = lambda k: round(median(v), 3) if (v := [r[k] for r in runs if r.get(k) is not None]) else None
    last = min(runs, key=lambda r: abs((r["lcp"] or 0) - (mid("lcp") or 0)))
    return {"id": cond["id"], "label": cond["label"], "runs": len(runs), "finished": all(r["finished"] for r in runs),
            **{k: mid(k) for k in ("fcp", "lcp", "cls", "tbt", "load", "ttfb", "bytes", "requests")},
            "element": last["element"], "shifted": last["shifted"], "lcpRuns": [r["lcp"] for r in runs],
            "steady": len(runs) > 1 and not _disagree(runs)}


async def _load(browsers, url, cond) -> dict:
    async with browsers.session(cond["device"]) as context:  # a new session has an empty cache
        page = await context.new_page()
        cdp = await context.new_cdp_session(page)
        await throttle(cdp, cond)
        finished = True
        try:
            await page.goto(url, wait_until="load", timeout=30000)
        except PwTimeout:
            finished = False
        await page.wait_for_timeout(1500)
        return {**await page.evaluate(js("vitals.js")), "finished": finished}


def _disagree(runs) -> bool:
    v = [r["lcp"] for r in runs if r["lcp"]]
    return len(v) > 1 and max(v) > 1.3 * min(v) and max(v) - min(v) > 200
