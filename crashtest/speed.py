"""Speed lab: how fast the page feels on a laptop and on a phone.

Runs after the browser windows have closed, one load at a time, because browsers that
share a computer slow each other down. Every load starts with an empty cache on a
simulated connection, and the median of the runs is reported.
"""
import logging
import time
from statistics import median
from urllib.parse import urlsplit

from selenium.common.exceptions import TimeoutException, WebDriverException

from . import JS_DIR, browser
from .profiles import SPEED_DESKTOP, SPEED_PHONE, browser_installed

log = logging.getLogger("crashtest")

RUNS = 3
EXTRA_RUNS = 2  # when the first runs disagree, because something else kept the computer busy
LOAD_LIMIT = 20  # seconds to wait for one load

# The slowdowns Lighthouse uses for its mobile and desktop tests when throttling through DevTools.
CONDITIONS = [
    {"id": "desktop", "label": "Laptop on broadband", "profile": SPEED_DESKTOP,
     "latency": 150, "down": 9216, "up": 9216, "cpu": 1},
    {"id": "phone", "label": "Mid-range phone on slow 4G", "profile": SPEED_PHONE,
     "latency": 562.5, "down": 1474.6, "up": 675, "cpu": 4},
]


def measure(url: str, emit=lambda text: None) -> list[dict]:
    """One result per condition; an empty list if no Chromium browser is available."""
    name = next((b for b in ("chrome", "edge") if browser_installed(b)), None)
    if name is None:
        return []
    results = []
    for cond in CONDITIONS:
        try:
            results.append(_condition(url, cond, name, emit))
        except Exception as err:  # speed is one category: never sink the scan over it
            log.info("Speed lab skipped (%s): %s", cond["id"], str(err).splitlines()[0] if str(err) else type(err).__name__)
    return [r for r in results if r]


def _condition(url: str, cond: dict, name: str, emit) -> dict | None:
    from dataclasses import replace
    p = replace(cond["profile"], browser=name)
    driver = browser.start(p, None, headless=True)
    runs = []
    try:
        driver.get("data:text/html,<p>warming up")
        time.sleep(2)  # let the browser finish its own start-up work first
        while len(runs) < RUNS or len(runs) < RUNS + EXTRA_RUNS and _disagree(runs):
            emit(f"{cond['label']}: load {len(runs) + 1}")
            run = _load(driver, p, url, cond)
            if run is None:
                return None
            runs.append(run)
            if not run["finished"]:
                break  # a page this slow would only waste minutes on repeats
    finally:
        browser.quit_quietly(driver)

    def mid(key):
        values = [r[key] for r in runs if r[key] is not None]
        return round(median(values), 3) if values else None
    return {"id": cond["id"], "label": cond["label"], "runs": len(runs),
            "finished": all(r["finished"] for r in runs),
            "lcp": mid("lcp"), "fcp": mid("fcp"), "cls": mid("cls"), "blocked": mid("blocked"), "load": mid("load"),
            "lcpRuns": [r["lcp"] for r in runs]}


def _disagree(runs: list[dict]) -> bool:
    shown = [r["lcp"] for r in runs if r["lcp"]]
    return len(shown) > 1 and max(shown) > 1.3 * min(shown)


def _load(driver, p, url: str, cond: dict) -> dict | None:
    def cdp(cmd, **params):
        browser.cdp(driver, p, cmd, params)

    driver.get("about:blank")
    parts = urlsplit(url)
    cdp("Network.enable")
    cdp("Network.clearBrowserCache")
    cdp("Network.clearBrowserCookies")
    cdp("Storage.clearDataForOrigin", origin=f"{parts.scheme}://{parts.netloc}", storageTypes="all")
    cdp("Network.emulateNetworkConditions", offline=False, latency=cond["latency"],
        downloadThroughput=cond["down"] * 1024 / 8, uploadThroughput=cond["up"] * 1024 / 8)
    cdp("Emulation.setCPUThrottlingRate", rate=cond["cpu"])

    driver.set_page_load_timeout(LOAD_LIMIT)
    end = time.time() + LOAD_LIMIT
    finished = False
    try:
        driver.get(url)
        while time.time() < end and not finished:
            finished = driver.execute_script("return document.readyState") == "complete"
            time.sleep(0.1)
    except TimeoutException:
        pass
    if driver.execute_script((JS_DIR / "meta.js").read_text(encoding="utf-8")).get("blocked"):
        return None
    time.sleep(1)  # late banners still count
    try:
        run = driver.execute_async_script((JS_DIR / "vitals.js").read_text(encoding="utf-8"))
    except WebDriverException:
        return None
    return {**run, "finished": finished}
