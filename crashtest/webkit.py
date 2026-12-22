"""Safari's engine (WebKit) on any computer.

Selenium can only drive Safari on a Mac, so the iPhone and iPad windows use the WebKit
build that ships with Playwright. This class offers the few Selenium methods the probe
needs, so the rest of CrashTest doesn't care which engine it is talking to.

It is Safari's engine, not Safari itself: video codecs, Apple Pay and iOS-only behaviour
still need a real device.
"""
import importlib.util
import json
import os
import sys
from pathlib import Path

from selenium.common.exceptions import TimeoutException, WebDriverException

from .profiles import Profile


def installed() -> bool:
    if importlib.util.find_spec("playwright") is None:
        return False
    custom = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    home = Path.home()
    folder = (Path(custom) if custom and custom != "0"
              else home / "AppData/Local/ms-playwright" if sys.platform == "win32"
              else home / "Library/Caches/ms-playwright" if sys.platform == "darwin"
              else home / ".cache/ms-playwright")
    # Look for the program itself: antivirus tools sometimes remove it and leave the folder.
    program = "Playwright.exe" if sys.platform == "win32" else "pw_run.sh"
    return any(folder.glob(f"webkit-*/{program}"))


class WebKitDriver:
    def __init__(self, p: Profile, timeout: float):
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        try:
            self._browser = self._pw.webkit.launch()
            context = self._browser.new_context(
                viewport={"width": p.width, "height": p.height}, device_scale_factor=p.dpr,
                is_mobile=p.handheld, has_touch=p.handheld,
                user_agent=self._pw.devices[p.playwright_device]["user_agent"])
            context.set_default_timeout(timeout * 1000)
            self.page = context.new_page()
        except Exception:
            self._pw.stop()
            raise

    def listen(self, on_js_error, on_console_error):
        self.page.on("pageerror", lambda err: on_js_error(str(err)))
        self.page.on("console", lambda msg: on_console_error(msg.text) if msg.type == "error" else None)

    def get(self, url: str):
        from playwright.sync_api import Error, TimeoutError
        try:
            self.page.goto(url, wait_until="domcontentloaded")
        except TimeoutError as err:
            raise TimeoutException(str(err)) from err
        except Error as err:
            raise WebDriverException(str(err)) from err

    def _evaluate(self, code: str, arg):
        from playwright.sync_api import Error
        try:
            return self.page.evaluate(code, arg)
        except Error as err:
            raise WebDriverException(str(err)) from err

    def execute_script(self, script: str, *args):
        return self._evaluate("(args) => (function () {\n" + script + "\n}).apply(null, args)", json.loads(json.dumps(args)))

    def execute_async_script(self, script: str, *args):
        return self._evaluate("(args) => new Promise(function (done) { (function () {\n" + script
                              + "\n}).apply(null, args.concat([done])); })", json.loads(json.dumps(args)))

    def get_screenshot_as_png(self) -> bytes:
        return self.page.screenshot(scale="device")

    def quit(self):
        try:
            self._browser.close()
        finally:
            self._pw.stop()
