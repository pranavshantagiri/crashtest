"""Browser + device profiles, and how the windows are laid out on screen."""
import math
import os
import shutil
import sys
from dataclasses import dataclass

from . import BOTTOM_RESERVE

ENGINE_NAMES = {"chrome": "Chrome", "edge": "Edge", "firefox": "Firefox", "webkit": "Safari engine"}


@dataclass(frozen=True)
class Profile:
    id: str
    browser: str          # chrome | edge | firefox | webkit
    device: str           # human label, e.g. "Laptop"
    width: int            # viewport width in CSS px
    height: int           # viewport height in CSS px (what is left after the browser's own bars)
    kind: str             # desktop | tablet | mobile
    dpr: float = 1        # screen pixels per CSS px
    model: str = ""       # Android model, sent to sites that ask for it
    playwright_device: str = ""  # WebKit only: whose user agent to send

    @property
    def label(self) -> str:
        return f"{ENGINE_NAMES[self.browser]} · {self.device}"

    @property
    def handheld(self) -> bool:
        return self.kind in ("mobile", "tablet")

    @property
    def chromium(self) -> bool:
        return self.browser in ("chrome", "edge")


# Order matters: the first N available profiles are used. The first six cover all three
# browser engines (Blink, Gecko, WebKit) and both phone systems.
ALL_PROFILES = [
    Profile("chrome-laptop", "chrome", "Laptop", 1366, 768, "desktop"),
    Profile("edge-laptop", "edge", "Laptop", 1366, 768, "desktop"),
    Profile("firefox-laptop", "firefox", "Laptop", 1366, 768, "desktop"),
    Profile("webkit-iphone", "webkit", "iPhone", 393, 659, "mobile", 3, playwright_device="iPhone 15"),
    Profile("chrome-android", "chrome", "Android phone", 412, 839, "mobile", 2.625, "Pixel 8"),
    Profile("webkit-ipad", "webkit", "iPad", 820, 1106, "tablet", 2, playwright_device="iPad (gen 11)"),
    Profile("edge-wide", "edge", "Wide screen", 1920, 1080, "desktop"),
    Profile("edge-android", "edge", "Small Android", 360, 664, "mobile", 3, "SM-A155F"),
    Profile("chrome-tablet", "chrome", "Android tablet", 800, 1208, "tablet", 2, "SM-X210"),
]
# Used by the speed lab, which picks Chrome or Edge itself.
SPEED_DESKTOP = Profile("speed-desktop", "chrome", "Laptop", 1366, 768, "desktop")
SPEED_PHONE = Profile("speed-phone", "chrome", "Phone", 412, 839, "mobile", 1.75, "Moto G Power")

_BROWSER_PATHS = {
    "chrome": [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
               r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
               os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
               "/Applications/Google Chrome.app", "/usr/bin/google-chrome"],
    "edge": [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
             r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
             "/Applications/Microsoft Edge.app", "/usr/bin/microsoft-edge"],
    "firefox": [r"C:\Program Files\Mozilla Firefox\firefox.exe",
                r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe",
                "/Applications/Firefox.app", "/usr/bin/firefox"],
}


def browser_installed(name: str) -> bool:
    if name == "webkit":
        from . import webkit
        return webkit.installed()
    if any(os.path.exists(p) for p in _BROWSER_PATHS[name]):
        return True
    exe = {"chrome": "chrome", "edge": "msedge", "firefox": "firefox"}[name]
    return shutil.which(exe) is not None


def select_profiles(count: int) -> list[Profile]:
    installed = {b: browser_installed(b) for b in ENGINE_NAMES}
    usable = [p for p in ALL_PROFILES if installed[p.browser]]
    if not usable:
        raise RuntimeError("No supported browser found (install Chrome, Edge or Firefox).")
    return usable[:max(1, min(count, len(usable)))]


# ---------------------------------------------------------------- layout

@dataclass
class Placement:
    scale: float   # physical screen pixels per CSS pixel (browser zoom factor)
    x: int         # tile position and size in physical pixels
    y: int
    w: int
    h: int


def work_area() -> tuple[int, int, int, int]:
    """Usable desktop area in physical pixels: (left, top, width, height)."""
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(2)
            except Exception:
                ctypes.windll.user32.SetProcessDPIAware()
            rect = wintypes.RECT()
            ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(rect), 0)
            return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top
        except Exception:
            pass
    return 0, 0, 1920, 1080


# Approximate window frame (title bar + borders) in physical pixels.
FRAME_W, FRAME_H = 18, 44


def layout(profiles: list[Profile]) -> dict[str, Placement]:
    """Desktop windows on the top row, phones/tablets on the bottom row,
    leaving a strip at the bottom for the dashboard's live bar."""
    left, top, width, height = work_area()
    usable_h = int(height * (1 - BOTTOM_RESERVE))
    rows = [[p for p in profiles if not p.handheld], [p for p in profiles if p.handheld]]
    rows = [r for r in rows if r]
    widths = [_tile_widths(r, width) for r in rows]
    if len(rows) == 2:
        # Wide desktop windows are limited by width: give the spare height to the phones.
        need = max(int(w / p.width * p.height) + FRAME_H + 8 for p, w in zip(rows[0], widths[0]))
        heights = [min(need, usable_h // 2), usable_h - min(need, usable_h // 2)]
    else:
        heights = [usable_h]
    placements, y = {}, top
    for row, tile_ws, tile_h in zip(rows, widths, heights):
        x = left
        for p, tile_w in zip(row, tile_ws):
            scale = min((tile_w - FRAME_W - 6) / p.width, (tile_h - FRAME_H - 6) / p.height)
            scale = max(0.2, min(1.0, math.floor(scale * 100) / 100))
            placements[p.id] = Placement(scale, x, y, tile_w, tile_h)
            x += tile_w
        y += tile_h
    return placements


def _tile_widths(row: list[Profile], width: int) -> list[int]:
    """Share the row's width in proportion to each window's aspect ratio."""
    weights = [p.width / p.height for p in row]
    return [int(width * w / sum(weights)) for w in weights]
