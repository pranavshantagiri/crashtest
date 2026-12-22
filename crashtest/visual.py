"""Cross-browser comparison: same page, same viewport, different browsers.

Each browser gives two clean screenshots taken about a second apart. Pixels that
change between those two are animation (sliders, tickers, videos), so they are
ignored: only differences that stay put count as "looks different".
"""
import io
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter

THRESHOLD = 48  # per-pixel brightness difference that counts as "different"


def _load(png: bytes) -> Image.Image:
    return Image.open(io.BytesIO(png)).convert("RGB")


def _changed(a: Image.Image, b: Image.Image) -> Image.Image:
    return ImageChops.difference(a, b).convert("L").point(lambda v: 255 if v > THRESHOLD else 0)


def diff(shots_a: tuple[bytes, bytes], shots_b: tuple[bytes, bytes], out_path: Path) -> tuple[float, float]:
    """Return (% of the screen that differs, % that was moving) and save a diff image."""
    a1, a2, b1, b2 = (_load(x) for x in (*shots_a, *shots_b))
    size = (min(a1.width, b1.width), min(a1.height, b1.height))
    a1, a2, b1, b2 = (im.crop((0, 0, *size)) for im in (a1, a2, b1, b2))
    moving = ImageChops.lighter(_changed(a1, a2), _changed(b1, b2)).filter(ImageFilter.MaxFilter(15))
    differ = ImageChops.subtract(_changed(a1, b1), moving)
    total = size[0] * size[1]
    pct = round(100 * differ.histogram()[255] / total, 2)
    moving_pct = round(100 * moving.histogram()[255] / total, 1)
    # Dim the Chrome screenshot, shade moving areas grey and paint real differences red.
    base = Image.blend(a1, Image.new("RGB", size, (255, 255, 255)), 0.55)
    base.paste(Image.new("RGB", size, (205, 210, 207)), mask=moving)
    base.paste(Image.new("RGB", size, (255, 40, 40)), mask=differ)
    base.thumbnail((900, 900))
    base.save(out_path, optimize=True)
    return pct, moving_pct


def compare(windows: list[dict], shots: dict[str, tuple[bytes, bytes]], out_dir: Path) -> dict:
    """Compare desktop windows that share a viewport size with the first of them (normally Chrome).
    A page that was still loading is left out: it would only look different because it isn't done."""
    groups: dict[tuple, list[dict]] = {}
    for w in windows:
        if w["status"] == "ok" and w["kind"] == "desktop" and w["id"] in shots and not w.get("timedOut"):
            groups.setdefault(tuple(w["viewport"]), []).append(w)
    pairs = []
    for group in groups.values():
        a = group[0]
        for b in group[1:]:
            name = f"diff-{a['id']}-vs-{b['id']}.png"
            pct, moving = diff(shots[a["id"]], shots[b["id"]], out_dir / name)
            pairs.append({"a": a["label"], "b": b["label"], "pct": pct, "moving": moving, "image": name})
    return {"pairs": pairs, "max": max((p["pct"] for p in pairs), default=None)}
