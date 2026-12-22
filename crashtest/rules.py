"""Turns what the visitors saw into findings: what is wrong, who it hurts, the proof and the fix."""
import hashlib
import math
import re
from urllib.parse import urlsplit

from .engine import LIBRARIES, site

CATEGORIES = {  # id: (name, weight)
    "works": ("Works", 25), "devices": ("Every device", 20), "access": ("Accessible", 20), "speed": ("Fast", 15),
    "resilience": ("Survives failure", 10), "find": ("Easy to find", 5), "trust": ("Safe", 5),
}
SEVERITY = {"critical": 50, "serious": 22, "moderate": 8, "minor": 2}
RANK, ORDER = list(SEVERITY), list(CATEGORIES)


def path(url: str) -> str:
    p = urlsplit(url)
    return (p.path or "/") + ("?" + p.query if p.query else "")


def same_error(msg: str) -> str:
    """Engines word the same error differently: bring the common ones to one form."""
    msg = re.sub(r"^(Uncaught )?(\(in promise\) )?(\w*Error: )?", "", msg)
    msg = re.sub(r"^Can't find variable: (\S+)", r"\1 is not defined", msg)
    msg = re.sub(r"^can't access property \"(\w+)\".*", r"reading property \1 of nothing", msg)
    return re.sub(r"^Cannot read propert(?:y|ies) of (?:undefined|null) \(reading '(\w+)'\)", r"reading property \1 of nothing", msg)


class Findings:
    def __init__(self):
        self._all: dict[str, dict] = {}

    def add(self, rule, category, severity, title, detail="", *, fix="", who="", target="", page=None, where=(),
            items=(), sure=True, count=None, link=""):
        key = hashlib.sha1(f"{rule}|{target}".encode()).hexdigest()[:10]
        f = self._all.setdefault(key, {
            "id": key, "rule": rule, "category": category, "severity": severity, "title": title, "detail": detail,
            "fix": fix, "who": who, "sure": sure, "pages": [], "where": [], "items": [], "count": 0, "link": link})
        if RANK.index(severity) < RANK.index(f["severity"]):
            f.update(severity=severity, title=title, detail=detail)
        f["sure"] = f["sure"] or sure
        if page and path(page) not in f["pages"]:
            f["pages"].append(path(page))
        f["where"] += [w for w in where if w not in f["where"]]
        f["count"] += count if count is not None else max(1, len(items))
        for i in items:
            if len(f["items"]) < 6:
                f["items"].append({**{k: i.get(k) for k in ("selector", "html", "rect", "note")}, "page": page and path(page),
                                   "shot": i.get("shot")})
        return f

    def list(self) -> list[dict]:
        return sorted(self._all.values(), key=lambda f: (RANK.index(f["severity"]), not f["sure"], ORDER.index(f["category"]), -len(f["pages"]), f["title"]))


AXE_SEVERITY = {"critical": "serious", "serious": "serious", "moderate": "moderate", "minor": "minor"}
# Real markup mistakes, but most visitors with a screen reader still get through.
AXE_MILDER = {"list", "listitem", "definition-list", "dlitem", "aria-required-children", "aria-required-parent", "marquee", "link-in-text-block",
              "label-content-name-mismatch"}
AXE_TITLE = {
    "color-contrast": "Text is too faint to read easily", "image-alt": "Images without a description", "label": "Form fields without a label",
    "link-name": "Links without a name", "button-name": "Buttons without a name", "target-size": "Buttons or links too small to tap",
    "html-has-lang": "The page doesn't say what language it is in", "list": "Lists built with the wrong tags", "listitem": "List items outside a list",
    "aria-hidden-focus": "Hidden elements still receive keyboard focus", "aria-required-children": "ARIA roles missing their inner parts",
    "aria-required-parent": "ARIA roles outside the part they belong to", "frame-title": "Embedded frames without a name", "marquee": "Text that scrolls by itself",
    "nested-interactive": "Buttons or links inside other controls", "select-name": "Drop-downs without a label", "aria-input-field-name": "Custom fields without a label",
    "meta-viewport": "Visitors can't zoom in", "link-in-text-block": "Links in text look like the text around them", "scrollable-region-focusable": "Scrolling areas a keyboard can't reach",
    "label-content-name-mismatch": "Spoken name differs from the visible one", "input-image-alt": "Image buttons without a name", "role-img-alt": "Graphics without a description", "svg-img-alt": "Graphics without a description",
}
AXE_WHO = {
    "color-contrast": "People with low vision, and anyone outdoors in sunlight.", "image-alt": "Blind visitors: a screen reader can't describe the image.",
    "label": "Screen reader users can't tell what to type.", "link-name": "Screen reader users only hear “link”.",
    "button-name": "Screen reader users only hear “button”.", "target-size": "People with shaky hands or large fingers tap the wrong thing.",
    "html-has-lang": "Screen readers may read the page in the wrong accent.",
}


