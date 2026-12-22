"""Starting a browser for a profile, placing its window, and taking screenshots."""
import base64
import io
import subprocess
import sys
import threading
from concurrent.futures import Future
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import replace

from PIL import Image
from selenium import webdriver

from . import JS_DIR
from .profiles import Placement, Profile, browser_installed

BLANK = "data:text/html,<title>CrashTest</title><body style='background:%230e3b24'></body>"


def _chromium_options(p: Profile, place: Placement | None, headless: bool):
    opts = webdriver.EdgeOptions() if p.browser == "edge" else webdriver.ChromeOptions()
    opts.enable_bidi = True  # W3C WebDriver BiDi: live JavaScript errors and console logs
    opts.page_load_strategy = "eager"  # the probe waits for the rest itself, and never has to abort it
    for arg in ("--no-first-run", "--no-default-browser-check", "--disable-search-engine-choice-screen",
                "--disable-notifications", "--mute-audio", "--disable-features=Translate,msEdgeSidebarV2",
                # Scrollbar widths differ per browser and would make pages wrap differently.
                "--hide-scrollbars"):
        opts.add_argument(arg)
    if p.handheld:
        # Behave like the device, not like a narrow desktop window: touch instead of a mouse,
        # no hover, no scrollbar, a dense screen, and Android in the user agent and client hints.
        opts.add_experimental_option("mobileEmulation", {
            "deviceMetrics": {"width": p.width, "height": p.height, "pixelRatio": float(p.dpr),
                              "mobile": True, "touch": True},
            "clientHints": {"platform": "Android", "platformVersion": "14", "model": p.model,
                            "mobile": p.kind == "mobile"}})
    if headless:
        opts.add_argument("--headless=new")
        opts.add_argument(f"--window-size={max(p.width, 800) + 16},{p.height + 120}")
    else:
        # Zoom the whole browser so a real-size viewport fits in a small tile.
        opts.add_argument(f"--force-device-scale-factor={place.scale}")
        opts.add_argument(f"--app={BLANK}")  # minimal window: no tabs or address bar
    opts.add_experimental_option("excludeSwitches", ["enable-automation"])
    opts.add_experimental_option("prefs", {"credentials_enable_service": False,
                                           "profile.password_manager_enabled": False})
    return opts


def _firefox_options():
    opts = webdriver.FirefoxOptions()
    opts.enable_bidi = True
    opts.page_load_strategy = "eager"
    opts.add_argument("-headless")
    opts.set_preference("widget.windows.overlay-scrollbars.enabled", True)  # see --hide-scrollbars
    return opts


# Starting the same browser twice at the exact same moment can race on driver setup.
_launch_locks = {"chrome": threading.Lock(), "edge": threading.Lock()}
PAGE_TIMEOUT = 30
FIREFOX_START_LIMIT = 45


def _start_firefox():
    """Firefox sometimes freezes while starting. Give up on it quickly and try once more,
    instead of holding up the whole scan."""
    for _ in range(2):
        service = webdriver.FirefoxService()
        started = Future()

        def launch(service=service, started=started):
            try:
                started.set_result(webdriver.Firefox(options=_firefox_options(), service=service))
            except Exception as exc:
                started.set_exception(exc)
        threading.Thread(target=launch, daemon=True).start()
        try:
            return started.result(FIREFOX_START_LIMIT)
        except FutureTimeout:
            _kill_tree(getattr(service, "process", None))
    raise RuntimeError("Firefox did not start")


def _kill_tree(process):
    if process is None:
        return
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
    else:
        process.kill()


def start(p: Profile, place: Placement | None, headless: bool):
    """Firefox and WebKit always run off screen at their true size: zooming them to fit a
    tile would also shrink their screenshots. A Mirror shows them to the audience instead."""
    if p.browser == "webkit":
        from .webkit import WebKitDriver
        return WebKitDriver(p, PAGE_TIMEOUT)
    if p.chromium:
        opts = _chromium_options(p, place, headless)
        cls = webdriver.Edge if p.browser == "edge" else webdriver.Chrome
        with _launch_locks[p.browser]:
            driver = cls(options=opts)
    else:
        driver, headless = _start_firefox(), True
    try:
        driver.set_page_load_timeout(PAGE_TIMEOUT)
        driver.set_script_timeout(45)
        fit_window(driver, p, place, headless)
        if headless and p.chromium and not p.handheld:  # visible windows would lose their zoom
            cdp(driver, p, "Emulation.setDeviceMetricsOverride",
                {"width": p.width, "height": p.height, "deviceScaleFactor": 0, "mobile": False})
    except Exception:
        quit_quietly(driver)
        raise
    return driver


