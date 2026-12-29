from io import BytesIO

from .focus import VirtualFocus
from .looks import LOOKS, grade
from .scene import Fjord


class VirtualCamera:
    name = "Virtual camera"
    choices = {
        "Aperture": ["1.8", "2.8", "4", "5.6", "8", "11", "16"],
        "Shutter": [
            "15",
            "24",
            "25",
            "30",
            "40",
            "48",
            "50",
            "60",
            "80",
            "100",
            "120",
            "125",
            "160",
            "200",
            "250",
            "320",
            "400",
            "500",
            "640",
            "800",
            "1000",
            "2000",
            "4000",
        ],
        "ISO": [
            "100",
            "125",
            "160",
            "200",
            "250",
            "320",
            "400",
            "500",
            "640",
            "800",
            "1000",
            "1250",
            "1600",
            "2000",
            "2500",
            "3200",
            "4000",
            "5000",
            "6400",
            "12800",
        ],
        "White balance": [str(i) for i in range(2500, 10000, 100)],
        "EV": [f"{round(i / 3, 1):+g}" if i else "0" for i in range(-9, 10)],
        "Focus": ["Auto", "Manual", "Near", "Far"],
        "Picture profile": list(LOOKS),
        **{
            k: [str(i) for i in range(-7, 8)]
            for k in ("Saturation", "Contrast", "Black level", "Detail", "Tint")
        },
        "AF area": ["Wide", "Centre", "Zone", "Spot S", "Spot M", "Spot L"],
        "Focus plane": [str(i) for i in range(101)],
        "Target X": [str(i) for i in range(101)],
        "Target Y": [str(i) for i in range(101)],
        "Transition speed": [str(i) for i in range(1, 8)],
        "Shift sensitivity": [str(i) for i in range(1, 6)],
    }

    def __init__(self, scene=None):
        self.scene = scene or Fjord()
        self.focus = VirtualFocus()
        self.settings = dict(
            zip(
                self.choices,
                [
                    "2.8",
                    "50",
                    "400",
                    "5600",
                    "0",
                    "Auto",
                    "Off",
                    "0",
                    "0",
                    "0",
                    "0",
                    "0",
                    "Wide",
                    "50",
                    "50",
                    "50",
                    "4",
                    "3",
                ],
                strict=True,
            )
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
        image = self.focus.apply(grade(image, s), s)
        buffer = BytesIO()
        image.save(buffer, "JPEG", quality=89)
        return buffer.getvalue()