def with_shot(items, visit):
    return [{**i, "shot": visit["device"]} for i in items]


def page_findings(fs: Findings, url: str, visits: list[dict], main_site: str):
    """Everything wrong with one page, from all the visitors that opened it."""
    ok = [v for v in visits if v["state"] == "ok" and v["probe"]]
    if not ok:
        return
    main = next((v for v in ok if v["device"] == "chrome-laptop"), ok[0])
    labels = lambda vs: [v["label"] for v in vs]
    p = main["probe"]

    status = main["status"]
    if status and status >= 400:
        fs.add("http-error", "works", "critical", f"Page answers with error {status}", f"{path(url)} loads, but the server says {status}.",
               fix="Restore the page, or redirect its address to the right one.", who="Everyone who follows a link here.", target=path(url), page=url, where=labels(ok))
    failed = [v for v in visits if v["state"] == "failed"]
    if failed:
        fs.add("no-open", "works", "critical", "Page doesn't open in " + ", ".join(sorted({v["label"].split(" · ")[0] for v in failed})),
               failed[0].get("reason", ""), fix="Open the page in that browser and check the server's answer.", who="Everyone using that browser.",
               target=",".join(sorted(v["device"] for v in failed)), page=url, where=labels(failed), sure=False)

    # An engine that shows (almost) nothing while Chrome shows a full page.
    for v in ok:
        if v is not main and p["chars"] > 400 and v["probe"]["chars"] < .1 * p["chars"]:
            fs.add("blank", "devices", "critical", f"Almost blank on {v['label']}",
                   f"{v['probe']['chars']} characters of text, against {p['chars']} on {main['label']}.",
                   fix="Look at the JavaScript errors for that browser first: a crash there usually explains it.",
                   who=f"Everyone on {v['label']}.", target=v["device"], page=url, where=[v["label"]],
                   items=[{"rect": [0, 0, 600, 400], "shot": v["device"]}])

    # ---- JavaScript errors
    seen = {}
    for v in ok:
        for e in {same_error(e["text"]): e for e in v["errors"]}.items():
            seen.setdefault(e[0], []).append((v, e[1]))
    for key, hits in seen.items():
        vs = [h[0] for h in hits]
        e = hits[0][1]
        source = re.search(r"https?://[^\s)]+", e["stack"] or "")
        foreign = bool(source) and site(source[0]) != main_site and site(source[0]) not in LIBRARIES
        engines = {v["device"].split("-")[0] for v in vs}
        only = len(engines) == 1 and len({v["device"].split("-")[0] for v in ok}) > 1 and "chrome" not in engines and len(ok) > 2
        fs.add("js-error", "works", "minor" if foreign else "serious",
               "Error in another company's script" if foreign else f"JavaScript error, only in {vs[0]['label'].split(' · ')[0]}" if only else "JavaScript error",
               e["text"], fix=(f"Start at {source[0]}. " if source else "") + ("Update or remove that script." if foreign else
               "Whatever this script does after this line never happens."), who="Anyone who needs the feature this script runs.",
               target=key, page=url, where=labels(vs), sure=len(vs) > 1)

    # ---- files that fail to load
    bad = {}
    for v in ok:
        for f in v["failed"]:
            if f["type"] in ("script", "stylesheet", "font", "xhr", "fetch") and site(f["url"]) == main_site and f["status"] not in (401, 403, 429):
                bad.setdefault((f["url"].split("?")[0], f["status"], f["type"]), []).append(v)
    kinds = {}
    for (u, code, kind), vs in bad.items():
        kinds.setdefault("data request" if kind in ("xhr", "fetch") else {"stylesheet": "style sheet"}.get(kind, kind), []).append((u, code, vs))
    for name, files in kinds.items():
        n = len(files)
        fs.add("file-error", "works", "serious" if name in ("script", "style sheet") else "moderate",
               f"A {name} fails to load" if n == 1 else f"{n} {name}s fail to load", "; ".join(f"{u} (error {c})" for u, c, _ in files[:6]),
               fix="Fix the address, or remove the reference if the file is gone.", who="Everyone: part of the page is missing or unstyled.",
               target=name, page=url, where=list(dict.fromkeys(l for f in files for l in labels(f[2]))), count=n,
               sure=any(len(set(labels(f[2]))) > 1 for f in files))

    # ---- broken images: must fail for every visitor that tried, or be refused by the server
    imgs = {}
    for v in ok:
        for i in v["probe"]["broken"]:
            imgs.setdefault(i["src"], []).append((v, i))
    for src, hits in list(imgs.items())[:10]:
        refused = [f["status"] for h in hits for f in h[0]["failed"] if f["url"] == src]
        if not refused and len({h[0]["device"].split("-")[0] for h in hits}) < 2:
            continue
        fs.add("broken-image", "works", "serious", "Broken image", src + (f" (error {refused[0]})" if refused else ""),
               fix="Correct the image's address or upload the missing file.", who="Everyone: they see a broken-image icon.",
               target=src.split("?")[0], page=url, where=labels(h[0] for h in hits), items=with_shot([hits[0][1]], hits[0][0]))

    # ---- too wide for the screen
    wide = [v for v in ok if v["probe"]["overflow"]["on"]]
    if wide:
        v = min(wide, key=lambda v: -v["probe"]["overflow"]["width"] / max(1, _width(v)))
        o = v["probe"]["overflow"]
        over = o["width"] - _width(v)
        phone = any(_width(w) < 500 for w in wide)
        fs.add("too-wide", "devices", "serious" if phone and over > 20 else "moderate" if over > 20 else "minor", "Page is wider than the screen" + (" on phones" if phone else ""),
               f"Visitors must scroll sideways: the page is {o['width']}px wide on a {_width(v)}px screen.",
               fix=(f"Give {o['items'][0]['selector']} max-width: 100%, or let it wrap." if o["items"] else "Find the element with a fixed width and let it shrink."),
               who="Visitors on " + ", ".join(labels(wide)) + ".", page=url, target=path(url), where=labels(wide), items=with_shot(o["items"], v))
    phones = [v for v in ok if _width(v) < 500]
    if phones and not p["viewport"]:
        fs.add("no-viewport", "devices", "serious", "Not built for phones", "There is no viewport tag, so phones show the desktop page zoomed out.",
               fix='Add <meta name="viewport" content="width=device-width, initial-scale=1"> to the head.', who="Everyone on a phone.", page=url, where=labels(phones))
    for v in phones[:1]:
        t = v["probe"]["tiny"]
        if t["share"] > .15 and p["viewport"]:
            fs.add("tiny-text", "devices", "moderate", "Text too small on phones", f"{t['share']:.0%} of the text is under 12px.",
                   fix="Use at least 12px, and 16px for body text.", who="Everyone on a phone.", page=url, where=[v["label"]], items=with_shot(t["items"], v))

    # ---- accessibility, merged over laptop and phone
    for v in ok:
        for a in v["axe"] or []:
            fs.add("axe-" + a["id"], "access", "moderate" if a["id"] in AXE_MILDER or a["count"] < 3 else AXE_SEVERITY.get(a["impact"], "minor"),
                   AXE_TITLE.get(a["id"], a["help"]), a["about"] + ".", fix=(a["items"][0]["note"] if a["items"] else ""),
                   who=AXE_WHO.get(a["id"], "People using assistive technology."), page=url, where=[v["label"]],
                   items=with_shot([i for i in a["items"] if i["rect"]][:3] or a["items"][:1], v), count=a["count"], link=a["url"])

    # ---- being found
    if status and status < 400:
        if "noindex" in p["robots"].lower():
            fs.add("noindex", "find", "moderate", "Hidden from search engines", "A robots tag says noindex.",
                   fix="Remove noindex if this page should appear in search results.", who="People looking for the page.", page=url, target=path(url), sure=False)
        for rule, missing, title, fix, sev in (
                ("no-title", not p["title"], "No page title", "Add a short, unique <title>.", "serious"),
                ("no-description", not p["description"], "No description for search results", 'Add <meta name="description"> with one or two sentences.', "moderate"),
                ("no-h1", p["h1"] == 0, "No main heading", "Mark the page's main heading as <h1>.", "moderate"),
                ("no-preview", not p["og"], "No preview when shared", "Add og:title and og:image tags.", "minor")):
            if missing:
                fs.add(rule, "find", sev, title, "", fix=fix, who="People finding the page through search or a shared link.", page=url)


