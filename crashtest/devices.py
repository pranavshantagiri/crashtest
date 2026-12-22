"""The visitors CrashTest simulates."""
from dataclasses import dataclass

ENGINES = {  # name -> (Playwright browser type, channel, engine)
    "chrome": ("chromium", "chrome", "Blink"),
    "edge": ("chromium", "msedge", "Blink"),
    "firefox": ("firefox", "moz-firefox", "Gecko"),
    "webkit": ("webkit", None, "WebKit"),
}
NAMES = {"chrome": "Chrome", "edge": "Edge", "firefox": "Firefox", "webkit": "Safari engine"}


@dataclass(frozen=True)
class Device:
    id: str
    browser: str
    name: str
    width: int
    height: int
    dpr: float = 1
    touch: bool = False
    preset: str = ""  # Playwright device whose user agent is sent

    @property
    def label(self) -> str:
        return f"{NAMES[self.browser]} · {self.name}"


LAPTOP = Device("chrome-laptop", "chrome", "Laptop", 1366, 768)
PHONE = Device("chrome-phone", "chrome", "Android phone", 412, 839, 2.625, True, "Pixel 7")
DEVICES = [
    LAPTOP,
    PHONE,
    Device("firefox-laptop", "firefox", "Laptop", 1366, 768),
    Device("webkit-iphone", "webkit", "iPhone", 393, 659, 3, True, "iPhone 15"),
    Device("edge-laptop", "edge", "Laptop", 1366, 768),
    Device("chrome-tablet", "chrome", "Tablet", 800, 1208, 2, True, "Galaxy Tab S9"),
]
CORE = {"chrome-laptop", "chrome-phone", "firefox-laptop", "webkit-iphone"}  # used on every page
