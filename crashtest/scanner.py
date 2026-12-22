"""Runs one crash test: N browser windows in parallel, then scoring and the report."""
import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from urllib.parse import urlsplit

from . import REPORTS_DIR, grading, links, report, speed, summary, visual
from .probe import Window
from .profiles import layout, select_profiles

log = logging.getLogger("crashtest")


class Scan:
    """Holds live progress (read by the dashboard) and the final result."""

    def __init__(self, url: str, windows: int = 6, headless: bool = False, source: str = "presenter",
                 quick: bool = False):
        self.url = url
        self.source = source
        self.headless = headless
        self.quick = quick
        self.phase = ""
        self.profiles = select_profiles(windows)
        self.id = datetime.now().strftime("%Y%m%d-%H%M%S-") + (urlsplit(url).hostname or "site").replace(".", "-")[:40]
        self.out_dir = REPORTS_DIR / self.id
        self.started = time.time()
        self.status = "running"
        self.lock = threading.Lock()
        self.events: list[str] = []
        self.live = {p.id: {"id": p.id, "label": p.label, "kind": p.kind, "browser": p.browser,
                            "device": p.device, "viewport": [p.width, p.height], "status": "queued",
                            "step": "Waiting", "issues": 0} for p in self.profiles}
        self.result: dict | None = None

    # ------------------------------------------------------------ progress
    def emit(self, profile_id: str, **fields):
        with self.lock:
            row = self.live[profile_id]
            row.update(fields)
            if "step" in fields and fields["step"] not in ("Waiting",):
                self.events.append(f"{row['label']}: {fields['step']}")
                self.events = self.events[-40:]

    def snapshot(self) -> dict:
        with self.lock:
            return {
                "id": self.id, "url": self.url, "status": self.status, "phase": self.phase, "source": self.source,
                "elapsed": round(time.time() - self.started, 1),
                "windows": list(self.live.values()), "events": self.events[-8:],
                "grade": self.result and self.result.get("grade"),
            }

    def _speed_step(self, text: str):
        with self.lock:
            self.phase = "Speed lab · " + text
            self.events.append("Speed lab: " + text)

    # ------------------------------------------------------------ run
    def run(self) -> dict:
        self.out_dir.mkdir(parents=True, exist_ok=True)
        placements = {} if self.headless else layout(self.profiles)
        windows = [Window(p, placements.get(p.id), self.headless, self.emit) for p in self.profiles]
        log.info("Scanning %s in %d windows", self.url, len(windows))
        with ThreadPoolExecutor(max_workers=len(windows)) as pool:
            futures = [pool.submit(w.run, self.url, i == 0) for i, w in enumerate(windows)]
            raw = [f.result() for f in futures]

        lab = []
        if not self.quick and any(w["status"] == "ok" for w in raw):
            lab = speed.measure(self.url, self._speed_step)  # alone: the windows are closed now

        with self.lock:
            self.status = "scoring"
        links.drop_flaky_images(raw, self.url)
        shots = {}
        for w in raw:
            png = w.pop("png", None)
            clean = (w.pop("clean", None), w.pop("clean2", None))
            if png:
                shots[w["id"]] = clean if clean[0] else (png, png)
                (self.out_dir / f"{w['id']}.png").write_bytes(png)
                w["shot"] = f"{w['id']}.png"
        vis = visual.compare(raw, shots, self.out_dir) if len(shots) > 1 else {"pairs": [], "max": None}
        graded = grading.grade(raw, vis, lab)
        result = {
            "id": self.id, "url": self.url, "source": self.source,
            "when": datetime.now().isoformat(timespec="seconds"),
            "duration": round(time.time() - self.started, 1),
            "windows": raw, "visual": vis, "speed": lab, **graded,
        }
        result["summary"] = {"text": summary.rules(result), "source": "rules"}
        self._save(result)
        with self.lock:
            self.result = result
            self.status = "done"
        log.info("Done: %s → %s (%s)", self.url, result["grade"], result["overall"])

        # Optional AI verdict, filled in a moment later without blocking the reveal.
        if result["grade"] != "?":
            threading.Thread(target=self._ai_summary, daemon=True).start()
        return result

    def fail(self, err: Exception):
        with self.lock:
            self.status = "error"
            self.events.append(f"Scan failed: {err}")

    def _ai_summary(self):
        text = summary.ai(self.result)
        if text:
            with self.lock:
                self.result["summary"] = {"text": text, "source": "ai"}
            self._save(self.result)

    def _save(self, result: dict):
        (self.out_dir / "result.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
        (self.out_dir / "report.html").write_text(report.render(result), encoding="utf-8")


def history(limit: int = 12) -> list[dict]:
    """Recent finished scans, newest first."""
    items = []
    for path in sorted(REPORTS_DIR.glob("*/result.json"), reverse=True)[:40]:
        try:
            r = json.loads(path.read_text(encoding="utf-8"))
            items.append({"id": r["id"], "url": r["url"], "grade": r["grade"],
                          "overall": r["overall"], "when": r["when"]})
        except (OSError, ValueError, KeyError):
            continue
    # Newest scan of each site only, best score first; ungraded sites go last.
    seen = set()
    items = [r for r in items if not (r["url"] in seen or seen.add(r["url"]))]
    items.sort(key=lambda r: -1 if r["overall"] is None else r["overall"], reverse=True)
    return items[:limit]


def load(scan_id: str) -> dict | None:
    path = REPORTS_DIR / scan_id / "result.json"
    if path.parent.parent != REPORTS_DIR or not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))
