"""Chooses which pages of a site to test: a varied handful, not the first links in the menu."""
import asyncio
import re
import urllib.request
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

from .links import UA

# Opening these could change something, or only shows a file.
SKIP = re.compile(r"(log|sign)[-_]?(out|off)|delete|remove|unsubscribe|add[-_]to|/cart|/checkout|/wp-admin|"
                  r"\.(pdf|zip|jpe?g|png|gif|svg|webp|mp[34]|docx?|xlsx?|pptx?|exe|dmg|xml|rss|json|ics|apk)$", re.I)


def shape(url: str) -> str:
    """Pages built from the same template usually share an address pattern."""
    parts = [p for p in urlsplit(url).path.split("/") if p]
    out = ["#" if re.search(r"\d{2,}", p) else "*" if i and i == len(parts) - 1 else p for i, p in enumerate(parts)]
    return "/".join(out)


def _robots(origin: str) -> RobotFileParser:
    rp = RobotFileParser()
    try:
        req = urllib.request.Request(origin + "/robots.txt", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=6) as r:
            rp.parse(r.read(200_000).decode("utf-8", "replace").splitlines())
    except (OSError, ValueError):
        rp.parse([])  # no readable robots.txt: nothing is disallowed
    return rp


async def choose(start: str, links: list[dict], count: int) -> list[str]:
    """Up to `count` further pages, one per template first, that robots.txt allows."""
    if count < 1:
        return []
    parts = urlsplit(start)
    robots = await asyncio.to_thread(_robots, f"{parts.scheme}://{parts.netloc}")
    norm = lambda u: re.sub(r"/(index|default)\.(html?|php|aspx?)$", "", u.split("#")[0]).rstrip("/")
    seen, groups = {norm(start)}, {}
    for link in links:
        u = link["url"]
        if not link["sameOrigin"] or norm(u) in seen or SKIP.search(urlsplit(u).path) or SKIP.search(urlsplit(u).query):
            continue
        if not robots.can_fetch("CrashTest", u):
            continue
        seen.add(norm(u))
        groups.setdefault(shape(u), []).append(u)
    picked = []
    while groups and len(picked) < count:
        for key in list(groups):
            picked.append(groups[key].pop(0))
            if not groups[key]:
                del groups[key]
            if len(picked) == count:
                break
    return picked
