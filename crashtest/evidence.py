"""Cuts the proof for each finding out of the full-page pictures."""
from pathlib import Path

from PIL import Image, ImageDraw


class Album:
    def __init__(self, folder: Path):
        self.folder = folder
        self.folder.mkdir(parents=True, exist_ok=True)
        self.count = 0

    def save(self, img: Image.Image, name: str, width: int = 0, quality: int = 78) -> str:
        if width and img.width > width:
            img = img.resize((width, max(1, round(img.height * width / img.width))), Image.LANCZOS)
        img.save(self.folder / f"{name}.webp", quality=quality)
        return f"img/{name}.webp"

    def crop(self, img: Image.Image | None, rect) -> str | None:
        """The element with some surroundings, outlined."""
        if img is None:
            return None
        self.count += 1
        if not rect:
            return self.save(img.crop((0, 0, img.width, min(img.height, int(img.width * 1.2)))), f"e{self.count}", 640)
        x, y, w, h = rect
        if y >= img.height or x >= img.width or w <= 0 or h <= 0:
            return None
        want_w, want_h = min(img.width, max(w + 80, 520)), min(img.height, max(min(h, 700) + 80, 240))
        left = max(0, min(img.width - want_w, int(x + w / 2 - want_w / 2)))
        top = max(0, min(img.height - want_h, int(y - 40 if h > 700 else y + h / 2 - want_h / 2)))
        part = img.crop((left, top, left + want_w, top + want_h))
        box = [x - left - 3, y - top - 3, x + w - left + 3, y + h - top + 3]
        box = [max(1, box[0]), max(1, box[1]), min(part.width - 2, box[2]), min(part.height - 2, box[3])]
        if box[2] > box[0] and box[3] > box[1]:
            d = ImageDraw.Draw(part)
            d.rectangle(box, outline="white", width=5)
            d.rectangle(box, outline=(214, 40, 40), width=3)
        return self.save(part, f"e{self.count}", 900)
