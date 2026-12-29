"""Loop a local video as a test source. Only operators can set the input path."""

import subprocess
from pathlib import Path
from threading import Lock

from PIL import Image

from .scene import HEIGHT, WIDTH


class Clip:
    def __init__(self, path: str, fps: int):
        source = Path(path).resolve(strict=True)
        if not source.is_file():
            raise ValueError("IRIS_VIDEO must point to a local clip")
        self.lock = Lock()
        self.process = subprocess.Popen(
            [
                "ffmpeg",
                "-nostdin",
                "-loglevel",
                "error",
                "-stream_loop",
                "-1",
                "-protocol_whitelist",
                "file",
                "-i",
                str(source),
                "-an",
                "-vf",
                f"fps={fps},scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "rgb24",
                "pipe:1",
            ],
            stdout=subprocess.PIPE,
        )
        try:
            self.frame(0)
        except Exception:
            self.close()
            raise

    def frame(self, t):
        size = WIDTH * HEIGHT * 3
        with self.lock:
            data = self.process.stdout.read(size)
        if len(data) != size:
            raise OSError("Failed to decode IRIS_VIDEO")
        return Image.frombytes("RGB", (WIDTH, HEIGHT), data)

    def close(self):
        self.process.kill()
        self.process.wait()
        self.process.stdout.close()
