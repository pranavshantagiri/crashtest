"""What one browser window does during a crash test.

Every window opens the site, scrolls through it like a visitor, then runs the
in-page probes. A status bar (the HUD) drawn inside the page shows the audience
what each window is doing.
"""
import threading
import time
from functools import lru_cache

from selenium.common.exceptions import TimeoutException, WebDriverException

from . import JS_DIR, browser, links
from .profiles import Placement, Profile


@lru_cache(maxsize=None)
def js(name: str) -> str:
    return (JS_DIR / name).read_text(encoding="utf-8")


class Window:
    def __init__(self, profile: Profile, place: Placement | None, headless: bool, emit):
        self.p = profile
        self.place = place
        self.headless = headless
        self.emit = emit  # emit(profile_id, **fields)
        self.driver = None
        self.js_errors: list[str] = []
        self.console_errors: list[str] = []
        self.issue_count = 0
        scale = 1.0 if headless or place is None else place.scale
        self.hud_size = max(16, round(15 / scale))
        self.mirror = None  # shows Firefox and WebKit, which run off screen

    # -------------------------------------------------------------- helpers
    def step(self, text: str):
        self.emit(self.p.id, step=text)
        self.hud(text)

    def hud(self, text: str, colour: str | None = None, show: bool = True):
        if self.headless or self.driver is None:
            return
        if not self.p.chromium:
            if show:
                self._mirror(text, colour)
            return
        try:
            self.driver.execute_script(js("hud.js"), self.p.label, text, colour, self.hud_size, show)
        except WebDriverException:
            pass

    def _mirror(self, text: str, colour: str | None = None):
        if self.mirror is None:
            return
        try:
            self.mirror.show(self.driver.get_screenshot_as_png(), self.p.label, text, colour, self.hud_size)
        except Exception:
            pass  # the picture is for the audience: the test goes on without it

    def _on_js_error(self, entry):
        msg = (getattr(entry, "text", None) or str(entry))[:300]
        if msg not in self.js_errors:
            self.js_errors.append(msg)

    def _on_console(self, entry):
        if getattr(entry, "level", "") == "error":
            self._on_console_text(getattr(entry, "text", None) or "")

    def _on_console_text(self, text: str):
        msg = text[:300]
        if msg and msg not in self.console_errors:
            self.console_errors.append(msg)

    # -------------------------------------------------------------- workflow
    def run(self, url: str, primary: bool) -> dict:
        p = self.p
        out = {"id": p.id, "label": p.label, "browser": p.browser, "device": p.device,
               "kind": p.kind, "viewport": [p.width, p.height], "status": "ok"}
        link_thread = None
        try:
            self.emit(p.id, status="starting", step="Starting browser")
            if not self.headless and not p.chromium:
                try:
                    self.mirror = browser.Mirror(p, self.place)
                except Exception:
                    pass
            self.driver = browser.start(p, self.place, self.headless)
            d = self.driver
            try:
                if p.browser == "webkit":
                    d.listen(self._on_js_error, self._on_console_text)
                else:
                    d.script.add_javascript_error_handler(self._on_js_error)
                    d.script.add_console_message_handler(self._on_console)
            except Exception:
                pass  # BiDi unavailable: carry on without live error capture

            self.emit(p.id, status="running", step="Loading page")
            started = time.time()
            try:
                d.get(url)
            except TimeoutException:
                d.execute_script("window.stop()")
                out["timedOut"] = True
            out["wallLoadMs"] = int((time.time() - started) * 1000)
            if not self._wait_ready():
                out["timedOut"] = True  # carry on with what has loaded so far; nothing is aborted

            out["meta"] = d.execute_script(js("meta.js"))
            if out["meta"].get("blocked"):
                out["status"] = "blocked"
                self.hud("Blocked: this site stops automated browsers", "rgba(176,0,32,.95)")
                self.emit(p.id, status="blocked", step="Blocked by the site")
                time.sleep(1.5)
                return out

            self.step("Measuring speed")
            out["perf"] = d.execute_script(js("perf.js"))

            if primary:
                found = d.execute_script(js("links.js"))
                out["linksFound"] = len(found)
                link_thread = _Background(links.check, found, url)

            self.step("Scrolling like a visitor")
            self._scroll_through()

            self.step("Checking images")
            out["images"] = d.execute_script(js("images.js"))
            self._count(len(out["images"]["broken"]))

            self.step("Checking layout")
            out["layout"] = d.execute_script(js("layout.js"), p.handheld)
            self._count(1 if out["layout"]["overflow"] else 0)

            if primary:
                self.step("Accessibility audit (axe-core)")
                out["a11y"] = self._axe()
                if isinstance(out["a11y"], list):
                    self._count(len(out["a11y"]))

            self.step("Taking screenshot")
            self.hud("", show=False)
            d.execute_script("window.scrollTo({top: 0, behavior: 'instant'})")
            time.sleep(0.3)
            out["png"] = browser.viewport_png(d, p)  # with CrashTest's outlines, for people
            # Two clean shots a moment apart: what changes between them is animation
            # (sliders, tickers), which the cross-browser comparison must ignore.
            d.execute_script(js("marks.js"), False)
            time.sleep(0.15)
            out["clean"] = browser.viewport_png(d, p)
            time.sleep(1.2)
            out["clean2"] = browser.viewport_png(d, p)
            d.execute_script(js("marks.js"), True)

            time.sleep(0.4)  # let late errors arrive
            out["jsErrors"] = list(self.js_errors)
            out["consoleErrors"] = [c for c in self.console_errors if c not in self.js_errors]
            self._count(len(out["jsErrors"]))

            if link_thread:
                self.step("Checking links")
                out["links"] = link_thread.result()

            out["issueCount"] = self.issue_count
            colour = "rgba(42,122,46,.95)" if self.issue_count == 0 else "rgba(176,0,32,.95)"
            self.hud(f"Done · {self.issue_count} problem{'s' if self.issue_count != 1 else ''} found", colour)
            self.emit(p.id, status="done", step="Done", issues=self.issue_count)
            time.sleep(1.2)
        except Exception as exc:  # one window failing must not sink the whole scan
            out["status"] = "error"
            out["error"] = f"{type(exc).__name__}: {str(exc).splitlines()[0][:200] if str(exc) else ''}"
            self.emit(p.id, status="error", step="Browser error")
            if link_thread:
                out["links"] = link_thread.result()
        finally:
            if self.driver:
                browser.quit_quietly(self.driver)
            if self.mirror:
                self.mirror.close()
        return out

    def _count(self, n: int):
        if n:
            self.issue_count += n
            self.emit(self.p.id, issues=self.issue_count)

    def _wait_ready(self, limit: float = 20) -> bool:
        end = time.time() + limit
        while time.time() < end:
            try:
                if self.driver.execute_script("return document.readyState") == "complete":
                    return True
            except WebDriverException:
                pass
            time.sleep(0.2)
        return False

    def _scroll_through(self):
        d = self.driver
        if self.p.chromium and self.p.handheld:
            for _ in range(3):
                browser.swipe_up(d, self.p)
                time.sleep(0.4)
        height = d.execute_script("return Math.max(document.body ? document.body.scrollHeight : 0, "
                                  "document.documentElement.scrollHeight)")
        steps = max(1, min(6, height // max(1, self.p.height)))
        for i in range(1, steps + 1):
            d.execute_script("window.scrollTo({top: arguments[0], behavior: 'smooth'})",
                             int(height * i / steps))
            time.sleep(0.45)
            self._mirror("Scrolling like a visitor")
        d.execute_script("window.scrollTo({top: 0, behavior: 'smooth'})")
        time.sleep(0.5)

    def _axe(self):
        try:
            self.driver.execute_script(js("vendor/axe.min.js"))
            result = self.driver.execute_async_script(js("axe_run.js"))
            return result
        except WebDriverException as exc:
            return {"error": str(exc).splitlines()[0][:200]}


class _Background:
    """Run a function in a thread and collect its result later."""

    def __init__(self, fn, *args):
        self._result = None
        self._thread = threading.Thread(target=self._run, args=(fn, *args), daemon=True)
        self._thread.start()

    def _run(self, fn, *args):
        try:
            self._result = fn(*args)
        except Exception as exc:
            self._result = {"error": str(exc)}

    def result(self, timeout: float = 30):
        self._thread.join(timeout)
        return self._result
