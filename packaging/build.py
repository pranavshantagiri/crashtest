"""Builds the downloadable app for the computer it runs on: python packaging/build.py"""
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def icon() -> Path:
    img = Image.new("RGBA", (1024, 1024))
    d = ImageDraw.Draw(img)
    d.ellipse((16, 16, 1007, 1007), fill="#14171A")
    for start in (180, 0):
        d.pieslice((72, 72, 951, 951), start, start + 90, fill="#FFD21A")
    path = HERE / ("icon.icns" if sys.platform == "darwin" else "icon.ico")
    img.save(path, **({} if sys.platform == "darwin" else {"sizes": [(s, s) for s in (16, 32, 48, 64, 128, 256)]}))
    return path


sep = ";" if sys.platform == "win32" else ":"
data = [f"--add-data={ROOT / 'crashtest' / d}{sep}crashtest/{d}" for d in ("js", "web", "demo_site")]
subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--name=CrashTest", f"--icon={icon()}", *data,
                f"--paths={ROOT}", f"--distpath={ROOT / 'dist'}", f"--workpath={ROOT / 'build'}", f"--specpath={ROOT / 'build'}",
                "--osx-bundle-identifier=io.github.pranavshantagiri.crashtest", str(HERE / "launch.py")], check=True)
