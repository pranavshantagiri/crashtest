"""What this computer has, and the one optional extra: Safari's engine for the iPhone visitor."""
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

WIN, MAC = sys.platform == "win32", sys.platform == "darwin"
if getattr(sys, "frozen", False):  # the packaged app keeps extra browsers where a normal install would
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(
        Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ms-playwright" if WIN
        else Path.home() / ("Library/Caches/ms-playwright" if MAC else ".cache/ms-playwright")))

_PLACES = {
    "chrome": (["Google/Chrome/Application/chrome.exe"], "Google Chrome.app", ["google-chrome", "google-chrome-stable"]),
    "edge": (["Microsoft/Edge/Application/msedge.exe"], "Microsoft Edge.app", ["microsoft-edge", "microsoft-edge-stable"]),
    "firefox": (["Mozilla Firefox/firefox.exe"], "Firefox.app", ["firefox"]),
}
_job = {"state": "idle", "error": ""}


def has(browser: str) -> bool:
    if browser == "webkit":
        root = Path(os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or (
            Path(os.environ.get("LOCALAPPDATA", "")) / "ms-playwright" if WIN else Path.home() / ("Library/Caches/ms-playwright" if MAC else ".cache/ms-playwright")))
        # Look for the program itself: antivirus tools sometimes remove it and leave the folder
        return any(root.glob("webkit-*/" + ("Playwright.exe" if WIN else "pw_run.sh")))
    win, mac, linux = _PLACES[browser]
    if WIN:
        roots = [os.environ.get(k) for k in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
        return any((Path(r) / p).is_file() for r in roots if r for p in win)
    if MAC:
        return any((r / mac).exists() for r in (Path("/Applications"), Path.home() / "Applications"))
    return any(shutil.which(n) for n in linux)


def status() -> dict:
    return {"browsers": {b: has(b) for b in ("chrome", "edge", "firefox", "webkit")}, "iphone": dict(_job)}


def add_iphone():
    """Download Safari's engine from Playwright, in the background."""
    if _job["state"] == "working":
        return
    _job.update(state="working", error="")

    def work():
        from playwright._impl._driver import compute_driver_executable, get_driver_env
        try:
            done = subprocess.run([*compute_driver_executable(), "install", "webkit"], env=get_driver_env(), capture_output=True, text=True,
                                  errors="replace", timeout=900, creationflags=subprocess.CREATE_NO_WINDOW if WIN else 0)
            if done.returncode:
                raise RuntimeError((done.stderr or done.stdout).strip().splitlines()[-1][:200])
            if not has("webkit"):
                raise RuntimeError("It was downloaded, but the program is missing. Your antivirus may have removed it.")
            _job.update(state="done")
        except Exception as err:
            _job.update(state="failed", error=str(err)[:240] or type(err).__name__)
    threading.Thread(target=work, daemon=True).start()
