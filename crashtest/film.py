"""One extra page load, filmed and logged: what a visitor sees second by second, and everything the page downloads."""
import asyncio
import base64
import io
import logging
import time
from urllib.parse import urlsplit

from PIL import Image, ImageChops, ImageStat
from playwright.async_api import Error, TimeoutError as PwTimeout

from .engine import site

log = logging.getLogger("crashtest")
FRAMES = 8
STEPS = (.1, .25, .5, 1, 1.5, 2, 2.5, 3, 4, 5)  # seconds between two pictures
KINDS = {"Script": "script", "Stylesheet": "style", "Image": "image", "Media": "media", "Font": "font", "XHR": "data", "Fetch": "data", "Document": "page"}
# What well-known companies are contacted for. Anything else is only named.
KNOWN = {
    "google-analytics.com": "Visitor statistics", "googletagmanager.com": "Tag manager", "doubleclick.net": "Advertising", "googlesyndication.com": "Advertising",
    "googleadservices.com": "Advertising", "adtrafficquality.google": "Advertising", "facebook.net": "Advertising and tracking", "facebook.com": "Advertising and tracking", "hotjar.com": "Session recording",
    "clarity.ms": "Session recording", "fullstory.com": "Session recording", "segment.com": "Visitor statistics", "segment.io": "Visitor statistics", "mixpanel.com": "Visitor statistics",
    "amplitude.com": "Visitor statistics", "posthog.com": "Visitor statistics", "plausible.io": "Visitor statistics", "cloudflareinsights.com": "Visitor statistics", "nr-data.net": "Performance monitoring",
    "newrelic.com": "Performance monitoring", "sentry.io": "Error reports", "sentry-cdn.com": "Error reports", "googleapis.com": "Google fonts and libraries", "gstatic.com": "Google fonts and libraries",
    "typekit.net": "Fonts", "jsdelivr.net": "Code library", "unpkg.com": "Code library", "cloudflare.com": "Code library or protection", "jquery.com": "Code library", "youtube.com": "Video",
    "ytimg.com": "Video", "vimeo.com": "Video", "stripe.com": "Payments", "razorpay.com": "Payments", "paypal.com": "Payments", "intercom.io": "Chat", "tawk.to": "Chat", "zendesk.com": "Support",
    "tiktok.com": "Advertising and tracking", "linkedin.com": "Advertising and tracking", "licdn.com": "Advertising and tracking", "criteo.com": "Advertising", "amazon-adsystem.com": "Advertising", "taboola.com": "Advertising",
    "mediavine.com": "Advertising", "scriptwrapper.com": "Advertising", "grow.me": "Advertising", "cookielaw.org": "Cookie banner", "onetrust.com": "Cookie banner", "cookiebot.com": "Cookie banner",
}


def moments(end: float) -> list[float]:
    """Evenly spaced round times, in seconds, that cover the load."""
    step = next((s for s in STEPS if s * FRAMES >= end), STEPS[-1])
    return [round(step * (i + 1), 2) for i in range(FRAMES) if step * i < end]


def pick(frames: list[tuple[float, bytes]], times: list[float]) -> list[bytes | None]:
    """The picture that was on screen at each moment; None while the screen was still empty."""
    return [next((jpg for t, jpg in reversed(frames) if t <= at), None) for at in times]


def summary(requests: list[dict], url: str) -> dict:
    """Who and what the downloads were for."""
    home, kinds, others = site(url), {}, {}
    for r in requests:
        k = kinds.setdefault(r["kind"], {"kind": r["kind"], "count": 0, "bytes": 0})
        k["count"] += 1
        k["bytes"] += r["bytes"]
        where = site(r["url"])
        if where and where != home:
            o = others.setdefault(where, {"site": where, "what": KNOWN.get(where, ""), "count": 0, "bytes": 0})
            o["count"] += 1
            o["bytes"] += r["bytes"]
    by = lambda rows: sorted(rows, key=lambda x: (-x["bytes"], -x.get("count", 0)))
    return {"kinds": by(kinds.values()), "others": by(others.values())[:40], "biggest": by(requests)[:8], "timeline": sorted(requests, key=lambda r: r["start"])[:60], "total": len(requests)}


