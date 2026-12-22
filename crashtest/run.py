"""One complete crash test, from the first visit to the saved report."""
import asyncio
import json
import logging
import time
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from . import RUNS_DIR, crawl, export, links, report, rules, speed, stress
from .devices import CORE, LAPTOP
from .engine import Browsers, site, visit
from .evidence import Album

log = logging.getLogger("crashtest")


@dataclass
class Options:
    pages: int = 3
    stress: bool = True
    speed: bool = True
    devices: tuple = ()  # device ids; empty means all available


class Run:
    def __init__(self, url: str, options: Options | None = None, folder: Path | None = None, on_step=None):
        self.url, self.options, self.on_step = url, options or Options(), on_step
        self.id = datetime.now().strftime("%Y%m%d-%H%M%S-") + (urlsplit(url).hostname or "site").replace(".", "-")[:40]
        self.folder = folder or RUNS_DIR / self.id
        self.started = time.time()
        self.state, self.phase, self.error = "running", "Starting browsers", ""
        self.log: list[str] = []
        self.screens: dict[str, dict] = {}  # live pictures for the app
        self.frames: dict[str, bytes] = {}
        self.result = None

    def step(self, text: str):
        self.log.append(text)
        if self.on_step:
            self.on_step(text)

    def live(self) -> dict:
        return {"id": self.id, "url": self.url, "state": self.state, "phase": self.phase, "error": self.error,
                "elapsed": round(time.time() - self.started, 1), "log": self.log[-8:], "screens": list(self.screens.values())}

    async def execute(self) -> dict:
        try:
            async with Browsers() as b:
                await self._execute(b)
            self.state = "done"
        except Exception as err:
            self.state, self.error = "error", (str(err).splitlines() or [type(err).__name__])[0][:300]
            log.debug("Run failed", exc_info=True)
            raise
        finally:
            self.frames = dict(self.frames) if self.state == "running" else {}
        return self.result

    async def _visit(self, b, d, url, **kw):
        key = d.id
        n = self.screens.get(key, {}).get("n", 0)
        self.screens[key] = {"id": key, "label": d.label, "w": d.width, "h": d.height, "state": "loading", "n": n, "page": rules.path(url)}

        def frame(jpg):
            self.frames[key] = jpg
            self.screens[key].update(n=self.screens[key]["n"] + 1, state="testing")
        v = await visit(b, d, url, on_picture=frame, **kw)
        self.screens[key]["state"] = v["state"]
        self.step(f"{d.label} {rules.path(url)[:40]}: " + {"ok": "done", "blocked": "blocked by the site", "failed": "could not open"}[v["state"]])
        return v

    async def _page(self, b, devices, url, fs, album, first):
        chosen = devices if first else [d for d in devices if d.id in CORE] or devices[:1]
        visits = await asyncio.gather(*(self._visit(b, d, url, axe=d.browser == "chrome" and d.id != "chrome-tablet") for d in chosen))
        for i, v in enumerate(visits):  # a browser that failed once gets a second chance
            if v["state"] == "failed":
                visits[i] = await self._visit(b, chosen[i], url, axe=chosen[i].id in ("chrome-laptop", "chrome-phone"))
        return visits

    async def _differences(self, b, url, visits, page):
        """Adds what one browser shows differently from Chrome, and returns the Chrome visit."""
        base = next((v for v in visits if v["device"] == LAPTOP.id and v["state"] == "ok" and v["probe"]), None)
        if base:
            suspects = [(v, rules.differences(base, v)) for v in visits
                        if v is not base and v["state"] == "ok" and v["probe"] and v["width"] == base["width"]
                        and v["finished"] and base["finished"] and v["probe"]["chars"] > .1 * base["probe"]["chars"]]
            suspects = [(v, d) for v, d in suspects if d]
            # Edge shares Chrome's engine: what Edge and Firefox both disagree on is timing, not a browser fault
            if len(suspects) > 1:
                shared = set.intersection(*({x["selector"] for x in d} for _, d in suspects))
                suspects = [(v, [x for x in d if x["selector"] not in shared]) for v, d in suspects]
                suspects = [(v, d) for v, d in suspects if d]
            # Is the page simply different on every visit? Two rounds ask Chrome, and that browser, again.
            # The difference must stay, Chrome must agree with itself, and so must that browser.
            same = {d.id: d for d in await b.available()} if suspects else {}
            for _ in range(2):
                if not suspects:
                    break
                control, *again = await asyncio.gather(visit(b, LAPTOP, url, picture=False),
                                                       *(visit(b, same[v["device"]], url, picture=False) for v, _ in suspects))
                names = lambda one, two: {d["selector"] for d in rules.differences(one, two)}
                noise = names(base, control) if control["probe"] else None
                suspects = [(v, [d for d in diffs if d["selector"] in names(base, second) - noise - names(v, second)])
                            for (v, diffs), second in zip(suspects, again) if noise is not None and second["probe"]]
                suspects = [(v, diffs) for v, diffs in suspects if diffs]
            for v, diffs in suspects:
                rules.difference_finding(page, url, v, diffs)
        return base

    async def _judge(self, b, url, visits, fs, album, number):
        page = rules.Findings()
        rules.page_findings(page, url, visits, site(self.url))
        base = await self._differences(b, url, visits, page)
        # pictures: overview per device, and proof per finding
        shots = {v["device"]: v["shot"] for v in visits}
        seen = []
        for v in visits:
            img = v["shot"]
            seen.append({"device": v["device"], "label": v["label"], "state": v["state"], "status": v.get("status"), "reason": v.get("reason", ""),
                         "errors": len(v["errors"]), "shot": img and album.save(img.crop((0, 0, img.width, min(img.height, int(img.width * (2 if v["width"] < 500 else .75))))),
                                                                                f"p{number}-{v['device']}", 720)})
        self._merge(fs, page, shots, album)
        p = base["probe"] if base else None
        about = {k: p[k] for k in ("description", "share", "headings", "words", "images", "elements", "height", "lang")} | {
            "links": len(p["links"]), "indexed": "noindex" not in p["robots"].lower()} if p else None
        return {"url": url, "path": rules.path(url), "title": p["title"] if p else "", "visits": seen, "about": about}

    @staticmethod
    def _merge(fs, part, shots, album):
        for key, f in part._all.items():
            for i in f["items"]:
                i["shot"] = album.crop(shots.get(i["shot"]), i.pop("rect", None)) if i.get("shot") else i.pop("rect", None) and None
            old = fs._all.get(key)
            if old is None:
                fs._all[key] = f
                continue
            old["pages"] += [p for p in f["pages"] if p not in old["pages"]]
            old["where"] += [w for w in f["where"] if w not in old["where"]]
            old["items"] = (old["items"] + f["items"])[:6]
            old["count"] += f["count"]
            old["sure"] = old["sure"] or f["sure"]

    async def _execute(self, b: Browsers):
        o = self.options
        devices = [d for d in await b.available() if not o.devices or d.id in o.devices]
        if not devices:
            raise RuntimeError("No browser was found. Install Google Chrome from google.com/chrome, then try again.")
        fs, album = rules.Findings(), Album(self.folder / "img")
        self.phase = "Visiting the first page"
        first = await self._page(b, devices, self.url, fs, album, True)
        good = [v for v in first if v["state"] == "ok" and v["probe"]]
        if not good:
            return self._stop(first, album)
        base = next((v for v in good if v["device"] == LAPTOP.id), good[0])

        self.phase = "Exploring the site"
        more = await crawl.choose(base["probe"]["url"], base["probe"]["links"], o.pages - 1)
        visited = [(self.url, first)]
        for i in range(0, len(more), 2):  # two pages at a time keeps the computer responsive
            batch = more[i:i + 2]
            visited += zip(batch, await asyncio.gather(*(self._page(b, devices, u, fs, album, False) for u in batch)))

        self.phase = "Checking links and confirming what was found"
        pages = [await self._judge(b, u, v, fs, album, n) for n, (u, v) in enumerate(visited)]
        found, origin = {}, {}
        for u, vs in visited:
            v = next((v for v in vs if v["state"] == "ok" and v["probe"]), None)
            for l in v["probe"]["links"] if v else []:
                if l["url"] not in found:
                    found[l["url"]] = l
                    origin[l["url"]] = {**{k: l[k] for k in ("selector", "html", "rect")}, "shot": v["device"], "page": u}
        checked = await asyncio.to_thread(links.check, list(found.values()), self.url)
        by_page = {}
        for item in checked["broken"]:
            by_page.setdefault(origin[item["url"]]["page"], []).append(item)
        for u, vs in visited:
            if u in by_page:
                part = rules.Findings()
                rules.link_findings(part, {"broken": by_page[u]}, origin)
                self._merge(fs, part, {v["device"]: v["shot"] for v in vs}, album)
        rules.trust_findings(fs, base["probe"]["url"], base)

        stressed = []
        if o.stress and base["device"] == LAPTOP.id:
            self.phase = "Crash tests: breaking things on purpose"
            stressed = await stress.run(b, self.url, base, next((v for v in good if v["device"] == "chrome-phone"), None), self.step)
            part = rules.Findings()
            rules.stress_findings(part, self.url, stressed)
            self._merge(fs, part, {"stress-" + r["id"]: r.get("shot") for r in stressed}, album)
            for r in stressed:
                img = r.pop("shot", None)
                r.pop("items", None)
                r["shot"] = img and album.save(img.crop((0, 0, img.width, min(img.height, int(img.width * .75)))), "stress-" + r["id"], 640)

        lab = []
        if o.speed and base["device"].startswith("chrome"):
            self.phase = "Speed lab"
            for name in ("firefox", "edge", "webkit"):  # nothing else may compete for the processor
                other = b._open.pop(name, None)
                if other:
                    await other.close()
            lab = await speed.measure(b, self.url, self.step, album)
            rules.speed_findings(fs, self.url, lab)

        for f in fs._all.values():  # findings that never got a picture
            for i in f["items"]:
                i.pop("rect", None)
        for r in stressed:
            seen, whole = r.pop("chars", None), base["probe"]["chars"]
            if r["id"] in ("third_parties", "api_down", "no_script") and seen is not None and whole:
                r["left"] = min(100, round(100 * seen / whole))
        self._finish(pages, fs.list(), stressed, lab, checked, b, len(pages), {
            "protection": None if urlsplit(base["probe"]["url"]).hostname in ("localhost", "127.0.0.1") else rules.protection(base["probe"]["url"], base["headers"]),
            "domains": len({site(u) for u, _ in base["requests"]} - {site(base["probe"]["url"]), ""}),
            "rules_passed": max((v.get("axe_passed", 0) for v in good), default=0)})

    def _stop(self, visits, album):
        blocked = any(v["state"] == "blocked" for v in visits)
        reason = ("The site turned automated browsers away, so there is nothing fair to grade. If it is your site, allow this computer and run again."
                  if blocked else "No browser could open it: " + (visits[0].get("reason") or "unknown reason"))
        pages = [{"url": self.url, "path": rules.path(self.url), "title": "", "visits": [
            {"device": v["device"], "label": v["label"], "state": v["state"], "status": v.get("status"), "reason": v.get("reason", ""), "errors": 0, "shot": None} for v in visits]}]
        self.result = self._base() | {"outcome": "blocked" if blocked else "unreachable", "reason": reason, "scores": {}, "overall": None, "grade": "–",
                                      "findings": [], "pages": pages, "stress": [], "speed": [], "links": None, "compare": None, "missing": []}
        self.save()

    def _base(self):
        return {"version": 2, "id": self.id, "url": self.url, "when": datetime.now().astimezone().isoformat(timespec="seconds"),
                "seconds": round(time.time() - self.started, 1), "options": asdict(self.options)}

    def _finish(self, pages, findings, stressed, lab, checked, b, count, extra):
        rules.worth(findings, count, lab, bool(stressed))
        result = self._base() | {"outcome": "graded", **rules.grade(findings, count, lab, bool(stressed)), "findings": findings, "pages": pages,
                                 "stress": stressed, "speed": lab, "links": {k: checked[k] for k in ("found", "checked", "unverified")},
                                 "missing": sorted(b.missing), "stand_in": b.stand_in, "compare": None, **extra}
        result["trend"] = trend(result, self.folder.parent) + [{"when": result["when"], "overall": result["overall"]}]
        result["compare"] = compare(previous(result, self.folder.parent), result)
        self.result = result
        self.save()

    def save(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / "result.json").write_text(json.dumps(self.result, indent=1), encoding="utf-8")
        (self.folder / "report.html").write_text(report.render(self.result, self.folder), encoding="utf-8")
        (self.folder / "fix-brief.md").write_text(export.brief(self.result), encoding="utf-8")


