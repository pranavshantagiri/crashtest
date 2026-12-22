"""CrashTest: crash-tests a website the way its visitors will."""
import os
from pathlib import Path

__version__ = "2.2.0"
HERE = Path(__file__).resolve().parent
JS_DIR, WEB_DIR, DEMO_DIR = HERE / "js", HERE / "web", HERE / "demo_site"
# Next to the code in a checkout; in the home folder once installed.
RUNS_DIR = Path(os.environ.get("CRASHTEST_RUNS") or (HERE.parent / "runs" if (HERE.parent / "pyproject.toml").exists() else Path.home() / "CrashTest"))
DEFAULT_PORT = 8787


def js(name: str) -> str:
    return (JS_DIR / name).read_text(encoding="utf-8")
