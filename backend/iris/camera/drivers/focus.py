"""Depth proxy for virtual focus pulls. Vertical position stands in for depth."""

import threading
import time

from PIL import Image, ImageFilter


class VirtualFocus:
    def __init__(self):
        self.lock = threading.Lock()
        self.prev = None
        self.position = 50
        self.start = 0

    def apply(self, image, s):
        mode = s["Focus"]
        if mode in ("Near", "Far"):
            return image.filter(ImageFilter.GaussianBlur(4 if mode == "Near" else 1.5))
        if mode == "Auto" and s["AF area"] == "Wide":
            with self.lock:
                self.prev = None
                self.position = 50
            return image
        manual = mode == "Manual"
        dest = (
            int(s["Focus plane"])
            if manual
            else 50
            if s["AF area"] == "Centre"
            else int(s["Target Y"])
        )
        with self.lock:
            now = time.monotonic()
            if dest != self.prev:
                self.prev = dest
                self.initial = self.position
                self.start = now
            delay = (5 - int(s["Shift sensitivity"])) * 0.15
            duration = (8 - int(s["Transition speed"])) * 0.25
            frac = (
                1 if manual else min(1, max(0, (now - self.start - delay) / duration))
            )
            self.position = self.initial + (dest - self.initial) * (
                frac * frac * (3 - 2 * frac)
            )
            pos = self.position
        width, height = image.size
        # A horizontal focus band, wider at small apertures.
        half_width = 3 + float(s["Aperture"]) * 1.8
        mask = Image.new("L", (1, height))
        mask.putdata(
            [
                round(min(255, max(0, abs(y / height * 100 - pos) - half_width) * 12))
                for y in range(height)
            ]
        )
        blur = image.filter(ImageFilter.GaussianBlur(4))
        return Image.composite(blur, image, mask.resize((width, height)))
