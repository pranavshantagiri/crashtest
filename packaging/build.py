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
    d.rounded_rectangle((40, 40, 983, 983), 220, fill="#FFD21A")
    for start, shift in ((180, -14), (0, 14)):  # the crash-test marker: two opposite quarters
        d.pieslice((192 + shift, 192 + shift, 831 + shift, 831 + shift), start, start + 90, fill="#14171A")
    path = HERE / ("icon.icns" if sys.platform == "darwin" else "icon.ico")
    img.save(path, **({} if sys.platform == "darwin" else {"sizes": [(s, s) for s in (16, 32, 48, 64, 128, 256)]}))
    return path


sep = ";" if sys.platform == "win32" else ":"
data = [f"--add-data={ROOT / 'crashtest' / d}{sep}crashtest/{d}" for d in ("js", "web", "demo_site")]
subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--name=CrashTest", f"--icon={icon()}", *data,
                f"--paths={ROOT}", f"--distpath={ROOT / 'dist'}", f"--workpath={ROOT / 'build'}", f"--specpath={ROOT / 'build'}",
                "--osx-bundle-identifier=io.github.pranavshantagiri.crashtest", str(HERE / "launch.py")], check=True)