class Mirror:
    """A window in the browser's tile that shows live pictures of an off-screen browser."""

    def __init__(self, p: Profile, place: Placement):
        shell = next((b for b in ("chrome", "edge") if browser_installed(b)), None)
        if shell is None:
            raise RuntimeError("A mirror window needs Chrome or Edge")
        self.driver = start(replace(p, browser=shell, kind="desktop"), place, False)

    def show(self, png: bytes, label: str, text: str, colour: str | None, size: int):
        image = Image.open(io.BytesIO(png)).convert("RGB")
        image.thumbnail((900, 1300))
        buf = io.BytesIO()
        image.save(buf, "JPEG", quality=80)
        self.driver.execute_script(
            "var i = document.getElementById('m');"
            "if (!i) { document.body.style.margin = 0; i = document.body.appendChild(document.createElement('img'));"
            " i.id = 'm'; i.style.cssText = 'display:block;width:100%'; }"
            "i.src = 'data:image/jpeg;base64,' + arguments[0];", base64.b64encode(buf.getvalue()).decode())
        self.driver.execute_script((JS_DIR / "hud.js").read_text(encoding="utf-8"), label, text, colour, size, True)

    def close(self):
        quit_quietly(self.driver)


def fit_window(driver, p: Profile, place: Placement | None, headless: bool):
    """Size the window so the page viewport is exactly the profile's size,
    then centre it in its tile. Window units are CSS px (screen px / scale)."""
    if p.handheld:  # the emulated screen already has the right size: just place the window
        if place is not None and not headless:
            w, h = max(p.width + 16, 500), p.height + 80  # Chrome windows can't be narrower than ~500
            driver.set_window_rect(*_centred(place, place.scale, w, h), w, h)
            bring_to_front(driver, place, place.scale, w, h)
        return
    scale = 1.0 if headless or place is None else place.scale
    w, h = p.width + 16, p.height + 80
    for _ in range(3):
        driver.set_window_rect(width=w, height=h) if headless or place is None else \
            driver.set_window_rect(*_centred(place, scale, w, h), w, h)
        inner_w, inner_h = driver.execute_script("return [innerWidth, innerHeight]")
        dw, dh = p.width - inner_w, p.height - inner_h
        if abs(dw) <= 1 and abs(dh) <= 1:
            break
        w, h = w + dw, h + dh
    if place is not None and not headless:
        driver.set_window_rect(*_centred(place, scale, w, h), w, h)
        bring_to_front(driver, place, scale, w, h)


def bring_to_front(driver, place: Placement, scale: float, w: int, h: int):
    """Put the window in front of the dashboard. Windows won't let a background
    program simply raise a window, but restoring a minimised one brings it to the
    front: WebDriver's set-window-rect restores it at the same spot and size."""
    try:
        driver.minimize_window()
        driver.set_window_rect(*_centred(place, scale, w, h), w, h)
    except Exception:
        pass  # never fail a scan over window stacking


def _centred(place: Placement, scale: float, w: int, h: int):
    x = place.x + max(0, (place.w - w * scale) / 2)
    y = place.y + max(0, (place.h - h * scale) / 2)
    return int(x / scale), int(y / scale)


def viewport_png(driver, p: Profile) -> bytes:
    """Screenshot of the visible viewport: 1x for desktops (so they can be compared), 2x for handhelds."""
    zoom = 2 if p.handheld else 1
    if p.chromium:
        dpr = driver.execute_script("return devicePixelRatio")
        shot = cdp(driver, p, "Page.captureScreenshot", {
            "format": "png",
            "clip": {"x": 0, "y": 0, "width": p.width, "height": p.height, "scale": zoom / dpr},
        })
        return base64.b64decode(shot["data"])
    png = driver.get_screenshot_as_png()
    image = Image.open(io.BytesIO(png))
    size = (p.width * zoom, p.height * zoom)
    if image.size == size:
        return png
    buf = io.BytesIO()
    image.resize(size).save(buf, "PNG")
    return buf.getvalue()


def swipe_up(driver, p: Profile):
    """One finger swipe up the middle of the screen, as real touch events."""
    x, top, bottom = p.width // 2, int(p.height * 0.3), int(p.height * 0.8)

    def touch(kind, y=None):
        cdp(driver, p, "Input.dispatchTouchEvent",
            {"type": kind, "touchPoints": [] if y is None else [{"x": x, "y": y}]})
    touch("touchStart", bottom)
    for y in range(bottom - 30, top, -30):
        touch("touchMove", y)
    touch("touchEnd")


# Chrome and Edge drivers share one command table in Selenium, so registering
# Edge's CDP route can silently replace Chrome's. Use a distinct name per browser.
_CDP_ROUTES = {"chrome": "/session/$sessionId/goog/cdp/execute",
               "edge": "/session/$sessionId/ms/cdp/execute"}


def cdp(driver, p: Profile, cmd: str, params: dict) -> dict:
    name = f"crashtestCdp_{p.browser}"
    driver.command_executor.add_command(name, "POST", _CDP_ROUTES[p.browser])
    return driver.execute(name, {"cmd": cmd, "params": params})["value"]


def quit_quietly(driver):
    try:
        driver.quit()
    except Exception:
        pass

