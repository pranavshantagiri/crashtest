"""A self-contained HTML report for one scan (sits next to its screenshots)."""
from html import escape

from .grading import NAMES

GRADE_COLOURS = {"A+": "#2bd46b", "A": "#43B02A", "B": "#9ccc3c", "C": "#f2a900",
                 "D": "#ff7a1a", "F": "#ff3b30", "?": "#8fa394"}
SEV = {"high": "#ff3b30", "medium": "#f2a900", "low": "#8fa394"}


def render(r: dict) -> str:
    g = r["grade"]
    colour = GRADE_COLOURS.get(g, "#8fa394")
    bars = "".join(
        f'<div class="bar"><span>{NAMES[k]}</span><div><i style="width:{v}%;background:{_c(v)}"></i></div>'
        f"<b>{v}</b></div>" for k, v in r["scores"].items())
    issues = "".join(
        f'<li><em style="background:{SEV[i["severity"]]}">{i["severity"]}</em><div><strong>{escape(i["title"])}</strong>'
        f'<p>{escape(i["detail"])}</p>{"<small>" + escape(", ".join(i["where"])) + "</small>" if i["where"] else ""}</div></li>'
        for i in r["issues"]) or "<li>No problems found.</li>"
    cards = "".join(_card(w) for w in r["windows"])
    lab = "".join(
        f"<tr><td>{escape(s['label'])}</td><td>{_s(s['fcp'])}</td><td><b>{_s(s['lcp'])}</b></td><td>{_s(s['load'])}</td>"
        f"<td>{(s['blocked'] or 0) / 1000:.1f} s</td><td>{s['cls'] or 0:.2f}</td><td>{s['runs']}</td></tr>"
        for s in r.get("speed", []))
    if lab:
        lab = ('<h2>Speed lab</h2><div class="card"><table><tr><th>Simulated device</th><th>First content</th>'
               "<th>Main content (LCP)</th><th>Fully loaded</th><th>Blocked by scripts</th><th>Layout shift</th>"
               f"<th>Loads</th></tr>{lab}</table><p class='muted'>Median of cold loads, one at a time. Main content is good "
               "under 2.5 s, layout shift under 0.1.</p></div>")
    diffs = "".join(
        f'<figure><img src="{escape(p["image"])}" alt="Difference between {escape(p["a"])} and {escape(p["b"])}">'
        f'<figcaption>{escape(p["a"])} vs {escape(p["b"])}: <b>{p["pct"]}%</b> different</figcaption></figure>'
        for p in r["visual"]["pairs"])
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>CrashTest report · {escape(r['url'])}</title>
<style>
body{{margin:0;font:16px/1.5 "Segoe UI",Calibri,Arial,sans-serif;background:#0b1f15;color:#e8f2ea}}
main{{max-width:1100px;margin:auto;padding:32px 24px}}
h1{{font-family:Cambria,Georgia,serif;font-size:40px;margin:0}} h2{{font-family:Cambria,Georgia,serif;margin:40px 0 12px}}
.top{{display:flex;gap:32px;align-items:center;flex-wrap:wrap}}
.grade{{width:150px;height:150px;border-radius:50%;display:grid;place-items:center;font:800 72px Cambria,serif;
border:10px solid {colour};color:{colour}}}
.muted{{color:#9fb5a6}} .card{{background:#123222;border-radius:16px;padding:20px}}
.bar{{display:grid;grid-template-columns:150px 1fr 40px;gap:12px;align-items:center;margin:8px 0}}
.bar div{{height:12px;background:#0b1f15;border-radius:6px;overflow:hidden}} .bar i{{display:block;height:100%}}
ul{{list-style:none;padding:0}} li{{display:flex;gap:12px;padding:12px 0;border-bottom:1px solid #1d4430}}
li em{{font-style:normal;font-size:12px;font-weight:700;text-transform:uppercase;padding:2px 8px;border-radius:6px;color:#111;height:fit-content}}
li p{{margin:2px 0;color:#c2d4c7;word-break:break-word}} li small{{color:#8fa394}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:16px}}
.shot img,figure img{{width:100%;border-radius:10px;display:block;background:#fff}}
.shot dl{{display:grid;grid-template-columns:auto 1fr;gap:2px 10px;font-size:14px;margin:10px 0 0}}
table{{width:100%;border-collapse:collapse}} th,td{{text-align:left;padding:6px 10px 6px 0;border-bottom:1px solid #1d4430}}
.shot dt{{color:#8fa394}} figure{{margin:0}} figcaption{{margin-top:6px}}
</style></head><body><main>
<p class="muted">CrashTest report · {escape(r['when'].replace('T', ' '))} · {r['duration']} s · {len(r['windows'])} browsers</p>
<div class="top"><div class="grade">{escape(g)}</div><div><h1>{escape(r['url'])}</h1>
<p style="font-size:20px">{r['overall'] if r['overall'] is not None else '–'}/100</p>
<p>{escape(r['summary']['text'])}</p></div></div>
<h2>Scores</h2><div class="card">{bars or '<p>No scores.</p>'}</div>
{lab}
<h2>Problems found</h2><div class="card"><ul>{issues}</ul></div>
<h2>Every browser</h2><div class="grid">{cards}</div>
{('<h2>Cross-browser differences</h2><div class="grid">' + diffs + '</div>') if diffs else ''}
<p class="muted" style="margin-top:40px">Made with CrashTest · Selenium WebDriver{" · Playwright WebKit" if any(w["browser"] == "webkit" for w in r["windows"]) else ""} · axe-core</p>
</main></body></html>"""


def _s(ms) -> str:
    return "–" if ms is None else f"{ms / 1000:.1f} s"


def _c(v):
    return "#43B02A" if v >= 90 else "#9ccc3c" if v >= 75 else "#f2a900" if v >= 55 else "#ff3b30"


def _card(w: dict) -> str:
    img = f'<img src="{escape(w["shot"])}" alt="{escape(w["label"])} screenshot">' if w.get("shot") else ""
    rows = [("Status", w["status"])]
    if w.get("perf"):
        rows.append(("Load", f'{w["perf"]["load"] / 1000:.1f} s'))
    rows.append(("JS errors", str(len(w.get("jsErrors", [])))))
    if w.get("layout"):
        rows.append(("Fits screen", "no" if w["layout"]["overflow"] else "yes"))
    if w.get("images"):
        rows.append(("Broken images", str(len(w["images"]["broken"]))))
    if w.get("error"):
        rows.append(("Error", w["error"]))
    dl = "".join(f"<dt>{escape(k)}</dt><dd style='margin:0'>{escape(v)}</dd>" for k, v in rows)
    return f'<div class="card shot"><strong>{escape(w["label"])}</strong> <span class="muted">{w["viewport"][0]}×{w["viewport"][1]}</span>{img}<dl>{dl}</dl></div>'
