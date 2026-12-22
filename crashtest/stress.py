"""The crash tests: break one thing on purpose and see whether the page survives.

Nothing is sent to the site that a normal visit would not send: everything is broken inside our own browser.
A test only counts as failed if it fails twice in a row.
"""
import asyncio
from collections import Counter
from dataclasses import replace

from playwright.async_api import Error

from .devices import LAPTOP, PHONE
from .engine import site, visit

LONGER = """() => {
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT), nodes = [];
  while (walk.nextNode()) nodes.push(walk.currentNode);
  for (const n of nodes) {
    const t = n.textContent, len = t.trim().length;
    if (len < 2 || !/[a-z]{2}/i.test(t) || /^(SCRIPT|STYLE|NOSCRIPT|TEXTAREA)$/.test(n.parentElement?.tagName)) continue;
    n.textContent = t.trimEnd() + ' ' + 'lorem ipsum dolor sit amet consectetur '.repeat(1 + len / 80).slice(0, Math.max(3, Math.round(len * (len < 20 ? .6 : .35)))).trim() + (/\\s$/.test(t) ? ' ' : '');
  }
}"""
FOCUSED = """() => {
  const props = ['outlineStyle','outlineWidth','outlineColor','boxShadow','borderTopColor','borderBottomColor','borderBottomWidth','backgroundColor','backgroundImage','color','textDecorationLine','transform','opacity'];
  const snap = (e) => [e, e.parentElement, e.firstElementChild].filter(Boolean).flatMap(x => [null, '::before', '::after'].map(p => { const c = getComputedStyle(x, p); return props.map(k => c[k]).join('|') + (p ? c.content : ''); })).join('~');
  const el = document.activeElement;
  if (!el || el === document.body || el === document.documentElement) return null;
  if (el.localName === 'iframe') return { frame: true, key: 'iframe' };
  const on = snap(el), rect = __ctRect(el), key = __ctSel(el), html = __ctHtml(el);
  el.blur(); const off = snap(el); el.focus({ preventScroll: true, focusVisible: true });
  return { key, selector: key, html, rect, visible: on !== off || /^(input|select|textarea|video)$/.test(el.localName) };
}"""