# ---------------------------------------------------------------- history

def read(folder: Path) -> dict | None:
    try:
        r = json.loads((folder / "result.json").read_text(encoding="utf-8"))
        return r if r.get("version") == 2 else None
    except (OSError, ValueError):
        return None


def same_settings(r: dict | None, result: dict) -> bool:
    return bool(r) and not r.get("kind") and r["url"] == result["url"] and r["outcome"] == "graded" and r["options"] == json.loads(json.dumps(result["options"]))


def trend(result: dict, root: Path, limit: int = 11) -> list[dict]:
    """Earlier scores of the same address with the same settings, oldest first."""
    out = []
    for folder in sorted((p for p in root.glob("*") if p.name < result["id"] and p.name.endswith(result["id"][16:])), reverse=True):
        r = read(folder)
        if same_settings(r, result):
            out.append({"when": r["when"], "overall": r["overall"]})
            if len(out) == limit:
                break
    return out[::-1]


def previous(result: dict, root: Path) -> dict | None:
    """The latest earlier run of the same address with the same settings."""
    for folder in sorted((p for p in root.glob("*") if p.name < result["id"]), reverse=True):
        if not folder.name.endswith(result["id"][16:]):
            continue
        r = read(folder)
        if same_settings(r, result):
            return r
    return None


