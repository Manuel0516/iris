"""Illustrative, display-referred looks for the virtual source only."""

from PIL import ImageEnhance

# Display curve, contrast, saturation, black offset. These are artistic
# approximations for testing the monitor, not calibrated Sony transforms.
LOOKS = {
    "Off": (1, 1, 1, 0),
    "PP1 · Movie": (1, 1.04, 1.06, 0),
    "PP2 · Still": (1.04, 1.12, 1.15, 0),
    "PP3 · 709 natural": (0.95, 0.96, 0.93, 0),
    "PP4 · ITU709": (1.02, 1.06, 0.98, 0),
    "PP5 · Cine1": (0.88, 0.91, 0.94, 2),
    "PP6 · Cine2": (0.92, 0.86, 0.91, 4),
    "PP7 · S-Log2": (0.73, 0.78, 0.7, 5),
    "PP8 · S-Log3 / Cine": (0.68, 0.71, 0.64, 7),
    "PP9 · S-Log3 / S-Gamut3": (0.68, 0.71, 0.54, 7),
    "PP10 · HLG2": (0.81, 0.90, 1.04, 0),
}


def grade(image, settings):
    curve, contrast, saturation, black = LOOKS[settings["Picture profile"]]
    contrast *= 1 + int(settings["Contrast"]) / 12
    saturation *= 1 + int(settings["Saturation"]) / 7
    black += int(settings["Black level"]) * 2
    tint = int(settings["Tint"])
    if curve != 1 or contrast != 1 or black or tint:
        table = [
            round(((n / 255) ** curve * 255 - 128) * contrast + 128 + black)
            for n in range(256)
        ]
        image = image.point(
            [max(0, min(255, n + k)) for k in (tint, -2 * tint, tint) for n in table]
        )
    if saturation != 1:
        image = ImageEnhance.Color(image).enhance(saturation)
    if int(settings["Detail"]):
        image = ImageEnhance.Sharpness(image).enhance(1 + int(settings["Detail"]) / 7)
    return image