class Stress:
    def __init__(self, browsers, url: str, base: dict, phone: dict | None):
        self.b, self.url, self.base, self.phone = browsers, url, base, phone
        self.home = site(url)

    # ------------------------------------------------------------ the tests
    async def third_parties(self):
        hosts = Counter()
        for url, kind in self.base["requests"]:
            if url.startswith("http") and site(url) != self.home:
                hosts[site(url)] += 1 if kind not in ("script", "stylesheet") else 100
        if not hosts:
            return self._skip("The page uses no other domains.")
        names = [h for h, _ in hosts.most_common()]
        bad = await self._blocked(lambda r: r.url.startswith("http") and site(r.url) != self.home)
        if self._blank(bad, .5):
            for h in [h for h, n in hosts.most_common(5) if n >= 100]:  # which one is to blame?
                one = await self._blocked(lambda r, h=h: site(r.url) == h)
                if self._blank(one, .5):
                    return self._fail(one, f"When {h} is down, {self._lost(one)} of the page's text disappears.", hosts=[h])
            return self._fail(bad, f"With the {len(names)} other domains it uses down, {self._lost(bad)} of the page's text disappears.", hosts=names[:8])
        return self._pass(bad, f"Content stayed up with {len(names)} other domain{'s' * (len(names) > 1)} blocked.", hosts=names[:8])

    async def api_down(self):
        if not any(k in ("xhr", "fetch") and site(u) == self.home for u, k in self.base["requests"]):
            return self._skip("The page loads no data from its own servers in the background.")
        bad = await self._blocked(lambda r: r.resource_type in ("xhr", "fetch") and site(r.url) == self.home)
        known = {e["text"] for e in self.base["errors"]}
        crashed = [e["text"] for e in bad["errors"] if e["text"] not in known]
        if self._blank(bad, .5):
            return self._fail(bad, f"When its data requests fail, {self._lost(bad)} of the page's text disappears.", errors=crashed[:3])
        return self._pass(bad, "The page still shows its content when its data requests fail."
                          + (f" It does log {len(crashed)} unhandled error{'s' * (len(crashed) > 1)}." if crashed else ""), errors=crashed[:3])

    async def no_script(self):
        bad = await self._run(LAPTOP, java_script_enabled=False, scroll=False)  # timers never fire here
        if self._blank(bad, .2):
            return self._fail(bad, f"Without JavaScript, {self._lost(bad)} of the page's text is missing.")
        return self._pass(bad, "The text is readable even if JavaScript never runs.")

    async def zoomed(self):
        d = replace(PHONE, width=320, height=640)
        if self.phone and self.phone["probe"]["overflow"]["on"]:
            return self._skip("Already too wide on a normal phone.")
        bad = await self._run(d)
        o = bad["probe"] and bad["probe"]["overflow"]
        if o and o["on"]:
            return self._fail(bad, f"At 320px (a small phone, or a laptop zoomed to 400%) the page is {o['width']}px wide.", items=o["items"])
        return self._pass(bad, "Fits a 320px screen, the same as zooming a laptop to 400%.")

    async def longer_text(self):
        async def grow(page, out):
            out["before"] = await page.evaluate(_probe(), {"width": LAPTOP.width})
            await page.evaluate(LONGER)
            await page.wait_for_timeout(500)
            out["probe"] = await page.evaluate(_probe(), {"width": LAPTOP.width})
            from .engine import shot
            out["shot"] = await shot(page)
        bad = await self._run(LAPTOP, after=grow)
        if "before" not in bad or not bad["probe"]:
            return self._skip("Could not run on this page.")
        old = {c["selector"] for c in bad["before"]["cut"]}
        cut = [c for c in bad["probe"]["cut"] if c["selector"] not in old]
        wide = bad["probe"]["overflow"]["on"] and not bad["before"]["overflow"]["on"]
        if wide or len(cut) >= 2:
            what = "the page becomes too wide" if wide else f"{len(cut)} pieces of text are cut off"
            return self._fail(bad, f"With text about 40% longer, as in German or Tamil, {what}.",
                              items=(bad["probe"]["overflow"]["items"] if wide else cut)[:4])
        return self._pass(bad, "The layout copes with text about 40% longer, as in German or Tamil.")

    async def dark_mode(self):
        light = self.base["probe"]["background"]
        bad = await self._run(LAPTOP, axe=["color-contrast"], color_scheme="dark")
        if bad["state"] != "ok" or not bad["probe"]:
            return self._skip("The page could not be opened for this test.")
        if bad["probe"]["background"] == light:
            return self._skip("The site has no automatic dark mode.")
        old = {i["selector"] for v in self.base["axe"] or [] if v["id"] == "color-contrast" for i in v["items"]}
        rules = bad["axe"] or []
        before = next((v["count"] for v in self.base["axe"] or [] if v["id"] == "color-contrast"), 0)
        count = rules[0]["count"] if rules else 0
        new = [i for i in (rules[0]["items"] if rules else []) if i["selector"] not in old]
        if new and count > before:
            return self._fail(bad, f"Dark mode makes {count - before} more piece{'s' * (count - before > 1)} of text hard to read.", items=new[:4])
        return self._pass(bad, "Text stays readable in dark mode.")

    async def keyboard(self):
        found = {}

        async def tab(page, out):
            stops, last, stuck, lost = [], None, 0, 0
            for _ in range(40):
                await page.keyboard.press("Tab")
                await page.wait_for_timeout(60)
                s = await page.evaluate(FOCUSED)
                if s is None:  # focus is on the browser itself, or on something that just vanished
                    lost += 1
                    if lost > 3:
                        break
                    continue
                if s.get("frame"):
                    continue
                stuck = stuck + 1 if s["key"] == last else 0
                last = s["key"]
                if stuck >= 4:
                    found["trap"] = s
                    break
                if stops and s["key"] == stops[0]["key"]:
                    break
                if stuck == 0:
                    stops.append(s)
            found["stops"] = stops
        run = await self._run(LAPTOP, after=tab)
        stops = found.get("stops", [])
        if run["state"] != "ok":
            return self._skip("The page could not be opened for this test.")
        if found.get("trap"):
            return self._fail(run, "Keyboard focus gets stuck on one element, so nothing after it can be reached.", items=[found["trap"]])
        if len(stops) < 3:
            return self._skip("Too few keyboard stops to judge.")
        hidden = [s for s in stops if not s["visible"]]
        if len(hidden) >= 3 and len(hidden) > .3 * len(stops):
            return self._fail(run, f"{len(hidden)} of the first {len(stops)} keyboard stops give no visible sign of focus.", items=hidden[:4])
        return self._pass(run, f"Checked the first {len(stops)} keyboard stops: focus moves on and is visible.")

    # ------------------------------------------------------------ helpers
    async def _run(self, d, **kw):
        # Animation is off here: it isn't under test, and on heavy pages it slows everything down
        return await visit(self.b, d, self.url, **{"reduced_motion": "reduce", **kw})

    async def _blocked(self, match):
        async def sabotage(context):
            async def route(r):
                try:
                    await (r.abort("connectionrefused") if match(r.request) else r.continue_())
                except Error:
                    pass
            await context.route("**/*", route)
        return await self._run(LAPTOP, before=sabotage)

    def _share(self, v):
        return (v["probe"]["chars"] if v["probe"] else 0) / max(1, self.base["probe"]["chars"])

    def _blank(self, v, limit):
        return v["state"] == "ok" and self.base["probe"]["chars"] >= 80 and self._share(v) < limit

    def _lost(self, v):
        return f"{round(100 * (1 - self._share(v)))}%"

    @staticmethod
    def _skip(text):
        return {"state": "skipped", "text": text}

    @staticmethod
    def _pass(v, text, **more):
        if v["state"] != "ok":
            return {"state": "skipped", "text": "The page could not be opened for this test."}
        return {"state": "passed", "text": text, "shot": v["shot"], "chars": v["probe"]["chars"] if v["probe"] else None, **more}

    @staticmethod
    def _fail(v, text, **more):
        return {"state": "failed", "text": text, "shot": v["shot"], "chars": v["probe"]["chars"] if v["probe"] else None, **more}


def _probe():
    from . import js
    return js("probe.js")


TESTS = [
    ("third_parties", "Every other domain goes down"),
    ("api_down", "Its own data requests fail"),
    ("no_script", "JavaScript never runs"),
    ("zoomed", "Tiny screen or 400% zoom"),
    ("longer_text", "Translated into a longer language"),
    ("dark_mode", "Visitor uses dark mode"),
    ("keyboard", "Visitor has no mouse"),
]


async def run(browsers, url, base, phone, step=lambda t: None) -> list[dict]:
    s = Stress(browsers, url, base, phone)

    async def one(key, name):
        test = getattr(s, key)
        try:
            result = await test()
            if result["state"] == "failed":
                step(f"{name}: failed, checking again")
                again = await test()
                if again["state"] != "failed":
                    result = again
        except (Error, asyncio.TimeoutError, KeyError, TypeError) as err:
            result = {"state": "skipped", "text": f"Could not run: {type(err).__name__}"}
        step(f"{name}: {result['state']}")
        return {"id": key, "name": name, **result}
    return list(await asyncio.gather(*(one(*t) for t in TESTS)))
