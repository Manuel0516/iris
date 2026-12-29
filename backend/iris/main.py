import asyncio
import hashlib
import os
import re
import secrets
import shutil
import time
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .camera.drivers.clip import Clip
from .camera.drivers.virtual import VirtualCamera
from .camera.manager import FPS, CameraManager, filename
from .camera.sony import Remote


@asynccontextmanager
async def lifespan(app):
    global camera, remote
    video = os.getenv("IRIS_VIDEO")
    clip = Clip(video, FPS) if video else None
    camera = CameraManager(VirtualCamera(clip), Path(os.getenv("IRIS_DATA", "data")))
    camera.source = "Local video" if video else "Generated scene"
    remote = Remote(camera.data)
    tasks = [
        asyncio.create_task(fn())
        for fn in (camera.produce, remote.poll, remote.preview)
    ]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await remote.close()
        await camera.stop()
        if clip:
            clip.close()


app = FastAPI(lifespan=lifespan)
api = "/api/v1"
camera: CameraManager
remote: Remote


def same_origin(request):
    origin = request.headers.get("origin")
    return not origin or origin in {
        f"{scheme}://{request.headers['host']}" for scheme in ["https", "http"]
    }


@app.middleware("http")
async def check(request: Request, call_next):
    from fastapi.responses import Response

    if request.method not in ("GET", "HEAD") and not same_origin(request):
        return Response(status_code=403)
    return await call_next(request)


@app.get(api + "/camera/status")
async def status():
    return camera.status()


@app.get(api + "/camera/capabilities")
async def capabilities():
    return camera.driver.choices


@app.get(api + "/camera/settings")
async def settings():
    return camera.driver.settings


@app.patch(api + "/camera/settings")
async def configure(changes: dict[str, str]):
    if not camera.connected:
        raise HTTPException(409, "Camera disconnected")
    try:
        camera.driver.configure(changes)
    except ValueError as e:
        raise HTTPException(422, str(e))
    camera.revision += 1
    return camera.status()


@app.post(api + "/camera/connect")
async def connect():
    camera.connected = True
    return camera.status()


@app.post(api + "/camera/disconnect")
async def disconnect():
    if camera.busy or camera.writer:
        raise HTTPException(409, "Stop the recording first")
    async with camera.ready:
        camera.connected = False
        camera.frame = b""
        camera.ready.notify_all()
    return camera.status()


@app.get(api + "/liveview")
async def live():
    if not camera.connected:
        raise HTTPException(409, "Camera disconnected")
    return StreamingResponse(
        camera.stream(),
        media_type="multipart/x-mixed-replace; boundary=iris",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@app.post(api + "/capture")
async def capture():
    if not camera.connected:
        raise HTTPException(409, "Camera disconnected")
    if shutil.disk_usage(camera.data).free < 100_000_000:
        raise HTTPException(507, "Insufficient disk space")
    name = filename("jpg")
    frame = await asyncio.to_thread(
        camera.driver.frame, time.monotonic() - camera.started
    )
    part = camera.data / (name + ".part")
    part.write_bytes(frame)
    part.rename(camera.data / name)
    return {"name": name}


@app.post(api + "/record/start")
async def start():
    try:
        await camera.start()
    except ValueError as e:
        raise HTTPException(409, str(e))
    return camera.status()


@app.post(api + "/record/stop")
async def stop():
    await camera.stop()
    return camera.status()


@app.get(api + "/library")
async def library():
    return sorted(
        [
            f.name
            for f in camera.data.iterdir()
            if valid(f.name) and not f.is_symlink() and f.is_file()
        ],
        reverse=True,
    )


def valid(name):
    return re.fullmatch(r"Iris-\d{8}-\d{6}-\d{6}\.(jpg|mp4)", name)


@app.get(api + "/library/{name}")
async def media(name: str):
    if (
        not valid(name)
        or (camera.data / name).is_symlink()
        or not (camera.data / name).is_file()
    ):
        raise HTTPException(404)
    return FileResponse(camera.data / name)


@app.get(api + "/library/{name}/sha256")
def checksum(name: str):
    path = camera.data / name
    if not valid(name) or path.is_symlink() or not path.is_file():
        raise HTTPException(404)
    with path.open("rb") as f:
        return {"sha256": hashlib.file_digest(f, "sha256").hexdigest()}


@app.get(api + "/remote")
async def remote_status():
    return remote.state() if remote.enabled else None


@app.post(api + "/remote/{op}")
async def remote_command(op: str, body: dict | None = None):
    if not remote.enabled:
        raise HTTPException(409, "No wireless device configured")
    return await remote.command(op, body or {})


@app.get(api + "/remote/liveview")
async def remote_preview():
    if remote.mode != "wifi":
        raise HTTPException(409, "Connect PC Remote first")
    return StreamingResponse(
        remote.stream(),
        media_type="multipart/x-mixed-replace; boundary=iris",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@app.get(api + "/originals")
async def originals():
    return await remote.list_files()


@app.get(api + "/originals/{handle}")
async def original(handle: int):
    async with remote.lock:
        if remote.mode != "card" or handle not in remote.files:
            raise HTTPException(404)
        if remote.transferring:
            raise HTTPException(409, "One transfer at a time")
        if remote.files[handle] != await remote.request("info", Handle=handle):
            raise HTTPException(409, "Card changed. Refresh first.")
        token = secrets.token_hex(16)
        info = remote.files[handle]
        remote.transferring = True
        return StreamingResponse(
            remote.read_original(handle, token),
            media_type="application/octet-stream",
            headers={
                "X-Iris-Transfer": token,
                "Content-Length": str(info["size"]),
                "Content-Disposition": "attachment; filename*=UTF-8''"
                + quote(info["name"], safe=""),
                "Cache-Control": "no-store",
            },
        )


@app.get(api + "/verified/{token}")
async def verified(token: str):
    if token not in remote.checks:
        raise HTTPException(404)
    return dict(sha256=remote.checks[token])


@app.websocket(api + "/ws")
async def events(ws: WebSocket):
    if not same_origin(ws):
        await ws.close()
        return
    await ws.accept()
    previous = None
    last = 0
    try:
        while True:
            state = camera.status()
            state["remote"] = remote.state() if remote.enabled else None
            if state != previous or time.monotonic() - last > 15:
                last = time.monotonic()
                await ws.send_json(state)
                previous = state
            await asyncio.sleep(0.2)
    except (WebSocketDisconnect, OSError):
        pass


dist = Path(__file__).resolve().parents[2] / "frontend/dist"
if dist.exists():
    app.mount("/", StaticFiles(directory=dist, html=True))