def _width(v):
    return v["width"]


def trust_findings(fs: Findings, url: str, visit: dict):
    h, https = visit["headers"], url.startswith("https")
    local = urlsplit(url).hostname in ("localhost", "127.0.0.1")
    if local:
        return
    if not https:
        fs.add("no-https", "trust", "critical", "Not encrypted", "The site is served over plain http.", fix="Get a free certificate and redirect http to https.",
               who="Everyone: others on the network can read or change the page.", page=url)
    elif any(u.startswith("http://") for u, k in visit["requests"] if k in ("script", "stylesheet", "xhr", "fetch")):
        fs.add("mixed", "trust", "serious", "Loads code over an unencrypted connection", "", fix="Change those addresses to https.", who="Everyone.", page=url)
    missing = [n for k, n in (("strict-transport-security", "Strict-Transport-Security"), ("content-security-policy", "Content-Security-Policy"),
                              ("x-content-type-options", "X-Content-Type-Options")) if k not in h and https]
    if missing:
        fs.add("headers", "trust", "moderate" if len(missing) > 1 else "minor", "Missing protective headers", ", ".join(missing),
               fix="Set them on the web server. Start Content-Security-Policy in report-only mode so nothing breaks.", who="Visitors, if someone attacks the site.", page=url)


def link_findings(fs: Findings, result: dict, origin: dict):
    for b in result["broken"][:15]:
        i = origin.get(b["url"], {})
        fs.add("broken-link", "works", "moderate", f"Broken link ({b['status']})", f"“{b['text'] or 'link'}” leads to {b['url']}",
               fix="Point it at the right page or remove it.", who="Everyone who clicks it.", target=b["url"], page=i.get("page"),
               items=[i] if i else [])


