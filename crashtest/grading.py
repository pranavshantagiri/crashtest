"""Turn raw measurements into category scores, a letter grade and a list of issues."""
import re
from statistics import median

WEIGHTS = {
    "speed": 15, "stability": 15, "content": 15, "mobile": 20,
    "accessibility": 20, "consistency": 10, "basics": 5,
}
NAMES = {
    "speed": "Speed", "stability": "Stability", "content": "Images & links",
    "mobile": "Mobile layout", "accessibility": "Accessibility",
    "consistency": "Cross-browser", "basics": "Page basics",
}
IMPACT_COST = {"critical": 20, "serious": 12, "moderate": 5, "minor": 2}


def band(value, steps, floor):
    """steps: [(limit, score), ...] - first limit the value fits under wins."""
    for limit, score in steps:
        if value <= limit:
            return score
    return floor


def letter(score: float) -> str:
    for cut, grade in ((97, "A+"), (90, "A"), (80, "B"), (70, "C"), (60, "D")):
        if score >= cut:
            return grade
    return "F"


def same_error(msg: str) -> str:
    """Engines word the same error differently: bring them to one form."""
    msg = re.sub(r"^(Uncaught )?(\(in promise\) )?(\w*Error: )?", "", msg)
    return re.sub(r"^Can't find variable: (\S+)", r"\1 is not defined", msg)


def grade(windows: list[dict], visual: dict, lab: list[dict] | None = None) -> dict:
    ok = [w for w in windows if w["status"] == "ok"]
    if not ok:
        blocked = any(w["status"] == "blocked" for w in windows)
        return {"scores": {}, "overall": None, "grade": "?", "issues": [{
            "severity": "high", "category": "basics",
            "title": "Site blocked the test" if blocked else "Browsers couldn't open the site",
            "detail": "The site showed a bot-check page to every browser." if blocked
            else "; ".join(w.get("error", "") for w in windows if w.get("error"))[:300],
            "where": [w["label"] for w in windows]}]}

    issues = []
    scores = {}
    desktop = [w for w in ok if w["kind"] == "desktop"] or ok
    handheld = [w for w in ok if w["kind"] != "desktop"]
    primary = next((w for w in ok if "a11y" in w or "links" in w), ok[0])

    # Speed: from the speed lab. Without it (--quick), the fastest desktop window is the fairest guess.
    loads = [w["perf"]["load"] for w in desktop if w.get("perf")]
    load = min(loads) if loads else None
    if lab:
        load = next((r["load"] for r in lab if r["id"] == "desktop"), None)
        scores["speed"] = _lab_speed(lab, issues)
    elif load is not None:
        scores["speed"] = band(load, [(1500, 100), (2500, 90), (3000, 80), (4000, 65), (6000, 50), (9000, 35)], 20)
        if load > 2500:
            issues.append(_issue("medium" if load < 6000 else "high", "speed",
                                 f"Slow to load: {load / 1000:.1f} s",
                                 f"{primary['perf']['requests']} requests, "
                                 f"{primary['perf']['bytes'] / 1e6:.1f} MB transferred.", desktop))

    # Stability: unique JavaScript errors across all browsers.
    errors = {}
    for w in ok:
        for e in w.get("jsErrors", []):
            entry = errors.setdefault(same_error(e), (e, []))
            if w["label"] not in entry[1]:
                entry[1].append(w["label"])
    worst = max(len({same_error(e) for e in w.get("jsErrors", [])}) for w in ok)
    scores["stability"] = band(worst, [(0, 100), (1, 60), (3, 45), (6, 30)], 15)
    for msg, where in sorted(errors.values(), key=lambda e: -len(e[1]))[:4]:
        issues.append(_issue("high", "stability", "JavaScript error", msg, where))
    console = {c for w in ok for c in w.get("consoleErrors", [])}
    if console and not errors:
        scores["stability"] = 90
        issues.append(_issue("low", "stability", f"{len(console)} console error(s)",
                             next(iter(console)), []))

    slow = [w for w in ok if w.get("timedOut")]
    if len(slow) * 2 > len(ok):
        issues.append(_issue("medium", "speed", "Page never finished loading",
                             "Parts of it were still loading after 20 s. They are not counted as broken.", slow))

    # Content: broken images (any window) + broken links.
    broken_imgs = {src for w in ok for src in (w.get("images") or {}).get("broken", [])}
    link_info = primary.get("links") or {}
    broken_links = link_info.get("broken", []) if isinstance(link_info, dict) else []
    scores["content"] = max(0, 100 - 25 * len(broken_imgs) - 15 * len(broken_links))
    for src in list(broken_imgs)[:3]:
        issues.append(_issue("high", "content", "Broken image", src, _where(ok, "images", src)))
    for link in broken_links[:3]:
        issues.append(_issue("medium", "content", f"Broken link ({link['status']})",
                             f"“{link['text'] or 'link'}” → {link['url']}", []))

    # Mobile layout: sideways overflow, tiny text, small tap targets, viewport tag.
    if handheld:
        score = 100
        overflowing = [w for w in handheld if w.get("layout", {}).get("overflow")]
        if overflowing:
            score -= 50
            w0 = overflowing[0]["layout"]
            culprit = ", ".join(o["el"] for o in w0["offenders"][:2]) or "unknown element"
            issues.append(_issue("high", "mobile", "Page is wider than the phone screen",
                                 f"Content is {w0['scrollWidth']}px wide on a {w0['viewportWidth']}px screen. "
                                 f"Culprit: {culprit}.", overflowing))
        tiny = max((w["layout"]["tinyText"] / max(1, w["layout"]["textBlocks"])
                    for w in handheld if w.get("layout")), default=0)
        if tiny > 0.15:
            score -= 20
            issues.append(_issue("medium", "mobile", "Text too small on phones",
                                 f"{tiny:.0%} of text is under 12px.", handheld))
        small = max((w["layout"]["smallTargets"] for w in handheld if w.get("layout")), default=0)
        if small > 5:
            score -= 15
            issues.append(_issue("low", "mobile", f"{small} tap targets smaller than 24px",
                                 "Buttons and links this small are hard to hit with a finger.", handheld))
        if not primary.get("meta", {}).get("viewport"):
            score -= 25
            issues.append(_issue("high", "mobile", "No mobile viewport tag",
                                 "Phones will render the desktop page zoomed out.", handheld))
        scores["mobile"] = max(0, score)

    # Accessibility: axe-core violations weighted by impact.
    a11y = primary.get("a11y")
    if isinstance(a11y, list):
        cost = sum(IMPACT_COST.get(v["impact"], 2) for v in a11y)
        scores["accessibility"] = max(0, 100 - cost)
        for v in sorted(a11y, key=lambda v: (-IMPACT_COST.get(v["impact"], 2), -v["nodes"]))[:4]:
            sev = "high" if v["impact"] in ("critical", "serious") else "medium"
            issues.append(_issue(sev, "accessibility", v["help"],
                                 f"{v['nodes']} element(s), e.g. {v['example']} · rule: {v['id']}",
                                 [primary["label"]]))

    # Cross-browser consistency.
    if visual.get("max") is not None:
        pct = visual["max"]
        scores["consistency"] = band(pct, [(1, 100), (3, 90), (8, 70), (15, 50)], 35)
        if pct > 3:
            worst = max(visual["pairs"], key=lambda p: p["pct"])
            issues.append(_issue("high" if pct > 8 else "medium", "consistency",
                                 f"Looks different in {worst['a'].split(' · ')[0]} vs {worst['b'].split(' · ')[0]}",
                                 f"{pct}% of the screen differs between the two browsers "
                                 "(animated areas ignored).", []))

    # Page basics.
    meta = primary.get("meta", {})
    checks = {"page title": bool(meta.get("title")), "meta description": bool(meta.get("description")),
              "<h1> heading": meta.get("h1", 0) > 0, "language attribute": bool(meta.get("lang")),
              "HTTPS": meta.get("https") or meta.get("finalUrl", "").startswith("http://localhost")}
    missing = [k for k, v in checks.items() if not v]
    scores["basics"] = 100 - 20 * len(missing)
    if missing:
        issues.append(_issue("low", "basics", "Missing page basics", "Missing: " + ", ".join(missing) + ".", []))

    total_w = sum(WEIGHTS[k] for k in scores)
    overall = round(sum(scores[k] * WEIGHTS[k] for k in scores) / total_w)
    order = {"high": 0, "medium": 1, "low": 2}
    issues.sort(key=lambda i: order[i["severity"]])
    return {"scores": scores, "overall": overall, "grade": letter(overall), "issues": issues,
            "loadMs": load, "medianLoadMs": int(median(loads)) if loads else None}


