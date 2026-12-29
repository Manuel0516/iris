from io import BytesIO

from PIL import ImageFilter

from .scene import Fjord


class VirtualCamera:
    name = "Virtual camera"
    choices = {
        "Aperture": ["1.8", "2.8", "4", "5.6", "8", "11", "16"],
        "Shutter": ["25", "50", "100", "125", "200", "400", "800"],
        "ISO": ["100", "200", "400", "800", "1600", "3200"],
        "White balance": ["3200", "4000", "4800", "5600", "6500", "7500"],
        "EV": ["-2", "-1", "-0.7", "-0.3", "0", "+0.3", "+0.7", "+1", "+2"],
        "Focus": ["Auto", "Near", "Far"],
    }

    def __init__(self, scene=None):
        self.scene = scene or Fjord()
        self.settings = dict(
            zip(self.choices, ["2.8", "50", "400", "5600", "0", "Auto"], strict=True)
        )

    def configure(self, changes):
        if any(
            value not in self.choices.get(key, []) for key, value in changes.items()
        ):
            raise ValueError("Unsupported camera setting")
        self.settings = {**self.settings, **changes}

    def frame(self, t):
        s = self.settings
        image = self.scene.frame(t)
        gain = (
            float(s["ISO"])
            / 400
            * 50
            / float(s["Shutter"])
            * (2.8 / float(s["Aperture"])) ** 2
            * 2 ** float(s["EV"])
        ) ** 0.45
        temp = (float(s["White balance"]) - 5600) / 8000
        if gain != 1 or temp:
            image = image.point(
                [
                    min(255, round(i * gain * c))
                    for c in (1 + temp, 1, 1 - temp)
                    for i in range(256)
                ]
            )
        if s["Focus"] != "Auto":
            image = image.filter(
                ImageFilter.GaussianBlur(4 if s["Focus"] == "Near" else 1.5)
            )
        buffer = BytesIO()
        image.save(buffer, "JPEG", quality=89)
        return buffer.getvalue()
