"""CrashTest: crash-test any website in several real browsers at once with Selenium."""
from pathlib import Path

__version__ = "1.0.0"

PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = PACKAGE_DIR.parent
WEB_DIR = PROJECT_DIR / "web"
DEMO_DIR = PROJECT_DIR / "demo_site"
REPORTS_DIR = PROJECT_DIR / "reports"
JS_DIR = PACKAGE_DIR / "js"

DEFAULT_PORT = 8765
DEFAULT_WINDOWS = 6
# Bottom share of the screen left free so the dashboard's live ticker stays visible.
BOTTOM_RESERVE = 0.14