def differences(base: dict, other: dict) -> list[dict]:
    """Elements that this browser places or shows very differently from Chrome."""
    a, b, out = base["probe"]["anchors"], other["probe"]["anchors"], []
    for key, x in a.items():
        if not x["v"] or x["r"][2] < 20 or x["r"][3] < 12:
            continue
        y = b.get(key)
        name = f"“{x['x']}”" if x["x"] else f"<{x['t']}>"
        if y is None:
            continue  # a different document, for example another advert: not comparable
        if y["x"] != x["x"] and x["t"] != "img":
            continue
        note, weight = None, 0
        if not y["v"]:
            note, weight = f"{name} is not visible", 1000
        elif abs(x["r"][2] - y["r"][2]) > max(60, .3 * x["r"][2]):
            note, weight = f"{name} is {y['r'][2]}px wide instead of {x['r'][2]}px", abs(x["r"][2] - y["r"][2])
        elif abs(x["r"][0] - y["r"][0]) > 100:
            note, weight = f"{name} sits {abs(x['r'][0] - y['r'][0])}px to the {'right' if y['r'][0] > x['r'][0] else 'left'}", abs(x["r"][0] - y["r"][0])
        if note:
            r = y["r"] if y["v"] else x["r"]
            out.append({"selector": key, "html": x["h"], "rect": r, "note": note, "weight": weight, "shot": other["device"], "base": x["r"]})
    return sorted(out, key=lambda d: -d["weight"])


