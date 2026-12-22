"""Drives the real browsers. One Playwright connection controls every engine."""
import asyncio
import io
import logging
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from PIL import Image
from playwright.async_api import Error, TimeoutError as PwTimeout, async_playwright

from . import js, setup  # noqa: F401  (setup points the packaged app at its browsers)
from .devices import DEVICES, ENGINES, Device

log = logging.getLogger("crashtest")
SHOT_HEIGHT = 6000  # px of a page kept as evidence
IGNORED_ERRORS = ("ResizeObserver loop", "Script error.")
SCROLL = """async (h) => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const end = Math.min(document.documentElement.scrollHeight, 12 * h), stop = performance.now() + 3500;
  for (let y = 0; y < end && performance.now() < stop; y += Math.round(h * .8)) { scrollTo({ top: y, behavior: 'instant' }); await wait(120); }
  scrollTo({ top: 0, behavior: 'instant' }); await wait(350);
}"""


# Public copies of common libraries: an error in one of these is the site's own problem.
LIBRARIES = {"jsdelivr.net", "unpkg.com", "bootstrapcdn.com", "jquery.com", "cdnjs.cloudflare.com", "cloudflare.com",
             "googleapis.com", "aspnetcdn.com", "esm.sh"}


def site(url: str) -> str:
    """Rough registrable domain, to tell a site's own servers from other companies'."""
    host = (urlsplit(url).hostname or "").lower()
    parts = host.split(".")
    if len(parts) <= 2 or parts[-1].isdigit():
        return host
    n = 3 if len(parts[-1]) == 2 and parts[-2] in ("co", "com", "ac", "org", "net", "gov", "edu", "nic", "res") else 2
    return ".".join(parts[-n:])


class Browsers:
    """Starts each browser once, on first use, and hands out clean private sessions."""

    def __init__(self, at_once: int = 4):
        self._open, self._locks = {}, {b: asyncio.Lock() for b in ENGINES}
        self.missing: dict[str, str] = {}
        self.stand_in = ""  # who plays Chrome when it is not installed
        self.slots = asyncio.Semaphore(at_once)

    async def __aenter__(self):
        self._manager = async_playwright()
        self.pw = await self._manager.__aenter__()
        return self

    async def __aexit__(self, *exc):
        for b in self._open.values():
            try:
                await asyncio.wait_for(b.close(), 10)
            except Exception:
                pass
        await self._manager.__aexit__(*exc)

    async def get(self, name: str):
        async with self._locks[name]:
            if name in self.missing:
                return None
            browser = self._open.get(name)
            if browser is None or not browser.is_connected():
                kind, channel, _ = ENGINES[name]
                options = [{"channel": channel}] if channel else [{}]
                if name == "chrome":
                    options += [{}, {"channel": "msedge"}]  # Playwright's own Chromium, or Edge: the same engine
                elif name == "firefox":
                    options.append({})
                problem = ""
                for opt in options:
                    try:
                        browser = self._open[name] = await getattr(self.pw, kind).launch(timeout=45000, **opt)
                        if name == "chrome" and opt != options[0]:
                            self.stand_in = "Edge" if opt else "Chromium"
                        return browser
                    except Error as err:
                        problem = problem or str(err).splitlines()[0]
                self.missing[name] = problem
                log.info("%s is not available: %s", name, problem)
                return None
            return browser

    async def available(self) -> list[Device]:
        await asyncio.gather(*(self.get(b) for b in ENGINES))
        return [d for d in DEVICES if d.browser not in self.missing]

    @asynccontextmanager
    async def session(self, d: Device, **extra):
        browser = await self.get(d.browser)
        if browser is None:
            raise RuntimeError(f"{d.browser} is not available")
        opts = {"viewport": {"width": d.width, "height": d.height}, "accept_downloads": False, **extra}
        if d.dpr != 1:
            opts["device_scale_factor"] = d.dpr
        if d.touch:
            opts["has_touch"] = True
            if d.browser != "firefox":
                opts["is_mobile"] = True
        if d.preset and d.preset in self.pw.devices:
            opts["user_agent"] = self.pw.devices[d.preset]["user_agent"]
        context = await browser.new_context(**opts)
        context.set_default_timeout(20000)
        try:
            yield context
        finally:
            try:
                await asyncio.wait_for(context.close(), 10)
            except Exception:
                pass


