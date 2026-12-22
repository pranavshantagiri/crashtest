"""The report: one HTML file with everything inside, so it can be mailed or archived."""
import base64
import json
from html import escape
from pathlib import Path

from . import WEB_DIR, export
from .rules import CATEGORIES


def render(result: dict, folder: Path) -> str:
    pictures = {}

    def walk(x):
        if isinstance(x, dict):
            s = x.get("shot")
            if s and s not in pictures and (folder / s).is_file():
                pictures[s] = "data:image/webp;base64," + base64.b64encode((folder / s).read_bytes()).decode()
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(result)
    data = json.dumps({"result": result, "pictures": pictures, "brief": export.brief(result), "categories": {k: v[0] for k, v in CATEGORIES.items()}})
    data = data.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    page = (WEB_DIR / "report.html").read_text(encoding="utf-8")
    css = (WEB_DIR / "style.css").read_text(encoding="utf-8")
    code = (WEB_DIR / "report.js").read_text(encoding="utf-8")
    return (page.replace("{{title}}", escape(result["url"])).replace("/*{{css}}*/", css)
            .replace("/*{{code}}*/", code).replace("{{data}}", data))