def difference_finding(fs: Findings, url: str, other: dict, diffs: list[dict]):
    gone = any("not visible" in d["note"] for d in diffs)
    lone = len(diffs) < 3 and not gone  # one element out of place is often just timing
    fs.add("looks-different", "devices", "minor" if lone else "serious" if gone or len(diffs) > 4 else "moderate",
           f"Looks different in {other['label'].split(' · ')[0]}", "; ".join(d["note"] for d in diffs[:3]) + ".",
           fix="Compare the styles on this element in both browsers. A second Chrome visit matched the first, so this is not random.",
           who=f"Everyone on {other['label'].split(' · ')[0]}.", target=other["device"], page=url, where=[other["label"]], items=diffs[:4], count=len(diffs), sure=not lone)


STRESS = {  # test: (category, severity, title, fix, who)
    "third_parties": ("resilience", "serious", "Goes blank when another domain is unreachable", "Host critical files yourself, and load the rest with async or defer.", "Everyone, during someone else's outage or behind a strict firewall."),
    "api_down": ("resilience", "serious", "Falls apart when its data fails to load", "Catch failed requests, keep the page up and offer a retry.", "Everyone, during a server problem or on a weak connection."),
    "no_script": ("resilience", "moderate", "Nothing to read until JavaScript runs", "Render the main content on the server.", "Visitors on bad connections, and search or AI crawlers that don't run scripts."),
    "zoomed": ("access", "serious", "Breaks on tiny screens and at high zoom", "Let wide elements shrink or wrap below 320px. This is WCAG 1.4.10 Reflow.", "People with low vision who zoom in."),
    "longer_text": ("resilience", "minor", "Longer text doesn't fit", "Avoid fixed heights and widths on text. Use min-height and wrapping.", "Visitors reading a translation."),
    "dark_mode": ("access", "moderate", "Hard to read in dark mode", "Set both text and background colours for dark mode.", "Visitors whose device uses dark mode."),
    "keyboard": ("access", "serious", "Hard to use with a keyboard", "Keep a clear :focus-visible style and never trap focus.", "People who can't use a mouse."),
}


def stress_findings(fs: Findings, url: str, results: list[dict]):
    for r in results:
        if r["state"] == "failed":
            cat, sev, title, fix, who = STRESS[r["id"]]
            fs.add("stress-" + r["id"], cat, sev, title, r["text"], fix=fix, who=who, page=url, sure=r["id"] != "keyboard",
                   items=[{**i, "shot": "stress-" + r["id"]} for i in r.get("items", [])] or [{"rect": None, "shot": "stress-" + r["id"], "note": ""}])


def speed_findings(fs: Findings, url: str, lab: list[dict]):
    for r in lab:
        who, where = ("Visitors on phones and slow connections." if r["id"] == "phone" else "Everyone, even on good connections."), [r["label"]]
        good, poor = (2500, 4000) if r["id"] == "phone" else (2500, 3500)
        if r["lcp"] is None or r["lcp"] > good:
            shown = f"{r['lcp'] / 1000:.1f} s" if r["lcp"] is not None else "over 30 s"
            fs.add("slow", "speed", "serious" if r["lcp"] is None or r["lcp"] > poor else "moderate", f"Main content takes {shown} on a " + r["id"],
                   f"The last big thing to appear is {r['element']}." if r["element"] else "", who=who, where=where, page=url, target=r["id"], sure=r["steady"],
                   fix="Send that element's file first and smaller, and delay scripts that aren't needed at the start.")
        if (r["tbt"] or 0) > (600 if r["id"] == "phone" else 350):
            fs.add("blocked", "speed", "moderate", f"Scripts freeze the page for {r['tbt'] / 1000:.1f} s on a " + r["id"], "Taps and clicks are ignored during that time.",
                   fix="Split long tasks, and remove scripts the page doesn't need.", who=who, where=where, page=url, target=r["id"], sure=r["steady"])
        if (r["cls"] or 0) > .1:
            fs.add("jumps", "speed", "serious" if r["cls"] > .25 else "moderate", "Page jumps around while loading", f"Layout shift {r['cls']:.2f}. Under 0.1 is good."
                   + (f" The biggest jump moves {r['shifted']}." if r["shifted"] else ""), fix="Give images, adverts and banners a fixed space from the start.",
                   who="Everyone: they tap the wrong thing.", where=where, page=url, target=r["id"])