async def shoot(browsers, url: str, cond: dict, album, seen: dict) -> dict | None:
    """`seen` holds the measured times, so the film covers them."""
    try:
        return await asyncio.wait_for(_shoot(browsers, url, cond, album, seen), 60)
    except Exception as err:  # an extra: it must never cost the run
        log.info("Filming skipped (%s): %s", cond["id"], str(err)[:120])
        return None


async def _shoot(browsers, url, cond, album, seen) -> dict:
    frames, requests, zero = [], {}, {}
    async with browsers.session(cond["device"]) as context:
        page = await context.new_page()
        cdp = await context.new_cdp_session(page)

        def frame(e):
            frames.append((e["metadata"].get("timestamp") or time.time(), base64.b64decode(e["data"])))
            asyncio.ensure_future(ack(e["sessionId"]))

        async def ack(number):
            try:
                await cdp.send("Page.screencastFrameAck", {"sessionId": number})
            except Error:
                pass

        def sent(e):
            zero.setdefault("wall", e["wallTime"])
            zero.setdefault("clock", e["timestamp"])
            address = e["request"]["url"]
            if address.startswith("http"):
                requests[e["requestId"]] = {"url": address[:300], "kind": KINDS.get(e.get("type"), "other"), "start": round(1000 * (e["timestamp"] - zero["clock"])), "end": None, "bytes": 0, "status": None}

        def got(e):
            if e["requestId"] in requests:
                requests[e["requestId"]]["status"] = e["response"]["status"]

        def done(e):
            r = requests.get(e["requestId"])
            if r:
                r["end"], r["bytes"] = round(1000 * (e["timestamp"] - zero["clock"])), max(0, round(e.get("encodedDataLength", 0)))
        for name, fn in (("Page.screencastFrame", frame), ("Network.requestWillBeSent", sent), ("Network.responseReceived", got), ("Network.loadingFinished", done), ("Network.loadingFailed", done)):
            cdp.on(name, fn)
        from .speed import throttle
        await throttle(cdp, cond)
        await cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 60, "maxWidth": 420, "maxHeight": 860, "everyNthFrame": 1})
        try:
            await page.goto(url, wait_until="load", timeout=30000)
        except PwTimeout:
            pass
        await page.wait_for_timeout(3000)  # single-page sites often show the real content only after loading
        await cdp.send("Page.stopScreencast")
        cookies = await context.cookies()
    start = zero.get("wall", 0)
    frames = sorted((t - start, jpg) for t, jpg in frames if t >= start)
    painted = [(t, jpg) for t, jpg in frames if not _blank(jpg)]
    settled = _settled(frames)
    end = min(20, max((seen.get("lcp") or 0) / 1000, settled))
    times = moments(max(end, .5))
    strip, names = [], {}
    for at, jpg in zip(times, pick(painted, times)):
        if jpg and jpg not in names:
            names[jpg] = album.save(Image.open(io.BytesIO(jpg)).convert("RGB"), f"film-{cond['id']}-{len(names)}", 300, 70)
        strip.append({"at": at, "shot": names.get(jpg)})
    home = site(url)
    return {"strip": strip, "settled": round(settled * 1000), **summary(list(requests.values()), url),
            "cookies": [{"name": c["name"][:40], "site": c["domain"].lstrip("."), "own": site("http://" + c["domain"].lstrip(".")) == home, "days": round((c["expires"] - time.time()) / 86400) if c.get("expires", -1) > 0 else 0} for c in cookies][:40]}


def _settled(frames) -> float:
    """When the picture last changed noticeably, ignoring small animations."""
    small = [(t, Image.open(io.BytesIO(jpg)).convert("L").resize((24, 24))) for t, jpg in frames]
    changes = [t for (_, a), (t, b) in zip(small, small[1:]) if ImageStat.Stat(ImageChops.difference(a, b)).mean[0] > 4]
    return changes[-1] if changes else 0


def _blank(jpg: bytes) -> bool:
    small = Image.open(io.BytesIO(jpg)).convert("L").resize((40, 40))
    low, high = small.getextrema()
    return high - low < 6