LCP_BANDS = {
    "desktop": ([(1200, 100), (1800, 90), (2500, 75), (4000, 50), (6000, 35)], 20),
    "phone": ([(2000, 100), (2500, 90), (4000, 60), (6000, 40)], 20),
}


def _lab_speed(lab: list[dict], issues: list[dict]) -> int:
    """Score how soon the main content shows (LCP), and take points off for a page that jumps."""
    points = [band(r["lcp"], *LCP_BANDS[r["id"]]) if r["lcp"] is not None else 20 for r in lab]
    slow = [r for r in lab if r["lcp"] is None or r["lcp"] > 2500]
    if slow:
        worst = max(slow, key=lambda r: r["lcp"] or 1e9)
        shown = f"{worst['lcp'] / 1000:.1f} s" if worst["lcp"] is not None else "over 20 s"
        detail = "; ".join(f"{r['label']}: " + (f"{r['lcp'] / 1000:.1f} s" if r["lcp"] is not None else "not shown")
                           for r in lab)
        issues.append(_issue("high" if worst["lcp"] is None or worst["lcp"] > 4000 else "medium", "speed",
                             f"Slow to load: {shown} until the main content shows",
                             detail + ". Under 2.5 s is good.", [r["label"] for r in slow]))
    jump = max((r["cls"] or 0) for r in lab)
    if jump > 0.1:
        issues.append(_issue("medium", "speed", "Page jumps around while loading",
                             f"Layout shift score {jump:.2f}; under 0.1 is good. Reserve space for images and ads.",
                             [r["label"] for r in lab if (r["cls"] or 0) > 0.1]))
    return max(0, round(sum(points) / len(points)) - (10 if jump > 0.1 else 0))


def _issue(severity, category, title, detail, where):
    labels = [w["label"] if isinstance(w, dict) else w for w in where]
    return {"severity": severity, "category": category, "title": title, "detail": detail, "where": labels}


def _where(windows, key, value):
    return [w["label"] for w in windows if value in (w.get(key) or {}).get("broken", [])]
