import asyncio
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

from .base import CameraDriver

FPS = 12


def filename(extension):
    return datetime.now(timezone.utc).strftime("Iris-%Y%m%d-%H%M%S-%f.") + extension


class CameraManager:
    """One producer per process. Slow consumers skip straight to the latest frame."""

    def __init__(self, driver: CameraDriver, data: Path):
        self.source = "Generated scene"
        self.driver = driver
        self.data = data
        data.mkdir(exist_ok=True, parents=True)
        self.connected = True
        self.frame = b""
        self.revision = 0
        self.ready = asyncio.Condition()
        self.clients = 0
        self.started = time.monotonic()
        self.writer = None
        self.recording = None
        self.busy = False
        self.error = ""
        self.ffmpeg = shutil.which("ffmpeg")

    def status(self):
        now = time.monotonic()
        return dict(
            name=self.driver.name,
            source=self.source,
            connected=self.connected,
            settings=self.driver.settings,
            choices=self.driver.choices,
            fps=FPS,
            canRecord=bool(self.ffmpeg),
            recording=self.recording,
            busy=self.busy,
            error=self.error,
            elapsed=int(now - self.since) if self.recording else 0,
            battery=max(1, 100 - int((now - self.started) / 180)),
            free=shutil.disk_usage(self.data).free,
        )

    async def produce(self):
        while True:
            start = time.monotonic()
            revision = self.revision
            if self.connected and (self.clients or self.writer):
                try:
                    frame = await asyncio.to_thread(
                        self.driver.frame, start - self.started
                    )
                except OSError as exc:
                    self.error = str(exc)
                    self.connected = False
                    async with self.ready:
                        self.ready.notify_all()
                    await self.stop()
                    continue
                if self.connected and self.revision == revision:
                    async with self.ready:
                        self.frame = frame
                        self.ready.notify_all()
                    if self.writer:
                        try:
                            self.writer.stdin.write(frame)
                            await self.writer.stdin.drain()
                        except (BrokenPipeError, ConnectionResetError):
                            self.error = "Video encoder stopped unexpectedly"
                        if self.writer and (
                            self.error
                            or start - self.since >= 300
                            or shutil.disk_usage(self.data).free < 100_000_000
                        ):
                            await self.stop()
            await asyncio.sleep(max(0, 1 / FPS - (time.monotonic() - start)))

    async def stream(self):
        self.clients += 1
        previous = None
        try:
            while self.connected:
                async with self.ready:
                    await self.ready.wait_for(
                        lambda: not self.connected or self.frame is not previous
                    )
                    if not self.connected:
                        break
                    previous = self.frame
                if previous:
                    yield (
                        b"--iris\r\nContent-Type: image/jpeg\r\nContent-Length: "
                        + str(len(previous)).encode()
                        + b"\r\n\r\n"
                        + previous
                        + b"\r\n"
                    )
        finally:
            self.clients -= 1

    async def start(self):
        if not self.ffmpeg or not self.connected or self.writer or self.busy:
            raise ValueError("Video recording unavailable")
        if shutil.disk_usage(self.data).free < 150_000_000:
            raise ValueError("Insufficient disk space")
        self.busy = True
        self.error = ""
        name = filename("mp4")
        try:
            self.writer = await asyncio.create_subprocess_exec(
                self.ffmpeg,
                "-loglevel",
                "error",
                "-f",
                "mjpeg",
                "-framerate",
                str(FPS),
                "-use_wallclock_as_timestamps",
                "1",
                "-i",
                "pipe:0",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                "-f",
                "mp4",
                str(self.data / (name + ".part")),
                stdin=asyncio.subprocess.PIPE,
            )
            self.since = time.monotonic()
            self.recording = name
        finally:
            self.busy = False

    async def stop(self):
        if not self.writer:
            return
        writer, self.writer = self.writer, None
        name, self.recording = self.recording, None
        self.busy = True
        part = self.data / (name + ".part")
        try:
            writer.stdin.close()
            try:
                code = await asyncio.wait_for(writer.wait(), 15)
            except TimeoutError:
                writer.kill()
                code = await writer.wait()
            if code or not part.exists():
                self.error = "Could not save recording"
                part.unlink(missing_ok=True)
            else:
                part.rename(self.data / name)
        finally:
            self.busy = False