def compare(old: dict | None, new: dict) -> dict | None:
    if not old:
        return None
    was, now = {f["id"]: f for f in old["findings"]}, {f["id"]: f for f in new["findings"]}
    tested = {p["path"] for p in new["pages"]}
    known = {p["path"] for p in old["pages"]}
    fixed = [f for k, f in was.items() if k not in now and (not f["pages"] or set(f["pages"]) <= tested)]
    fresh = [k for k, f in now.items() if k not in was and (not f["pages"] or set(f["pages"]) & known)]
    for k, f in now.items():
        f["new"] = k in fresh
    return {"id": old["id"], "when": old["when"], "overall": old["overall"], "grade": old["grade"], "scores": old["scores"],
            "new": fresh, "fixed": [{"title": f["title"], "severity": f["severity"], "detail": f["detail"]} for f in fixed]}


def history(limit: int = 60) -> list[dict]:
    out = []
    for folder in sorted(RUNS_DIR.glob("*"), reverse=True)[:limit] if RUNS_DIR.exists() else []:
        r = read(folder)
        if r:
            out.append({k: r[k] for k in ("id", "url", "when", "overall", "grade", "outcome")} | {"findings": len(r["findings"]), "pages": len(r["pages"]), "kind": r.get("kind", "crash"), "honest": r.get("honest"), "tests": len(r.get("tests", []))})
    return out
