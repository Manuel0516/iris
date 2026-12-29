"""Small animated exposure target. Build static layers once per process."""

import math

import numpy as np
from PIL import Image, ImageDraw

WIDTH, HEIGHT = 960, 540
HORIZON = 352


class Fjord:
    def __init__(self):
        rng = np.random.default_rng(42)
        x = np.arange(WIDTH)
        y = np.arange(HORIZON)[:, None]
        stops = [0, 130, 235, 352]
        sky = np.stack(
            [
                np.interp(y, stops, c)
                for c in [(36, 159, 255, 255), (52, 110, 150, 203), (99, 142, 113, 120)]
            ],
            axis=2,
        )
        r = np.hypot(x - 610, y - 224)
        sky = sky + np.exp(-r[:, :, None] / 105) * [140, 62, 6]
        sky += rng.normal(0, 1.7, r.shape)[:, :, None]
        sky[r < 54] = [255, 249, 207]
        for _ in range(90):
            a, b = rng.integers(0, WIDTH), rng.integers(0, 104)
            sky[b, a] += rng.uniform(20, 125)
        for heights, color in [
            (
                [175, 198, 144, 212, 188, 254, 228, 293, 266, 228, 192, 219, 180],
                [180, 99, 115],
            ),
            (
                [122, 169, 202, 249, 228, 263, 277, 300, 294, 254, 249, 200, 145],
                [116, 77, 109],
            ),
            (
                [210, 192, 246, 268, 281, 312, 324, 336, 321, 295, 272, 225, 233],
                [65, 58, 93],
            ),
            (
                [221, 255, 287, 310, 329, 344, 367, 390, 350, 332, 301, 288, 250],
                [32, 38, 67],
            ),
        ]:
            ridge = np.interp(x, np.linspace(0, WIDTH, len(heights)), heights)
            for n in (24, 55, 120, 310, 800):
                ridge += np.interp(
                    x, np.linspace(0, WIDTH, n), rng.normal(0, 45 / np.sqrt(n), n)
                )
            layer = np.array(color) + (y[:, :, None] - 290) * [0.19, 0.09, 0.04]
            sky = np.where((y >= ridge)[:, :, None], layer, sky)
        self.sky = np.clip(sky, 0, 255).astype("uint8")
        self.rows = np.arange(HEIGHT - HORIZON)
        self.noise = rng.normal(size=(len(self.rows), 1))
        water = sky[::-1][: len(self.rows)] * [0.75, 0.77, 0.87] + [10, 8, 14]
        water += rng.normal(0, 5, (len(water), 1, 1))
        self.water = np.clip(water, 0, 255).astype("uint8")
        self.bank = Image.new("RGBA", (WIDTH, HEIGHT))
        pen = ImageDraw.Draw(self.bank)
        for i in [*range(310), *range(790, WIDTH)]:
            depth = max((310 - i) / 310, (i - 790) / 170)
            base = HEIGHT - int(150 * depth**1.2) + int(rng.normal(0, 2))
            ink = "#101725"
            pen.line((i, base, i, HEIGHT), fill=ink)
            if rng.random() < 0.15:
                h = int(rng.uniform(18, 185) * depth)
                pen.line((i, base - h, i, base), fill=ink, width=max(1, h // 36))
                for j in range(3, h, 2):
                    w = j * rng.uniform(0.06, 0.2)
                    top = base - h + j
                    pen.polygon(
                        [(i, top - j * 0.27), (i - w, top), (i, top - 2), (i + w, top)],
                        fill=ink,
                    )

    def frame(self, t):
        wave = np.sin(self.rows * 0.32 + t * 2.4) + self.noise[:, 0]
        rows = np.clip(
            self.rows + (wave * (1 + self.rows * 0.023)).astype(int), 0, len(wave) - 1
        )
        image = Image.fromarray(np.vstack([self.sky, self.water[rows]]))
        pen = ImageDraw.Draw(image)
        for n in range(6):
            x = ((t * 23) % 1200) + 310 - n * 22
            y = 124 + n * 6 + 8 * math.sin(t + n)
            rise = 4 * math.cos(5 * t + n)
            pen.line(
                [(x - 7, y - rise), (x, y + 1), (x + 7, y - rise)],
                fill="#222237",
                width=2,
            )
        image.paste(self.bank, mask=self.bank)
        return image