class Watch:
    """Collects everything that goes wrong while a page is open."""

    def __init__(self, page, browser: str):
        self.browser = browser
        self.errors, self.console, self.failed = [], [], []
        self.requests = []
        self.main = None
        page.on("pageerror", self._error)
        page.on("console", lambda m: self.console.append(m.text[:300]) if m.type == "error" and len(self.console) < 50 else None)
        page.on("response", self._response)
        page.on("request", lambda r: self.requests.append((r.url, r.resource_type)) if len(self.requests) < 2000 else None)
        page.on("dialog", lambda d: asyncio.ensure_future(self._dismiss(d)))

    @staticmethod
    async def _dismiss(dialog):
        try:
            await dialog.dismiss()
        except Error:
            pass

    def _error(self, err):
        text = str(getattr(err, "message", None) or err).splitlines()[0][:300] if str(err) else ""
        if self.browser == "firefox" and not (str(getattr(err, "name", "")).endswith(("Error", "Exception"))
                                              or "\n    at " in (getattr(err, "stack", "") or "")):
            return  # Firefox also reports its own cookie and security warnings here
        if text and not any(i in text for i in IGNORED_ERRORS) and len(self.errors) < 50:
            self.errors.append({"text": text, "stack": (getattr(err, "stack", "") or "")[:1200]})

    def _response(self, r):
        if r.status >= 400 and len(self.failed) < 100:
            self.failed.append({"url": r.url, "status": r.status, "type": r.request.resource_type})


async def load(page, url: str, limit: float = 30) -> dict:
    """Open a page as patiently as a visitor would. Nothing is aborted when it is slow."""
    out = {"status": None, "headers": {}, "finished": True}
    response = await page.goto(url, wait_until="domcontentloaded", timeout=limit * 1000)
    if response:
        out["status"] = response.status
        try:
            out["headers"] = await response.all_headers()
        except Error:
            out["headers"] = response.headers
    try:
        await page.wait_for_load_state("load", timeout=12000)
    except PwTimeout:
        out["finished"] = False
    await page.wait_for_timeout(700)
    return out


async def shot(page) -> Image.Image | None:
    """Full-page picture (up to SHOT_HEIGHT), one image pixel per CSS pixel."""
    for full in (True, False):
        try:
            png = await page.screenshot(full_page=full, scale="css", timeout=12000, animations="allow")
            img = Image.open(io.BytesIO(png)).convert("RGB")
            return img.crop((0, 0, img.width, min(img.height, SHOT_HEIGHT)))
        except (Error, OSError, Image.DecompressionBombError):
            continue
    return None


VISIT_LIMIT = 100  # seconds, whatever the page does


async def visit(browsers: Browsers, d: Device, url: str, **kw) -> dict:
    async with browsers.slots:  # waiting for a free slot doesn't count
        try:
            return await asyncio.wait_for(_visit(browsers, d, url, **kw), VISIT_LIMIT)
        except asyncio.TimeoutError:
            return {"device": d.id, "label": d.label, "url": url, "width": d.width, "state": "failed", "probe": None, "shot": None,
                    "axe": None, "status": None, "headers": {}, "finished": False, "errors": [], "console": [], "failed": [], "requests": [],
                    "reason": f"The page kept the browser busy for more than {VISIT_LIMIT} s"}


async def _visit(browsers: Browsers, d: Device, url: str, *, axe=False, scroll=True, picture=True,
                before=None, after=None, on_picture=None, **extra) -> dict:
    """One visitor, one page. `before(context)` can sabotage the session; `after(page, out)` can test more."""
    out = {"device": d.id, "label": d.label, "url": url, "width": d.width, "state": "ok", "probe": None, "shot": None, "axe": None,
           "status": None, "headers": {}, "finished": False}
    try:
        async with browsers.session(d, **extra) as context:
            if before:
                await before(context)
            page = await context.new_page()
            w = Watch(page, d.browser)
            try:
                out.update(await load(page, url))
                if on_picture:
                    try:
                        on_picture(await page.screenshot(type="jpeg", quality=55, scale="css", timeout=8000))
                    except Error:
                        pass
                if scroll:
                    await page.evaluate(SCROLL, d.height)
                out["probe"] = await page.evaluate(js("probe.js"), {"width": d.width, "anchors": True})
                p = out["probe"]
                challenged = "challenge" in (out["headers"].get("cf-mitigated") or "")
                if p and (p["wall"] or challenged or out["status"] in (401, 403, 429)):
                    out["state"] = "blocked"
                if picture:
                    out["shot"] = await shot(page)
                if axe and out["state"] == "ok":
                    try:
                        await page.evaluate(js("vendor/axe.min.js") + "\n;0")
                        out["axe"] = await asyncio.wait_for(page.evaluate(js("axe.js"), axe if isinstance(axe, list) else None), 40)
                        out["axe_passed"] = await page.evaluate("window.__ctPassed || 0")
                    except (Error, asyncio.TimeoutError) as err:
                        log.info("Accessibility check skipped on %s: %s", url, str(err)[:120])
                if after and out["state"] == "ok":
                    await after(page, out)
            finally:
                out.update(errors=w.errors, console=w.console, failed=w.failed, requests=w.requests)
    except (Error, RuntimeError, asyncio.TimeoutError, OSError) as err:
        out["state"] = "failed"
        out["reason"] = (str(err).splitlines() or [type(err).__name__])[0][:240]
        for k in ("errors", "console", "failed", "requests"):
            out.setdefault(k, [])
    return out