# ---------------------------------------------------------------- scoring

def grade(findings: list[dict], pages: int, lab: list[dict], stressed: bool) -> dict:
    """Every category starts at 100 and loses points per finding. Uncertain findings cost half,
    findings on few of the tested pages cost less. Speed comes straight from the lab."""
    scores = {}
    for c in CATEGORIES:
        if c == "speed":
            if lab:
                scores[c] = round(sum(r["score"] for r in lab) / len(lab))
            continue
        if c == "resilience" and not stressed:
            continue
        lost = 0.0
        for f in findings:
            if f["category"] == c:
                share = min(1, len(f["pages"]) / pages) if pages and f["pages"] else 1
                lost += SEVERITY[f["severity"]] * (1 if f["sure"] else .5) * (.5 + .5 * share)
        scores[c] = round(100 * math.exp(-lost / 100))  # each further problem costs a little less
    total = sum(CATEGORIES[c][1] for c in scores)
    exact = sum(scores[c] * CATEGORIES[c][1] for c in scores) / total
    overall = round(exact)
    if any(f["severity"] == "critical" and f["sure"] for f in findings):
        overall = min(overall, 59)
    elif sum(f["severity"] == "serious" and f["sure"] and f["category"] in ("works", "devices") for f in findings) >= 2:
        overall = min(overall, 74)  # a good average must not hide a site that is visibly broken
    letter = next((g for cut, g in ((95, "A+"), (90, "A"), (80, "B"), (70, "C"), (60, "D")) if overall >= cut), "F")
    return {"scores": scores, "overall": overall, "grade": letter, "weights": {c: round(100 * CATEGORIES[c][1] / total, 1) for c in scores}, "capped": overall < round(exact)}


QUICK = {"headers", "no-title", "no-description", "no-h1", "no-heading", "no-preview", "no-lang", "noindex", "broken-link", "broken-image", "axe-image-alt", "axe-html-has-lang", "axe-label", "axe-button-name",
         "axe-link-name", "axe-meta-viewport", "axe-color-contrast", "axe-label-content-name-mismatch", "axe-aria-prohibited-attr", "axe-aria-allowed-attr"}


def worth(findings: list[dict], pages: int, lab: list[dict], stressed: bool):
    """How many points each problem costs: grade again as if it were gone. Speed is measured, so it can't be recalculated."""
    now = grade(findings, pages, lab, stressed)
    for f in findings:
        f["quick"] = f["rule"] in QUICK
        if f["category"] == "speed":
            f["gain"] = None
            continue
        then = grade([g for g in findings if g is not f], pages, lab, stressed)
        f["gain"] = round(sum((then["scores"][c] - now["scores"][c]) * now["weights"][c] / 100 for c in now["scores"]), 1)


PROTECTION = (("strict-transport-security", "Always uses encryption", "Browsers refuse the unencrypted version from then on"), ("content-security-policy", "Limits which code may run", "Injected code is blocked"),
              ("x-content-type-options", "Files are not mistaken for code", "Stops a harmless-looking file from running as a script"), ("x-frame-options", "Can't be hidden inside another site", "Stops tricks that make visitors click something unseen"),
              ("referrer-policy", "Keeps page addresses private", "Other sites don't learn which page a visitor came from"), ("permissions-policy", "Switches off unused powers", "Camera, microphone and location stay off unless needed"))


def protection(url: str, headers: dict) -> list[dict]:
    """A checklist for the report. Only the first three count towards the score."""
    framed = "frame-ancestors" in headers.get("content-security-policy", "")
    return [{"name": "Encrypted connection", "why": "Nobody on the network can read or change the page", "on": url.startswith("https")}] + [
        {"name": n, "why": w, "header": k, "on": k in headers or (k == "x-frame-options" and framed)} for k, n, w in PROTECTION]
