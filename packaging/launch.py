"""Starts the packaged app. It has no terminal, so problems go to a log file."""
import sys
import traceback
from pathlib import Path

from crashtest.__main__ import main

if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        folder = Path.home() / "CrashTest"
        folder.mkdir(exist_ok=True)
        (folder / "problem.log").write_text(traceback.format_exc(), encoding="utf-8")
        raise
